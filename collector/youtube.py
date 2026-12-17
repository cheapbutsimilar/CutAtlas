"""YouTube flat-playlist acquisition. Do not trust playlist membership as proof of ownership."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from functools import lru_cache
from xml.etree import ElementTree

import requests

from cutatlas.config import BASE, VIDEO_ID, Source

RATE_LIMIT = re.compile(
    r"\bHTTP(?:\s+(?:Error|status))?[:\s]+429\b|\btoo many requests\b|\brate[- ]limit(?:ed| exceeded)\b",
    re.I,
)
LIMIT_NOTICE = (
    "HTTP 429 · 요청 제한으로 수집을 멈췄습니다. 서비스 안내에 따라 기다린 뒤 다시 시도하세요."
)


def rate_limited(message) -> bool:
    return bool(RATE_LIMIT.search(str(message)))


def dlp(browser: str | None = None) -> list[str]:
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--encoding",
        "utf-8",
        "--no-color",
        "--socket-timeout",
        "20",
        "--extractor-retries",
        "2",
    ]
    if shutil.which("node"):
        cmd += ["--js-runtimes", "node"]
    if browser:
        cmd += ["--cookies-from-browser", browser]
    return cmd


def last_error(message: str) -> str:
    # Don't persist signed stream URLs, browser cookie paths or long tool traces.
    if rate_limited(message):
        return LIMIT_NOTICE
    lines = [ln.strip() for ln in message.splitlines() if ln.strip()]
    line = next((ln for ln in reversed(lines) if "ERROR:" in ln), lines[-1] if lines else "yt-dlp 실패")
    return re.sub(r"https?://\S+", "[URL]", line)[:420]


def dump(args: list[str], browser=None, timeout=300) -> dict:
    proc = subprocess.run(
        dlp(browser) + ["--dump-single-json", *args],
        capture_output=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode:
        raise RuntimeError(last_error(proc.stderr))
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise RuntimeError("yt-dlp의 JSON 응답이 비어 있거나 잘못되었습니다.") from exc


def flat(source: Source, limit: int, start=1, browser=None) -> dict:
    if start < 1 or limit < 0:
        raise ValueError("시작 번호는 1 이상, 개수는 0 이상이어야 합니다.")
    args = ["--flat-playlist", "--playlist-start", str(start)]
    if limit:
        args += ["--playlist-end", str(start + limit - 1)]
    # The selected interface language matters for regional channels with translated titles.
    lang = {"KR": "ko", "JP": "ja", "EN": "en", "CN": "zh-TW"}.get(source.locale)
    if lang:
        args += ["--extractor-args", f"youtube:lang={lang}"]
    return dump([*args, "--", source.url], browser)


def iso_date(entry: dict) -> str | None:
    for key in ("release_date", "upload_date"):
        if raw := entry.get(key):
            try:
                return datetime.strptime(raw, "%Y%m%d").date().isoformat()
            except (ValueError, TypeError):
                pass
    if ts := entry.get("release_timestamp") or entry.get("timestamp"):
        return datetime.fromtimestamp(ts, UTC).date().isoformat()
    return None


@lru_cache(maxsize=128)
def feed_dates(channel_id: str, playlist_id: str = "") -> dict[str, str]:
    try:
        params = {"playlist_id": playlist_id} if playlist_id else {"channel_id": channel_id}
        r = requests.get(f"{BASE}/feeds/videos.xml", params=params, timeout=10)
        if r.status_code == 429:
            raise RuntimeError(LIMIT_NOTICE)
        r.raise_for_status()
        root = ElementTree.fromstring(r.content)
        return {
            e.findtext("{*}videoId"): e.findtext("{*}published")[:10]
            for e in root.findall("{*}entry")
            if e.findtext("{*}published")
        }
    except (requests.RequestException, ElementTree.ParseError):
        return {}


def records(source: Source, payload: dict, dates: dict | None = None) -> tuple[list[dict], int]:
    actual = payload.get("channel_id") or (payload.get("id") if not source.playlist_id else None)
    if actual != source.channel_id:
        raise ValueError(f"{source.id} 채널 소유자 불일치 ({actual}). games.yaml을 확인하세요.")
    if source.playlist_id and payload.get("id") != source.playlist_id:
        raise ValueError(f"{source.id} 재생목록 ID가 다릅니다.")
    items = []
    entries = payload.get("entries") or []
    for e in entries:
        if not e or not VIDEO_ID.fullmatch(e.get("id") or "") or not e.get("title"):
            continue
        if e.get("channel_id", None) not in (None, source.channel_id):
            continue
        if source.playlist_id and e.get("channel_id") != source.channel_id:
            continue
        if e.get("live_status") in ("is_upcoming", "is_live", "post_live") or e.get("availability") in (
            "private",
            "subscriber_only",
            "premium_only",
            "needs_auth",
        ):
            continue
        title = e["title"].strip()
        if title.lower() in ("[private video]", "[deleted video]"):
            continue
        items.append(
            {
                "youtube_id": e["id"],
                "title": title,
                "duration_sec": e.get("duration") or None,
                "release_date": iso_date(e) or (dates or {}).get(e["id"]),
                "playlist": source.playlist_name
                or (payload.get("title", "") if source.playlist_id else ""),
            }
        )
    return items, len(entries) - len(items)


def detail(video_id: str, channel_id: str, browser=None) -> dict:
    if not VIDEO_ID.fullmatch(video_id):
        raise ValueError("YouTube ID 오류")
    e = dump(["--skip-download", "--no-playlist", "--", f"{BASE}/watch?v={video_id}"], browser, 120)
    if e.get("id") != video_id or e.get("channel_id") != channel_id:
        raise ValueError("영상 원본 채널을 확인할 수 없습니다.")
    return {"release_date": iso_date(e), "duration_sec": e.get("duration")}
