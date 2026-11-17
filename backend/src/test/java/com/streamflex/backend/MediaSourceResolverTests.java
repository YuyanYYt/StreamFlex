package com.streamflex.backend;

import com.streamflex.backend.config.StorageProperties;
import com.streamflex.backend.service.MediaSourceResolver;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MediaSourceResolverTests {

    @Test
    void resolvesUploadedAndSeedVideosInsideTheirRoots() throws Exception {
        Path root = Files.createDirectories(Path.of("target/source-resolver-tests", UUID.randomUUID().toString()));
        Path videos = Files.createDirectories(root.resolve("videos"));
        Path video = Files.writeString(videos.resolve("sample.mp4"), "test video");
        MediaSourceResolver resolver = new MediaSourceResolver(new StorageProperties(root.toString()));

        assertEquals(video.toRealPath().toString(), resolver.resolve("/uploads/videos/sample.mp4").localPath());
        assertTrue(resolver.resolve("/media/streamflex-demo.mp4").localPath().endsWith("/static/media/streamflex-demo.mp4"));
        assertEquals("https://example.com/video.mp4", resolver.resolve("https://example.com/video.mp4").remoteUrl());
    }

    @Test
    void rejectsTraversalAndSymlinkEscapes() throws Exception {
        Path root = Files.createDirectories(Path.of("target/source-resolver-tests", UUID.randomUUID().toString()));
        Path videos = Files.createDirectories(root.resolve("videos"));
        Path outside = Files.writeString(root.resolve("outside.mp4"), "not an uploaded video");
        Files.createSymbolicLink(videos.resolve("escape.mp4"), outside.toAbsolutePath());
        MediaSourceResolver resolver = new MediaSourceResolver(new StorageProperties(root.toString()));

        assertThrows(IllegalArgumentException.class, () -> resolver.resolve("/uploads/videos/../outside.mp4"));
        assertThrows(IllegalArgumentException.class, () -> resolver.resolve("/uploads/videos/escape.mp4"));
        assertThrows(IllegalArgumentException.class, () -> resolver.resolve("/media/../../application.yml"));
    }
}
