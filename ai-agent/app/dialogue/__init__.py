"""Application services shared by the upload worker and authenticated playback chat."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import io
from pathlib import Path
import os
from uuid import uuid4
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from PIL import Image
import psycopg

from ..causal import INDEX_NOT_READY, IndexNotReady, _database_settings, _source, _story_root
from .fast import run
from .ingest import build, LITE
from .provider import EMBED_MODEL, PLAYBACK_FINAL_MODEL, PLAYBACK_GATE_MODEL, TEXT_COMPARISONS, Provider
from .presentation import bind_phrases, clean_prose, dialogue_phrase_span, phrase_ranges
from .route import explicit_time, save
from .schema import ALL_EVIDENCE, FRAME_ONLY
from .store import PgStore, publish, reuse_frame_index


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
        return {"source_sha256": sha, "evidence_version": row[0], "version_key": row[2],
                "embedding_scope": row[1].get("embedding_scope", ALL_EVIDENCE)}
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
        progress("STORY_PUBLISH", 97, "逐条校验向量并发布证据版本")
        with film_lock(dsn, "publish:"+sha):
            receipt = publish(Path(state["database"]), state["checked"], dsn)
        save(Path(state["folder"])/"publication.json", receipt)
        return {"receipt": {"source_sha256": sha, "evidence_version": state["checked"]["index_sha256"]}}

    def reuse_version(state):
        if _source(local_path, title).sha256 != sha:
            raise ValueError("建库期间原片发生变化")
        progress("STORY_PUBLISH", 97, "复用已入库的原画帧向量与全部原始证据")
        with film_lock(dsn, "publish:" + sha):
            version = reuse_frame_index(source, state["current"], dsn)
        return {"receipt": {"source_sha256": sha, "evidence_version": version}}

    def choose_version(state):
        current = state["current"]
        if force or not current:
            return "build_candidate"
        return END if current["embedding_scope"] == FRAME_ONLY else "reuse_version"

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


def _thumbnail(path):
    try:
        with Image.open(path) as image:
            image.thumbnail((320, 180))
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, "JPEG", quality=70)
            return "data:image/jpeg;base64," + b64encode(buffer.getvalue()).decode("ascii")
    except OSError:
        return None


def cards(dsn, key, media_id, ranges):
    cards = []
    spans = {}
    dialogue_rows = {}
    thumbnails = []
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
            record=None
            if len(cards)<4:
                record=conn.execute("""SELECT asset_path FROM story_dialogue.film_evidence
                       WHERE version_key=%s AND kind='frame' ORDER BY abs(start_ms::bigint-%s) LIMIT 1""",
                       (key,(start+end)//2)).fetchone()
            if record:
                thumbnails.append((len(cards), pool.submit(_thumbnail, record[0])))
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


def answer_film(media_id, title, local_path, question, *, anchor_seconds=None, latest_question=None, comparison_model=None):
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
        return {"version": current, "folder": root/"dialogue-answers"/source.sha256/uuid4().hex}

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
            result = run(folder/"local.sqlite3", local_path, full_question, comparison_model or PLAYBACK_FINAL_MODEL, folder, provider,
                         gate_model=comparison_model or PLAYBACK_GATE_MODEL, intent_model=LITE, review_model=LITE,
                         separate_judgment=comparison_model is None,
                         pg_store=PgStore(source.sha256, dsn, state["version"]["version_key"]),
                         latest_question=latest_question, anchor_question=anchor)
            return {"result": result}
        finally:
            provider.close()

    def link_to_player(state):
        result, version = state["result"], state["version"]
        ranges = phrase_ranges(result["answer"], result.get("links", []), result.get("citation_ranges", []))
        citations = cards(dsn, version["version_key"], media_id, ranges)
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
    with psycopg.connect(dsn) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        version=conn.execute("SELECT version_key FROM story_dialogue.film_version WHERE source_sha256=%s AND evidence_sha256=%s",
                             (source.sha256,request.evidence_version)).fetchone()
        if not version:
            raise IndexNotReady(INDEX_NOT_READY)
        rows=conn.execute("""SELECT kind,start_ms,end_ms,body,asset_path FROM story_dialogue.film_evidence
                            WHERE version_key=%s AND kind IN ('scene','frame','asr') ORDER BY start_ms,id""",
                          (version[0],)).fetchall()
    segments=[]
    frames=[]
    for kind,start,end,body,asset in rows:
        if kind=="frame":
            frames.append((start,asset))
        elif kind=="scene":
            segments.append(dict(index=len(segments),start_seconds=start/1000,end_seconds=end/1000,
                                 title=body[:30],description=body,on_screen_text="",speech="",keywords=[]))
    return source,segments,frames
