"""Import a sealed, compatible SQLite snapshot for identical media into the local story service."""
import argparse
from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.causal import _database_settings, _source, _story_root
from app.dialogue import film_lock
from app.dialogue.ingest import seal
from app.dialogue.provider import EMBED_MODEL
from app.dialogue.route import save
from app.dialogue.schema import ALL_EVIDENCE
from app.dialogue.store import publish


def install(original, snapshot):
    source = _source(original, original.stem)
    root = _story_root()
    dsn,_ = _database_settings(root,start_local=True)
    directory = root / "dialogue-imports" / source.sha256 / uuid4().hex
    directory.mkdir(parents=True,mode=0o700)
    destination = directory / "evidence.sqlite3"
    def retain(path):
        checksum = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda:f.read(1<<20),b""):
                checksum.update(block)
        target = directory / "assets" / (checksum.hexdigest()+path.suffix.lower())
        target.parent.mkdir(exist_ok=True)
        if not target.exists():
            shutil.copyfile(path,target)
        return str(target)
    with film_lock(dsn,"build:"+source.sha256):
        with closing(sqlite3.connect(snapshot.resolve().as_uri()+"?mode=ro",uri=True)) as old, closing(sqlite3.connect(destination)) as db:
            old.backup(db)
            meta=dict(db.execute("SELECT key,value FROM meta"))
            if (meta.get("ready")!="1" or meta.get("source_sha256")!=source.sha256 or
                int(meta["duration_ms"])!=source.duration_ms or meta.get("embedding_model")!=EMBED_MODEL):
                raise ValueError("快照与当前原片或向量空间不符")
            with db:
                for path, in list(db.execute("SELECT DISTINCT asset_path FROM evidence WHERE asset_path<>''")):
                    db.execute("UPDATE evidence SET asset_path=? WHERE asset_path=?",(retain(Path(path)),path))
                for key,value in (("source_path",str(source.path)),("has_audio",str(int(source.has_audio)))):
                    db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)",(key,value))
                if meta.get("audio_path"):
                    db.execute("UPDATE meta SET value=? WHERE key='audio_path'",(retain(Path(meta["audio_path"])),))
            verified=seal(db,source,imported=True,embedding_scope=meta.get("embedding_scope", ALL_EVIDENCE))
        with film_lock(dsn,"publish:"+source.sha256):
            report=publish(destination,verified,dsn)
        save(directory/"publication.json",report)
        print(directory,report,flush=True)


if __name__=="__main__":
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("snapshot",type=Path)
    opts=parser.parse_args()
    install(opts.original,opts.snapshot)
