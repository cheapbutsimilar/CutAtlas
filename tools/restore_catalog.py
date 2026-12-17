"""Opt-in import of the repository's catalog snapshot into a fresh installation."""

import json
import math
import sqlite3
from pathlib import Path

from classifier.engine import validate_patch
from collector.indexer import engine_for, save
from cutatlas.config import BASE, ROOT, VIDEO_ID, Paths, Registry
from cutatlas.db import db, export

EMPTY_ONLY = "설치 직후의 빈 보관함에서만 색인을 불러올 수 있습니다. 기존 자료를 유지합니다."


def restore(paths: Paths, snapshot: Path) -> int:
    if not paths.db.is_file():
        raise ValueError("setup.ps1로 먼저 설치하세요.")
    live = paths.home / "catalog.json"
    if snapshot.resolve() == live.resolve():
        raise ValueError("저장소 최상단의 catalog.json을 사용하세요.")
    registry = Registry(paths.registry)
    engine = engine_for(paths, registry)
    with db(paths, write=True) as cx:
        for table in (
            "videos",
            "observations",
            "jobs",
            "scans",
            "roster",
            "wiki",
            "settings",
            "suggestions",
        ):
            if cx.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                raise ValueError(EMPTY_ONLY)
        if live.exists() and json.loads(live.read_bytes()) != []:
            raise ValueError(EMPTY_ONLY)
        rows = json.loads(snapshot.read_bytes())
        if not isinstance(rows, list) or not rows:
            raise ValueError("비어 있거나 올바르지 않은 색인입니다.")
        seen = set()
        for number, row in enumerate(rows, 1):
            try:
                src = registry.sources[row["source_id"]]
                vid = row["youtube_id"]
                duration = row["duration_sec"]
                if (
                    not VIDEO_ID.fullmatch(vid)
                    or vid in seen
                    or row["url"] != f"{BASE}/watch?v={vid}"
                    or (src.game, src.channel_id, src.tier, src.locale, src.name)
                    != (
                        row["game"],
                        row["channel_id"],
                        row["source_tier"],
                        row["locale"],
                        row["channel"],
                    )
                    or not row["title"].strip()
                    or (duration is not None and (not math.isfinite(duration) or duration <= 0))
                ):
                    raise ValueError("영상 ID, 출처, 제목 또는 재생 시간을 확인하세요.")
                validate_patch(
                    {k: row[k] for k in ("tags", "characters", "category", "sub_type", "version")},
                    allow_add=False,
                )
                seen.add(vid)
                # A snapshot retains one selected source per video, not the original crawl history.
                cx.execute(
                    """INSERT INTO observations
                    (source_id,game,youtube_id,title,playlist,release_date,duration_sec,seen_at,
                     channel_id,source_tier,decision)
                    VALUES(:source_id,:game,:youtube_id,:title,:playlist,:release_date,:duration_sec,
                           :added_at,:channel_id,:source_tier,'accepted')""",
                    {**row, "playlist": src.playlist_name},
                )
                # The normal metadata writer builds search and facets and skips all local media fields.
                save(cx, row, engine)
                cx.execute("UPDATE videos SET added_at=? WHERE youtube_id=?", (row["added_at"], vid))
            except (KeyError, TypeError, ValueError, AttributeError, sqlite3.IntegrityError) as exc:
                raise ValueError(f"색인 {number}번째 항목 오류 · {exc}") from exc
    return export(paths)


if __name__ == "__main__":
    try:
        count = restore(Paths(), ROOT / "catalog.json")
    except (OSError, ValueError, sqlite3.Error) as exc:
        raise SystemExit(str(exc)) from exc
    print(f"영상 {count:,}건의 검색 색인을 불러왔습니다.")
