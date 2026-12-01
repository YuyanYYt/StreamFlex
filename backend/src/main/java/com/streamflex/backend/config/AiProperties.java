package com.streamflex.backend.config;

import java.util.Locale;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;

@Component
@ConfigurationProperties(prefix = "streamflex.ai")
public class AiProperties {

    private boolean enabled;
    private String baseUrl = "https://api.openai.com/v1";
    private String chatUrl = "";
    private String apiKey = "";
    private String model = "doubao-seed-evolving";
    private String agentUrl = "http://127.0.0.1:8090";
    private String agentToken = "";
    private String systemPrompt = "";
    private double temperature = 0.7;
    private int readTimeoutSeconds = 45;
    private int storyReadTimeoutSeconds = 1800;
    private int maxConcurrentRequests = 12;
    private double videoAnalysisFps = 0.5;
    private long maxInlineVideoBytes = 20 * 1024 * 1024L;
    private int indexTimeoutMinutes = 90;
    private long indexPollIntervalMillis = 1500;

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public String getBaseUrl() {
        return baseUrl;
    }

    public void setBaseUrl(String baseUrl) {
        this.baseUrl = baseUrl;
    }

    public String getChatUrl() {
        return chatUrl;
    }

    public void setChatUrl(String chatUrl) {
        this.chatUrl = chatUrl;
    }

    public String getApiKey() {
        return apiKey;
    }

    public void setApiKey(String apiKey) {
        this.apiKey = apiKey;
    }

    public String getModel() {
        return model;
    }

    public void setModel(String model) {
        this.model = model;
    }

    public String getAgentUrl() {
        return agentUrl;
    }

    public void setAgentUrl(String agentUrl) {
        this.agentUrl = agentUrl;
    }

    public String getAgentToken() {
        return agentToken;
    }

    public void setAgentToken(String agentToken) {
        this.agentToken = agentToken;
    }

    public String getSystemPrompt() {
        return systemPrompt;
    }

    public void setSystemPrompt(String systemPrompt) {
        this.systemPrompt = systemPrompt;
    }

    public double getTemperature() {
        return temperature;
    }

    public void setTemperature(double temperature) {
        this.temperature = temperature;
    }

    public int getStoryReadTimeoutSeconds() {
        return storyReadTimeoutSeconds;
    }

    public void setStoryReadTimeoutSeconds(int seconds) {
        this.storyReadTimeoutSeconds = seconds;
    }

    public int getReadTimeoutSeconds() {
        return readTimeoutSeconds;
    }

    public void setReadTimeoutSeconds(int readTimeoutSeconds) {
        this.readTimeoutSeconds = readTimeoutSeconds;
    }

    public int getMaxConcurrentRequests() {
        return maxConcurrentRequests;
    }

    public void setMaxConcurrentRequests(int maxConcurrentRequests) {
        this.maxConcurrentRequests = maxConcurrentRequests;
    }

    public double getVideoAnalysisFps() {
        return videoAnalysisFps;
    }

    public void setVideoAnalysisFps(double videoAnalysisFps) {
        this.videoAnalysisFps = videoAnalysisFps;
    }

    public long getMaxInlineVideoBytes() {
        return maxInlineVideoBytes;
    }

    public void setMaxInlineVideoBytes(long maxInlineVideoBytes) {
        this.maxInlineVideoBytes = maxInlineVideoBytes;
    }

    public int getIndexTimeoutMinutes() {
        return indexTimeoutMinutes;
    }

    public void setIndexTimeoutMinutes(int indexTimeoutMinutes) {
        this.indexTimeoutMinutes = indexTimeoutMinutes;
    }

    public long getIndexPollIntervalMillis() {
        return indexPollIntervalMillis;
    }

    public void setIndexPollIntervalMillis(long indexPollIntervalMillis) {
        this.indexPollIntervalMillis = indexPollIntervalMillis;
    }

    public boolean isConfigured() {
        return enabled
            && StringUtils.hasText(agentUrl);
    }

    public String resolveBaseUrl() {
        if (StringUtils.hasText(baseUrl)) {
            return trimTrailingSlash(baseUrl.trim());
        }

        if (!StringUtils.hasText(chatUrl)) {
            return "";
        }

        String normalized = chatUrl.trim();
        String normalizedLowerCase = normalized.toLowerCase(Locale.ROOT);
        String chatCompletionsSuffix = "/chat/completions";
        if (normalizedLowerCase.endsWith(chatCompletionsSuffix)) {
            normalized = normalized.substring(0, normalized.length() - chatCompletionsSuffix.length());
        }
        return trimTrailingSlash(normalized);
    }

    private String trimTrailingSlash(String value) {
        String normalized = value;
        while (normalized.endsWith("/")) {
            normalized = normalized.substring(0, normalized.length() - 1);
        }
        return normalized;
    }
}
