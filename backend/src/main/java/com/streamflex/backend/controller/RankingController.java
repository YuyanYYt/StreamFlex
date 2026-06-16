package com.streamflex.backend.controller;

import com.streamflex.backend.dto.RankingResponse;
import com.streamflex.backend.service.ContentService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class RankingController {

    private final ContentService contentService;

    public RankingController(ContentService contentService) {
        this.contentService = contentService;
    }

    @GetMapping("/rankings")
    public RankingResponse getRankings() {
        return contentService.getRankings();
    }
}
