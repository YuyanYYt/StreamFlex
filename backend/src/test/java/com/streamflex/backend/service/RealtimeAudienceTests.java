package com.streamflex.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.repository.UserRepository.AuthIdentity;
import com.streamflex.backend.security.TokenService;
import java.time.Instant;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.springframework.web.socket.TextMessage;
import org.springframework.web.socket.WebSocketSession;

import static org.mockito.Mockito.*;

class RealtimeAudienceTests {
    final UserService users = mock(UserService.class);
    final TokenService tokens = mock(TokenService.class);
    final ContentService catalog = mock(ContentService.class);
    final RealtimeEventService realtime = new RealtimeEventService(new ObjectMapper(), tokens, users, catalog);

    WebSocketSession connect(String id, boolean authenticate, boolean admin) throws Exception {
        var socket = mock(WebSocketSession.class);
        when(socket.getId()).thenReturn(id);
        when(socket.isOpen()).thenReturn(true);
        realtime.afterConnectionEstablished(socket);
        if (authenticate) {
            when(tokens.parseToken(id)).thenReturn(Optional.of(new TokenService.TokenPayload(id, Instant.now().plusSeconds(60))));
            var account = mock(AuthIdentity.class);
            when(account.isAdmin()).thenReturn(admin);
            when(account.getId()).thenReturn(id);
            when(users.findAuthIdentity(id)).thenReturn(Optional.of(account));
            realtime.handleTextMessage(socket, new TextMessage("Bearer " + id));
        }
        clearInvocations(socket);
        return socket;
    }

    @Test
    void deliversPrivateChangesOnlyToOwnerAndActiveAdmins() throws Exception {
        var guest = connect("guest", false, false);
        var owner = connect("reader", true, false);
        var other = connect("other", true, false);
        var admin = connect("staff", true, true);
        realtime.publishHistoryChanged("updated", "reader", "film");
        realtime.publishKnowledgeChanged("queued", "draft", "job");
        realtime.publishMediaChanged("created", "draft", false);
        verify(guest, never()).sendMessage(any());
        verify(other, never()).sendMessage(any());
        verify(owner, times(1)).sendMessage(any());
        verify(admin, times(3)).sendMessage(any());

        when(users.findAuthIdentity("staff")).thenReturn(Optional.empty());
        realtime.publishFavoritesChanged("added", "reader", "film");
        verify(admin, times(3)).sendMessage(any());
    }

    @Test
    void failedIdentityLookupWithholdsPrivatePayloadAndDoesNotBlockOtherAdmins() throws Exception {
        var failed = connect("failed", true, true);
        var healthy = connect("healthy", true, true);
        var guest = connect("guest", false, false);
        when(users.findAuthIdentity("failed")).thenThrow(new IllegalStateException("lookup failed"));

        realtime.publishKnowledgeChanged("READY", "movie", "internal-job");
        verify(failed, never()).sendMessage(any());
        verify(guest, never()).sendMessage(any());
        verify(healthy).sendMessage(any());
    }

    @Test
    void brokenSocketCannotInterruptOtherDeliveries() throws Exception {
        var broken = connect("one", true, true);
        var healthy = connect("two", true, true);
        doThrow(new IllegalStateException("closing")).when(broken).sendMessage(any());
        realtime.publishKnowledgeChanged("queued", "draft", "job");
        realtime.publishKnowledgeChanged("done", "draft", "job");
        verify(broken).close();
        verify(healthy, times(2)).sendMessage(any());
    }
}
