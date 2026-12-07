package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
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

    public Map<String, Object> buildSnapshot(String shaPrefix, long startedAtMs, String question) {
        Path answersRoot = resolveStoryRoot().resolve("dialogue-answers");
        if (!Files.isDirectory(answersRoot)) {
            return Map.of("found", false, "phase", "no_store");
        }

        String cleanPrefix = shaPrefix == null ? "" : shaPrefix.trim().toLowerCase(Locale.ROOT);
        List<Path> allShaDirs = listSubdirectories(answersRoot);
        List<Path> matchedShaDirs = cleanPrefix.isEmpty()
            ? allShaDirs
            : allShaDirs.stream()
                .filter(dir -> dir.getFileName().toString().toLowerCase(Locale.ROOT).startsWith(cleanPrefix))
                .toList();
        List<Path> shaDirs = matchedShaDirs.isEmpty() ? allShaDirs : matchedShaDirs;
        if (shaDirs.isEmpty()) {
            return Map.of("found", false, "phase", "no_film_dir");
        }

        long thresholdMs = startedAtMs - 2500L;
        List<CandidateRun> candidates = new ArrayList<>();
        for (Path shaDir : shaDirs) {
            for (Path runDir : listSubdirectories(shaDir)) {
                try {
                    BasicFileAttributes attrs = Files.readAttributes(runDir, BasicFileAttributes.class);
                    long birth = attrs.creationTime().toMillis();
                    long mtime = attrs.lastModifiedTime().toMillis();
                    long recent = Math.max(birth, mtime);
                    if (startedAtMs <= 0L || birth >= thresholdMs
                        || (mtime >= thresholdMs && birth >= thresholdMs - 10_000L)) {
                        candidates.add(new CandidateRun(
                            runDir,
                            runDir.getFileName().toString(),
                            shaDir.getFileName().toString(),
                            birth,
                            recent
                        ));
                    }
                } catch (IOException ignored) {
                    // ignore transient directory race
                }
            }
        }

        if (candidates.isEmpty()) {
            return Map.of("found", false, "phase", "initializing");
        }

        candidates.sort(Comparator.comparingLong(CandidateRun::birth).reversed()
            .thenComparing(Comparator.comparingLong(CandidateRun::recent).reversed()));

        CandidateRun chosen = candidates.get(0);
        String trimmedQ = question == null ? "" : question.trim();
        if (!trimmedQ.isEmpty() && candidates.size() > 1) {
            String suffix = trimmedQ.length() > 10 ? trimmedQ.substring(trimmedQ.length() - 10) : trimmedQ;
            for (CandidateRun cand : candidates) {
                Map<String, Object> vr = readMap(cand.path().resolve("viewer-result.json"));
                Map<String, Object> mf = readMap(cand.path().resolve("evidence-loop").resolve("manifest.json"));
                String q1 = vr != null ? String.valueOf(vr.getOrDefault("question", "")) : "";
                String q2 = mf != null ? String.valueOf(mf.getOrDefault("question", "")) : "";
                if (q1.contains(suffix) || q2.contains(suffix)) {
                    chosen = cand;
                    break;
                }
            }
        }

        Path runDir = chosen.path();
        List<Map<String, Object>> trace = readList(runDir.resolve("trace.json"));
        List<Map<String, Object>> loopTrace = readList(runDir.resolve("evidence-loop").resolve("trace.json"));
        Map<String, Object> firstDelivery = readMap(runDir.resolve("three-valves-first-delivery.json"));
        Map<String, Object> latestDelivery = readMap(runDir.resolve("three-valves-delivery.json"));
        if (latestDelivery == null) {
            latestDelivery = firstDelivery;
        }
        Map<String, Object> viewerResult = readMap(runDir.resolve("viewer-result.json"));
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
        Map<String, Object> retEv = findFirstStage(trace, "three_valves_retrieval");
        List<Map<String, Object>> finalEvs = findAllStages(trace, "three_valves_final");
        Map<String, Object> fallbackEv = findFirstStage(trace, "fallback");
        if (fallbackEv == null) {
            fallbackEv = findFirstStage(trace, "evidence_path");
        }
        List<Map<String, Object>> loopJudges = findAllStages(loopTrace, "judge");
        Map<String, Object> loopFinal = findFirstStage(loopTrace, "final");

        String intentEvidence = intentEv != null ? String.valueOf(intentEv.getOrDefault("evidence", "dialogue")) : "";
        boolean hasReview = !reviewWindows.isEmpty()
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
                ? "锁定 SHA256:" + chosen.sha().substring(0, Math.min(12, chosen.sha().length()))
                    + " 同版索引；判定 evidence=" + intentEv.getOrDefault("evidence", "dialogue")
                    + "，scope=" + intentEv.getOrDefault("scope", "whole") + "。"
                : "正在校验影片播放签名并执行 Q1 无思考语义意图分类…",
            intentEv != null ? intentEv : Map.of("stage", "Q1_intent", "status", "running")
        ));

        steps.add(stepMap(
            "Q2",
            retEv != null || !loopTrace.isEmpty(),
            false,
            null,
            retEv != null ? Math.round(asDouble(retEv.get("embedding_seconds"), 0.45) * 1000) : 450L,
            "帧向量与本地词项双路初筛",
            retEv != null
                ? String.format(Locale.ROOT, "%.2fs · %,d 基础条",
                    asDouble(retEv.getOrDefault("embedding_seconds", retEv.get("seconds")), 0.0),
                    asLong(retEv.get("base_rows"), 0L))
                : (hasFallback ? "多轮检索激活" : "等待双路召回"),
            retEv != null
                ? "从 PostgreSQL + pgvector 召回 " + asLong(retEv.get("base_rows"), 0L) + " 条基础时序与对白候选。"
                : "并行执行 2048D 帧向量 HNSW 检索与本地分层倒排扫描…",
            retEv != null ? retEv : Map.of("stage", "Q2_base_hybrid", "status", "queued")
        ));

        steps.add(stepMap(
            "Q3",
            retEv != null,
            false,
            null,
            200L,
            "阀门二 · 人事物图谱两跳扩展",
            retEv != null ? "+" + asLong(retEv.get("graph_originals"), 0L) + " 图谱原话" : "等待图谱扩展",
            retEv != null
                ? "本地人事物关系图两跳扩展补充 " + asLong(retEv.get("graph_originals"), 0L) + " 条跨场关联原话。"
                : "通过片内实体与关系线索进行两跳事件扩展…",
            retEv != null ? retEv : Map.of("stage", "Q3_valve2_graph", "status", "queued")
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

        boolean upfrontVisual = AV_INTENTS.contains(intentEvidence) && !hasFallback;
        if (upfrontVisual) {
            steps.add(buildQ6Step(reviewWindows));
            Map<String, Object> f1 = finalEvs.isEmpty() ? null : finalEvs.get(0);
            steps.add(stepMap(
                "Q5",
                f1 != null,
                false,
                null,
                f1 != null ? Math.round(asDouble(f1.get("seconds"), 8.0) * 1000) : 8000L,
                "阀门三 · 融合原片实帧观察成文",
                f1 != null ? String.format(Locale.ROOT, "%.2fs · 成文完毕", asDouble(f1.get("seconds"), 0.0)) : "GLM-5.4 推理中",
                "融合 Q6 原片观察记录与 Q4 同场原话一次成文。",
                f1 != null ? f1 : Map.of("stage", "Q5_valve3_synthesis", "status", "running")
            ));
        } else {
            Map<String, Object> f1 = finalEvs.isEmpty() ? null : finalEvs.get(0);
            steps.add(stepMap(
                "Q5",
                f1 != null,
                false,
                null,
                f1 != null ? Math.round(asDouble(f1.get("seconds"), 12.0) * 1000) : 12000L,
                hasReview && !hasFallback ? "阀门三（首轮）· 归属核定与发起回看" : "阀门三 · 说话人归属核定与回答生成",
                f1 != null
                    ? String.format(Locale.ROOT, "%.2fs · 首字 %.2fs",
                        asDouble(f1.get("seconds"), 0.0),
                        asDouble(f1.get("first_content_seconds"), 0.0))
                    : "GLM-5.4 推理中",
                "结合话轮、称呼与同场概要完成归属判断并决定是否需要触发 Q6 原片核验。",
                f1 != null ? f1 : Map.of("stage", "Q5_valve3_synthesis", "status", "running")
            ));
            if (hasReview && !hasFallback) {
                steps.add(buildQ6Step(reviewWindows));
                Map<String, Object> f2 = finalEvs.size() > 1 ? finalEvs.get(1) : null;
                steps.add(stepMap(
                    "Q5",
                    f2 != null,
                    false,
                    null,
                    f2 != null ? Math.round(asDouble(f2.get("seconds"), 9.0) * 1000) : 9000L,
                    "阀门三（二次收束）· 融合核验观察成文",
                    f2 != null ? String.format(Locale.ROOT, "%.2fs · 二次收束", asDouble(f2.get("seconds"), 0.0)) : "二次收束成文中",
                    "结合 Q4 保底原话与 Q6 实帧核验记录完成二次成文。",
                    f2 != null ? f2 : Map.of("stage", "Q5_pass2_synthesis", "status", "running")
                ));
            }
            if (hasFallback) {
                steps.add(stepMap(
                    "Q7",
                    true,
                    false,
                    null,
                    15000L,
                    "慢思考多轮证据循环兜底",
                    loopFinal != null ? "共 " + loopJudges.size() + " 轮补证 · 收束" : "第 " + Math.max(1, loopJudges.size()) + " 轮补证中",
                    "转入 Q7 独立证据判断循环，已完成 " + loopJudges.size() + " 轮缺口检验。",
                    Map.of("stage", "Q7_full_evidence_loop", "judge_rounds", loopJudges.size())
                ));
                if (!reviewWindows.isEmpty()) {
                    steps.add(buildQ6Step(reviewWindows));
                }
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
        if (finished) {
            activeStepIndex = steps.size() - 1;
        } else if (intentEv == null) {
            activeStepIndex = 0;
        } else if (retEv == null && !hasFallback) {
            activeStepIndex = 1;
        } else if (hasFallback) {
            boolean runningRev = reviewWindows.stream().anyMatch(w -> "running".equals(w.get("status")));
            int q6Idx = indexOfModule(steps, "Q6");
            int q7Idx = indexOfModule(steps, "Q7");
            activeStepIndex = runningRev && q6Idx >= 0 ? q6Idx : (q7Idx >= 0 ? q7Idx : steps.size() - 2);
        } else if (upfrontVisual) {
            boolean allRevDone = !reviewWindows.isEmpty() && reviewWindows.stream().allMatch(w -> "done".equals(w.get("status")));
            activeStepIndex = !allRevDone ? 4 : (finalEvs.isEmpty() ? 5 : steps.size() - 1);
        } else if (finalEvs.isEmpty()) {
            activeStepIndex = 4;
        } else if (hasReview) {
            boolean allRevDone = !reviewWindows.isEmpty() && reviewWindows.stream().allMatch(w -> "done".equals(w.get("status")));
            activeStepIndex = !allRevDone ? 5 : (finalEvs.size() < 2 ? 6 : steps.size() - 1);
        } else {
            activeStepIndex = steps.size() - 1;
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("found", true);
        result.put("runId", chosen.name());
        result.put("sha256", chosen.sha());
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
        String custom = System.getenv("STORY_DATA_DIR");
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

    private record CandidateRun(Path path, String name, String sha, long birth, long recent) {
    }
}
