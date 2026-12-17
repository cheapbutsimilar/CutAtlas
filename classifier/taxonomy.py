"""Ordered title rules. Earlier, more specific motion beats win over generic trailers."""

import re

CATEGORIES = {
    "ultimate_cutscene": "궁극기 · 필살기",
    "special_skill_cutscene": "특수 스킬 · 연계기",
    "combat_showcase": "전투 쇼케이스",
    "story_cutscene": "스토리 컷신",
    "animated_short": "단편 애니메이션",
    "character_pv": "캐릭터 PV",
    "version_pv": "버전 · 출시 PV",
    "boss_world_cutscene": "보스 · 월드 연출",
    "event_collab_pv": "이벤트 · 콜라보",
}
VISUAL_TAGS = {
    "flying_sword": ("비검", r"flying swords?|sword rain|비검|검우|飞剑|飛剣|飛劍"),
    "sakuga": ("작화", r"\bsakuga\b|작화|神作画|神作畫"),
    "impact_frames": ("임팩트 프레임", r"impact[ _-]?frames?|임팩트 프레임|冲击帧|衝撃フレーム"),
    "cel_shading": ("셀 셰이딩", r"cel[ _-]?shad(?:ing|ed)|셀[ ]?셰이딩|セルルック|赛璐璐"),
    "2d_3d_hybrid": ("2D·3D 혼합", r"2d\s*(?:[/×x+&~-]|and|와)\s*3d|3d\s*[/×x+&~-]\s*2d|二维三维"),
    "slow_motion": ("슬로 모션", r"slow[ _-]?mo(?:tion)?\b|슬로[우 ]*모션|慢动作|慢動作|スロー再生"),
    "camera_orbit": (
        "카메라 회전",
        r"camera[ _-]?orbit|orbit(?:ing)? camera|카메라 (?:회전|오빗)|环绕镜头|回り込み",
    ),
    "domain_expansion": ("영역 전개", r"domain[ _-]?expansion|영역[ ]?전개|領域展開|领域展开"),
    "color_inversion": (
        "색 반전",
        r"colou?r[ _-]?invers(?:ion|e)|inverted colou?rs?|색(?:상)? 반전|反転色|反色",
    ),
    "match_cut": ("매치 컷", r"match[ _-]?cut|매치[ ]?컷|マッチカット"),
    "long_take": ("롱 테이크", r"long[ _-]?take|one[ _-]?shot camera|롱[ ]?테이크|一镜到底"),
    "speed_ramp": ("속도 변화", r"speed[ _-]?ramp|스피드[ ]?램프|变速运镜"),
    "split_screen": ("분할 화면", r"split[ _-]?screen|분할 화면|화면 분할|分屏"),
    "hud_free": ("HUD 없음", r"\b(?:no (?:hud|ui)|hud[ -]?less|without (?:hud|ui))\b|UI 제거|無UI|无UI"),
    "transformation": ("변신", r"\btransformations?\b|変身|변신|变身|變身"),
    "bullet_rain": ("탄막", r"rain of bullets|bullet rain|탄막|弾幕|彈幕|弹幕演出"),
    "perfect_parry": (
        "저스트 패링",
        r"\bperfect (?:parry|counter)\b|저스트 패링|ジャストパリィ|完美弹反",
    ),
    "quick_swap": ("교대 연출", r"\bquick[ -]?swap\b|교대 모션|交代演出|切人连招"),
    "execution": (
        "처형 연출",
        r"\b(?:execution moves?|special execution)\b|처형 모션|処刑演出|处决动画",
    ),
    "clean_audio": (
        "스킬 효과음",
        r"\bskill(?:s)? sfx\b|\bresonance liberation \(?sfx\b|스킬 효과음|技能音效",
    ),
}
# Strip only explicit negative disclosures before checking the deny list.
NO_COMMENT = re.compile(
    r"\b(?:no|without|zero|non)[\s_-]+(?:voice\s*)?(?:commentary|comments?|reactions?|talking|narration|voice[ -]?over)\b"
    r"|노\s*코멘터?리|노\s*코멘트|무해설|해설\s*없[이음]|无解说|無解說|実況(?:なし|無し)|解説(?:なし|無し)|無実況|純享|纯享",
    re.I,
)
NO_SUBTITLES = re.compile(
    r"\b(?:(?:no|without)[\s-]+(?:subs?|subtitles?|captions?)|unsubbed|subtitle[- ]?free)\b"
    r"|무\s*자막|자막\s*없[이음는]|[无無]字幕|字幕(?:なし|無し)",
    re.I,
)
EXCLUDE = re.compile(
    r"\b(?:react(?:s|ed|ing|ion|ions)?|commentar(?:y|ies)|review(?:s|ing)?|tier[\s_-]*(?:list|maker|ranking)?s?|"
    r"rank(?:s|ing|ed|ings)?|top\s*[-#]?\s*\d+|explained|explains?|breakdown|analysis|analy[sz](?:e|ing)|my thoughts|"
    r"guide[s]?|podcast|interviews?|tips|tricks|talking|stream(?:er|ing)?|live[\s-]?stream|watchalong|"
    r"special program|voice actors?|va greetings?|behind the scenes|making[- ]of|developer(?:s| talk)?|"
    r"builds?|should you pull|gacha pulls?|summons?|unbox(?:ing)?|highlights? reaction|opinions?|"
    r"how to|fan[\s-]?made|amv|meme[s]?|leaks?|vtuber|vlog|asmr|ost|soundtrack|concert|bgm|"
    r"events? overview|update preview|geographic preview|patch notes|roundup|first impressions?|"
    r"chatting|discussion|reactor|watch party|recap|reviewer|stream highlights|unboxing|reaction mashup)\b"
    r"|\b(?:reactors?|reactions? compilation|narration|commentating|commentator|face[ -]?cam|watches|"
    r"power ranking|tiered|hot takes?|character analysis|pull value|damage test|dps check|merchandise|merch)\b"
    r"|\b(?:first time (?:seeing|watching|reacting)|watch(?:ing)? for the first time|voice[ -]?over|"
    r"live comments?|my take on|reaction[\s_-]*video|commented gameplay|trailer talk|rated worst to best|"
    r"worst to best|best to worst|making a tierlist|watch with me)\b"
    r"|처음[ ]?보는[ ]?(?:궁극기|컷신|캐릭터)|첫[ ]?감상|코멘터리|코멘타리|하이라이트 영상|오프라인 이벤트 영상|"
    r"컬렉터즈 에디션|액세서리 에디션 특별 영상|聯動回顧|联动回顾|同時試聴|初見の反応|初見プレイ|実況プレイ"
    r"|리액트|티어\s*리스트|해석 영상|실황|수다|주관적|잡담|비하인드|성능 평가|현장 영상|굿즈|액세서리 에디션 PV|랭킹|스트리머|直播切片"
    r"|製作秘話|制作秘話|生配信|同時視聴|雑談|コンサートPV|テーマ曲PV|角色曲PV|幕後創作|幕后花絮|解讀|解读|吐槽|盤點|盘点|强度榜|強度榜|排行榜"
    r"|(?:^|\s)EP\s*(?:[|丨:]|$)|アップデート情報|特番|特別番組|予告番組|ラジオ|放送局|番組情報|イッテ星穹|先取り情報"
    r"|活動匯總|活动汇总|版本前瞻|活动回顾|活動回顧|旅行手冊|前瞻節目|前瞻节目|이벤트 정리|현장 스케치|스케치 영상"
    r"|리[액엑]션|반응|감상평|리뷰|해설|코멘터리|티어|등급표|순위|총정리|요약|공략|분석|가이드|인터뷰|"
    r"특별\s*방송|프리뷰\s*(?:방송|스트림)|업데이트 정보|제작기|성우|공식 음원|은하탐구생활|데인 여담|뽑기|"
    r"リアクション|リアクト|反応|解説|実況|生放送|ランキング|評価|考察|ガイド|インタビュー|声優|"
    r"反應|反应|解说|解說|实况|實況|排行|評測|评测|攻略|讲解|講解|前瞻直播|访谈|訪談|聲優|声优|"
    r"keeping up with star rail|collected miscellany|走近星穹|拾枝杂谈",
    re.I,
)
CURATED_NOISE = re.compile(
    r"\b(?:idle|wallpapers?|voice[ -]?lines?|outfits?|menus?|stickers?|skins?|pulls?|gacha|emotes?|"
    r"unboxing|comparison|tier|subtitles? added|exploration|collectibles?|trailer|teaser|pv)\b"
    r"|\b(?:subs?|subtitles?|subbed|captions?|hard[ -]?subs?)\b|\b(?:eng?(?:lish)?|jp|kr|cn)[ -]?(?:subs?|subtitles?)\b"
    r"|뽑기|대기 모션|보이스|비교|자막|待機|ボイス|字幕|语音|語音|抽卡",
    re.I,
)
CURATED_SIGNAL = re.compile(
    r"cut[ -]?scenes?|cinematics?|game movie|story movie|all bosses|boss (?:fight|battle|phase)|"
    r"ultimat(?:e|es)|elemental burst|burst (?:animation|cinematic|compilation)|resonance liberation|forte (?:circuit|animation|showcase)|chain attacks?|combo|ex special|skills?|"
    r"movesets?|combat (?:showcase|demo)|(?:action|gameplay|boss) showcase|no hit|all characters? (?:gameplay|animations?)|"
    r"\b(?:vs\.?|versus)\s+[^|]{1,50}\bboss\b|"
    r"execution moves?|special execution|battle intros?|attack animations?|gameplay & animations?|"
    r"phase (?:transition|change|shift)|boss (?:cinematic|intro|entrance|transformation)|world (?:mechanic|transition)|map gimmick|"
    r"원소\s*폭발|맵 기믹|보스 (?:연출|등장)|페이즈 전환|元素爆[発發发]|スキル|"
    r"필살기|궁극기|공명\s*해방|연계기|공명\s*회로|전투 모션|스킬|컷[신씬]|보스전|ムービー|カットシーン|必殺|奥義|"
    r"共鳴解放|战斗演示|戰鬥演示|过场|過場|大招|终结技|終結技|连携技",
    re.I,
)

# Each (category, subtype) is also a valid manual/model annotation.
RULES = [
    (
        "boss_world_cutscene",
        "phase_transition",
        r"phase (?:\d+ (?:cut|transition)|change|transition|shift)|boss transform|페이즈 (?:전환|변화)|보스 변신|转阶段|轉階段|形態移行",
    ),
    (
        "boss_world_cutscene",
        "boss_cinematic",
        r"boss(?:es)? (?:intro|entrance|(?:full )?cutscene|cinematic)|boss fight (?:full |complete |ending )?cutscene|보스 (?:등장|연출|컷신)|ボス登場|boss出场",
    ),
    (
        "boss_world_cutscene",
        "world_mechanism",
        r"world (?:mechanic|transition)|map (?:gimmick|mechanism|transformation)|environment(?:al)? (?:puzzle|transition)|맵 기믹|월드 연출|机关演出|場景機關|ギミック演出",
    ),
    (
        "ultimate_cutscene",
        "compilation",
        r"(?:\ball\b|\bevery\b|compilation|모든|전 캐릭터|全角色|全キャラ).{0,50}(?:ultimates?|elemental bursts?|resonance liberation|궁극기|필살기|必殺|大招)|(?:ultimates?|궁극기|필살기|必殺技|大招).{0,34}(?:모음|합본|compilation|集锦|まとめ|合集)",
    ),
    ("ultimate_cutscene", "resonance_liberation", r"resonance liberation|공명\s*해방|共[鸣鳴]解放"),
    (
        "ultimate_cutscene",
        "elemental_burst",
        r"elemental bursts?|\bburst (?:animations?|cinematic|compilation)|원소\s*폭발|元素爆[発發发]",
    ),
    (
        "ultimate_cutscene",
        "finisher",
        r"\b(?:ultimates?(?!\s+(?:truth|guide|test|challenge|theory|treasure|trick|rappa))|ulti animation|ultimate attacks?|finishers?|signature moves?)\b|궁극기|필살기|종결기|必殺技?|終結技|终结技|必杀|大招|奥義|絶技",
    ),
    ("special_skill_cutscene", "forte", r"\bforte(?: circuit)?\b|공명 회로|共鸣回路|共鳴回路"),
    (
        "special_skill_cutscene",
        "execution",
        r"execution moves?|special execution|처형 모션|処刑演出|处决动画",
    ),
    (
        "special_skill_cutscene",
        "enhanced_skill",
        r"enhanced skills?|강화 스킬|강화 전투 스킬|強化スキル|强化战技|強化戰技",
    ),
    (
        "special_skill_cutscene",
        "ex_skill",
        r"\bex[ -]?(?:special|skill)|강화 특수|EXスキル|强化特殊技|強化特殊技",
    ),
    (
        "special_skill_cutscene",
        "chain_combo",
        r"chain attacks?|\bcombo(?:s| skill)?\b|follow.up attack|연계기|콤보|추가 공격|連携|连携|連攜|追[加撃]攻撃|连招",
    ),
    (
        "special_skill_cutscene",
        "skill_motion",
        r"elemental skill|resonance skill|special skills?|\bskills? (?:showcase|(?:& )?animations?|sfx|demo|& weapons showcase)|attack animations?|스킬|원소 전투|전투 기술|공명 스킬|技能演[示出]|スキル",
    ),
    ("combat_showcase", "battle_intro", r"battle intros?|전투 진입 연출|戦闘開始演出|入场动画|入場動畫"),
    ("combat_showcase", "moveset", r"共鳴者実戦トレーラー|boss showcase|gameplay & animations?"),
    (
        "combat_showcase",
        "boss_fight",
        r"boss (?:fight|battle)|all bosses|no[- ]hit|\b(?:vs\.?|versus)\s+[^|]{1,50}\bboss\b|보스전|보스 전투|ボス戦|首领战|首領戰",
    ),
    ("animated_short", "short_2d", r"2d[ -]?(?:animated|animation|단편|애니)|手绘动画|手繪動畫"),
    (
        "animated_short",
        "short_3d",
        r"3d[ -]?(?:animated|animation|단편|애니)|cg (?:animated|animation|short film)|3DCG",
    ),
    (
        "animated_short",
        "special_film",
        r"cinematic short|bonus story short|特別劇情短片|아트 애니메이션|스토리 애니메이션|오프닝 애니메이션|코팅 테마 애니메이션|開場動畫|オープニング映像|アニメPV|animation concept trailer|原創動畫•概念PV",
    ),
    (
        "animated_short",
        "special_film",
        r"special (?:film|animation|movie)|opening animation|short film|스페셜 필름|특별 애니|特别动画|特別動畫|スペシャルアニメ",
    ),
    (
        "animated_short",
        "animated_short",
        r"animated shorts?|short animation|animation short|story animation|theme animation|short anime|애니메이션 단편|단편 애니|숏애니|캐릭터 애니메이션|애니메이션$|アニメーション|ショートアニメ|短編アニメ|キャラアニメ|动画短片|動畫短片|角色短片|短篇動畫|动画短剧|動畫短劇",
    ),
    (
        "story_cutscene",
        "compilation",
        r"all (?:.{0,35} )?cut[ -]?scenes|cut[ -]?scenes (?:complete )?compilation|(?:game|story) movie|컷[신씬] 모음|ムービーまとめ|过场合集|過場合集",
    ),
    (
        "story_cutscene",
        "side_story",
        r"side (?:story|quest)|story quest|companion mission|서브 스토리|전설 임무|동행 임무|支线|支線|サブストーリー",
    ),
    (
        "story_cutscene",
        "main_story",
        r"archon quest|trailblaze mission|main (?:quest|story)|main story|chapter .{1,8} act|메인 (?:스토리|임무)|마신 임무|개척 임무|主线|主線|メインストーリー|魔神任務",
    ),
    (
        "story_cutscene",
        "in_game",
        r"cut[ -]?scene|story cinematic|opening cinematic|cinematic scene|컷[신씬]|인게임 (?:연출|CG)|ゲーム内CG動画|ムービー|カットシーン|过场|過場|剧情动画|劇情動畫",
    ),
    (
        "event_collab_pv",
        "collaboration",
        r"collab(?:oration)?\b|crossover|콜라보|컬래버|콜라보레이션|コラボ|联动|聯動|合作宣傳",
    ),
    (
        "event_collab_pv",
        "event",
        r"summer trailer|여름 트레일러|夏イベント|夏日Trailer|호요랜드|전시회 PV|Cafe in Seoul",
    ),
    (
        "event_collab_pv",
        "event",
        r"(?:event|festival|anniversary|lantern rite) (?:pv|trailer|teaser|video|promotional)|(?:이벤트|기념|축제) (?:PV|영상|트레일러)|イベントPV|周年(?:庆|慶|pv)|活动PV|活動PV|(?:tga|gamescom|sgf).{0,24}(?:trailer|PV|영상|預告|预告|トレーラー)",
    ),
    (
        "character_pv",
        "outfit",
        r"outfit (?:pv|teaser|trailer|showcase)|coating (?:pv|showcase)|코스튬 (?:PV|영상|트레일러)|코팅 PV|涂装PV|塗裝(?:印象)?PV|塗装(?:イメージ)?PV|衣装PV|服飾PV|コスチューム",
    ),
    (
        "character_pv",
        "episode",
        r"character (?:anecdote|episode)|operator story|myriad celestia|character story|캐릭터 에피소드|별무리 기행|천외 위성|캐릭터 스토리|오퍼레이터 스토리|幹員敘事|干员叙事|オペレーターファイル|千の星を巡る紀行|千星紀遊|角色逸闻|角色逸聞|イッテ星穹|エピソード",
    ),
    (
        "character_pv",
        "teaser",
        r"(?:character|agent) teaser|캐릭터 티저|角色预告|角色預告|キャラクターティザー|キャラクター予告",
    ),
    (
        "combat_showcase",
        "moveset",
        r"move[ -]?sets?|combat (?:showcase|demo|intel)|skillset|battle demonstration|전투 (?:정보|모션|시연|쇼케이스)|战斗演示|戰鬥演示|战斗展示|戰鬥展示|戦闘紹介|戦闘デモ",
    ),
    (
        "character_pv",
        "demo",
        r"(?:character|agent|resonator|operator) (?:demo|showcase|highlight|play)|캐릭터 (?:플레이|쇼케이스|시연)|공명자 쇼케이스|角色演示|角色展示|キャラクター実戦|実戦紹介",
    ),
    ("character_pv", "trailer", r"(?:機体|隊員)紹介PV|共[鳴鸣]者「[^」]+」PV"),
    (
        "character_pv",
        "trailer",
        r"(?:character|agent|operator|construct|resonator|member introduction)\s*(?:pv|trailer|intro)|캐릭터\s*(?:PV|트레일러|소개)|공명자 (?:PV|트레일러)|角色\s*(?:PV|宣传|宣傳|展示|介紹|介绍)|キャラ(?:クター)?(?:紹介|実装|PV|トレーラー)|人物PV|エージェントPV",
    ),
    (
        "version_pv",
        "beta",
        r"\bcbt\s*\d*|beta test|closed beta|베타 (?:테스트|트레일러)|βテスト|封闭测试|封閉測試",
    ),
    (
        "version_pv",
        "beta",
        r"(?:동일률|이분법) 테스트.*트레일러|(?:同一律|二分法)(?:テスト|測試|测试)」?PV",
    ),
    (
        "version_pv",
        "launch",
        r"steam (?:release announcement|버전 출시일)|Steam版|リリース予告PV|事前登録受付中PV|公測預告|pre-registration pv",
    ),
    (
        "version_pv",
        "launch",
        r"launch (?:trailer|pv)|release trailer|정식 출시|런칭|론칭|公测pv|公測pv|正式リリース|リリースPV",
    ),
    (
        "version_pv",
        "update",
        r"(?:version|ver\.?)\s*(?:[0-9]+\.[0-9]+|luna|pv|trailer)|버전\s*(?:PV|트레일러)|バージョン.{0,16}(?:PV|予告)|版本.{0,20}(?:PV|预告|預告)",
    ),
    ("version_pv", "update", r"버전 예고 PV|新章.*(?:予告|プロローグ)PV|預告PV|予告PV"),
    (
        "combat_showcase",
        "gameplay",
        r"game[ -]?play|in.game (?:footage|demo|showcase)|실제 플레이|인게임 (?:전투|실기)|게임 플레이|실기 영상|게임플레이|实机|實機|プレイ映像|プレイ動画|ゲームプレイPV",
    ),
    (
        "event_collab_pv",
        "special_video",
        r"special (?:video|trailer|pv)|기념 영상|특별 영상|스페셜 (?:영상|트레일러|PV)|特別PV|特別映像|特别视频|特別影片|スペシャル映像|improv tour trailer|即興巡演|즉흥 순회공연|即興芝居PV",
    ),
    (
        "version_pv",
        "reveal",
        r"reveal trailer|announcement trailer|first (?:trailer|pv)|official trailer|공식 트레일러|首曝|初公開",
    ),
    (
        "version_pv",
        "story_promo",
        r"story (?:teaser|trailer|promotional)|lore trailer|스토리 (?:PV|티저)|세계관 PV|ストーリーPV|世界[觀観观]PV|剧情PV|劇情PV|無名底片預告|無名のネガフィルムPV|무명의 필름 PV|innominate negative trailer",
    ),
    (
        "version_pv",
        "promotional",
        r"trailer|teaser|promotional video|\bpv\b|트레일러|홍보\s*PV|宣[传傳]PV|トレーラー|予告編",
    ),
]
PATTERNS = [(c, st, re.compile(p, re.I)) for c, st, p in RULES]
SUBTYPES = {c: list(dict.fromkeys(st for k, st, _ in RULES if k == c)) for c in CATEGORIES}
