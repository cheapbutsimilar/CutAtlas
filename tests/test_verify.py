import json

import pytest
from conftest import VID
from PIL import Image

from archiver.media import analyze, clip
from cutatlas.config import Paths
from cutatlas.db import db, export, get_video
from cutatlas.verify import verify


def test_verify_empty_and_missing_library(paths, reg, tmp_path):
    assert verify(paths, reg, media=True, images=True)["errors"] == 0
    missing = Paths(home=tmp_path / "not-created")
    with pytest.raises(ValueError):
        verify(missing, reg)
    assert not missing.home.exists()


def test_export_roundtrip_precision_and_escaping(library, reg):
    with db(library, write=True) as cx:
        cx.execute(
            "UPDATE videos SET fps=?,duration_sec=?,title=? WHERE youtube_id=?",
            (60000 / 1001, 123456.12345678901, '행동 🎬\n\\" & /\t 한글 「전환」', VID),
        )
        cx.execute("UPDATE videos SET duration_sec=NULL WHERE youtube_id<>?", (VID,))
    export(library)
    data = json.loads((library.home / "catalog.json").read_text("utf8"))
    with db(library) as cx:
        assert all(video == get_video(cx, video["youtube_id"]) for video in data)
    assert verify(library, reg)["errors"] == 0


def test_detect_stale_snapshot_and_broken_facets(library, reg):
    report = verify(library, reg)
    assert report["videos"] == 2 and report["errors"] > 0
    export(library)
    assert verify(library, reg)["errors"] == 0
    with db(library, write=True) as cx:
        cx.execute("DELETE FROM facets WHERE youtube_id=?", (VID,))
    assert verify(library, reg)["errors"] == 1
    assert verify(library, reg, images=True)["errors"] == 3


def test_verify_media_and_missing_frames(movie, reg):
    shots = analyze(movie, VID)
    clip(movie, VID, 0.1, 1.2)
    export(movie)
    p = movie.home / "images/posters"
    p.mkdir(parents=True)
    items = json.loads((movie.home / "catalog.json").read_text(encoding="utf8"))
    for v in items:
        Image.new("RGB", (40, 30), "white").save(p / (v["youtube_id"] + ".jpg"))
    report = verify(movie, reg, media=True, images=True)
    assert report["errors"] == 0
    assert (
        report["clips_checked"] == 1 and report["shots_checked"] == 3 and report["posters_checked"] == 2
    )
    frame = movie.resolve(shots["shot_path"]) / "shot-000003.jpg"
    frame.unlink()
    assert verify(movie, reg, media=True)["errors"] == 1
    assert not frame.exists()
