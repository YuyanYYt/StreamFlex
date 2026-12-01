"""Application services shared by the upload worker and authenticated playback chat."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import io
import os
from uuid import uuid4

from PIL import Image
import psycopg

from ..causal import INDEX_NOT_READY, IndexNotReady, _database_settings, _source, _story_root
from .fast import run
from .ingest import build, FINAL_MODEL, LITE
from .provider import EMBED_MODEL, Provider
from .presentation import bind_phrases, clean_prose
from .route import explicit_time, save
from .store import PgStore, publish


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
        return {"source_sha256": sha, "evidence_version": row[0], "version_key":row[2]}
    return None


def index_film(title, local_path, progress, *, force=False):
    root = _story_root()
    source = _source(local_path, title)
    dsn,_ = _database_settings(root, start_local=True)
    sha = source.sha256
    with film_lock(dsn,"build:"+sha):
        current = manifest(dsn,sha)
        if current and not force:
            return {key:current[key] for key in ("source_sha256","evidence_version")}
        engine = os.environ.get("STORY_ASR_ENGINE","seed").strip().lower()
        if engine not in {"seed","whisper"}:
            raise ValueError("无效的语音识别引擎")
        folder = root/"dialogue-v2"/sha/engine
        if current:
            folder = folder/"rebuild"/current["evidence_version"]
        provider = Provider(folder/"build-requests.jsonl")
        try:
            path,checked = build(root,folder,source,provider,progress)
            if _source(local_path,title).sha256 != sha:
                raise ValueError("建库期间原片发生变化")
            progress("STORY_PUBLISH",97,"逐条校验向量并发布证据版本")
            with film_lock(dsn,"publish:"+sha):
                receipt=publish(path,checked,dsn)
            save(folder/"publication.json",receipt)
            return {"source_sha256":sha,"evidence_version":checked["index_sha256"]}
        finally:
            provider.close()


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
    thumbnails = []
    with psycopg.connect(dsn) as conn, ThreadPoolExecutor(max_workers=4) as pool:
        for item in ranges:
            start,end=item["start_ms"],item["end_ms"]
            if start>=end:
                continue
            if (start,end) in spans:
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
            if title.startswith("剧情对白 "):
                line=conn.execute("""SELECT body FROM story_dialogue.film_evidence WHERE version_key=%s
                          AND kind='subtitle' AND start_ms>=%s AND start_ms<%s ORDER BY length(body) DESC LIMIT 1""",
                          (key,start,end)).fetchone()
                title=line[0][:22] if line else "查看原片对白"
            cards.append(dict(id=f"C{len(cards)+1}",film=media_id,start_ms=start,end_ms=end,
                              title=(clean_prose(title) or "查看片段")[:64].replace("[","［").replace("]","］"),
                              thumbnail=None,refs=[item.get("ref","")]))
            spans[start,end]=cards[-1]
        for card_index, thumbnail in thumbnails:
            cards[card_index]["thumbnail"] = thumbnail.result()
    return cards


class InvalidTimecode(ValueError):
    pass


def answer_film(media_id, title, local_path, question, *, anchor_seconds=None, latest_question=None):
    root=_story_root()
    source=_source(local_path,title)
    dsn,_=_database_settings(root,start_local=False)
    current=manifest(dsn,source.sha256)
    if not current:
        raise IndexNotReady(INDEX_NOT_READY)
    if anchor_seconds is not None and anchor_seconds*1000>=source.duration_ms:
        raise InvalidTimecode("这个时间已经超出本视频时长了。换个靠前一点的时间，我再帮你看。")
    anchor_question=latest_question or question
    folder=root/"dialogue-answers"/source.sha256/uuid4().hex
    provider=Provider(folder/"requests.jsonl")
    try:
        if anchor_seconds is not None and anchor_seconds*1000 not in explicit_time(anchor_question):
            mins,secs=divmod(anchor_seconds,60)
            anchor_question=f"{mins:02d}:{secs:02d} {anchor_question}"
            question=f"{mins:02d}:{secs:02d} {question}"
        result=run(folder/"local.sqlite3",local_path,question,FINAL_MODEL,folder,provider,
                   gate_model=LITE,pg_store=PgStore(source.sha256,dsn,current["version_key"]),latest_question=latest_question, anchor_question=anchor_question)
        result["citations"]=cards(dsn,current["version_key"],media_id,result.get("citation_ranges",[]))
        answer=bind_phrases(result["answer"],result.get("links",[]),result["citations"])
        result.update(answer=answer, evidence_version=current["evidence_version"])
        save(folder/"viewer-result.json",result)
        return result
    finally:
        provider.close()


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
