"""Check the fast paths against SQLite's unoptimized definitions, including partial pages."""

from collections import Counter

import pytest
from conftest import VID, VID2

from collector.indexer import edit
from cutatlas.db import db, init
from cutatlas.library import DIMENSIONS, DISCOVER, MULTI, Filters, browse, facet_counts, matching_ids


@pytest.mark.parametrize(
    "text",
    [
        "원신",
        "라이덴",
        "shogun",
        "쇼군",
        "라이덴 쇼군",
        "Shogun  원",
        "aIeN",
        "honkai:",
        "3.1",
        "「캐릭터」",
        "ULTIMA",
        "AND OR NOT",
        'ta"il',
        "***",
        "👀",
        "_1",
        "ala\x00la",
    ],
)
def test_trigram_matches_literal_search(library, text):
    with db(library) as cx:
        filters = Filters(q=text)
        clause, values = filters.sql()
        plain = {r[0] for r in cx.execute("SELECT youtube_id FROM videos v WHERE " + clause, values)}
        assert set(matching_ids(cx, filters)) == plain


def test_fts_changes_after_edit_and_reopen(library):
    edit(library, [VID], {"add_tags": ["red_flash"]})
    init(library)
    with db(library) as cx:
        assert matching_ids(cx, Filters(q="red_fla")) == [VID]
    edit(library, [VID], {"remove_tags": ["red_flash"]})
    with db(library) as cx:
        assert not matching_ids(cx, Filters(q="red_fla"))


def test_mix_is_stable_for_duplicate_dates_and_offsets(library):
    with db(library, write=True) as cx:
        for i in range(1601):
            cx.execute(
                """INSERT INTO videos(youtube_id,game,title,url,category,sub_type,source_tier,source_id,
                     channel_id,channel,locale,characters,tags,release_date,duration_sec,method,search,added_at,downloaded_at,active)
                     SELECT ?,?,title,url,category,sub_type,source_tier,source_id,channel_id,channel,?,characters,
                      tags,?,duration_sec,method,search,added_at,?,? FROM videos WHERE youtube_id=?""",
                (
                    f"b{i:010d}",
                    ["genshin", "zzz", "hsr"][i % 3],
                    ["KR", "EN"][i % 2],
                    f"2026-01-{i % 20 + 1:02d}" if i % 7 else None,
                    f"2026-01-{i % 10 + 1:02d}" if i % 9 == 0 else None,
                    int(i % 21 != 0),
                    VID if i % 5 else VID2,
                ),
            )
        for f in [
            Filters(),
            Filters(game=["genshin", "hsr"]),
            Filters(game=["zzz"]),
            Filters(source_tier=["official"]),
            Filters(downloaded=False),
            Filters(locale=["KR"]),
        ]:
            clause, args = f.sql()
            reference = [
                r[0]
                for r in cx.execute(
                    f"SELECT youtube_id FROM videos v WHERE {clause} ORDER BY {DISCOVER}", args
                )
            ]
            for offset in (0, 48, 144, len(reference) - 9, len(reference) + 1):
                page = browse(cx, f, offset=offset)
                assert page["total"] == len(reference)
                assert [r["youtube_id"] for r in page["items"]] == reference[offset : offset + 48]


def test_facet_frequencies_match_full_scan(library):
    edit(library, [VID, VID2], {"add_tags": ["slow_motion", "color_inversion"]})
    edit(library, [VID2], {"add_characters": ["아케론"]})
    with db(library, write=True) as cx:
        cx.execute("UPDATE videos SET downloaded_path='local.mp4' WHERE youtube_id=?", (VID,))
        for hidden in (False, True):
            if hidden:
                cx.execute("UPDATE videos SET active=0 WHERE youtube_id=?", (VID2,))
            for f in [
                Filters(),
                Filters(game=["genshin"]),
                Filters(q="궁극기"),
                Filters(tag=["slow_motion"]),
                Filters(source_tier=["official"], character=["Raiden Shogun"], tag=["color_inversion"]),
                Filters(downloaded=False, category=["ultimate_cutscene"]),
                Filters(locale=["EN", "KR"]),
            ]:
                counts = facet_counts(cx, f)
                for name in (*DIMENSIONS, *MULTI):
                    clause, args = f.sql(omit="" if name == "tag" else name)
                    if name in MULTI:
                        sql = f"SELECT f.value FROM videos v JOIN facets f USING(youtube_id) WHERE {clause} AND f.kind=?"
                        args.append(MULTI[name])
                    else:
                        field = "v.downloaded_path IS NOT NULL" if name == "downloaded" else "v." + name
                        sql = f"SELECT {field} FROM videos v WHERE {clause}"
                    expected = Counter(str(row[0]) for row in cx.execute(sql, args))
                    assert counts[name] == expected


def test_tag_counts_are_intersections(library):
    edit(library, [VID], {"add_tags": ["slow_motion", "color_inversion"]})
    edit(library, [VID2], {"add_tags": ["slow_motion", "flying_sword"]})
    with db(library) as cx:
        tags = facet_counts(cx, Filters(tag=["color_inversion"]))["tag"]
        assert tags == {"slow_motion": 1, "color_inversion": 1}
