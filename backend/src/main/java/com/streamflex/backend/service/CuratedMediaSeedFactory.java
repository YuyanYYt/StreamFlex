package com.streamflex.backend.service;

import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.MediaStatus;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;

public final class CuratedMediaSeedFactory {

    private static final List<String> POSTERS = List.of(
        "/images/poster-cosmic.svg",
        "/images/poster-frost.svg",
        "/images/poster-ocean.svg",
        "/images/poster-time.svg",
        "/images/poster-fog.svg",
        "/images/poster-voyager.svg",
        "/images/poster-nightwatch.svg",
        "/images/poster-wild.svg",
        "/images/poster-darkweb.svg",
        "/images/poster-earth.svg"
    );

    private static final List<List<String>> MOVIE_GENRES = List.of(
        List.of("剧情", "科幻"),
        List.of("动作", "惊悚"),
        List.of("悬疑", "冒险"),
        List.of("爱情", "奇幻"),
        List.of("纪录", "剧情")
    );

    private static final List<List<String>> SERIES_GENRES = List.of(
        List.of("剧情", "犯罪"),
        List.of("科幻", "冒险"),
        List.of("惊悚", "悬疑"),
        List.of("纪录", "真人秀"),
        List.of("自然", "奇幻")
    );

    private static final List<String> REGIONS = List.of("中国大陆", "华语", "欧美", "日韩", "东南亚");
    private static final List<String> MOVIE_QUALITIES = List.of("4K", "4K HDR", "HDR", "Dolby Vision", "IMAX");
    private static final List<String> SERIES_QUALITIES = List.of("4K", "4K HDR", "HDR", "杜比视界", "4K MAX");
    private static final List<String> BADGES = List.of("新片", "编辑精选", "热播", "高分推荐", "VIP 抢先");
    private static final List<String> CREATORS = List.of(
        "一号影像工作室",
        "StreamFlex 精选",
        "深夜影评局",
        "城市放映厅",
        "蔚蓝档案馆"
    );

    private CuratedMediaSeedFactory() {
    }

    public static List<MediaItem> createAdditionalMedia() {
        List<MediaItem> items = new ArrayList<>();
        for (int index = 0; index < 50; index++) {
            items.add(buildMovie(index));
        }
        for (int index = 0; index < 50; index++) {
            items.add(buildSeries(index));
        }
        return items;
    }

    private static MediaItem buildMovie(int index) {
        LocalDate releaseDate = LocalDate.of(2026 - index % 3, (index % 12) + 1, ((index * 3) % 20) + 8);
        OffsetDateTime publishedAt = OffsetDateTime.of(
            2026,
            ((index + 2) % 12) + 1,
            ((index * 2) % 20) + 8,
            10 + (index % 10),
            (index * 7) % 60,
            0,
            0,
            ZoneOffset.UTC
        );
        boolean vipOnly = index % 6 == 0;
        String badge = vipOnly ? "VIP 抢先" : BADGES.get(index % (BADGES.size() - 1));
        List<String> genres = MOVIE_GENRES.get(index % MOVIE_GENRES.size());
        String title = "精选电影 " + String.format("%02d", index + 1);

        return new MediaItem(
            "movie-extra-" + String.format("%02d", index + 1),
            "movie",
            title,
            "特别剪辑 " + ((index % 5) + 1),
            genres,
            releaseDate.getYear(),
            REGIONS.get(index % REGIONS.size()),
            7.8 + (index % 18) * 0.1,
            String.format("%d:%02d:%02d", 1 + (index % 2), 32 + (index * 5) % 27, (index * 11) % 60),
            MOVIE_QUALITIES.get(index % MOVIE_QUALITIES.size()),
            vipOnly,
            POSTERS.get(index % POSTERS.size()),
            "/media/streamflex-demo.mp4",
            title + " 的演示简介，用于后台和片库联调测试。",
            List.of("标签-" + (index % 4), genres.get(0), badge),
            82.0 + (index % 15),
            220_000L + index * 18_500L,
            publishedAt.toString(),
            releaseDate.toString(),
            badge,
            CREATORS.get(index % CREATORS.size()),
            (36 + index * 3) + "万关注",
            MediaStatus.PUBLISHED,
            publishedAt.toString(),
            publishedAt.toString()
        );
    }

    private static MediaItem buildSeries(int index) {
        LocalDate releaseDate = LocalDate.of(2026 - index % 3, ((index + 5) % 12) + 1, ((index * 4) % 20) + 6);
        OffsetDateTime publishedAt = OffsetDateTime.of(
            2026,
            ((index + 4) % 12) + 1,
            ((index * 3) % 20) + 6,
            9 + (index % 9),
            (index * 9) % 60,
            0,
            0,
            ZoneOffset.UTC
        );
        boolean vipOnly = index % 5 == 0;
        String badge = vipOnly ? "会员连更" : List.of("口碑剧集", "本周上新", "追更推荐", "主编严选").get(index % 4);
        List<String> genres = SERIES_GENRES.get(index % SERIES_GENRES.size());
        String title = "精选剧集 " + String.format("%02d", index + 1);

        return new MediaItem(
            "series-extra-" + String.format("%02d", index + 1),
            "series",
            title,
            "第 " + ((index % 3) + 1) + " 季",
            genres,
            releaseDate.getYear(),
            REGIONS.get((index + 2) % REGIONS.size()),
            8.0 + (index % 17) * 0.1,
            String.format("%02d:00", 42 + (index * 2) % 18),
            SERIES_QUALITIES.get(index % SERIES_QUALITIES.size()),
            vipOnly,
            POSTERS.get((index + 3) % POSTERS.size()),
            "/media/streamflex-demo.mp4",
            title + " 的演示简介，用于后台和片库联调测试。",
            List.of("剧情线-" + (index % 5), genres.get(0), badge),
            84.0 + (index % 14),
            180_000L + index * 16_800L,
            publishedAt.toString(),
            releaseDate.toString(),
            badge,
            CREATORS.get((index + 4) % CREATORS.size()),
            (28 + index * 2) + "万关注",
            MediaStatus.PUBLISHED,
            publishedAt.toString(),
            publishedAt.toString()
        );
    }
}
