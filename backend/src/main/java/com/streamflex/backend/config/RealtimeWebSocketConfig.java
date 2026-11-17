package com.streamflex.backend.config;

import com.streamflex.backend.service.RealtimeEventService;
import java.util.Arrays;
import org.springframework.context.annotation.Configuration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.socket.config.annotation.EnableWebSocket;
import org.springframework.web.socket.config.annotation.WebSocketConfigurer;
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry;

@Configuration
@EnableWebSocket
public class RealtimeWebSocketConfig implements WebSocketConfigurer {

    private final RealtimeEventService realtimeEventService;
    private final String corsOrigins;

    public RealtimeWebSocketConfig(
        RealtimeEventService realtimeEventService,
        @Value("${streamflex.security.cors-origins}") String corsOrigins
    ) {
        this.realtimeEventService = realtimeEventService;
        this.corsOrigins = corsOrigins;
    }

    @Override
    public void registerWebSocketHandlers(WebSocketHandlerRegistry registry) {
        registry.addHandler(realtimeEventService, "/ws/realtime")
            .setAllowedOrigins(Arrays.stream(corsOrigins.split(","))
                .map(String::trim)
                .filter(origin -> !origin.isBlank())
                .toArray(String[]::new));
    }
}
