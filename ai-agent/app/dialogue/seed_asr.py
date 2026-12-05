"""Transcribe a time-aligned local PCM track via the Ark Plan speech endpoint."""
import asyncio
from itertools import islice
import gzip
import json
import os
import struct
import threading
import uuid
import wave

from dotenv import dotenv_values
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from .provider import PROFILE, permanent_quota_error, retry_after_seconds, retry_delay
from .route import save

ENDPOINT = "wss://openspeech.bytedance.com/api/v3/plan/sauc/bigmodel_nostream"
RESOURCE = "volc.seedasr.sauc.duration"
MODEL = "doubao-seed-asr-2.0"
RATE = 16000
MAX_STREAMS = 10
MAX_ATTEMPTS = 4
RETRY_AFTER_LIMIT = 60


class _SpeechCapacity:
    def __init__(self):
        self._lock = threading.Lock()
        self._active = 0
        self._limit = MAX_STREAMS
        self._generation = 0
        self._successes = 0

    def acquire(self):
        with self._lock:
            if self._active >= self._limit:
                return None
            self._active += 1
            return self._generation

    def release(self, generation, *, successful, rate_limited):
        with self._lock:
            self._active -= 1
            if generation != self._generation:
                return
            # Drop concurrency once for a burst. Requests already streaming
            # can finish before rejected blocks spend their retry budget.
            if rate_limited:
                self._limit = max(1, self._limit // 2)
                self._generation += 1
                self._successes = 0
            elif successful and self._limit < MAX_STREAMS:
                self._successes += 1
                if self._successes >= max(3, self._limit):
                    self._limit += 1
                    self._successes = 0


_speech_slots = _SpeechCapacity()


def packet(kind, flags, sequence, payload, encoding):
    data = gzip.compress(payload)
    return bytes((0x11, kind << 4 | flags, encoding << 4 | 1, 0)) + struct.pack(">iI", sequence, len(data)) + data


def response(raw):
    kind, flags = raw[1] >> 4, raw[1] & 15
    offset = (raw[0] & 15) * 4
    if kind == 15:
        error_code = struct.unpack_from(">I", raw, offset)[0]
        raise ValueError(f"豆包语音识别服务错误 {error_code}")
    if kind != 9:
        raise ValueError("意外的语音识别响应")
    if flags & 1:
        offset += 4
    size = struct.unpack_from(">I", raw, offset)[0]
    data = raw[offset + 4:offset + 4 + size]
    if raw[2] & 15 == 1:
        data = gzip.decompress(data)
    return json.loads(data), bool(flags & 2)


async def recognize(pcm, key):
    request_id = str(uuid.uuid4())
    headers = {"X-Api-Key": key, "X-Api-Resource-Id": RESOURCE, "X-Api-Connect-Id": request_id}
    parameters = {
        "user": {"uid": "streamflex"},
        "audio": {"format": "pcm", "codec": "raw", "rate": RATE, "bits": 16, "channel": 1},
        "request": {"model_name": "bigmodel", "enable_punc": True, "enable_ddc": False,
                    "show_utterances": True, "result_type": "full"},
    }
    async with connect(ENDPOINT, additional_headers=headers, open_timeout=15, close_timeout=3) as ws:
        await ws.send(packet(1, 1, 1, json.dumps(parameters).encode(), 1))

        async def send_audio():
            step = RATE * 2 // 5
            for sequence, pos in enumerate(range(0, len(pcm), step), 2):
                final = pos + step >= len(pcm)
                chunk = pcm[pos:pos + step]
                await ws.send(packet(2, 3 if final else 1, -sequence if final else sequence, chunk, 0))
                if not final:
                    await asyncio.sleep(0.2)

        sender = asyncio.create_task(send_audio())
        try:
            # nostream can wait for the last audio packet before sending a transcript.
            response_timeout = len(pcm) / (2 * RATE) + 30
            async with asyncio.timeout(response_timeout):
                while True:
                    body, final = response(await ws.recv())
                    if final:
                        await sender
                        result = body["result"]
                        if result.get("text") and not result.get("utterances"):
                            raise ValueError("豆包转写缺少句级时码")
                        return {"model": MODEL, "request_id": request_id,
                                "log_id": ws.response.headers.get("x-tt-logid", ""),
                                "utterances": result.get("utterances", [])}
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)


async def _recognize_block(pcm, key):
    throttled = False
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # Film jobs run on separate event loops and share the same stream cap.
        while (generation := _speech_slots.acquire()) is None:
            await asyncio.sleep(0.1)
        retry_after = 0.0
        successful = False
        rate_limited = False
        try:
            data = await recognize(pcm, key)
            successful = True
            return data, throttled
        except InvalidStatus as error:
            status = error.response.status_code
            if status != 429 and not 500 <= status <= 599:
                raise
            retry_after = retry_after_seconds(error.response.headers.get("Retry-After"))
            body = (error.response.body or b"").decode("utf-8", errors="replace")
            if permanent_quota_error("", body):
                raise
            rate_limited = status == 429
            throttled = throttled or rate_limited
            if attempt == MAX_ATTEMPTS or retry_after > RETRY_AFTER_LIMIT:
                raise
        except (ConnectionClosed, ConnectionError, TimeoutError):
            if attempt == MAX_ATTEMPTS:
                raise
        finally:
            _speech_slots.release(generation, successful=successful, rate_limited=rate_limited)
        await asyncio.sleep(retry_delay(attempt, retry_after, base=1, maximum=30))


def segments_from(utterances, offset, begin, end):
    """Assign overlapped words to one core interval by their midpoint (all inputs in ms)."""
    rows = []
    for utterance in utterances:
        words = []
        original = [w for w in utterance.get("words", []) if w.get("text", "").strip()]
        if not original and utterance.get("text", "").strip():
            raise ValueError("豆包转写缺少词级时码")
        for word in original:
            left, right = offset + word["start_time"], offset + word["end_time"]
            if right >= left and begin <= (left + right) / 2 < end:
                words.append({"start": left / 1000, "end": right / 1000, "text": word["text"]})
        if words:
            text = utterance["text"].strip() if len(words) == len(original) else "".join(w["text"] for w in words)
            rows.append({"start": words[0]["start"], "end": words[-1]["end"], "text": text, "words": words})
    return rows


async def transcribe(folder):
    key = os.environ.get("ARK_API_KEY") or dotenv_values(PROFILE).get("ARK_API_KEY")
    if not key:
        raise ValueError("未配置方舟套餐语音识别密钥")
    rows = []
    receipts = folder / "seed-asr-blocks"
    receipts.mkdir(exist_ok=True)
    with wave.open(str(folder / "audio-16khz.wav")) as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("语音识别需要 16 kHz 单声道 PCM")
        length = audio.getnframes()
        frames_per_ms = RATE // 1000
        async def block(begin):
            end = min(length, begin + 60 * RATE)
            left, right = max(0, begin - 2 * RATE), min(length, end + 2 * RATE)
            part = receipts / f"{begin}-{end}.json"
            cached = part.exists()
            throttled = False
            if cached:
                data = json.loads(part.read_text())
            else:
                audio.setpos(left)
                data, throttled = await _recognize_block(audio.readframes(right - left), key)
            end_ms = (end + frames_per_ms - 1) // frames_per_ms
            result = segments_from(data["utterances"], left // frames_per_ms, begin // frames_per_ms, end_ms)
            if not cached:
                save(part, data)
            return result, throttled

        # A shared wave reader is safe here: setpos and readframes execute
        # together before the first await. Gather returns blocks in input order.
        workers = max(1, min(MAX_STREAMS, int(os.getenv("STORY_ASR_WORKERS", str(MAX_STREAMS)))))
        starts = iter(range(0, length, 60 * RATE))
        while batch := list(islice(starts, workers)):
            replies = await asyncio.gather(*(block(start) for start in batch), return_exceptions=True)
            limited = False
            for reply in replies:
                if isinstance(reply, BaseException):
                    raise reply
                result, throttled = reply
                limited = limited or throttled
                rows.extend(result)
            if limited:
                workers = max(1, workers // 2)
    return rows
