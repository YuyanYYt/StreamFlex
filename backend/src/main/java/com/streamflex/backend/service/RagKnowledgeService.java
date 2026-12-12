package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.dto.AiCitation;
import com.streamflex.backend.dto.AiMetadataSuggestion;
import com.streamflex.backend.dto.KnowledgeStatusResponse;
import com.streamflex.backend.dto.MediaOutlineResponse;
import com.streamflex.backend.model.KnowledgeChunkEntity;
import com.streamflex.backend.model.KnowledgeDocumentEntity;
import com.streamflex.backend.model.MediaStatus;
import com.streamflex.backend.repository.KnowledgeChunkRepository;
import com.streamflex.backend.repository.KnowledgeDocumentRepository;
import com.streamflex.backend.repository.KnowledgeDocumentRepository.KnowledgeBinding;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

/**
 * Local RAG knowledge base for analysed videos.
 *
 * <p>Ingestion stores a hierarchy of chunks per video (summary, plot, chapters,
 * time-window segments, highlights), each with its embedding. Retrieval is hybrid:
 * vector cosine similarity fused with IDF-weighted keyword coverage, followed by
 * near-duplicate suppression so the evidence handed to the model is diverse.
 */
@Service
public class RagKnowledgeService {

    public static final String PIPELINE_VERSION = "mm-rag-v2";
    public static final String CHUNK_SUMMARY = "summary";
    public static final String CHUNK_PLOT = "plot";
    public static final String CHUNK_CHAPTER = "chapter";
    public static final String CHUNK_SEGMENT = "segment";
    public static final String CHUNK_HIGHLIGHT = "highlight";

    private static final Duration INDEX_TTL = Duration.ofMinutes(10);
    private static final double VECTOR_WEIGHT = 0.72;
    private static final double LEXICAL_WEIGHT = 0.28;
    private static final double MIN_SCORE = 0.05;
    private static final Pattern LOCAL_EMBEDDING = Pattern.compile("local-char-ngram-(\\d{3,4})d-v1");
    private static final double REDUNDANCY_FLOOR = 0.55;

    private final KnowledgeDocumentRepository documentRepository;
    private final KnowledgeChunkRepository chunkRepository;
    private final AiAgentClient aiAgentClient;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate transactionTemplate;
    private final TransactionTemplate snapshotRead;
    private volatile IndexSnapshot snapshot;

    public RagKnowledgeService(
        KnowledgeDocumentRepository documentRepository,
        KnowledgeChunkRepository chunkRepository,
        AiAgentClient aiAgentClient,
        ObjectMapper objectMapper,
        TransactionTemplate transactionTemplate
    ) {
        this.documentRepository = documentRepository;
        this.chunkRepository = chunkRepository;
        this.aiAgentClient = aiAgentClient;
        this.objectMapper = objectMapper;
        this.transactionTemplate = transactionTemplate;
        this.snapshotRead = new TransactionTemplate(transactionTemplate.getTransactionManager());
        this.snapshotRead.setReadOnly(true);
        this.snapshotRead.setIsolationLevel(TransactionDefinition.ISOLATION_REPEATABLE_READ);
    }

    // ---------------------------------------------------------------- ingestion

    /**
     * Stores the chunks and vectors produced by the agent for one video. Any earlier
     * knowledge for the same upload (and, when re-indexing, the same media) is
     * replaced in the same transaction, so readers never see a half-written index.
     */
    public IngestedKnowledge persistIndexResult(
        String uploadUrl,
        String sourceFilename,
        String checksum,
        AiAgentClient.AgentIndexVideoResponse result,
        String replaceMediaId
    ) {
        return persistIndexResult(uploadUrl, sourceFilename, checksum, result, replaceMediaId, null, 0);
    }

    public IngestedKnowledge persistIndexResult(
        String uploadUrl,
        String sourceFilename,
        String checksum,
        AiAgentClient.AgentIndexVideoResponse result,
        String replaceMediaId,
        String evidenceVersion,
        long sourceGeneration
    ) {
        List<AiAgentClient.AgentIndexedChunk> indexed = result.chunks() == null ? List.of() : result.chunks();
        if (indexed.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "视频解析未生成任何知识分块");
        }
        if (result.embeddingDimensions() <= 0 || !StringUtils.hasText(result.embeddingModel())) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "向量化结果缺少模型或维度信息");
        }
        for (AiAgentClient.AgentIndexedChunk chunk : indexed) {
            if (chunk.vector() == null || chunk.vector().size() != result.embeddingDimensions()
                    || chunk.vector().stream().anyMatch(value -> value == null || !Double.isFinite(value))) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "向量维度与知识分块不一致");
            }
            if (!StringUtils.hasText(chunk.content())) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "知识分块内容为空");
            }
        }

        String knowledgeId = newKnowledgeId();
        Map<String, Long> chunkTypeCounts = new LinkedHashMap<>();
        indexed.forEach(chunk -> chunkTypeCounts.merge(normalizeChunkType(chunk.chunkType()), 1L, Long::sum));

        Map<String, Object> metadata = new LinkedHashMap<>();
        metadata.put("suggestedTitle", safeText(result.suggestedTitle()));
        metadata.put("genres", safeList(result.genres()));
        metadata.put("tags", safeList(result.tags()));
        metadata.put("characters", safeList(result.characters()));
        metadata.put("safetyNotes", safeList(result.safetyNotes()));
        metadata.put("highlights", safeList(result.highlights()));
        metadata.put("suggestedQuestions", safeList(result.suggestedQuestions()));
        metadata.put("samplingMode", safeText(result.samplingMode()));
        metadata.put("sampledFrames", result.sampledFrames());
        metadata.put("segmentCount", result.segmentCount());
        metadata.put("audioTrackPresent", result.audioTrackPresent());
        metadata.put("audioSummaryModel", safeText(result.audioSummaryModel()));
        metadata.put("audioSummarySegments", result.audioSummarySegmentCount());
        metadata.put("multimodalEmbedding", result.multimodalEmbedding());
        metadata.put("chunkTypeCounts", chunkTypeCounts);

        KnowledgeDocumentEntity document = new KnowledgeDocumentEntity(
            knowledgeId,
            uploadUrl,
            checksum,
            truncate(sourceFilename, 255),
            truncate(StringUtils.hasText(result.suggestedTitle()) ? result.suggestedTitle().trim() : sourceFilename, 255),
            requireText(result.summary(), "视频摘要为空"),
            requireText(result.plot(), "视频梗概为空"),
            writeJson(metadata),
            truncate(safeText(result.model()), 100),
            truncate(result.embeddingModel(), 100),
            result.embeddingDimensions(),
            Math.max(0, result.durationSeconds()),
            truncate(StringUtils.hasText(result.pipelineVersion()) ? result.pipelineVersion() : PIPELINE_VERSION, 40)
        );

        if (evidenceVersion != null) {
            document.pinEvidence(evidenceVersion, sourceGeneration);
        }
        List<KnowledgeChunkEntity> chunks = new ArrayList<>();
        for (int index = 0; index < indexed.size(); index++) {
            AiAgentClient.AgentIndexedChunk chunk = indexed.get(index);
            chunks.add(new KnowledgeChunkEntity(
                newChunkId(),
                knowledgeId,
                index,
                Math.max(0, chunk.startSeconds()),
                Math.max(chunk.startSeconds(), chunk.endSeconds()),
                truncate(StringUtils.hasText(chunk.title()) ? chunk.title().trim() : "片段", 255),
                chunk.content().trim(),
                writeJson(chunk.vector()),
                truncate(result.embeddingModel(), 100),
                result.embeddingDimensions(),
                normalizeChunkType(chunk.chunkType()),
                writeJson(safeList(chunk.keywords()))
            ));
        }

        replaceKnowledge(uploadUrl, replaceMediaId, document, chunks);
        return describe(document, chunks.size(), false);
    }

    /**
     * Reuses the knowledge of an identical file (same checksum, pipeline and embedding
     * space) for a new upload, so re-uploading a video costs no model calls.
     */
    @Transactional
    public Optional<IngestedKnowledge> reuseByChecksum(
        String uploadUrl,
        String sourceFilename,
        String checksum,
        String embeddingModel,
        int embeddingDimensions,
        String replaceMediaId
    ) {
        return reuseByChecksum(uploadUrl, sourceFilename, checksum, embeddingModel, embeddingDimensions,
            replaceMediaId, null, 0);
    }

    @Transactional
    public Optional<IngestedKnowledge> reuseByChecksum(
        String uploadUrl,
        String sourceFilename,
        String checksum,
        String embeddingModel,
        int embeddingDimensions,
        String replaceMediaId,
        String evidenceVersion,
        long sourceGeneration
    ) {
        var target = documentRepository.findLockedByUploadUrl(uploadUrl);
        if (target.isPresent() && target.get().getMediaId() != null
            && !target.get().getMediaId().equals(replaceMediaId)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该知识库已绑定其他影片");
        }
        var match = reusableDocument(checksum, evidenceVersion, embeddingModel, embeddingDimensions);
        if (match.isEmpty()) {
            return Optional.empty();
        }
        KnowledgeDocumentEntity source = match.get();
        List<KnowledgeChunkEntity> sourceChunks = chunkRepository.findByKnowledgeIdOrderBySequenceNumber(source.getId());
        if (sourceChunks.isEmpty()) {
            return Optional.empty();
        }
        if (source.getUploadUrl().equals(uploadUrl)) {
            // A concurrent first publication may have appeared after the lock query.
            if (target.isEmpty() || !source.getId().equals(target.get().getId())) return Optional.empty();
            if (evidenceVersion != null) {
                source.pinEvidence(evidenceVersion, sourceGeneration);
            }
            return Optional.of(describe(source, sourceChunks.size(), true));
        }

        String knowledgeId = newKnowledgeId();
        KnowledgeDocumentEntity document = source.copyFor(knowledgeId, uploadUrl, truncate(sourceFilename, 255));
        if (evidenceVersion != null) {
            document.pinEvidence(evidenceVersion, sourceGeneration);
        }
        List<KnowledgeChunkEntity> chunks = sourceChunks.stream()
            .map(chunk -> chunk.copyFor(newChunkId(), knowledgeId))
            .toList();
        replaceKnowledge(uploadUrl, replaceMediaId, document, chunks);
        return Optional.of(describe(document, chunks.size(), true));
    }

    Optional<KnowledgeDocumentEntity> reusableDocument(String checksum, String evidenceVersion,
                                                          String embeddingModel, int embeddingDimensions) {
        return documentRepository
            .findByChecksumAndPipelineVersionOrderByCreatedAtDesc(checksum, PIPELINE_VERSION)
            .stream()
            .filter(document -> Objects.equals(document.getEvidenceVersion(), evidenceVersion))
            .filter(document -> document.getEmbeddingModel().equals(embeddingModel))
            .filter(document -> document.getEmbeddingDimensions() == embeddingDimensions)
            .findFirst();
    }

    private void replaceKnowledge(
        String uploadUrl,
        String replaceMediaId,
        KnowledgeDocumentEntity document,
        List<KnowledgeChunkEntity> chunks
    ) {
        transactionTemplate.executeWithoutResult(status -> {
            List<KnowledgeDocumentEntity> stale = new ArrayList<>();
            documentRepository.findLockedByUploadUrl(uploadUrl).ifPresent(existing -> {
                if (existing.getMediaId() != null && !existing.getMediaId().equals(replaceMediaId)) {
                    throw new ResponseStatusException(HttpStatus.CONFLICT, "该知识库已绑定其他影片");
                }
                stale.add(existing);
            });
            if (StringUtils.hasText(replaceMediaId)) {
                documentRepository.findAllByMediaId(replaceMediaId).stream()
                    .filter(existing -> stale.stream().noneMatch(item -> item.getId().equals(existing.getId())))
                    .forEach(stale::add);
            }
            stale.forEach(existing -> {
                chunkRepository.deleteByKnowledgeId(existing.getId());
                documentRepository.delete(existing);
            });
            documentRepository.flush();
            documentRepository.save(document);
            chunkRepository.saveAll(chunks);
        });
    }

    public void bindToMedia(String uploadUrl, String mediaId, String title) {
        bindToMediaInternal(uploadUrl, mediaId, title, null);
    }

    public void bindToMedia(String uploadUrl, String mediaId, String title, long sourceGeneration) {
        bindToMediaInternal(uploadUrl, mediaId, title, sourceGeneration);
    }

    private void bindToMediaInternal(String uploadUrl, String mediaId, String title, Long sourceGeneration) {
        transactionTemplate.executeWithoutResult(status -> {
            KnowledgeDocumentEntity document = documentRepository.findLockedByUploadUrl(uploadUrl)
                .orElseThrow(() -> new ResponseStatusException(
                    HttpStatus.CONFLICT,
                    "视频尚未完成解析和 RAG 入库，不能发布"
                ));
            if (document.getMediaId() != null && !mediaId.equals(document.getMediaId())) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "该上传已绑定其他影片，请重新上传以复用其解析结果");
            }
            if (sourceGeneration != null && document.getEvidenceVersion() != null) {
                document.pinEvidence(document.getEvidenceVersion(), sourceGeneration);
            }
            // A media item owns exactly one knowledge document: drop the one of a replaced video.
            documentRepository.findAllByMediaId(mediaId).stream()
                .filter(existing -> !existing.getId().equals(document.getId()))
                .forEach(existing -> {
                    chunkRepository.deleteByKnowledgeId(existing.getId());
                    documentRepository.delete(existing);
                });
            documentRepository.flush();
            document.bindToMedia(mediaId, title);
            documentRepository.save(document);
            List<KnowledgeChunkEntity> chunks = chunkRepository.findByKnowledgeIdOrderBySequenceNumber(document.getId());
            chunks.forEach(chunk -> chunk.bindToMedia(mediaId));
            chunkRepository.saveAll(chunks);
        });
    }

    public boolean hasKnowledge(String uploadUrl) {
        return documentRepository.findByUploadUrl(uploadUrl).isPresent();
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Optional<IngestedKnowledge> describeUpload(String uploadUrl, boolean reused) {
        return documentRepository.findByUploadUrl(uploadUrl)
            .map(document -> describe(document, (int) chunkRepository.countByKnowledgeId(document.getId()), reused));
    }

    public void deleteByUploadUrl(String uploadUrl) {
        transactionTemplate.executeWithoutResult(status ->
            documentRepository.findByUploadUrl(uploadUrl).ifPresent(document -> {
                chunkRepository.deleteByKnowledgeId(document.getId());
                documentRepository.delete(document);
            })
        );
    }

    public void deleteByMediaId(String mediaId) {
        transactionTemplate.executeWithoutResult(status ->
            documentRepository.findAllByMediaId(mediaId).forEach(document -> {
                chunkRepository.deleteByKnowledgeId(document.getId());
                documentRepository.delete(document);
            })
        );
    }

    // ------------------------------------------------------------------ lookups

    public record Publication(String knowledgeId, String sourceSha256, String evidenceVersion, Long sourceGeneration) {}

    record PublicationState(Publication publication, boolean awaitingPublication) {}

    public Optional<Publication> publicationForMedia(String mediaId) {
        return Optional.ofNullable(publicationState(mediaId).publication());
    }

    PublicationState publicationState(String mediaId) {
        var binding = documentRepository.findPublicationByMediaId(mediaId).orElse(null);
        if (binding == null) return new PublicationState(null, false);
        if (binding.getKnowledgeId() == null) {
            // Never borrow another film's URL manifest for a new source waiting for its first publication.
            return new PublicationState(null, binding.getActiveIndexJobId() != null);
        }
        if (binding.getEvidenceVersion() == null && binding.getSourceGeneration() == null) {
            return new PublicationState(null, false);
        }
        if (binding.getSourceSha256() == null || !binding.getSourceSha256().matches("[0-9a-f]{64}")
            || binding.getEvidenceVersion() == null || !binding.getEvidenceVersion().matches("[0-9a-f]{64}")
            || binding.getSourceGeneration() == null || binding.getSourceGeneration() < 0
            || !binding.getSourceGeneration().equals(binding.getMediaGeneration())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "这部影片的证据版本无效，请重建知识库");
        }
        return new PublicationState(new Publication(binding.getKnowledgeId(), binding.getSourceSha256(),
            binding.getEvidenceVersion(), binding.getSourceGeneration()), false);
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

    public boolean hasKnowledgeForMedia(String mediaId) {
        return documentRepository.findByMediaId(mediaId).isPresent();
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public KnowledgeStatusResponse knowledgeStatus(String mediaId) {
        KnowledgeDocumentEntity document = documentRepository.findByMediaId(mediaId)
            .orElseThrow(() -> new ResponseStatusException(
                HttpStatus.NOT_FOUND,
                "该视频尚未写入 RAG 知识库"
            ));
        Map<String, Object> metadata = readMetadata(document);
        Map<String, Long> chunkTypeCounts = new LinkedHashMap<>();
        long chunkCount = 0;
        for (Object[] row : chunkRepository.countByChunkType(document.getId())) {
            long count = ((Number) row[1]).longValue();
            chunkTypeCounts.put(String.valueOf(row[0]), count);
            chunkCount += count;
        }
        return new KnowledgeStatusResponse(
            mediaId,
            document.getId(),
            true,
            document.getSummary(),
            document.getPlot(),
            chunkCount,
            document.getAnalysisModel(),
            document.getEmbeddingModel(),
            document.getEmbeddingDimensions(),
            intMetadata(metadata, "sampledFrames"),
            booleanMetadata(metadata, "audioTrackPresent"),
            intMetadata(metadata, "audioSummarySegments"),
            String.valueOf(metadata.getOrDefault(
                "audioSummaryModel",
                metadata.getOrDefault("audioTranscriptionModel", "")
            )),
            document.getPipelineVersion(),
            document.getDurationSeconds(),
            intMetadata(metadata, "segmentCount"),
            booleanMetadata(metadata, "multimodalEmbedding"),
            chunkTypeCounts,
            document.getUpdatedAt().toString()
        );
    }

    /** Viewer-facing outline: summary, chapter navigation, highlights and starter questions. */
    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public MediaOutlineResponse outline(String mediaId) {
        Optional<KnowledgeDocumentEntity> found = documentRepository.findByMediaId(mediaId);
        if (found.isEmpty()) {
            return MediaOutlineResponse.unavailable(mediaId);
        }
        return outlineForDocument(found.get());
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public MediaOutlineResponse outlineForDocument(KnowledgeDocumentEntity document) {
        String mediaId = document.getMediaId();
        Map<String, Object> metadata = readMetadata(document);
        List<KnowledgeChunkEntity> chunks = chunkRepository.findByKnowledgeIdOrderBySequenceNumber(document.getId());

        // A long chapter may span several chunks; the outline shows it once.
        Map<String, MediaOutlineResponse.Chapter> chapters = new LinkedHashMap<>();
        chunks.stream()
            .filter(chunk -> CHUNK_CHAPTER.equals(chunk.getChunkType()))
            .filter(chunk -> chunk.getEndSeconds() > chunk.getStartSeconds())
            .sorted(Comparator.comparingDouble(KnowledgeChunkEntity::getStartSeconds))
            .forEach(chunk -> {
                String title = chunk.getTitle().replaceFirst("（\\d+/\\d+）$", "");
                String key = chunk.getStartSeconds() + ":" + chunk.getEndSeconds() + ":" + title;
                String text = chunk.getContent().startsWith(title + "：")
                    ? chunk.getContent().substring(title.length() + 1)
                    : chunk.getContent();
                chapters.merge(
                    key,
                    new MediaOutlineResponse.Chapter(chunk.getStartSeconds(), chunk.getEndSeconds(), title, text),
                    (left, right) -> new MediaOutlineResponse.Chapter(
                        left.startSeconds(), left.endSeconds(), left.title(), left.summary() + right.summary()
                    )
                );
            });

        List<MediaOutlineResponse.Highlight> highlights = new ArrayList<>();
        if (metadata.get("highlights") instanceof List<?> rawHighlights) {
            for (Object raw : rawHighlights) {
                if (raw instanceof Map<?, ?> item && item.get("title") != null) {
                    highlights.add(new MediaOutlineResponse.Highlight(
                        doubleValue(item.get("startSeconds")),
                        doubleValue(item.get("endSeconds")),
                        String.valueOf(item.get("title")),
                        item.get("reason") == null ? "" : String.valueOf(item.get("reason")),
                        Boolean.TRUE.equals(item.get("posterCandidate"))
                    ));
                }
            }
        }
        return new MediaOutlineResponse(
            mediaId,
            true,
            document.getSummary(),
            document.getDurationSeconds(),
            stringListMetadata(metadata, "tags"),
            List.copyOf(chapters.values()),
            highlights,
            stringListMetadata(metadata, "suggestedQuestions")
        );
    }

    // ---------------------------------------------------------------- retrieval

    public List<RagEvidence> retrieve(String query, int limit) {
        return retrieve(query, limit, false);
    }

    public List<RagEvidence> retrieve(String query, int limit, boolean includeVip) {
        return retrieveInternal(null, query, limit, includeVip);
    }

    public List<RagEvidence> retrieveForMedia(String mediaId, String query, int limit) {
        if (!StringUtils.hasText(mediaId)) {
            return List.of();
        }
        return retrieveInternal(mediaId.trim(), query, limit, true);
    }

    private List<RagEvidence> retrieveInternal(String mediaId, String query, int limit, boolean includeVip) {
        if (!StringUtils.hasText(query)) {
            return List.of();
        }
        String normalizedQuery = query.trim();
        int boundedLimit = Math.max(1, Math.min(limit, 30));
        // Take one database snapshot for the binding and its chunks; release it before embedding the query.
        List<IndexedChunk> candidates = snapshotRead.execute(status -> {
            Set<String> visible = new HashSet<>();
            documentRepository.findBindingsByMediaStatus(MediaStatus.PUBLISHED, mediaId, includeVip)
                .forEach(binding -> visible.add(binding.getKnowledgeId()));
            if (visible.isEmpty()) return List.of();
            return currentIndex(visible).stream()
                .filter(item -> visible.contains(item.chunk().knowledgeId()))
                .toList();
        });
        if (candidates.isEmpty()) {
            return List.of();
        }

        // Without the embedding service retrieval degrades to keyword matching instead of failing.
        Map<String, double[]> queryVectors = queryVectors(normalizedQuery, candidates, mediaId == null);

        Set<String> queryTerms = LexicalScorer.terms(normalizedQuery);
        Map<String, Double> termWeights = LexicalScorer.inverseDocumentFrequency(
            queryTerms,
            candidates.stream().map(IndexedChunk::terms).toList()
        );

        List<ScoredChunk> ranked = new ArrayList<>();
        for (IndexedChunk candidate : candidates) {
            VectorChunk chunk = candidate.chunk();
            double[] queryVector = queryVectors.get(chunk.embeddingModel());
            boolean comparable = queryVector != null
                && chunk.vector() != null
                && chunk.vector().length == queryVector.length;
            double vectorScore = comparable ? Math.max(0, cosine(queryVector, chunk.vector())) : 0;
            double lexicalScore = Math.min(1.0, LexicalScorer.score(queryTerms, termWeights, candidate.terms())
                + LexicalScorer.keywordBonus(normalizedQuery, chunk.keywords()));
            // Chunks embedded in another vector space stay reachable through keywords alone.
            double score = comparable
                ? VECTOR_WEIGHT * vectorScore + LEXICAL_WEIGHT * lexicalScore
                : 2 * LEXICAL_WEIGHT * lexicalScore;
            // Very low n-gram cosine alone commonly matches unrelated Chinese queries.
            boolean weakLocalMatch = mediaId == null && LOCAL_EMBEDDING.matcher(chunk.embeddingModel()).matches()
                && lexicalScore == 0 && vectorScore < 0.20;
            if (score > MIN_SCORE && !weakLocalMatch) {
                ranked.add(new ScoredChunk(candidate, score));
            }
        }
        ranked.sort(Comparator.comparingDouble(ScoredChunk::score).reversed());

        // A rebuild, withdrawal or VIP restriction can commit while the embedding request is in flight.
        var selected = diversify(ranked, boundedLimit);
        if (selected.isEmpty()) return List.of();
        var ids = selected.stream().map(item -> item.indexed().chunk().knowledgeId()).distinct().toList();
        Map<String, KnowledgeBinding> bindings = new LinkedHashMap<>();
        documentRepository.findVisibleMatches(MediaStatus.PUBLISHED, mediaId, includeVip, ids)
            .forEach(binding -> bindings.put(binding.getKnowledgeId(), binding));
        return selected.stream()
            .filter(item -> bindings.containsKey(item.indexed().chunk().knowledgeId()))
            .map(item -> {
                VectorChunk chunk = item.indexed().chunk();
                KnowledgeBinding binding = bindings.get(chunk.knowledgeId());
                return new RagEvidence(
                    binding.getMediaId(),
                    binding.getMediaTitle(),
                    chunk.startSeconds(),
                    chunk.endSeconds(),
                    chunk.content(),
                    Math.round(item.score() * 10000.0) / 10000.0,
                    chunk.title(),
                    chunk.chunkType()
                );
            })
            .toList();
    }

    private Map<String, double[]> queryVectors(String query, List<IndexedChunk> candidates, boolean catalogSearch) {
        Map<String, double[]> vectors = new LinkedHashMap<>();
        Set<String> models = new HashSet<>();
        candidates.forEach(item -> models.add(item.chunk().embeddingModel()));
        if (!catalogSearch || models.stream().anyMatch(model -> !LOCAL_EMBEDDING.matcher(model).matches())) {
            try {
                addQueryVector(vectors, aiAgentClient.vectorize(List.of(query)));
            } catch (AiAgentClient.AgentUnavailableException ignored) {
                // Keyword matching remains available.
            }
        }
        if (catalogSearch) {
            for (String model : models) {
                var local = LOCAL_EMBEDDING.matcher(model);
                if (vectors.containsKey(model) || !local.matches()) {
                    continue;
                }
                int dimensions = Integer.parseInt(local.group(1));
                if (dimensions >= 128 && dimensions <= 4096) {
                    try {
                        addQueryVector(vectors, aiAgentClient.vectorizeLocal(List.of(query), dimensions));
                    } catch (AiAgentClient.AgentUnavailableException ignored) {
                        // Other vector spaces and keyword matches remain available.
                    }
                }
            }
        }
        return vectors;
    }

    private void addQueryVector(Map<String, double[]> vectors, AiAgentClient.AgentVectorizeResponse response) {
        if (response != null && response.model() != null && response.vectors() != null && !response.vectors().isEmpty()) {
            vectors.put(response.model(), toArray(response.vectors().get(0)));
        }
    }

    /**
     * Greedy selection that discounts a candidate by how much it repeats evidence that
     * is already selected (near-duplicate chunks, overlapping splits of one passage).
     */
    private List<ScoredChunk> diversify(List<ScoredChunk> ranked, int limit) {
        List<ScoredChunk> pool = new ArrayList<>(ranked.subList(0, Math.min(ranked.size(), Math.max(limit * 4, 24))));
        List<ScoredChunk> selected = new ArrayList<>();
        while (selected.size() < limit && !pool.isEmpty()) {
            ScoredChunk best = null;
            double bestValue = Double.NEGATIVE_INFINITY;
            for (ScoredChunk candidate : pool) {
                double redundancy = 0;
                for (ScoredChunk chosen : selected) {
                    redundancy = Math.max(redundancy, similarity(candidate.indexed(), chosen.indexed()));
                }
                double penalty = Math.max(0, (redundancy - REDUNDANCY_FLOOR) / (1 - REDUNDANCY_FLOOR));
                double value = candidate.score() * (1 - 0.5 * penalty);
                if (value > bestValue) {
                    bestValue = value;
                    best = candidate;
                }
            }
            selected.add(best);
            pool.remove(best);
        }
        return selected;
    }

    private double similarity(IndexedChunk left, IndexedChunk right) {
        double[] a = left.chunk().vector();
        double[] b = right.chunk().vector();
        if (a != null && b != null && a.length == b.length && a.length > 0
            && left.chunk().embeddingModel().equals(right.chunk().embeddingModel())) {
            return Math.max(0, cosine(a, b));
        }
        return LexicalScorer.jaccard(left.terms(), right.terms());
    }

    public String buildEvidenceContext(String query, int limit) {
        return formatEvidenceContext(retrieve(query, limit));
    }

    String formatEvidenceContext(List<RagEvidence> evidence) {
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
                .append(", 相关度=").append(String.format("%.3f", item.score()))
                .append("] ").append(item.content()).append("\n");
        }
        return context.toString();
    }

    public List<String> storySuggestions(String mediaId) {
        return documentRepository.findByMediaId(mediaId)
            .map(document -> stringListMetadata(readMetadata(document), "suggestedQuestions"))
            .orElse(List.of());
    }

    public String buildStoryEvidenceContext(String mediaId, String query, int limit) {
        return buildStoryEvidence(mediaId, query, limit).context();
    }

    /** Evidence for the playback-page story AI: prompt context plus clickable time citations. */
    public StoryEvidence buildStoryEvidence(String mediaId, String query, int limit) {
        KnowledgeDocumentEntity document = documentRepository.findByMediaId(mediaId)
            .orElseThrow(() -> new ResponseStatusException(
                HttpStatus.CONFLICT,
                "当前视频尚未完成 RAG 解析，剧情 AI 暂不可用"
            ));
        StoryEvidence result = buildStoryEvidence(document, query, limit);
        if (documentRepository.findByMediaId(mediaId).filter(current -> current.getId().equals(document.getId())).isEmpty()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "当前影片的知识版本已变更，请重新提问");
        }
        return result;
    }

    private StoryEvidence buildStoryEvidence(KnowledgeDocumentEntity document, String query, int limit) {
        StringBuilder context = new StringBuilder();
        context.append("当前视频：").append(document.getTitle()).append("\n");
        if (document.getDurationSeconds() > 0) {
            context.append("视频时长：").append(formatTimestamp(document.getDurationSeconds())).append("\n");
        }
        List<String> suggestedQuestions = stringListMetadata(readMetadata(document), "suggestedQuestions");
        var timestamp = StoryTimestamp.find(query);
        List<RagEvidence> evidence;
        if (timestamp.isPresent()) {
            int seconds = timestamp.getAsInt();
            double duration = document.getDurationSeconds();
            boolean outside = duration > 0 && seconds > Math.ceil(duration);
            double position = duration > 0 && seconds >= duration ? Math.max(0, duration - 0.001) : seconds;
            context.append("用户询问视频的 ").append(formatTimestamp(seconds)).append(" 附近。\n");
            evidence = outside ? List.of() : evidenceAtTime(document, position, limit);
            if (evidence.isEmpty()) {
                context.append(outside ? "所问时间超出本视频时长。\n" : "该时间没有可用的时间窗证据。\n");
                return new StoryEvidence(context.toString(), List.of(), suggestedQuestions);
            }
            context.append("下面是覆盖所问时间的证据。先使用最窄的片段描述，只在有证据时说明具体时刻。\n");
        } else {
            context.append("本地摘要：").append(document.getSummary()).append("\n")
                .append("本地完整梗概：").append(document.getPlot()).append("\n")
                .append("与问题最相关的当前视频证据（按相关度排序）：\n");
            evidence = retrieveForMedia(document.getMediaId(), query, limit);
        }
        if (evidence.isEmpty()) {
            context.append("没有额外命中片段，只能依据上面的摘要与梗概回答。\n");
            return new StoryEvidence(context.toString(), List.of(), suggestedQuestions);
        }

        List<AiCitation> citations = new ArrayList<>();
        // Only evidence close to the best timed hit is worth offering as a jump target.
        double citationFloor = evidence.stream()
            .filter(this::isTimedEvidence)
            .mapToDouble(RagEvidence::score)
            .max()
            .orElse(0) * 0.8;
        for (int index = 0; index < evidence.size(); index++) {
            RagEvidence item = evidence.get(index);
            boolean timed = isTimedEvidence(item);
            context.append(index + 1).append(". [");
            if (timed) {
                context.append(formatTimestamp(item.startSeconds())).append("-")
                    .append(formatTimestamp(item.endSeconds())).append("，");
            }
            context.append(chunkTypeLabel(item.chunkType()));
            if (StringUtils.hasText(item.title())) {
                context.append("《").append(item.title()).append("》");
            }
            context.append("，相关度=").append(String.format("%.3f", item.score())).append("] ")
                .append(item.content()).append("\n");
            // A chapter and the segment inside it start within moments of each other: cite once.
            if (timed && item.score() >= citationFloor && citations.size() < 3 && citations.stream().noneMatch(existing ->
                Math.abs(existing.startSeconds() - item.startSeconds()) < 3)) {
                citations.add(new AiCitation(
                    item.startSeconds(),
                    item.endSeconds(),
                    StringUtils.hasText(item.title()) ? item.title() : chunkTypeLabel(item.chunkType()),
                    item.score()
                ));
            }
        }
        return new StoryEvidence(context.toString(), citations, suggestedQuestions);
    }

    private List<RagEvidence> evidenceAtTime(KnowledgeDocumentEntity document, double seconds, int limit) {
        return chunkRepository.findByKnowledgeIdOrderBySequenceNumber(document.getId()).stream()
            .filter(chunk -> chunk.getStartSeconds() <= seconds && seconds < chunk.getEndSeconds())
            .map(chunk -> {
                String type = normalizeChunkType(chunk.getChunkType());
                double priority = switch (type) {
                    case CHUNK_SEGMENT -> 1.0;
                    case CHUNK_HIGHLIGHT -> 0.7;
                    case CHUNK_CHAPTER -> 0.5;
                    default -> 0.0;
                };
                return new RagEvidence(
                    document.getMediaId(), document.getTitle(), chunk.getStartSeconds(), chunk.getEndSeconds(),
                    chunk.getContent(), priority, chunk.getTitle(), type
                );
            })
            .filter(item -> item.score() > 0 && isTimedEvidence(item))
            .sorted(Comparator.comparingDouble(RagEvidence::score).reversed()
                .thenComparingDouble(item -> item.endSeconds() - item.startSeconds()))
            .limit(Math.max(1, Math.min(limit, 4)))
            .toList();
    }

    private boolean isTimedEvidence(RagEvidence item) {
        return item.endSeconds() > item.startSeconds()
            && !CHUNK_SUMMARY.equals(item.chunkType())
            && !CHUNK_PLOT.equals(item.chunkType());
    }

    // -------------------------------------------------------------------- index

    private List<IndexedChunk> currentIndex(Set<String> knowledgeIds) {
        IndexSnapshot current = snapshot;
        if (current != null
            && current.knowledgeIds().containsAll(knowledgeIds)
            && current.loadedAt().plus(INDEX_TTL).isAfter(Instant.now())) {
            return current.chunks();
        }
        List<VectorChunk> chunks = chunkRepository.findAll().stream()
            .map(chunk -> new VectorChunk(
                chunk.getKnowledgeId(),
                chunk.getStartSeconds(),
                chunk.getEndSeconds(),
                chunk.getTitle(),
                normalizeChunkType(chunk.getChunkType()),
                chunk.getContent(),
                readStringList(chunk.getKeywordsJson()),
                readVector(chunk.getEmbeddingJson()),
                chunk.getEmbeddingModel()
            ))
            .toList();
        List<IndexedChunk> indexed = chunks.stream()
            .map(chunk -> new IndexedChunk(
                chunk,
                LexicalScorer.terms(chunk.title() + " " + chunk.content() + " " + String.join(" ", chunk.keywords()))
            ))
            .toList();
        // A replacement creates a new knowledge ID. Binding and title edits leave chunk data intact.
        Set<String> loadedIds = new HashSet<>(knowledgeIds);
        chunks.forEach(chunk -> loadedIds.add(chunk.knowledgeId()));
        snapshot = new IndexSnapshot(Set.copyOf(loadedIds), Instant.now(), indexed);
        return indexed;
    }

    // ------------------------------------------------------------------ helpers

    private IngestedKnowledge describe(KnowledgeDocumentEntity document, int chunkCount, boolean reused) {
        Map<String, Object> metadata = readMetadata(document);
        return new IngestedKnowledge(
            document.getId(),
            document.getSummary(),
            chunkCount,
            document.getEmbeddingModel(),
            document.getEmbeddingDimensions(),
            intMetadata(metadata, "sampledFrames"),
            booleanMetadata(metadata, "audioTrackPresent"),
            intMetadata(metadata, "audioSummarySegments"),
            String.valueOf(metadata.getOrDefault("audioSummaryModel", "")),
            intMetadata(metadata, "segmentCount"),
            document.getDurationSeconds(),
            reused,
            new AiMetadataSuggestion(
                String.valueOf(metadata.getOrDefault("suggestedTitle", "")),
                document.getSummary(),
                document.getPlot(),
                stringListMetadata(metadata, "genres"),
                stringListMetadata(metadata, "tags"),
                stringListMetadata(metadata, "characters"),
                stringListMetadata(metadata, "safetyNotes")
            )
        );
    }

    private Map<String, Object> readMetadata(KnowledgeDocumentEntity document) {
        if (!StringUtils.hasText(document.getMetadataJson())) {
            return Map.of();
        }
        try {
            return objectMapper.readValue(document.getMetadataJson(), new TypeReference<>() {});
        } catch (Exception exception) {
            return Map.of();
        }
    }

    private String normalizeChunkType(String chunkType) {
        if (!StringUtils.hasText(chunkType)) {
            return CHUNK_CHAPTER;
        }
        String normalized = chunkType.trim().toLowerCase();
        return normalized.length() > 24 ? normalized.substring(0, 24) : normalized;
    }

    private String chunkTypeLabel(String chunkType) {
        if (chunkType == null) {
            return "片段";
        }
        return switch (chunkType) {
            case CHUNK_SUMMARY -> "摘要";
            case CHUNK_PLOT -> "梗概";
            case CHUNK_CHAPTER -> "章节";
            case CHUNK_HIGHLIGHT -> "看点";
            default -> "片段";
        };
    }

    static String formatTimestamp(double seconds) {
        long total = Math.max(0, Math.round(seconds));
        long hours = total / 3600;
        long minutes = (total % 3600) / 60;
        long secs = total % 60;
        return hours > 0
            ? String.format("%d:%02d:%02d", hours, minutes, secs)
            : String.format("%02d:%02d", minutes, secs);
    }

    private double cosine(double[] left, double[] right) {
        if (left.length != right.length || left.length == 0) {
            return -1;
        }
        double dot = 0;
        double leftNorm = 0;
        double rightNorm = 0;
        for (int index = 0; index < left.length; index++) {
            dot += left[index] * right[index];
            leftNorm += left[index] * left[index];
            rightNorm += right[index] * right[index];
        }
        return leftNorm == 0 || rightNorm == 0 ? -1 : dot / Math.sqrt(leftNorm * rightNorm);
    }

    private double[] toArray(List<Double> values) {
        double[] array = new double[values.size()];
        for (int index = 0; index < array.length; index++) {
            Double value = values.get(index);
            array[index] = value == null ? 0 : value;
        }
        return array;
    }

    private double[] readVector(String json) {
        try {
            return objectMapper.readValue(json, double[].class);
        } catch (Exception exception) {
            return new double[0];
        }
    }

    private List<String> readStringList(String json) {
        if (!StringUtils.hasText(json)) {
            return List.of();
        }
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

    private String truncate(String value, int maxLength) {
        if (value == null) {
            return "";
        }
        return value.length() <= maxLength ? value : value.substring(0, maxLength);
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

    private List<String> stringListMetadata(Map<String, Object> metadata, String key) {
        if (!(metadata.get(key) instanceof List<?> values)) {
            return List.of();
        }
        return values.stream()
            .filter(value -> value != null && StringUtils.hasText(value.toString()))
            .map(value -> value.toString().trim())
            .toList();
    }

    private double doubleValue(Object value) {
        return value instanceof Number number ? number.doubleValue() : 0;
    }

    private String newKnowledgeId() {
        return "kb-" + UUID.randomUUID().toString().replace("-", "");
    }

    private String newChunkId() {
        return "chunk-" + UUID.randomUUID().toString().replace("-", "");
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
        String audioSummaryModel,
        int segmentCount,
        double durationSeconds,
        boolean reused,
        AiMetadataSuggestion suggestion
    ) {
    }

    public record RagEvidence(
        String mediaId,
        String mediaTitle,
        double startSeconds,
        double endSeconds,
        String content,
        double score,
        String title,
        String chunkType
    ) {
    }

    public record StoryEvidence(String context, List<AiCitation> citations, List<String> suggestedQuestions) {
    }

    private record VectorChunk(
        String knowledgeId,
        double startSeconds,
        double endSeconds,
        String title,
        String chunkType,
        String content,
        List<String> keywords,
        double[] vector,
        String embeddingModel
    ) {
    }

    private record IndexedChunk(VectorChunk chunk, Set<String> terms) {
    }

    private record IndexSnapshot(Set<String> knowledgeIds, Instant loadedAt, List<IndexedChunk> chunks) {
    }

    private record ScoredChunk(IndexedChunk indexed, double score) {
    }
}
