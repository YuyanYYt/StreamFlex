"""Resolve the catalog's original film for local clipping during story chat."""
from contextlib import contextmanager
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import av

from .jobs import check_cancelled

PROJECT = Path(__file__).resolve().parents[2]
VIDEO_SUFFIXES = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ts", ".flv", ".mpeg", ".mpg"}

DEMUX_OPTIONS = {"format_whitelist": "mov,matroska,webm,avi,mpegts,flv,mpeg", "protocol_whitelist": "file"}


class AgentInputError(ValueError):
    """An Agent input failed validation before a provider operation."""


@contextmanager
def open_media(path):
    try:
        with av.open(str(path), options=DEMUX_OPTIONS) as container:
            yield container
    except (av.FFmpegError, FileNotFoundError) as exc:
        raise AgentInputError("影片文件不可读取或媒体格式无效") from exc


def allowed_media_roots():
    configured = os.getenv("STREAMFLEX_ALLOWED_MEDIA_ROOTS", "").strip()
    if configured:
        return [Path(item.strip()).expanduser().resolve() for item in configured.split(os.pathsep) if item.strip()]
    return [(PROJECT / "backend/storage/videos").resolve(), (PROJECT / "backend/src/main/resources/static/media").resolve()]


def local_media_path(raw, roots):
    try:
        path = Path(raw).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise AgentInputError("无法从媒体目录读取当前影片") from exc
    if (not path.is_file() or path.suffix.lower() not in VIDEO_SUFFIXES
            or not any(path.is_relative_to(root) for root in roots)):
        raise AgentInputError("无法从媒体目录读取当前影片")
    return path


def remote_metadata(directory, *, candidate=False):
    try:
        path = directory / ("download.json" if candidate else "source.json")
        if path.is_symlink():
            return {}
        meta = json.loads(path.read_text())
        if isinstance(meta, dict) and isinstance(meta.get("digest"), str) and re.fullmatch(r"[0-9a-f]{64}", meta["digest"]):
            return meta
    except (OSError, ValueError):
        pass
    return {}


def story_source(local_path: str, video_url: str, *, indexed_only: bool = False,
                 playback_digest: str | None = None, revalidate: bool = False,
                 candidate: bool = False, source_sha256: str | None = None, cancelled=None) -> Path:
    from .causal import INDEX_NOT_READY, IndexNotReady
    from .causal.cloud import file_digest

    check_cancelled(cancelled)
    if bool(local_path) == bool(video_url):
        raise ValueError("缺少可回看的影片原片")
    if source_sha256 and playback_digest and source_sha256 != playback_digest:
        raise IndexNotReady(INDEX_NOT_READY)
    if local_path:
        path = local_media_path(local_path, allowed_media_roots())
        if source_sha256 and file_digest(path) != source_sha256:
            raise IndexNotReady(INDEX_NOT_READY)
        return path
    if not indexed_only:
        return _remote_source(video_url, candidate=candidate, cancelled=cancelled)

    directory = _remote_directory(video_url)
    key = source_sha256 or remote_metadata(directory).get("digest")
    if not key or not re.fullmatch(r"[0-9a-f]{64}", key) or (playback_digest and key != playback_digest):
        raise IndexNotReady(INDEX_NOT_READY)
    cached = directory / (key + ".mp4")
    if not cached.is_file() or cached.is_symlink() or (source_sha256 and file_digest(cached) != key):
        raise IndexNotReady(INDEX_NOT_READY)
    # Legacy clients without a playback digest may check freshness, but a question
    # must never promote an unindexed download to the active playback version.
    if revalidate and not source_sha256 and _remote_source(video_url, candidate=True, cancelled=cancelled) != cached:
        raise IndexNotReady(INDEX_NOT_READY)
    return cached


def public_address(raw):
    ip = ipaddress.ip_address(raw)
    if isinstance(ip, ipaddress.IPv6Address):
        # Transition prefixes can encode a destination outside the IPv6 global-unicast policy.
        if ip.ipv4_mapped:
            return public_address(ip.ipv4_mapped)
        if ip in ipaddress.IPv6Network("64:ff9b::/96") or ip in ipaddress.IPv6Network("64:ff9b:1::/48"):
            return False
        if ip.sixtofour or ip.teredo:
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def _public_connection(url: str):
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
        raise ValueError("远程影片地址无效")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    if not addresses or any(not public_address(item[4][0]) for item in addresses):
        raise ValueError("远程影片需要使用可公开访问的媒体地址")
    # Pin the connection to an address checked above, including on each redirect.
    sock = socket.create_connection((addresses[0][4][0], port), timeout=30)
    try:
        factory = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        connection = factory(parts.hostname, port=port, timeout=30)
        if parts.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
        connection.sock = sock
        return connection, (parts.path or "/") + (("?" + parts.query) if parts.query else "")
    except BaseException:
        sock.close()
        raise


def _remote_directory(url: str) -> Path:
    root = Path(os.environ.get("STREAMFLEX_STORY_SOURCE_CACHE", str(PROJECT / "backend/storage/story-sources")))
    return root / hashlib.sha256(url.encode()).hexdigest()


def _remote_source(url: str, *, candidate=False, cancelled=None) -> Path:
    from .causal.cloud import file_digest

    directory = _remote_directory(url)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "source.lock").open("a") as lock:
        while True:
            check_cancelled(cancelled)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.1)
        # The download validator is never a playback pointer. It can refer to an
        # unpublished candidate. A 304 still requires the matching, intact bytes.
        meta_file = directory / ("download.json" if candidate else "source.json")
        meta = (remote_metadata(directory, candidate=True) if candidate else {}) or remote_metadata(directory)
        cached = directory / (meta.get("digest", "") + ".mp4")
        headers = {}
        if cached.is_file():
            if isinstance(meta.get("etag"), str) and meta["etag"] and not meta["etag"].startswith("W/"):
                headers["If-None-Match"] = meta["etag"]
        current_url = url
        for _ in range(6):
            check_cancelled(cancelled)
            connection, target = _public_connection(current_url)
            try:
                validators = headers if current_url == meta.get("effective_url",url) else {}
                connection.request("GET", target, headers=validators)
                response = connection.getresponse()
                check_cancelled(cancelled)
                if response.status == 304 and validators and cached.is_file():
                    if cached.is_symlink() or file_digest(cached) != meta["digest"]:
                        raise AgentInputError("已缓存影片与记录的校验值不一致")
                    return cached
                if response.status in {301, 302, 303, 307, 308} and response.getheader("Location"):
                    current_url = urljoin(current_url, response.getheader("Location"))
                    continue
                if response.status != 200:
                    raise ValueError("远程影片暂时无法读取")
                limit = int(os.environ.get("STREAMFLEX_STORY_MAX_REMOTE_BYTES", str(4 * 1024**3)))
                if int(response.getheader("Content-Length") or 0) > limit:
                    raise ValueError("远程影片文件超过可缓存大小")
                with tempfile.NamedTemporaryFile(dir=directory, delete=False) as output:
                    tmp = Path(output.name)
                try:
                    digest = hashlib.sha256()
                    with tmp.open("wb") as output:
                        while chunk := response.read(1024 * 1024):
                            check_cancelled(cancelled)
                            if output.tell() + len(chunk) > limit:
                                raise ValueError("远程影片文件超过可缓存大小")
                            output.write(chunk)
                            digest.update(chunk)
                    # Restrict demuxers: a remote playlist must never direct ffmpeg to local files.
                    with open_media(tmp) as container:
                        if not container.streams.video:
                            raise ValueError("远程文件中没有可回看的视频")
                    key = digest.hexdigest()
                    path = directory / (key + ".mp4")
                    check_cancelled(cancelled)
                    if not path.exists():
                        tmp.replace(path)
                    elif path.is_symlink() or file_digest(path) != key:
                        raise AgentInputError("已缓存影片与记录的校验值不一致")
                    check_cancelled(cancelled)
                    with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as output:
                        next_meta = Path(output.name)
                        json.dump({"digest": key, "effective_url": current_url, "etag": response.getheader("ETag"),
                                   "modified": response.getheader("Last-Modified")}, output)
                    next_meta.replace(meta_file)
                    return path
                finally:
                    tmp.unlink(missing_ok=True)
            except http.client.HTTPException as exc:
                raise AgentInputError("远程影片传输或媒体格式无效") from exc
            finally:
                connection.close()
        raise ValueError("远程影片重定向次数过多")
