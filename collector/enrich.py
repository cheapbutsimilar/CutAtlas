"""Optional low-rate, resumable public metadata backfill. Never guesses dates from relative labels."""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime

import requests

from cutatlas.config import BASE, VIDEO_ID, Paths
from cutatlas.db import db, export


def watch_data(html: str, vid: str, channel_id: str) -> dict | None:
    marker = '"videoDetails":'
    if marker not in html:
        return None
    details, _ = json.JSONDecoder().raw_decode(html.split(marker, 1)[1].lstrip())
    if details.get("videoId") != vid or details.get("channelId") != channel_id:
        return None
    m = re.search(r'<meta itemprop="datePublished"\s+content="([^"]+)"', html)
    if not m:
        return None
    when = datetime.fromisoformat(m[1])
    date = when.astimezone(UTC).date() if when.tzinfo else when.date()
    return {
        "release_date": date.isoformat(),
        "duration_sec": int(details.get("lengthSeconds", "0")) or None,
    }


def enrich(paths: Paths, ids: list[str], delay: float = 2.0, on_progress=None) -> dict:
    """Save each successful lookup immediately. Stop on service limits or consecutive missing metadata."""
    saved = misses = consecutive = 0
    stopped = None
    last_failure = None
    try:
        with requests.Session() as client:
            for i, vid in enumerate(ids):
                if not VIDEO_ID.fullmatch(vid):
                    raise ValueError("YouTube ID 오류")
                with db(paths) as cx:
                    row = cx.execute(
                        """SELECT channel_id FROM videos WHERE youtube_id=? AND active=1
                        AND (release_date IS NULL OR duration_sec IS NULL)""",
                        (vid,),
                    ).fetchone()
                if not row:
                    continue
                if saved + misses:
                    time.sleep(max(1.0, delay))
                try:
                    with client.get(
                        BASE + "/watch", params={"v": vid}, timeout=(8, 22), stream=True
                    ) as res:
                        if res.status_code in (401, 403, 429):
                            stopped = f"HTTP {res.status_code}"
                            break
                        res.raise_for_status()
                        buf = bytearray()
                        data = None
                        for chunk in res.iter_content(65536):
                            buf.extend(chunk)
                            if len(buf) > 2500000:
                                break
                            if b'"videoDetails":' in buf and b'"datePublished"' in buf:
                                try:
                                    data = watch_data(buf.decode("utf8", "replace"), vid, row[0])
                                except json.JSONDecodeError:
                                    continue
                                break
                        if not data:
                            last_failure = f"{vid} · 영상 소유자 또는 게시일 미확인"
                except (requests.RequestException, ValueError) as exc:
                    last_failure = f"{vid} · {type(exc).__name__}"
                    data = None
                if data:
                    with db(paths, write=True) as cx:
                        for table in ("observations", "videos"):
                            cx.execute(
                                f"""UPDATE {table} SET release_date=coalesce(release_date,?),
                                    duration_sec=coalesce(duration_sec,?) WHERE youtube_id=?""",
                                (data["release_date"], data["duration_sec"], vid),
                            )
                    saved += 1
                    consecutive = 0
                    if saved % 100 == 0:
                        export(paths)
                else:
                    misses += 1
                    consecutive += 1
                if on_progress:
                    on_progress(i + 1, len(ids), saved, misses)
                if consecutive >= 4:
                    stopped = f"연속 4회 조회 실패 · {last_failure}"
                    break
    finally:
        export(paths)
    return {"updated": saved, "misses": misses, "stopped": stopped}
