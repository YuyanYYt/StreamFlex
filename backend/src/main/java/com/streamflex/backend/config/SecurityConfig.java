package com.streamflex.backend.config;

import com.streamflex.backend.security.TokenAuthenticationFilter;
import com.streamflex.backend.security.MultipartUploadFilter;
import com.streamflex.backend.security.RequestRateLimitFilter;
import jakarta.servlet.MultipartConfigElement;
import java.util.List;
import java.util.Arrays;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.beans.factory.InitializingBean;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.intercept.AuthorizationFilter;
import org.springframework.util.unit.DataSize;
import org.springframework.security.web.authentication.HttpStatusEntryPoint;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import static org.springframework.http.HttpStatus.UNAUTHORIZED;

@Configuration
public class SecurityConfig {

    private final TokenAuthenticationFilter tokenAuthenticationFilter;
    private final RequestRateLimitFilter requestRateLimitFilter;
    private final String corsOrigins;

    public SecurityConfig(
        TokenAuthenticationFilter tokenAuthenticationFilter,
        RequestRateLimitFilter requestRateLimitFilter,
        @Value("${streamflex.security.cors-origins}") String corsOrigins
    ) {
        this.tokenAuthenticationFilter = tokenAuthenticationFilter;
        this.requestRateLimitFilter = requestRateLimitFilter;
        this.corsOrigins = corsOrigins;
    }

    @Bean
    public SecurityFilterChain securityFilterChain(
        HttpSecurity http,
        MultipartConfigElement multipartConfig,
        StorageProperties storage,
        @Value("${streamflex.storage.upload-max-concurrent}") int uploadMaxConcurrent,
        @Value("${streamflex.storage.upload-min-free-disk}") DataSize uploadMinFreeDisk
    ) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .cors(Customizer.withDefaults())
            .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(exception -> exception.authenticationEntryPoint(new HttpStatusEntryPoint(UNAUTHORIZED)))
            .authorizeHttpRequests(auth -> auth
                .requestMatchers("/ws/realtime").permitAll()
                .requestMatchers("/actuator/health/**").permitAll()
                .requestMatchers("/actuator/info", "/actuator/metrics", "/actuator/metrics/**").hasRole("ADMIN")
                .requestMatchers("/images/**", "/media/streamflex-demo.mp4", "/uploads/posters/**", "/error").permitAll()
                .requestMatchers("/media/**", "/uploads/**").denyAll()
                .requestMatchers(HttpMethod.GET, "/api/home", "/api/media", "/api/media/*",
                    "/api/media/*/comments", "/api/media/*/outline", "/api/media/*/stream/*", "/api/media/preview/*/stream",
                    "/api/rankings", "/api/vip", "/api/sections/*", "/api/search/suggestions", "/api/search/semantic",
                    "/api/story-ai/live-trace").permitAll()
                .requestMatchers(HttpMethod.HEAD, "/api/media/*/stream/*", "/api/media/preview/*/stream").permitAll()
                .requestMatchers(HttpMethod.POST, "/api/auth/login", "/api/auth/register", "/api/assistant/chat",
                    "/api/story-ai/chat", "/api/media/*/playback", "/api/media/*/views", "/api/media/*/completions").permitAll()
                .requestMatchers(HttpMethod.GET, "/api/auth/me").authenticated()
                .requestMatchers(HttpMethod.POST, "/api/media/*/comments").authenticated()
                .requestMatchers(HttpMethod.DELETE, "/api/media/*/comments/*").authenticated()
                .requestMatchers(HttpMethod.POST, "/api/media/*/comments/*/likes").authenticated()
                .requestMatchers(HttpMethod.DELETE, "/api/media/*/comments/*/likes").authenticated()
                .requestMatchers(HttpMethod.POST, "/api/media/*/likes").authenticated()
                .requestMatchers(HttpMethod.DELETE, "/api/media/*/likes").authenticated()
                .requestMatchers("/api/payments/webhooks/**").permitAll()
                .requestMatchers("/api/payments/**").authenticated()
                .requestMatchers("/api/recommendations/**").authenticated()
                .requestMatchers("/api/admin/**").hasRole("ADMIN")
                .requestMatchers("/api/users/**").authenticated()
                .anyRequest().authenticated()
            )
            .addFilterBefore(requestRateLimitFilter, UsernamePasswordAuthenticationFilter.class)
            .addFilterAfter(tokenAuthenticationFilter, RequestRateLimitFilter.class)
            .addFilterAfter(
                new MultipartUploadFilter(multipartConfig, storage, uploadMaxConcurrent, uploadMinFreeDisk),
                AuthorizationFilter.class
            );

        return http.build();
    }

    @Bean
    @Profile("prod")
    InitializingBean validateProductionAccess(AiProperties ai) {
        return () -> {
            String token = ai.getAgentToken();
            if (token == null || token.isBlank() || token.startsWith("${")
                || "replace-with-a-random-internal-token".equals(token)) {
                throw new IllegalStateException("生产环境需要配置 AGENT_INTERNAL_TOKEN");
            }
            if (corsOrigins.isBlank() || corsOrigins.startsWith("${")
                || Arrays.stream(corsOrigins.split(",")).noneMatch(origin -> !origin.isBlank())) {
                throw new IllegalStateException("生产环境需要配置 CORS_ORIGINS");
            }
        };
    }

    @Bean
    public CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration configuration = new CorsConfiguration();
        configuration.setAllowedOrigins(Arrays.stream(corsOrigins.split(","))
            .map(String::trim)
            .filter(origin -> !origin.isBlank())
            .toList());
        configuration.setAllowedMethods(List.of("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS"));
        configuration.setAllowedHeaders(List.of("*"));
        configuration.setAllowCredentials(true);
        configuration.setMaxAge(3600L);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/**", configuration);
        return source;
    }

}
