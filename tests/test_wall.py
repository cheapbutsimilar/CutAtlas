import hashlib
import re

from conftest import VID, VID2
from fastapi.testclient import TestClient
from PIL import Image

from archiver.media import analyze
from cutatlas.db import db
from web.api import create_app
from web.colors import index_tones, sample


def test_wall_empty_filters_and_validation(library):
    with TestClient(create_app(library, worker=False)) as api:
        assert api.get("/api/wall").json()["total"] == 0
        assert api.get("/api/wall?mode=videos&analyze=true").json()["total"] == 2
        assert api.get("/api/wall?mode=videos&tone=dark").json()["total"] == 0
        assert api.get("/api/wall?tone=lime").status_code == 422
        assert api.get("/api/wall?limit=121").status_code == 422
        assert api.get("/api/wall?mode=x").status_code == 422
        assert api.get("/api/wall?sort=x").status_code == 422
        assert api.get(f"/api/videos/{VID}/palettes").status_code == 404
        assert api.get(f"/api/videos/{VID}/palettes?offset=-1").status_code == 422
        assert api.get(f"/api/videos/{VID}/palettes?limit=5000").status_code == 422
        # The pre-existing interface still rejects unknown fields.
        assert api.get("/api/videos?tone=red").status_code == 422


def test_pin_without_media_preserves_notes_and_does_not_enqueue(library):
    with TestClient(create_app(library, worker=False)) as api:
        path = f"/api/videos/{VID}"
        assert api.post(path + "/bookmarks", json={"seconds": 0}).status_code == 422
        assert api.post(path + "/pin", headers={"Origin": "https://third.party"}).status_code == 403
        assert api.post("/api/videos/unknown/pin").status_code == 404
        first = api.post(path + "/pin").json()
        assert first["seconds"] == 0
        api.patch(f"/api/bookmarks/{first['id']}", json={"note": "눈높이"})
        again = api.post(path + "/pin").json()
        assert again["id"] == first["id"] and again["note"] == "눈높이"
        assert api.get("/api/videos?bookmarked=true&q=눈높이").json()["total"] == 1
        assert not api.get("/api/queue").json()["items"]
        assert api.get(path).json()["downloaded_path"] is None


def test_real_frames_facets_page_and_rescan(movie):
    analyze(movie, VID)
    with TestClient(create_app(movie, worker=False)) as api:
        path = f"/api/videos/{VID}"
        old = api.get(path + "/shots").json()
        with db(movie) as cx:
            before = cx.execute("PRAGMA user_version").fetchone()[0]
            schema = list(cx.execute("SELECT name FROM sqlite_schema ORDER BY name"))
        page = api.get("/api/wall?analyze=true&limit=2&offset=1").json()
        assert page["total"] == 3 and page["facets"]["game"] == {"genshin": 3}
        assert page["facets"]["character"]["라이덴 쇼군"] == 3
        assert [v["shot"]["index"] for v in page["items"]] == [2, 3]
        assert page["facets"]["tone"]["blue"] == 1
        assert page["facets"]["tone"]["red"] == 1
        assert page["facets"]["tone"]["light"] == 1
        colors = api.get(path + "/palettes?offset=1&limit=1").json()
        blue = page["items"][0]["shot"]
        assert blue["time_sec"] == 1.0
        assert len(blue["palette"]) == 5 and blue["palette"] == colors["palettes"]["2"]
        assert colors["scan_id"] == blue["scan_id"] == old["scan_id"]
        assert all(re.fullmatch(r"#[A-F0-9]{6}", code) for code in blue["palette"])
        assert int(blue["palette"][0][-2:], 16) > 230
        assert api.get("/api/wall?tone=red&tone=blue").json()["total"] == 2
        assert api.get("/api/wall?tone=blue&tone=light").json()["total"] == 0
        assert (
            api.get("/api/wall?tone=blue&tone=cool&tone=dark&character=Raiden+Shogun").json()["total"]
            == 1
        )
        assert api.get("/api/wall?game=hsr").json()["total"] == 0
        assert api.get("/api/wall?game=hsr").json()["facets"]["game"] == {"genshin": 3}
        assert api.get("/api/wall?source_tier=curated_cutscene_rip").json()["total"] == 0
        assert api.get("/api/wall?downloaded=0").json()["total"] == 0
        assert api.get("/api/wall?facets=false&offset=10").json()["items"] == []
        assert api.get(path + "/shots").json() == old
        with db(movie) as cx:
            assert cx.execute("PRAGMA user_version").fetchone()[0] == before
            assert list(cx.execute("SELECT name FROM sqlite_schema ORDER BY name")) == schema
            assert not list(cx.execute("SELECT * FROM jobs"))
        api.post(path + "/bookmarks", json={"seconds": 1, "note": "강조"})
        marked = api.get("/api/wall?bookmarked=true&q=강조").json()
        assert [v["shot"]["marked"] for v in marked["items"]] == [False, True, False]
        analyze(movie, VID, threshold=1)
        fresh = api.get("/api/wall?analyze=true").json()
        assert fresh["items"][0]["shot"]["scan_id"] != old["scan_id"]
        assert fresh["colors"]["total"] == fresh["total"] == 1
        assert "blue" not in fresh["facets"]["tone"]


def test_tone_cache_pagination_and_poster_changes(library, monkeypatch):
    folder = library.home / "images/posters"
    folder.mkdir(parents=True)
    for vid, color in ((VID, "red"), (VID2, "blue"), ("unlisted000", "yellow")):
        Image.new("RGB", (220, 140), color).save(folder / (vid + ".jpg"))
    with db(library) as cx:
        _, one = index_tones(library, cx, False, seconds=0)
        assert one == {"total": 2, "processed": 1}
        _, both = index_tones(library, cx, False, seconds=0)
        assert both == {"total": 2, "processed": 2}
    with TestClient(create_app(library, worker=False)) as api:
        base = "/api/wall?mode=videos&tone=red"
        assert api.get(base).json()["items"][0]["youtube_id"] == VID
        assert (
            api.get(base + "&q=라이덴&category=character_pv&source_tier=official").json()["total"] == 1
        )
        assert api.get(base + "&game=hsr").json()["total"] == 0
        assert api.get(base + "&tone=blue&limit=1&offset=1").json()["total"] == 2
        Image.new("RGB", (250, 190), "green").save(folder / (VID + ".jpg"))
        assert api.get(base).json()["total"] == 0

        def forbidden(*args):
            raise AssertionError("unexpected image read on a warm cache")

        monkeypatch.setattr("web.colors.sample", forbidden)
        assert api.get("/api/wall?mode=videos&tone=green").json()["total"] == 1


def test_color_group_counts_honor_other_groups_and_active_facets(library):
    folder = library.home / "images/posters"
    folder.mkdir(parents=True)
    for vid, color in ((VID, "red"), (VID2, "blue")):
        Image.new("RGB", (200, 100), color).save(folder / (vid + ".jpg"))
    with TestClient(create_app(library, worker=False)) as api:
        url = "/api/wall?mode=videos&tone=red&tone=blue&tone=dark"
        result = api.get(url).json()
        assert result["total"] == 2
        assert result["facets"]["tone"] == {"red": 1, "blue": 1, "warm": 1, "cool": 1, "dark": 2}
        warm = api.get(url + "&tone=warm").json()
        assert warm["total"] == 1 and warm["items"][0]["youtube_id"] == VID
        assert warm["facets"]["game"] == {"genshin": 1}
        assert warm["facets"]["tone"] == {"red": 1, "warm": 1, "cool": 1, "dark": 1}
        mismatch = api.get(url + "&tone=warm&game=hsr").json()
        assert mismatch["total"] == 0
        assert mismatch["facets"]["tone"] == {"cool": 1}
        assert mismatch["facets"]["game"] == {"genshin": 1}


def test_palette_keeps_five_distinct_dominant_colors_and_source_unchanged(tmp_path):
    p = tmp_path / "colors.png"
    image = Image.new("RGB", (100, 40))
    for i, value in enumerate(["#18233A", "#DE903B", "#6D838D", "#A5BD90", "#EEDEBF"]):
        image.paste(value, (20 * i, 0, 20 * (i + 1), 40))
    image.save(p)
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    codes, tones = sample(p)
    assert len(set(codes)) == 5 and "#18233A" in codes and "#DE903B" in codes
    assert "blue" in tones and "orange" in tones
    assert hashlib.sha256(p.read_bytes()).hexdigest() == sha
    p.write_bytes(b"not an image")
    assert sample(p) == ((), ())
    assert sample(tmp_path / "missing.jpg") == ((), ())
