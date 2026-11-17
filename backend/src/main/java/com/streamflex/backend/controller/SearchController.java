package com.streamflex.backend.controller;

import com.streamflex.backend.dto.SearchSuggestionResponse;
import com.streamflex.backend.dto.SemanticSearchResponse;
import com.streamflex.backend.service.SearchService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/search")
public class SearchController {

    private final SearchService searchService;

    public SearchController(SearchService searchService) {
        this.searchService = searchService;
    }

    @GetMapping("/suggestions")
    public SearchSuggestionResponse suggestions(@RequestParam(required = false, defaultValue = "") String q) {
        return searchService.suggest(q);
    }

    @GetMapping("/semantic")
    public SemanticSearchResponse semantic(
        @RequestParam String q,
        @RequestParam(defaultValue = "6") int limit
    ) {
        return searchService.semantic(q, limit);
    }
}
