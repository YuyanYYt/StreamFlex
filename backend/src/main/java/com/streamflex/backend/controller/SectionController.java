package com.streamflex.backend.controller;

import com.streamflex.backend.dto.SectionFeedResponse;
import com.streamflex.backend.service.ContentService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/sections")
public class SectionController {

    private final ContentService contentService;

    public SectionController(ContentService contentService) {
        this.contentService = contentService;
    }

    @GetMapping("/{sectionId}")
    public SectionFeedResponse getSection(
        @PathVariable String sectionId,
        @RequestParam(defaultValue = "1") int page,
        @RequestParam(defaultValue = "18") int pageSize
    ) {
        return contentService.getSection(sectionId, page, pageSize);
    }
}
