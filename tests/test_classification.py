import json

import pytest
from conftest import VID, row

from classifier.assist import Assistant
from classifier.engine import Classifier, validate_patch
from classifier.taxonomy import SUBTYPES, VISUAL_TAGS
from cutatlas.config import CURATED, OFFICIAL


def test_registry_is_extensible_and_separated(reg):
    assert "HonkaiStarRail" in reg.aliases("hsr")
    assert "퍼니싱: 그레이븐" in reg.aliases("pgr")
    assert "실버팰리스" in reg.aliases("silver")
    assert len(reg.games) >= 9
    for game in ("genshin", "hsr", "wuwa", "zzz", "endfield", "nte", "promilia", "pgr", "silver"):
        official = reg.select(games=[game], tiers=[OFFICIAL])
        assert {"KR", "EN", "JP", "CN"} <= {s.locale for s in official if not s.playlist_id}
        community = reg.select(games=[game], tiers=[CURATED])
        assert community and not ({s.channel_id for s in official} & {s.channel_id for s in community})
        assert all(s.playlist_id or s.require_game for s in community)
    assert len(SUBTYPES) == 9
    assert len(VISUAL_TAGS) >= 9


@pytest.mark.parametrize(
    "key,title,playlist,category,sub",
    [
        ("genshin.kr", "라이덴 쇼군 원소폭발", "", "ultimate_cutscene", "elemental_burst"),
        (
            "genshin.noxxis",
            "Raiden Shogun Burst Animation | Genshin Impact",
            "",
            "ultimate_cutscene",
            "elemental_burst",
        ),
        ("wuwa.elehayym", "금희 공명해방 모션", "", "ultimate_cutscene", "resonance_liberation"),
        ("wuwa.elehayym", "Jinhsi Forte Animation", "", "special_skill_cutscene", "forte"),
        ("hsr.en", "Acheron Ultimate Animation 3.2", "", "ultimate_cutscene", "finisher"),
        ("wuwa.kr", "기염 공명해방", "", "ultimate_cutscene", "resonance_liberation"),
        ("wuwa.en", "Jinhsi Forte Circuit Motion", "", "special_skill_cutscene", "forte"),
        ("zzz.jp", "キャラクター EXスキル", "", "special_skill_cutscene", "ex_skill"),
        ("zzz.en", "Evelyn EX Special Attack", "", "special_skill_cutscene", "ex_skill"),
        ("zzz.kr", "연계기 콤보 모음", "", "special_skill_cutscene", "chain_combo"),
        ("endfield.combat", "Operator Combat Demo: Perlica", "", "combat_showcase", "moveset"),
        ("pgr.en", "Final Boss Fight", "", "combat_showcase", "boss_fight"),
        ("nte.cn", "《異環》劇情過場｜廣場", "", "story_cutscene", "in_game"),
        ("genshin.en", "Archon Quest Cutscene", "", "story_cutscene", "main_story"),
        ("silver.kr", "서브 스토리 컷신", "", "story_cutscene", "side_story"),
        ("hsr.kr", "별빛", "단편 애니메이션", "animated_short", "animated_short"),
        ("promilia.en", "2D Animated Short", "", "animated_short", "short_2d"),
        ("wuwa.jp", "『鳴潮』キャラクターPV丨長離", "", "character_pv", "trailer"),
        ("genshin.cn", "角色预告——「冰」", "", "character_pv", "teaser"),
        ("genshin.en", "Version 5.2 Trailer", "", "version_pv", "update"),
        ("silver.en", "CBT 2 Gameplay Trailer", "", "version_pv", "beta"),
        ("silver.kr", "정식 출시 PV", "", "version_pv", "launch"),
        ("hsr.en", "Boss Phase Transition Animation", "", "boss_world_cutscene", "phase_transition"),
        ("hsr.kr", "맵 기믹 연출", "", "boss_world_cutscene", "world_mechanism"),
        ("zzz.kr", "콜라보 PV", "", "event_collab_pv", "collaboration"),
        ("hsr.trailers", "Castorice Trailer — Epitaph", "Character Trailer", "character_pv", "trailer"),
        (
            "wuwa.showcase",
            "Resonator Showcase | Xiangli Yao — THE ULTIMATE TRUTH",
            "Resonator Showcase",
            "character_pv",
            "demo",
        ),
        (
            "zzz.kr-play",
            "남궁우 캐릭터 플레이 「풀 콤보 엔젤」 | 젠레스 존 제로",
            "",
            "character_pv",
            "demo",
        ),
        (
            "zzz.elehayym",
            "Zenless Zone Zero 3.4 | All 65 Characters Battle Intros",
            "",
            "combat_showcase",
            "battle_intro",
        ),
        (
            "silver.corner",
            "All 14 Characters Execution Moves Showcase - Silver Palace (CBT 2)",
            "",
            "special_skill_cutscene",
            "execution",
        ),
        (
            "hsr.elehayym",
            "All Character Enhanced Skills (1.0 - 3.1) | Honkai: Star Rail",
            "",
            "special_skill_cutscene",
            "enhanced_skill",
        ),
        ("endfield.kr", "오퍼레이터 스토리 [케르: 새로운 여정]", "", "character_pv", "episode"),
        ("endfield.jp", "オペレーターファイル [リーノ：心と星の焦点]", "", "character_pv", "episode"),
        ("endfield.cn", "幹員敘事 「明河：歸客」", "", "character_pv", "episode"),
        ("promilia.cn", "《藍色星原：旅謠》源千代PV | 此身此刃", "", "character_pv", "trailer"),
        ("pgr.jp", "新章【明日に響く産声を】予告PV", "", "version_pv", "update"),
        ("nte.jp", "【NTE】ゲーム内CG動画｜心の逆映", "", "story_cutscene", "in_game"),
        (
            "hsr.ryu",
            "【崩壊スターレイル】Ver 1.0 - 4.7 全ムービーまとめ【メインストーリー】",
            "",
            "story_cutscene",
            "compilation",
        ),
        ("silver.jp", "『白銀の城』|「二分法テスト」ゲームプレイPV", "", "combat_showcase", "gameplay"),
        (
            "genshin.elehayym",
            "Eula (No Team) Vs The Knave Boss | Genshin Impact",
            "",
            "combat_showcase",
            "boss_fight",
        ),
    ],
)
def test_specific_language_rules(paths, reg, key, title, playlist, category, sub):
    value, reason = Classifier(reg, paths.rules).classify(
        reg.sources[key], row(title, playlist=playlist)
    )
    assert reason == "accepted"
    assert (value["category"], value["sub_type"]) == (category, sub)


@pytest.mark.parametrize(
    "bad",
    [
        "Animator Reacts to All Ultimates",
        "Reacting to Genshin Cutscenes",
        "Full movie WITH COMMENTARY",
        "All Ultimates TIER-LIST",
        "Top 5 Ultimate Animations",
        "The Ultimate Guide",
        "Reaction | Character PV",
        "궁극기 모음 리액션",
        "캐릭터 PV 해설",
        "필살기 티어표",
        "角色PV反应",
        "実況 攻略 カットシーン",
        "Ver.3.4 予告番組",
        "【原神ラジオ】テイワット放送局 Ver.7.2",
        "新版本前瞻預告",
        "Ver.3.2 特別番組",
        "Version 4.0 Update Preview",
        "Version 7.2 Events Overview",
        "캐릭터 PV 제작기",
        "Official Livestream Trailer",
        "Streamer watches all cutscenes",
        "Ranking All Cutscenes",
        "【解説】キャラクターPV",
        "Gameplay Commentary!",
        "A Creator's Live Reaction: Character Teaser",
        "Ver 3.6 Best Build Guide",
        "Ultimate Animations with narration",
        "All Ultimates | Facecam",
        "Character PV with a commentator",
        "필살기 연출 실황",
        "캐릭터 애니메이션 비하인드",
        "角色PV吐槽",
        "キャラクターPV 同時視聴",
        "Galaxy Store 액세서리 에디션 PV",
        "First time watching All Ultimates",
        "All Ultimate Animations with voice-over",
        "All Ultimates from Worst to Best",
        "콜라보 하이라이트 영상",
        "캐릭터 PV 코멘타리",
        "All Ultimates | Live reactions and thoughts",
        "All Ultimates | My Commentary Track",
        "All_Ultimates_Tier_List",
        "원신 필살기 모음 | 스트리머 감상",
        "원신 궁극기 랭킹",
        "角色PV直播切片",
        "【同時視聴】全キャラ必殺技",
    ],
)
def test_policy_precedes_rules_and_llm(paths, reg, bad):
    paths.rules.write_text(
        json.dumps(
            {
                "rules": [
                    {"match": {"game": "genshin"}, "set": {"category": "version_pv", "sub_type": "beta"}}
                ]
            }
        )
    )
    for key in ("genshin.en", "genshin.noxxis"):
        result, reason = Classifier(reg, paths.rules).classify(
            reg.sources[key], row(bad), assist=lambda *_: pytest.fail()
        )
        assert result is None and reason == "excluded"


def test_multigame_channel_and_positive_evidence(paths, reg):
    engine = Classifier(reg, paths.rules)

    def run(key, title):
        return engine.classify(reg.sources[key], row(title))

    assert run("hsr.meloo", "Silver Palace - All Characters Ultimates")[1] == "other_game"
    assert run("hsr.meloo", "Honkai: Star Rail Top 10 Ultimates")[0] is None
    assert run("hsr.elehayym", "Honkai Star Rail 2.7 Idle Animations")[0] is None
    assert run("wuwa.skills", "[JP+SUB] Wuthering Waves Resonator Combat Showcase | Lynae")[0] is None
    assert (
        run("hsr.elehayym", "All Character Ultimates (1.0 - 3.4) | Honkai Star Rail")[0]["version"]
        == "1.0–3.4"
    )
    for word in (
        "no commentary",
        "without commentary",
        "no voice-over",
        "No Commentary",
        "実況なし",
        "无解说",
        "노코멘트",
    ):
        r, _ = run("hsr.meloo", "Honkai: Star Rail 2.1 All Ultimate Animations | " + word)
        assert (r["version"], r["sub_type"]) == ("2.1", "compilation")


@pytest.mark.parametrize(
    "suffix",
    [
        "with subtitles",
        "English Subbed",
        "[EN Subs]",
        "자막 포함",
        "일본어 자막",
        "有字幕",
        "字幕版",
    ],
)
def test_curated_subtitle_edits_are_filtered(paths, reg, suffix):
    item, reason = Classifier(reg, paths.rules).classify(
        reg.sources["hsr.meloo"], row("Honkai Star Rail All Ultimates | " + suffix)
    )
    assert item is None and reason == "unverified_motion"


def test_community_playlist_and_clean_labels(paths, reg):
    engine = Classifier(reg, paths.rules)
    s = reg.sources["genshin.noxxis"]
    for title in (
        "All Cutscenes - No Subtitles",
        "All Ultimates | No Commentary / No Subs",
        "원신 무자막 무해설 궁극기 모음",
        "全キャラ必殺技 字幕なし",
        "全角色大招 無字幕",
    ):
        value, _ = engine.classify(s, row(title))
        assert value
    value, reason = engine.classify(s, row("All Ultimates", playlist="My Reactions"))
    assert value is None and reason == "excluded"
    value, _ = engine.classify(reg.sources["promilia.en"], row("Teaser PV (Official EN Subtitles)"))
    assert value["category"] == "version_pv"


def test_boss_fight_indexes_both_characters(paths, reg):
    engine = Classifier(reg, paths.rules)
    value, _ = engine.classify(
        reg.sources["genshin.bursts"],
        row("Genshin Impact - Scaramouche Boss Fight (Scaramouche vs Aether)"),
    )
    assert value["characters"] == ["스카라무슈", "아이테르"]
    value, _ = engine.classify(
        reg.sources["pgr.shiro"], row("Punishing: Gray Raven Hanying VS Fushen Boss Fight")
    )
    assert value["characters"] == ["한영", "Fushen"]


@pytest.mark.parametrize(
    "title,key,expected",
    [
        ("원신 | 신규 캐릭터 플레이-「데히야: 빛나는 화염 사자」", "genshin.kr", "데히야"),
        ("〈붕괴: 스타레일〉 제레 캐릭터 PV——「평온한 밤」", "hsr.kr", "제레"),
        ("NTE Akane Rin Character PV | Letters to Me", "nte.en", "아카네 린"),
        ("Arknights: Endfield Operator Story [Tangtang: Supreme Chief]", "endfield.en", "탕탕"),
        ("《明日方舟：終末地》幹員戰鬥演示 - 湯湯", "endfield.cn", "탕탕"),
        ("オペレーター戦闘紹介 - タンタン", "endfield.jp", "탕탕"),
        ("NTE Combat Showcase丨Hotori", "nte.en", "호토리"),
        ("《絕區零》挽晝動畫短片｜最後的旅途", "zzz.cn", "태양을 가져온 자"),
        ("【NTE】イェルム キャラPV｜仲直りしよう", "nte.jp", "엘림"),
        ("《絕區零》希格莉德角色PV｜彩虹希莉", "zzz.cn", "시그리드"),
        ("『鳴潮』キャラクターPV丨心丨遠のく微睡み", "wuwa.jp", "여우의 별자리"),
        ("【崩壊：スターレイル】緋英 キャラクターPV 「彼女の日常」", "hsr.jp", "에바네시아"),
        ('Character Demo - "Raiden Shogun: Judgment" | Genshin Impact', "genshin.en", "라이덴 쇼군"),
        (
            "오피 & 「도깨비불」 캐릭터 플레이 「과열된 총열」 | 젠레스 존 제로",
            "zzz.kr",
            "오피 & 도깨비불",
        ),
        ("「명일방주: 엔드필드」 오퍼레이터 전투 시연 - 케르", "endfield.kr", "케르"),
        ("Arknights: Endfield Operator Combat Demo: Kay", "endfield.en", "케르"),
        ("【崩壊：スターレイル】 Robin • Summeretto Character Trailer", "hsr.en", "로빈•서머레토"),
    ],
)
def test_names_not_subtitles(paths, reg, title, key, expected):
    assert Classifier(reg, paths.rules).classify(reg.sources[key], row(title))[0]["characters"] == [
        expected
    ]


def test_tags_and_override(paths, reg):
    paths.rules.write_text(
        json.dumps(
            {
                "rules": [
                    {
                        "match": {"game": "wuwa", "title_regex": "Liberation", "youtube_id": VID},
                        "set": {
                            "add_tags": ["camera_orbit", "cel_shading"],
                            "version": "4.1",
                            "add_characters": ["테스트"],
                        },
                    }
                ]
            }
        )
    )
    result, _ = Classifier(reg, paths.rules).classify(
        reg.sources["wuwa.en"], row("Resonance Liberation in Slow Motion with Impact Frames")
    )
    assert result["tags"] == ["impact_frames", "slow_motion", "camera_orbit", "cel_shading"]
    assert result["version"] == "4.1" and result["characters"] == ["테스트"]
    with pytest.raises(ValueError):
        validate_patch({"source_tier": "official"})
    with pytest.raises(ValueError):
        validate_patch({"category": "character_pv", "sub_type": "finisher"})


def test_llm_is_opt_in_bounded_and_cached(monkeypatch, paths, reg):
    calls = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "category": "animated_short",
                                    "sub_type": "short_2d",
                                    "tags": ["sakuga"],
                                }
                            )
                        }
                    }
                ]
            }

    def complete(*args, **kw):
        calls.append(kw)
        return Response()

    monkeypatch.setattr("classifier.assist.requests.post", complete)
    engine = Classifier(reg, paths.rules)
    example = row("Unusual title")
    assert engine.classify(reg.sources["hsr.en"], example)[0] is None
    assistant = Assistant(paths, 1)
    for _ in range(2):
        predicted, _ = engine.classify(reg.sources["hsr.en"], example, assist=assistant)
        assert predicted["method"] == "llm" and predicted["tags"] == ["sakuga"]
    assert assistant("hsr", "Another one", "") is None
    assert len(calls) == 1
    from collector.indexer import ingest, reclassify
    from cutatlas.db import db, get_video

    assert ingest(paths, reg.sources["hsr.en"], [example], 0, engine, assistant)["accepted"] == 1
    assert reclassify(paths) == 1
    with db(paths) as cx:
        assert get_video(cx, VID)["method"] == "llm"
    assert len(calls) == 1
