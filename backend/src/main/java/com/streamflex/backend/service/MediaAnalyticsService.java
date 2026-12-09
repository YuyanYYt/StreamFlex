package com.streamflex.backend.service;

import java.util.regex.Pattern;
import com.streamflex.backend.dto.AdminTrendPoint;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.stereotype.Service;

@Service
public class MediaAnalyticsService {

    // Bound retained anonymous identifiers per film and UTC day. Views continue counting after the cap.
    private static final int MAX_DAILY_VIEWERS = 4096;
    private static final Pattern VIEWER_ID = Pattern.compile("[A-Za-z0-9_-]{1,64}");
    private static final int MAX_TRACKED_DAYS = 30;
    private static final DateTimeFormatter DATE_FORMATTER = DateTimeFormatter.ISO_LOCAL_DATE;

    private final Map<String, MediaAnalyticsState> analyticsByMedia = new ConcurrentHashMap<>();

    public long recordView(String mediaId, String viewerId) {
        Instant now = Instant.now();
        LocalDate today = LocalDate.now(ZoneOffset.UTC);
        return state(mediaId).recordView(today, now, viewerId);
    }

    public long recordCompletion(String mediaId) {
        LocalDate today = LocalDate.now(ZoneOffset.UTC);
        return state(mediaId).recordCompletion(today);
    }

    public long getAdditionalViews(String mediaId) {
        MediaAnalyticsState state = analyticsByMedia.get(mediaId);
        return state == null ? 0 : state.totalViews();
    }

    public long getCompletionCount(String mediaId) {
        return snapshot(mediaId).completionCount();
    }

    public String getLastViewedAt(String mediaId) {
        Instant lastViewedAt = snapshot(mediaId).lastViewedAt();
        return lastViewedAt == null ? null : DateTimeFormatter.ISO_INSTANT.format(lastViewedAt);
    }

    public long getViewsLastDays(String mediaId, int days) {
        return sumTrend(snapshot(mediaId).dailyViews(), days);
    }

    public long getAggregateViewsLastDays(int days) {
        return analyticsByMedia.keySet().stream().mapToLong(mediaId -> getViewsLastDays(mediaId, days)).sum();
    }

    public double getCompletionRate(String mediaId) {
        AnalyticsSnapshot snapshot = snapshot(mediaId);
        return percentage(snapshot.completionCount(), snapshot.totalViews());
    }

    public double getAggregateCompletionRate() {
        long totalViews = analyticsByMedia.keySet().stream().mapToLong(this::getAdditionalViews).sum();
        long totalCompletions = analyticsByMedia.keySet().stream().mapToLong(this::getCompletionCount).sum();
        return percentage(totalCompletions, totalViews);
    }

    public List<AdminTrendPoint> getTrend(String mediaId, int days) {
        AnalyticsSnapshot snapshot = snapshot(mediaId);
        return buildTrend(days, snapshot.dailyViews(), snapshot.dailyCompletions(), snapshot.dailyViewerIds());
    }

    public List<AdminTrendPoint> getAggregateTrend(int days) {
        Map<LocalDate, Long> dailyViews = new HashMap<>();
        Map<LocalDate, Long> dailyCompletions = new HashMap<>();
        Map<LocalDate, Set<String>> dailyViewerIds = new HashMap<>();

        analyticsByMedia.values().forEach(state -> {
            AnalyticsSnapshot snapshot = state.snapshot();
            snapshot.dailyViews().forEach((date, count) -> dailyViews.merge(date, count, Long::sum));
            snapshot.dailyCompletions().forEach((date, count) -> dailyCompletions.merge(date, count, Long::sum));
            snapshot.dailyViewerIds().forEach((date, viewerIds) ->
                dailyViewerIds.computeIfAbsent(date, ignored -> new HashSet<>()).addAll(viewerIds)
            );
        });

        return buildTrend(days, dailyViews, dailyCompletions, dailyViewerIds);
    }

    public void purgeMedia(String mediaId) {
        analyticsByMedia.remove(mediaId);
    }

    private MediaAnalyticsState state(String mediaId) {
        return analyticsByMedia.computeIfAbsent(mediaId, ignored -> new MediaAnalyticsState());
    }

    private AnalyticsSnapshot snapshot(String mediaId) {
        return analyticsByMedia.getOrDefault(mediaId, new MediaAnalyticsState()).snapshot();
    }

    private long sumTrend(Map<LocalDate, Long> source, int days) {
        LocalDate today = LocalDate.now(ZoneOffset.UTC);
        LocalDate start = today.minusDays(Math.max(0, days - 1L));
        return source.entrySet().stream()
            .filter(entry -> !entry.getKey().isBefore(start))
            .mapToLong(Map.Entry::getValue)
            .sum();
    }

    private List<AdminTrendPoint> buildTrend(
        int days,
        Map<LocalDate, Long> dailyViews,
        Map<LocalDate, Long> dailyCompletions,
        Map<LocalDate, Set<String>> dailyViewerIds
    ) {
        int normalizedDays = Math.max(1, Math.min(days, MAX_TRACKED_DAYS));
        LocalDate today = LocalDate.now(ZoneOffset.UTC);
        LocalDate start = today.minusDays(normalizedDays - 1L);
        List<AdminTrendPoint> points = new ArrayList<>();
        for (LocalDate cursor = start; !cursor.isAfter(today); cursor = cursor.plusDays(1)) {
            points.add(new AdminTrendPoint(
                DATE_FORMATTER.format(cursor),
                dailyViews.getOrDefault(cursor, 0L),
                dailyCompletions.getOrDefault(cursor, 0L),
                dailyViewerIds.getOrDefault(cursor, Set.of()).size()
            ));
        }
        return points;
    }

    private double percentage(long numerator, long denominator) {
        if (denominator <= 0) {
            return 0.0;
        }
        return Math.round((numerator * 10000.0) / denominator) / 100.0;
    }

    private static final class MediaAnalyticsState {

        private long totalViews;
        private long completionCount;
        private Instant lastViewedAt;
        private final Map<LocalDate, Long> dailyViews = new HashMap<>();
        private final Map<LocalDate, Long> dailyCompletions = new HashMap<>();
        private final Map<LocalDate, Set<String>> dailyViewerIds = new HashMap<>();

        synchronized long totalViews() {
            return totalViews;
        }

        synchronized long recordView(LocalDate today, Instant now, String viewerId) {
            prune(today);
            totalViews += 1;
            dailyViews.merge(today, 1L, Long::sum);
            if (viewerId != null && VIEWER_ID.matcher(viewerId).matches()) {
                Set<String> viewers = dailyViewerIds.computeIfAbsent(today, ignored -> new HashSet<>());
                if (viewers.size() < MAX_DAILY_VIEWERS) viewers.add(viewerId);
            }
            lastViewedAt = now;
            return totalViews;
        }

        synchronized long recordCompletion(LocalDate today) {
            prune(today);
            completionCount += 1;
            dailyCompletions.merge(today, 1L, Long::sum);
            return completionCount;
        }

        synchronized AnalyticsSnapshot snapshot() {
            Map<LocalDate, Set<String>> viewerCopy = new HashMap<>();
            dailyViewerIds.forEach((date, viewerIds) -> viewerCopy.put(date, Set.copyOf(viewerIds)));
            return new AnalyticsSnapshot(
                totalViews,
                completionCount,
                lastViewedAt,
                Map.copyOf(dailyViews),
                Map.copyOf(dailyCompletions),
                Map.copyOf(viewerCopy)
            );
        }

        private void prune(LocalDate today) {
            LocalDate cutoff = today.minusDays(MAX_TRACKED_DAYS - 1L);
            dailyViews.keySet().removeIf(date -> date.isBefore(cutoff));
            dailyCompletions.keySet().removeIf(date -> date.isBefore(cutoff));
            dailyViewerIds.keySet().removeIf(date -> date.isBefore(cutoff));
        }
    }

    private record AnalyticsSnapshot(
        long totalViews,
        long completionCount,
        Instant lastViewedAt,
        Map<LocalDate, Long> dailyViews,
        Map<LocalDate, Long> dailyCompletions,
        Map<LocalDate, Set<String>> dailyViewerIds
    ) {
    }
}
