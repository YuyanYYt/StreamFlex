package com.streamflex.backend.service;

import com.streamflex.backend.config.RedisFeatureProperties;
import java.time.Duration;
import java.util.Optional;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

@Service
public class RedisSupportService {

    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;
    private final RedisFeatureProperties properties;

    public RedisSupportService(
        ObjectProvider<StringRedisTemplate> redisTemplateProvider,
        RedisFeatureProperties properties
    ) {
        this.redisTemplateProvider = redisTemplateProvider;
        this.properties = properties;
    }

    public Optional<String> get(String key) {
        if (!properties.isEnabled()) {
            return Optional.empty();
        }
        try {
            return Optional.ofNullable(template().opsForValue().get(resolveKey(key)));
        } catch (Exception exception) {
            return Optional.empty();
        }
    }

    public void set(String key, String value, Duration ttl) {
        if (!properties.isEnabled()) {
            return;
        }
        try {
            template().opsForValue().set(resolveKey(key), value, ttl);
        } catch (Exception ignored) {
            // Redis 故障时数据库仍是最终数据源。
        }
    }

    public void delete(String key) {
        if (!properties.isEnabled()) {
            return;
        }
        try {
            template().delete(resolveKey(key));
        } catch (Exception ignored) {
            // 缓存删除失败不影响主事务。
        }
    }

    public Optional<Long> increment(String key, Duration ttl) {
        if (!properties.isEnabled()) {
            return Optional.empty();
        }
        try {
            String resolved = resolveKey(key);
            Long value = template().opsForValue().increment(resolved);
            if (value != null && value == 1L) {
                template().expire(resolved, ttl);
            }
            return Optional.ofNullable(value);
        } catch (Exception exception) {
            return Optional.empty();
        }
    }

    public boolean isEnabled() {
        return properties.isEnabled();
    }

    private String resolveKey(String key) {
        return properties.getKeyPrefix() + key;
    }

    private StringRedisTemplate template() {
        StringRedisTemplate template = redisTemplateProvider.getIfAvailable();
        if (template == null) {
            throw new IllegalStateException("RedisTemplate 不可用");
        }
        return template;
    }
}
