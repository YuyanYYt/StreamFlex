package com.streamflex.backend.service;

import com.streamflex.backend.config.StorageProperties;
import com.streamflex.backend.dto.UploadResponse;
import jakarta.annotation.PostConstruct;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

@Service
public class FileStorageService {

    private static final Set<String> POSTER_TYPES = Set.of("image/jpeg", "image/png", "image/webp", "image/svg+xml");
    private static final Set<String> VIDEO_TYPES = Set.of("video/mp4", "video/webm", "application/octet-stream");

    private final StorageProperties storageProperties;
    private Path posterDirectory;
    private Path videoDirectory;

    public FileStorageService(StorageProperties storageProperties) {
        this.storageProperties = storageProperties;
    }

    @PostConstruct
    void initialize() {
        try {
            Path rootPath = Paths.get(storageProperties.rootPath()).toAbsolutePath().normalize();
            posterDirectory = rootPath.resolve("posters");
            videoDirectory = rootPath.resolve("videos");
            Files.createDirectories(posterDirectory);
            Files.createDirectories(videoDirectory);
        } catch (IOException exception) {
            throw new IllegalStateException("Unable to initialize storage", exception);
        }
    }

    public UploadResponse storePoster(MultipartFile file) {
        validateFile(file, POSTER_TYPES, 2 * 1024 * 1024L, "请上传 JPG、PNG、WEBP 或 SVG 图片，大小不超过 2MB");
        return store(file, posterDirectory, "/uploads/posters/").response();
    }

    public StoredUpload storeVideoForValidation(MultipartFile file) {
        validateVideo(file);
        return store(file, videoDirectory, "/uploads/videos/");
    }

    public void validateVideo(MultipartFile file) {
        validateFile(file, VIDEO_TYPES, 500 * 1024 * 1024L, "请上传 MP4 或 WEBM 视频，大小不超过 500MB");
    }

    public void deleteStoredFile(Path path) {
        try {
            Path normalized = path.toAbsolutePath().normalize();
            Path allowedRoot = Paths.get(storageProperties.rootPath()).toAbsolutePath().normalize();
            if (normalized.startsWith(allowedRoot)) {
                Files.deleteIfExists(normalized);
            }
        } catch (IOException ignored) {
            // 失败回滚时尽力清理，原异常仍由调用方返回。
        }
    }

    /** Deletes a stored video addressed by its public {@code /uploads/videos/...} URL. */
    public void deleteStoredVideo(String uploadUrl) {
        String prefix = "/uploads/videos/";
        if (uploadUrl == null || !uploadUrl.startsWith(prefix)) {
            return;
        }
        Path target = videoDirectory.resolve(uploadUrl.substring(prefix.length())).normalize();
        if (target.startsWith(videoDirectory)) {
            deleteStoredFile(target);
        }
    }

    private StoredUpload store(MultipartFile file, Path targetDirectory, String publicPrefix) {
        String extension = extractExtension(file.getOriginalFilename());
        String filename = UUID.randomUUID().toString().replace("-", "") + extension;
        Path targetPath = targetDirectory.resolve(filename).normalize();

        try (InputStream inputStream = file.getInputStream()) {
            Files.copy(inputStream, targetPath, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException exception) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "文件保存失败");
        }

        return new StoredUpload(
            UploadResponse.storedOnly(
                publicPrefix + filename,
                filename,
                file.getContentType(),
                file.getSize()
            ),
            targetPath
        );
    }

    private void validateFile(MultipartFile file, Set<String> allowedContentTypes, long maxSize, String errorMessage) {
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "请选择要上传的文件");
        }

        String contentType = file.getContentType();
        if (!StringUtils.hasText(contentType) || !allowedContentTypes.contains(contentType.toLowerCase(Locale.ROOT))) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, errorMessage);
        }

        if (file.getSize() > maxSize) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, errorMessage);
        }
    }

    private String extractExtension(String originalFilename) {
        if (!StringUtils.hasText(originalFilename) || !originalFilename.contains(".")) {
            return "";
        }
        return originalFilename.substring(originalFilename.lastIndexOf('.')).toLowerCase(Locale.ROOT);
    }

    public record StoredUpload(UploadResponse response, Path path) {
    }
}
