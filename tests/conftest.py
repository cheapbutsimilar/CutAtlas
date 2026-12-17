import os
import shutil
import subprocess

import pytest

from collector.indexer import engine_for, ingest
from cutatlas.config import Paths, Registry
from cutatlas.db import db, init

VID = "o0Archive_1"
VID2 = "o0Archive_2"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path):
    # Do not read users' browser profiles, private rules or model credentials during tests.
    for key in list(os.environ):
        if key.startswith("CUTATLAS_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("CUTATLAS_HOME", str(tmp_path / "isolated"))
    monkeypatch.setenv("CUTATLAS_RULES", str(tmp_path / "overrides.json"))


@pytest.fixture
def paths(tmp_path):
    p = Paths(home=tmp_path / "한글 테스트 보관함", rules=tmp_path / "overrides.json")
    init(p)
    return p


@pytest.fixture
def reg(paths):
    return Registry(paths.registry)


def row(title, vid=VID, playlist="", duration=3.0, date=None):
    return dict(youtube_id=vid, title=title, playlist=playlist, duration_sec=duration, release_date=date)


@pytest.fixture
def library(paths, reg):
    engine = engine_for(paths, reg)
    ingest(
        paths,
        reg.sources["genshin.kr"],
        [row("원신 | 라이덴 쇼군 캐릭터 PV - 나루카미", date="2026-02-01")],
        0,
        engine,
    )
    ingest(
        paths,
        reg.sources["hsr.elehayym"],
        [row("Honkai: Star Rail 3.1 All Ultimates - No Commentary", VID2)],
        0,
        engine,
    )
    return paths


@pytest.fixture
def movie(library):
    if not all(shutil.which(exe) for exe in ("ffmpeg", "ffprobe")):
        pytest.skip("FFmpeg/FFprobe required")
    path = library.resolve(f"videos/genshin/{VID}.mp4")
    path.parent.mkdir(parents=True)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for color in ("red", "blue", "white"):
        cmd.extend(["-f", "lavfi", "-i", f"color={color}:s=320x180:d=1:r=30"])
    cmd.extend(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[out]",
            "-map",
            "[out]",
            "-map",
            "3:a",
            "-c:v",
            "libx264",
            "-g",
            "30",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ]
    )
    subprocess.run(cmd, check=True)
    with db(library, write=True) as cx:
        cx.execute(
            "UPDATE videos SET downloaded_path=?,duration_sec=3,width=320,height=180,fps=30 WHERE youtube_id=?",
            (library.relative(path), VID),
        )
    return library
