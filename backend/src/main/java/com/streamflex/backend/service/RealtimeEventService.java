package com.streamflex.backend.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.repository.UserRepository.AuthIdentity;
import com.streamflex.backend.security.TokenService;
import java.io.IOException;
import java.time.Instant;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.TextMessage;
import org.springframework.web.socket.WebSocketSession;
import org.springframework.web.socket.handler.ConcurrentWebSocketSessionDecorator;
import org.springframework.web.socket.handler.TextWebSocketHandler;

@Component
public class RealtimeEventService extends TextWebSocketHandler {

    public static final String MEDIA_CHANGED = "MEDIA_CHANGED";
    public static final String MEDIA_METRICS_CHANGED = "MEDIA_METRICS_CHANGED";
    public static final String COMMENTS_CHANGED = "COMMENTS_CHANGED";
    public static final String USER_CHANGED = "USER_CHANGED";
    public static final String FAVORITES_CHANGED = "FAVORITES_CHANGED";
    public static final String HISTORY_CHANGED = "HISTORY_CHANGED";
    public static final String KNOWLEDGE_CHANGED = "KNOWLEDGE_CHANGED";

    private static final Logger log = LoggerFactory.getLogger(RealtimeEventService.class);

    private record Subscriber(String userId, boolean admin, Instant expiresAt) {}

    private final ObjectMapper objectMapper;
    private final Map<String, WebSocketSession> sessions = new ConcurrentHashMap<>();
    private final Map<String, Subscriber> identities = new ConcurrentHashMap<>();
    private final TokenService tokenService;
    private final UserService userService;
    private final ContentService contentService;

    public RealtimeEventService(ObjectMapper objectMapper, TokenService tokenService,
                                UserService userService, ContentService contentService) {
        this.objectMapper = objectMapper;
        this.tokenService = tokenService;
        this.userService = userService;
        this.contentService = contentService;
    }

    @Override
    public void afterConnectionEstablished(WebSocketSession session) throws IOException {
        var decorated = new ConcurrentWebSocketSessionDecorator(session, 5000, 64 * 1024);
        sessions.put(session.getId(), decorated);
        deliver(decorated, new TextMessage(toJson(event("CONNECTED", Map.of("activeClients", sessions.size())))));
    }

    @Override
    protected void handleTextMessage(WebSocketSession session, TextMessage message) throws IOException {
        var current = sessions.get(session.getId());
        if (current == null) return;
        String payload = message.getPayload();
        if (payload.startsWith("Bearer ")) {
            tokenService.parseToken(payload.substring(7))
                .flatMap(token -> userService.findAuthIdentity(token.userId())
                    .map(user -> new Subscriber(user.getId(), user.isAdmin(), token.expiresAt())))
                .ifPresentOrElse(identity -> identities.put(session.getId(), identity),
                    () -> identities.remove(session.getId()));
        } else if ("ping".equalsIgnoreCase(payload)) {
            deliver(current, new TextMessage(toJson(event("PONG", Map.of()))));
        }
    }

    @Override
    public void afterConnectionClosed(WebSocketSession session, CloseStatus status) {
        sessions.remove(session.getId());
        identities.remove(session.getId());
    }

    @Override
    public void handleTransportError(WebSocketSession session, Throwable exception) {
        afterConnectionClosed(session, CloseStatus.SERVER_ERROR);
        closeQuietly(session);
    }

    public void publishMediaChanged(String action, String mediaId, boolean wasPublic) {
        Map<String, Object> full = payload("action", action, "mediaId", mediaId);
        Map<String, Object> visible = contentService.findPublicMedia(mediaId).isPresent() ? full
            : wasPublic ? Map.of("action", "removed") : null;
        broadcast(MEDIA_CHANGED, full, visible);
    }

    public void publishMediaMetricsChanged(String mediaId) {
        Map<String, Object> data = Map.of("mediaId", mediaId);
        broadcast(MEDIA_METRICS_CHANGED, data, publicRefresh(mediaId));
    }

    public void publishCommentsChanged(String action, String mediaId, String commentId, String userId) {
        broadcast(COMMENTS_CHANGED, payload(
            "action", action,
            "mediaId", mediaId,
            "commentId", commentId,
            "userId", userId
        ), publicRefresh(mediaId));
    }

    private Map<String, Object> publicRefresh(String mediaId) {
        return !sessions.isEmpty() && contentService.findPublicMedia(mediaId).isPresent() ? Map.of("mediaId", mediaId) : null;
    }

    public void publishUserChanged(String action, String userId) {
        publish(USER_CHANGED, payload(
            "action", action,
            "userId", userId
        ));
    }

    public void publishFavoritesChanged(String action, String userId, String mediaId) {
        publish(FAVORITES_CHANGED, payload(
            "action", action,
            "userId", userId,
            "mediaId", mediaId
        ));
    }

    public void publishHistoryChanged(String action, String userId, String mediaId) {
        publish(HISTORY_CHANGED, payload(
            "action", action,
            "userId", userId,
            "mediaId", mediaId
        ));
    }

    public void publishKnowledgeChanged(String status, String mediaId, String jobId) {
        publish(KNOWLEDGE_CHANGED, payload(
            "status", status,
            "mediaId", mediaId,
            "jobId", jobId
        ));
    }

    private void publish(String type, Map<String, Object> payload) {
        broadcast(type, payload, null);
    }

    private void broadcast(String type, Map<String, Object> payload, Map<String, Object> publicPayload) {
        if (sessions.isEmpty()) return;
        try {
            var full = new TextMessage(toJson(event(type, payload)));
            var visible = publicPayload == null ? null : new TextMessage(toJson(event(type, publicPayload)));
            // Resolve each authenticated account at most once per broadcast, including role revocations.
            Map<String, Optional<AuthIdentity>> accounts = new HashMap<>();
            for (var session : sessions.values()) {
                var identity = identities.get(session.getId());
                boolean privileged = false;
                if (identity != null && identity.expiresAt().isAfter(Instant.now())) {
                    boolean own = identity.userId().equals(payload.get("userId"));
                    if (own || identity.admin()) {
                        privileged = accounts.computeIfAbsent(identity.userId(), this::resolveAudience)
                            .filter(account -> own || account.isAdmin()).isPresent();
                    }
                }
                if (privileged || visible != null) deliver(session, privileged ? full : visible);
            }
        } catch (JsonProcessingException error) {
            if (KNOWLEDGE_CHANGED.equals(type)) {
                throw new IllegalStateException("无法序列化知识库状态通知", error);
            }
            log.warn("Realtime event serialization failed for {}", type, error);
        }
    }

    private Optional<AuthIdentity> resolveAudience(String userId) {
        try {
            return userService.findAuthIdentity(userId);
        } catch (RuntimeException error) {
            // Fail closed for this account, without dropping notifications for other sessions.
            log.warn("Realtime audience verification failed", error);
            return Optional.empty();
        }
    }

    private void deliver(WebSocketSession session, TextMessage message) {
        try {
            if (session.isOpen()) {
                session.sendMessage(message);
                return;
            }
        } catch (IOException | RuntimeException error) {
            log.debug("Realtime delivery failed for session {}", session.getId(), error);
            closeQuietly(session);
        }
        afterConnectionClosed(session, CloseStatus.SERVER_ERROR);
    }

    private Map<String, Object> event(String type, Map<String, Object> payload) {
        Map<String, Object> event = new LinkedHashMap<>();
        event.put("type", type);
        event.put("payload", payload);
        event.put("sentAt", Instant.now().toString());
        return event;
    }

    private Map<String, Object> payload(Object... entries) {
        Map<String, Object> payload = new LinkedHashMap<>();
        for (int index = 0; index < entries.length; index += 2) {
            Object value = entries[index + 1];
            if (value != null) {
                payload.put(entries[index].toString(), value);
            }
        }
        return payload;
    }

    private String toJson(Map<String, Object> event) throws JsonProcessingException {
        return objectMapper.writeValueAsString(event);
    }

    private void closeQuietly(WebSocketSession session) {
        try {
            session.close();
        } catch (IOException | RuntimeException ignored) {
            // Closing a broken socket is best-effort.
        }
    }
}
