package com.streamflex.backend.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "streamflex.storage")
public record StorageProperties(String rootPath) {
}
