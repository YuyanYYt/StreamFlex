package com.streamflex.backend.service;

import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Keyword side of hybrid retrieval. Text is reduced to a set of terms: lower-cased
 * latin/digit words plus overlapping bigrams of CJK runs, which works for Chinese
 * without a word segmenter. Scores are IDF-weighted query-term coverage in [0, 1].
 */
final class LexicalScorer {

    private LexicalScorer() {
    }

    static Set<String> terms(String text) {
        Set<String> terms = new HashSet<>();
        if (text == null || text.isBlank()) {
            return terms;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        StringBuilder word = new StringBuilder();
        StringBuilder cjk = new StringBuilder();
        for (int offset = 0; offset < normalized.length(); ) {
            int codePoint = normalized.codePointAt(offset);
            offset += Character.charCount(codePoint);
            if (isCjk(codePoint)) {
                flushWord(word, terms);
                cjk.appendCodePoint(codePoint);
            } else if (Character.isLetterOrDigit(codePoint)) {
                flushCjk(cjk, terms);
                word.appendCodePoint(codePoint);
            } else {
                flushWord(word, terms);
                flushCjk(cjk, terms);
            }
        }
        flushWord(word, terms);
        flushCjk(cjk, terms);
        return terms;
    }

    /** Inverse document frequency of every query term over the candidate set. */
    static Map<String, Double> inverseDocumentFrequency(Set<String> queryTerms, Collection<Set<String>> documents) {
        Map<String, Double> weights = new HashMap<>();
        int total = Math.max(1, documents.size());
        for (String term : queryTerms) {
            int frequency = 0;
            for (Set<String> document : documents) {
                if (document.contains(term)) {
                    frequency++;
                }
            }
            weights.put(term, Math.log(1.0 + (total - frequency + 0.5) / (frequency + 0.5)));
        }
        return weights;
    }

    static double score(Set<String> queryTerms, Map<String, Double> weights, Set<String> documentTerms) {
        if (queryTerms.isEmpty() || documentTerms.isEmpty()) {
            return 0;
        }
        double matched = 0;
        double total = 0;
        for (String term : queryTerms) {
            double weight = weights.getOrDefault(term, 1.0);
            total += weight;
            if (documentTerms.contains(term)) {
                matched += weight;
            }
        }
        return total <= 0 ? 0 : matched / total;
    }

    /** Extra credit when a model-extracted keyword literally appears in the query. */
    static double keywordBonus(String query, List<String> keywords) {
        if (keywords == null || keywords.isEmpty() || query == null) {
            return 0;
        }
        String normalizedQuery = query.toLowerCase(Locale.ROOT);
        long hits = keywords.stream()
            .filter(keyword -> keyword != null && keyword.length() >= 2)
            .filter(keyword -> normalizedQuery.contains(keyword.toLowerCase(Locale.ROOT)))
            .count();
        return Math.min(0.2, hits * 0.1);
    }

    static double jaccard(Set<String> left, Set<String> right) {
        if (left.isEmpty() || right.isEmpty()) {
            return 0;
        }
        Set<String> smaller = left.size() <= right.size() ? left : right;
        Set<String> larger = smaller == left ? right : left;
        int shared = 0;
        for (String term : smaller) {
            if (larger.contains(term)) {
                shared++;
            }
        }
        return (double) shared / (left.size() + right.size() - shared);
    }

    private static void flushWord(StringBuilder word, Set<String> terms) {
        if (word.length() >= 2 || (word.length() == 1 && Character.isDigit(word.charAt(0)))) {
            terms.add(word.toString());
        }
        word.setLength(0);
    }

    private static void flushCjk(StringBuilder run, Set<String> terms) {
        int[] codePoints = run.codePoints().toArray();
        if (codePoints.length == 1) {
            terms.add(new String(codePoints, 0, 1));
        }
        for (int index = 0; index + 1 < codePoints.length; index++) {
            terms.add(new String(codePoints, index, 2));
        }
        run.setLength(0);
    }

    private static boolean isCjk(int codePoint) {
        Character.UnicodeScript script = Character.UnicodeScript.of(codePoint);
        return script == Character.UnicodeScript.HAN
            || script == Character.UnicodeScript.HIRAGANA
            || script == Character.UnicodeScript.KATAKANA
            || script == Character.UnicodeScript.HANGUL;
    }
}
