"""Ark client for versioned story evidence, speech review and question answering."""
from __future__ import annotations

from contextlib import nullcontext
import asyncio
import base64
import hashlib
import json
import math
import mimetypes
import os
import re
import struct
import threading
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values


PROFILE = Path(__file__).resolve().parents[2] / ".env.local"
BASE = "https://ark.cn-beijing.volces.com/api/plan/v3"
EMBED_MODEL = "doubao-embedding-vision-251215"
TEXT_COMPARISONS = {"kimi-k3.1-pro", "glm-5.4"}
CHAT_ALLOWED = {"doubao-seed-2.0-mini", "doubao-seed-2.1-lite", "doubao-seed-evolving"} | TEXT_COMPARISONS
DIMENSIONS = 2048
FINAL_EFFORT = "high"
PLAYBACK_FINAL_MODEL = "glm-5.4"
PLAYBACK_GATE_MODEL = "doubao-seed-2.1-lite"
INTENT_TIMEOUT_SECONDS = 1.8
# All film builds in this process share the provider capacity. Online QA and
# the embedding Retry-After waits do not hold these offline HTTP slots.
_offline_requests = threading.BoundedSemaphore(6)
_index_embedding_lock = threading.Lock()
_index_embedding_gap = 0.40
_next_index_embedding = 0.0


def _await_index_embedding_slot():
    global _next_index_embedding
    while True:
        with _index_embedding_lock:
            now = time.monotonic()
            remaining = _next_index_embedding - now
            if remaining <= 0:
                _next_index_embedding = now + _index_embedding_gap
                return
        time.sleep(remaining)


def _defer_index_embedding(seconds):
    global _index_embedding_gap, _next_index_embedding
    with _index_embedding_lock:
        _index_embedding_gap = min(2.0, 1.5 * _index_embedding_gap)
        _next_index_embedding = max(_next_index_embedding, time.monotonic() + seconds)


def final_effort(model, gate_model=None):
    if (model, gate_model) == (PLAYBACK_FINAL_MODEL, PLAYBACK_GATE_MODEL):
        return FINAL_EFFORT
    return "provider_default" if model in TEXT_COMPARISONS else FINAL_EFFORT


def matches_returned_model(requested, actual):
    if requested == EMBED_MODEL:
        return actual == EMBED_MODEL
    if requested == "doubao-seed-evolving":
        return isinstance(actual, str) and actual.startswith("doubao-seed-")
    if requested not in CHAT_ALLOWED or not isinstance(actual, str):
        return False
    family = re.escape(requested.replace(".", "-"))
    return re.fullmatch(family + r"(?:-\d{6,8})?", actual.replace(".", "-")) is not None


def data_url(path):
    path = Path(path)
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".mp4": "video/mp4",
            ".wav": "audio/wav"}.get(path.suffix.lower()) or mimetypes.guess_type(path)[0]
    if not mime:
        raise ValueError(f"Unknown media type {path.suffix}")
    return "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode("ascii")


class ArkError(RuntimeError):
    def __init__(self, status, code, message, request_id="", retry_after=0):
        self.status = self.status_code = status
        self.code = code
        self.request_id = request_id
        self.message = message
        self.retry_after = retry_after
        super().__init__(f"{status} {code} {message} ({request_id})")


def answer_format(stage):
    part = {"type":"object","properties":{"text":{"type":"string"},
            "ref":{"type":"string","description":"材料中的一个编号，无引用填空字符串"}},
            "required":["text","ref"],"additionalProperties":False}
    fields = {"answer_parts":{"type":"array","items":part}}
    if stage == "fast_final":
        finding = {"type":"object","properties":{
            "kind":{"type":"string","enum":["cause","choice","background","outcome"]},
            "point":{"type":"string","description":"有原始线索支持、可直接写进中文正文的事实或推断"},
            "ref":{"type":"string","description":"支撑该要点的一个对白编号"}},
            "required":["kind","point","ref"],"additionalProperties":False}
        fields = {"key_findings":{"type":"array","items":finding}, **fields}
        fields.update(status={"type":"string","enum":["answer","review"]},
                      basis={"type":"string","enum":["dialogue","visual","insufficient"]},
                      gap={"type":"string","description":"需查证的疑点，可直接回答时留空"})
    schema = {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}
    return {"type":"json_schema","json_schema":{"name":stage,"strict":True,"schema":schema}}


class Provider:
    def __init__(self, log_path):
        values = {**dotenv_values(PROFILE), **os.environ}
        if (values.get("STORY_ARK_BASE_URL") or BASE).rstrip("/") != BASE or not values.get("ARK_API_KEY"):
            raise ValueError("The configured Ark Coding Plan profile is unavailable")
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.http = httpx.Client(headers={"Authorization": "Bearer " + values["ARK_API_KEY"]},
                                 timeout=httpx.Timeout(600, connect=12, pool=50),
                                 follow_redirects=False)
        self.lock = threading.Lock()

    def close(self):
        self.http.close()

    def _record(self, entry):
        with self.lock, self.log_path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")

    async def _intent_request(self, url, payload):
        # A wall-clock deadline covers DNS, TLS, upload and the entire reply.
        # Cancellation closes this request before the evidence graph takes over.
        async with asyncio.timeout(INTENT_TIMEOUT_SECONDS):
            async with httpx.AsyncClient(headers=self.http.headers, follow_redirects=False) as client:
                return await client.post(url, json=payload)

    def _send(self, route, payload, stage):
        model = payload["model"]
        if not ((route == "chat/completions" and model in CHAT_ALLOWED)
                or (route == "embeddings/multimodal" and model == EMBED_MODEL)):
            raise ValueError("This Ark model is not enabled for the requested stage")
        all_started = time.monotonic()
        index_embedding = route == "embeddings/multimodal" and stage.startswith("index_embed_")
        max_attempts = 1 if stage == "intent" else 7 if index_embedding else 3
        for attempt in range(1, max_attempts + 1):
            if index_embedding:
                _await_index_embedding_slot()
            started = time.monotonic()
            entry = {"stamp": time.time(), "stage": stage, "route": route, "endpoint": BASE,
                     "requested_model": model, "effort": payload.get("reasoning_effort", "provider_default"),
                     "attempt": attempt}
            if "thinking" in payload:
                entry["thinking"] = payload["thinking"]["type"]
            if route == "chat/completions":
                entry["request_fields"] = sorted(payload)
            retry_after = 0
            try:
                offline = stage.startswith("index_") or stage == "offline_conflict_audio"
                with _offline_requests if offline else nullcontext():
                    url = BASE + "/" + route
                    if stage == "intent":
                        try:
                            response = asyncio.run(self._intent_request(url, payload))
                        except TimeoutError as exc:
                            raise ArkError(0, "IntentTimeout", "Intent classification deadline exceeded") from exc
                    else:
                        response = self.http.post(url, json=payload)
                entry["status"] = response.status_code
                entry["request_id"] = response.headers.get("x-request-id") or response.headers.get("x-tt-logid", "")
                try:
                    data = response.json()
                except ValueError:
                    raise ArkError(response.status_code, "NonJSON", "Unexpected Ark response", entry["request_id"])
                if response.is_error or "error" in data:
                    error = data.get("error") or {}
                    message = str(error.get("message") or response.reason_phrase)
                    if "base64," in message:
                        message = message.split("base64,", 1)[0]
                    try:
                        retry_after = float(response.headers.get("retry-after", 0))
                    except ValueError:
                        pass
                    if retry_after:
                        entry["retry_after_s"] = retry_after
                    raise ArkError(response.status_code, str(error.get("code", "HTTPError")), message[:650], entry["request_id"], retry_after)
                actual = str(data.get("model", ""))
                if not matches_returned_model(model, actual):
                    raise ArkError(response.status_code, "ModelMismatch", f"Unexpected returned model: {actual}", entry["request_id"])
                entry.update(actual_model=actual, request_id=entry["request_id"] or data.get("id", ""), usage=data.get("usage", {}))
                if route == "chat/completions" and data.get("choices"):
                    entry["finish_reason"] = data["choices"][0].get("finish_reason")
                return data, entry["request_id"], time.monotonic() - all_started
            except (httpx.TransportError, ArkError) as exc:
                error = exc if isinstance(exc, ArkError) else ArkError(0, type(exc).__name__, "Ark transport error")
                entry.update(status=error.status, code=error.code, message=error.message)
                transient = error.status in (0, 429, 500, 502, 503, 504)
                quota_exhausted = "quota" in (error.code + error.message).lower()
                if (index_embedding and error.status == 429 and not quota_exhausted
                        and retry_after <= 90 and attempt < max_attempts):
                    _defer_index_embedding(max(retry_after, min(60, 5 * 2 ** (attempt - 1))))
                    continue
                if (stage.startswith("index_") and error.code == "AccountRateLimitExceeded"
                        or quota_exhausted or not transient or attempt == max_attempts
                        or retry_after > 30):
                    raise error
            finally:
                entry["seconds"] = round(time.monotonic() - started, 4)
                self._record(entry)
            time.sleep(max(retry_after, 2 ** attempt))

    def embed(self, parts, *, stage="index", fps=None, instructions=None):
        payload = {"model": EMBED_MODEL, "input": parts, "dimensions": DIMENSIONS, "encoding_format": "float"}
        if instructions is not None:
            payload["instructions"] = instructions
        data, _, _ = self._send("embeddings/multimodal", payload, stage)
        row = data["data"]
        if isinstance(row, list):
            row = row[0]
        vector = row["embedding"]
        if len(vector) != DIMENSIONS or not all(map(math.isfinite, vector)) or not any(vector):
            raise ValueError("Invalid vector returned by Doubao")
        return vector

    def embed_query(self, text):
        vector = self.embed([{"type": "text", "text": text}], stage="query_embedding")
        query_id = hashlib.sha256(text.encode()).hexdigest()
        store = self.log_path.parent / "query-vectors"
        store.mkdir(exist_ok=True)
        (store / (query_id + ".f32")).write_bytes(struct.pack(f"<{DIMENSIONS}f", *vector))
        return vector

    def chat(self, model, prompt, *, stage, images=(), video=None, audio=None, low=False, synthesis_effort=None):
        if model not in CHAT_ALLOWED:
            raise ValueError(f"Disallowed model: {model}")
        parts = [{"type": "text", "text": prompt}]
        for path in images:
            parts.append({"type": "image_url", "image_url": {"url": data_url(path)}})
        if video is not None:
            parts.append({"type": "video_url", "video_url": {"url": data_url(video)}})
        if audio is not None:
            audio = Path(audio)
            parts.append({"type": "input_audio", "input_audio": {
                "data": base64.b64encode(audio.read_bytes()).decode("ascii"), "format": audio.suffix.lstrip(".").lower()}})
        payload = {"model": model, "messages": [{"role": "user", "content": parts}]}
        if stage == "intent":
            from .intent import QuestionIntent
            payload["thinking"] = {"type": "disabled"}
            payload["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "question_intent", "strict": True, "schema": QuestionIntent.model_json_schema()}}
        elif stage in ("fast_final", "final"):
            effort = synthesis_effort or final_effort(model)
            if effort != "provider_default":
                payload["reasoning_effort"] = effort
            payload["response_format"] = answer_format(stage)
        elif low:
            payload["reasoning_effort"] = "low"
        try:
            reply, req_id, seconds = self._send("chat/completions", payload, stage)
        except ArkError as exc:
            message = exc.message.lower()
            if not (exc.status == 400 and "response_format" in payload and
                    ("response_format" in message or "json_schema" in message) and
                    ("unsupported" in message or "not support" in message)):
                raise
            if stage == "intent":
                raise ArkError(400, "IntentFormatUnsupported", "Intent schema unsupported", exc.request_id) from exc
            del payload["response_format"]
            reply, req_id, seconds = self._send("chat/completions", payload, stage)
        choice = reply["choices"][0]
        text = choice["message"].get("content") or ""
        if isinstance(text, list):
            text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
        if not text.strip() or choice.get("finish_reason") in ("length", "content_filter"):
            raise ArkError(200, "Incomplete", "Reply content was empty or truncated", req_id)
        return {"text": text, "request_id": req_id, "model": reply["model"], "seconds": seconds,
                "usage": reply.get("usage", {}), "finish_reason": choice.get("finish_reason")}
