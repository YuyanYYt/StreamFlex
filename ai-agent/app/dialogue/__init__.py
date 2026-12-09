"""Application services shared by the upload worker and authenticated playback chat."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import io
import logging
from pathlib import Path
import os
from uuid import uuid4
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from PIL import Image
import psycopg

from ..causal import INDEX_NOT_READY, IndexNotReady, _database_settings, _source, _story_root
from .fast import run
from .ingest import build, LITE, stage_entities
from .provider import EMBED_MODEL, PLAYBACK_FINAL_MODEL, PLAYBACK_GATE_MODEL, TEXT_COMPARISONS, Provider
from .presentation import bind_phrases, clean_prose, dialogue_phrase_span, phrase_ranges
from .relation_ingest import assemble_relations
from .relation_store import legacy_rows, pg_relations, read_graph, relation_inputs
from .route import explicit_time, save
from .schema import ALL_EVIDENCE, FRAME_ONLY
from .store import PgStore, attach_relations, publish, reuse_frame_index
from .story_relations import published_relations

logger = logging.getLogger(__name__)


def legacy_relation_path(root):
    return os.getenv("STORY_RELATION_INDEX", str(root/"story-relations.sqlite3"))


@contextmanager
def film_lock(dsn, key):
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))", (key,))
        yield


def manifest(dsn, sha):
    try:
        with psycopg.connect(dsn) as conn:
            row = conn.execute("""SELECT v.evidence_sha256,v.manifest,v.version_key FROM story_dialogue.current_version c
                               JOIN story_dialogue.film_version v USING(version_key) WHERE c.source_sha256=%s""", (sha,)).fetchone()
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName):
        return None
    if row and row[1].get("ready") == "1" and row[1].get("embedding_model") == EMBED_MODEL:
        relationships = row[1].get("relation_graph") or {}
        return {"source_sha256": sha, "evidence_version": row[0], "version_key": row[2],
                "embedding_scope": row[1].get("embedding_scope", ALL_EVIDENCE),
                "relation_graph": relationships if relationships.get("entities", 0) > 0 else None}
    return None


class PublicationState(TypedDict, total=False):
    current: dict | None
    folder: str
    database: str
    checked: dict
    receipt: dict


def index_film(title, local_path, progress, *, force=False):
    root = _story_root()
    source = _source(local_path, title)
    dsn, _ = _database_settings(root, start_local=True)
    sha = source.sha256

    def inspect_version(_state):
        current = manifest(dsn, sha)
        return {"current": current, "receipt": {"source_sha256": sha, "evidence_version": current["evidence_version"]}
                if current else {}}

    def build_candidate(state):
        engine = os.environ.get("STORY_ASR_ENGINE", "seed").strip().lower()
        if engine not in {"seed","whisper"}:
            raise ValueError("无效的语音识别引擎")
        folder = root/"dialogue-v2"/sha/engine
        if state["current"]:
            folder = folder/"rebuild"/state["current"]["evidence_version"]
        provider = Provider(folder/"build-requests.jsonl")
        try:
            path, checked = build(root, folder, source, provider, progress)
            return {"folder": str(folder), "database": str(path), "checked": checked}
        finally:
            provider.close()

    def publish_version(state):
        if _source(local_path, title).sha256 != sha:
            raise ValueError("建库期间原片发生变化")
        progress("STORY_PUBLISH", 97, "逐条校验并发布证据和关系版本")
        with film_lock(dsn, "publish:"+sha):
            receipt = publish(Path(state["database"]), state["checked"], dsn)
        save(Path(state["folder"])/"publication.json", receipt)
        return {"receipt": {"source_sha256": sha, "evidence_version": state["checked"]["index_sha256"]}}

    def reuse_version(state):
        current = state["current"]
        key = current["version_key"]
        progress("STORY_RELATIONS", 92, "复用原有证据，检查人、事、物关系索引")
        graph = read_graph(dsn, key) or legacy_rows(legacy_relation_path(root), sha, key)
        if graph is None:
            events, frames, observed, dialogue = relation_inputs(dsn, key)
            folder = root/"dialogue-v2"/sha/"relation-backfill"/current["evidence_version"]
            provider = Provider(folder/"build-requests.jsonl")
            try:
                workers = max(1, min(10, int(os.getenv("STORY_INDEX_WORKERS", "10"))))
                layer = stage_entities(events, observed, provider, folder, workers, dialogue=dialogue)
                graph = assemble_relations(events, frames, layer)
            finally:
                provider.close()
        if _source(local_path, title).sha256 != sha:
            raise ValueError("建库期间原片发生变化")
        progress("STORY_PUBLISH", 97, "发布已复用证据及关系索引")
        with film_lock(dsn, "publish:" + sha):
            if current["embedding_scope"] == FRAME_ONLY:
                attach_relations(dsn, sha, key, graph)
                version = current["evidence_version"]
            else:
                version = reuse_frame_index(source, current, dsn, relations=graph)
        return {"receipt": {"source_sha256": sha, "evidence_version": version}}

    def choose_version(state):
        current = state["current"]
        if force or not current:
            return "build_candidate"
        return END if current["embedding_scope"] == FRAME_ONLY and current["relation_graph"] else "reuse_version"

    graph = StateGraph(PublicationState)
    graph.add_node("inspect_version", inspect_version)
    graph.add_node("build_candidate", build_candidate)
    graph.add_node("publish_version", publish_version)
    graph.add_node("reuse_version", reuse_version)
    graph.add_edge(START, "inspect_version")
    graph.add_conditional_edges("inspect_version", choose_version, [END, "build_candidate", "reuse_version"])
    graph.add_edge("build_candidate", "publish_version")
    graph.add_edge("publish_version", END)
    graph.add_edge("reuse_version", END)
    with film_lock(dsn, "build:"+sha):
        return graph.compile(name="publish_film").invoke({})["receipt"]


def _encode_jpeg(image):
    image.thumbnail((320, 180))
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "JPEG", quality=70)
    return "data:image/jpeg;base64," + b64encode(buffer.getvalue()).decode("ascii")


def frame_asset(path):
    try:
        frame = Path(path).resolve(strict=True)
        if frame.is_relative_to(_story_root()) and frame.is_file() and frame.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return frame
    except (OSError, RuntimeError, ValueError):
        pass
    raise IndexNotReady(INDEX_NOT_READY)


def _thumbnail(path):
    try:
        with Image.open(frame_asset(path)) as image:
            return _encode_jpeg(image)
    except (IndexNotReady, OSError):
        return None


def _video_thumbnail(video_path, target_ms):
    if not video_path:
        return None
    try:
        import subprocess
        import imageio_ffmpeg
        proc = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-loglevel", "error",
                "-ss", f"{max(0.0, target_ms / 1000.0):.3f}",
                "-i", str(video_path),
                "-frames:v", "1",
                "-f", "image2pipe",
                "-vcodec", "mjpeg",
                "-",
            ],
            capture_output=True,
            timeout=6,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            with Image.open(io.BytesIO(proc.stdout)) as image:
                return _encode_jpeg(image)
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _resolve_thumbnail(path, video_path, target_ms):
    if path:
        encoded = _thumbnail(path)
        if encoded:
            return encoded
    return _video_thumbnail(video_path, target_ms)


def cards(dsn, key, media_id, ranges, *, video_path=None):
    cards = []
    spans = {}
    dialogue_rows = {}
    thumbnails = []
    thumb_jobs = {}
    with psycopg.connect(dsn) as conn, ThreadPoolExecutor(max_workers=4) as pool:
        for item in ranges:
            start,end=item["start_ms"],item["end_ms"]
            if start>=end:
                continue
            positioned = "offset" in item
            if positioned and item["ref"].startswith("D"):
                group = (start, end)
                if group not in dialogue_rows:
                    dialogue_rows[group] = conn.execute("""SELECT source,start_ms,end_ms,body
                        FROM story_dialogue.film_evidence WHERE version_key=%s AND kind IN ('subtitle','asr')
                        AND start_ms>=%s AND end_ms<=%s ORDER BY start_ms,end_ms,id""", (key,start,end)).fetchall()
                start,end = dialogue_phrase_span(item["title"], dialogue_rows[group], group)
            if not positioned and (start,end) in spans:
                spans[start,end]["refs"].append(item.get("ref",""))
                continue
            midpoint = (start + end) // 2
            record = conn.execute("""SELECT asset_path FROM story_dialogue.film_evidence
                       WHERE version_key=%s AND kind='frame' AND asset_path<>''
                       ORDER BY abs(start_ms::bigint-%s) LIMIT 1""",
                       (key, midpoint)).fetchone()
            frame_path = record[0] if record else ""
            if frame_path or video_path:
                job_key = frame_path or f"@video:{midpoint // 1000}"
                if job_key not in thumb_jobs:
                    thumb_jobs[job_key] = pool.submit(_resolve_thumbnail, frame_path, video_path, midpoint)
                thumbnails.append((len(cards), thumb_jobs[job_key]))
            title=item["title"]
            if not positioned and title.startswith("剧情对白 "):
                line=conn.execute("""SELECT body FROM story_dialogue.film_evidence WHERE version_key=%s
                          AND kind='subtitle' AND start_ms>=%s AND start_ms<%s ORDER BY length(body) DESC LIMIT 1""",
                          (key,start,end)).fetchone()
                title=line[0][:22] if line else "查看原片对白"
            title = (clean_prose(title).strip() or "查看片段").replace("[","［").replace("]","］")
            cards.append(dict(id=f"C{len(cards)+1}",film=media_id,start_ms=start,end_ms=end,
                              title=title if positioned else title[:64],
                              thumbnail=None,refs=[item.get("ref","")]))
            if positioned:
                cards[-1]["offset"] = item["offset"]
            else:
                spans[start,end]=cards[-1]
        for card_index, thumbnail in thumbnails:
            cards[card_index]["thumbnail"] = thumbnail.result()
    return sorted(cards, key=lambda card: (card["start_ms"], card["end_ms"]))


class InvalidTimecode(ValueError):
    pass


class PlaybackState(TypedDict, total=False):
    folder: Path
    version: dict
    result: dict


def answer_film(media_id, title, local_path, question, *, anchor_seconds=None, latest_question=None, comparison_model=None, run_id=None):
    root = _story_root()
    source = _source(local_path, title)
    dsn, _ = _database_settings(root, start_local=False)
    if comparison_model is not None and comparison_model not in TEXT_COMPARISONS:
        raise ValueError("未知的对照模型")

    def pin_version(_state):
        current = manifest(dsn, source.sha256)
        if not current:
            raise IndexNotReady(INDEX_NOT_READY)
        if anchor_seconds is not None and anchor_seconds*1000 >= source.duration_ms:
            raise InvalidTimecode("这个时间已经超出本视频时长了。换个靠前一点的时间，我再帮你看。")
        folder = root / "dialogue-answers" / source.sha256 / (run_id or uuid4().hex)
        if run_id is not None:
            from uuid import UUID
            if str(UUID(run_id)) != run_id:
                raise ValueError("无效的追踪标识")
            marker = root / "dialogue-live" / run_id
            marker.parent.mkdir(parents=True, exist_ok=True)
            with marker.open("x", encoding="ascii") as output:
                output.write(source.sha256)
        return {"version": current, "folder": folder}

    def ask(state):
        folder = state["folder"]
        anchor = latest_question or question
        full_question = question
        if anchor_seconds is not None and anchor_seconds*1000 not in explicit_time(anchor):
            mins, secs = divmod(anchor_seconds, 60)
            anchor = f"{mins:02d}:{secs:02d} {anchor}"
            full_question = f"{mins:02d}:{secs:02d} {question}"
        provider = Provider(folder/"requests.jsonl")
        try:
            store = PgStore(source.sha256, dsn, state["version"]["version_key"])
            relations, relation_source = None, None
            if not comparison_model:
                if state["version"]["relation_graph"]:
                    try:
                        relations = pg_relations(dsn, store.key)
                    except (psycopg.Error, KeyError, TypeError, ValueError):
                        logger.warning("Published relation graph is unavailable for film %s", source.sha256[:12], exc_info=True)
                if relations is None:
                    relations = published_relations(legacy_relation_path(root), source.sha256, store.key)
                    if relations is not None:
                        relation_source = "sqlite_snapshot"
                else:
                    relation_source = "postgresql"
            result = run(folder/"local.sqlite3", local_path, full_question, comparison_model or PLAYBACK_FINAL_MODEL, folder, provider,
                         gate_model=comparison_model or PLAYBACK_GATE_MODEL, intent_model=LITE, review_model=LITE,
                         separate_judgment=comparison_model is None,
                         pg_store=store, latest_question=latest_question, anchor_question=anchor, relations=relations)
            return {"result": {**result, "relation_source": relation_source}}
        finally:
            provider.close()

    def link_to_player(state):
        result, version = state["result"], state["version"]
        ranges = phrase_ranges(result["answer"], result.get("links", []), result.get("citation_ranges", []))
        citations = cards(dsn, version["version_key"], media_id, ranges, video_path=source.path)
        answer = bind_phrases(result["answer"], result.get("links", []), citations)
        result = {**result, "answer": answer, "citations": citations, "evidence_version": version["evidence_version"]}
        save(state["folder"]/"viewer-result.json", result)
        return {"result": result}

    graph = StateGraph(PlaybackState)
    graph.add_sequence([("pin_version", pin_version), ("ask", ask), ("link_to_player", link_to_player)])
    graph.add_edge(START, "pin_version")
    graph.add_edge("link_to_player", END)
    return graph.compile(name="playback_chat").invoke({})["result"]


def catalog_material(request):
    """Reuse the published scenes when the catalog builds its own search and recommendation projection."""
    from ..story_media import story_source
    path=story_source(request.local_path,request.video_url,indexed_only=True)
    source=_source(path,request.title)
    dsn,_=_database_settings(_story_root(),start_local=False)
    try:
        with psycopg.connect(dsn) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            version=conn.execute("SELECT version_key FROM story_dialogue.film_version WHERE source_sha256=%s AND evidence_sha256=%s",
                                 (source.sha256,request.evidence_version)).fetchone()
            if not version:
                raise IndexNotReady(INDEX_NOT_READY)
            rows=conn.execute("""SELECT kind,start_ms,end_ms,body,asset_path FROM story_dialogue.film_evidence
                                WHERE version_key=%s AND kind IN ('scene','frame','asr') ORDER BY start_ms,id""",
                              (version[0],)).fetchall()
    except (psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName) as exc:
        raise IndexNotReady(INDEX_NOT_READY) from exc
    segments=[]
    frames=[]
    for kind,start,end,body,asset in rows:
        if kind=="frame":
            frames.append((start,asset))
        elif kind=="scene":
            segments.append(dict(index=len(segments),start_seconds=start/1000,end_seconds=end/1000,
                                 title=body[:30],description=body,on_screen_text="",speech="",keywords=[]))
    return source,segments,frames
