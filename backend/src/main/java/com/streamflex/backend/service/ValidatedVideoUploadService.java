package com.streamflex.backend.service;

import com.streamflex.backend.dto.UploadResponse;
import java.io.InputStream;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.HexFormat;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

@Service
public class ValidatedVideoUploadService {

    private final FileStorageService fileStorageService;
    private final RagKnowledgeService ragKnowledgeService;

    public ValidatedVideoUploadService(
        FileStorageService fileStorageService,
        RagKnowledgeService ragKnowledgeService
    ) {
        this.fileStorageService = fileStorageService;
        this.ragKnowledgeService = ragKnowledgeService;
    }

    public UploadResponse uploadAndIndex(MultipartFile file) {
        FileStorageService.StoredUpload stored = fileStorageService.storeVideoForValidation(file);
        String uploadUrl = stored.response().url();
        try {
            String checksum = sha256(stored.path());
            RagKnowledgeService.IngestedKnowledge knowledge = ragKnowledgeService.ingestUpload(
                uploadUrl,
                stored.path().toAbsolutePath().normalize().toString(),
                file.getOriginalFilename() == null ? stored.response().filename() : file.getOriginalFilename(),
                checksum
            );
            return new UploadResponse(
                stored.response().url(),
                stored.response().filename(),
                stored.response().contentType(),
                stored.response().size(),
                true,
                knowledge.knowledgeId(),
                knowledge.summary(),
                knowledge.chunkCount(),
                knowledge.embeddingModel(),
                knowledge.embeddingDimensions(),
                knowledge.sampledFrames(),
                knowledge.audioTrackPresent(),
                knowledge.audioSummarySegmentCount(),
                knowledge.audioSummaryModel()
            );
        } catch (ResponseStatusException exception) {
            rollback(stored);
            throw exception;
        } catch (Exception exception) {
            rollback(stored);
            throw new ResponseStatusException(
                HttpStatus.BAD_GATEWAY,
                "视频解析或 RAG 知识库写入失败：" + safeMessage(exception)
            );
        }
    }

    private void rollback(FileStorageService.StoredUpload stored) {
        ragKnowledgeService.deleteByUploadUrl(stored.response().url());
        fileStorageService.deleteStoredFile(stored.path());
    }

    private String sha256(java.nio.file.Path path) {
        try (InputStream input = Files.newInputStream(path)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[64 * 1024];
            int read;
            while ((read = input.read(buffer)) >= 0) {
                if (read > 0) {
                    digest.update(buffer, 0, read);
                }
            }
            return HexFormat.of().formatHex(digest.digest());
        } catch (Exception exception) {
            throw new IllegalStateException("视频校验和计算失败", exception);
        }
    }

    private String safeMessage(Exception exception) {
        String message = exception.getMessage();
        return message == null || message.isBlank() ? exception.getClass().getSimpleName() : message;
    }
}
