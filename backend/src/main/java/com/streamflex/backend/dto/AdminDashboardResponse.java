package com.streamflex.backend.dto;

import java.util.List;

public record AdminDashboardResponse(
    AdminOverview overview,
    List<AdminTrendPoint> playTrend7d,
    List<AdminMediaView> topViewedMedia,
    List<AdminMediaView> recentMedia,
    List<AdminCommentView> recentComments,
    List<AdminUserView> activeUsers
) {
}
