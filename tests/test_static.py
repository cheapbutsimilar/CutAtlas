import json

import pytest

from cutatlas.config import ROOT, Registry
from tools.build_static import build


def test_static_catalog_is_sanitized(tmp_path):
    rows = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    assert any(row.get("downloaded_path") or row.get("shot_path") for row in rows)
    result = build(ROOT / "games.yaml", ROOT / "catalog.json", tmp_path)
    catalog = json.loads((tmp_path / "catalog.json").read_text(encoding="utf-8"))
    config = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert result["videos"] == len(rows) == len(catalog)
    assert all(row["downloaded_path"] is None and row["shot_path"] is None for row in catalog)
    assert all(row["downloaded_at"] is None and row["width"] is None for row in catalog)
    assert all(row["shot_count"] == 0 for row in catalog)
    registry = Registry(ROOT / "games.yaml")
    assert [game["name"] for game in config["games"]] == [g["name"] for g in registry.games.values()]
    assert all(game["avatar"].startswith("https://") for game in config["games"])
    assert len(config["categories"]) == 9
    assert sum(len(items) for items in config["subtypes"].values()) == 39
    assert len(config["tags"]) == 20
    assert set(config["aliases"]) == set(config["gameAliases"]) == set(registry.games)


def test_static_build_rejects_unknown_game(tmp_path):
    rows = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    rows[0]["game"] = "not_a_game"
    source = tmp_path / "catalog.json"
    source.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        build(ROOT / "games.yaml", source, tmp_path / "out")
