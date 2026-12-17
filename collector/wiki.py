"""Table ingestion via public MediaWiki APIs or HTML. IDs enrich only trusted YouTube records."""

from __future__ import annotations

import re
import time
from datetime import datetime
from itertools import batched
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

from classifier.engine import distinct, normalize
from cutatlas.config import VIDEO_ID, Paths
from cutatlas.db import db, encode

UA = {"User-Agent": "CutAtlas/1.0 (local reference catalog; MediaWiki table reader)"}


def request(url, **params):
    response = requests.get(url, headers=UA, params=params, timeout=(6, 35))
    response.raise_for_status()
    return response


def page_html(config: dict) -> str:
    if config.get("page"):
        res = request(
            config["url"], action="parse", page=config["page"], prop="text", format="json"
        ).json()
        if not res.get("parse"):
            raise ValueError(f"위키 페이지를 읽을 수 없습니다. {config['page']}")
        return res["parse"]["text"]["*"]
    return request(config["url"]).text


def table_rows(html: str, index: int) -> list[dict]:
    tables = BeautifulSoup(html, "html.parser").find_all("table")
    if not 0 <= index < len(tables):
        raise ValueError(f"위키 표 {index}을(를) 찾을 수 없습니다.")
    table = tables[index]
    rows = []
    headers = []
    carry = {}
    for row in table.find_all("tr"):
        if row.find_parent("table") is not table:
            continue
        cells = row.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        if not headers:
            headers = [normalize(c.get_text(" ", strip=True)).casefold() for c in cells]
            continue
        data = {i: c for i, (n, c) in carry.items()}
        carry = {i: (n - 1, c) for i, (n, c) in carry.items() if n > 1}
        col = 0
        for cell in cells:
            while col in data:
                col += 1
            span = min(100, int(cell.get("rowspan", "1")))
            if span > 1:
                carry[col] = (span - 1, cell)
            data[col] = cell
            col += min(100, int(cell.get("colspan", "1")))
        rows.append({headers[i]: cell for i, cell in data.items() if i < len(headers)})
    return rows


def roster_rows(rows: list[dict], column: str) -> list[str]:
    names = []
    for row in rows:
        cell = row.get(column.casefold())
        if not cell:
            continue
        label = normalize(cell.get_text(" ", strip=True))
        label = re.sub(r"\s*\[.*?]\s*", "", label).strip()
        if 1 < len(label) <= 55 and label.casefold() not in (column.casefold(), "none", "unknown"):
            names.append(label)
    return distinct(names)


def metadata(api: str, keys: list[str]) -> dict:
    found = {}
    for i, batch in enumerate(batched(dict.fromkeys(keys), 20)):
        if i:
            time.sleep(0.6)
        titles = "|".join("File:" + k for k in batch)
        data = request(
            api, action="query", titles=titles, prop="imageinfo", iiprop="metadata", format="json"
        ).json()
        for page in data.get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            values = {v["name"]: v.get("value") for v in info.get("metadata", [])}
            if VIDEO_ID.fullmatch(str(values.get("videoId", ""))):
                found[normalize(page["title"].split(":", 1)[-1].replace("_", " "))] = values
    return found


def link_id(href: str) -> str | None:
    p = urlparse(href)
    if p.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com", "www.youtube-nocookie.com"):
        raw = (
            parse_qs(p.query).get("v", [""])[0]
            if p.path == "/watch"
            else (p.path.split("/")[-1] if p.path.startswith(("/shorts/", "/embed/")) else "")
        )
    elif p.hostname == "youtu.be":
        raw = p.path.strip("/")
    else:
        return None
    return raw if VIDEO_ID.fullmatch(raw) else None


def parsed_date(value: str) -> str | None:
    for regex, fmt in ((r"[A-Za-z]+ \d{1,2}, \d{4}", "%B %d, %Y"), (r"\d{4}-\d\d-\d\d", "%Y-%m-%d")):
        if m := re.search(regex, value):
            try:
                return datetime.strptime(m[0], fmt).date().isoformat()
            except ValueError:
                pass
    return None


def video_rows(rows: list[dict], config: dict) -> list[dict]:
    keys = [
        img["data-video-key"]
        for row in rows
        for cell in row.values()
        for img in cell.select("[data-video-key]")
    ]
    by_file = metadata(config["url"], keys) if keys and config.get("page") else {}
    output = {}
    for row in rows:
        date_cell = row.get("release date") or row.get("date")
        raw_date = normalize(date_cell.get_text(" ", strip=True)) if date_cell else ""
        version_cell = row.get("version")
        version = version_cell.get_text(strip=True) if version_cell else None
        if m := re.search(r"Version\s+(\d+\.\d+)", raw_date, re.I):
            version = m[1]
        cast = row.get("appearing characters") or row.get("characters") or row.get("character")
        chars = []
        if cast:
            parts = cast.select("li") or cast.select("a") or [cast]
            chars = distinct(normalize(p.get_text(" ", strip=True)) for p in parts)
        for cell in row.values():
            refs = []
            for a in cell.select("a[href]"):
                if vid := link_id(a["href"]):
                    refs.append((vid, a.get_text(" ", strip=True), None))
            for el in cell.select("[data-video-key]"):
                meta = by_file.get(normalize(el["data-video-key"].replace("_", " ")))
                if meta:
                    refs.append(
                        (
                            meta["videoId"],
                            el.get("data-video-name", el["data-video-key"]),
                            meta.get("duration"),
                        )
                    )
            for vid, title, seconds in refs:
                item = output.setdefault(
                    vid,
                    {
                        "youtube_id": vid,
                        "title": normalize(title),
                        "release_date": None,
                        "duration_sec": seconds,
                        "version": None,
                        "characters": [],
                    },
                )
                item["release_date"] = item["release_date"] or parsed_date(raw_date)
                item["version"] = item["version"] or version
                item["characters"] = distinct(item["characters"] + chars)
    return list(output.values())


def import_table(paths: Paths, game: str, config: dict, html: str | None = None) -> int:
    html = html if html is not None else page_html(config)
    ref = config["url"] + ("#" + config["page"] if config.get("page") else "")
    if config["kind"] == "roster":
        if selector := config.get("selector"):
            nodes = BeautifulSoup(html, "html.parser").select(selector)
            values = (
                n.get(config["attribute"], "")
                if config.get("attribute")
                else n.get_text(" ", strip=True)
                for n in nodes
            )
            names = distinct(normalize(s) for s in values if 1 < len(s.strip()) <= 55)
        else:
            names = roster_rows(table_rows(html, config.get("table", 0)), config["column"])
        if not names:
            raise ValueError(f"명단 표가 비었습니다. {ref}")
        with db(paths, write=True) as cx:
            cx.executemany(
                "INSERT OR REPLACE INTO roster VALUES(?,?,?)", ((game, n, ref) for n in names)
            )
        return len(names)
    if config["kind"] != "videos":
        raise ValueError("지원되지 않는 위키 표 형식")
    videos = video_rows(table_rows(html, config.get("table", 0)), config)
    if not videos:
        raise ValueError(f"영상 ID를 찾지 못했습니다. {ref}")
    with db(paths, write=True) as cx:
        cx.executemany(
            "INSERT OR REPLACE INTO wiki VALUES(?,?,?,?,?,?,?,?)",
            (
                (
                    game,
                    v["youtube_id"],
                    v["title"],
                    v["release_date"],
                    v["duration_sec"],
                    v["version"],
                    encode(v["characters"]),
                    ref,
                )
                for v in videos
            ),
        )
    return len(videos)
