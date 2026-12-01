from collections import Counter
from difflib import SequenceMatcher
import statistics
import unicodedata

STEP_MS = 200
SOURCE = "apple_vision_ocr_burned_subtitle"

def normalize(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).lower() if ch.isalnum())


def similar(a, b):
    if a == b:
        return True
    minimum = min(len(a), len(b))
    if minimum < 4 or abs(len(a) - len(b)) > (1 if minimum < 9 else 2):
        return False
    # Short lines with a single substitution can be different utterances. Preserve both.
    limit = 0.84 if minimum < 9 else 0.80
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= limit


def caption_line(samples, duration_ms, sha):
    counts = Counter(s["key"] for s in samples)
    midpoint = statistics.median(s["ms"] for s in samples)
    top = max(counts.values())
    candidates = [s for s in samples if counts[s["key"]] == top]
    chosen = max(candidates, key=lambda s: (s["confidence"], -abs(s["ms"] - midpoint)))
    start = samples[0]["ms"]
    end = min(samples[-1]["ms"] + STEP_MS, duration_ms)
    return {
        "start_ms": start, "end_ms": end, "text": chosen["text"],
        "source": SOURCE, "asset_path": chosen["path"], "frame_ms": chosen["ms"],
        "evidence_id": f"{sha[:16]}:ocr:{start:09d}",
        "observed_frames": len(samples), "agreeing_frames": counts[chosen["key"]],
        "source_sha256": sha,
    }


def group_samples(samples, duration_ms, sha):
    # Multiple consistent coordinates in a noisy reading form one caption. A stable new
    # reading of even a similar phrase is independently kept rather than arbitrarily corrected.
    lines = []
    group = []
    counts = Counter()
    for i, sample in enumerate(samples):
        key = sample["key"]
        if group:
            current, count = counts.most_common(1)[0]
            stable_change = (
                key != current and count >= 3 and i + 2 < len(samples) and
                samples[i+1]["key"] == key == samples[i+2]["key"] and
                samples[i+2]["ms"] == sample["ms"] + 2 * STEP_MS
            )
            gap = sample["ms"] - group[-1]["ms"]
            if gap > 2 * STEP_MS or stable_change or not similar(key, current):
                lines.append(caption_line(group, duration_ms, sha))
                group = []
                counts.clear()
        group.append(sample)
        counts[key] += 1
    if group:
        lines.append(caption_line(group, duration_ms, sha))
    return lines


