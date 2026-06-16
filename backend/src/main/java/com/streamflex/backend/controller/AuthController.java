package com.streamflex.backend.controller;

import com.streamflex.backend.dto.AuthResponse;
import com.streamflex.backend.dto.LoginRequest;
import com.streamflex.backend.dto.RegisterRequest;
import com.streamflex.backend.dto.UserView;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.security.TokenService;
import com.streamflex.backend.service.UserService;
import com.streamflex.backend.service.ViewMapper;
import jakarta.validation.Valid;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final UserService userService;
    private final TokenService tokenService;
    private final ViewMapper viewMapper;

    public AuthController(UserService userService, TokenService tokenService, ViewMapper viewMapper) {
        this.userService = userService;
        this.tokenService = tokenService;
        this.viewMapper = viewMapper;
    }

    @PostMapping("/register")
    public AuthResponse register(@Valid @RequestBody RegisterRequest request) {
        UserAccount user = userService.register(request);
        return new AuthResponse(tokenService.generateToken(user), viewMapper.toUserView(user));
    }

    @PostMapping("/login")
    public AuthResponse login(@Valid @RequestBody LoginRequest request) {
        UserAccount user = userService.authenticate(request.email(), request.password());
        return new AuthResponse(tokenService.generateToken(user), viewMapper.toUserView(user));
    }

    @GetMapping("/me")
    public UserView me(Authentication authentication) {
        AuthenticatedUser authenticatedUser = (AuthenticatedUser) authentication.getPrincipal();
        return viewMapper.toUserView(userService.requireUser(authenticatedUser.userId()));
    }
}
