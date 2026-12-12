package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import com.streamflex.backend.model.MediaItem;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

@Service
public class StoryAiLiveTraceService {

    private static final Pattern MEDIA_DIR_PATTERN =
        Pattern.compile("^(.+)-(\\d+)-(\\d+)-(video|frames|audio)$");
    private static final Set<String> AV_INTENTS = Set.of("visual", "audio", "audiovisual");

    private final ObjectMapper objectMapper;

    public StoryAiLiveTraceService(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    record Grant(String mediaId, String videoUrl, String updatedAt, String owner, UUID runId, Instant expires,
                 RagKnowledgeService.Publication publication) {}
    private final Map<UUID, Grant> grants = new LinkedHashMap<>();

    String register(UUID traceId, MediaItem media, String owner, long timeoutSeconds) {
        return register(traceId, media, owner, timeoutSeconds, null);
    }

    synchronized String register(UUID traceId, MediaItem media, String owner, long timeoutSeconds,
                                 RagKnowledgeService.Publication publication) {
        Instant now = Instant.now();
        grants.values().removeIf(grant -> !grant.expires().isAfter(now));
        if (grants.containsKey(traceId)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "追踪标识已使用，请重新提问");
        }
        if (grants.size() >= 4096) {
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "追踪请求过多，请稍后重试");
        }
        UUID runId = UUID.randomUUID();
        grants.put(traceId, new Grant(media.id(), media.videoUrl(), media.updatedAt(), owner, runId,
            now.plusSeconds(timeoutSeconds + 120), publication));
        return runId.toString();
    }

    synchronized Grant resolveGrant(UUID traceId, String mediaId, String owner) {
        Grant grant = grants.get(traceId);
        if (grant == null || !grant.expires().isAfter(Instant.now())
            || !grant.mediaId().equals(mediaId) || !grant.owner().equals(owner)) {
            return null;
        }
        return grant;
    }

    Map<String, Object> buildSnapshot(Grant grant) {
        return buildSnapshot(resolveStoryRoot(), grant.runId(), grant.publication());
    }

    Map<String, Object> buildSnapshot(UUID runId) {
        return buildSnapshot(resolveStoryRoot(), runId);
    }

    Map<String, Object> buildSnapshot(Path root, UUID runId) {
        return buildSnapshot(root, runId, null);
    }

    Map<String, Object> buildSnapshot(Path root, UUID runId, RagKnowledgeService.Publication publication) {
        // The Agent records the verified source digest for this server-generated run.
        String sha;
        try {
            Path marker = root.resolve("dialogue-live").resolve(runId.toString());
            if (Files.size(marker) != 64) return Map.of("found", false, "phase", "initializing");
            sha = Files.readString(marker);
        } catch (IOException missing) {
            return Map.of("found", false, "phase", "initializing");
        }
        if (!sha.matches("[0-9a-f]{64}")) return Map.of("found", false, "phase", "initializing");
        if (publication != null && !publication.sourceSha256().equals(sha)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "追踪记录对应的片源已变更");
        }
        Path runDir = root.resolve("dialogue-answers").resolve(sha).resolve(runId.toString());
        if (!Files.isDirectory(runDir)) return Map.of("found", false, "phase", "initializing");
        List<Map<String, Object>> trace = readList(runDir.resolve("trace.json"));
        List<Map<String, Object>> loopTrace = readList(runDir.resolve("evidence-loop").resolve("trace.json"));
        Map<String, Object> firstDelivery = readMap(runDir.resolve("three-valves-first-delivery.json"));
        Map<String, Object> latestDelivery = readMap(runDir.resolve("three-valves-delivery.json"));
        if (latestDelivery == null) {
            latestDelivery = firstDelivery;
        }
        Map<String, Object> viewerResult = readMap(runDir.resolve("viewer-result.json"));
        if (publication != null && viewerResult != null
            && !publication.evidenceVersion().equals(viewerResult.get("evidence_version"))) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "追踪记录对应的证据版本已变更");
        }
        boolean finished = viewerResult != null;

        Map<String, Map<String, Object>> windowMap = new LinkedHashMap<>();
        scanMediaFolder(runDir.resolve("original-media"), "three_valves", windowMap);
        scanMediaFolder(runDir.resolve("evidence-loop").resolve("original-media"), "evidence_loop", windowMap);

        Map<String, Object> lastLocation = null;
        for (int i = trace.size() - 1; i >= 0; i--) {
            if ("review_location".equals(trace.get(i).get("stage"))) {
                lastLocation = trace.get(i);
                break;
            }
        }
        String hint = lastLocation != null ? String.valueOf(lastLocation.getOrDefault("hint", "")) : "";
        mergeCompletedReviews(trace, "three_valves", hint, windowMap);
        mergeCompletedReviews(loopTrace, "evidence_loop", hint, windowMap);

        List<Map<String, Object>> reviewWindows = new ArrayList<>(windowMap.values());
        reviewWindows.sort(Comparator.comparingLong(w -> asLong(w.get("startMs"), 0L)));
        for (int i = 0; i < reviewWindows.size(); i++) {
            Map<String, Object> w = reviewWindows.get(i);
            w.put("id", "RV" + (i + 1));
            double sSec = asDouble(w.get("startSeconds"), 0.0);
            double eSec = asDouble(w.get("endSeconds"), 0.0);
            String mode = String.valueOf(w.getOrDefault("mode", "video"));
            String model = String.valueOf(w.getOrDefault("model", "doubao-seed-2.1-lite"));
            boolean running = "running".equals(w.get("status"));
            w.put("hudLabel", running
                ? "Q6 正在核验真实原片窗口 · " + formatClock(sSec) + " – " + formatClock(eSec) + " (" + mode + ")"
                : "Q6 已核验原片窗口 · " + formatClock(sSec) + " – " + formatClock(eSec)
                    + " (" + (w.get("seconds") != null ? w.get("seconds") : "—") + "s)");
            if (!StringUtils.hasText((String) w.get("observation"))) {
                w.put("observation", StringUtils.hasText(hint)
                    ? "核验目标：" + hint
                    : "跨模态模型（" + model + "）直读 " + formatClock(sSec) + "–" + formatClock(eSec) + " 原片关键帧与同期声。");
            }
        }

        Map<String, Object> intentEv = findFirstStage(trace, "intent");
        Map<String, Object> baseEv = findFirstStage(trace, "three_valves_base_retrieved");
        Map<String, Object> retEv = findFirstStage(trace, "three_valves_retrieval");
        List<Map<String, Object>> finalEvs = findAllStages(trace, "three_valves_final");
        Map<String, Object> firstProgress = synthesisProgress(trace, 1);
        Map<String, Object> secondProgress = synthesisProgress(trace, 2);
        Map<String, Object> fallbackEv = findFirstStage(trace, "fallback");
        if (fallbackEv == null) {
            fallbackEv = findFirstStage(trace, "evidence_path");
        }
        long judgeRounds = loopTrace.stream()
            .filter(event -> "gate".equals(event.get("stage")) || "judge".equals(event.get("stage")))
            .count();
        Map<String, Object> loopFinal = findFirstStage(loopTrace, "final");

        String intentEvidence = intentEv != null ? String.valueOf(intentEv.getOrDefault("evidence", "dialogue")) : "";
        boolean hasReview = !reviewWindows.isEmpty() || lastLocation != null
            || AV_INTENTS.contains(intentEvidence)
            || finalEvs.stream().anyMatch(e -> {
                Object rev = e.get("review");
                return rev != null && !"none".equals(String.valueOf(rev));
            });
        boolean hasFallback = fallbackEv != null
            || !loopTrace.isEmpty()
            || (viewerResult != null && "full_evidence_loop".equals(viewerResult.get("branch")));

        int submittedCount = 0;
        int materialChars = 0;
        if (latestDelivery != null) {
            if (latestDelivery.get("submitted") instanceof Map<?, ?> sub) {
                submittedCount = sub.size();
            }
            if (latestDelivery.get("material") instanceof String mat) {
                materialChars = mat.length();
            }
        }

        List<Map<String, Object>> steps = new ArrayList<>();
        steps.add(stepMap(
            "Q1",
            intentEv != null,
            false,
            null,
            intentEv != null ? Math.round(asDouble(intentEv.get("seconds"), 0.9) * 1000) : 900L,
            "影片版本绑定与语义意图路由",
            intentEv != null
                ? String.format(Locale.ROOT, "%.2fs · %s/%s",
                    asDouble(intentEv.get("seconds"), 0.0),
                    intentEv.getOrDefault("evidence", "dialogue"),
                    intentEv.getOrDefault("scope", "whole"))
                : "执行中 · 版本与意图识别",
            intentEv != null
                ? "锁定 SHA256:" + sha.substring(0, 12)
                    + " 同版索引；判定 evidence=" + intentEv.getOrDefault("evidence", "dialogue")
                    + "，scope=" + intentEv.getOrDefault("scope", "whole") + "。"
                : "正在校验影片播放签名并执行 Q1 无思考语义意图分类…",
            intentEv != null ? intentEv : Map.of("stage", "Q1_intent", "status", "running")
        ));

        Map<String, Object> baseResult = retEv != null ? retEv : baseEv;
        double baseSeconds = baseResult == null ? 0.0
            : asDouble(baseResult.getOrDefault("embedding_seconds", baseResult.get("seconds")), 0.0);
        steps.add(stepMap(
            "Q2",
            baseResult != null || !loopTrace.isEmpty(),
            false,
            null,
            baseResult != null ? Math.round(baseSeconds * 1000) : 450L,
            "帧向量与本地词项双路初筛",
            retEv != null
                ? String.format(Locale.ROOT, "%.2fs · %,d 基础条", baseSeconds, asLong(retEv.get("base_rows"), 0L))
                : baseEv != null ? String.format(Locale.ROOT, "%.2fs · 初筛完成", baseSeconds)
                : (hasFallback ? "多轮检索激活" : "等待双路召回"),
            retEv != null
                ? "从 PostgreSQL + pgvector 召回 " + asLong(retEv.get("base_rows"), 0L) + " 条基础时序与对白候选。"
                : baseEv != null ? "帧向量与本地词项初筛已完成，正在扩展关联原话。"
                : "并行执行 2048D 帧向量 HNSW 检索与本地分层倒排扫描…",
            baseResult != null ? baseResult : Map.of("stage", "Q2_base_hybrid", "status", "queued")
        ));

        steps.add(stepMap(
            "Q3",
            retEv != null,
            false,
            null,
            200L,
            "阀门二 · 人事物图谱两跳扩展",
            retEv != null ? "+" + asLong(retEv.get("graph_originals"), 0L) + " 图谱原话"
                : baseEv != null ? "图谱扩展中" : "等待图谱扩展",
            retEv != null
                ? "本地人事物关系图两跳扩展补充 " + asLong(retEv.get("graph_originals"), 0L) + " 条跨场关联原话。"
                : "通过片内实体与关系线索进行两跳事件扩展…",
            retEv != null ? retEv : Map.of("stage", "Q3_valve2_graph", "status", baseEv != null ? "running" : "queued")
        ));

        steps.add(stepMap(
            "Q4",
            latestDelivery != null,
            false,
            null,
            90L,
            "双槽防挤占与同场上下文编排",
            latestDelivery != null
                ? submittedCount + " 条 · " + String.format(Locale.ROOT, "%.1fk 字", materialChars / 1000.0)
                : "18.5k / 22k 槽位",
            latestDelivery != null
                ? "在 18.5k 基础保底槽 + 2.4k 图谱槽内无挤占交付 " + submittedCount + " 条带绝对时码证据。"
                : "按双槽配额保护基础原话并拼入同场场景概要…",
            Map.of("stage", "Q4_context_pack", "submitted_refs", submittedCount, "material_chars", materialChars)
        ));

        Map<String, Object> firstFinal = finalEvs.isEmpty() ? null : finalEvs.get(0);
        // A dialogue question can also trigger a targeted source check before the first writing call.
        boolean upfrontReview = !hasFallback && (AV_INTENTS.contains(intentEvidence)
            || (hasReview && (firstFinal == null || "none".equals(firstFinal.get("review")))));
        boolean secondPass = hasReview && !upfrontReview && !hasFallback;
        boolean reviewDone = !reviewWindows.isEmpty()
            && reviewWindows.stream().allMatch(window -> "done".equals(window.get("status")));
        if (upfrontReview) {
            steps.add(buildQ6Step(reviewWindows));
        }
        steps.add(buildQ5Step(firstFinal, firstProgress,
            upfrontReview ? "阀门三 · 融合原片实帧观察成文"
                : secondPass ? "阀门三（首轮）· 归属核定与发起回看" : "阀门三 · 说话人归属核定与回答生成",
            upfrontReview ? "融合 Q6 原片观察记录与 Q4 同场原话一次成文。"
                : "结合话轮、称呼与同场概要完成归属判断并决定是否需要触发 Q6 原片核验。",
            latestDelivery != null, hasFallback, upfrontReview ? 8000L : 12000L));
        if (secondPass) {
            steps.add(buildQ6Step(reviewWindows));
            steps.add(buildQ5Step(finalEvs.size() > 1 ? finalEvs.get(1) : null, secondProgress,
                "阀门三（二次收束）· 融合核验观察成文",
                "结合 Q4 保底原话与 Q6 实帧核验记录完成二次成文。",
                reviewDone, false, 9000L));
        }
        if (hasFallback) {
            steps.add(stepMap(
                "Q7",
                true,
                false,
                null,
                15000L,
                "慢思考多轮证据循环兜底",
                loopFinal != null ? "共 " + judgeRounds + " 轮补证 · 收束" : "第 " + Math.max(1, judgeRounds) + " 轮补证中",
                "转入 Q7 独立证据判断循环，已完成 " + judgeRounds + " 轮缺口检验。",
                Map.of("stage", "Q7_full_evidence_loop", "judge_rounds", judgeRounds)
            ));
            if (!reviewWindows.isEmpty()) {
                steps.add(buildQ6Step(reviewWindows));
            }
        }

        int citeCount = viewerResult != null && viewerResult.get("citations") instanceof List<?> list ? list.size() : 0;
        steps.add(stepMap(
            "Q8",
            finished,
            false,
            null,
            180L,
            "短语级时码绑定与播放器交付",
            finished ? citeCount + " 张原片证据卡" : "等待交付绑定",
            finished ? "已将正文关键短语精确映射至原片毫秒区间并交付 " + citeCount + " 张片段卡。" : "成文完成后映射毫秒起点…",
            Map.of("stage", "Q8_delivery", "citations", citeCount, "finished", finished)
        ));

        int activeStepIndex;
        if (finished || loopFinal != null) {
            activeStepIndex = steps.size() - 1;
        } else if (hasFallback) {
            boolean runningReview = reviewWindows.stream().anyMatch(window ->
                "evidence_loop".equals(window.get("scope")) && "running".equals(window.get("status")));
            activeStepIndex = indexOfModule(steps, runningReview ? "Q6" : "Q7");
        } else if (intentEv == null) {
            activeStepIndex = 0;
        } else if (retEv == null) {
            activeStepIndex = baseEv == null ? 1 : 2;
        } else if (firstFinal == null) {
            if (firstProgress != null || latestDelivery != null) {
                activeStepIndex = indexOfModule(steps, "Q5");
            } else if (upfrontReview) {
                activeStepIndex = indexOfModule(steps, reviewDone ? "Q5" : "Q6");
            } else {
                activeStepIndex = 3;
            }
        } else if (secondPass && finalEvs.size() < 2) {
            activeStepIndex = reviewDone || secondProgress != null ? steps.size() - 2 : indexOfModule(steps, "Q6");
        } else {
            activeStepIndex = steps.size() - 1;
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("found", true);
        result.put("runId", runId.toString());
        result.put("sha256", sha);
        result.put("finished", finished);
        result.put("branch", viewerResult != null && viewerResult.get("branch") != null
            ? viewerResult.get("branch")
            : (hasFallback ? "full_evidence_loop" : "three_valves"));
        result.put("hasReview", !reviewWindows.isEmpty() || (hasReview && !finished));
        result.put("hasFallback", hasFallback);
        result.put("activeStepIndex", activeStepIndex);
        result.put("activeModuleId", steps.get(activeStepIndex).get("moduleId"));
        result.put("reviewWindows", reviewWindows);
        result.put("steps", steps);
        return result;
    }

    private Map<String, Object> synthesisProgress(List<Map<String, Object>> trace, int pass) {
        for (int i = trace.size() - 1; i >= 0; i--) {
            Map<String, Object> event = trace.get(i);
            if (asLong(event.get("pass_number"), 0) == pass
                && ("three_valves_synthesis_started".equals(event.get("stage"))
                    || "three_valves_first_content".equals(event.get("stage")))) {
                return event;
            }
        }
        return null;
    }

    private Map<String, Object> buildQ5Step(
        Map<String, Object> completed, Map<String, Object> progress, String title, String detail,
        boolean ready, boolean fallback, long durationMs
    ) {
        Map<String, Object> packet;
        String metric;
        if (completed != null) {
            packet = completed;
            double seconds = asDouble(completed.get("seconds"), 0);
            durationMs = Math.round(seconds * 1000);
            metric = String.format(Locale.ROOT, "%.2fs", seconds);
            if (completed.get("first_content_seconds") != null) {
                metric += String.format(Locale.ROOT, " · 首字 %.2fs", asDouble(completed.get("first_content_seconds"), 0));
            }
        } else if (fallback) {
            metric = "已转入补证";
            packet = Map.of("stage", "Q5_valve3_synthesis", "status", "fallback");
        } else if (progress != null) {
            packet = progress;
            if ("three_valves_first_content".equals(progress.get("stage"))) {
                metric = String.format(Locale.ROOT, "正在生成 · 首字 %.2fs", asDouble(progress.get("first_content_seconds"), 0));
                detail = "已收到模型首字，正在生成回答并关联原片引用。";
            } else {
                metric = "等待首字";
                detail = "已向模型提交证据材料，正在等待首字返回。";
            }
        } else {
            metric = ready ? "推理中" : "等待成文";
            packet = Map.of("stage", "Q5_valve3_synthesis", "status", ready ? "running" : "queued");
        }
        return stepMap("Q5", completed != null || progress != null, false, null,
            durationMs, title, metric, detail, packet);
    }

    private Map<String, Object> buildQ6Step(List<Map<String, Object>> reviewWindows) {
        Map<String, Object> primary = reviewWindows.stream()
            .filter(w -> "running".equals(w.get("status")))
            .findFirst()
            .orElse(reviewWindows.isEmpty() ? null : reviewWindows.get(0));
        double totalSec = reviewWindows.stream().mapToDouble(w -> asDouble(w.get("seconds"), 0.0)).sum();
        String rangeLabel = primary != null
            ? formatClock(asDouble(primary.get("startSeconds"), 0.0)) + "–" + formatClock(asDouble(primary.get("endSeconds"), 0.0))
            : "定位原片区间中";
        return stepMap(
            "Q6",
            !reviewWindows.isEmpty(),
            true,
            primary != null ? asDouble(primary.get("startSeconds"), 0.0) : null,
            totalSec > 0 ? Math.round(totalSec * 1000) : 12000L,
            "定点原片核验 · 真实窗口音画直读",
            primary != null
                ? ("done".equals(primary.get("status"))
                    ? String.format(Locale.ROOT, "%.2fs · %s", totalSec, rangeLabel)
                    : "核验中 · " + rangeLabel)
                : "准备截取原片",
            primary != null
                ? "真实截取原片 [" + primary.get("startMs") + "ms, " + primary.get("endMs") + "ms]（" + rangeLabel + "），调用多模态模型复核音画。"
                : "正在定位需复核的原片毫秒锚点并调用 ffmpeg 切片…",
            Map.of("stage", "Q6_source_review", "windows", reviewWindows)
        );
    }

    private Map<String, Object> stepMap(
        String moduleId,
        boolean isLiveReal,
        boolean isReviewStep,
        Double seekSeconds,
        long durationMs,
        String title,
        String metric,
        String detail,
        Object packet
    ) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("moduleId", moduleId);
        map.put("isLiveReal", isLiveReal);
        map.put("isReviewStep", isReviewStep);
        if (seekSeconds != null) {
            map.put("seekSeconds", seekSeconds);
        }
        map.put("durationMs", durationMs);
        map.put("title", title);
        map.put("metric", metric);
        map.put("detail", detail);
        map.put("packet", packet);
        return map;
    }

    private void scanMediaFolder(Path mediaRoot, String scope, Map<String, Map<String, Object>> windowMap) {
        for (Path sub : listSubdirectories(mediaRoot)) {
            Matcher matcher = MEDIA_DIR_PATTERN.matcher(sub.getFileName().toString());
            if (!matcher.matches()) {
                continue;
            }
            long leftMs = Long.parseLong(matcher.group(2));
            long rightMs = Long.parseLong(matcher.group(3));
            if (rightMs <= leftMs) {
                continue;
            }
            String mode = matcher.group(4);
            String key = leftMs + "-" + rightMs + "-" + mode;
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("key", key);
            row.put("scope", scope);
            row.put("anchor", matcher.group(1));
            row.put("mode", mode);
            row.put("startMs", leftMs);
            row.put("endMs", rightMs);
            row.put("startSeconds", Math.round(leftMs) / 1000.0);
            row.put("endSeconds", Math.round(rightMs) / 1000.0);
            row.put("status", "running");
            row.put("seconds", null);
            row.put("model", "doubao-seed-2.1-lite");
            row.put("observation", "");
            windowMap.put(key, row);
        }
    }

    private void mergeCompletedReviews(
        List<Map<String, Object>> events,
        String scope,
        String hint,
        Map<String, Map<String, Object>> windowMap
    ) {
        for (Map<String, Object> ev : events) {
            if (!"source_review".equals(ev.get("stage"))) {
                continue;
            }
            long left = asLong(ev.get("left"), -1L);
            long right = asLong(ev.get("right"), -1L);
            if (left < 0 || right <= left) {
                continue;
            }
            String mode = String.valueOf(ev.getOrDefault("mode", "video"));
            String key = left + "-" + right + "-" + mode;
            Map<String, Object> row = windowMap.computeIfAbsent(key, ignored -> {
                Map<String, Object> created = new LinkedHashMap<>();
                created.put("key", key);
                created.put("scope", scope);
                created.put("startMs", left);
                created.put("endMs", right);
                created.put("startSeconds", left / 1000.0);
                created.put("endSeconds", right / 1000.0);
                created.put("mode", mode);
                return created;
            });
            row.put("anchor", ev.getOrDefault("anchor", row.getOrDefault("anchor", "")));
            row.put("ref", ev.getOrDefault("ref", ""));
            row.put("status", "done");
            row.put("seconds", ev.get("seconds") != null
                ? Math.round(asDouble(ev.get("seconds"), 0.0) * 100.0) / 100.0
                : null);
            row.put("model", ev.getOrDefault("model", "doubao-seed-2.1-lite"));
            row.put("hint", hint);
        }
    }

    private Path resolveStoryRoot() {
        String custom = System.getProperty("streamflex.story.data-dir", System.getenv("STORY_DATA_DIR"));
        if (StringUtils.hasText(custom)) {
            if (custom.startsWith("~/")) {
                return Path.of(System.getProperty("user.home"), custom.substring(2));
            }
            return Path.of(custom);
        }
        return Path.of(System.getProperty("user.home"), ".local", "share", "streamflex", "causal-story");
    }

    private List<Path> listSubdirectories(Path dir) {
        if (!Files.isDirectory(dir)) {
            return List.of();
        }
        try (Stream<Path> stream = Files.list(dir)) {
            return stream.filter(Files::isDirectory).toList();
        } catch (IOException ignored) {
            return List.of();
        }
    }

    private Map<String, Object> readMap(Path file) {
        if (!Files.isRegularFile(file)) {
            return null;
        }
        try {
            return objectMapper.readValue(file.toFile(), new TypeReference<>() {});
        } catch (IOException ignored) {
            return null;
        }
    }

    private List<Map<String, Object>> readList(Path file) {
        if (!Files.isRegularFile(file)) {
            return List.of();
        }
        try {
            return objectMapper.readValue(file.toFile(), new TypeReference<>() {});
        } catch (IOException ignored) {
            return List.of();
        }
    }

    private Map<String, Object> findFirstStage(List<Map<String, Object>> trace, String stage) {
        for (Map<String, Object> ev : trace) {
            if (stage.equals(ev.get("stage"))) {
                return ev;
            }
        }
        return null;
    }

    private List<Map<String, Object>> findAllStages(List<Map<String, Object>> trace, String stage) {
        return trace.stream().filter(ev -> stage.equals(ev.get("stage"))).toList();
    }

    private int indexOfModule(List<Map<String, Object>> steps, String modId) {
        for (int i = 0; i < steps.size(); i++) {
            if (modId.equals(steps.get(i).get("moduleId"))) {
                return i;
            }
        }
        return -1;
    }

    private long asLong(Object val, long fallback) {
        if (val instanceof Number n) {
            return n.longValue();
        }
        try {
            return val != null ? Long.parseLong(String.valueOf(val)) : fallback;
        } catch (NumberFormatException ignored) {
            return fallback;
        }
    }

    private double asDouble(Object val, double fallback) {
        if (val instanceof Number n) {
            return n.doubleValue();
        }
        try {
            return val != null ? Double.parseDouble(String.valueOf(val)) : fallback;
        } catch (NumberFormatException ignored) {
            return fallback;
        }
    }

    private String formatClock(double sec) {
        long s = Math.max(0L, (long) Math.floor(sec));
        long h = s / 3600L;
        long m = (s % 3600L) / 60L;
        long rem = s % 60L;
        long tenth = (long) Math.floor((Math.max(0.0, sec) % 1.0) * 10.0);
        String base = h > 0
            ? String.format(Locale.ROOT, "%02d:%02d:%02d", h, m, rem)
            : String.format(Locale.ROOT, "%02d:%02d", m, rem);
        return base + "." + tenth;
    }
}
