"""Lazy offline preview cache. Remote hosts and image paths are restricted to registered sources."""

import os
import tempfile
import zlib
from pathlib import Path
from urllib.parse import urlparse

import requests
from filelock import FileLock

from cutatlas.config import SLUG, VIDEO_ID, Paths


def cache(paths: Paths, name: str, urls: list[str], folder: str) -> Path:
    root = paths.resolve("images/" + folder)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (name + ".jpg")
    if target.is_file():
        return target
    locks = paths.resolve(".locks")
    locks.mkdir(exist_ok=True)
    bucket = zlib.crc32(name.encode()) % 64
    with FileLock(str(locks / f"image-{bucket}.lock"), timeout=25):
        if target.is_file():
            return target
        for url in urls:
            if urlparse(url).hostname not in (
                "i.ytimg.com",
                "yt3.googleusercontent.com",
                "yt3.ggpht.com",
            ):
                continue
            with requests.get(url, timeout=(4, 9), stream=True, allow_redirects=False) as res:
                if res.status_code != 200 or not res.headers.get("Content-Type", "").startswith(
                    "image/"
                ):
                    continue
                image = res.raw.read(3 * 1024 * 1024 + 1)
                if len(image) > 3 * 1024 * 1024 or not image.startswith(b"\xff\xd8"):
                    continue
                fd, tmp = tempfile.mkstemp(dir=root, suffix=".part")
                try:
                    with os.fdopen(fd, "wb") as out:
                        out.write(image)
                    os.replace(tmp, target)
                finally:
                    Path(tmp).unlink(missing_ok=True)
                return target
    raise LookupError("이미지가 제공되지 않습니다.")


def poster(paths: Paths, vid: str) -> Path:
    if not VIDEO_ID.fullmatch(vid):
        raise LookupError("잘못된 영상 ID")
    return cache(
        paths,
        vid,
        [f"https://i.ytimg.com/vi/{vid}/{s}.jpg" for s in ("maxresdefault", "sddefault", "hqdefault")],
        "posters",
    )


def avatar(paths: Paths, game: str, url: str) -> Path:
    if not SLUG.fullmatch(game) or not url.startswith("https://"):
        raise LookupError("게임 아이콘 없음")
    return cache(paths, game, [url], "games")
