package com.streamflex.backend.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Instant;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.time.Duration;
import com.streamflex.backend.service.RedisSupportService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

@Component
public class RequestRateLimitFilter extends OncePerRequestFilter {

    private final int authAttemptsPerMinute;
    private final RedisSupportService redisSupportService;
    private final Map<WindowKey, AtomicInteger> counters = new ConcurrentHashMap<>();

    public RequestRateLimitFilter(
        @Value("${streamflex.security.auth-attempts-per-minute:20}") int authAttemptsPerMinute,
        RedisSupportService redisSupportService
    ) {
        this.authAttemptsPerMinute = Math.max(5, authAttemptsPerMinute);
        this.redisSupportService = redisSupportService;
    }

    @Override
    protected void doFilterInternal(
        HttpServletRequest request,
        HttpServletResponse response,
        FilterChain filterChain
    ) throws ServletException, IOException {
        int limit = resolveLimit(request);
        if (limit > 0 && exceedsLimit(request, limit)) {
            response.setStatus(429);
            response.setCharacterEncoding("UTF-8");
            response.setContentType(MediaType.APPLICATION_JSON_VALUE);
            response.setHeader("Retry-After", "60");
            response.getWriter().write("{\"message\":\"请求过于频繁，请稍后重试\"}");
            return;
        }
        filterChain.doFilter(request, response);
    }

    private int resolveLimit(HttpServletRequest request) {
        String uri = request.getRequestURI();
        if ("GET".equalsIgnoreCase(request.getMethod()) && "/api/search/semantic".equals(uri)) {
            return 90;
        }
        if ("GET".equalsIgnoreCase(request.getMethod()) && "/api/story-ai/live-trace".equals(uri)) {
            return 180;
        }
        if (!"POST".equalsIgnoreCase(request.getMethod())) {
            return 0;
        }
        if ("/api/auth/login".equals(uri) || "/api/auth/register".equals(uri)) {
            return authAttemptsPerMinute;
        }
        if (uri.matches("/api/media/[^/]+/views")) {
            return 60;
        }
        if ("/api/story-ai/chat".equals(uri)) {
            return 12;
        }
        if ("/api/assistant/chat".equals(uri)) {
            return 60;
        }
        return 0;
    }

    private boolean exceedsLimit(HttpServletRequest request, int limit) {
        long currentMinute = Instant.now().getEpochSecond() / 60L;
        String path = request.getRequestURI();
        if (path.startsWith("/api/media/") && path.endsWith("/views")) path = "/api/media/*/views";
        String distributedKey = "rate:" + request.getRemoteAddr() + ":" + path + ":" + currentMinute;
        OptionalLongResult distributed = redisSupportService.increment(distributedKey, Duration.ofSeconds(70))
            .map(OptionalLongResult::available)
            .orElseGet(OptionalLongResult::unavailable);
        if (distributed.available()) {
            return distributed.value() > limit;
        }
        WindowKey key = new WindowKey(request.getRemoteAddr(), path, currentMinute);
        int count = counters.computeIfAbsent(key, ignored -> new AtomicInteger()).incrementAndGet();
        if (counters.size() > 10_000) {
            counters.keySet().removeIf(existing -> existing.minute() < currentMinute - 1);
        }
        return count > limit;
    }

    private record WindowKey(String clientAddress, String path, long minute) {
    }

    private record OptionalLongResult(boolean available, long value) {

        static OptionalLongResult available(long value) {
            return new OptionalLongResult(true, value);
        }

        static OptionalLongResult unavailable() {
            return new OptionalLongResult(false, 0);
        }
    }
}
