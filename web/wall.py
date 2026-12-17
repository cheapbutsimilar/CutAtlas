"""Page through existing immutable shot manifests, sharing the library's search and sort rules."""

from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from cutatlas.db import has_search_index
from cutatlas.library import DIMENSIONS, MULTI, Filters, browse, facet_counts, ordered
from web.colors import BITS, GROUPS, index_tones, sample


@lru_cache(maxsize=32)
def _manifest(path: Path, stamp: int):
    return json.loads(path.read_text(encoding="utf-8"))


def manifest(paths, directory):
    if not directory:
        raise LookupError("분석 결과가 없습니다.")
    path = paths.resolve(directory + "/shots.json")
    try:
        return _manifest(path, path.stat().st_mtime_ns)
    except OSError as exc:
        raise LookupError("샷 분석을 다시 실행하세요.") from exc


def colors_at(paths, directory, shot):
    file = shot["file"]
    if not re.fullmatch(r"shot-\d+\.jpg", file):
        raise LookupError("허용되지 않는 키프레임 이름")
    return sample(paths.resolve(directory + "/" + file))[0]


def palette_page(paths, directory, offset, limit):
    data = manifest(paths, directory)
    frames = data["shots"][offset : offset + limit]
    return {
        "scan_id": data.get("scan_id"),
        "palettes": {frame["index"]: colors_at(paths, directory, frame) for frame in frames},
    }


def _facets(cx, filters, source, where, weight, fts):
    # A game containing 2 films with 6 shots each should show 12, not 2.
    counts = {}
    for key in (*DIMENSIONS, *MULTI):
        clause, args = filters.sql(omit="" if key == "tag" else key, fts=fts)
        expr = "v.downloaded_path IS NOT NULL" if key == "downloaded" else "v." + key
        join = ""
        if key in MULTI:
            expr = "f.value"
            join = "CROSS JOIN facets f ON f.youtube_id=v.youtube_id AND f.kind=?"
            args.insert(0, MULTI[key])
        query = f"""SELECT {expr},sum({weight}) AS n FROM {source} {join}
                    WHERE {clause} AND {where} GROUP BY 1 ORDER BY n DESC, 1"""
        counts[key] = {str(k): n for k, n in cx.execute(query, args)}
    return counts


def _tone_counts(histogram, groups):
    """Counts for alternatives within one group still honor the other groups."""
    counts = Counter()
    for pos, keys in enumerate(GROUPS):
        for mask, count in histogram.items():
            if any(g and not mask & g for i, g in enumerate(groups) if i != pos):
                continue
            for key in keys:
                if mask & BITS[key]:
                    counts[key] += count
    return counts


def _accepted(masks, groups):
    # Long compilations have many frames but very few distinct color combinations.
    present = set()
    for values in masks.values():
        present.update(values)
    return {mask for mask in present if all(not g or g & mask for g in groups)}


def wall_page(paths, cx, filters: Filters, *, shots, tone, analyze, sort, offset, limit, facets):
    fts = bool(filters.q) and has_search_index(cx)
    clause, args = filters.sql(fts=fts)
    source = "videos v INDEXED BY local" if shots else "videos v"
    where = (
        "v.downloaded_path IS NOT NULL AND v.shot_path IS NOT NULL AND v.shot_count > 0"
        if shots
        else "1"
    )
    weight = "v.shot_count" if shots else "1"
    tone_counts = Counter()
    progress = None
    accepted = set()
    masks = {}
    if analyze or tone:
        if not set(tone).issubset(BITS):
            raise ValueError("지원하지 않는 색상입니다.")
        groups = [sum(BITS[key] for key in group if key in tone) for group in GROUPS]
        masks, progress = index_tones(paths, cx, shots)
        if facets:
            histogram = Counter()
            for (vid,) in cx.execute(
                f"SELECT v.youtube_id FROM {source} WHERE {clause} AND {where}", args
            ):
                histogram.update(masks.get(vid, ()))
            tone_counts = _tone_counts(histogram, groups)
        if tone:
            accepted = _accepted(masks, groups)
            # TEMP tables belong to this request's connection only. Never migrate or write archive.db.
            cx.execute("CREATE TEMP TABLE wall_weights(vid TEXT PRIMARY KEY,n INTEGER)")
            weights = ((vid, sum(map(accepted.__contains__, values))) for vid, values in masks.items())
            cx.executemany(
                "INSERT INTO wall_weights VALUES(?,?)",
                ((vid, n) for vid, n in weights if n),
            )
            source = "temp.wall_weights w CROSS JOIN videos v ON w.vid=v.youtube_id"
            weight = "w.n"

    if not shots and not tone:
        result = browse(cx, filters, sort, limit, offset)
        result["colors"] = progress
        if facets:
            result["facets"] = {**facet_counts(cx, filters), "tone": tone_counts}
        return result

    results = cx.execute(
        f"""SELECT v.youtube_id,{weight} FROM {source}
        WHERE {clause} AND {where} ORDER BY {ordered(sort)}""",
        args,
    )
    total = 0
    page = {}
    for vid, amount in results:
        left = max(0, offset - total)
        right = min(amount, offset + limit - total)
        if right > left:
            if tone and shots:
                page[vid] = [i for i, m in enumerate(masks[vid]) if m in accepted][left:right]
            else:
                page[vid] = range(left, right)
        total += amount
    items = []
    if page:
        sliced = browse(cx, Filters(ids=list(page)), sort="recent", limit=limit)
        info = {v["youtube_id"]: v for v in sliced["items"]}
        marks = set()
        if shots:
            marks = {
                tuple(row)
                for row in cx.execute(
                    "SELECT youtube_id,seconds FROM bookmarks WHERE youtube_id IN (SELECT value FROM json_each(?))",
                    (json.dumps(list(page)),),
                )
            }
        for vid, indices in page.items():
            video = info[vid]
            if not shots:
                items.append(video)
                continue
            directory = video["shot_path"]
            data = manifest(paths, directory)
            for i in indices:
                if i >= len(data["shots"]):
                    raise LookupError("샷 개수가 일치하지 않습니다. 다시 분석하세요.")
                shot = data["shots"][i]
                items.append(
                    {
                        **video,
                        "shot": {
                            **shot,
                            "scan_id": data.get("scan_id"),
                            "palette": colors_at(paths, directory, shot),
                            "marked": (vid, round(shot["time_sec"], 3)) in marks,
                        },
                    }
                )
    result = dict(items=items, total=total, limit=limit, offset=offset, colors=progress)
    if facets:
        result["facets"] = {**_facets(cx, filters, source, where, weight, fts), "tone": tone_counts}
    return result
