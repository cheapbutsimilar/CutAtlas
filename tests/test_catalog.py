import json
from pathlib import Path

import pytest
import yaml
from conftest import VID, VID2, row

from classifier.engine import Classifier
from collector import wiki, youtube
from collector.enrich import watch_data
from collector.indexer import edit, engine_for, index, ingest, reclassify, resolve_wiki
from cutatlas.__main__ import clock, main
from cutatlas.config import Registry
from cutatlas.db import db, export, get_video, init
from cutatlas.library import Filters, browse, facet_counts, matching_ids


def test_ytdlp_flat_real_options(monkeypatch, reg):
    calls = []

    def fake(cmd, **kwargs):
        calls.append(cmd)

        class Result:
            returncode = 0
            stdout = '{"entries":[]}'

        return Result()

    monkeypatch.setattr(youtube.subprocess, "run", fake)
    youtube.flat(reg.sources["wuwa.kr-trailers"], 2, 4, "edge")
    args = calls[0]
    for flag in (
        "--ignore-config",
        "--dump-single-json",
        "--flat-playlist",
        "--cookies-from-browser",
        "youtube:lang=ko",
    ):
        assert flag in args
    assert args[args.index("--playlist-end") + 1] == "5"
    assert args[-1].startswith("https://www.youtube.com/playlist?list=")
    youtube.flat(reg.sources["genshin.kr"], 0)
    assert "--playlist-end" not in calls[1]


def test_429_stops_scan_and_skips_detail_lookups(library, reg, monkeypatch):
    calls = []

    def limited(source, *args):
        calls.append(source.id)
        raise RuntimeError(
            youtube.last_error("WARNING: HTTP Error 429: Too Many Requests\nERROR: extraction failed")
        )

    monkeypatch.setattr(youtube, "flat", limited)
    monkeypatch.setattr(youtube, "detail", lambda *_: pytest.fail("unexpected follow-up request"))
    result = index(
        library, [reg.sources["genshin.kr"], reg.sources["hsr.en"]], delay=0, rss=False, details=True
    )
    assert calls == ["genshin.kr"]
    assert len(result) == 1 and "429" in result[0]["error"]
    assert len(json.loads((library.home / "catalog.json").read_text("utf-8"))) == 2


def test_owner_policy(reg):
    s = reg.sources["genshin.demo"]
    good = {"id": VID, "title": "Character Demo", "duration": 32, "channel_id": s.channel_id}
    payload = {
        "id": s.playlist_id,
        "channel_id": s.channel_id,
        "entries": [
            good,
            {**good, "channel_id": None},
            {**good, "channel_id": "other"},
            {**good, "id": "../files"},
            None,
            {**good, "availability": "private"},
            {**good, "title": "[Deleted video]"},
            {**good, "live_status": "is_upcoming"},
        ],
    }
    records, skipped = youtube.records(s, payload, {VID: "2025-01-02"})
    assert records == [row("Character Demo", playlist=s.playlist_name, duration=32, date="2025-01-02")]
    assert skipped == 7
    with pytest.raises(ValueError, match="소유자"):
        youtube.records(s, {**payload, "channel_id": "other"})
    with pytest.raises(ValueError, match="재생목록"):
        youtube.records(s, {**payload, "id": "other"})


@pytest.mark.parametrize(
    "field,new",
    [("channel_id", "UC" + "x" * 22), ("source_tier", "curated_cutscene_rip"), ("game", "hsr")],
)
def test_reclassify_never_relabels_other_owners(library, reg, field, new):
    with db(library, write=True) as cx:
        cx.execute(f"UPDATE observations SET {field}=? WHERE youtube_id=?", (new, VID))
    assert reclassify(library) == 1
    with db(library) as cx:
        assert matching_ids(cx, Filters()) == [VID2]
        assert (
            cx.execute("SELECT decision FROM observations WHERE youtube_id=?", (VID,)).fetchone()[0]
            == "source_changed"
        )
    ingest(
        library, reg.sources["genshin.kr"], [row("라이덴 쇼군 캐릭터 PV")], 0, engine_for(library, reg)
    )
    assert reclassify(library) == 2


def test_no_channel_in_both_tiers(paths, reg):
    info = reg.games["genshin"]
    info["curated_cutscene_rip"]["noxxis"]["channel_id"] = info["official"]["EN"]["channel_id"]
    name = paths.home / "bad.yaml"
    name.write_text(yaml.safe_dump({"games": {"genshin": info}}), encoding="utf-8")
    with pytest.raises(ValueError, match="동시에"):
        Registry(name)


def test_observation_owner_migration(library, reg):
    ingest(
        library,
        reg.sources["genshin.kr-teasers"],
        [row("라이덴 쇼군 캐릭터 PV")],
        0,
        engine_for(library, reg),
    )
    with db(library, write=True) as cx:
        cx.execute("ALTER TABLE observations DROP COLUMN channel_id")
        cx.execute("ALTER TABLE observations DROP COLUMN source_tier")
        cx.execute("PRAGMA user_version=2")
    init(library)
    init(library)
    with db(library) as cx:
        rows = cx.execute("SELECT source_id,channel_id,source_tier FROM observations").fetchall()
        assert len(rows) == 3
        for source, owner, tier in rows:
            assert (owner, tier) == (reg.sources[source].channel_id, reg.sources[source].tier)
    assert reclassify(library) == 2


def test_verified_roster_and_fandom_joins(paths, reg, monkeypatch):
    config = {
        "url": "https://example.org/api.php",
        "page": "Characters",
        "table": 0,
        "kind": "roster",
        "column": "Name",
    }
    html = "<table><tr><th>Icon</th><th>Name</th></tr><tr><td></td><td>Curator [1]</td></tr></table>"
    assert wiki.import_table(paths, "hsr", config, html) == 1
    cards = '<div class="operator" data-name="Arclight"></div>'
    assert (
        wiki.import_table(
            paths, "endfield", {**config, "selector": ".operator", "attribute": "data-name"}, cards
        )
        == 1
    )
    videos = """<table><tr><th>Video</th><th>Release Date</th><th>Characters</th></tr>
    <tr><td rowspan="2"><img data-video-key="File_test" data-video-name="Unknown"></td>
    <td>June 1, 2025 (During Version 3.0)</td><td><a>Kafka</a></td></tr>
    <tr><td>Music</td><td>Acheron</td></tr>
    <tr><td><a href="https://youtu.be/o0Archive_2">Teaser</a></td><td>2025-04-12</td><td>VIP</td></tr></table>"""
    monkeypatch.setattr(wiki, "metadata", lambda *_: {"File test": {"videoId": VID, "duration": 99}})
    assert wiki.import_table(paths, "hsr", {**config, "kind": "videos"}, videos) == 2
    with db(paths) as cx:
        assert not matching_ids(cx, Filters())
    obj = engine_for(paths, reg)
    ingest(paths, reg.sources["hsr.en"], [row("Curator Character Trailer", duration=None)], 0, obj)
    with db(paths) as cx:
        v = get_video(cx, VID)
        assert v["duration_sec"] == 99 and v["release_date"] == "2025-06-01"
        assert v["version"] == "3.0" and v["characters"] == ["카프카", "아케론", "Curator"]
    monkeypatch.setattr(
        youtube,
        "dump",
        lambda *_: {
            "channel_id": reg.sources["zzz.en"].channel_id,
            "id": VID2,
            "title": "Character Teaser",
        },
    )
    assert resolve_wiki(paths, limit=1)[0]["error"]
    monkeypatch.setattr(
        youtube,
        "dump",
        lambda *_: {
            "channel_id": reg.sources["hsr.en"].channel_id,
            "id": VID2,
            "title": "Character Teaser",
        },
    )
    assert resolve_wiki(paths, limit=1)[0]["accepted"] == 1
    with db(paths) as cx:
        assert get_video(cx, VID2)["channel_id"] == reg.sources["hsr.en"].channel_id
    assert not wiki.link_id("https://invalid.example.org/watch?v=o0Archive_2")


def test_backfill_checks_owner_and_utc():
    html = (
        '<meta itemprop="datePublished" content="2025-01-01T23:00:00-08:00">"videoDetails":'
        + json.dumps({"videoId": VID, "channelId": "uc1", "lengthSeconds": "39"})
    )
    assert watch_data(html, VID, "uc1") == {"release_date": "2025-01-02", "duration_sec": 39}
    assert watch_data(html, VID, "uc2") is None
    assert watch_data(html, VID2, "uc1") is None


def test_partial_outage_and_duplicate_channel(monkeypatch, paths, reg):
    one, two = reg.sources["genshin.kr"], reg.sources["hsr.en"]

    def flat(source, *_):
        if source == one:
            raise RuntimeError("source moved")
        return {
            "channel_id": two.channel_id,
            "entries": [{"id": VID, "title": "Acheron Character Trailer", "duration": 20}],
        }

    monkeypatch.setattr(youtube, "flat", flat)
    report = index(paths, [one, two], rss=False, delay=0)
    assert report[0]["error"] == "source moved" and report[1]["accepted"] == 1
    with db(paths) as cx:
        assert get_video(cx, VID)["characters"] == ["아케론"]
    assert len(json.loads((paths.home / "catalog.json").read_text(encoding="utf8"))) == 1


def test_idempotent_retag_and_facets(library, reg):
    p = library
    obj = Classifier(reg, p.rules)
    duplicate = row("원신 | 라이덴 쇼군 캐릭터 PV", playlist="캐릭터 PV")
    for _ in range(2):
        ingest(p, reg.sources["genshin.kr-teasers"], [duplicate], 0, obj)
    edit(p, [VID, VID2], {"add_tags": ["camera_orbit", "impact_frames", "camera_orbit"]})
    edit(p, [VID], {"add_characters": ["행자"], "version": "4.8", "remove_tags": ["impact_frames"]})
    assert reclassify(p) == 2
    with db(p) as cx:
        first = get_video(cx, VID)
        assert first["version"] == "4.8" and first["release_date"] == "2026-02-01"
        assert len(first["characters"]) == 2 and first["tags"] == ["camera_orbit"]
        assert len(matching_ids(cx, Filters())) == 2
        assert matching_ids(cx, Filters(q="RAIDEN 쇼군 camera_orbit")) == [VID]
        assert matching_ids(cx, Filters(q="라이덴 카메라 회전")) == [VID]
        assert matching_ids(cx, Filters(q="임팩트 프레임 궁극기")) == [VID2]
        assert matching_ids(cx, Filters(character=["Raiden Shogun"], source_tier=["official"])) == [VID]
        assert matching_ids(cx, Filters(tag=["impact_frames", "camera_orbit"])) == [VID2]
        assert matching_ids(cx, Filters(source_id=["genshin.kr"])) == [VID]
        assert not matching_ids(cx, Filters(q="' OR 1=1 --"))
        assert not matching_ids(cx, Filters(q="_%"))
        assert facet_counts(cx, Filters(game=["hsr"]))["tag"] == {"camera_orbit": 1, "impact_frames": 1}
        assert browse(cx, Filters(), offset=1, limit=1)["total"] == 2
        with pytest.raises(ValueError):
            matching_ids(cx, Filters(), sort="1; DROP TABLE videos")
    assert export(p) == 2
    output = json.loads((p.home / "catalog.json").read_text(encoding="utf-8"))
    assert all(
        set(
            [
                "title",
                "youtube_id",
                "game",
                "source_tier",
                "sub_type",
                "downloaded_path",
                "tags",
                "characters",
            ]
        )
        <= v.keys()
        for v in output
    )
    assert all(isinstance(v["tags"], list) for v in output)
    assert not list(p.home.glob("*.tmp"))


def test_edits_rollback_and_overrides(library, reg):
    with pytest.raises(LookupError):
        edit(library, [VID, "missing"], {"add_tags": ["flying_sword"]})
    with db(library) as cx:
        assert get_video(cx, VID)["tags"] == []
    library.rules.write_text(json.dumps({"rules": [{"match": {"youtube_id": VID}, "exclude": True}]}))
    reclassify(library)
    with db(library) as cx:
        assert matching_ids(cx, Filters()) == [VID2]
    library.rules.write_text('{"rules":[]}')
    assert reclassify(library) == 2
    with pytest.raises(ValueError):
        library.resolve("../secret.txt")
    with pytest.raises(ValueError):
        library.resolve(str(Path.home() / "secret"))


def test_cli(library, capsys):
    args = ["--home", str(library.home)]
    assert (
        main(
            [
                *args,
                "retag",
                "--game",
                "hsr",
                "--category",
                "ultimate_cutscene",
                "--add-tag",
                "speed_ramp",
            ]
        )
        == 0
    )
    assert main([*args, "list", "--tag", "speed_ramp", "--source-tier", "curated_cutscene_rip"]) == 0
    assert VID2 in capsys.readouterr().out
    assert (
        main(
            [
                *args,
                "queue",
                "--game",
                "genshin",
                "--character",
                "Raiden Shogun",
                "--cookies-from-browser",
                "edge",
                "--rate",
                "2M",
            ]
        )
        == 0
    )
    with db(library) as cx:
        params = json.loads(cx.execute("SELECT params FROM jobs").fetchone()[0])
        assert params["browser"] == "edge" and params["rate"] == "2M"
    assert clock("1:02:03.25") == 3723.25
    assert clock("25.5") == 25.5
    assert main([*args, "stats"]) == 0
