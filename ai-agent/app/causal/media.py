"""Deterministic cuts and independent media assets from the original time axis."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import struct
import subprocess
import threading
from uuid import uuid4

import av
import imageio_ffmpeg


@dataclass(frozen=True)
class Source:
    film: str
    title: str
    path: Path
    sha256: str
    duration_ms: int
    has_audio: bool
    video_start_ms: int = 0
    video_end_ms: int | None = None

    @property
    def picture_end(self):
        return self.duration_ms if self.video_end_ms is None else self.video_end_ms

    def picture_windows(self, length, stride):
        return [(self.video_start_ms + a, self.video_start_ms + b)
                for a, b in intervals(self.picture_end - self.video_start_ms, length, stride)]


@dataclass(frozen=True)
class Clip:
    film: str
    start_ms: int
    end_ms: int
    video: Path
    audio: Path | None


def intervals(duration: int, length: int, stride: int, *, offset: int = 0):
    if not 0 <= offset < length or not 0 < stride <= length or duration <= 0:
        raise ValueError("Invalid sliding window parameters")
    starts = {0, max(0, duration - length)}
    starts.update(range(offset, max(offset, duration - length + 1), stride))
    return [(start, min(duration, start + length)) for start in sorted(starts)]


class Media:
    def __init__(self, root: Path, sources: dict[str, Source], *, parallel=8):
        self.root = root / "assets"
        self.sources = sources
        self.ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        self._locks = [threading.Lock() for _ in range(127)]
        self._workers = threading.BoundedSemaphore(parallel)

    def _directory(self, film):
        source = self.sources[film]
        return self.root / film / source.sha256[:16]

    def _process(self, output: Path, args: list[str], *, minimum_mp4_size=0) -> Path:
        with self._locks[hash(output) % len(self._locks)]:
            if output.is_file() and output.stat().st_size:
                return output
            output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            staged = output.with_name(f".{output.stem}-{uuid4().hex}{output.suffix}")
            try:
                with self._workers:
                    process = subprocess.run(
                        [self.ffmpeg, "-v", "error", "-nostdin", "-threads", "1",
                         "-filter_threads", "1", *args, str(staged)],
                        capture_output=True, text=True, timeout=600,
                    )
                if process.returncode or not staged.is_file() or not staged.stat().st_size:
                    raise RuntimeError(f"FFmpeg failed for {output.name}: {process.stderr[-400:]}")
                # Bailian accepts native video files starting at 24 KB. For very still footage,
                # use a standard MP4 free-space box so the decoded frames and duration stay exact.
                missing = minimum_mp4_size - staged.stat().st_size
                if missing > 0:
                    size = max(8, missing)
                    with staged.open("ab") as file:
                        file.write(struct.pack(">I4s", size, b"free"))
                        file.write(bytes(size - 8))
                os.replace(staged, output)
            finally:
                staged.unlink(missing_ok=True)
            return output

    def whole_audio(self, film: str) -> Path:
        source = self.sources[film]
        if not source.has_audio:
            raise ValueError(f"No original audio in {film}")
        return self._process(
            self._directory(film) / "audio" / "original-16khz-48k.mp3",
            ["-i", str(source.path), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
             "-c:a", "libmp3lame", "-b:a", "48k"],
        )

    def asr_audio(self, film: str, start_ms: int, end_ms: int) -> Path:
        source = self.sources[film]
        return self._process(
            self._directory(film) / "asr-audio-32k" / f"{start_ms:09}-{end_ms:09}.mp3",
            ["-ss", f"{start_ms / 1000:.3f}", "-i", str(source.path),
             "-t", f"{(end_ms - start_ms) / 1000:.3f}", "-map", "0:a:0",
             "-vn", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "32k"],
        )

    def embedding_video(self, film: str, start_ms: int, end_ms: int) -> Path:
        """A small visual transport copy. The persistent short clip retains the original sound."""
        source = self.sources[film]
        return self._process(
            self._directory(film) / "embedding-384-4fps-min25k" / f"{start_ms:09}-{end_ms:09}.mp4",
            ["-ss", f"{start_ms / 1000:.3f}", "-i", str(source.path),
             "-t", f"{(end_ms - start_ms) / 1000:.3f}", "-map", "0:v:0", "-an", "-vf",
             "fps=4,scale='min(384,iw)':-2", "-threads", "1", "-pix_fmt", "yuv420p", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "28", "-movflags", "+faststart"],
            minimum_mp4_size=25000,
        )

    def frame(self, film: str, at_ms: int) -> Path:
        source = self.sources[film]
        at = max(source.video_start_ms, min(source.picture_end - 120, round(at_ms)))
        return self._process(
            self._directory(film) / "frames-640" / f"{at:09}.jpg",
            ["-ss", f"{at / 1000:.3f}", "-i", str(source.path), "-map", "0:v:0",
             "-frames:v", "1", "-vf", "scale='min(640,iw)':-2", "-q:v", "3", "-threads", "1"],
        )

    def cut(self, film: str, start_ms: int, end_ms: int, *, index=False, audio=True) -> Clip:
        source = self.sources[film]
        end = min(source.duration_ms, max(0, round(end_ms)))
        start = min(end, max(0, round(start_ms)))
        if end - start < 100 or end - start > 180000:
            raise ValueError(f"Invalid interval for {film}: {start}–{end} ms")
        position = ["-ss", f"{start / 1000:.3f}", "-i", str(source.path), "-t", f"{(end-start) / 1000:.3f}"]
        name = f"{start:09}-{end:09}"
        directory = self._directory(film)
        variant, size, frames, crf = (
            ("index-480", 480, 12, 26) if index else ("view-768-8fps", 768, 8, 23)
        )
        video = self._process(
            directory / variant / f"{name}.mp4",
            [*position, "-map", "0:v:0", "-map", "0:a:0?", "-vf",
             f"fps={frames},scale='min({size},iw)':-2",
             "-threads", "1", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset",
             "ultrafast" if index else "veryfast",
             "-crf", str(crf), "-c:a", "aac", "-b:a", "48k", "-ac", "1", "-movflags", "+faststart"],
            minimum_mp4_size=25000,
        )
        waveform = None
        if audio and source.has_audio and not index:
            waveform = self._process(
                directory / "audio-clips-48k" / f"{name}.mp3",
                [*position, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
                 "-c:a", "libmp3lame", "-b:a", "48k"],
            )
        return Clip(film, start, end, video, waveform)
