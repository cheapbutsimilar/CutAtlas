import json

import pytest
from conftest import VID

from collector.indexer import edit
from cutatlas.config import Paths
from cutatlas.db import db, export, init
from cutatlas.library import Filters, browse
from cutatlas.verify import verify
from tools.restore_catalog import restore


@pytest.fixture
def snapshot(library, tmp_path):
    edit(library, [VID], {"add_tags": ["camera_orbit"]})
    with db(library, write=True) as cx:
        cx.execute(
            "UPDATE videos SET downloaded_path='videos/old.mp4', shot_path='shots/old', shot_count=5"
        )
    export(library)
    path = tmp_path / "catalog.json"
    path.write_bytes((library.home / "catalog.json").read_bytes())
    return path


def fresh(tmp_path):
    paths = Paths(home=tmp_path / "새로 설치")
    init(paths)
    return paths


def test_snapshot_import_rebuilds_search_and_ignores_old_media(snapshot, reg, tmp_path):
    paths = fresh(tmp_path)
    before = snapshot.read_bytes()
    assert restore(paths, snapshot) == 2
    assert snapshot.read_bytes() == before
    assert verify(paths, reg, media=True)["errors"] == 0
    with db(paths) as cx:
        assert browse(cx, Filters(q="Raiden Shogun", tag=["camera_orbit"]))["total"] == 1
        assert not cx.execute("SELECT 1 FROM jobs").fetchone()
    source = json.loads(before)
    for old, new in zip(source, json.loads((paths.home / "catalog.json").read_bytes()), strict=True):
        assert new == {**old, "downloaded_path": None, "shot_path": None, "shot_count": 0}
    with pytest.raises(ValueError, match="빈 보관함"):
        restore(paths, snapshot)
    assert verify(paths, reg)["errors"] == 0


@pytest.mark.parametrize("field", ["youtube_id", "channel_id", "source_tier", "url", "sub_type"])
def test_bad_second_row_rolls_back_entire_import(snapshot, reg, tmp_path, field):
    paths = fresh(tmp_path)
    rows = json.loads(snapshot.read_bytes())
    rows[1][field] = "mismatch"
    snapshot.write_text(json.dumps(rows), "utf-8")
    with pytest.raises(ValueError):
        restore(paths, snapshot)
    report = verify(paths, reg)
    assert report["videos"] == report["errors"] == 0
    with db(paths) as cx:
        assert not cx.execute("SELECT 1 FROM observations").fetchone()


def test_import_protects_populated_database_even_if_export_missing(snapshot, library):
    (library.home / "catalog.json").unlink()
    with pytest.raises(ValueError, match="빈 보관함"):
        restore(library, snapshot)
    with db(library) as cx:
        assert cx.execute("SELECT count(*) FROM videos").fetchone()[0] == 2
        assert cx.execute("SELECT count(*) FROM edits").fetchone()[0] == 1
