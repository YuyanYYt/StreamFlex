package com.streamflex.backend.security;

import com.streamflex.backend.config.StorageProperties;
import jakarta.servlet.FilterChain;
import jakarta.servlet.MultipartConfigElement;
import jakarta.servlet.ServletContext;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.File;
import java.io.IOException;
import java.nio.file.FileStore;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.web.servlet.util.matcher.PathPatternRequestMatcher;
import org.springframework.security.web.util.matcher.RequestMatcher;
import org.springframework.util.StringUtils;
import org.springframework.util.unit.DataSize;
import org.springframework.web.filter.OncePerRequestFilter;

public class MultipartUploadFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(MultipartUploadFilter.class);
    private static final long MAX_POSTER_REQUEST = DataSize.ofMegabytes(3).toBytes();
    private static final PathPatternRequestMatcher.Builder PATHS = PathPatternRequestMatcher.withDefaults();
    private static final RequestMatcher POSTER = PATHS.matcher(HttpMethod.POST, "/api/admin/uploads/poster");
    private static final RequestMatcher VIDEO = PATHS.matcher(HttpMethod.POST, "/api/admin/uploads/video");
    private static final RequestMatcher VIDEO_JOB = PATHS.matcher(HttpMethod.POST, "/api/admin/uploads/video/jobs");

    private static final String RELEASE_RESERVATION = MultipartUploadFilter.class.getName() + ".release";

    private final MultipartConfigElement multipartConfig;
    private final Path storageRoot;
    private final int maxConcurrent;
    private final long minFreeDisk;
    private final Map<FileStore, Long> reservedBytes = new HashMap<>();
    private int activeUploads;

    public MultipartUploadFilter(
        MultipartConfigElement multipartConfig,
        StorageProperties storage,
        int maxConcurrent,
        DataSize minFreeDisk
    ) {
        if (maxConcurrent < 1 || minFreeDisk.isNegative()) {
            throw new IllegalArgumentException("Upload concurrency must be positive and free disk reserve non-negative");
        }
        this.multipartConfig = multipartConfig;
        this.storageRoot = Path.of(storage.rootPath()).toAbsolutePath().normalize();
        this.maxConcurrent = maxConcurrent;
        this.minFreeDisk = minFreeDisk.toBytes();
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !StringUtils.startsWithIgnoreCase(request.getContentType(), "multipart/");
    }

    @Override
    protected void doFilterInternal(
        HttpServletRequest request,
        HttpServletResponse response,
        FilterChain chain
    ) throws ServletException, IOException {
        boolean poster = POSTER.matches(request);
        if (!StringUtils.startsWithIgnoreCase(request.getContentType(), MediaType.MULTIPART_FORM_DATA_VALUE)
            || (!poster && !VIDEO.matches(request) && !VIDEO_JOB.matches(request))) {
            reject(response, HttpStatus.UNSUPPORTED_MEDIA_TYPE, "该接口不接受文件上传");
            return;
        }

        long requestLimit = multipartConfig.getMaxRequestSize();
        long length = request.getContentLengthLong();
        if (length < 0 && (poster || requestLimit < 0)) {
            reject(response, HttpStatus.LENGTH_REQUIRED, "请提供文件上传请求的 Content-Length");
            return;
        }
        if ((requestLimit >= 0 && length > requestLimit) || (poster && length > MAX_POSTER_REQUEST)) {
            reject(response, HttpStatus.CONTENT_TOO_LARGE, "上传内容超出配置的大小限制");
            return;
        }

        long bytes = length >= 0 ? length : requestLimit;
        FileStore temporaryStore;
        FileStore destinationStore;
        HttpStatus failure;
        try {
            temporaryStore = Files.getFileStore(temporaryDirectory(request));
            destinationStore = Files.getFileStore(storageRoot);
            failure = reserve(temporaryStore, destinationStore, bytes);
        } catch (IOException ex) {
            log.error("Checking upload storage failed", ex);
            reject(response, HttpStatus.INSUFFICIENT_STORAGE, "暂时无法访问上传存储");
            return;
        }
        if (failure == HttpStatus.TOO_MANY_REQUESTS) {
            response.setHeader("Retry-After", "10");
            reject(response, failure, "同时上传的文件过多，请稍后再试");
            return;
        }
        if (failure == HttpStatus.INSUFFICIENT_STORAGE) {
            reject(response, failure, "上传存储剩余空间不足");
            return;
        }
        request.setAttribute(RELEASE_RESERVATION, (Runnable) () -> release(temporaryStore, destinationStore, bytes));
        try {
            chain.doFilter(request, response);
        } finally {
            releaseStoredUpload(request);
        }
    }

    /** Called after multipart storage succeeds, or by the filter on any earlier exit. */
    public static void releaseStoredUpload(HttpServletRequest request) {
        if (request.getAttribute(RELEASE_RESERVATION) instanceof Runnable release) {
            request.removeAttribute(RELEASE_RESERVATION);
            release.run();
        }
    }

    private Path temporaryDirectory(HttpServletRequest request) {
        Object servletTemp = request.getServletContext().getAttribute(ServletContext.TEMPDIR);
        Path temp = servletTemp instanceof File file ? file.toPath() : Path.of(System.getProperty("java.io.tmpdir"));
        return temp.resolve(multipartConfig.getLocation()).normalize();
    }

    private synchronized HttpStatus reserve(FileStore temporary, FileStore destination, long bytes) throws IOException {
        if (activeUploads >= maxConcurrent) {
            return HttpStatus.TOO_MANY_REQUESTS;
        }
        if (!hasRoom(temporary, bytes) || (!temporary.equals(destination) && !hasRoom(destination, bytes))) {
            return HttpStatus.INSUFFICIENT_STORAGE;
        }
        activeUploads++;
        reservedBytes.merge(temporary, bytes, Long::sum);
        if (!temporary.equals(destination)) {
            reservedBytes.merge(destination, bytes, Long::sum);
        }
        return null;
    }

    private boolean hasRoom(FileStore store, long bytes) throws IOException {
        long remaining = store.getUsableSpace() - minFreeDisk - reservedBytes.getOrDefault(store, 0L);
        return remaining >= bytes;
    }

    private synchronized void release(FileStore temporary, FileStore destination, long bytes) {
        activeUploads--;
        releaseSpace(temporary, bytes);
        if (!temporary.equals(destination)) {
            releaseSpace(destination, bytes);
        }
    }

    private void releaseSpace(FileStore store, long bytes) {
        reservedBytes.computeIfPresent(store, (key, reserved) -> reserved == bytes ? null : reserved - bytes);
    }

    private void reject(HttpServletResponse response, HttpStatus status, String message) throws IOException {
        response.setStatus(status.value());
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding("UTF-8");
        response.getWriter().write("{\"message\":\"" + message + "\"}");
    }
}
