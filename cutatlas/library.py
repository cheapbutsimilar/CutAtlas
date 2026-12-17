from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass, field

from classifier.engine import NAMES, normalize
from cutatlas.db import encode, has_search_index, unpack

SORTS = {
    "recent": "v.release_date DESC, v.locale='KR' DESC,v.added_at DESC,v.youtube_id",
    "added": "v.added_at DESC,v.youtube_id",
    "duration": "v.duration_sec DESC,v.youtube_id",
    "short": "v.duration_sec IS NULL,v.duration_sec,v.youtube_id",
    "local": "v.downloaded_at DESC,v.release_date DESC,v.youtube_id",
    "title": "v.title COLLATE NOCASE,v.youtube_id",
}
# Rotate games rather than filling the whole first page with regional copies of a single trailer.
GAME_ORDER = """v.downloaded_at DESC,v.locale='KR' DESC,
        v.source_tier='official' DESC,v.release_date DESC,v.added_at DESC,v.youtube_id"""
DISCOVER = f"""v.downloaded_at DESC,
    row_number() OVER(PARTITION BY v.game ORDER BY {GAME_ORDER}),
    v.release_date DESC,v.game,v.youtube_id"""


@dataclass
class Filters:
    q: str = ""
    game: list[str] = field(default_factory=list)
    category: list[str] = field(default_factory=list)
    sub_type: list[str] = field(default_factory=list)
    character: list[str] = field(default_factory=list)
    source_tier: list[str] = field(default_factory=list)
    tag: list[str] = field(default_factory=list)
    locale: list[str] = field(default_factory=list)
    downloaded: bool | None = None
    bookmarked: bool = False
    clipped: bool = False
    ids: list[str] = field(default_factory=list)
    source_id: list[str] = field(default_factory=list)

    def sql(self, omit="", *, fts=False) -> tuple[str, list]:
        parts = ["v.active=1"]
        args = []
        for column in ("game", "category", "sub_type", "source_tier", "locale", "youtube_id"):
            values = self.ids if column == "youtube_id" else getattr(self, column)
            if values and omit != column:
                parts.append(f"v.{column} IN ({','.join('?' for _ in values)})")
                args.extend(values)
        if self.source_id:
            marks = ",".join("?" for _ in self.source_id)
            parts.append(f"""v.youtube_id IN (SELECT youtube_id FROM observations
                            WHERE decision='accepted' AND source_id IN ({marks}))""")
            args.extend(self.source_id)
        if self.downloaded is not None and omit != "downloaded":
            parts.append("v.downloaded_path IS " + ("NOT " if self.downloaded else "") + "NULL")
        if self.bookmarked:
            parts.append("v.youtube_id IN (SELECT youtube_id FROM bookmarks)")
        if self.clipped:
            parts.append("v.youtube_id IN (SELECT youtube_id FROM clips)")
        if self.character and omit != "character":
            chars = set(self.character)
            wanted = {normalize(n).casefold() for n in chars}
            for game, names in NAMES.items():
                if self.game and game not in self.game:
                    continue
                for name, aliases in names.items():
                    if any(n.casefold() in wanted for n in aliases):
                        chars.add(name)
            marks = ",".join("?" for _ in chars)
            parts.append(f"""v.youtube_id IN (SELECT youtube_id FROM facets
                         WHERE kind='characters' AND value IN ({marks}))""")
            args.extend(sorted(chars))
        if omit != "tag":
            for tag in self.tag:
                parts.append(
                    "v.youtube_id IN (SELECT youtube_id FROM facets WHERE kind='tags' AND value=?)"
                )
                args.append(tag)
        terms = []
        for token in normalize(self.q).casefold().split():
            if fts and len(token) >= 3 and "\x00" not in token:
                terms.append('"' + token.replace('"', '""') + '"')
            else:
                parts.append("instr(v.search,?)>0")
                args.append(token)
        if terms:
            parts.append("v.rowid IN (SELECT rowid FROM video_search WHERE video_search MATCH ?)")
            args.append(" AND ".join(terms))
        return " AND ".join(parts), args


def ordered(sort: str) -> str:
    if sort == "discover":
        return DISCOVER
    if sort not in SORTS:
        raise ValueError("지원하지 않는 정렬 방식입니다.")
    return SORTS[sort]


def matching_ids(cx: sqlite3.Connection, filters: Filters, limit=0, sort="recent") -> list[str]:
    where, args = filters.sql(fts=bool(filters.q) and has_search_index(cx))
    return [
        r[0]
        for r in cx.execute(
            f"SELECT v.youtube_id FROM videos v WHERE {where} ORDER BY {ordered(sort)} LIMIT ?",
            [*args, limit or -1],
        )
    ]


def browse(cx: sqlite3.Connection, filters: Filters, sort="discover", limit=48, offset=0) -> dict:
    where, args = filters.sql(fts=bool(filters.q) and has_search_index(cx))
    count = cx.execute(f"SELECT COUNT(*) FROM videos v WHERE {where}", args).fetchone()[0]
    if offset >= count:
        ordered(sort)
        return {"total": count, "items": [], "offset": offset, "limit": limit}
    if sort == "discover" and count > max(500, offset + limit) and not filters.q:
        # No item below rank offset+limit in its own game can appear on this page.
        # Read the prefix of each game's index, then rank just those candidates.
        games = filters.game or [
            r[0] for r in cx.execute("SELECT DISTINCT game FROM videos WHERE active=1")
        ]
        if len(games) * (offset + limit) < count:
            ids = []
            for game in games:
                ids.extend(
                    r[0]
                    for r in cx.execute(
                        f"""SELECT v.rowid FROM videos v INDEXED BY by_game
                    WHERE {where} AND v.game=? ORDER BY {GAME_ORDER} LIMIT ?""",
                        [*args, game, offset + limit],
                    )
                )
            where, args = "v.rowid IN (SELECT value FROM json_each(?))", [encode(ids)]
    results = cx.execute(
        f"""SELECT v.*,
        (SELECT COUNT(*) FROM bookmarks b WHERE b.youtube_id=v.youtube_id) AS bookmark_count,
        (SELECT COUNT(*) FROM clips c WHERE c.youtube_id=v.youtube_id) AS clip_count,
        (SELECT j.state FROM jobs j WHERE j.youtube_id=v.youtube_id AND j.kind='download'
           AND j.state IN ('running','queued') LIMIT 1) AS queue_state
        FROM videos v WHERE {where} ORDER BY {ordered(sort)} LIMIT ? OFFSET ?""",
        [*args, limit, offset],
    )
    return {"total": count, "items": [unpack(row) for row in results], "offset": offset, "limit": limit}


DIMENSIONS = ("game", "category", "sub_type", "locale", "source_tier", "downloaded")
MULTI = {"character": "characters", "tag": "tags"}


def facet_counts(cx: sqlite3.Connection, filters: Filters):
    """Ignore a facet's selection for OR choices. For tags show the AND intersection."""
    fts = bool(filters.q) and has_search_index(cx)
    base, args = filters.sql(fts=fts)
    counts = {k: Counter() for k in (*DIMENSIONS, *MULTI)}
    fields = {"downloaded": "v.downloaded_path IS NOT NULL"}
    columns = [fields.get(name, "v." + name) for name in DIMENSIONS]
    rows = cx.execute(
        f"""SELECT {",".join(columns)},COUNT(*) FROM videos v WHERE {base}
                    GROUP BY 1,2,3,4,5,6""",
        args,
    )
    for row in rows:
        for i, name in enumerate(DIMENSIONS):
            counts[name][str(row[i])] += row[6]
    for name in DIMENSIONS:
        if getattr(filters, name) or name == "downloaded" and filters.downloaded is not None:
            clause, values = filters.sql(omit=name, fts=fts)
            field = fields.get(name, "v." + name)
            rows = cx.execute(f"SELECT {field},COUNT(*) FROM videos v WHERE {clause} GROUP BY 1", values)
            counts[name] = Counter({str(r[0]): r[1] for r in rows})
    for name, kind in MULTI.items():
        clause, values = (base, args) if name == "tag" else filters.sql(omit=name, fts=fts)
        if clause == "v.active=1":
            # Most catalogs have very few inactive items. Scan the covering facet index once per kind.
            hidden = (
                " AND f.youtube_id NOT IN (SELECT youtube_id FROM videos WHERE active=0)"
                if cx.execute("SELECT 1 FROM videos WHERE active=0 LIMIT 1").fetchone()
                else ""
            )
            rows = cx.execute(
                f"SELECT value,COUNT(*) FROM facets f WHERE kind=? {hidden} GROUP BY 1", (kind,)
            )
        else:
            rows = cx.execute(
                f"""SELECT f.value,COUNT(*) FROM videos v CROSS JOIN facets f
                    WHERE {clause} AND f.youtube_id=v.youtube_id AND f.kind=? GROUP BY 1""",
                [*values, kind],
            )
        counts[name] = Counter(dict(rows))
    return {
        name: dict(sorted(items.items(), key=lambda kv: (-kv[1], kv[0])))
        for name, items in counts.items()
    }
