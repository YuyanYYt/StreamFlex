package com.streamflex.backend.controller;

import com.streamflex.backend.dto.SearchSuggestionResponse;
import com.streamflex.backend.dto.SemanticSearchResponse;
import com.streamflex.backend.service.SearchService;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.UserService;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/search")
public class SearchController {

    private final SearchService searchService;

    private final UserService userService;

    public SearchController(SearchService searchService, UserService userService) {
        this.userService = userService;
        this.searchService = searchService;
    }

    @GetMapping("/suggestions")
    public SearchSuggestionResponse suggestions(@RequestParam(required = false, defaultValue = "") String q) {
        return searchService.suggest(q);
    }

    @GetMapping("/semantic")
    public SemanticSearchResponse semantic(
        @RequestParam String q,
        @RequestParam(defaultValue = "6") int limit, Authentication authentication
    ) {
        boolean includeVip = authentication != null && authentication.getPrincipal() instanceof AuthenticatedUser user
            && userService.findActiveById(user.userId()).filter(UserAccount::isVipActive).isPresent();
        return searchService.semantic(q, limit, includeVip);
    }
}
