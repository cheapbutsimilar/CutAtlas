"""Build the read-only static catalog served by GitHub Pages.

The desktop app reads everything from SQLite through FastAPI. The public viewer has no
backend, so it receives the same snapshot as two files in ``web/public``: the sanitized
``catalog.json`` and a ``config.json`` built from the same registry and taxonomy the app uses.
Local media fields are cleared because the viewer never serves files from the archivist's PC.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from classifier.engine import NAMES
from classifier.taxonomy import CATEGORIES, SUBTYPES, VISUAL_TAGS
from cutatlas.config import ROOT, VIDEO_ID, Registry

# Pointers to files on the archivist's own PC. Nothing in the public copy may reference them.
LOCAL_FIELDS = {
    "downloaded_path": None,
    "downloaded_at": None,
    "width": None,
    "height": None,
    "fps": None,
    "shot_path": None,
    "shot_count": 0,
}
REQUIRED = (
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
    "added_at",
)


def public_row(row: dict, registry: Registry, number: int) -> dict:
    missing = [key for key in REQUIRED if key not in row]
    if missing or not VIDEO_ID.fullmatch(row.get("youtube_id") or ""):
        raise ValueError(f"색인 {number}번째 항목에 필수 필드가 없습니다. {missing}")
    if row["game"] not in registry.games:
        raise ValueError(f"색인 {number}번째 항목의 게임이 등록되지 않았습니다. {row['game']}")
    if row["category"] not in CATEGORIES or row["sub_type"] not in SUBTYPES[row["category"]]:
        raise ValueError(
            f"색인 {number}번째 항목의 분류가 맞지 않습니다. {row['category']} / {row['sub_type']}"
        )
    if not isinstance(row["characters"], list) or not isinstance(row["tags"], list):
        raise ValueError(f"색인 {number}번째 항목의 캐릭터·태그가 목록이 아닙니다.")
    item = {**row, **LOCAL_FIELDS}
    item.pop("search", None)
    return item


def static_config(registry: Registry) -> dict:
    games = [
        {
            "id": key,
            "name": meta["name"],
            "english": meta.get("english", key),
            "avatar": meta.get("avatar", ""),
        }
        for key, meta in registry.games.items()
    ]
    sources = [
        {
            "id": source.id,
            "game": source.game,
            "locale": source.locale,
            "tier": source.tier,
            "name": source.name,
            "playlist": source.playlist_name,
            "query": source.query,
            "url": source.url,
        }
        for source in registry.sources.values()
    ]
    return {
        "games": games,
        "sources": sources,
        "categories": CATEGORIES,
        "subtypes": SUBTYPES,
        "aliases": {game: NAMES.get(game, {}) for game in registry.games},
        "tags": {key: value[0] for key, value in VISUAL_TAGS.items()},
        # The same name list the search index uses for each game.
        "gameAliases": {game: registry.aliases(game) for game in registry.games},
    }


def write_json(path: Path, data) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text + "\n", encoding="utf-8")
    return len(text.encode("utf-8"))


def build(games_path: Path, catalog_path: Path, out_dir: Path) -> dict:
    registry = Registry(games_path)
    rows = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("비어 있거나 올바르지 않은 색인입니다.")
    config = static_config(registry)
    catalog = [public_row(row, registry, number) for number, row in enumerate(rows, 1)]
    catalog_bytes = write_json(out_dir / "catalog.json", catalog)
    config_bytes = write_json(out_dir / "config.json", config)
    return {
        "videos": len(catalog),
        "games": len(config["games"]),
        "categories": len(config["categories"]),
        "subtypes": sum(len(v) for v in config["subtypes"].values()),
        "tags": len(config["tags"]),
        "catalog_bytes": catalog_bytes,
        "config_bytes": config_bytes,
        "out": out_dir,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="정적 카탈로그 데이터(catalog.json, config.json)를 생성합니다.")
    parser.add_argument("--catalog", type=Path, default=ROOT / "catalog.json")
    parser.add_argument("--games", type=Path, default=ROOT / "games.yaml")
    parser.add_argument("--out", type=Path, default=ROOT / "web" / "public")
    args = parser.parse_args(argv)
    try:
        result = build(args.games, args.catalog, args.out)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc)) from exc
    print(
        f"영상 {result['videos']:,}건 · 게임 {result['games']}종 · 카테고리 {result['categories']}종 · "
        f"하위 유형 {result['subtypes']}종 · 연출 태그 {result['tags']}종을 "
        f"{result['out']}에 작성했습니다. "
        f"(catalog.json {result['catalog_bytes']:,}바이트, config.json {result['config_bytes']:,}바이트)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
