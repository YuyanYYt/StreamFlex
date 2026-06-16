package com.streamflex.backend.controller;

import com.streamflex.backend.dto.HomeResponse;
import com.streamflex.backend.service.ContentService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class HomeController {

    private final ContentService contentService;

    public HomeController(ContentService contentService) {
        this.contentService = contentService;
    }

    @GetMapping("/home")
    public HomeResponse getHome() {
        return contentService.getHome();
    }
}
