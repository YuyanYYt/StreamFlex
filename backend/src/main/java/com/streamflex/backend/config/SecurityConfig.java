package com.streamflex.backend.config;

import com.streamflex.backend.security.TokenAuthenticationFilter;
import com.streamflex.backend.security.RequestRateLimitFilter;
import java.util.List;
import java.util.Arrays;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.SecurityFilterChain;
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
    public SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .cors(Customizer.withDefaults())
            .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .exceptionHandling(exception -> exception.authenticationEntryPoint(new HttpStatusEntryPoint(UNAUTHORIZED)))
            .authorizeHttpRequests(auth -> auth
                .requestMatchers("/ws/**").permitAll()
                .requestMatchers("/actuator/health/**").permitAll()
                .requestMatchers("/images/**", "/media/streamflex-demo.mp4", "/uploads/posters/**", "/error").permitAll()
                .requestMatchers("/media/**", "/uploads/**").denyAll()
                .requestMatchers(HttpMethod.GET, "/api/home", "/api/media/**", "/api/rankings", "/api/vip", "/api/sections/**").permitAll()
                .requestMatchers(HttpMethod.POST, "/api/auth/login", "/api/auth/register", "/api/media/*/views", "/api/media/*/completions").permitAll()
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
                .anyRequest().permitAll()
            )
            .addFilterBefore(requestRateLimitFilter, UsernamePasswordAuthenticationFilter.class)
            .addFilterAfter(tokenAuthenticationFilter, RequestRateLimitFilter.class);

        return http.build();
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
