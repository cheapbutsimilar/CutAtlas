"""Stage every result, apply policy, then atomically upsert one accessible row per video."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from itertools import batched

from classifier.assist import Assistant
from classifier.engine import Classifier, apply_patch, normalize, validate_patch
from classifier.taxonomy import CATEGORIES, VISUAL_TAGS
from collector import youtube
from cutatlas.config import BASE, OFFICIAL, Paths, Registry, Source
from cutatlas.db import bookmark_terms, db, encode, export, get_video, now, set_facets

FIELDS = (
    "youtube_id",
    "game",
    "title",
    "url",
    "category",
    "sub_type",
    "source_tier",
    "source_id",
    "channel_id",
    "channel",
    "locale",
    "version",
    "characters",
    "tags",
    "release_date",
    "duration_sec",
    "method",
    "search",
    "added_at",
)
SAVE_SQL = f"""INSERT INTO videos ({",".join(FIELDS)}) VALUES({",".join(":" + k for k in FIELDS)})
ON CONFLICT(youtube_id) DO UPDATE SET active=1,
{",".join(k + "=excluded." + k for k in FIELDS if k not in ("youtube_id", "release_date", "duration_sec", "added_at"))},
release_date=coalesce(excluded.release_date,videos.release_date),
duration_sec=CASE WHEN videos.downloaded_path IS NULL THEN coalesce(excluded.duration_sec,videos.duration_sec)
                  ELSE videos.duration_sec END"""


def engine_for(paths: Paths, registry: Registry) -> Classifier:
    with db(paths) as cx:
        return Classifier(registry, paths.rules, cx.execute("SELECT game,name FROM roster").fetchall())


def search_text(item: dict, engine: Classifier) -> str:
    names = set(item["characters"])
    aliases = [name for name, canonical in engine.names[item["game"]].items() if canonical in names]
    translated = [VISUAL_TAGS[tag][0] for tag in item["tags"] if tag in VISUAL_TAGS]
    return normalize(
        " ".join(
            [
                item["title"],
                item["channel"],
                item["youtube_id"],
                item.get("version") or "",
                *engine.registry.aliases(item["game"]),
                *item["characters"],
                *aliases,
                *item["tags"],
                *translated,
                item["category"],
                CATEGORIES[item["category"]],
                item["sub_type"],
            ]
        )
    ).casefold()


def save(cx, item: dict, engine: Classifier):
    previous = cx.execute("SELECT patch FROM edits WHERE youtube_id=?", (item["youtube_id"],)).fetchone()
    if previous:
        item = apply_patch(item, json.loads(previous["patch"]))
        item["method"] = "manual"
    search = search_text(item, engine) + bookmark_terms(cx, item["youtube_id"])
    cx.execute(
        SAVE_SQL,
        {
            **item,
            "search": search,
            "added_at": now(),
            "tags": encode(item["tags"]),
            "characters": encode(item["characters"]),
        },
    )
    set_facets(cx, item["youtube_id"], item)


def rebuild(paths: Paths, engine: Classifier, ids, assist=None):
    count = 0
    # Already accepted model results should survive offline wiki refreshes and re-indexing.
    if assist is None:
        with db(paths) as cx:
            if cx.execute("SELECT 1 FROM suggestions LIMIT 1").fetchone():
                assist = Assistant(paths, 0)
    for batch in batched(dict.fromkeys(ids), 250):
        params = ",".join("?" for _ in batch)
        by_id = defaultdict(list)
        with db(paths) as cx:
            for row in cx.execute(
                f"SELECT * FROM observations WHERE youtube_id IN ({params}) ORDER BY source_id", batch
            ):
                by_id[row["youtube_id"]].append(dict(row))
            wiki = {}
            for row in cx.execute(f"SELECT * FROM wiki WHERE youtube_id IN ({params})", batch):
                wiki[row["game"], row["youtube_id"]] = {
                    **dict(row),
                    "characters": json.loads(row["characters"]),
                }
        decisions = []
        selected = {}
        for vid, observations in by_id.items():
            candidates = []
            for obs in observations:
                sid = obs["source_id"]
                s = engine.registry.sources.get(sid)
                if not s:
                    decisions.append(("unregistered", sid, vid))
                    continue
                if (obs["channel_id"], obs["source_tier"], obs["game"]) != (
                    s.channel_id,
                    s.tier,
                    s.game,
                ):
                    decisions.append(("source_changed", sid, vid))
                    continue
                supplement = wiki.get((s.game, vid), {})
                result, reason = engine.classify(s, obs, supplement, assist=assist)
                decisions.append((reason, sid, vid))
                if not result:
                    continue
                value = {
                    **result,
                    "youtube_id": vid,
                    "game": s.game,
                    "title": obs["title"],
                    "url": f"{BASE}/watch?v={vid}",
                    "source_tier": s.tier,
                    "source_id": sid,
                    "channel": s.name,
                    "channel_id": s.channel_id,
                    "locale": s.locale,
                    "duration_sec": obs["duration_sec"] or supplement.get("duration_sec"),
                    "release_date": obs["release_date"] or supplement.get("release_date"),
                }
                priority = (
                    s.tier == OFFICIAL,
                    result["method"] == "override",
                    result["method"] == "title",
                    bool(s.playlist_id),
                    obs["seen_at"],
                )
                candidates.append((priority, value))
            if candidates:
                chosen = max(candidates, key=lambda pair: pair[0])[1]
                for field in ("release_date", "duration_sec"):
                    if not chosen[field]:
                        chosen[field] = next((r[field] for r in observations if r[field]), None)
                selected[vid] = chosen
        with db(paths, write=True) as cx:
            cx.executemany(
                "UPDATE observations SET decision=? WHERE source_id=? AND youtube_id=?", decisions
            )
            for item in selected.values():
                save(cx, item, engine)
            cx.executemany(
                "UPDATE videos SET active=0 WHERE youtube_id=?",
                ((vid,) for vid in by_id if vid not in selected),
            )
        count += len(selected)
    return count


def reclassify(paths: Paths, games=(), assist=None, ids=None):
    registry = Registry(paths.registry)
    if ids is None:
        with db(paths) as cx:
            clause = "WHERE game IN (" + ",".join("?" for _ in games) + ")" if games else ""
            ids = [
                r[0]
                for r in cx.execute(
                    f"SELECT DISTINCT youtube_id FROM observations {clause}", tuple(games)
                )
            ]
            if games:
                others = {
                    r[0]
                    for r in cx.execute(
                        "SELECT youtube_id FROM videos WHERE game NOT IN ("
                        + ",".join("?" for _ in games)
                        + ") AND active=1",
                        tuple(games),
                    )
                }
                ids = [vid for vid in ids if vid not in others]
    n = rebuild(paths, engine_for(paths, registry), ids, assist)
    export(paths)
    return n


def resolve_wiki(paths: Paths, games=(), limit=10, browser=None, delay=2.0):
    """Verify the uploader of unmatched wiki rows before assigning a source tier."""
    registry = Registry(paths.registry)
    owners = {
        (s.game, s.channel_id): s
        for s in registry.sources.values()
        if s.tier == OFFICIAL and not s.playlist_id
    }
    with db(paths) as cx:
        rows = [
            dict(r)
            for r in cx.execute("""SELECT w.* FROM wiki w WHERE NOT EXISTS
            (SELECT 1 FROM observations o WHERE o.youtube_id=w.youtube_id AND o.game=w.game)
            ORDER BY w.game,w.release_date DESC""")
            if not games or r["game"] in games
        ]
    results = []
    engine = engine_for(paths, registry)
    try:
        for i, row in enumerate(rows[: limit or None]):
            vid = row["youtube_id"]
            if i:
                time.sleep(max(1, delay))
            try:
                payload = youtube.dump(
                    ["--no-playlist", "--skip-download", "--", f"{BASE}/watch?v={vid}"], browser, 90
                )
                owner = owners.get((row["game"], payload.get("channel_id")))
                if not owner or payload.get("id") != vid:
                    raise ValueError("등록된 해당 게임 공식 업로더와 일치하지 않습니다.")
                items, skipped = youtube.records(
                    owner, {"channel_id": owner.channel_id, "entries": [payload]}
                )
                results.append(ingest(paths, owner, items, skipped, engine))
            except Exception as exc:
                results.append({"source": vid, "error": str(exc)[:250]})
                if youtube.rate_limited(exc):
                    break
    finally:
        export(paths)
    return results


def edit(paths: Paths, ids: list[str], patch: dict):
    if not ids or not patch:
        raise ValueError("대상 영상과 변경할 항목을 선택하세요.")
    patch = validate_patch(patch)
    engine = engine_for(paths, Registry(paths.registry))
    with db(paths, write=True) as cx:
        for vid in dict.fromkeys(ids):
            record = get_video(cx, vid)
            current = apply_patch(record, patch)
            old = cx.execute("SELECT patch FROM edits WHERE youtube_id=?", (vid,)).fetchone()
            fields = json.loads(old[0]) if old else {}
            for k in patch:
                key = k.removeprefix("add_").removeprefix("remove_")
                fields[key] = current[key]
            validate_patch(fields, allow_add=False)
            cx.execute("INSERT OR REPLACE INTO edits VALUES(?,?,?)", (vid, encode(fields), now()))
            save(cx, current, engine)
    export(paths)
    return len(set(ids))


def stage(paths: Paths, source: Source, items: list[dict]):
    stamp = now()
    with db(paths, write=True) as cx:
        cx.executemany(
            """INSERT INTO observations
        (source_id,game,youtube_id,title,playlist,release_date,duration_sec,seen_at,channel_id,source_tier)
        VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source_id,youtube_id) DO UPDATE SET
        game=excluded.game,channel_id=excluded.channel_id,source_tier=excluded.source_tier,
        title=excluded.title,playlist=excluded.playlist,seen_at=excluded.seen_at,
        release_date=coalesce(excluded.release_date,observations.release_date),
        duration_sec=coalesce(excluded.duration_sec,observations.duration_sec)""",
            (
                (
                    source.id,
                    source.game,
                    e["youtube_id"],
                    e["title"],
                    e.get("playlist", ""),
                    e.get("release_date"),
                    e.get("duration_sec"),
                    stamp,
                    source.channel_id,
                    source.tier,
                )
                for e in items
            ),
        )


def scan_log(paths, source: Source, seen: int, accepted: int, error=None):
    with db(paths, write=True) as cx:
        cx.execute(
            "INSERT INTO scans(source_id,seen,accepted,skipped,error,created_at) VALUES(?,?,?,?,?,?)",
            (source.id, seen, accepted, seen - accepted, error, now()),
        )
    return {
        "source": source.id,
        "seen": seen,
        "accepted": accepted,
        "skipped": seen - accepted,
        "error": error,
    }


def ingest(
    paths: Paths, source: Source, items: list[dict], skipped: int, engine: Classifier, assist=None
):
    stage(paths, source, items)
    ids = list(dict.fromkeys(e["youtube_id"] for e in items))
    rebuild(paths, engine, ids, assist)
    accepted = 0
    with db(paths) as cx:
        for group in batched(ids, 500):
            marks = ",".join("?" for _ in group)
            accepted += cx.execute(
                f"""SELECT COUNT(*) FROM observations WHERE source_id=?
                AND decision='accepted' AND youtube_id IN ({marks})""",
                (source.id, *group),
            ).fetchone()[0]
    return scan_log(paths, source, len(items) + skipped, accepted)


def index(
    paths: Paths,
    sources: list[Source],
    limit=50,
    start=1,
    browser=None,
    delay=1.25,
    rss=True,
    details=False,
    assist=None,
    on_progress=None,
) -> list[dict]:
    if not sources:
        raise ValueError("필터에 일치하는 출처가 없습니다.")
    engine = engine_for(paths, Registry(paths.registry))
    results = []
    # Multi-game channels share one request per localised tab, not one request per game.
    grouped = defaultdict(list)
    for source in sources:
        grouped[source.url, source.locale].append(source)
    youtube.feed_dates.cache_clear()
    try:
        for i, group in enumerate(grouped.values()):
            if i and delay:
                time.sleep(delay)
            if on_progress:
                on_progress(len(results) / len(sources), group[0].id)
            try:
                payload = youtube.flat(group[0], limit, start, browser)
                dates = youtube.feed_dates(group[0].channel_id, group[0].playlist_id) if rss else {}
            except Exception as exc:
                for source in group:
                    results.append(scan_log(paths, source, 0, 0, str(exc)[:500]))
                if youtube.rate_limited(exc):
                    return results  # The finally block still publishes all completed batches.
                continue
            for source in group:
                try:
                    items, skipped = youtube.records(source, payload, dates)
                    result = ingest(paths, source, items, skipped, engine, assist)
                except (ValueError, RuntimeError) as exc:
                    result = scan_log(paths, source, 0, 0, str(exc)[:500])
                results.append(result)
            if on_progress:
                on_progress(len(results) / len(sources), f"{group[0].id} · {results[-1]['accepted']}건")
        if details:
            with db(paths) as cx:
                rows = cx.execute("""SELECT youtube_id,channel_id,source_id FROM videos
                        WHERE active=1 AND (release_date IS NULL OR duration_sec IS NULL)""").fetchall()
            selected_ids = {s.id for s in sources}
            for row in rows:
                if row["source_id"] not in selected_ids:
                    continue
                time.sleep(delay)
                try:
                    data = youtube.detail(row["youtube_id"], row["channel_id"], browser)
                    with db(paths, write=True) as cx:
                        for table in ("observations", "videos"):
                            cx.execute(
                                f"""UPDATE {table} SET release_date=coalesce(release_date,?),
                                duration_sec=coalesce(duration_sec,?) WHERE youtube_id=?""",
                                (data["release_date"], data["duration_sec"], row["youtube_id"]),
                            )
                except Exception as exc:
                    results.append({"source": row["youtube_id"], "error": str(exc)[:400]})
                    if youtube.rate_limited(exc):
                        break
    finally:
        export(paths)
    return results
