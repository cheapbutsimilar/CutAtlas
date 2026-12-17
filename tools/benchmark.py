"""Measure catalogue performance on temporary generated metadata. No network or user database access."""

import argparse
import time
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from archiver import queue
from classifier.taxonomy import CATEGORIES, SUBTYPES
from collector.indexer import SAVE_SQL
from cutatlas.config import TIERS, Paths, Registry
from cutatlas.db import db, encode, export, init, now
from cutatlas.library import Filters, browse, facet_counts


def benchmark(paths: Paths, n: int):
    init(paths)
    games = list(Registry(paths.registry).games)
    categories = list(CATEGORIES)
    start = time.perf_counter()
    with db(paths, write=True) as cx:
        for i in range(n):
            vid = f"x{i:010d}"
            tag = f"tag_{i % 13}"
            name = f"캐릭터_{i % 127}"
            game = games[i % len(games)]
            cat = categories[(i // len(games)) % len(categories)]
            title = f"성능 측정용 비공개 로컬 테스트 영상 {i} · {name} / {cat} {game}"
            cx.execute(
                SAVE_SQL,
                dict(
                    youtube_id=vid,
                    game=game,
                    category=cat,
                    sub_type=SUBTYPES[cat][0],
                    title=title,
                    source_tier=TIERS[i % 2],
                    channel="local",
                    locale=["EN", "JP", "CN", "KR"][i % 4],
                    url="http://localhost/" + vid,
                    duration_sec=i % 200,
                    added_at=now(),
                    release_date=f"2026-10-{1 + i % 28:02d}",
                    version="1.1",
                    tags=encode([tag]),
                    characters=encode([name]),
                    method="title",
                    search=title + tag,
                    source_id="bench",
                    channel_id="local",
                ),
            )
            cx.executemany(
                "insert into facets values(?,?,?)", [(vid, "tags", tag), (vid, "characters", name)]
            )
    print(
        f"{n:,} rows in {time.perf_counter() - start:.2f}s, {paths.db.stat().st_size / 1024**2:.1f} MiB",
        flush=True,
    )
    for name, method in [
        ("mixed", lambda c: browse(c, Filters())),
        ("recent", lambda c: browse(c, Filters(), sort="recent")),
        (
            "mixed-filter",
            lambda c: browse(
                c,
                Filters(
                    game=["genshin"], character=["캐릭터_1"], tag=["tag_1"], source_tier=["official"]
                ),
            ),
        ),
        ("q", lambda c: browse(c, Filters(q="테스트 427"))),
        ("globalFacets", lambda c: facet_counts(c, Filters())),
        (
            "facetsFiltered",
            lambda c: facet_counts(c, Filters(game=["hsr"], category=["story_cutscene"])),
        ),
        ("facetsText", lambda c: facet_counts(c, Filters(q="테스트 427"))),
        ("firstPage+facets", lambda c: (browse(c, Filters()), facet_counts(c, Filters()))),
        (
            "search+facets",
            lambda c: (browse(c, Filters(q="테스트 427")), facet_counts(c, Filters(q="테스트 427"))),
        ),
    ]:
        samples = []
        with db(paths) as c:
            for _ in range(3):
                start = time.perf_counter()
                method(c)
                samples.append(round((time.perf_counter() - start) * 1000, 1))
        print(f"{name}: {median(samples)} ms", flush=True)
    start = time.perf_counter()
    total = export(paths)
    print("export", total, round(time.perf_counter() - start, 2), "s", flush=True)
    start = time.perf_counter()
    ids = queue.enqueue_many(paths, "download", [f"x{i:010d}" for i in range(min(300, n))])
    print("enqueue", len(ids), round((time.perf_counter() - start) * 1000, 1), "ms", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=100000)
    options = parser.parse_args()
    with TemporaryDirectory(prefix="cutatlas-benchmark-") as work:
        benchmark(Paths(home=Path(work)), options.rows)
