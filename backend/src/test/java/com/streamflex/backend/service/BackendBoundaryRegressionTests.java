package com.streamflex.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.config.BootstrapProperties;
import com.streamflex.backend.config.PaymentProperties;
import com.streamflex.backend.config.StorageProperties;
import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.dto.RegisterRequest;
import com.streamflex.backend.model.MediaRecordEntity;
import com.streamflex.backend.model.PaymentOrderEntity;
import com.streamflex.backend.model.PaymentOrderStatus;
import com.streamflex.backend.repository.CommentLikeRepository;
import com.streamflex.backend.repository.CommentRecordRepository;
import com.streamflex.backend.repository.MediaRecordRepository;
import com.streamflex.backend.repository.PaymentEventRepository;
import com.streamflex.backend.repository.PaymentOrderRepository;
import com.streamflex.backend.repository.UserRepository;
import com.streamflex.backend.repository.VipPlanRepository;
import com.streamflex.backend.repository.WatchHistoryRepository;
import jakarta.validation.Validation;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

class BackendBoundaryRegressionTests {

    @Test
    void expiredPendingMockOrderCannotGrantVipBeforeScheduledCleanup() {
        var orders = mock(PaymentOrderRepository.class);
        var plans = mock(VipPlanRepository.class);
        var users = mock(UserService.class);
        when(plans.existsById(PaymentService.DEFAULT_PLAN_ID)).thenReturn(true);
        var properties = new PaymentProperties();
        properties.setMockEnabled(true);
        var service = new PaymentService(plans, orders, mock(PaymentEventRepository.class), properties, users, new ObjectMapper(),
            mock(org.springframework.transaction.PlatformTransactionManager.class));
        var order = new PaymentOrderEntity("expired", "u-test", PaymentService.DEFAULT_PLAN_ID, "key", 100, "CNY",
            "mock", Instant.now().minusSeconds(120), Instant.now().minusSeconds(1));
        when(orders.findLockedById("expired")).thenReturn(Optional.of(order));

        var error = assertThrows(ResponseStatusException.class, () -> service.mockPay("u-test", "expired"));
        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
        assertEquals(PaymentOrderStatus.PENDING, order.getStatus());
        assertNull(order.getPaidAt());
        verifyNoInteractions(users);
        verify(orders, never()).save(any());
    }

    @Test
    void largeMultipartFilesAreAllowedForVideoAndStillRejectedForPosters() {
        var storage = new FileStorageService(new StorageProperties("target/test-storage"));
        var file = mock(org.springframework.web.multipart.MultipartFile.class);
        when(file.getSize()).thenReturn(11L * 1024 * 1024 * 1024);
        when(file.getContentType()).thenReturn("video/mp4");
        assertDoesNotThrow(() -> storage.validateVideo(file));
        when(file.getContentType()).thenReturn("image/png");
        assertBadRequest(() -> storage.storePoster(file));
    }

    @Test
    void postersRejectHtmlAndActiveSvgEvenWhenMimeClaimsImage() throws Exception {
        var storage = storage();
        assertBadRequest(() -> storage.storePoster(new MockMultipartFile("file", "cover.html", "image/png",
            "<html>not an image</html>".getBytes(StandardCharsets.UTF_8))));
        for (String svg : List.of(
            "<svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'/>",
            "<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
            "<svg xmlns='http://www.w3.org/2000/svg'><use href='https://example.com/remote.svg#x'/></svg>",
            "<?xml-stylesheet href='https://example.com/style.css'?><svg xmlns='http://www.w3.org/2000/svg'/>"
        )) {
            assertBadRequest(() -> storage.storePoster(new MockMultipartFile("file", "cover.svg", "image/svg+xml",
                svg.getBytes(StandardCharsets.UTF_8))));
        }
    }

    @Test
    void validPosterUsesContentDerivedExtensionAndStaticSvgStillWorks() throws Exception {
        var storage = storage();
        var output = new ByteArrayOutputStream();
        ImageIO.write(new BufferedImage(2, 2, BufferedImage.TYPE_INT_RGB), "png", output);
        var png = storage.storePoster(new MockMultipartFile("file", "cover.html", "image/png", output.toByteArray()));
        assertTrue(png.url().endsWith(".png"));
        assertEquals("image/png", png.contentType());
        var svg = storage.storePoster(new MockMultipartFile("file", "cover.html", "image/svg+xml",
            "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'><rect width='10' height='10' fill='#abc'/></svg>"
                .getBytes(StandardCharsets.UTF_8)));
        assertTrue(svg.url().endsWith(".svg"));
    }

    @Test
    void bcryptUtf8BoundaryProducesReadableValidationAndAcceptsSupportedChinesePasswords() {
        var repository = mock(UserRepository.class);
        when(repository.existsById("u-admin")).thenReturn(true);
        when(repository.saveAndFlush(any())).thenAnswer(invocation -> invocation.getArgument(0));
        var encoder = new BCryptPasswordEncoder(4);
        var users = new UserService(repository, mock(WatchHistoryRepository.class), encoder,
            mock(SeedDataService.class), new BootstrapProperties(), mock(FileStorageService.class));
        var request = new RegisterRequest("测试用户", "chinese@example.test", "汉".repeat(25), null);
        var error = assertThrows(ResponseStatusException.class, () -> users.register(request));
        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        assertTrue(error.getReason().contains("72"));
        assertBadRequest(() -> users.authenticate(request.email(), request.password()));
        var accepted = users.register(new RegisterRequest("测试用户", request.email(), "汉".repeat(24), null));
        assertTrue(encoder.matches("汉".repeat(24), accepted.getPasswordHash()));
    }

    @Test
    void failedDatabaseCreateNeverLeaksIntoPublicCatalog() {
        var repository = mock(MediaRecordRepository.class);
        var content = content(repository);
        when(repository.saveAndFlush(any())).thenThrow(new DataIntegrityViolationException("storage unavailable"));
        assertThrows(DataIntegrityViolationException.class, () -> content.createMedia(media("New", "中国大陆")));
        assertTrue(content.listMediaItems().isEmpty());
    }

    @Test
    void failedDatabaseUpdatePreservesPreviousCachedMedia() {
        var repository = mock(MediaRecordRepository.class);
        var content = content(repository);
        var original = content.createMedia(media("Original", "中国大陆"));
        when(repository.findLockedById(original.id())).thenReturn(Optional.of(MediaRecordEntity.from(original)));
        when(repository.saveAndFlush(any())).thenThrow(new DataIntegrityViolationException("storage unavailable"));
        assertThrows(DataIntegrityViolationException.class, () -> content.updateMedia(original.id(), media("Changed", "中国大陆")));
        verify(repository, times(2)).saveAndFlush(any());
        assertEquals(original, content.requireMedia(original.id()));
    }

    @Test
    void metadataLimitsRejectValuesThatWouldOverflowDatabaseColumns() {
        try (var factory = Validation.buildDefaultValidatorFactory()) {
            var violations = factory.getValidator().validate(media("Valid", "地".repeat(81)));
            assertTrue(violations.stream().anyMatch(error -> error.getPropertyPath().toString().equals("region")));
            assertTrue(factory.getValidator().validate(media("Valid", "中国大陆")).isEmpty());
        }
    }

    @Test
    void paginationAndHistoryRejectInvalidNumericBoundaries() {
        var content = content(mock(MediaRecordRepository.class));
        content.createMedia(media("Fixture", "中国大陆"));
        var page = content.getCatalog(null, null, null, null, null, null, Integer.MAX_VALUE, 48);
        assertTrue(page.items().isEmpty());
        assertFalse(page.hasMore());

        var repository = mock(UserRepository.class);
        when(repository.existsById("u-admin")).thenReturn(true);
        var history = mock(WatchHistoryRepository.class);
        var users = new UserService(repository, history, mock(BCryptPasswordEncoder.class),
            mock(SeedDataService.class), new BootstrapProperties(), mock(FileStorageService.class));
        assertBadRequest(() -> users.updateHistory("u-admin", "film", 1.0, Double.POSITIVE_INFINITY));
        verifyNoInteractions(history);
    }

    private FileStorageService storage() throws Exception {
        // Retained with build artifacts for inspection; never touches application uploads.
        Path root = Path.of("target", "boundary-regression-uploads", UUID.randomUUID().toString());
        Files.createDirectories(root);
        var service = new FileStorageService(new StorageProperties(root.toString()));
        service.initialize();
        return service;
    }

    private ContentService content(MediaRecordRepository repository) {
        return new ContentService(mock(SeedDataService.class), new ViewMapper(), new MediaAnalyticsService(),
            mock(RecommendationService.class), repository, mock(CommentRecordRepository.class),
            mock(CommentLikeRepository.class), mock(EngagementService.class));
    }

    private AdminMediaUpsertRequest media(String title, String region) {
        return new AdminMediaUpsertRequest("movie", title, "", List.of("剧情"), 2026, region, 8,
            "10分钟", "HD", false, "/images/test.svg", "/media/test.mp4", "说明", List.of("标签"),
            "PUBLISHED", 1, "2026-11-17T00:00:00Z", "2026-11-17", "", "", "");
    }

    private void assertBadRequest(org.junit.jupiter.api.function.Executable action) {
        assertEquals(HttpStatus.BAD_REQUEST, assertThrows(ResponseStatusException.class, action).getStatusCode());
    }
}
