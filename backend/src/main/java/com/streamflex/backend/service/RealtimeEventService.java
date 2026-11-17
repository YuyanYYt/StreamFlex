package com.streamflex.backend.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.TextMessage;
import org.springframework.web.socket.WebSocketSession;
import org.springframework.web.socket.handler.TextWebSocketHandler;

@Component
public class RealtimeEventService extends TextWebSocketHandler {

    public static final String MEDIA_CHANGED = "MEDIA_CHANGED";
    public static final String MEDIA_METRICS_CHANGED = "MEDIA_METRICS_CHANGED";
    public static final String COMMENTS_CHANGED = "COMMENTS_CHANGED";
    public static final String USER_CHANGED = "USER_CHANGED";
    public static final String FAVORITES_CHANGED = "FAVORITES_CHANGED";
    public static final String HISTORY_CHANGED = "HISTORY_CHANGED";
    public static final String DANMAKU_CREATED = "DANMAKU_CREATED";
    public static final String KNOWLEDGE_CHANGED = "KNOWLEDGE_CHANGED";

    private static final Logger log = LoggerFactory.getLogger(RealtimeEventService.class);

    private final ObjectMapper objectMapper;
    private final Set<WebSocketSession> sessions = ConcurrentHashMap.newKeySet();

    public RealtimeEventService(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    @Override
    public void afterConnectionEstablished(WebSocketSession session) throws IOException {
        sessions.add(session);
        session.sendMessage(new TextMessage(toJson(event("CONNECTED", Map.of(
            "sessionId", session.getId(),
            "activeClients", sessions.size()
        )))));
    }

    @Override
    protected void handleTextMessage(WebSocketSession session, TextMessage message) throws IOException {
        String payload = message.getPayload();
        if ("ping".equalsIgnoreCase(payload)) {
            session.sendMessage(new TextMessage(toJson(event("PONG", Map.of(
                "sessionId", session.getId()
            )))));
        }
    }

    @Override
    public void afterConnectionClosed(WebSocketSession session, CloseStatus status) {
        sessions.remove(session);
    }

    @Override
    public void handleTransportError(WebSocketSession session, Throwable exception) {
        sessions.remove(session);
        closeQuietly(session);
    }

    public void publishMediaChanged(String action, String mediaId) {
        publish(MEDIA_CHANGED, payload(
            "action", action,
            "mediaId", mediaId
        ));
    }

    public void publishMediaMetricsChanged(String mediaId) {
        publish(MEDIA_METRICS_CHANGED, payload(
            "mediaId", mediaId
        ));
    }

    public void publishCommentsChanged(String action, String mediaId, String commentId, String userId) {
        publish(COMMENTS_CHANGED, payload(
            "action", action,
            "mediaId", mediaId,
            "commentId", commentId,
            "userId", userId
        ));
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

    public void publishDanmakuCreated(String mediaId, Object danmaku) {
        publish(DANMAKU_CREATED, payload(
            "mediaId", mediaId,
            "danmaku", danmaku
        ));
    }

    public void publishKnowledgeChanged(String status, String mediaId, String jobId) {
        publish(KNOWLEDGE_CHANGED, payload(
            "status", status,
            "mediaId", mediaId,
            "jobId", jobId
        ));
    }

    public void publish(String type, Map<String, Object> payload) {
        if (sessions.isEmpty()) {
            return;
        }

        String message;
        try {
            message = toJson(event(type, payload));
        } catch (JsonProcessingException error) {
            log.warn("Realtime event serialization failed for {}", type, error);
            return;
        }

        TextMessage textMessage = new TextMessage(message);
        sessions.removeIf(session -> !send(session, textMessage));
    }

    private boolean send(WebSocketSession session, TextMessage message) {
        if (!session.isOpen()) {
            return false;
        }

        try {
            session.sendMessage(message);
            return true;
        } catch (IOException error) {
            log.debug("Realtime event delivery failed for session {}", session.getId(), error);
            closeQuietly(session);
            return false;
        }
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
        } catch (IOException ignored) {
            // Closing a broken socket is best-effort.
        }
    }
}
