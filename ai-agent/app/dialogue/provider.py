"""Ark client for versioned story evidence, speech review and question answering."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from datetime import UTC
from email.utils import parsedate_to_datetime
import asyncio
import base64
import hashlib
import json
import math
import mimetypes
import os
import random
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
INTENT_TIMEOUT_SECONDS = 2.8
INDEX_RETRY_AFTER_LIMIT = 90
# All film builds in this process share the provider capacity. Online QA and
# the embedding Retry-After waits do not hold these offline HTTP slots.
_offline_requests = threading.BoundedSemaphore(6)
_index_embedding_lock = threading.Lock()
_index_embedding_base_gap = 0.40
_index_embedding_gap = _index_embedding_base_gap
_next_index_embedding = 0.0
_index_embedding_generation = 0
_index_embedding_cooldown_until = 0.0


@contextmanager
def _index_embedding_slot():
    global _next_index_embedding
    while True:
        # Pace actual starts after acquiring capacity. Sleeping outside the
        # semaphore lets scene and chapter requests use the remaining slots.
        with _offline_requests:
            with _index_embedding_lock:
                now = time.monotonic()
                remaining = _next_index_embedding - now
                generation = _index_embedding_generation
                if remaining <= 0:
                    _next_index_embedding = now + _index_embedding_gap
            if remaining <= 0:
                yield generation
                return
        time.sleep(remaining)


def _defer_index_embedding(seconds, generation):
    global _index_embedding_gap, _next_index_embedding
    global _index_embedding_generation, _index_embedding_cooldown_until
    with _index_embedding_lock:
        if generation == _index_embedding_generation:
            _index_embedding_gap = min(2.0, 1.5 * _index_embedding_gap)
            _index_embedding_generation += 1
        _index_embedding_cooldown_until = max(_index_embedding_cooldown_until, time.monotonic() + seconds)
        _next_index_embedding = max(_next_index_embedding, _index_embedding_cooldown_until)


def _recover_index_embedding(generation):
    global _index_embedding_gap
    with _index_embedding_lock:
        # An older in-flight success cannot undo a newer rate-limit signal.
        if generation == _index_embedding_generation and time.monotonic() >= _index_embedding_cooldown_until:
            _index_embedding_gap = max(_index_embedding_base_gap, _index_embedding_gap * 0.92)


def retry_after_seconds(value):
    if not value:
        return 0.0
    try:
        seconds = float(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=UTC)
            seconds = date.timestamp() - time.time()
        except (ValueError, OverflowError, OSError):
            return 0.0
    return max(0.0, seconds) if math.isfinite(seconds) else 0.0


def permanent_quota_error(code, message):
    if "ratelimit" in code.casefold():
        return False
    reason = re.sub(r"[^a-z0-9]", "", f"{code} {message}".casefold())
    return any(marker in reason for marker in (
        "quotaexceeded", "quotaexhausted", "quotaisexhausted", "insufficientquota", "insufficientbalance", "accountoverdue"))


def retry_delay(attempt, retry_after, *, base, maximum):
    backoff = max(retry_after, min(maximum, base * 2 ** (attempt - 1)))
    return min(max(maximum, retry_after), backoff + random.uniform(0, backoff / 4))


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


def answer_format(stage, *, explain_change=False):
    part = {"type":"object","properties":{"text":{"type":"string"},
            "ref":{"type":"string","description":"材料中的一个编号，无引用填空字符串"}},
            "required":["text","ref"],"additionalProperties":False}
    if stage == "final":
        part["properties"]["findings"] = {
            "type": "array", "items": {"type": "string"},
            "description": "这段文字实际解释的已核实要点 key，无对应要点时填空数组",
        }
        part["required"].append("findings")
    fields = {"answer_parts":{"type":"array","items":part}}
    if stage == "valves_final":
        if explain_change:
            fields["answer_parts"]["description"] = "直接解释是什么经历影响了这个人。用自然句成文，分片只为绑定原话。"
            fields["conduct_parts"] = {"type":"array","items":part,"description":
                "正文的下一段：人物在转变过程中具体做过什么？若早先行为能说明其原有态度或内在动机，结合原句举例并说明推断；没有依据填空数组。"}
            fields["outcome_parts"] = {"type":"array","items":part,"description":
                "最后的正文：后来怎样表现出变化，有依据才写。避免把结果或评价重复写成原因。"}
        fields["review"] = {"type":"object","properties":{
            "mode":{"type":"string","enum":["none","frames","video","audio","audiovisual"]},
            "ref":{"type":"string"},
            "hint":{"type":"string"},
            "at_ms":{"type":"integer"}},
            "required":["mode","ref","hint","at_ms"],"additionalProperties":False}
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


def relation_format(stage):
    text = {"type": "string"}
    entity = {"kind": {"type": "string", "enum": ["person", "object"]}, "name": text}

    def object_schema(fields):
        return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}

    if stage == "index_relation_names":
        entity["aliases"] = {"type": "array", "items": text}
        fields = {"groups": {"type": "array", "items": object_schema(entity)}}
    else:
        entities = {"type": "array", "items": object_schema({**entity, "role": text})}
        if stage == "index_relation_extract":
            fields = {"events": {"type": "array", "items": object_schema({"event_id": text, "entities": entities})}}
        else:
            fields = {"description": text, "entities": entities}
    schema = object_schema(fields)
    return {"type": "json_schema", "json_schema": {"name": stage, "strict": True, "schema": schema}}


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

    def _stream_reply(self, url, payload, started, *, on_first_content=None):
        chunks = []
        data = {}
        finish_reason = None
        with self.http.stream("POST", url, json=payload) as response:
            if response.is_error:
                response.read()
                return response, None
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    chunk = json.loads(body)
                except ValueError as exc:
                    raise ArkError(response.status_code, "NonJSON", "Invalid Ark event stream") from exc
                if not isinstance(chunk, dict):
                    raise ArkError(response.status_code, "NonJSON", "Invalid Ark event stream")
                choices = chunk.get("choices")
                if chunk.get("error"):
                    return response, chunk
                if choices is not None and not isinstance(choices, list):
                    raise ArkError(response.status_code, "Incomplete", "Invalid Ark choices")
                for key in ("id", "model", "usage"):
                    if chunk.get(key):
                        data[key] = chunk[key]
                for choice in choices or []:
                    if not isinstance(choice, dict) or not isinstance(choice.get("delta") or {}, dict):
                        raise ArkError(response.status_code, "Incomplete", "Invalid Ark choice")
                    finish_reason = choice.get("finish_reason") or finish_reason
                    content = (choice.get("delta") or {}).get("content")
                    if isinstance(content, str) and content:
                        if not chunks:
                            data["first_content_seconds"] = time.monotonic() - started
                            if on_first_content is not None:
                                on_first_content(data["first_content_seconds"])
                        chunks.append(content)
        data["choices"] = [{"message":{"content":"".join(chunks)}, "finish_reason":finish_reason}]
        return response, data

    def _send(self, route, payload, stage, *, on_first_content=None):
        model = payload["model"]
        if not ((route == "chat/completions" and model in CHAT_ALLOWED)
                or (route == "embeddings/multimodal" and model == EMBED_MODEL)):
            raise ValueError("This Ark model is not enabled for the requested stage")
        all_started = time.monotonic()
        offline = stage.startswith("index_") or stage == "offline_conflict_audio"
        index_embedding = route == "embeddings/multimodal" and stage.startswith("index_embed_")
        max_attempts = 1 if stage == "intent" else 7 if index_embedding else 4 if offline else 3
        for attempt in range(1, max_attempts + 1):
            slot = _index_embedding_slot() if index_embedding else _offline_requests if offline else nullcontext()
            started = time.monotonic()
            entry = {"stamp": time.time(), "stage": stage, "route": route, "endpoint": BASE,
                     "requested_model": model, "effort": payload.get("reasoning_effort", "provider_default"),
                     "attempt": attempt}
            if "thinking" in payload:
                entry["thinking"] = payload["thinking"]["type"]
            if route == "chat/completions":
                entry["request_fields"] = sorted(payload)
            try:
                data = None
                with slot as generation:
                    started = time.monotonic()
                    url = BASE + "/" + route
                    if stage == "intent":
                        try:
                            response = asyncio.run(self._intent_request(url, payload))
                        except TimeoutError as exc:
                            raise ArkError(0, "IntentTimeout", "Intent classification deadline exceeded") from exc
                    elif payload.get("stream"):
                        response, data = self._stream_reply(url, payload, started, on_first_content=on_first_content)
                    else:
                        response = self.http.post(url, json=payload)
                entry["status"] = response.status_code
                entry["request_id"] = response.headers.get("x-request-id") or response.headers.get("x-tt-logid", "")
                retry_after = retry_after_seconds(response.headers.get("retry-after"))
                if retry_after:
                    entry["retry_after_s"] = retry_after
                if data is None:
                    try:
                        data = response.json()
                    except ValueError:
                        data = None
                if not isinstance(data, dict):
                    raise ArkError(response.status_code, "NonJSON", "Unexpected Ark response", entry["request_id"], retry_after)
                if response.is_error or data.get("error"):
                    details = data.get("error")
                    error = details if isinstance(details, dict) else {"message": details}
                    message = str(error.get("message") or response.reason_phrase)
                    if "base64," in message:
                        message = message.split("base64,", 1)[0]
                    raise ArkError(response.status_code, str(error.get("code", "HTTPError")), message[:650], entry["request_id"], retry_after)
                actual = str(data.get("model", ""))
                if not matches_returned_model(model, actual):
                    raise ArkError(response.status_code, "ModelMismatch", f"Unexpected returned model: {actual}", entry["request_id"])
                entry.update(actual_model=actual, request_id=entry["request_id"] or data.get("id", ""), usage=data.get("usage", {}))
                if route == "chat/completions":
                    choices = data.get("choices")
                    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                        raise ArkError(response.status_code, "Incomplete", "Reply contained no choice", entry["request_id"])
                    entry["finish_reason"] = choices[0].get("finish_reason")
                if index_embedding:
                    _recover_index_embedding(generation)
                return data, entry["request_id"], time.monotonic() - all_started
            except (httpx.TransportError, ArkError) as exc:
                error = exc if isinstance(exc, ArkError) else ArkError(0, type(exc).__name__, "Ark transport error")
                entry.update(status=error.status, code=error.code, message=error.message)
                transient = error.status in (0, 429, 500, 502, 503, 504)
                retry_after = error.retry_after
                retry_limit = INDEX_RETRY_AFTER_LIMIT if offline else 30
                quota = (permanent_quota_error(error.code, error.message) if offline
                         else "quota" in (error.code + error.message).casefold())
                if not transient or quota or retry_after > retry_limit:
                    raise error
                if offline:
                    delay = retry_delay(attempt, retry_after, base=5, maximum=60)
                    if index_embedding and error.status == 429:
                        _defer_index_embedding(delay, generation)
                else:
                    delay = max(retry_after, 2 ** attempt)
                if attempt == max_attempts:
                    raise error
                if index_embedding and error.status == 429:
                    continue
            finally:
                entry["seconds"] = round(time.monotonic() - started, 4)
                self._record(entry)
            time.sleep(delay)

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

    def chat(self, model, prompt, *, stage, images=(), video=None, audio=None, low=False, synthesis_effort=None,
             explain_change=False, on_first_content=None):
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
            from .intent import intent_schema
            payload["thinking"] = {"type": "disabled"}
            payload["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "question_intent", "strict": True, "schema": intent_schema()}}
        elif stage in ("fast_final", "final", "valves_final"):
            effort = synthesis_effort or final_effort(model)
            if effort != "provider_default":
                payload["reasoning_effort"] = effort
            payload["response_format"] = answer_format(stage, explain_change=explain_change)
        elif low:
            payload["reasoning_effort"] = "low"
        if stage in ("index_event", "index_relation_names", "index_relation_extract"):
            payload["response_format"] = relation_format(stage)
        streamed = stage in ("valves_final", "index_relation_names", "index_relation_extract")
        if streamed:
            payload.update(stream=True, stream_options={"include_usage": True})
        # Keep the observer local to this call, outside the provider's JSON payload.
        options = {"on_first_content": on_first_content} if on_first_content is not None else {}
        try:
            reply, req_id, seconds = self._send("chat/completions", payload, stage, **options)
        except ArkError as exc:
            message = exc.message.lower()
            if not (exc.status == 400 and "response_format" in payload and
                    ("response_format" in message or "json_schema" in message) and
                    ("unsupported" in message or "not support" in message)):
                raise
            if stage == "intent":
                raise ArkError(400, "IntentFormatUnsupported", "Intent schema unsupported", exc.request_id) from exc
            del payload["response_format"]
            reply, req_id, seconds = self._send("chat/completions", payload, stage, **options)
        choice = reply["choices"][0]
        message = choice.get("message")
        text = message.get("content") if isinstance(message, dict) else None
        if isinstance(text, list):
            text = "".join(part["text"] for part in text if isinstance(part, dict) and isinstance(part.get("text"), str))
        if (not isinstance(text, str) or not text.strip() or choice.get("finish_reason") in ("length", "content_filter")
                or (streamed and choice.get("finish_reason") != "stop")):
            raise ArkError(200, "Incomplete", "Reply content was empty or truncated", req_id)
        return {"text": text, "request_id": req_id, "model": reply["model"], "seconds": seconds,
                "usage": reply.get("usage", {}), "finish_reason": choice.get("finish_reason"),
                "first_content_seconds": reply.get("first_content_seconds")}
