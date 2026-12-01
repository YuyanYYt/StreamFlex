"""Resolve the catalog's original film for local clipping during story chat."""
import fcntl
import hashlib
import http.client
import ipaddress
import json
import os
import socket
import ssl
import tempfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit

PROJECT = Path(__file__).resolve().parents[2]
VIDEO_SUFFIXES = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ts", ".flv", ".mpeg", ".mpg"}


def story_source(local_path: str, video_url: str, *, indexed_only: bool = False,
                 playback_digest: str | None = None, revalidate: bool = False) -> Path:
    if bool(local_path) == bool(video_url):
        raise ValueError("缺少可回看的影片原片")
    if not local_path:
        if indexed_only:
            directory = _remote_directory(video_url)
            try:
                metadata = json.loads((directory / "source.json").read_text())
                key = metadata["digest"]
                if len(key) == 64 and all(character in "0123456789abcdef" for character in key):
                    cached = directory / (key + ".mp4")
                    if cached.is_file() and (playback_digest is None or key == playback_digest):
                        return _remote_source(video_url) if revalidate else cached
            except (OSError, ValueError, KeyError, TypeError):
                pass
            from .causal import INDEX_NOT_READY, IndexNotReady

            raise IndexNotReady(INDEX_NOT_READY)
        return _remote_source(video_url)
    configured = os.getenv("STREAMFLEX_ALLOWED_MEDIA_ROOTS", "")
    roots = ([Path(item).expanduser() for item in configured.split(os.pathsep) if item]
             if configured else [PROJECT / "backend/storage/videos", PROJECT / "backend/src/main/resources/static/media"])
    path = Path(local_path).resolve(strict=True)
    if (not path.is_file() or path.suffix.lower() not in VIDEO_SUFFIXES
            or not any(path.is_relative_to(root.resolve()) for root in roots)):
        raise ValueError("无法从媒体目录读取当前影片")
    return path


def _public_connection(url: str):
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
        raise ValueError("远程影片地址无效")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError("远程影片需要使用可公开访问的媒体地址")
    # Pin the connection to an address checked above, including on each redirect.
    sock = socket.create_connection((addresses[0][4][0], port), timeout=30)
    connection = http.client.HTTPConnection(parts.hostname, port=port, timeout=30)
    try:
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


def _remote_source(url: str) -> Path:
    directory = _remote_directory(url)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "source.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        meta_file = directory / "source.json"
        meta = json.loads(meta_file.read_text()) if meta_file.is_file() else {}
        cached = directory / (meta.get("digest", "") + ".mp4")
        headers = {}
        if cached.is_file():
            if meta.get("etag") and not meta["etag"].startswith("W/"):
                headers["If-None-Match"] = meta["etag"]
        current_url = url
        for _ in range(6):
            connection, target = _public_connection(current_url)
            try:
                validators = headers if current_url == meta.get("effective_url",url) else {}
                connection.request("GET", target, headers=validators)
                response = connection.getresponse()
                if response.status == 304 and validators and cached.is_file():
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
                            if output.tell() + len(chunk) > limit:
                                raise ValueError("远程影片文件超过可缓存大小")
                            output.write(chunk)
                            digest.update(chunk)
                    # Restrict demuxers: a remote playlist must never direct ffmpeg to local files.
                    import av
                    with av.open(str(tmp), options={"format_whitelist": "mov,matroska,webm,avi,mpegts,flv,mpeg",
                                                    "protocol_whitelist": "file"}) as container:
                        if not container.streams.video:
                            raise ValueError("远程文件中没有可回看的视频")
                    key = digest.hexdigest()
                    path = directory / (key + ".mp4")
                    if not path.exists():
                        tmp.replace(path)
                    next_meta = directory / "source.next.json"
                    next_meta.write_text(json.dumps({"digest": key, "effective_url":current_url, "etag": response.getheader("ETag"),
                                                    "modified": response.getheader("Last-Modified")}))
                    next_meta.replace(meta_file)
                    return path
                finally:
                    tmp.unlink(missing_ok=True)
            finally:
                connection.close()
        raise ValueError("远程影片重定向次数过多")
