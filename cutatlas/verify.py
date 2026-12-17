"""Offline consistency check for a quiescent library. Never repairs or redownloads anything."""

from __future__ import annotations

import json
import math
from itertools import zip_longest

from filelock import FileLock
from PIL import Image

from archiver.media import probe
from classifier.taxonomy import SUBTYPES
from cutatlas.config import VIDEO_ID, Paths, Registry
from cutatlas.db import db, unpack


def _snapshot(path):
    # The atomic exporter writes exactly one object per line, sorted by ID.
    # Streaming avoids loading a large archive into a second in-memory list.
    with path.open(encoding="utf-8") as f:
        if f.readline().strip() != "[":
            raise ValueError("catalog.json의 시작 형식 오류")
        comma = None
        for line in f:
            raw = line.strip()
            if raw == "]":
                if comma or f.read().strip():
                    raise ValueError("catalog.json의 마지막 항목 확인 필요")
                return
            if not raw:
                continue
            if comma is False:
                raise ValueError("catalog.json에서 구분자가 빠졌습니다.")
            comma = raw.endswith(",")
            yield json.loads(raw.removesuffix(","))
    raise ValueError("catalog.json의 끝 형식 오류")


def _image(path):
    with Image.open(path) as im:
        if im.format != "JPEG" or im.width < 1 or im.height < 1:
            raise ValueError(f"JPEG 형식 오류 · {path.name}")
        im.verify()


def _media(paths: Paths, item: dict):
    path = paths.resolve(item["downloaded_path"])
    meta = probe(path)
    if abs(meta["duration_sec"] - item["duration_sec"]) > 0.05:
        raise ValueError("원본 재생 시간 불일치")
    if not item["shot_path"]:
        if item["shot_count"]:
            raise ValueError("샷 경로 없음")
        return 0
    root = paths.resolve(item["shot_path"])
    manifest = json.loads((root / "shots.json").read_text(encoding="utf-8"))
    frames = manifest["shots"]
    if (
        not frames
        or len(frames) != item["shot_count"]
        or manifest["youtube_id"] != item["youtube_id"]
        or len(manifest["sheets"]) != math.ceil(len(frames) / 25)
    ):
        raise ValueError("샷 개수, 영상 ID 또는 시트 수 불일치")
    last = 0.0
    for n, shot in enumerate(frames, 1):
        if shot["index"] != n or (n > 1 and not math.isclose(shot["time_sec"], last, abs_tol=1e-5)):
            raise ValueError("샷 인덱스 또는 경계 오류")
        last = shot["end_sec"]
        if not 0 <= shot["time_sec"] < last or shot["file"] != f"shot-{n:06d}.jpg":
            raise ValueError("잘못된 샷 시간 또는 파일명")
        _image(paths.resolve(item["shot_path"] + "/" + shot["file"]))
    if abs(last - meta["duration_sec"]) > 0.05:
        raise ValueError("마지막 샷 시간 오류")
    for n, sheet in enumerate(manifest["sheets"], 1):
        if sheet != f"contact-{n:03d}.jpg":
            raise ValueError("콘택트 시트 파일명 오류")
        _image(paths.resolve(item["shot_path"] + "/" + sheet))
    return len(frames)


def verify(paths: Paths, reg: Registry, *, media=False, images=False):
    target = paths.home / "catalog.json"
    if not paths.db.is_file() or not target.is_file():
        raise ValueError("archive.db와 catalog.json을 모두 포함하는 보관함을 지정하세요.")
    report = {
        "videos": 0,
        "undated": 0,
        "no_duration": 0,
        "local": 0,
        "shots_checked": 0,
        "clips_checked": 0,
        "posters_checked": 0,
        "errors": 0,
        "examples": [],
    }

    def error(msg):
        report["errors"] += 1
        if len(report["examples"]) < 12:
            report["examples"].append(msg)

    with FileLock(str(target) + ".lock", timeout=90), db(paths) as cx:
        if [r[0] for r in cx.execute("PRAGMA quick_check")] != ["ok"]:
            error("SQLite quick_check 실패")
        if cx.execute("PRAGMA foreign_key_check").fetchone():
            error("SQLite 외래 키 오류")
        rows = cx.execute("SELECT * FROM videos WHERE active ORDER BY youtube_id")
        for row, snapshot in zip_longest(rows, _snapshot(target)):
            if not row:
                error("catalog.json에 추가 항목이 있습니다.")
                continue
            item = unpack(row)
            vid = item["youtube_id"]
            report["videos"] += 1
            report["undated"] += int(not item["release_date"])
            report["no_duration"] += int(not item["duration_sec"])
            report["local"] += int(bool(item["downloaded_path"]))
            if snapshot != item:
                error(f"{vid} · DB와 스냅샷 불일치")
            if not VIDEO_ID.fullmatch(vid) or item["sub_type"] not in SUBTYPES.get(item["category"], ()):
                error(f"{vid} · 영상 ID 또는 분류 오류")
            src = reg.sources.get(item["source_id"])
            if not src or (src.game, src.channel_id, src.tier) != (
                item["game"],
                item["channel_id"],
                item["source_tier"],
            ):
                error(f"{vid} · 등록 출처 불일치")
            if not cx.execute(
                """SELECT 1 FROM observations WHERE youtube_id=? AND source_id=?
                    AND decision='accepted' AND channel_id=? AND source_tier=?""",
                (vid, item["source_id"], item["channel_id"], item["source_tier"]),
            ).fetchone():
                error(f"{vid} · 수집 근거 없음")
            expected = {(k, v) for k in ("tags", "characters") for v in item[k]}
            saved = {
                tuple(r) for r in cx.execute("SELECT kind,value FROM facets WHERE youtube_id=?", (vid,))
            }
            if saved != expected:
                error(f"{vid} · 태그 또는 인물 색인 불일치")
            if media and item["downloaded_path"]:
                try:
                    report["shots_checked"] += _media(paths, item)
                except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
                    error(f"{vid} · {exc}")
            if images:
                try:
                    _image(paths.resolve(f"images/posters/{vid}.jpg"))
                    report["posters_checked"] += 1
                except (OSError, ValueError) as exc:
                    error(f"{vid} · {exc}")
        if media:
            for c in cx.execute("SELECT id,path,duration_sec FROM clips"):
                try:
                    meta = probe(paths.resolve(c["path"]))
                    if abs(meta["duration_sec"] - c["duration_sec"]) > 0.05:
                        raise ValueError("클립 길이 불일치")
                    report["clips_checked"] += 1
                except (OSError, RuntimeError, ValueError) as exc:
                    error(f"clip {c['id']} · {exc}")
    return report
