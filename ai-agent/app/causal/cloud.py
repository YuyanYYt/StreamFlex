"""Aliyun workspace API with a content-addressed cache and a request ledger."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
import mimetypes
import os
from pathlib import Path
import random
import re
import subprocess
import threading
import time
from urllib.parse import urlparse
from uuid import uuid4

import httpx


DEFAULT_PROFILE = Path.home() / ".config/streamflex/causal-story-cloud.json"
DIMENSION = 1536
ASR_MODEL = "qwen3-asr-flash-filetrans"
HIGH_REASONING_TIMEOUT = httpx.Timeout(140, connect=15, pool=60, read=360)


class CloudError(RuntimeError):
    def __init__(self, code, message, status=0, request_id=""):
        super().__init__(f"{status} {code}: {message}" + (f" [{request_id}]" if request_id else ""))
        self.code = code
        self.status = status


@dataclass(frozen=True)
class Reply:
    text: str
    model: str
    request_id: str
    usage: dict
    finish_reason: str


def json_object(text: str) -> dict:
    decoder = json.JSONDecoder()
    prepared = text.strip()
    for match in re.finditer(r"\{", prepared):
        try:
            value, _ = decoder.raw_decode(prepared[match.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise ValueError("Cloud response did not contain a JSON object")


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    staging = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with staging.open("x", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)


@lru_cache(maxsize=10000)
def _file_digest(path: Path, version: tuple) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def aliyun_host(parts):
    return (parts.username is None and parts.password is None
            and bool(parts.hostname) and parts.hostname.endswith(".aliyuncs.com"))


def file_digest(path: Path) -> str:
    stat = path.stat()
    return _file_digest(path, (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))


class Cloud:
    def __init__(self, root: Path, profile: Path = DEFAULT_PROFILE, *, chat_parallel=20, embed_parallel=32):
        self.root = root
        self.root.mkdir(exist_ok=True, parents=True, mode=0o700)
        config = json.loads(profile.read_text(encoding="utf-8"))
        api = config["api"]
        self._key = os.environ.get("STORY_QWEN_API_KEY")
        if not self._key:
            credential = api["credential"]
            self._key = subprocess.check_output(
                ["/usr/bin/security", "find-generic-password", "-w",
                 "-s", credential["service"], "-a", credential["account"]],
                text=True, timeout=12, stderr=subprocess.DEVNULL,
            ).strip()
        self.chat_url = api["openai_compatible_base_url"].rstrip("/") + "/chat/completions"
        self.embedding_url = api["multimodal_embedding"]["url"]
        workspace = urlparse(self.chat_url)
        embedding = urlparse(self.embedding_url)
        if (workspace.scheme != "https" or embedding.scheme != "https" or not workspace.hostname
                or workspace.username is not None or embedding.username is not None
                or (workspace.hostname, workspace.port or 443) != (embedding.hostname, embedding.port or 443)):
            raise ValueError("Chat and embedding must use the same HTTPS workspace")
        self.workspace = f"{workspace.scheme}://{workspace.netloc}"
        models = config["models"]
        self.main_model = models["video_and_image_text"]
        self.audio_model = models["speech_and_audio"]
        self.embed_model = models["embedding"]
        self.asr_model = ASR_MODEL
        self.http = httpx.Client(
            timeout=httpx.Timeout(140, connect=15, pool=60),
            limits=httpx.Limits(max_connections=112, max_keepalive_connections=80, keepalive_expiry=45),
        )
        self._chat_slots = threading.BoundedSemaphore(chat_parallel)
        self._embed_slots = threading.BoundedSemaphore(embed_parallel)
        self._stripes = [threading.Lock() for _ in range(107)]
        self._upload_stripes = [threading.Lock() for _ in range(83)]
        self._policy_lock = threading.Lock()
        self._policies = {}
        self._ledger_lock = threading.Lock()

    def close(self):
        self.http.close()

    def _lock(self, key):
        return self._stripes[int(key[:8], 16) % len(self._stripes)]

    def _cached(self, category, key, compute):
        path = self.root / "cloud-cache" / category / key[:2] / f"{key}.json"
        with self._lock(key):
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
            value = compute()
            write_json(path, value)
            return value

    def _log(self, endpoint, model, request_id, elapsed, *, usage=None, error=None, extra=None):
        entry = {
            "time": time.time(), "endpoint": endpoint, "model": model,
            "request_id": request_id, "seconds": round(elapsed, 3),
            "usage": usage or {}, "error": error,
        }
        if extra:
            entry.update(extra)
        with self._ledger_lock, (self.root / "cloud-requests.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")

    def _request(self, method, url, *, body=None, params=None, headers=None,
                 timeout=httpx.USE_CLIENT_DEFAULT, retries=5):
        hdr = {"Authorization": "Bearer " + self._key}
        hdr.update(headers or {})
        for attempt in range(retries):
            wait = None
            try:
                response = self.http.request(
                    method, url, json=body, params=params, headers=hdr, timeout=timeout,
                )
                try:
                    data = response.json()
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    data = {"code": "InvalidResponse", "message": "Expected a JSON object from Bailian"}
                request_id = data.get("request_id") or response.headers.get("x-request-id", "")
                error = data.get("error") or data
                if not isinstance(error, dict):
                    error = {"code": "ProviderError", "message": str(error)}
                code = error.get("code")
                if response.is_success and not data.get("error") and (not code or "output" in data):
                    return data, request_id
                message = str(error.get("message") or response.reason_phrase)
                message = message.replace(self._key, "[redacted]")
                message = re.sub(r"(?:data:|https?://|oss://)\S+", "[media]", message)
                failure = CloudError(code or "HTTP", message[:360], response.status_code, request_id)
                permanent = any(x in str(code).lower() for x in (
                    "insufficient", "accountquotaexceeded", "arrear", "billing",
                ))
                if permanent or (response.status_code not in (408, 429) and response.status_code < 500):
                    raise failure
                retry_after = response.headers.get("retry-after", "")
                if retry_after.isdecimal():
                    wait = min(int(retry_after), 45)
            except httpx.TransportError as exc:
                failure = CloudError(type(exc).__name__, "Bailian transport did not complete")
            if attempt + 1 < retries:
                time.sleep(wait if wait is not None else min(2 ** attempt, 20) + random.random())
        raise failure

    def _infer(self, endpoint, url, model, body, *, headers=None, limiter=None, extra=None,
               timeout=httpx.USE_CLIENT_DEFAULT):
        start = time.monotonic()
        try:
            if limiter is None:
                data, request_id = self._request("POST", url, body=body, headers=headers, timeout=timeout)
            else:
                with limiter:
                    data, request_id = self._request("POST", url, body=body, headers=headers, timeout=timeout)
        except CloudError as exc:
            self._log(endpoint, model, "", time.monotonic() - start, error=str(exc), extra=extra)
            raise
        self._log(endpoint, model, request_id or data.get("id", ""), time.monotonic() - start,
                  usage=data.get("usage"), extra=extra)
        return data, request_id

    def _policy(self, model, *, rejected=None):
        with self._policy_lock:
            existing = self._policies.get(model)
            if existing and existing[0] > time.monotonic() and existing[1] is not rejected:
                return existing[1]
            started = time.monotonic()
            try:
                data, request_id = self._request(
                    "GET", self.workspace + "/api/v1/uploads",
                    params={"action": "getPolicy", "model": model},
                )
            except CloudError as exc:
                self._log("upload-policy", model, "", time.monotonic() - started, error=str(exc))
                raise
            self._log("upload-policy", model, request_id, time.monotonic() - started)
            policy = data["data"]
            self._policies[model] = (
                time.monotonic() + max(5, min(180, int(policy.get("expire_in_seconds") or 60) - 10)),
                policy,
            )
            return policy

    def upload(self, path: Path, model: str) -> str:
        key = digest([model, file_digest(path), path.suffix])
        record = self.root / "temporary-media" / key[:2] / f"{key}.json"
        lock = self._upload_stripes[int(key[:8], 16) % len(self._upload_stripes)]
        with lock:
            if record.is_file():
                entry = json.loads(record.read_text(encoding="utf-8"))
                if entry["valid_until"] > time.time():
                    return entry["uri"]
            rejected = None
            for attempt in range(3):
                policy = self._policy(model, rejected=rejected)
                host = urlparse(policy["upload_host"])
                if host.scheme != "https" or not aliyun_host(host):
                    raise ValueError("Unexpected Bailian upload host")
                object_key = f"{policy['upload_dir']}/streamflex-{key[:24]}-{uuid4().hex[:8]}{path.suffix}"
                fields = {
                    "OSSAccessKeyId": policy["oss_access_key_id"],
                    "Signature": policy["signature"],
                    "policy": policy["policy"],
                    "x-oss-object-acl": policy["x_oss_object_acl"],
                    "x-oss-forbid-overwrite": policy["x_oss_forbid_overwrite"],
                    "key": object_key, "success_action_status": "200",
                }
                try:
                    started = time.monotonic()
                    with path.open("rb") as handle:
                        request = self.http.build_request("POST", policy["upload_host"], data=fields,
                                                          files={"file": (path.name, handle)})
                        if path.stat().st_size < 2_000_000:
                            request.read()
                        response = self.http.send(request)
                    if response.status_code == 200:
                        uri = "oss://" + object_key
                        write_json(record, {"uri": uri, "valid_until": time.time() + 46 * 3600})
                        self._log("upload", model, response.headers.get("x-oss-request-id", ""),
                                  time.monotonic() - started, extra={"bytes": path.stat().st_size})
                        return uri
                    if response.status_code == 403:
                        rejected = policy
                    error = CloudError("Upload", "Bailian temporary media upload failed", response.status_code)
                except httpx.TransportError as exc:
                    error = CloudError(type(exc).__name__, "Bailian media upload did not complete")
                self._log("upload", model, "", time.monotonic() - started, error=str(error),
                          extra={"bytes": path.stat().st_size})
                time.sleep(1 + attempt)
            raise error

    @staticmethod
    def _inline(path: Path) -> str:
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")

    def chat(self, prompt: str, *, system=None, model=None, effort="low", video=(), audio=(),
             images=(), json_output=False, max_tokens=None, video_fps=4) -> Reply:
        model = model or self.main_model
        videos, audios, images = tuple(map(Path, video)), tuple(map(Path, audio)), tuple(map(Path, images))
        if audios and model != self.audio_model:
            raise ValueError("Route original audio to the Omni model")
        tokens = max_tokens or (5000 if effort == "xhigh" else 1800)
        high_reasoning = model == self.main_model and effort == "xhigh"
        if high_reasoning:
            budgets = tuple(sorted({max(tokens, cap) for cap in (16384, 32768, 65536)}))
        elif model == self.main_model and effort == "low":
            # Bailian shares max_tokens between thinking and the reply, even at low effort.
            # Historical selection and review prompts request only enough tokens for their JSON.
            budgets = tuple(sorted({max(tokens, cap) for cap in (2048, 4096, 8192)}))
        else:
            budgets = tuple(sorted({tokens, max(tokens, min(tokens * 2, 16000))}))
        identity = [
            "chat-v3", model, effort, json_output, tokens, system, prompt,
            [[file_digest(p) for p in paths] for paths in (videos, audios, images)],
        ]
        if videos and video_fps != 4:
            identity.append(video_fps)
        key = digest(identity)

        def fetch():
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            media = []
            inline_size = 0
            for path in videos:
                size = path.stat().st_size
                if inline_size + size <= 2_700_000:
                    url = self._inline(path)
                    inline_size += size
                else:
                    url = self.upload(path, model)
                media.append({"type": "video_url", "video_url": {"url": url, "fps": video_fps}})
            for path in audios:
                media.append({"type": "input_audio", "input_audio": {"data": self._inline(path)}})
            for path in images:
                media.append({"type": "image_url", "image_url": {"url": self._inline(path)}})
            messages.append({"role": "user", "content": (
                [{"type": "text", "text": prompt}, *media] if media else prompt
            )})
            body = {"model": model, "messages": messages, "max_tokens": tokens}
            if effort == "none":
                body["enable_thinking"] = False
            elif model == self.main_model:
                body["reasoning_effort"] = effort
            elif effort == "low":
                body["enable_thinking"] = True
            if model == self.audio_model:
                body["modalities"] = ["text"]
            if json_output and model != self.audio_model:
                body["response_format"] = {"type": "json_object"}
            if json_output and "json" not in prompt.lower():
                if media:
                    messages[-1]["content"][0]["text"] += "\n请只输出 JSON 对象。"
                else:
                    messages[-1]["content"] += "\n请只输出 JSON 对象。"
            for attempt, budget in enumerate(budgets, 1):
                body["max_tokens"] = budget
                while True:
                    try:
                        data, request_id = self._infer(
                            "chat", self.chat_url, model, body,
                            headers={"X-DashScope-OssResourceResolve": "enable"}, limiter=self._chat_slots,
                            timeout=HIGH_REASONING_TIMEOUT if high_reasoning else httpx.USE_CLIENT_DEFAULT,
                            extra={"effort": effort, "video_inputs": len(videos), "audio_inputs": len(audios),
                                   "image_inputs": len(images), "result_key": key,
                                   "completion_attempt": attempt, "max_tokens": budget,
                                   "server_json": "response_format" in body},
                        )
                        break
                    except CloudError as exc:
                        if (exc.status != 400 or "response_format" not in body
                                or "abnormal while generating a JSON response" not in str(exc)):
                            raise
                        # Keep the same prompt, model, modality and effort when server JSON mode rejects a reply.
                        del body["response_format"]
                choice = data["choices"][0]
                message = choice["message"].get("content")
                if isinstance(message, list):
                    message = "\n".join(x.get("text", "") for x in message if isinstance(x, dict))
                reason = choice.get("finish_reason")
                if reason != "length" or (isinstance(message, str) and message.strip() and not json_output and not high_reasoning):
                    break
            if not isinstance(message, str) or not message.strip():
                raise CloudError("EmptyCompletion", f"{model} returned no text ({choice.get('finish_reason')})",
                                 request_id=request_id)
            if (json_output or high_reasoning) and choice.get("finish_reason") == "length":
                raise CloudError("TruncatedCompletion", f"{model} exhausted the output budget",
                                 request_id=request_id)
            if json_output and model != self.audio_model and "response_format" not in body:
                try:
                    json_object(message)
                except ValueError as exc:
                    raise CloudError("InvalidStructuredCompletion", str(exc), request_id=request_id) from exc
            return {"text": message, "model": data.get("model") or model,
                    "request_id": request_id or data.get("id", ""), "usage": data.get("usage", {}),
                    "finish_reason": choice.get("finish_reason", "")}

        return Reply(**self._cached("chat", key, fetch))

    def embed(self, contents, *, fusion=False, instruction=None, fps=None):
        """Input elements pair one of text / image / video with text or a local path."""
        if not contents or len(contents) > 20:
            raise ValueError("Bailian embedding accepts 1–20 items")
        parameters = {"dimension": DIMENSION, "enable_fusion": fusion}
        if instruction:
            parameters["instruct"] = instruction
        if fps is not None:
            parameters["fps"] = fps
        identity = [[kind, val if kind == "text" else file_digest(Path(val))] for kind, val in contents]
        key = digest(["embed-v3", self.embed_model, parameters, identity])

        def fetch():
            rows = []
            for kind, value in contents:
                if kind == "image":
                    value = self._inline(Path(value))
                elif kind == "video":
                    value = self.upload(Path(value), self.embed_model)
                rows.append({kind: value})
            body = {"model": self.embed_model, "input": {"contents": rows}, "parameters": parameters}
            data, _ = self._infer(
                "embed", self.embedding_url, self.embed_model, body,
                headers={"X-DashScope-OssResourceResolve": "enable"}, limiter=self._embed_slots,
                extra={"fusion": fusion, "inputs": [kind for kind, _ in contents], "result_key": key},
            )
            entries = data["output"]["embeddings"]
            positions = [row.get("index") for row in entries]
            if len(entries) > 1 and all(isinstance(i, int) for i in positions) and len(set(positions)) == len(entries):
                entries = sorted(entries, key=lambda row: row["index"])
            vectors = [row["embedding"] for row in entries]
            if len(vectors) != (1 if fusion else len(contents)) or any(
                len(row) != DIMENSION or not all(math.isfinite(x) for x in row) or not any(row)
                for row in vectors
            ):
                raise CloudError("InvalidEmbedding", "Bailian returned an unexpected vector shape")
            return vectors

        return self._cached("embed", key, fetch)

    def transcribe(self, audio: Path) -> dict:
        key = digest([self.asr_model, file_digest(audio), "word-times"])
        with self._lock(key):
            return self._transcribe_once(audio, key)

    def _transcribe_once(self, audio, key):
        path = self.root / "transcriptions" / f"{key}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        task_file = path.with_suffix(".task.json")
        if task_file.is_file():
            task_id = json.loads(task_file.read_text(encoding="utf-8"))["task_id"]
        else:
            url = self.upload(audio, self.asr_model)
            body = {"model": self.asr_model, "input": {"file_url": url},
                    "parameters": {"channel_id": [0], "enable_itn": False, "enable_words": True}}
            response, _ = self._infer(
                "asr-submit", self.workspace + "/api/v1/services/audio/asr/transcription", self.asr_model,
                body, headers={"X-DashScope-Async": "enable", "X-DashScope-OssResourceResolve": "enable"},
            )
            task_id = response["output"]["task_id"]
            write_json(task_file, {"task_id": task_id})
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            data, request_id = self._request("GET", self.workspace + f"/api/v1/tasks/{task_id}")
            output = data["output"]
            state = output["task_status"]
            if state == "SUCCEEDED":
                result = output.get("result") or (output.get("results") or [{}])[0]
                download = result.get("transcription_url")
                if not download:
                    raise CloudError("ASRResult", "Completed ASR task has no transcript URL", request_id=request_id)
                parsed = urlparse(download)
                if parsed.scheme not in ("http", "https") or not aliyun_host(parsed):
                    raise CloudError("ASRResult", "Unexpected transcription download host")
                # Beijing's signed result link currently comes back with HTTP.
                value = self._download_transcript(parsed._replace(scheme="https").geturl())
                self._log("asr-result", self.asr_model, request_id, 0, usage=data.get("usage"))
                write_json(path, value)
                return value
            if state not in ("PENDING", "RUNNING", "QUEUING"):
                if output.get("code") in ("FILE_NO_VALID_AUDIO", "NO_SPEECH", "NO_VALID_SPEECH"):
                    value = {"transcripts": [], "provider_code": output["code"]}
                    write_json(path, value)
                    return value
                reason = str(output.get("message", "")).replace(self._key, "[redacted]")
                reason = re.sub(r"(?:https?://|oss://)\S+", "[media]", reason)
                task_file.replace(task_file.with_name(f"{key}.{task_id}.failed.json"))
                raise CloudError(output.get("code", state), reason[:300], request_id=request_id)
            time.sleep(3)
        raise CloudError("ASRPending", "Bailian transcription remains queued after 30 minutes")

    def _download_transcript(self, url):
        for attempt in range(3):
            try:
                response = self.http.get(url)
                if response.is_success:
                    value = response.json()
                    if not isinstance(value, dict):
                        raise ValueError("Missing transcript")
                    return value
                failure = CloudError("ASRDownload", "Transcription file download failed", response.status_code)
                if response.status_code not in (408, 429) and response.status_code < 500:
                    raise failure
            except (httpx.TransportError, ValueError):
                failure = CloudError("ASRDownload", "Transcription file download did not complete")
            if attempt < 2:
                time.sleep(2 ** attempt)
        raise failure
