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
    private String model = "gpt-4o-mini";
    private String systemPrompt = "";
    private double temperature = 0.7;
    private int readTimeoutSeconds = 45;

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

    public int getReadTimeoutSeconds() {
        return readTimeoutSeconds;
    }

    public void setReadTimeoutSeconds(int readTimeoutSeconds) {
        this.readTimeoutSeconds = readTimeoutSeconds;
    }

    public boolean isConfigured() {
        return enabled
            && StringUtils.hasText(resolveBaseUrl())
            && StringUtils.hasText(model);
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
