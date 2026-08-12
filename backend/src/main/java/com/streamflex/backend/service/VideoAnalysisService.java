package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.config.StorageProperties;
import com.streamflex.backend.dto.MediaAnalysisResponse;
import com.streamflex.backend.model.MediaAnalysisEntity;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.repository.MediaAnalysisRepository;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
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
    private final StorageProperties storageProperties;
    private final ObjectMapper objectMapper;
    private final ThreadPoolTaskExecutor executor;

    public VideoAnalysisService(
        MediaAnalysisRepository analysisRepository,
        ContentService contentService,
        AiAgentClient aiAgentClient,
        AiProperties aiProperties,
        StorageProperties storageProperties,
        ObjectMapper objectMapper,
        @Qualifier("videoAnalysisExecutor") ThreadPoolTaskExecutor executor
    ) {
        this.analysisRepository = analysisRepository;
        this.contentService = contentService;
        this.aiAgentClient = aiAgentClient;
        this.aiProperties = aiProperties;
        this.storageProperties = storageProperties;
        this.objectMapper = objectMapper;
        this.executor = executor;
    }

    public MediaAnalysisResponse queue(String mediaId) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "请先配置 ARK_API_KEY 并启动 Python AI Agent");
        }
        MediaItem media = contentService.requireMedia(mediaId);
        MediaAnalysisEntity analysis = analysisRepository.findById(mediaId)
            .orElseGet(() -> new MediaAnalysisEntity(mediaId));
        analysis.markQueued();
        analysisRepository.save(analysis);
        try {
            executor.execute(() -> analyze(media));
        } catch (RejectedExecutionException exception) {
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
        analysisRepository.save(analysis);

        try {
            Source source = resolveSource(media.videoUrl());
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

    private Source resolveSource(String videoUrl) {
        if (videoUrl.startsWith("http://") || videoUrl.startsWith("https://")) {
            return new Source(videoUrl, "");
        }

        Path resolved;
        if (videoUrl.startsWith("/uploads/videos/")) {
            String filename = videoUrl.substring("/uploads/videos/".length());
            resolved = Paths.get(storageProperties.rootPath()).toAbsolutePath().normalize()
                .resolve("videos")
                .resolve(filename)
                .normalize();
        } else if (videoUrl.startsWith("/media/")) {
            String relative = videoUrl.substring(1);
            Path backendRelative = Paths.get("src/main/resources/static").resolve(relative).toAbsolutePath().normalize();
            Path rootRelative = Paths.get("backend/src/main/resources/static").resolve(relative).toAbsolutePath().normalize();
            resolved = Files.exists(backendRelative) ? backendRelative : rootRelative;
        } else {
            resolved = Paths.get(videoUrl).toAbsolutePath().normalize();
        }
        if (!Files.isRegularFile(resolved)) {
            throw new IllegalArgumentException("找不到本地视频文件：" + videoUrl);
        }
        return new Source("", resolved.toString());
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

    private record Source(String remoteUrl, String localPath) {
    }
}
