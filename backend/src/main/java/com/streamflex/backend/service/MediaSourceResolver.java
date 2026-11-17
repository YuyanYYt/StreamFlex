package com.streamflex.backend.service;

import com.streamflex.backend.config.StorageProperties;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.springframework.stereotype.Component;

/** Maps a media {@code videoUrl} to either a remote URL or a readable local file. */
@Component
public class MediaSourceResolver {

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

        Path resolved;
        if (videoUrl.startsWith("/uploads/videos/")) {
            Path videoRoot = Paths.get(storageProperties.rootPath()).toAbsolutePath().normalize().resolve("videos");
            resolved = videoRoot.resolve(videoUrl.substring("/uploads/videos/".length())).normalize();
            if (!resolved.startsWith(videoRoot)) {
                throw new IllegalArgumentException("视频地址不合法：" + videoUrl);
            }
        } else if (videoUrl.startsWith("/media/")) {
            String relative = videoUrl.substring(1);
            Path backendRelative = Paths.get("src/main/resources/static").resolve(relative).toAbsolutePath().normalize();
            Path rootRelative = Paths.get("backend/src/main/resources/static").resolve(relative).toAbsolutePath().normalize();
            resolved = Files.exists(backendRelative) ? backendRelative : rootRelative;
        } else {
            throw new IllegalArgumentException("不支持解析该视频地址：" + videoUrl);
        }
        if (!Files.isRegularFile(resolved)) {
            throw new IllegalArgumentException("找不到本地视频文件：" + videoUrl);
        }
        return new Source("", resolved.toString());
    }

    public record Source(String remoteUrl, String localPath) {

        public boolean isLocal() {
            return !localPath.isEmpty();
        }
    }
}
