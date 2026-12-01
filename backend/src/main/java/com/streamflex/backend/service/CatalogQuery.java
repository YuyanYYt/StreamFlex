package com.streamflex.backend.service;

import com.streamflex.backend.model.MediaItem;
import java.text.Normalizer;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/** Matches the public catalog by title, type and descriptive metadata. */
final class CatalogQuery {

    private static final Pattern QUOTED_TITLE = Pattern.compile("《([^》]+)》");
    private static final Pattern COUNT = Pattern.compile("([1-9]|[一二两三四五六七八九])\\s*(?:部|个)(?!分)");
    private static final Pattern REQUEST_WORDS = Pattern.compile(
        "帮我|给我|请问|请|推荐|找片|我?想找|我?想看|适合|今晚|现有|本站|平台|片库|比较|最好"
            + "|一些|一点|内容|作品|好看的|能看的|看的"
    );
    private static final Pattern ACCESS_WORDS = Pattern.compile(
        "优先免费|免费优先|只看免费|仅限免费|只要免费|只推荐免费|只找免费|非会员|不要会员|不用会员|免费的?|vip|会员专享|会员"
    );

    private final String titleQuery;
    private final List<String> quotedTitles;
    private final List<String> terms;
    private final boolean preferFree;
    private final boolean freeOnly;
    private final String type;
    private final int limit;

    CatalogQuery(String text) {
        String query = normalize(text);
        titleQuery = normalizeTitle(query);
        quotedTitles = QUOTED_TITLE.matcher(query).results().map(match -> normalizeTitle(match.group(1))).toList();
        String withoutTitles = QUOTED_TITLE.matcher(query).replaceAll(" ");
        type = withoutTitles.contains("电影") ? "movie"
            : withoutTitles.matches(".*(?:剧集|电视剧|连续剧).*") ? "series" : "";
        preferFree = withoutTitles.matches(".*(?:免费|非会员|不要会员|不用会员).*");
        freeOnly = preferFree && !withoutTitles.matches(".*(?:优先免费|免费优先|免费吗|能免费|是否免费).*");
        var count = COUNT.matcher(withoutTitles);
        limit = count.find() ? requestedCount(count.group(1)) : 3;
        String topical = COUNT.matcher(withoutTitles.replaceAll("每(?:部|个)[^，。！？,.!?]*(?:入口|链接)", " ")).replaceAll(" ");
        topical = ACCESS_WORDS.matcher(topical).replaceAll(" ");
        topical = REQUEST_WORDS.matcher(topical).replaceAll(" ")
            .replaceAll("电视剧|连续剧|剧集|电影", " ")
            .replaceAll("纪录片", "纪录").replaceAll("悬疑推理|推理|探案", "悬疑")
            .replace("轻松", "喜剧");
        terms = Arrays.stream(topical.split("[\\p{P}\\p{Z}\\s]+"))
            .filter(term -> !term.isBlank() && !term.matches("的|吗|吧|有|个|片|和|或|类|看|一"))
            .distinct()
            .toList();
    }

    static String normalize(String text) {
        return Normalizer.normalize(text == null ? "" : text, Normalizer.Form.NFKC)
            .strip().toLowerCase(Locale.ROOT);
    }

    static String normalizeTitle(String text) {
        return normalize(text).replaceAll("[《》「」【】]", "").strip();
    }

    private static int requestedCount(String value) {
        int chinese = "一二三四五六七八九".indexOf(value.equals("两") ? "二" : value);
        return chinese >= 0 ? chinese + 1 : Integer.parseInt(value);
    }

    boolean namedTitle() {
        return !quotedTitles.isEmpty();
    }

    boolean mentionedTitle(MediaItem item) {
        String title = normalizeTitle(item.title());
        return title.equals(titleQuery)
            || quotedTitles.stream().anyMatch(title::equals)
            || (quotedTitles.isEmpty() && title.length() > 1 && titleQuery.contains(title));
    }

    boolean exactTitle(MediaItem item) {
        return normalizeTitle(item.title()).equals(titleQuery);
    }

    boolean allows(MediaItem item) {
        return (type.isEmpty() || type.equals(item.type())) && (!freeOnly || !item.vipOnly());
    }

    boolean preferFree() {
        return preferFree;
    }

    int limit() {
        return Math.min(6, limit);
    }

    int score(MediaItem item) {
        if (titleQuery.isEmpty()) {
            return 1;
        }
        if (mentionedTitle(item) && (!freeOnly || !item.vipOnly())) {
            return 100;
        }
        if (namedTitle() || !allows(item)) {
            return 0;
        }
        String title = normalize(item.title());
        String facets = normalize(String.join(" ", item.genres()) + " " + String.join(" ", item.tags()));
        String details = normalize(item.subtitle() + " " + item.description() + " " + item.region() + " " + item.year());
        if (terms.isEmpty()) {
            return 1;
        }
        int score = 0;
        for (String term : terms) {
            if (title.contains(term)) {
                score += 12;
            } else if (facets.contains(term)) {
                score += 8;
            } else if (details.contains(term)) {
                score += 3;
            } else {
                // A combined Chinese phrase can contain a full genre even without spaces.
                boolean matchesGenre = item.genres().stream().map(CatalogQuery::normalize)
                    .anyMatch(genre -> genre.length() >= 2 && (
                        term.equals(genre + "片") || term.equals(genre + "故事") || term.equals(genre + "类")
                    ));
                if (!matchesGenre) {
                    return 0;
                }
                score += 6;
            }
        }
        return score;
    }
}
