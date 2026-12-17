"""Build a metadata-only library in an empty temporary folder, never by editing a live copy."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from collector.indexer import reclassify
from cutatlas.config import Paths, Registry
from cutatlas.db import db, init
from cutatlas.verify import verify

# Only fields originally supplied by the public sources are allowed in a starter library.
# No wholesale copy of the source DB: even deleted private rows can persist on unused SQLite pages.
OBSERVATION_FIELDS = (
    "source_id",
    "game",
    "youtube_id",
    "title",
    "playlist",
    "release_date",
    "duration_sec",
    "seen_at",
    "channel_id",
    "source_tier",
)
WIKI_FIELDS = (
    "game",
    "youtube_id",
    "title",
    "release_date",
    "duration_sec",
    "version",
    "characters",
    "reference",
)
ROSTER_FIELDS = ("game", "name", "reference")


def starter(source: Paths, folder: Path, registry_path: Path) -> Paths:
    if not source.db.is_file():
        raise FileNotFoundError("시작용 색인을 만들 기존 archive.db가 없습니다.")
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("새로 만든 빈 임시 폴더를 지정하세요.")
    target = Paths(home=folder.resolve(), registry=registry_path, rules=folder / "overrides.json")
    registry = Registry(registry_path)
    allowed_wikis = {
        (game, w["url"] + ("#" + w["page"] if w.get("page") else ""))
        for game, meta in registry.games.items()
        for w in meta.get("wiki", [])
    }
    init(target)
    with db(source) as src, db(target, write=True) as dest:
        names = ",".join(OBSERVATION_FIELDS)
        columns = ",".join("o." + col for col in OBSERVATION_FIELDS)
        rows = src.execute(f"""SELECT {columns} FROM observations o JOIN videos v ON v.youtube_id=o.youtube_id
                WHERE o.decision='accepted' AND v.active=1 ORDER BY o.source_id,o.youtube_id""")

        def trusted(row):
            s = registry.sources.get(row["source_id"])
            return s and (s.channel_id, s.tier, s.game) == (
                row["channel_id"],
                row["source_tier"],
                row["game"],
            )

        dest.executemany(
            f"INSERT INTO observations({names}) VALUES({','.join('?' for _ in OBSERVATION_FIELDS)})",
            (tuple(row) for row in rows if trusted(row)),
        )
        for table, fields in (("wiki", WIKI_FIELDS), ("roster", ROSTER_FIELDS)):
            names = ",".join(fields)
            rows = src.execute(f"SELECT {names} FROM {table}")
            dest.executemany(
                f"INSERT INTO {table}({names}) VALUES({','.join('?' for _ in fields)})",
                (tuple(row) for row in rows if (row["game"], row["reference"]) in allowed_wikis),
            )
    count = reclassify(target)
    if not count:
        raise ValueError("현재 레지스트리로 검증된 항목이 없습니다.")
    report = verify(target, registry)
    if report["errors"] or report["videos"] != count or report["local"]:
        raise ValueError(f"색인 무결성 오류 {report}")
    # Force a single portable database file. Normal startup enables WAL again.
    with closing(sqlite3.connect(target.db)) as cx:
        cx.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        if cx.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise RuntimeError("시작용 DB 저장 실패")
        cx.execute("VACUUM")
    return target
