package com.streamflex.backend.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiCitation;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.server.ResponseStatusException;

@Component
public class AiAgentClient {

    private final RestClient restClient;
    private final RestClient storyRestClient;
    private final RestClient jobRestClient;
    private static final Logger log = LoggerFactory.getLogger(AiAgentClient.class);
    private final Semaphore interactiveSlots;
    private final Semaphore storySlots;
    private final Semaphore indexingSlots;
    private final ObjectMapper objectMapper;

    public AiAgentClient(AiProperties properties, ObjectMapper objectMapper) {
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        requestFactory.setConnectTimeout(Duration.ofSeconds(3));
        requestFactory.setReadTimeout(Duration.ofSeconds(Math.max(5, properties.getReadTimeoutSeconds())));

        RestClient.Builder builder = RestClient.builder()
            .baseUrl(properties.getAgentUrl())
            .requestFactory(requestFactory);
        if (StringUtils.hasText(properties.getAgentToken())) {
            builder.defaultHeader("X-Agent-Token", properties.getAgentToken());
        }
        this.restClient = builder.build();
        // Submission, status and cancellation are control requests, not long model calls.
        var jobs = new SimpleClientHttpRequestFactory();
        jobs.setConnectTimeout(Duration.ofSeconds(3));
        jobs.setReadTimeout(Duration.ofSeconds(10));
        this.jobRestClient = builder.requestFactory(jobs).build();
        SimpleClientHttpRequestFactory storyFactory = new SimpleClientHttpRequestFactory();
        storyFactory.setConnectTimeout(Duration.ofSeconds(3));
        storyFactory.setReadTimeout(Duration.ofSeconds(Math.max(5, properties.getStoryReadTimeoutSeconds())));
        this.storyRestClient = builder.requestFactory(storyFactory).build();
        int capacity = Math.max(1, properties.getMaxConcurrentRequests());
        int reserved = Math.max(1, capacity / 4);
        this.interactiveSlots = new Semaphore(Math.max(1, capacity - 2 * reserved), true);
        this.storySlots = capacity >= 2 ? new Semaphore(reserved, true) : interactiveSlots;
        this.indexingSlots = capacity >= 3 ? new Semaphore(reserved, true) : interactiveSlots;
        this.objectMapper = objectMapper;
    }

    public AgentChatResponse chat(String systemPrompt, List<AgentChatMessage> messages) {
        return execute(interactiveSlots, "/v1/chat", new AgentChatRequest(systemPrompt, messages), AgentChatResponse.class);
    }

    public AgentStoryResponse storyChat(AgentStoryRequest request) {
        return execute(storySlots, "/v1/story-chat", request, AgentStoryResponse.class);
    }

    public AgentVideoAnalysisResponse analyzeVideo(AgentVideoAnalysisRequest request) {
        return execute(indexingSlots, "/v1/analyze-video", request, AgentVideoAnalysisResponse.class);
    }

    public byte[] videoPoster(AgentPosterRequest request) {
        return execute(indexingSlots, "/video/poster", request, byte[].class);
    }

    public record AgentPosterRequest(String localPath, String videoUrl, String sourceSha256,
                                     String summary, List<AgentVideoHighlight> highlights,
                                     List<AgentVideoChapter> chapters) {}

    public AgentRecommendationResponse recommend(AgentRecommendationRequest request) {
        return execute(interactiveSlots, "/v1/recommend", request, AgentRecommendationResponse.class);
    }

    public AgentVectorizeResponse vectorize(List<String> texts) {
        return execute(interactiveSlots, "/v1/vectorize", new AgentVectorizeRequest(texts, null), AgentVectorizeResponse.class);
    }

    public AgentVectorizeResponse vectorizeLocal(List<String> texts, int dimensions) {
        return execute(interactiveSlots, "/v1/vectorize", new AgentVectorizeRequest(texts, dimensions), AgentVectorizeResponse.class);
    }

    /** Queues understanding, chunking and embedding of one video on the agent. */
    private record IndexCapabilities(boolean candidatePublication, boolean cancellation) {}

    /** Older agents activate evidence during submission. Never send them a candidate job. */
    public void requireCandidateProtocol() {
        try {
            var capabilities = jobRestClient.get().uri("/v1/index-jobs/capabilities").retrieve().body(IndexCapabilities.class);
            if (capabilities != null && capabilities.candidatePublication() && capabilities.cancellation()) return;
        } catch (RestClientException exception) {
            log.warn("Index protocol check failed ({})", exception.getClass().getSimpleName());
        }
        throw new AgentUnavailableException("AI Agent 未确认支持候选发布和取消，请检查服务版本");
    }

    public AgentIndexJobResponse cancelIndexJob(String jobId) {
        return cancel("/v1/index-jobs/{jobId}/cancel", jobId);
    }

    public AgentIndexJobResponse cancelStoryIndexJob(String jobId) {
        return cancel("/v1/story-index-jobs/{jobId}/cancel", jobId);
    }

    private AgentIndexJobResponse cancel(String path, String jobId) {
        try {
            return jobRestClient.post().uri(path, jobId).retrieve().body(AgentIndexJobResponse.class);
        } catch (RestClientException exception) {
            throw new AgentUnavailableException("AI Agent 暂时无法确认停止");
        }
    }

    public AgentIndexJobResponse submitIndexJob(AgentIndexVideoRequest request) {
        return verifySubmission(request.clientJobId(),
            execute(indexingSlots, "/v1/index-jobs", request, AgentIndexJobResponse.class));
    }

    public AgentIndexJobResponse submitStoryIndexJob(AgentStoryIndexRequest request) {
        return verifySubmission(request.clientJobId(),
            execute(indexingSlots, "/v1/story-index-jobs", request, AgentIndexJobResponse.class));
    }

    private AgentIndexJobResponse verifySubmission(String key, AgentIndexJobResponse response) {
        if (key != null && !key.equals(response.jobId())) {
            throw new AgentUnavailableException("AI Agent 返回了不匹配的任务号");
        }
        return response;
    }

    /** Polls an index job. Cheap, so it does not occupy a model request slot. */
    public AgentIndexJobResponse getIndexJob(String jobId) {
        return getIndexJob("/v1/index-jobs/{jobId}", jobId);
    }

    public AgentIndexJobResponse getStoryIndexJob(String jobId) {
        return getIndexJob("/v1/story-index-jobs/{jobId}", jobId);
    }

    private AgentIndexJobResponse getIndexJob(String path, String jobId) {
        try {
            AgentIndexJobResponse response = jobRestClient.get()
                .uri(path, jobId)
                .retrieve()
                .body(AgentIndexJobResponse.class);
            if (response == null) {
                throw new AgentUnavailableException("AI Agent 返回空响应");
            }
            return response;
        } catch (AgentUnavailableException exception) {
            throw exception;
        } catch (RestClientResponseException exception) {
            if (exception.getStatusCode().value() == 404 || exception.getStatusCode().value() == 409) {
                throw new AgentJobLostException(extractAgentError(exception));
            }
            throw new AgentUnavailableException(extractAgentError(exception));
        } catch (Exception exception) {
            log.warn("AI Agent transport failed for {}", path, exception);
            throw new AgentUnavailableException("AI Agent 暂时不可用");
        }
    }

    private <T> T execute(Semaphore requestSlots, String path, Object request, Class<T> responseType) {
        boolean acquired = false;
        try {
            acquired = requestSlots.tryAcquire(2, TimeUnit.SECONDS);
            if (!acquired) {
                throw new AgentUnavailableException("AI 请求繁忙，请稍后重试");
            }
            RestClient client = request instanceof AgentStoryRequest ? storyRestClient
                : (responseType == AgentIndexJobResponse.class || request instanceof AgentPosterRequest) ? jobRestClient : restClient;
            T response = client.post()
                .uri(path)
                .body(request)
                .retrieve()
                .body(responseType);
            if (response == null) {
                throw new AgentUnavailableException("AI Agent 返回空响应");
            }
            return response;
        } catch (AgentUnavailableException exception) {
            throw exception;
        } catch (RestClientResponseException exception) {
            if ((request instanceof AgentChatRequest || request instanceof AgentStoryRequest)
                && exception.getStatusCode().value() == HttpStatus.TOO_MANY_REQUESTS.value()) {
                HttpHeaders headers = exception.getResponseHeaders();
                String retryAfter = headers == null ? null : headers.getFirst(HttpHeaders.RETRY_AFTER);
                throw new ChatRateLimitedException(extractAgentError(exception), retryAfter);
            }
            if ((request instanceof AgentChatRequest || request instanceof AgentStoryRequest)
                && (exception.getStatusCode().value() == 400 || exception.getStatusCode().value() == 422)) {
                throw new ResponseStatusException(exception.getStatusCode(), "AI 请求参数不正确");
            }
            if (request instanceof AgentStoryRequest && exception.getStatusCode().value() == 409) {
                throw new StoryIndexNotReadyException(extractAgentError(exception));
            }
            throw new AgentUnavailableException(extractAgentError(exception));
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new AgentUnavailableException("AI Agent 请求被中断");
        } catch (Exception exception) {
            log.warn("AI Agent transport failed for {}", path, exception);
            throw new AgentUnavailableException("AI Agent 暂时不可用");
        } finally {
            if (acquired) {
                requestSlots.release();
            }
        }
    }

    private String extractAgentError(RestClientResponseException exception) {
        try {
            Map<?, ?> payload = objectMapper.readValue(exception.getResponseBodyAsString(), Map.class);
            Object detail = payload.get("detail");
            if (detail instanceof String text && StringUtils.hasText(text)) {
                return text;
            }
        } catch (Exception ignored) {
            // Agent 未返回标准 JSON 时保留 HTTP 状态。
        }
        return "AI Agent 调用失败（HTTP " + exception.getStatusCode().value() + "）";
    }

    public record AgentChatMessage(String role, String content) {
    }

    public record AgentStoryRequest(
        String mediaId, String title, String localPath, String videoUrl, Integer anchorSeconds, List<AgentChatMessage> messages,
        String playbackDigest, String runId, String sourceSha256, String evidenceVersion
    ) {
        public AgentStoryRequest(String mediaId, String title, String localPath, String videoUrl, Integer anchorSeconds,
                                 List<AgentChatMessage> messages, String playbackDigest, String runId) {
            this(mediaId, title, localPath, videoUrl, anchorSeconds, messages, playbackDigest, runId, null, null);
        }
    }

    public record AgentStoryResponse(String reply, String model, List<AiCitation> citations) {}

    public record AgentStoryIndexRequest(String title, String localPath, String videoUrl, boolean force,
                                         String clientJobId, Long timeoutSeconds, String sourceSha256, String evidenceVersion) {
        public AgentStoryIndexRequest(String title, String localPath, String videoUrl, boolean force) {
            this(title, localPath, videoUrl, force, null, null, null, null);
        }
    }

    public record AgentChatRequest(String systemPrompt, List<AgentChatMessage> messages) {
    }

    public record AgentChatResponse(String reply, String model) {
    }

    public record AgentVideoAnalysisRequest(
        String mediaId,
        String title,
        String description,
        String videoUrl,
        String localPath,
        double fps
    ) {
    }

    public record AgentVideoAnalysisResponse(
        String summary,
        String plot,
        List<String> genres,
        List<String> tags,
        List<String> characters,
        List<String> safetyNotes,
        List<AgentVideoChapter> chapters,
        int audioSummarySegmentCount,
        boolean audioTrackPresent,
        String audioSummaryModel,
        String model,
        String samplingMode,
        int sampledFrames
    ) {
    }

    public record AgentVideoChapter(
        double startSeconds,
        double endSeconds,
        String title,
        String summary
    ) {
    }

    public record AgentRecommendationCandidate(
        String id,
        String title,
        String type,
        List<String> genres,
        List<String> tags,
        String description,
        double rating,
        double rankScore
    ) {
    }

    public record AgentRecommendationRequest(
        String currentMediaId,
        String currentTitle,
        List<String> preferredGenres,
        List<String> preferredTags,
        List<String> recentMediaIds,
        List<AgentRecommendationCandidate> candidates,
        int limit
    ) {
    }

    public record AgentRecommendationResponse(List<String> mediaIds, String reason, String model) {
    }

    public record AgentVectorizeRequest(List<String> texts, Integer localDimensions) {
    }

    public record AgentVectorizeResponse(List<List<Double>> vectors, String model, int dimensions) {
    }

    public record AgentIndexVideoRequest(
        String knowledgeId,
        String title,
        String description,
        String videoUrl,
        String localPath,
        double fps,
        String evidenceVersion,
        String sourceSha256,
        String clientJobId,
        Long timeoutSeconds
    ) {
        public AgentIndexVideoRequest(String knowledgeId, String title, String description, String videoUrl, String localPath,
                                      double fps, String evidenceVersion) {
            this(knowledgeId, title, description, videoUrl, localPath, fps, evidenceVersion, null, null, null);
        }

        public AgentIndexVideoRequest(String knowledgeId, String title, String description, String videoUrl, String localPath, double fps) {
            this(knowledgeId, title, description, videoUrl, localPath, fps, "");
        }
    }

    public record AgentIndexJobResponse(
        String jobId,
        String status,
        String stage,
        int progress,
        String message,
        String error,
        AgentIndexVideoResponse result,
        String sourceSha256,
        String evidenceVersion
    ) {
        public AgentIndexJobResponse(String jobId, String status, String stage, int progress,
                                     String message, String error, AgentIndexVideoResponse result) {
            this(jobId, status, stage, progress, message, error, result, null, null);
        }


        public boolean succeeded() {
            return "SUCCEEDED".equals(status);
        }

        public boolean failed() {
            return "FAILED".equals(status) || "CANCELLED".equals(status);
        }
    }

    public record AgentIndexVideoResponse(
        String suggestedTitle,
        String summary,
        String plot,
        List<String> genres,
        List<String> tags,
        List<String> characters,
        List<String> safetyNotes,
        List<AgentVideoChapter> chapters,
        List<AgentVideoHighlight> highlights,
        List<String> suggestedQuestions,
        List<AgentIndexedChunk> chunks,
        double durationSeconds,
        int segmentCount,
        int audioSummarySegmentCount,
        boolean audioTrackPresent,
        String audioSummaryModel,
        String model,
        String samplingMode,
        int sampledFrames,
        String embeddingModel,
        int embeddingDimensions,
        boolean multimodalEmbedding,
        String pipelineVersion
    ) {
    }

    public record AgentVideoHighlight(
        double startSeconds,
        double endSeconds,
        String title,
        String reason,
        boolean posterCandidate
    ) {
        public AgentVideoHighlight(double startSeconds, double endSeconds, String title, String reason) {
            this(startSeconds, endSeconds, title, reason, false);
        }
    }

    public record AgentIndexedChunk(
        String chunkType,
        String title,
        double startSeconds,
        double endSeconds,
        String content,
        List<String> keywords,
        List<Double> vector
    ) {
    }

    public static class AgentUnavailableException extends RuntimeException {

        public AgentUnavailableException(String message) {
            super(message);
        }
    }

    private static class ChatRateLimitedException extends ResponseStatusException {
        private final HttpHeaders headers = new HttpHeaders();

        ChatRateLimitedException(String message, String retryAfter) {
            super(HttpStatus.TOO_MANY_REQUESTS, message);
            if (StringUtils.hasText(retryAfter)) {
                headers.set(HttpHeaders.RETRY_AFTER, retryAfter);
            }
        }

        @Override
        public HttpHeaders getHeaders() {
            return headers;
        }
    }

    public static class StoryIndexNotReadyException extends AgentUnavailableException {
        public StoryIndexNotReadyException(String message) {
            super(message);
        }
    }

    /** The agent no longer knows the job, typically because it was restarted. */
    public static class AgentJobLostException extends AgentUnavailableException {

        public AgentJobLostException(String message) {
            super(message);
        }
    }
}
