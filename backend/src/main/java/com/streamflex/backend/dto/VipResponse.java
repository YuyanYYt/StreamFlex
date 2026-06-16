package com.streamflex.backend.dto;

import java.util.List;

public record VipResponse(
    boolean loggedIn,
    boolean vipActive,
    String vipExpireAt,
    String heroTitle,
    String heroDescription,
    String ctaLabel,
    List<String> benefits,
    List<HomeSection> sections
) {
}
