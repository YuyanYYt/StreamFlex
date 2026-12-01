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
from websockets.exceptions import InvalidStatus

from .provider import PROFILE
from .route import save

ENDPOINT = "wss://openspeech.bytedance.com/api/v3/plan/sauc/bigmodel_nostream"
RESOURCE = "volc.seedasr.sauc.duration"
MODEL = "doubao-seed-asr-2.0"
RATE = 16000
_speech_slots = threading.BoundedSemaphore(2)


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
            while True:
                body, final = response(await asyncio.wait_for(ws.recv(), response_timeout))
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
            if part.exists():
                data = json.loads(part.read_text())
            else:
                # Concurrent films run on separate event loops in the upload worker.
                # Wait cooperatively before touching the wave cursor or opening a socket.
                while not _speech_slots.acquire(blocking=False):
                    await asyncio.sleep(0.1)
                try:
                    audio.setpos(left)
                    data = await recognize(audio.readframes(right - left), key)
                finally:
                    _speech_slots.release()
            end_ms = (end + frames_per_ms - 1) // frames_per_ms
            result = segments_from(data["utterances"], left // frames_per_ms, begin // frames_per_ms, end_ms)
            if not part.exists():
                save(part, data)
            return result

        # A shared wave reader is safe here: setpos and readframes execute
        # together before the first await. Gather returns blocks in input order.
        workers = max(1, min(2, int(os.getenv("STORY_ASR_WORKERS", "1"))))
        starts = iter(range(0, length, 60 * RATE))
        while batch := list(islice(starts, workers)):
            replies = await asyncio.gather(*(block(start) for start in batch), return_exceptions=True)
            for start, result in zip(batch, replies):
                if isinstance(result, InvalidStatus) and result.response.status_code == 429 and len(batch) > 1:
                    workers = 1
                    result = await block(start)
                if isinstance(result, BaseException):
                    raise result
                rows.extend(result)
    return rows
