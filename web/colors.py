"""Read-only image sampling. The optional filter index is disposable and separate from archive.db."""

from __future__ import annotations

import colorsys
import json
import os
import sqlite3
import time
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from PIL import Image

from cutatlas.config import VIDEO_ID, Paths

HUES = ("red", "orange", "yellow", "green", "cyan", "blue", "violet", "pink")
TEMPERATURES = ("warm", "cool", "neutral")
LIGHTNESS = ("light", "mid", "dark")
TONES = HUES + TEMPERATURES + LIGHTNESS
BITS = {name: 1 << index for index, name in enumerate(TONES)}
GROUPS = (HUES, TEMPERATURES, LIGHTNESS)


def _hue(rgb):
    h, s, v = colorsys.rgb_to_hsv(*rgb)
    if s < 0.18 or v < 36 or max(rgb) - min(rgb) < 19:
        return "neutral"
    for name, end in zip(HUES, (16, 43, 70, 164, 193, 254, 291, 345), strict=True):
        if h * 360 < end:
            return name
    return "red"


@lru_cache(maxsize=4096)
def _sample(file: Path, modified: int, size: int) -> tuple[tuple[str, ...], tuple[str, ...]]:
    # JPEG draft scales in the decoder, avoiding full-resolution allocations on a wall of posters.
    with Image.open(file) as image:
        image.draft("RGB", (80, 45))
        image.thumbnail((112, 80))
        indexed = image.convert("RGB").quantize(colors=16, method=Image.Quantize.MEDIANCUT)
    palette = indexed.getpalette()
    swatches = []
    hues = Counter()
    brightness = 0.0
    pixels = indexed.width * indexed.height
    for count, index in sorted(indexed.getcolors(), reverse=True):
        color = palette[3 * index : 3 * index + 3]
        swatches.append(color)
        hues[_hue(color)] += count / pixels
        r, g, b = color
        brightness += (0.2126 * r + 0.7152 * g + 0.0722 * b) * count / pixels
    # Prefer separated dominant colors. Never invent extra hues on monochrome frames.
    chosen = []
    for minimum in (40, 18, 1):
        for rgb in swatches:
            if len(chosen) == 5:
                break
            if all(
                sum((x - y) ** 2 for x, y in zip(rgb, prev, strict=True)) >= minimum**2
                for prev in chosen
            ):
                chosen.append(rgb)
    chosen.extend([chosen[0]] * (5 - len(chosen)))
    hexes = tuple(f"#{r:02X}{g:02X}{b:02X}" for r, g, b in chosen)
    tones = [name for name in HUES if hues[name] >= 0.12]
    if hues["neutral"] >= 0.65:
        tones.append("neutral")
    warm = sum(hues[k] for k in ("red", "orange", "yellow", "pink"))
    cool = 1 - warm - hues["neutral"]
    if max(warm, cool) >= 0.28 and abs(warm - cool) >= 0.10:
        tones.append("warm" if warm > cool else "cool")
    tones.append("light" if brightness > 164 else "dark" if brightness < 86 else "mid")
    return hexes, tuple(tones)


def sample(file: Path):
    try:
        stat = file.stat()
        return _sample(file, stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError, Image.DecompressionBombError):
        return (), ()


def _posters(paths: Paths, cx: sqlite3.Connection):
    folder = paths.resolve("images/posters")
    if folder.is_dir():
        active = {row[0] for row in cx.execute("SELECT youtube_id FROM videos WHERE active")}
        with os.scandir(folder) as files:
            for f in files:
                if (
                    not f.name.endswith(".jpg")
                    or f.name[:-4] not in active
                    or not VIDEO_ID.fullmatch(f.name[:-4])
                    or f.is_symlink()
                ):
                    continue
                try:
                    stat = f.stat()
                except OSError:
                    continue
                yield f.name[:-4], f"{stat.st_mtime_ns}-{stat.st_size}", Path(f.path), 1


def _scans(paths: Paths, cx: sqlite3.Connection):
    for (
        vid,
        directory,
        count,
    ) in cx.execute("""SELECT youtube_id,shot_path,shot_count FROM videos INDEXED BY local
            WHERE active AND downloaded_path IS NOT NULL AND shot_count>0 AND shot_path IS NOT NULL"""):
        yield vid, directory, paths.home / directory, count


def index_tones(paths: Paths, cx: sqlite3.Connection, shots: bool, seconds=0.45):
    """Advance one bounded batch on demand, return masks by video. No network or queue jobs.

    Each scan is immutable and gets a unique path on reanalysis. Store one mask per
    frame, indexed from zero. Poster signatures include modification time and size.
    """
    folder = paths.resolve(".cache")
    folder.mkdir(exist_ok=True)
    mode = "shots" if shots else "videos"
    with closing(sqlite3.connect(paths.resolve(".cache/tones-v1.db"), timeout=10)) as cache:
        cache.execute("""CREATE TABLE IF NOT EXISTS colors(
            mode TEXT, vid TEXT, revision TEXT, masks TEXT, PRIMARY KEY(mode,vid))""")
        stored = {
            vid: (stamp, raw)
            for vid, stamp, raw in cache.execute(
                "SELECT vid,revision,masks FROM colors WHERE mode=?", (mode,)
            )
        }
        deadline = None
        modified = []
        result = {}
        total = 0
        sources = _scans if shots else _posters
        for vid, stamp, path, count in sources(paths, cx):
            total += count
            previous = stored.get(vid)
            masks = json.loads(previous[1]) if previous and previous[0] == stamp else []
            start = len(masks)
            if start < count and (deadline is None or time.monotonic() < deadline):
                if deadline is None:
                    deadline = time.monotonic() + seconds
                if shots:
                    path = paths.resolve(stamp)
                for i in range(start, count):
                    file = path / f"shot-{i + 1:06d}.jpg" if shots else path
                    tones = () if file.is_symlink() else sample(file)[1]
                    masks.append(sum(BITS[key] for key in tones))
                    if time.monotonic() >= deadline:
                        break
                modified.append((mode, vid, stamp, json.dumps(masks)))
            if masks:
                result[vid] = masks
        if modified:
            with cache:
                cache.executemany(
                    """INSERT INTO colors VALUES(?,?,?,?)
                    ON CONFLICT(mode,vid) DO UPDATE SET masks=excluded.masks,revision=excluded.revision
                    WHERE revision<>excluded.revision OR length(masks)<length(excluded.masks)""",
                    modified,
                )
    return result, {"total": total, "processed": sum(map(len, result.values()))}
