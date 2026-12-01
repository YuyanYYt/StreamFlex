"""Candidates, time windows and evidence from an original clip."""

from dataclasses import dataclass

from .cloud import CloudError, json_object


@dataclass(frozen=True)
class Candidate:
    key: str
    start_ms: int
    end_ms: int
    kind: str
    text: str

    @property
    def center(self):
        return (self.start_ms + self.end_ms) // 2

    def describe(self):
        return f"{self.key} | {self.start_ms}–{self.end_ms} ms | {self.kind} | {self.text[:240]}"


def trace_reply(reply, stage, effort, **extra):
    return {
        "stage": stage, "effort": effort, "model": reply.model,
        "request_id": reply.request_id, "finish_reason": reply.finish_reason,
        "usage": reply.usage, **extra,
    }


def parse_json(reply):
    try:
        value = json_object(reply.text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _str(value, limit=240):
    return value.strip()[:limit] if isinstance(value, str) else ""


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def candidates(hits):
    return [
        Candidate(str(hit.id), int(hit.start_ms), int(hit.end_ms), hit.kind, hit.text or "")
        for hit in hits
    ]


def _spread(seeds, limit, gap=1800):
    picked = []
    for seed in seeds:
        if all(abs(seed.center - old.center) >= gap for old in picked):
            picked.append(seed)
        if len(picked) == limit:
            break
    return picked


def transcript(corpus, film, start_ms, end_ms, limit=24):
    lines = corpus.range(film, start_ms, end_ms, kinds=("asr",), limit=limit)
    return "\n".join(
        f"{line.start_ms}–{line.end_ms} ms {line.text}" for line in lines if line.text
    )[:2400]


def cut_bounds(candidate, duration, width, start=None, end=None):
    start, end = _int(start), _int(end)
    if (
        start is not None and end is not None and 0 <= start < end <= duration
        and 800 <= end - start <= width * 2
        and start - 3000 <= candidate.center <= end + 3000
    ):
        # Bailian video understanding needs two seconds of decoded video.
        # Allow two 8 fps frame intervals for duration rounding at the ends.
        minimum = min(duration, 2250)
        if end - start >= minimum:
            return start, end
        start = min(max((start + end - minimum) // 2, 0), duration - minimum)
        return start, start + minimum
    actual_width = min(width, duration)
    start = min(max(candidate.center - actual_width // 2, 0), duration - actual_width)
    return start, start + actual_width


def listen(cloud, question, clip, clip_id):
    if clip.audio is None:
        return "", None
    prompt = f"""原片音频 {clip_id}，绝对区间 {clip.start_ms}–{clip.end_ms} ms。
针对问题“{question}”，记录这段实际听到的有关原话、说话人线索和时间。保留原语言和否定，
听不清就标明，区分声音和推断。只写简短听辨，不回答整部影片；没有相关声音就说明。"""
    try:
        reply = cloud.chat(prompt, model=cloud.audio_model, effort="none",
                           audio=(clip.audio,), max_tokens=700)
    except CloudError as error:
        if (error.status == 400 and str(error.code).lower() == "data_inspection_failed"
                and "input audio data" in str(error).lower()):
            return "", {"stage": "listen", "evidence_id": clip_id, "model": cloud.audio_model,
                        "available": False, "error": str(error.code)}
        raise
    return _str(reply.text, 1300), trace_reply(reply, "listen", "none", evidence_id=clip_id)
