package com.streamflex.backend.service;

import java.security.DigestInputStream;
import java.util.HashMap;
import java.util.Map;
import com.streamflex.backend.config.StorageProperties;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import org.springframework.core.io.ClassPathResource;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Component;

/** Maps a media {@code videoUrl} to either a remote URL or a readable local file. */
@Component
public class MediaSourceResolver {

    static final String UPLOADED_VIDEO_PREFIX = "/uploads/videos/";

    private final StorageProperties storageProperties;
    private final Map<String, Path> packagedMedia = new HashMap<>();
    private static final ObjectMapper JSON = new ObjectMapper();

    public MediaSourceResolver(StorageProperties storageProperties) {
        this.storageProperties = storageProperties;
    }

    public Source resolve(String videoUrl) {
        if (videoUrl == null || videoUrl.isBlank()) {
            throw new IllegalArgumentException("影片没有配置视频地址");
        }
        if (videoUrl.startsWith("http://") || videoUrl.startsWith("https://")) {
            return new Source(videoUrl, "");
        }

        Path videoRoot;
        String relative;
        if (videoUrl.startsWith(UPLOADED_VIDEO_PREFIX)) {
            videoRoot = Paths.get(storageProperties.rootPath()).toAbsolutePath().normalize().resolve("videos");
            relative = videoUrl.substring(UPLOADED_VIDEO_PREFIX.length());
        } else if (videoUrl.startsWith("/media/")) {
            Path backendRelative = Paths.get("src/main/resources/static/media").toAbsolutePath().normalize();
            Path rootRelative = Paths.get("backend/src/main/resources/static/media").toAbsolutePath().normalize();
            videoRoot = Files.isDirectory(backendRelative) ? backendRelative : rootRelative;
            relative = videoUrl.substring("/media/".length());
        } else {
            throw new IllegalArgumentException("不支持解析该视频地址：" + videoUrl);
        }
        Path resolved = videoRoot.resolve(relative).normalize();
        if (!resolved.startsWith(videoRoot)) {
            throw new IllegalArgumentException("视频地址不合法：" + videoUrl);
        }
        if (!Files.isRegularFile(resolved)) {
            if (videoUrl.startsWith("/media/") && relative.matches("[A-Za-z0-9_/-]+\\.(mp4|webm)")) {
                return packagedSource(relative);
            }
            throw new IllegalArgumentException("找不到本地视频文件：" + videoUrl);
        }
        try {
            Path realPath = resolved.toRealPath();
            if (!realPath.startsWith(videoRoot.toRealPath())) {
                throw new IllegalArgumentException("视频地址不合法：" + videoUrl);
            }
            return new Source("", realPath.toString());
        } catch (IOException exception) {
            throw new IllegalArgumentException("无法读取本地视频文件：" + videoUrl, exception);
        }
    }

    private synchronized Source packagedSource(String name) {
        try {
            ClassPathResource resource = new ClassPathResource("static/media/" + name);
            if (!resource.exists()) throw new IllegalArgumentException("找不到内置视频");
            Path cached = packagedMedia.get(name);
            if (cached != null && Files.isRegularFile(cached)) return new Source("", cached.toString());
            Path directory = Path.of(storageProperties.rootPath(), "videos", ".bundled").toAbsolutePath().normalize();
            Files.createDirectories(directory);
            Path temp = Files.createTempFile(directory, "demo-", ".part");
            try {
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                try (var input = new DigestInputStream(resource.getInputStream(), digest)) {
                    Files.copy(input, temp, StandardCopyOption.REPLACE_EXISTING);
                }
                String filename = HexFormat.of().formatHex(digest.digest()) + name.substring(name.lastIndexOf('.'));
                Path published = directory.resolve(filename);
                Files.move(temp, published, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                packagedMedia.put(name, published);
                return new Source("", published.toString());
            } finally {
                Files.deleteIfExists(temp);
            }
        } catch (IOException | NoSuchAlgorithmException error) {
            throw new IllegalArgumentException("无法读取内置视频", error);
        }
    }

    /** The agent atomically updates this manifest after storing the complete original. */
    public Path remoteSnapshot(String url) {
        if (!url.startsWith("https://") && !url.startsWith("http://")) return null;
        Path root = Path.of(System.getenv().getOrDefault("STREAMFLEX_STORY_SOURCE_CACHE",
            Path.of(storageProperties.rootPath(), "story-sources").toString()));
        try {
            String key = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                .digest(url.getBytes(StandardCharsets.UTF_8)));
            Path directory = root.resolve(key);
            Path metadata = directory.resolve("source.json");
            if (!Files.isRegularFile(metadata)) return null;
            String digest = JSON.readTree(metadata.toFile()).path("digest").asText();
            if (!digest.matches("[0-9a-f]{64}")) return null;
            Path file = directory.resolve(digest + ".mp4");
            return Files.isRegularFile(file) ? file : null;
        } catch (IOException exception) {
            return null;
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    public record Source(String remoteUrl, String localPath) {

        public boolean isLocal() {
            return !localPath.isEmpty();
        }
    }
}
