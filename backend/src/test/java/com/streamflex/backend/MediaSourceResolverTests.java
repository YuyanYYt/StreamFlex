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
    void resolvesPackagedVideoUnderTheSharedStorageVideoRoot() throws Exception {
        Path root = Files.createDirectories(Path.of("target/source-resolver-tests", UUID.randomUUID().toString()));
        String name = "bundled-fixture.mp4";
        byte[] payload = {1, 2, 3};
        Path jar = root.resolve("fixture.jar");
        try (var output = new java.util.jar.JarOutputStream(Files.newOutputStream(jar))) {
            output.putNextEntry(new java.util.jar.JarEntry("static/media/" + name));
            output.write(payload);
            output.closeEntry();
        }
        var previous = Thread.currentThread().getContextClassLoader();
        try (var loader = new java.net.URLClassLoader(new java.net.URL[] {jar.toUri().toURL()}, null)) {
            Thread.currentThread().setContextClassLoader(loader);
            MediaSourceResolver resolver = new MediaSourceResolver(new StorageProperties(root.toString()));
            Path cached = Path.of(resolver.resolve("/media/" + name).localPath());
            assertTrue(cached.startsWith(root.toRealPath().resolve("videos/.bundled")));
            org.junit.jupiter.api.Assertions.assertArrayEquals(payload, Files.readAllBytes(cached));
            assertEquals(cached.toString(), resolver.resolve("/media/" + name).localPath());
        } finally {
            Thread.currentThread().setContextClassLoader(previous);
        }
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
