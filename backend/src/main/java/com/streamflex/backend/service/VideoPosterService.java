package com.streamflex.backend.service;

import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.model.KnowledgeDocumentEntity;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.repository.KnowledgeDocumentRepository;
import com.streamflex.backend.service.AiAgentClient.AgentIndexVideoResponse;
import com.streamflex.backend.service.AiAgentClient.AgentPosterRequest;
import com.streamflex.backend.service.AiAgentClient.AgentVideoChapter;
import com.streamflex.backend.service.AiAgentClient.AgentVideoHighlight;
import java.nio.file.Path;
import java.util.List;
import java.util.function.Supplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class VideoPosterService {
    private static final Logger log = LoggerFactory.getLogger(VideoPosterService.class);
    private final FileStorageService files;
    private final MediaSourceResolver sources;
    private final AiAgentClient agent;
    private final KnowledgeDocumentRepository documents;
    private final RagKnowledgeService knowledge;
    private final ContentService content;

    public VideoPosterService(FileStorageService files, MediaSourceResolver sources, AiAgentClient agent,
                              KnowledgeDocumentRepository documents, RagKnowledgeService knowledge, ContentService content) {
        this.files = files;
        this.sources = sources;
        this.agent = agent;
        this.documents = documents;
        this.knowledge = knowledge;
        this.content = content;
    }

    static boolean missing(String url) {
        return !StringUtils.hasText(url) || url.trim().matches("/images/poster-[A-Za-z0-9_-]+[.]svg([?#].*)?");
    }

    private static boolean automatic(String url) {
        return url != null && url.matches("/uploads/posters/auto-[a-f0-9]{64}[.]jpg");
    }

    static String selectPoster(MediaItem existing, AdminMediaUpsertRequest request) {
        String previous = existing.posterUrl();
        String incoming = request.posterUrl() == null ? "" : request.posterUrl().trim();
        if (!missing(incoming)) return incoming;
        // An editor can still be displaying an old placeholder when a background job finishes.
        if (!missing(previous) && (!automatic(previous) || existing.videoUrl().equals(request.videoUrl().trim()))) {
            return previous;
        }
        return incoming;
    }

    /** Retry from the saved analysis before taking the edit lock. Explicit custom images take priority. */
    public AdminMediaUpsertRequest prepareSave(AdminMediaUpsertRequest request, String mediaId) {
        String video = request.videoUrl().trim();
        if (!video.startsWith(MediaSourceResolver.UPLOADED_VIDEO_PREFIX)
                || (!missing(request.posterUrl()) && !automatic(request.posterUrl()))) return request;
        if (mediaId != null && missing(request.posterUrl())) {
            String previous = content.requireMedia(mediaId).posterUrl();
            if (!missing(previous) && !automatic(previous)) return request;
        }
        return documents.findByUploadUrl(video)
            .map(doc -> request.withPoster(ensure(video, doc.getChecksum(), () -> fromDocument(doc))))
            .orElse(request);
    }

    private record Analysis(String title, String summary, List<String> tags,
                            List<AgentVideoHighlight> highlights, List<AgentVideoChapter> chapters) {}

    private Analysis fromDocument(KnowledgeDocumentEntity doc) {
        var outline = knowledge.outlineForDocument(doc);
        return new Analysis(doc.getTitle(), outline.summary(), outline.tags(),
            outline.highlights().stream().map(h -> new AgentVideoHighlight(
                h.startSeconds(), h.endSeconds(), h.title(), h.reason(), h.posterCandidate())).toList(),
            outline.chapters().stream().map(c -> new AgentVideoChapter(
                c.startSeconds(), c.endSeconds(), c.title(), c.summary())).toList());
    }

    void prepareIndex(String video, String digest, AgentIndexVideoResponse result) {
        ensure(video, digest, () -> new Analysis(result.suggestedTitle(), result.summary(), result.tags(),
            result.highlights(), result.chapters()));
    }

    void prepareReuse(String video, String digest, String version, AiAgentClient.AgentVectorizeResponse probe) {
        ensure(video, digest, () -> knowledge.reusableDocument(digest, version, probe.model(), probe.dimensions())
            .map(this::fromDocument).orElse(null));
    }

    /** The agent receives only the analysis of this source. No network work under publication locks. */
    private String ensure(String video, String digest, Supplier<Analysis> analysis) {
        try {
            String existing = files.automaticPoster(digest);
            if (existing != null) return existing;
            Analysis data = analysis.get();
            if (data == null) return null;
            var source = sources.resolve(video);
            String summary = String.join(" ", data.title() == null ? "" : data.title(), data.summary(),
                data.tags() == null ? "" : String.join(" ", data.tags()));
            var request = new AgentPosterRequest(source.localPath(), source.remoteUrl(), source.isLocal() ? null : digest,
                summary, data.highlights() == null ? List.of() : data.highlights(),
                data.chapters() == null ? List.of() : data.chapters());
            return files.storeAutomaticPoster(digest, agent.videoPoster(request));
        } catch (RuntimeException failure) {
            // Cover selection is optional. A failed thumbnail must not invalidate the completed analysis.
            log.warn("Automatic poster unavailable ({})", failure.getClass().getSimpleName());
            return null;
        }
    }

    void applyIndexedPoster(String mediaId, String video, String digest) {
        String poster = files.automaticPoster(digest);
        if (poster != null) content.fillMissingPoster(mediaId, video, poster);
    }

    /** Repair a previously indexed film without modifying its metadata, visibility or analysis. */
    public String fillMissing(MediaItem media) {
        if (!missing(media.posterUrl())) return media.posterUrl();
        var document = documents.findByMediaId(media.id()).orElseThrow(() ->
            new ResponseStatusException(HttpStatus.CONFLICT, "视频尚未完成解析，暂时无法根据剧情选取封面"));
        var source = sources.resolve(media.videoUrl());
        if (source.isLocal() && !MediaSourceResolver.sha256(Path.of(source.localPath())).equals(document.getChecksum())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "原片与解析结果不匹配，请先重建视频资料");
        }
        String poster = ensure(media.videoUrl(), document.getChecksum(), () -> fromDocument(document));
        if (poster == null) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "未能生成封面，请检查片源或手动选择图片");
        }
        if (!content.fillMissingPoster(media.id(), media.videoUrl(), poster)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "片源或封面已更改，请刷新后重试");
        }
        return poster;
    }
}
