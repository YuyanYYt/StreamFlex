package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.KnowledgeStatusResponse;
import com.streamflex.backend.model.KnowledgeChunkEntity;
import com.streamflex.backend.model.KnowledgeDocumentEntity;
import com.streamflex.backend.repository.KnowledgeChunkRepository;
import com.streamflex.backend.repository.KnowledgeDocumentRepository;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class RagKnowledgeService {

    private static final String VECTOR_INDEX_CACHE_KEY = "rag:vector-index:v1";
    private static final String KNOWLEDGE_VERSION_KEY = "rag:knowledge-version";

    private final KnowledgeDocumentRepository documentRepository;
    private final KnowledgeChunkRepository chunkRepository;
    private final AiAgentClient aiAgentClient;
    private final AiProperties aiProperties;
    private final RedisSupportService redisSupportService;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate transactionTemplate;

    public RagKnowledgeService(
        KnowledgeDocumentRepository documentRepository,
        KnowledgeChunkRepository chunkRepository,
        AiAgentClient aiAgentClient,
        AiProperties aiProperties,
        RedisSupportService redisSupportService,
        ObjectMapper objectMapper,
        TransactionTemplate transactionTemplate
    ) {
        this.documentRepository = documentRepository;
        this.chunkRepository = chunkRepository;
        this.aiAgentClient = aiAgentClient;
        this.aiProperties = aiProperties;
        this.redisSupportService = redisSupportService;
        this.objectMapper = objectMapper;
        this.transactionTemplate = transactionTemplate;
    }

    public IngestedKnowledge ingestUpload(
        String uploadUrl,
        String localPath,
        String sourceFilename,
        String checksum
    ) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(
                HttpStatus.SERVICE_UNAVAILABLE,
                "AI 未启用，视频必须解析并写入 RAG 知识库后才能完成上传"
            );
        }

        String knowledgeId = "kb-" + UUID.randomUUID().toString().replace("-", "");
        AiAgentClient.AgentVideoAnalysisResponse analysis = aiAgentClient.analyzeVideo(
            new AiAgentClient.AgentVideoAnalysisRequest(
                knowledgeId,
                sourceFilename,
                "",
                "",
                localPath,
                aiProperties.getVideoAnalysisFps()
            )
        );
        List<ChunkDraft> drafts = buildChunkDrafts(analysis);
        AiAgentClient.AgentVectorizeResponse embeddings = aiAgentClient.vectorize(
            drafts.stream().map(ChunkDraft::content).toList()
        );
        if (embeddings.vectors() == null || embeddings.vectors().size() != drafts.size()) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "向量化结果数量与知识分块不一致");
        }

        String metadataJson = writeJson(Map.of(
            "genres", safeList(analysis.genres()),
            "tags", safeList(analysis.tags()),
            "characters", safeList(analysis.characters()),
            "safetyNotes", safeList(analysis.safetyNotes()),
            "samplingMode", analysis.samplingMode(),
            "sampledFrames", analysis.sampledFrames(),
            "audioTrackPresent", analysis.audioTrackPresent(),
            "audioSummaryModel", safeText(analysis.audioSummaryModel()),
            "audioSummarySegments", analysis.audioSummarySegmentCount()
        ));
        KnowledgeDocumentEntity document = new KnowledgeDocumentEntity(
            knowledgeId,
            uploadUrl,
            checksum,
            sourceFilename,
            sourceFilename,
            requireText(analysis.summary(), "视频摘要为空"),
            requireText(analysis.plot(), "视频梗概为空"),
            metadataJson,
            analysis.model(),
            embeddings.model(),
            embeddings.dimensions()
        );

        List<KnowledgeChunkEntity> chunks = new ArrayList<>();
        for (int index = 0; index < drafts.size(); index++) {
            ChunkDraft draft = drafts.get(index);
            chunks.add(new KnowledgeChunkEntity(
                "chunk-" + UUID.randomUUID().toString().replace("-", ""),
                knowledgeId,
                index,
                draft.startSeconds(),
                draft.endSeconds(),
                draft.title(),
                draft.content(),
                writeJson(embeddings.vectors().get(index)),
                embeddings.model(),
                embeddings.dimensions()
            ));
        }

        transactionTemplate.executeWithoutResult(status -> {
            documentRepository.findByUploadUrl(uploadUrl).ifPresent(existing -> {
                chunkRepository.deleteByKnowledgeId(existing.getId());
                documentRepository.delete(existing);
            });
            documentRepository.save(document);
            chunkRepository.saveAll(chunks);
        });
        evictVectorIndex();
        bumpKnowledgeVersion();
        return new IngestedKnowledge(
            knowledgeId,
            document.getSummary(),
            chunks.size(),
            embeddings.model(),
            embeddings.dimensions(),
            analysis.sampledFrames(),
            analysis.audioTrackPresent(),
            analysis.audioSummarySegmentCount(),
            safeText(analysis.audioSummaryModel())
        );
    }

    public void bindToMedia(String uploadUrl, String mediaId, String title) {
        transactionTemplate.executeWithoutResult(status -> {
            KnowledgeDocumentEntity document = documentRepository.findByUploadUrl(uploadUrl)
                .orElseThrow(() -> new ResponseStatusException(
                    HttpStatus.CONFLICT,
                    "视频尚未完成解析和 RAG 入库，不能发布"
                ));
            document.bindToMedia(mediaId, title);
            documentRepository.save(document);
            List<KnowledgeChunkEntity> chunks = chunkRepository.findByKnowledgeIdOrderBySequenceNumber(document.getId());
            chunks.forEach(chunk -> chunk.bindToMedia(mediaId));
            chunkRepository.saveAll(chunks);
        });
        evictVectorIndex();
        bumpKnowledgeVersion();
    }

    public boolean hasKnowledge(String uploadUrl) {
        return documentRepository.findByUploadUrl(uploadUrl).isPresent();
    }

    public Optional<String> summaryForMedia(String mediaId) {
        return documentRepository.findByMediaId(mediaId).map(KnowledgeDocumentEntity::getSummary);
    }

    public Map<String, String> summariesForMedia(Iterable<String> mediaIds) {
        List<String> ids = new ArrayList<>();
        mediaIds.forEach(ids::add);
        Map<String, String> result = new LinkedHashMap<>();
        documentRepository.findByMediaIdIn(ids).forEach(document ->
            result.put(document.getMediaId(), document.getSummary())
        );
        return result;
    }

    public KnowledgeStatusResponse knowledgeStatus(String mediaId) {
        KnowledgeDocumentEntity document = documentRepository.findByMediaId(mediaId)
            .orElseThrow(() -> new ResponseStatusException(
                HttpStatus.NOT_FOUND,
                "该视频尚未写入 RAG 知识库"
            ));
        Map<String, Object> metadata;
        try {
            metadata = objectMapper.readValue(
                document.getMetadataJson(),
                new TypeReference<>() {}
            );
        } catch (Exception exception) {
            metadata = Map.of();
        }
        return new KnowledgeStatusResponse(
            mediaId,
            document.getId(),
            true,
            document.getSummary(),
            document.getPlot(),
            chunkRepository.countByKnowledgeId(document.getId()),
            document.getAnalysisModel(),
            document.getEmbeddingModel(),
            document.getEmbeddingDimensions(),
            intMetadata(metadata, "sampledFrames"),
            booleanMetadata(metadata, "audioTrackPresent"),
            intMetadata(metadata, "audioSummarySegments"),
            String.valueOf(metadata.getOrDefault(
                "audioSummaryModel",
                metadata.getOrDefault("audioTranscriptionModel", "")
            ))
        );
    }

    public List<RagEvidence> retrieve(String query, int limit) {
        return retrieveInternal(null, query, limit);
    }

    public List<RagEvidence> retrieveForMedia(String mediaId, String query, int limit) {
        if (!StringUtils.hasText(mediaId)) {
            return List.of();
        }
        return retrieveInternal(mediaId.trim(), query, limit);
    }

    private List<RagEvidence> retrieveInternal(String mediaId, String query, int limit) {
        if (!StringUtils.hasText(query)) {
            return List.of();
        }
        String resultCacheKey = "rag:result:" + sha256(
            (mediaId == null ? "*" : mediaId)
                + ":" + query.trim() + ":" + limit + ":" + knowledgeVersion()
        );
        Optional<String> cached = redisSupportService.get(resultCacheKey);
        if (cached.isPresent()) {
            try {
                return objectMapper.readValue(cached.get(), new TypeReference<>() {});
            } catch (Exception ignored) {
                redisSupportService.delete(resultCacheKey);
            }
        }

        AiAgentClient.AgentVectorizeResponse queryEmbedding = aiAgentClient.vectorize(List.of(query.trim()));
        if (queryEmbedding.vectors() == null || queryEmbedding.vectors().isEmpty()) {
            return List.of();
        }
        List<Double> queryVector = queryEmbedding.vectors().get(0);
        List<VectorChunk> index = loadVectorIndex();
        List<RagEvidence> result = index.stream()
            .filter(chunk -> chunk.mediaId() != null)
            .filter(chunk -> mediaId == null || mediaId.equals(chunk.mediaId()))
            .filter(chunk -> chunk.embeddingModel().equals(queryEmbedding.model()))
            .filter(chunk -> chunk.embeddingDimensions() == queryEmbedding.dimensions())
            .map(chunk -> new RagEvidence(
                chunk.mediaId(),
                chunk.mediaTitle(),
                chunk.startSeconds(),
                chunk.endSeconds(),
                chunk.content(),
                cosine(queryVector, chunk.vector())
            ))
            .filter(evidence -> evidence.score() > 0.05)
            .sorted(Comparator.comparingDouble(RagEvidence::score).reversed())
            .limit(Math.max(1, Math.min(limit, 20)))
            .toList();
        redisSupportService.set(resultCacheKey, writeJson(result), Duration.ofMinutes(5));
        return result;
    }

    public String buildEvidenceContext(String query, int limit) {
        List<RagEvidence> evidence = retrieve(query, limit);
        if (evidence.isEmpty()) {
            return "知识库未检索到与当前问题高度相关的视频片段。";
        }
        StringBuilder context = new StringBuilder("以下内容来自已解析视频的本地 RAG 知识库，只能据此引用影片事实：\n");
        for (int index = 0; index < evidence.size(); index++) {
            RagEvidence item = evidence.get(index);
            context.append(index + 1)
                .append(". [mediaId=").append(item.mediaId())
                .append(", 标题=").append(item.mediaTitle())
                .append(", 时间=").append(Math.round(item.startSeconds())).append("-")
                .append(Math.round(item.endSeconds())).append("秒")
                .append(", 相似度=").append(String.format("%.3f", item.score()))
                .append("] ").append(item.content()).append("\n");
        }
        return context.toString();
    }

    public String buildStoryEvidenceContext(String mediaId, String query, int limit) {
        KnowledgeDocumentEntity document = documentRepository.findByMediaId(mediaId)
            .orElseThrow(() -> new ResponseStatusException(
                HttpStatus.CONFLICT,
                "当前视频尚未完成 RAG 解析，剧情 AI 暂不可用"
            ));
        StringBuilder context = new StringBuilder();
        context.append("当前视频：").append(document.getTitle()).append("\n")
            .append("本地摘要：").append(document.getSummary()).append("\n")
            .append("本地完整梗概：").append(document.getPlot()).append("\n")
            .append("与问题最相关的当前视频证据：\n");
        List<RagEvidence> evidence = retrieveForMedia(mediaId, query, limit);
        if (evidence.isEmpty()) {
            context.append("没有额外命中片段，只能依据上面的摘要与梗概回答。\n");
            return context.toString();
        }
        for (int index = 0; index < evidence.size(); index++) {
            RagEvidence item = evidence.get(index);
            context.append(index + 1)
                .append(". [").append(Math.round(item.startSeconds())).append("-")
                .append(Math.round(item.endSeconds())).append("秒，相似度=")
                .append(String.format("%.3f", item.score())).append("] ")
                .append(item.content()).append("\n");
        }
        return context.toString();
    }

    public void deleteByUploadUrl(String uploadUrl) {
        transactionTemplate.executeWithoutResult(status ->
            documentRepository.findByUploadUrl(uploadUrl).ifPresent(document -> {
                chunkRepository.deleteByKnowledgeId(document.getId());
                documentRepository.delete(document);
            })
        );
        evictVectorIndex();
        bumpKnowledgeVersion();
    }

    private List<ChunkDraft> buildChunkDrafts(AiAgentClient.AgentVideoAnalysisResponse analysis) {
        List<ChunkDraft> drafts = new ArrayList<>();
        drafts.add(new ChunkDraft("影片摘要", 0, 0, analysis.summary()));
        drafts.add(new ChunkDraft("完整梗概", 0, 0, analysis.plot()));
        if (analysis.chapters() != null) {
            analysis.chapters().stream()
                .filter(chapter -> StringUtils.hasText(chapter.title()) && StringUtils.hasText(chapter.summary()))
                .forEach(chapter -> drafts.add(new ChunkDraft(
                    chapter.title(),
                    chapter.startSeconds(),
                    chapter.endSeconds(),
                    chapter.title() + "：" + chapter.summary()
                )));
        }
        return drafts;
    }

    private List<VectorChunk> loadVectorIndex() {
        Optional<String> cached = redisSupportService.get(VECTOR_INDEX_CACHE_KEY);
        if (cached.isPresent()) {
            try {
                return objectMapper.readValue(cached.get(), new TypeReference<>() {});
            } catch (Exception ignored) {
                redisSupportService.delete(VECTOR_INDEX_CACHE_KEY);
            }
        }

        Map<String, KnowledgeDocumentEntity> documents = new LinkedHashMap<>();
        documentRepository.findAll().forEach(document -> documents.put(document.getId(), document));
        List<VectorChunk> chunks = chunkRepository.findAll().stream()
            .map(chunk -> {
                KnowledgeDocumentEntity document = documents.get(chunk.getKnowledgeId());
                if (document == null) {
                    return null;
                }
                return new VectorChunk(
                    chunk.getId(),
                    chunk.getMediaId(),
                    document.getTitle(),
                    chunk.getStartSeconds(),
                    chunk.getEndSeconds(),
                    chunk.getContent(),
                    readVector(chunk.getEmbeddingJson()),
                    chunk.getEmbeddingModel(),
                    chunk.getEmbeddingDimensions()
                );
            })
            .filter(item -> item != null)
            .toList();
        redisSupportService.set(VECTOR_INDEX_CACHE_KEY, writeJson(chunks), Duration.ofMinutes(10));
        return chunks;
    }

    private void evictVectorIndex() {
        redisSupportService.delete(VECTOR_INDEX_CACHE_KEY);
    }

    public String knowledgeVersion() {
        return redisSupportService.get(KNOWLEDGE_VERSION_KEY).orElse("0");
    }

    private void bumpKnowledgeVersion() {
        redisSupportService.increment(KNOWLEDGE_VERSION_KEY, Duration.ofDays(3650));
    }

    private double cosine(List<Double> left, List<Double> right) {
        if (left.size() != right.size() || left.isEmpty()) {
            return -1;
        }
        double dot = 0;
        double leftNorm = 0;
        double rightNorm = 0;
        for (int index = 0; index < left.size(); index++) {
            double a = left.get(index);
            double b = right.get(index);
            dot += a * b;
            leftNorm += a * a;
            rightNorm += b * b;
        }
        return leftNorm == 0 || rightNorm == 0 ? -1 : dot / Math.sqrt(leftNorm * rightNorm);
    }

    private List<Double> readVector(String json) {
        try {
            return objectMapper.readValue(json, new TypeReference<>() {});
        } catch (Exception exception) {
            return List.of();
        }
    }

    private String writeJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (Exception exception) {
            throw new IllegalStateException("RAG 数据序列化失败", exception);
        }
    }

    private String requireText(String value, String message) {
        if (!StringUtils.hasText(value)) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, message);
        }
        return value.trim();
    }

    private <T> List<T> safeList(List<T> values) {
        return values == null ? List.of() : values;
    }

    private String safeText(String value) {
        return value == null ? "" : value;
    }

    private int intMetadata(Map<String, Object> metadata, String key) {
        Object value = metadata.get(key);
        return value instanceof Number number ? number.intValue() : 0;
    }

    private boolean booleanMetadata(Map<String, Object> metadata, String key) {
        Object value = metadata.get(key);
        return value instanceof Boolean bool && bool;
    }

    private String sha256(String value) {
        try {
            return HexFormat.of().formatHex(
                MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8))
            );
        } catch (Exception exception) {
            throw new IllegalStateException(exception);
        }
    }

    public record IngestedKnowledge(
        String knowledgeId,
        String summary,
        int chunkCount,
        String embeddingModel,
        int embeddingDimensions,
        int sampledFrames,
        boolean audioTrackPresent,
        int audioSummarySegmentCount,
        String audioSummaryModel
    ) {
    }

    public record RagEvidence(
        String mediaId,
        String mediaTitle,
        double startSeconds,
        double endSeconds,
        String content,
        double score
    ) {
    }

    private record ChunkDraft(String title, double startSeconds, double endSeconds, String content) {
    }

    private record VectorChunk(
        String id,
        String mediaId,
        String mediaTitle,
        double startSeconds,
        double endSeconds,
        String content,
        List<Double> vector,
        String embeddingModel,
        int embeddingDimensions
    ) {
    }
}
