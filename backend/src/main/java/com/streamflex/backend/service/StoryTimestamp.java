package com.streamflex.backend.service;

import java.util.OptionalInt;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class StoryTimestamp {

    private static final Pattern CLOCK = Pattern.compile(
        "(?<![\\d:：])(?:(\\d{1,3})[:：])?(\\d{1,3})[:：]([0-5]\\d)(?![\\d:：])"
    );
    private static final Pattern SPOKEN = Pattern.compile(
        "(?<![\\d.])(?:(?:(?<hours>\\d{1,3})\\s*小时\\s*)?(?<minutes>\\d{1,3})\\s*分(?:钟)?"
            + "(?:\\s*(?:(?<seconds>[0-5]?\\d)\\s*秒(?:钟)?|(?<half>半)))?|(?<secondsOnly>\\d{1,5})\\s*秒(?:钟)?)"
    );
    private static final Pattern LEADING_CUE = Pattern.compile("(?:视频|影片|片中|播放到|进度条|第|在|从|到)(?:的|中|里)?\\s*$");
    private static final Pattern TRAILING_CUE = Pattern.compile(
        "^的?(?:附近|左右|部分|位置|时|处|内容|那(?:一)?段|这(?:一)?段|讲了什么|说了什么|发生了什么)"
    );

    private StoryTimestamp() {
    }

    static OptionalInt find(String query) {
        Matcher clock = CLOCK.matcher(query);
        while (clock.find()) {
            int hours = number(clock.group(1));
            int minutes = number(clock.group(2));
            if (clock.group(1) == null || minutes < 60) {
                return OptionalInt.of(hours * 3600 + minutes * 60 + number(clock.group(3)));
            }
        }

        Matcher spoken = SPOKEN.matcher(query);
        while (spoken.find()) {
            String before = query.substring(0, spoken.start()).strip();
            String after = query.substring(spoken.end()).strip();
            if ((before.isEmpty() && after.isEmpty())
                || LEADING_CUE.matcher(before).find() || TRAILING_CUE.matcher(after).find()) {
                int seconds = spoken.group("half") == null ? number(spoken.group("seconds")) : 30;
                return OptionalInt.of(number(spoken.group("hours")) * 3600 + number(spoken.group("minutes")) * 60
                    + seconds + number(spoken.group("secondsOnly")));
            }
        }
        return OptionalInt.empty();
    }

    private static int number(String value) {
        return value == null ? 0 : Integer.parseInt(value);
    }
}
