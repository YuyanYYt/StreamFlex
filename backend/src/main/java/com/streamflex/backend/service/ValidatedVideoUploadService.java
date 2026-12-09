package com.streamflex.backend.service;

import com.streamflex.backend.dto.UploadResponse;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

/**
 * Synchronous upload gate: the response is only returned with {@code ready=true}
 * after the video was understood, chunked, embedded and written to the knowledge
 * base. It runs the same job as the asynchronous endpoint and waits for it.
 */
@Service
public class ValidatedVideoUploadService {

    private final VideoIndexService videoIndexService;

    public ValidatedVideoUploadService(VideoIndexService videoIndexService) {
        this.videoIndexService = videoIndexService;
    }

    public UploadResponse uploadAndIndex(MultipartFile file, Runnable onStored) {
        String jobId = videoIndexService.submitUpload(file).jobId();
        onStored.run();
        return videoIndexService.awaitUpload(jobId);
    }
}
