from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import yaml

ROOT = Path(__file__).resolve().parents[1]
VIDEO_ID = re.compile(r"[a-zA-Z0-9_-]{11}")
CHANNEL_ID = re.compile(r"UC[a-zA-Z0-9_-]{22}")
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,49}")
OFFICIAL = "official"
CURATED = "curated_cutscene_rip"
TIERS = (OFFICIAL, CURATED)
BASE = "https://www.youtube.com"


@dataclass(frozen=True)
class Paths:
    home: Path = field(default_factory=lambda: Path(os.getenv("CUTATLAS_HOME", ROOT / "data")).resolve())
    registry: Path = field(
        default_factory=lambda: Path(os.getenv("CUTATLAS_REGISTRY", ROOT / "games.yaml"))
    )
    rules: Path = field(
        default_factory=lambda: Path(os.getenv("CUTATLAS_RULES", ROOT / "overrides.json"))
    )

    @property
    def db(self) -> Path:
        return self.home / "archive.db"

    @property
    def instance_id(self) -> str:
        # A second launcher can recognize this library without exposing local path names over HTTP.
        paths = (self.home, self.registry, self.rules)
        key = "\0".join(os.path.normcase(str(p.resolve())) for p in paths)
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    def resolve(self, name: str) -> Path:
        target = (self.home / name).resolve()
        if not target.is_relative_to(self.home.resolve()) or target == self.home.resolve():
            raise ValueError("보관 폴더 바깥의 경로입니다.")
        return target

    def relative(self, path: Path) -> str:
        return path.resolve().relative_to(self.home.resolve()).as_posix()


@dataclass(frozen=True)
class Source:
    id: str
    game: str
    tier: str
    locale: str
    channel_id: str
    name: str
    handle: str
    playlist_id: str = ""
    playlist_name: str = ""
    require_game: bool = False
    query: str = ""

    @property
    def url(self) -> str:
        if self.playlist_id:
            return f"{BASE}/playlist?list={self.playlist_id}"
        if self.query:
            return f"{BASE}/channel/{self.channel_id}/search?query={quote(self.query, safe='')}"
        return f"{BASE}/channel/{self.channel_id}/videos"


class Registry:
    def __init__(self, path: Path):
        self.games = yaml.safe_load(path.read_text(encoding="utf-8-sig"))["games"]
        self.sources: dict[str, Source] = {}
        for game, info in self.games.items():
            if not SLUG.fullmatch(game) or not info.get("name") or not info.get("official"):
                raise ValueError(f"게임 키, 이름, 공식 채널을 확인하세요. {game}")
            owners = info["official"]
            for region, owner in owners.items():
                self.add(Source(f"{game}.{region.lower()}", game, OFFICIAL, region, **owner))
            for code, p in info.get("playlists", {}).items():
                region = p["owner"]
                self.add(
                    Source(
                        f"{game}.{code}",
                        game,
                        OFFICIAL,
                        region,
                        **owners[region],
                        playlist_id=p["playlist_id"],
                        playlist_name=p["name"],
                    )
                )
            for code, rec in info.get(CURATED, {}).items():
                self.add(Source(f"{game}.{code}", game, CURATED, **rec))
        owners = {s.channel_id for s in self.sources.values() if s.tier == OFFICIAL}
        if any(s.tier == CURATED and s.channel_id in owners for s in self.sources.values()):
            raise ValueError("한 채널을 공식 및 커뮤니티 등급에 동시에 지정할 수 없습니다.")

    def add(self, source: Source):
        if source.id in self.sources or not SLUG.fullmatch(source.id.split(".", 1)[1]):
            raise ValueError(f"중복 또는 잘못된 출처 키 {source.id}")
        if not CHANNEL_ID.fullmatch(source.channel_id):
            raise ValueError(f"채널 ID 오류 {source.id}")
        if source.playlist_id and not re.fullmatch(r"[a-zA-Z0-9_-]{10,100}", source.playlist_id):
            raise ValueError(f"재생목록 ID 오류 {source.id}")
        self.sources[source.id] = source

    def aliases(self, game: str) -> list[str]:
        meta = self.games[game]
        names = [meta["name"], meta.get("english", game), *meta.get("aliases", [])]
        hashtags = [re.sub(r"[\s:：]+", "", value) for value in names]
        return list(dict.fromkeys(value for value in [*names, *hashtags] if value))

    def select(self, games=(), sources=(), locales=(), tiers=(), playlists_only=False) -> list[Source]:
        for values, known in ((games, self.games), (sources, self.sources), (tiers, TIERS)):
            if missing := set(values) - set(known):
                raise ValueError(f"등록되지 않은 항목 {sorted(missing)}")
        return [
            s
            for s in self.sources.values()
            if (not games or s.game in games)
            and (not sources or s.id in sources)
            and (not locales or s.locale in locales)
            and (not tiers or s.tier in tiers)
            and (not playlists_only or s.playlist_id)
        ]
