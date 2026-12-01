from difflib import SequenceMatcher
import re
import unicodedata

FILLER = set("啊呀哦呃呢哎啦嘛哈呐诶噢唉哇")
PRONOUN = re.compile(r"他人|本人|对方|自己|别人|人家|[我你他她它]们?")
NEGATION = re.compile(r"没有|并非|不能|不许|不要|不会|[不没未别无]")
NEGATION_MARKERS = re.compile("[不没未别无非]")
RELATION = re.compile(r"[替被向给把让帮]")
TITLES = re.compile(r"副班长|班主任|班长|副校长|校长|主任|老师|教师|教练|学生|同学|教授|医生|师傅|父亲|母亲|爸爸|妈妈")


def clean(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s) if c.isalnum() and c not in FILLER)


def terms(pattern, s):
    return [x.group() for x in pattern.finditer(s)]


def adjacent_pair(asr_row, ocr_rows):
    a, b = (round(asr_row[key] * 1000) for key in ("start", "end"))
    kept = [r for r in ocr_rows if r["start_ms"] < b + 550 and r["end_ms"] > a - 550]
    best = None
    ta = clean(asr_row["text"])
    if not ta:
        return None, "空白转写"
    timed = False
    for i in range(len(kept)):
        for j in range(i, min(i + 4, len(kept))):
            selection = kept[i:j + 1]
            start, end = selection[0]["start_ms"], selection[-1]["end_ms"]
            if abs(start - a) > 560 or abs(end - b) > 620:
                continue
            overlap = max(0, min(b, end) - max(a, start))
            iou = overlap / max(1, max(end, b) - min(a, start))
            if iou < 0.52:
                continue
            if any(later["start_ms"] - earlier["end_ms"] > 500 for earlier, later in zip(selection, selection[1:])):
                continue
            timed = True
            tb = clean("".join(r["text"] for r in selection))
            # A short line such as “不要走 / 要走” still has a reliable time match.
            negation_only = iou >= 0.75 and ta != tb and any(
                p.sub("", ta) and p.sub("", ta) == p.sub("", tb) for p in (NEGATION_MARKERS, NEGATION)
            )
            if min(len(ta), len(tb)) < 4 and not negation_only:
                continue
            matcher = SequenceMatcher(None, ta, tb, autojunk=False)
            ratio = matcher.ratio()
            if not negation_only and (ratio < 0.68 or sum(bl.size for bl in matcher.get_matching_blocks()) < 3):
                continue
            rank = 0.78 * ratio + 0.22 * iou
            value = {"selection": selection, "normalized_audio": ta, "normalized_ocr": tb, "lexical_similarity": round(ratio, 3),
                     "time_iou": round(iou, 3), "window_start": min(start, a), "window_end": max(end, b)}
            if best is None or rank > best[0]:
                best = (rank, value)
    if best:
        return best[1], ""
    return None, "对齐后原词重合不足" if timed else "未找到高重叠且起止均相近的字幕"


def differences(a, b):
    ops = [op for op in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]
    result = []
    for category, pattern in (("否定", NEGATION), ("施受标记", RELATION), ("人称", PRONOUN), ("称谓", TITLES)):
        ta, tb = terms(pattern, a), terms(pattern, b)
        if ta == tb:
            continue
        if category == "人称":
            # Audio cannot choose the writing of ta. A single dropped subject is routine in subtitles.
            canonical = lambda ss: [s.replace("她", "他").replace("它", "他") for s in ss]
            if canonical(ta) == canonical(tb) or not ta or not tb:
                continue
        if category == "称谓":
            # A complete noun in one stream and acoustic spelling in the other can be relevant.
            spans_a = [(m.start(), m.end()) for m in pattern.finditer(a)]
            spans_b = [(m.start(), m.end()) for m in pattern.finditer(b)]
            touches = lambda lo, hi, spans: any(lo < stop and hi > start for start, stop in spans)
        else:
            spans_a = spans_b = []
        diffs = []
        for tag, i, j, k, l in ops:
            aa, bb = a[i:j], b[k:l]
            interior = (i > 0 or k > 0) and (j < len(a) or l < len(b))
            if category == "称谓":
                if not (touches(i, j, spans_a) or touches(k, l, spans_b)):
                    continue
                if tag in ("insert", "delete") and i == k == 0 and j < len(a) and l < len(b):
                    prefix = aa or bb
                    pure_vocative = re.fullmatch(r"[\u4e00-\u9fff]{0,2}(?:老师|同学|主任|教练|教授|医生|师傅|校长)", prefix)
                    if pure_vocative and a[j:] == b[l:]:
                        continue
            elif not pattern.search(aa + bb):
                continue
            if category == "人称" and (not pattern.search(aa) or not pattern.search(bb)):
                continue
            if category == "施受标记" and not interior and tag != "replace":
                continue
            if category == "施受标记" and tag == "replace" and not (pattern.search(aa) and pattern.search(bb)):
                # Isolate internal substitutions from longer generic paraphrases.
                if min(len(aa), len(bb)) > 2:
                    continue
            if category == "否定" and aa in ("别的", "别人", "特别") and not pattern.search(bb):
                continue
            if category == "人称" and aa.replace("她","他").replace("它","他") == bb.replace("她","他").replace("它","他"):
                continue
            diffs.append({"audio_asr_change": aa, "screen_ocr_change": bb})
        if diffs:
            result.append({"category": category, "audio_asr_terms":ta, "screen_ocr_terms":tb,"changed_spans":diffs})
    return result


