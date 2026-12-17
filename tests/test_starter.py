import json
import sqlite3
from contextlib import closing

import pytest
from conftest import VID, VID2

from archiver import queue
from collector.indexer import edit
from cutatlas.db import db, now
from cutatlas.verify import verify
from tools.starter import starter


def test_new_index_rebuilds_from_original_public_data(library, reg, tmp_path):
    private = "private-sample-for-export"
    edit(library, [VID], {"add_tags": [private], "version": private})
    queue.enqueue(library, "download", VID2, browser=private)
    queue.set_paused(library, True)
    with db(library, write=True) as cx:
        cx.execute(
            "INSERT INTO bookmarks(youtube_id,seconds,note,created_at) VALUES (?,?,?,?)",
            (VID, 0, private, now()),
        )
        cx.execute("INSERT INTO suggestions VALUES(?,?,?)", ("sample", private, now()))
        cx.execute("INSERT INTO roster VALUES(?,?,?)", ("hsr", private, "https://other.invalid"))
        cx.execute(
            "INSERT INTO roster VALUES(?,?,?)",
            ("hsr", "Kafka", "https://honkai-star-rail.fandom.com/api.php#Character/List"),
        )
        cx.execute(
            "UPDATE videos SET downloaded_path=?,search=? WHERE youtube_id=?", (private, private, VID)
        )
        cx.execute(
            "INSERT INTO clips(youtube_id,start_sec,end_sec,path,mode,duration_sec,created_at) VALUES(?,0,1,?,'copy',1,?)",
            (VID, private, now()),
        )
    built = starter(library, tmp_path / "색인", library.registry)
    assert verify(built, reg)["errors"] == 0
    assert private.encode() not in built.db.read_bytes()
    snapshot = (built.home / "catalog.json").read_text("utf8")
    assert private not in snapshot
    assert len(json.loads(snapshot)) == 2
    with closing(sqlite3.connect(built.db)) as c:
        assert c.execute("SELECT name FROM roster").fetchall() == [("Kafka",)]
        for table in ("settings", "suggestions", "bookmarks", "jobs", "clips", "edits", "scans"):
            assert c.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert c.execute("SELECT count(downloaded_path) FROM videos").fetchone()[0] == 0
    with db(library) as src:
        assert src.execute("SELECT note FROM bookmarks").fetchone()[0] == private
    with pytest.raises(ValueError, match="빈 임시 폴더"):
        starter(library, library.home, library.registry)
