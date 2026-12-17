from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from classifier.taxonomy import (
    CURATED_NOISE,
    CURATED_SIGNAL,
    EXCLUDE,
    NO_COMMENT,
    NO_SUBTITLES,
    PATTERNS,
    SUBTYPES,
    VISUAL_TAGS,
)
from cutatlas.config import CURATED, Registry, Source

NAMES = json.loads(Path(__file__).with_name("characters.json").read_text(encoding="utf-8"))
TAG = re.compile(r"[\w-]{1,48}")
VER = re.compile(
    r"(?<![\d.])(?:(?:version|ver\.?|v)\s*)?(\d{1,2}\.\d{1,2})(?![\d.])"
    r"(?:\s*(?:-|–|—|~|to|up to)\s*(\d{1,2}\.\d{1,2})(?![\d.]))?",
    re.I,
)
EXTRA_NAMES = [
    r"캐릭터 (?:트레일러|플레이)\s*[-—]\s*「([^」:：]{1,26})[:：]",
    r"캐릭터 플레이 PV\s*[|丨]\s*「([^」]+)」",
    r"캐릭터 PV\s*(?:-\s*)?([가-힣A-Za-z0-9·★ ]{1,22})\s*(?:[-—:]|$)",
    r"(?:[〉】]|^이환 )\s*([가-힣A-Za-z0-9·★ ]{1,22})\s+캐릭터\s*(?:PV|애니메이션|트레일러)",
    r"Operator Story\s*\[([^:\]]+):",
    r"(?:^|[|丨])\s*Character Showcase\s*[|丨]\s*([A-Za-z .'-]{2,30})(?:[:|]|$)",
    r"(?:^|[】』])\s*([ァ-ヶー・一-龥ぁ-ん★]{1,22})\s+(?:キャラ(?:クター)?PV|キャラアニメ|エピソード)",
    r"(?:キャラ実戦紹介|キャラクタートレーラー|キャラクターPV|エピソード)(?:\s+|[|丨])([ァ-ヶー・一-龥ぁ-ん]{1,18}?)(?:$|[「|丨(])",
    r"(?:^|》|「)([一-龥·•]{2,14})」?角色(?:PV|展示|預告|预告|短片)",
    r"角色(?:展示|PV|预告|預告)\s*[—\-: ]*「?([一-龥·•]{2,15})(?:[:|丨 ]|$)",
    r"[「『]([^「『』」:：|]{1,23})[」』]\s*캐릭터\s*(?:PV|트레일러|플레이)",
    r"(?:^|[」丨|]\s*)([가-힣A-Za-z·•.0-9 ]{1,23}?)\s*캐릭터\s*(?:PV|플레이|애니메이션)",
    r"캐릭터\s*(?:소개|쇼케이스|플레이 미리보기)\s*(?:[-:丨|])\s*([^:|「」—-]{1,25})(?:\s*[-:]|$)",
    r"(?:^|[|丨]\s*)(?:NTE\s+)?([A-Za-zÀ-ž.'0-9★• -]{2,28}?)\s+(?:Character (?:Trailer|Demo|Teaser|PV)|Animated Short)",
    r"(?:Agent Combat Intel|Combat (?:Showcase|Demo)|Resonator Showcase)\s*[-:|丨]\s*([A-Za-zÀ-ž.'0-9· -]{2,35}?)(?:\s*[:|—“”\"]|$)",
    r"(?:^|[|丨]\s*)Character (?:Demo|Trailer|Teaser|PV)\s*[-:|丨]\s*[\"“]?([A-Za-zÀ-ž.'0-9· -]{2,30}?)\s*[:|]",
    r"キャラクターPV\s*[|｜]\s*「([^」:：]{1,25})」",
]
EXTRA_NAMES = [re.compile(p, re.I) for p in EXTRA_NAMES]
BAD_NAME = re.compile(
    r"^(?:all|new|every|the|short|character|official|animated|genshin impact|zenless zone zero|"
    r"wuthering waves|붕괴|원신|이환|실버 팰리스|신규|신규 캐릭터|캐릭터|전투|단편|신규 에이전트)$",
    re.I,
)


def normalize(value: str) -> str:
    return " ".join(
        unicodedata.normalize("NFKC", value).replace("\u200b", "").replace("\xad", "").split()
    )


def word(value: str) -> str:
    raw = re.escape(normalize(value)).replace(r"\ ", r"\s+")
    if len(value) == 1 and not value.isascii():
        # One-character names like 心 should only match in a delimited name slot.
        return rf"(?<![\wぁ-ヿ]){raw}(?![\wぁ-ヿ])"
    if re.fullmatch(r"[ -~]+", value):
        return rf"(?<![a-zA-Z0-9]){raw}(?![a-zA-Z0-9])"
    if re.fullmatch(r"[가-힣 ·]+", value):
        return rf"(?<![가-힣]){raw}(?![가-힣])"
    return raw


def distinct(values) -> list[str]:
    seen = set()
    result = []
    for v in values:
        if v and v.casefold() not in seen:
            result.append(v)
            seen.add(v.casefold())
    return result


def validate_patch(data: dict, *, allow_add=True) -> dict:
    allowed = {"category", "sub_type", "tags", "characters", "version"}
    if allow_add:
        allowed.update(("add_tags", "remove_tags", "add_characters"))
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError("카테고리·하위 유형·태그·캐릭터·버전만 수정할 수 있습니다.")
    if "category" in data or "sub_type" in data:
        if not isinstance(data.get("category"), str) or data.get("sub_type") not in SUBTYPES.get(
            data["category"], ()
        ):
            raise ValueError("카테고리와 일치하는 하위 유형을 함께 선택하세요.")
    if "version" in data and data["version"] is not None:
        if not isinstance(data["version"], str) or len(data["version"]) > 32:
            raise ValueError("버전은 32자 이하의 문자열입니다.")
    clean = data.copy()
    for key in ("tags", "characters", "add_tags", "remove_tags", "add_characters"):
        if key not in data:
            continue
        values = data[key]
        if (
            not isinstance(values, list)
            or len(values) > 250
            or not all(isinstance(v, str) and 0 < len(v.strip()) <= 60 for v in values)
        ):
            raise ValueError(f"{key} 항목은 1~60자 문자열 목록입니다.")
        if key.endswith("tags") and not all(TAG.fullmatch(v.strip()) for v in values):
            raise ValueError("태그는 48자 이하의 문자, 숫자, 밑줄, 하이픈을 사용할 수 있습니다.")
        clean[key] = distinct(
            normalize(v) if key.endswith("characters") else normalize(v).lower() for v in values
        )
    return clean


def apply_patch(item: dict, patch: dict) -> dict:
    result = {
        **item,
        **{
            k: v
            for k, v in patch.items()
            if k in ("category", "sub_type", "version", "tags", "characters")
        },
    }
    for key in ("tags", "characters"):
        result[key] = distinct([*result.get(key, []), *patch.get("add_" + key, [])])
    result["tags"] = [v for v in result["tags"] if v not in patch.get("remove_tags", [])]
    return result


class Classifier:
    def __init__(self, registry: Registry, overrides: Path, roster=()):
        self.registry = registry
        self.names = {}
        self.matchers = {}
        self.game_patterns = {}
        self.overrides = []
        for game in registry.games:
            self.game_patterns[game] = re.compile(
                "|".join(word(a) for a in registry.aliases(game)), re.I
            )
            self.names[game] = {
                normalize(alias).casefold(): canonical
                for canonical, aliases in NAMES.get(game, {}).items()
                for alias in [canonical, *aliases]
            }
        for game, name in roster:
            if game in self.names and len(name) > 1:
                self.names[game].setdefault(normalize(name).casefold(), name)
        for game, names in self.names.items():
            if names:
                self.matchers[game] = re.compile(
                    "|".join(word(v) for v in sorted(names, key=len, reverse=True)), re.I
                )
        if overrides.exists():
            config = json.loads(overrides.read_text(encoding="utf-8-sig"))
            for rule in config["rules"]:
                cond = rule["match"]
                if not cond or set(cond) - {
                    "youtube_id",
                    "game",
                    "source_id",
                    "title_regex",
                    "playlist_regex",
                }:
                    raise ValueError("오버라이드 match 조건을 확인하세요.")
                for k in ("title_regex", "playlist_regex"):
                    if k in cond:
                        cond[k] = re.compile(cond[k], re.I)
                self.overrides.append(
                    (cond, validate_patch(rule.get("set", {})), bool(rule.get("exclude")))
                )

    def matches(self, game: str, title: str) -> bool:
        return bool(self.game_patterns[game].search(title))

    def characters(self, game: str, title: str, category: str, extras=()) -> list[str]:
        names = self.names[game]

        def canonical(n):
            n = normalize(n).removesuffix("'s")
            if n.casefold() in names:
                return names[n.casefold()]
            n = n.strip("「」“”\"' ")
            return names.get(n.casefold(), n)

        found = [canonical(n) for n in extras]
        if game in self.matchers:
            for m in self.matchers[game].finditer(title):
                n = canonical(m[0])
                if n not in found:
                    found.append(n)
        if not found and category in {"character_pv", "combat_showcase", "animated_short"}:
            for pat in EXTRA_NAMES:
                m = pat.search(title)
                if m:
                    n = canonical(m[1])
                    if n and len(n) <= 30 and not BAD_NAME.fullmatch(n) and not self.matches(game, n):
                        found.append(n)
                        break
        return distinct(found)

    def classify(
        self, source: Source, row: dict, wiki: dict | None = None, assist=None
    ) -> tuple[dict | None, str]:
        title = normalize(row["title"])
        playlist = normalize(row.get("playlist") or "")
        game = source.game
        curated = source.tier == CURATED
        # Separators in uploads such as "All_Ultimates_Tier_List" are not word boundaries.
        context = (title + " · " + playlist if curated else title).replace("_", " ")
        if EXCLUDE.search(NO_COMMENT.sub(" ", context)):
            return None, "excluded"
        if (source.require_game or curated and not source.playlist_id) and not self.matches(game, title):
            return None, "other_game"
        if curated:
            if not self.matches(game, title) and any(
                p.search(title) for k, p in self.game_patterns.items() if k != game
            ):
                return None, "other_game"
            if CURATED_NOISE.search(NO_SUBTITLES.sub(" ", context)) or not CURATED_SIGNAL.search(title):
                return None, "unverified_motion"
        patches = []
        fields = {"youtube_id": row["youtube_id"], "game": game, "source_id": source.id}
        for cond, patch, exclude in self.overrides:
            if all(
                v.search(title if k == "title_regex" else playlist)
                if k.endswith("_regex")
                else fields[k] == v
                for k, v in cond.items()
            ):
                if exclude:
                    return None, "override_excluded"
                patches.append(patch)
        picked = None
        # Quoted titles of demos can themselves contain words like «combo» and «ultimate».
        match_title = re.sub(r"(캐릭터 (?:플레이|트레일러|PV))\s*「[^」]+」", r"\1", title)
        for text, method in [(match_title, "title"), (playlist, "playlist")]:
            if not text:
                continue
            for c, sub, pattern in PATTERNS:
                if curated and c not in (
                    "ultimate_cutscene",
                    "special_skill_cutscene",
                    "combat_showcase",
                    "story_cutscene",
                    "boss_world_cutscene",
                ):
                    continue
                if pattern.search(text):
                    if picked and sub == "promotional":
                        continue
                    picked = {"category": c, "sub_type": sub, "method": method}
                    break
            if picked and picked["sub_type"] != "promotional":
                break
        if not curated and (not picked or picked["sub_type"] == "promotional"):
            if game in self.matchers and any(
                re.match(r"\s*['’」』]?\s*(?:trailer|PV)\b", title[m.end() :], re.I)
                for m in self.matchers[game].finditer(title)
            ):
                picked = {"category": "character_pv", "sub_type": "trailer", "method": "title"}
        if any("category" in patch for patch in patches):
            picked = {"method": "override"}
        if not picked and assist and not curated:
            if prediction := assist(game, title, playlist):
                picked = {**prediction, "method": "llm"}
        if not picked:
            return None, "unclassified"
        wiki = wiki or {}
        ver = VER.search(title)
        tags = [k for k, (_, pat) in VISUAL_TAGS.items() if re.search(pat, title, re.I)]
        version = (ver[1] + "–" + ver[2] if ver[2] else ver[1]) if ver else None
        item = {"version": wiki.get("version") or version, "characters": [], "tags": [], **picked}
        category = next(
            (p["category"] for p in reversed(patches) if "category" in p), item.get("category")
        )
        item["characters"] = self.characters(
            game, title, category, [*wiki.get("characters", []), *item["characters"]]
        )
        item["tags"] = distinct([*tags, *item["tags"]])
        for patch in patches:
            item = apply_patch(item, patch)
            item["method"] = "override"
        return item, "accepted"
