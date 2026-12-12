package com.streamflex.backend.dto;

import java.util.List;

public record VipResponse(
    boolean loggedIn,
    boolean vipActive,
    boolean checkoutAvailable,
    String vipExpireAt,
    String heroTitle,
    String heroDescription,
    String ctaLabel,
    List<String> benefits,
    List<HomeSection> sections
) {
}
