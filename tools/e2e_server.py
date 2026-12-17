"""Serve an isolated library for the browser tests. External transfers are disabled."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn
from PIL import Image

from archiver import media
from collector.indexer import engine_for, ingest
from cutatlas.config import Paths, Registry
from cutatlas.db import db, export, init
from web.api import create_app

LOCAL = "testvideo01"


def seed(p: Paths):
    init(p)
    registry = Registry(p.registry)
    engine = engine_for(p, registry)
    for key, vid, title in [
        ("genshin.kr", LOCAL, "원신 | 라이덴 쇼군 캐릭터 PV"),
        ("hsr.elehayym", "testvideo02", "Honkai: Star Rail All Ultimates | No Commentary"),
        ("wuwa.en", "testvideo03", "Jinhsi Forte Circuit Showcase"),
        ("hsr.kr", "testvideo04", "카프카 캐릭터 PV"),
        ("silver.en", "testvideo05", "Silver Palace Gameplay Showcase"),
    ]:
        ingest(
            p, registry.sources[key], [{"youtube_id": vid, "title": title, "duration_sec": 3}], 0, engine
        )
        folder = p.home / "images/posters"
        folder.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (160, 90), "#1d2f42").save(folder / f"{vid}.jpg")
    folder = p.home / "images/games"
    folder.mkdir(parents=True, exist_ok=True)
    for game in registry.games:
        Image.new("RGB", (64, 64), "#32503c").save(folder / f"{game}.jpg")
    file = p.resolve(f"videos/genshin/{LOCAL}.mp4")
    file.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-y"]
    for color in ("red", "blue", "white"):
        cmd.extend(["-f", "lavfi", "-i", f"color={color}:s=640x360:d=1:r=30"])
    subprocess.run(
        [
            *cmd,
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[out]",
            "-map",
            "[out]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "30",
            str(file),
        ],
        check=True,
    )
    with db(p, write=True) as cx:
        cx.execute(
            """UPDATE videos SET downloaded_path=?,downloaded_at=added_at,width=640,height=360,
                   fps=30 WHERE youtube_id=?""",
            (p.relative(file), LOCAL),
        )
        cx.execute(
            """WITH RECURSIVE sample(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM sample WHERE n<307)
            INSERT INTO jobs(kind,youtube_id,dedupe,params,state,created_at,updated_at,progress,stage)
            SELECT 'shots',?,'sample:'||n,'{}','done',datetime('now'),datetime('now'),1,'완료' FROM sample""",
            (LOCAL,),
        )
    media.analyze(p, LOCAL)
    # A two-frame black/white cycle gives 210 real cuts without using game assets.
    long_video = p.resolve("videos/silver/testvideo05.mp4")
    long_video.parent.mkdir(parents=True, exist_ok=True)
    pattern = "nullsrc=size=160x90:rate=30:d=14,geq=lum='if(lt(mod(N,4),2),16,235)':cb=128:cr=128"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-f",
            "lavfi",
            "-i",
            pattern,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(long_video),
        ],
        check=True,
    )
    with db(p, write=True) as cx:
        cx.execute(
            """UPDATE videos SET downloaded_path=?,duration_sec=14,downloaded_at=added_at,
                    width=160,height=90,fps=30 WHERE youtube_id='testvideo05'""",
            (p.relative(long_video),),
        )
    media.analyze(p, "testvideo05")
    export(p)


def no_network(*args, **kwargs):
    raise RuntimeError("외부 연결을 사용하지 않는 테스트 환경입니다.")


if __name__ == "__main__":
    with (
        TemporaryDirectory(prefix="cutatlas-e2e-") as folder,
        patch("archiver.queue.download", no_network),
        patch("archiver.queue.index", no_network),
        patch("requests.sessions.Session.request", no_network),
    ):
        home = Path(folder)
        paths = Paths(home=home, registry=Path("games.yaml").resolve(), rules=home / "overrides.json")
        seed(paths)
        uvicorn.run(create_app(paths), host="127.0.0.1", port=int(sys.argv[1]), access_log=False)
