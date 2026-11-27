package com.streamflex.backend.service;

import com.streamflex.backend.config.StorageProperties;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.springframework.stereotype.Component;

/** Maps a media {@code videoUrl} to either a remote URL or a readable local file. */
@Component
public class MediaSourceResolver {

    static final String UPLOADED_VIDEO_PREFIX = "/uploads/videos/";

    private final StorageProperties storageProperties;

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

    public record Source(String remoteUrl, String localPath) {

        public boolean isLocal() {
            return !localPath.isEmpty();
        }
    }
}
