"""Transcribe a versioned 16 kHz PCM track in bounded overlapping blocks."""
import json
from pathlib import Path
import os
import sys
import time
import wave
import numpy as np

RATE = 16000

def write_json(path, data):
    staged = path.with_suffix(".partial")
    staged.write_text(json.dumps(data, ensure_ascii=False))
    staged.replace(path)

def transcribe(folder, model):
    destination = folder / "asr.json"
    if destination.exists():
        return
    import mlx_whisper

    started = time.monotonic()
    rows = []
    with wave.open(str(folder / "audio-16khz.wav")) as audio:
        length = audio.getnframes()
        block = 120 * RATE
        overlap = 2 * RATE
        for begin in range(0, length, block):
            lower, upper = max(0, begin - overlap), min(length, begin + block + overlap)
            audio.setpos(lower)
            samples = np.frombuffer(audio.readframes(upper - lower), dtype="<i2").astype(np.float32) / 32768
            result = mlx_whisper.transcribe(
                samples, path_or_hf_repo=model, language=os.getenv("STORY_ASR_LANGUAGE") or None, word_timestamps=True,
                condition_on_previous_text=False, hallucination_silence_threshold=3,
                verbose=None, temperature=0,
            )
            for entry in result["segments"]:
                start = max(0.0, entry["start"] + lower / RATE)
                end = min(length / RATE, entry["end"] + lower / RATE)
                text = entry["text"].strip()
                if not text or end <= start or not begin <= ((start + end) / 2) * RATE < begin + block:
                    continue
                words = [{"start":round(item["start"] + lower / RATE, 3),
                          "end":round(item["end"] + lower / RATE, 3),
                          "text":item["word"]} for item in entry.get("words", [])]
                rows.append({"start":round(start, 3), "end":round(end, 3), "text":text, "words":words})
            write_json(folder / "asr-progress.json", {
                "model": model, "seconds_processed": min(length, begin + block) / RATE, "segments": rows,
            })
            print(folder.name, "audio through", min(length, begin + block) / RATE, "s", len(rows), "utterances",
                  flush=True)
    write_json(destination, {"model": model, "wall_seconds": round(time.monotonic() - started, 3),
                             "duration":length / RATE, "segments": sorted(rows,key=lambda row:row["start"])})



if __name__ == "__main__":
    transcribe(Path(sys.argv[1]), sys.argv[2])
