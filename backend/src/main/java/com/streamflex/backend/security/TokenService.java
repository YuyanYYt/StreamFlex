package com.streamflex.backend.security;

import com.streamflex.backend.model.UserAccount;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Date;
import java.util.Optional;
import java.util.UUID;
import javax.crypto.SecretKey;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class TokenService {

    private final SecretKey signingKey;
    private final String issuer;
    private final String audience;
    private final long accessTokenMinutes;

    public TokenService(
        @Value("${streamflex.security.secret}") String secret,
        @Value("${streamflex.security.issuer}") String issuer,
        @Value("${streamflex.security.audience}") String audience,
        @Value("${streamflex.security.access-token-minutes}") long accessTokenMinutes
    ) {
        this.signingKey = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
        this.issuer = issuer;
        this.audience = audience;
        this.accessTokenMinutes = Math.max(5, accessTokenMinutes);
    }

    public String generateToken(UserAccount user) {
        Instant issuedAt = Instant.now();
        Instant expiresAt = issuedAt.plus(accessTokenMinutes, ChronoUnit.MINUTES);
        return Jwts.builder()
            .subject(user.getId())
            .issuer(issuer)
            .audience().add(audience).and()
            .issuedAt(Date.from(issuedAt))
            .expiration(Date.from(expiresAt))
            .id(UUID.randomUUID().toString())
            .claim("email", user.getEmail())
            .claim("nickname", user.getNickname())
            .claim("admin", user.isAdmin())
            .signWith(signingKey, Jwts.SIG.HS256)
            .compact();
    }

    public Optional<TokenPayload> parseToken(String token) {
        try {
            Claims claims = Jwts.parser()
                .verifyWith(signingKey)
                .requireIssuer(issuer)
                .requireAudience(audience)
                .build()
                .parseSignedClaims(token)
                .getPayload();
            if (claims.getExpiration() == null || claims.getSubject() == null) return Optional.empty();
            return Optional.of(new TokenPayload(claims.getSubject(), claims.getExpiration().toInstant()));
        } catch (JwtException | IllegalArgumentException exception) {
            return Optional.empty();
        }
    }

    public String generatePlaybackToken(String userId, String streamPath, String source, Instant expiresAt) {
        return Jwts.builder()
            .subject(userId)
            .issuer(issuer)
            .audience().add(audience + ":playback").and()
            .expiration(Date.from(expiresAt))
            .claim("stream", streamPath)
            .claim("source", source)
            .signWith(signingKey, Jwts.SIG.HS256)
            .compact();
    }

    public Optional<PlaybackToken> parsePlaybackToken(String token, String streamPath) {
        try {
            Claims claims = Jwts.parser()
                .verifyWith(signingKey)
                .requireIssuer(issuer)
                .requireAudience(audience + ":playback")
                .require("stream", streamPath)
                .build()
                .parseSignedClaims(token)
                .getPayload();
            return Optional.of(new PlaybackToken(claims.getSubject(), claims.get("source", String.class)));
        } catch (JwtException | IllegalArgumentException exception) {
            return Optional.empty();
        }
    }

    public record TokenPayload(String userId, Instant expiresAt) {
    }

    public record PlaybackToken(String userId, String source) {
    }
}
