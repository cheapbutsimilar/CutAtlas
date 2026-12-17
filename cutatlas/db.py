"""SQLite is the source of truth. JSON is an atomically replaced, rebuildable snapshot."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from filelock import FileLock

from classifier.engine import normalize
from cutatlas.config import Paths, Registry


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def encode(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def db(paths: Paths, *, write=False) -> Iterator[sqlite3.Connection]:
    cx = sqlite3.connect(paths.db, timeout=30)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA foreign_keys = ON")
    try:
        cx.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield cx
        cx.commit()
    except BaseException:
        cx.rollback()
        raise
    finally:
        cx.close()


def init(paths: Paths) -> None:
    paths.home.mkdir(exist_ok=True, parents=True)
    with db(paths) as cx:
        version = cx.execute("PRAGMA user_version").fetchone()[0]
        if version > 4:
            raise ValueError("더 새로운 버전의 보관함입니다. CutAtlas를 업데이트하세요.")
        cx.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        cx.execute("BEGIN IMMEDIATE")
        observed = {r["name"] for r in cx.execute("PRAGMA table_info(observations)")}
        if "channel_id" not in observed:
            # Old libraries keyed observations by source alone. Prefer the stored owner if present.
            cx.execute("ALTER TABLE observations ADD COLUMN channel_id TEXT")
            cx.execute("ALTER TABLE observations ADD COLUMN source_tier TEXT")
            cx.execute("""UPDATE observations AS o SET (channel_id,source_tier)=
                (SELECT v.channel_id,v.source_tier FROM videos v WHERE v.youtube_id=o.youtube_id
                  AND v.source_id=o.source_id)""")
            cx.executemany(
                """UPDATE observations SET channel_id=?,source_tier=?
                              WHERE source_id=? AND channel_id IS NULL""",
                ((s.channel_id, s.tier, s.id) for s in Registry(paths.registry).sources.values()),
            )
        if (
            not has_search_index(cx)
            and cx.execute("SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]
        ):
            # Use external content so that the normalized multilingual text only lives in videos.
            cx.execute("""CREATE VIRTUAL TABLE video_search USING fts5(
                search,content='videos',content_rowid='rowid',tokenize='trigram case_sensitive 1')""")
            cx.execute("""CREATE TRIGGER search_insert AFTER INSERT ON videos BEGIN
                INSERT INTO video_search(rowid,search) VALUES(new.rowid,new.search);
                END""")
            cx.execute("""CREATE TRIGGER search_delete AFTER DELETE ON videos BEGIN
                INSERT INTO video_search(video_search,rowid,search) VALUES('delete',old.rowid,old.search);
                END""")
            cx.execute("""CREATE TRIGGER search_update AFTER UPDATE OF search ON videos
                WHEN new.search IS NOT old.search BEGIN
                INSERT INTO video_search(video_search,rowid,search) VALUES('delete',old.rowid,old.search);
                INSERT INTO video_search(rowid,search) VALUES(new.rowid,new.search);
                END""")
            cx.execute("INSERT INTO video_search(video_search) VALUES('rebuild')")
        if version < 4:
            for row in cx.execute("SELECT DISTINCT youtube_id FROM bookmarks WHERE note<>''").fetchall():
                refresh_bookmark_search(cx, row[0])
            cx.execute("PRAGMA user_version=4")
    if not (paths.home / "catalog.json").exists():
        export(paths)


def has_search_index(cx: sqlite3.Connection) -> bool:
    return (
        cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='video_search'").fetchone()
        is not None
    )


def unpack(row: sqlite3.Row) -> dict:
    item = dict(row)
    for field in ["tags", "characters"]:
        item[field] = json.loads(item[field])
    item.pop("search", None)
    item.pop("active", None)
    return item


def get_video(cx: sqlite3.Connection, video_id: str) -> dict:
    row = cx.execute("SELECT * FROM videos WHERE youtube_id=? AND active=1", (video_id,)).fetchone()
    if not row:
        raise LookupError("영상을 찾을 수 없습니다.")
    return unpack(row)


def set_facets(cx: sqlite3.Connection, video_id: str, data: dict):
    cx.execute("DELETE FROM facets WHERE youtube_id=?", (video_id,))
    cx.executemany(
        "INSERT OR IGNORE INTO facets VALUES(?,?,?)",
        ((video_id, k, name) for k in ("tags", "characters") for name in data[k]),
    )


def bookmark_terms(cx: sqlite3.Connection, video_id: str) -> str:
    """Newlines separate local notes from the single-line normalized public search text."""
    notes = cx.execute(
        "SELECT note FROM bookmarks WHERE youtube_id=? AND note<>'' ORDER BY seconds", (video_id,)
    )
    return "".join("\n" + normalize(r[0]).casefold() for r in notes)


def refresh_bookmark_search(cx: sqlite3.Connection, video_id: str):
    text = cx.execute("SELECT search FROM videos WHERE youtube_id=?", (video_id,)).fetchone()[0]
    search = text.partition("\n")[0] + bookmark_terms(cx, video_id)
    if text != search:
        cx.execute("UPDATE videos SET search=? WHERE youtube_id=?", (search, video_id))


# Keep internal search terms (including private notes) out of the JSON. SQLite's default
# number formatting rounds fractional FPS, so format REAL values with Python's repr.
SNAPSHOT_SQL = """SELECT json_object(
    'youtube_id',youtube_id,'game',game,'title',title,'url',url,'category',category,'sub_type',sub_type,
    'source_tier',source_tier,'source_id',source_id,'channel_id',channel_id,'channel',channel,'locale',locale,
    'version',version,'characters',json(characters),'tags',json(tags),'release_date',release_date,
    'duration_sec',json(jsonfloat(duration_sec)),'method',method,'added_at',added_at,
    'downloaded_path',downloaded_path,'downloaded_at',downloaded_at,'width',width,'height',height,
    'fps',json(jsonfloat(fps)),'shot_path',shot_path,'shot_count',shot_count)
    FROM videos WHERE active ORDER BY youtube_id"""


def export(paths: Paths) -> int:
    target = paths.home / "catalog.json"
    count = 0
    # Acquire before opening a read transaction to avoid publishing an older concurrent export last.
    with FileLock(str(target) + ".lock", timeout=90):
        fd, tmp = tempfile.mkstemp(dir=paths.home, prefix=".catalog-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fp, db(paths) as cx:
                cx.create_function(
                    "jsonfloat", 1, lambda v: repr(v) if v is not None else None, deterministic=True
                )
                fp.write("[\n")
                for row in cx.execute(SNAPSHOT_SQL):
                    if count:
                        fp.write(",\n")
                    fp.write(row[0])
                    count += 1
                fp.write("\n]\n")
            os.replace(tmp, target)
        finally:
            Path(tmp).unlink(missing_ok=True)
    return count


def reconcile(paths: Paths) -> int:
    """Forget stale paths while preserving the record and any existing notes or exported clips."""
    changed = 0
    with db(paths, write=True) as cx:
        for item in cx.execute(
            "SELECT youtube_id,downloaded_path,shot_path FROM videos WHERE downloaded_path IS NOT NULL"
        ):
            if not paths.resolve(item["downloaded_path"]).is_file():
                cx.execute(
                    """UPDATE videos SET downloaded_path=NULL,downloaded_at=NULL,
                              shot_path=NULL,shot_count=0 WHERE youtube_id=?""",
                    (item["youtube_id"],),
                )
                changed += 1
            elif item["shot_path"] and not (paths.resolve(item["shot_path"]) / "shots.json").is_file():
                cx.execute(
                    "UPDATE videos SET shot_path=NULL,shot_count=0 WHERE youtube_id=?",
                    (item["youtube_id"],),
                )
                changed += 1
    if changed:
        export(paths)
    return changed
