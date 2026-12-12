package com.streamflex.backend.service;

import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import java.nio.file.StandardOpenOption;
import java.util.Base64;
import java.net.URI;
import com.streamflex.backend.config.StorageProperties;
import com.streamflex.backend.dto.UploadResponse;
import jakarta.annotation.PostConstruct;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import javax.imageio.ImageIO;
import javax.imageio.stream.ImageInputStream;
import javax.xml.XMLConstants;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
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
        String requirements = "请上传 JPG、PNG、WEBP 或 SVG 图片，大小不超过 2MB";
        validateFile(file, POSTER_TYPES, requirements);
        if (file.getSize() > 2 * 1024 * 1024L) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, requirements);
        }
        PosterFormat format = validatePoster(file);
        return store(file, posterDirectory, "/uploads/posters/", format.extension(), format.contentType()).response();
    }

    String automaticPoster(String checksum) {
        if (checksum == null || !checksum.matches("[a-f0-9]{64}")) return null;
        String name = "auto-" + checksum + ".jpg";
        return Files.isRegularFile(posterDirectory.resolve(name), java.nio.file.LinkOption.NOFOLLOW_LINKS)
            ? "/uploads/posters/" + name : null;
    }

    String storeAutomaticPoster(String checksum, byte[] jpeg) {
        if (checksum == null || !checksum.matches("[a-f0-9]{64}") || jpeg == null
                || jpeg.length == 0 || jpeg.length > 2 * 1024 * 1024) throw invalidPoster();
        validatePoster(jpeg, "image/jpeg");
        String name = "auto-" + checksum + ".jpg";
        try {
            Path temporary = Files.createTempFile(posterDirectory, ".cover-", ".part");
            try {
                Files.write(temporary, jpeg);
                Files.move(temporary, posterDirectory.resolve(name), java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } finally {
                Files.deleteIfExists(temporary);
            }
            return "/uploads/posters/" + name;
        } catch (IOException failure) {
            throw new IllegalStateException("自动封面保存失败", failure);
        }
    }

    public StoredUpload storeVideoForValidation(MultipartFile file) {
        validateVideo(file);
        String type = file.getContentType().toLowerCase(Locale.ROOT);
        String extension = switch (type) {
            case "video/mp4" -> ".mp4";
            case "video/webm" -> ".webm";
            default -> extractExtension(file.getOriginalFilename());
        };
        if (!Set.of(".mp4", ".webm").contains(extension)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "请上传 MP4 或 WEBM 视频");
        }
        return store(file, videoDirectory, "/uploads/videos/", extension, type);
    }

    public void validateVideo(MultipartFile file) {
        validateFile(file, VIDEO_TYPES, "请上传 MP4 或 WEBM 视频");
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

    /** Deletes a stored video addressed by its legacy {@code /uploads/videos/...} reference. */
    public void deleteStoredVideo(String uploadUrl) {
        String prefix = "/uploads/videos/";
        if (uploadUrl == null || !uploadUrl.startsWith(prefix)) {
            return;
        }
        Path target = videoDirectory.resolve(uploadUrl.substring(prefix.length())).normalize();
        if (!videoDirectory.equals(target.getParent()) || Files.isSymbolicLink(target)
                || !target.getFileName().toString().matches("[0-9a-f]{32}[.](mp4|webm)")) {
            throw new IllegalArgumentException("无法确认待回收文件路径");
        }
        try {
            Files.deleteIfExists(target);
        } catch (IOException exception) {
            throw new java.io.UncheckedIOException("视频回收失败，稍后重试", exception);
        }
    }

    private StoredUpload store(MultipartFile file, Path targetDirectory, String publicPrefix, String extension, String contentType) {
        String filename = UUID.randomUUID().toString().replace("-", "") + extension;
        Path targetPath = targetDirectory.resolve(filename).normalize();
        if (!targetDirectory.equals(targetPath.getParent())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "文件名无效");
        }

        long size = file.getSize();
        try {
            // The servlet container can move its disk-backed part directly into storage.
            file.transferTo(targetPath.toFile());
        } catch (IOException | IllegalStateException exception) {
            deleteStoredFile(targetPath);
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "文件保存失败", exception);
        }

        return new StoredUpload(
            UploadResponse.storedOnly(
                publicPrefix + filename,
                filename,
                contentType,
                size
            ),
            targetPath
        );
    }

    private void validateFile(MultipartFile file, Set<String> allowedContentTypes, String errorMessage) {
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "请选择要上传的文件");
        }

        String contentType = file.getContentType();
        if (!StringUtils.hasText(contentType) || !allowedContentTypes.contains(contentType.toLowerCase(Locale.ROOT))) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, errorMessage);
        }

    }

    private String extractExtension(String originalFilename) {
        if (!StringUtils.hasText(originalFilename) || !originalFilename.contains(".")) {
            return "";
        }
        return originalFilename.substring(originalFilename.lastIndexOf('.')).toLowerCase(Locale.ROOT);
    }

    String resolveProfileAvatar(String value, String previous) {
        if (value == null) return null;
        if (!value.startsWith("data:")) {
            if (value.equals(previous) && value.matches("/uploads/posters/avatar-[0-9a-f-]+\\.(jpg|png|webp)")) return value;
            if (value.length() <= 2048) {
                try {
                    URI uri = URI.create(value);
                    if (("https".equalsIgnoreCase(uri.getScheme()) || "http".equalsIgnoreCase(uri.getScheme()))
                        && uri.getHost() != null && uri.getUserInfo() == null) return value;
                } catch (IllegalArgumentException ignored) { }
            }
            throw invalidAvatar();
        }
        int comma = value.indexOf(',');
        if (comma < 0 || !value.substring(0, comma).matches("data:image/(png|jpeg|webp);base64")
            || value.length() - comma > 2_796_205) throw invalidAvatar();
        byte[] bytes;
        try {
            bytes = Base64.getDecoder().decode(value.substring(comma + 1));
        } catch (IllegalArgumentException invalid) {
            throw invalidAvatar();
        }
        if (bytes.length == 0 || bytes.length > 2 * 1024 * 1024) throw invalidAvatar();
        String mime = value.substring(5, value.indexOf(';'));
        PosterFormat format;
        try {
            format = validatePoster(bytes, mime);
        } catch (ResponseStatusException invalid) {
            throw invalidAvatar();
        }
        String name = "avatar-" + UUID.randomUUID() + format.extension();
        Path destination = posterDirectory.resolve(name);
        try {
            Files.write(destination, bytes, StandardOpenOption.CREATE_NEW);
        } catch (IOException error) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "头像保存失败", error);
        }
        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.registerSynchronization(
                new TransactionSynchronization() {
                    @Override
                    public void afterCompletion(int status) {
                        if (status == STATUS_ROLLED_BACK) deleteStoredFile(destination);
                    }
                });
        }
        return "/uploads/posters/" + name;
    }

    private ResponseStatusException invalidAvatar() {
        return new ResponseStatusException(HttpStatus.BAD_REQUEST, "请提供有效的 JPG、PNG、WEBP 头像（不超过 2MB）或 HTTP(S) 图片地址");
    }

    private PosterFormat validatePoster(MultipartFile file) {
        try {
            return validatePoster(file.getBytes(), file.getContentType().toLowerCase(Locale.ROOT));
        } catch (IOException error) {
            throw invalidPoster();
        }
    }

    private PosterFormat validatePoster(byte[] bytes, String type) {
        try {
            if ("image/svg+xml".equals(type)) {
                validateSvg(bytes);
                return new PosterFormat(".svg", type);
            }
            if ("image/webp".equals(type)) {
                if (bytes.length < 30 || !asciiAt(bytes, 0, "RIFF") || !asciiAt(bytes, 8, "WEBP")
                    || !(asciiAt(bytes, 12, "VP8 ") || asciiAt(bytes, 12, "VP8L") || asciiAt(bytes, 12, "VP8X"))) {
                    throw invalidPoster();
                }
                long riffSize = Integer.toUnsignedLong(java.nio.ByteBuffer.wrap(bytes, 4, 4)
                    .order(java.nio.ByteOrder.LITTLE_ENDIAN).getInt());
                if (riffSize + 8 != bytes.length) {
                    throw invalidPoster();
                }
                return new PosterFormat(".webp", type);
            }
            try (ImageInputStream input = ImageIO.createImageInputStream(new ByteArrayInputStream(bytes))) {
                var readers = ImageIO.getImageReaders(input);
                if (!readers.hasNext()) {
                    throw invalidPoster();
                }
                var reader = readers.next();
                try {
                    reader.setInput(input);
                    String format = reader.getFormatName().toLowerCase(Locale.ROOT);
                    if (!("png".equals(format) && "image/png".equals(type))
                        && !("jpeg".equals(format) && "image/jpeg".equals(type))) {
                        throw invalidPoster();
                    }
                    if ((long) reader.getWidth(0) * reader.getHeight(0) > 16_000_000L || reader.read(0) == null) {
                        throw invalidPoster();
                    }
                    return new PosterFormat("png".equals(format) ? ".png" : ".jpg", type);
                } finally {
                    reader.dispose();
                }
            }
        } catch (ResponseStatusException exception) {
            throw exception;
        } catch (Exception exception) {
            throw invalidPoster();
        }
    }

    private boolean asciiAt(byte[] bytes, int offset, String expected) {
        return bytes.length >= offset + expected.length()
            && expected.equals(new String(bytes, offset, expected.length(), StandardCharsets.US_ASCII));
    }

    private void validateSvg(byte[] bytes) throws Exception {
        DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
        factory.setNamespaceAware(true);
        factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        factory.setFeature("http://xml.org/sax/features/external-general-entities", false);
        factory.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
        factory.setXIncludeAware(false);
        factory.setExpandEntityReferences(false);
        factory.setAttribute(XMLConstants.ACCESS_EXTERNAL_DTD, "");
        factory.setAttribute(XMLConstants.ACCESS_EXTERNAL_SCHEMA, "");
        var document = factory.newDocumentBuilder().parse(new ByteArrayInputStream(bytes));
        Element root = document.getDocumentElement();
        if (!"svg".equals(root.getLocalName()) || !"http://www.w3.org/2000/svg".equals(root.getNamespaceURI())) {
            throw invalidPoster();
        }
        Set<String> elements = Set.of("svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline",
            "polygon", "text", "tspan", "defs", "linearGradient", "radialGradient", "stop", "clipPath",
            "mask", "title", "desc", "use", "symbol");
        Set<String> attributes = Set.of("id", "x", "y", "x1", "y1", "x2", "y2", "width", "height", "viewBox",
            "preserveAspectRatio", "d", "points", "cx", "cy", "r", "rx", "ry", "dx", "dy", "transform",
            "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-linecap",
            "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "opacity",
            "font-family", "font-size", "font-weight", "text-anchor", "dominant-baseline", "offset",
            "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "spreadMethod", "fx", "fy",
            "clip-path", "clip-rule", "mask", "maskUnits", "maskContentUnits", "href", "version");
        var nodes = document.getElementsByTagName("*");
        for (int i = 0; i < nodes.getLength(); i++) {
            Element element = (Element) nodes.item(i);
            if (!"http://www.w3.org/2000/svg".equals(element.getNamespaceURI()) || !elements.contains(element.getLocalName())) {
                throw invalidPoster();
            }
            var attrs = element.getAttributes();
            for (int j = 0; j < attrs.getLength(); j++) {
                Node attr = attrs.item(j);
                if (XMLConstants.XMLNS_ATTRIBUTE_NS_URI.equals(attr.getNamespaceURI())) {
                    continue;
                }
                String name = attr.getLocalName();
                String value = attr.getNodeValue().trim();
                if (!attributes.contains(name) || (attr.getNamespaceURI() != null
                    && !("http://www.w3.org/1999/xlink".equals(attr.getNamespaceURI()) && "href".equals(name)))) {
                    throw invalidPoster();
                }
                if ("href".equals(name) && !value.matches("#[A-Za-z_][A-Za-z0-9_.:-]*")) {
                    throw invalidPoster();
                }
                if (value.indexOf('\\') >= 0 || value.contains("/*") || value.contains("*/")
                    || (value.toLowerCase(Locale.ROOT).contains("url(") && !value.matches("url\\(#[A-Za-z_][A-Za-z0-9_.:-]*\\)"))) {
                    throw invalidPoster();
                }
            }
        }
        // Processing instructions can load external stylesheets even without a <style> element.
        for (Node node = document.getFirstChild(); node != null; node = node.getNextSibling()) {
            if (node.getNodeType() == Node.PROCESSING_INSTRUCTION_NODE) {
                throw invalidPoster();
            }
        }
    }

    private ResponseStatusException invalidPoster() {
        return new ResponseStatusException(HttpStatus.BAD_REQUEST, "封面内容与图片格式不符，或包含不支持的 SVG 内容；请使用有效的 JPG、PNG、WEBP 或静态 SVG 图片");
    }

    private record PosterFormat(String extension, String contentType) {
    }

    public record StoredUpload(UploadResponse response, Path path) {
    }
}
