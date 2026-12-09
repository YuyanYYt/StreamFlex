package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.MediaAnalysisResponse;
import com.streamflex.backend.model.MediaAnalysisEntity;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.repository.MediaAnalysisRepository;
import java.util.List;
import java.util.concurrent.RejectedExecutionException;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.HttpStatus;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class VideoAnalysisService {

    private final MediaAnalysisRepository analysisRepository;
    private final ContentService contentService;
    private final AiAgentClient aiAgentClient;
    private final AiProperties aiProperties;
    private final MediaSourceResolver mediaSourceResolver;
    private final ObjectMapper objectMapper;
    private final ThreadPoolTaskExecutor executor;

    public VideoAnalysisService(
        MediaAnalysisRepository analysisRepository,
        ContentService contentService,
        AiAgentClient aiAgentClient,
        AiProperties aiProperties,
        MediaSourceResolver mediaSourceResolver,
        ObjectMapper objectMapper,
        @Qualifier("videoAnalysisExecutor") ThreadPoolTaskExecutor executor
    ) {
        this.analysisRepository = analysisRepository;
        this.contentService = contentService;
        this.aiAgentClient = aiAgentClient;
        this.aiProperties = aiProperties;
        this.mediaSourceResolver = mediaSourceResolver;
        this.objectMapper = objectMapper;
        this.executor = executor;
    }

    private final java.util.Set<String> runningMedia = java.util.concurrent.ConcurrentHashMap.newKeySet();

    public synchronized MediaAnalysisResponse queue(String mediaId) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "请先配置 ARK_API_KEY 并启动 Python AI Agent");
        }
        MediaItem media = contentService.requireMedia(mediaId);
        MediaAnalysisEntity analysis = analysisRepository.findById(mediaId)
            .orElseGet(() -> new MediaAnalysisEntity(mediaId));
        if (runningMedia.contains(mediaId)) {
            return toResponse(analysis);
        }
        analysis.markQueued();
        analysis = analysisRepository.save(analysis);
        try {
            runningMedia.add(mediaId);
            executor.execute(() -> {
                try {
                    analyze(media);
                } finally {
                    runningMedia.remove(mediaId);
                }
            });
        } catch (RejectedExecutionException exception) {
            runningMedia.remove(mediaId);
            analysis.markFailed("视频分析队列已满");
            analysisRepository.save(analysis);
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "视频分析队列已满，请稍后重试");
        }
        return toResponse(analysis);
    }

    public MediaAnalysisResponse get(String mediaId) {
        contentService.requireMedia(mediaId);
        return analysisRepository.findById(mediaId)
            .map(this::toResponse)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "该影片尚未执行 AI 分析"));
    }

    public String getSummaryOrDefault(String mediaId, String fallback) {
        return analysisRepository.findById(mediaId)
            .filter(item -> item.getStatus().name().equals("COMPLETED"))
            .map(MediaAnalysisEntity::getSummary)
            .filter(StringUtils::hasText)
            .orElse(fallback);
    }

    public void delete(String mediaId) {
        analysisRepository.deleteById(mediaId);
    }

    private void analyze(MediaItem media) {
        MediaAnalysisEntity analysis = analysisRepository.findById(media.id())
            .orElseGet(() -> new MediaAnalysisEntity(media.id()));
        analysis.markProcessing();
        analysis = analysisRepository.save(analysis);

        try {
            MediaSourceResolver.Source source = mediaSourceResolver.resolve(media.videoUrl());
            AiAgentClient.AgentVideoAnalysisResponse response = aiAgentClient.analyzeVideo(
                new AiAgentClient.AgentVideoAnalysisRequest(
                    media.id(),
                    media.title(),
                    media.description(),
                    source.remoteUrl(),
                    source.localPath(),
                    aiProperties.getVideoAnalysisFps()
                )
            );
            analysis.markCompleted(
                response.summary(),
                response.plot(),
                objectMapper.writeValueAsString(response.genres()),
                objectMapper.writeValueAsString(response.tags()),
                objectMapper.writeValueAsString(response.characters()),
                objectMapper.writeValueAsString(response.safetyNotes()),
                response.model(),
                response.samplingMode(),
                response.sampledFrames()
            );
        } catch (Exception exception) {
            String message = exception.getMessage() == null ? exception.getClass().getSimpleName() : exception.getMessage();
            analysis.markFailed(message.substring(0, Math.min(message.length(), 1000)));
        }
        analysisRepository.save(analysis);
    }

    private MediaAnalysisResponse toResponse(MediaAnalysisEntity entity) {
        return new MediaAnalysisResponse(
            entity.getMediaId(),
            entity.getStatus().name(),
            entity.getSummary(),
            entity.getPlot(),
            readStringList(entity.getGenresJson()),
            readStringList(entity.getTagsJson()),
            readStringList(entity.getCharactersJson()),
            readStringList(entity.getSafetyNotesJson()),
            entity.getModel(),
            entity.getSamplingMode(),
            entity.getSampledFrames(),
            entity.getErrorMessage(),
            entity.getUpdatedAt().toString()
        );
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
}
