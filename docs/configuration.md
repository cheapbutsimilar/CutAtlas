# 수집과 분류 설정

[실행 안내로 돌아가기](../README.md)

## 레지스트리

[games.yaml](../games.yaml)에 게임별 이름, 다국어 별칭, 채널 소유자, 재생목록, 채널 내 검색 조건, 위키 표를 등록합니다. 사용자 정의 파일은 `CUTATLAS_REGISTRY` 또는 `--registry`로 지정할 수 있습니다. UTF-8로 저장한 뒤 웹 서버를 다시 시작하세요.

기본 구성은 9개 게임, 지역별 공식 채널 36개, 공식·커뮤니티 재생목록 45개, 일반 커뮤니티 채널 등록 13개, 채널 내 검색 9개로 총 103개 수집 경로입니다. 한 채널을 여러 게임이 공유할 수 있습니다.

다음은 기본 파일의 일부를 간소화한 독립 실행 예시입니다. 별도 YAML 파일로 저장해 새 보관함에서 사용할 수 있습니다.

```yaml
games:
  genshin:
    name: 원신
    english: Genshin Impact
    aliases: [原神, genshin]
    official:
      EN:
        channel_id: UCiS882YPwZt1NfaM0gR0D9Q
        handle: '@GenshinImpact'
        name: Genshin Impact
    playlists:
      demo:
        owner: EN
        playlist_id: PLqWr7dyJNgLLcg4CLu_gDuqjRy2VH0zIn
        name: Character Demo
    curated_cutscene_rip:
      bursts:
        channel_id: UC7mUoVEsTSf2dVlvs8tB75A
        handle: '@meloo'
        name: MELOO
        locale: EN
        query: Genshin Impact Ultimate
        require_game: true
    wiki:
      - url: https://genshin-impact.fandom.com/api.php
        page: Character/List
        table: 0
        kind: roster
        column: Name
```

- 게임 키와 출처 키는 소문자 영문·숫자로 시작하며 밑줄과 하이픈을 포함해 최대 50자입니다. 공식 채널 `EN`의 출처 키는 `genshin.en`, 재생목록은 `genshin.demo`, 커뮤니티 채널 검색은 `genshin.bursts`가 됩니다.
- `channel_id`는 `UC`로 시작하는 고정 ID를 사용합니다. `handle`은 사람이 확인하는 표기입니다. 등록할 때 실제 채널의 소유자를 확인하세요. 공식 등급은 설정된 소유자와 실제 응답의 일치를 뜻합니다.
- 기존 출처 키의 소유자나 등급을 변경한 뒤에는 `reclassify`를 실행하세요. 기록 당시의 소유자·등급·게임이 현재 설정과 다르면 해당 관측은 `source_changed`로 제외됩니다. 채널 하나를 두 등급에 등록할 수 없습니다. 다운로드 직전에도 yt-dlp가 영상의 실제 채널 ID와 저장된 소유자를 대조합니다.
- `official` 아래 지역을 추가하거나 `playlists`에 소유 지역과 ID를 지정합니다. 커뮤니티 재생목록은 `curated_cutscene_rip` 아래에 `playlist_id`와 `playlist_name`을 함께 둡니다. `query`는 해당 채널 안에서만 검색합니다. 둘 다 없으면 채널 동영상 탭을 조회합니다.
- 커뮤니티 일반 채널과 검색은 제목의 게임명을 대조합니다. 게임 전용 재생목록은 소유자·재생목록 ID·개별 영상 업로더를 확인합니다. 다른 게임의 제목이 섞일 수 있으면 `require_game: true`를 사용하세요.
- 아바타는 선택 사항입니다. `avatar`에는 공식 YouTube 채널의 HTTPS JPEG 주소를 지정합니다. 서버는 지정된 YouTube 이미지 호스트만 읽습니다.
- `wiki`의 `table` 번호는 0부터 시작합니다. `kind: roster`는 `column`의 캐릭터 이름을 읽습니다. HTML 명단은 `selector`와 선택적인 `attribute`를 사용합니다. `kind: videos`는 YouTube 링크 또는 Fandom 동영상 파일 메타데이터를 찾아 공개일, 버전, 등장인물을 결합합니다. 위키만으로는 공식 등급을 부여하지 않습니다.

기본 위키는 원신과 스타레일의 영상 표·명단, 명조와 젠레스 존 제로의 명단, 엔드필드 wiki.gg의 명단입니다. 다른 게임에도 같은 형식의 표를 추가할 수 있습니다. 표를 읽을 수 없는 경우 CLI에 오류가 남으며 해당 출처의 기존 자료는 유지됩니다.

## 분류 체계

출처 등급은 `official` 또는 `curated_cutscene_rip`입니다. 커뮤니티는 등록된 채널에서 제목에 컷신·궁극기·전투 동작을 명시한 항목만 채택합니다. 리액션, 해설, 티어표, 리뷰, 방송, 공략, 뽑기 등은 우선 제외합니다. 커뮤니티 영상은 제목과 재생목록명을 함께 검사해 자막 추가본과 단순 트레일러 재업로드도 제외합니다. ‘No Commentary’, ‘무자막’, ‘字幕なし’ 등 해설이나 자막이 없다고 명시한 표현은 허용합니다.

검사는 제목·재생목록·채널 메타데이터에 근거합니다. 음성 트랙의 해설이나 영상에 구워진 자막까지 자동 검증하지는 않습니다. 제목에 드러나지 않는 해설을 발견하면 영상 ID로 제외 규칙을 넣으세요.

| 카테고리 | 의미 | 허용 하위 유형 |
|---|---|---|
| `ultimate_cutscene` | 궁극기·공명해방 | `compilation`, `resonance_liberation`, `elemental_burst`, `finisher` |
| `special_skill_cutscene` | 특수 스킬·연계기 | `forte`, `execution`, `enhanced_skill`, `ex_skill`, `chain_combo`, `skill_motion` |
| `combat_showcase` | 전투·보스전·실기 | `battle_intro`, `moveset`, `boss_fight`, `gameplay` |
| `story_cutscene` | 인게임 스토리 | `compilation`, `main_story`, `side_story`, `in_game` |
| `animated_short` | 단편·스페셜 필름 | `short_2d`, `short_3d`, `special_film`, `animated_short` |
| `character_pv` | 캐릭터 홍보 영상 | `outfit`, `episode`, `teaser`, `demo`, `trailer` |
| `version_pv` | 버전·출시·테스트 | `beta`, `launch`, `update`, `reveal`, `story_promo`, `promotional` |
| `boss_world_cutscene` | 보스·월드 연출 | `phase_transition`, `boss_cinematic`, `world_mechanism` |
| `event_collab_pv` | 이벤트·콜라보 | `collaboration`, `event`, `special_video` |

[분류 규칙](../classifier/taxonomy.py)과 [캐릭터 다국어 사전](../classifier/characters.json)을 편집한 뒤 `reclassify`로 반영할 수 있습니다. 검색은 제목·채널·게임명·영상 ID·버전·캐릭터와 별칭·태그·북마크 메모를 정규화합니다. SQLite에서 FTS5를 제공하는 경우 세 글자 이상의 부분 문자열은 trigram 색인을 이용합니다. 짧은 검색어도 원문 부분 일치로 찾습니다.

연출 태그는 예를 들어 `flying_sword`, `sakuga`, `impact_frames`, `cel_shading`, `2d_3d_hybrid`, `slow_motion`, `camera_orbit`, `domain_expansion`, `color_inversion`을 함께 사용할 수 있습니다. 제목에 나타난 표현과 사용자가 저장한 판단을 구분할 수 있도록 근거가 없는 태그는 비워 둡니다. FFmpeg 장면 점수는 화면의 변화량만 측정합니다. 연출 기법을 영상 자체에서 인식하는 모델은 포함하지 않습니다.

## JSON 규칙

기본 [overrides.json](../overrides.json)은 빈 규칙 목록입니다. `match` 안의 모든 조건을 만족해야 적용됩니다. `youtube_id`, `source_id`, `game`은 정확히 일치해야 하며 `title_regex`와 `playlist_regex`는 대소문자를 구분하지 않는 Python 정규식입니다. 신뢰하는 설정 파일만 사용하세요.

```json
{
  "rules": [
    {
      "match": {"game": "wuwa", "title_regex": "Resonance Liberation|공명\\s*해방"},
      "set": {"category": "ultimate_cutscene", "sub_type": "resonance_liberation"}
    },
    {
      "match": {"youtube_id": "LYciJtjyAnQ"},
      "set": {"add_tags": ["cel_shading", "2d_3d_hybrid"], "add_characters": ["펠리카"]}
    },
    {
      "match": {"title_regex": "현장 토크|스포일러 토론"},
      "exclude": true
    }
  ]
}
```

`tags`와 `characters`는 배열 전체를 교체합니다. `add_tags`, `remove_tags`, `add_characters`는 배열에 일부만 반영합니다. 태그는 48자 이내의 문자·숫자·밑줄·하이픈으로 입력합니다. `version`은 32자 이하 문자열 또는 `null`입니다. 등급과 원본 주소는 편집할 수 없습니다.

적용 순서는 소유자 및 제외 검사, 제목과 재생목록 분류, 선택적인 LLM 보조, JSON 값 덮어쓰기, 수동 편집입니다. 제외된 항목은 `observations`에 사유를 유지하며 활성 카탈로그에서 숨깁니다. 기존 로컬 파일과 메모는 지우지 않습니다. 여러 경로에서 발견된 영상 전체를 숨기려면 `youtube_id`로 제외하세요.

```powershell
$ca = '.\.venv\Scripts\python.exe'
& $ca -m cutatlas --rules .\overrides.json reclassify
& $ca -m cutatlas list --game wuwa --category ultimate_cutscene --sub-type resonance_liberation
& $ca -m cutatlas list --character 'Raiden Shogun' --source-tier official
& $ca -m cutatlas list --tag cel_shading --tag 2d_3d_hybrid --downloaded
```

## LLM 보조 분류

기본값은 꺼짐입니다. 필요하면 로컬에서 이미 구동 중인 OpenAI 호환 Chat Completions 서버의 모델 이름과 주소를 지정하세요. 모델 다운로드와 클라우드 호출은 기본 설치 과정에 포함되지 않습니다.

```powershell
$ca = '.\.venv\Scripts\python.exe'
$env:CUTATLAS_LLM_URL = 'http://127.0.0.1:11434/v1/chat/completions'
$env:CUTATLAS_LLM_MODEL = 'qwen2.5:7b'
& $ca -m cutatlas reclassify --game hsr --llm --llm-budget 10
& $ca -m cutatlas index --source hsr.en --limit 20 --llm --llm-budget 5
```

규칙으로 판별하지 못한 **공식 영상**만 대상으로 합니다. 전송 정보는 분류 지침, 허용 목록, 게임 키, 제목 최대 300자, 재생목록명 최대 150자입니다. 미디어, 쿠키, 개인 북마크는 보내지 않습니다. 외부 URL을 지정하면 해당 서버로 위 정보가 전송되며 서비스에 따라 비용이 발생할 수 있습니다. 인증이 필요한 경우 `CUTATLAS_LLM_KEY` 환경 변수를 사용하세요.

모델은 `{"reject":true}` 또는 허용된 `category`, `sub_type`과 선택적 `tags`, `characters`가 담긴 JSON 객체를 반환해야 합니다. 지원하지 않는 조합이나 태그는 폐기합니다. 모델·주소·지침·입력이 같으면 재수집과 위키 갱신, 재분류 시 SQLite에 저장된 응답을 자동으로 재사용합니다. 새 요청은 `--llm`을 명시한 경우에만 보냅니다. `--llm-budget`은 실행당 신규 요청 상한이며 0이면 캐시만 사용합니다. 모델 서버 연결에 실패하면 추가 호출을 멈춥니다.

## 환경 변수와 저장 형식

| 환경 변수 | 기본값 및 적용 범위 |
|---|---|
| `CUTATLAS_HOME` | 프로젝트의 `data`. CLI는 `--home` 우선 |
| `CUTATLAS_REGISTRY` | `games.yaml`. CLI는 `--registry` 우선 |
| `CUTATLAS_RULES` | `overrides.json`. CLI는 `--rules` 우선 |
| `CUTATLAS_HEIGHT` | `1080`. 다운로드 최대 높이 |
| `CUTATLAS_RATE` | 미지정 시 속도 제한 없음. 예를 들어 `4M` |
| `CUTATLAS_SLEEP` | `2`초. yt-dlp 다운로드 대기 시간 |
| `CUTATLAS_COOKIES_FROM_BROWSER` | 기본 미지정. 설정하면 yt-dlp에 브라우저 이름을 전달 |
| `CUTATLAS_LLM_URL`, `CUTATLAS_LLM_MODEL`, `CUTATLAS_LLM_KEY` | 선택적 보조 분류용 |

서버 시작 전에 환경 변수를 설정하세요. 예를 들어 현재 PowerShell 창에서만 `$env:CUTATLAS_RATE = '4M'`로 제한을 적용한 뒤 `.\CutAtlas.cmd`를 실행합니다.

`catalog.json`의 각 원소에 `game`, `category`, `sub_type`, `source_tier`, `version`, `characters`, `title`, `release_date`, `duration_sec`, `url`, `youtube_id`, `tags`, `downloaded_path`가 들어 있습니다. 인물과 태그는 배열입니다. 미확인 날짜·길이·버전·로컬 경로는 `null`로 남습니다. 같은 영상의 출처 내역은 `observations`와 `GET /api/videos/{youtube_id}`에서 확인합니다.

`archive.db`에는 작업 상태와 분류 이력도 들어 있습니다. 원본 파일의 경로가 바뀌지 않도록 보관함 전체를 한 단위로 옮기세요. 수집을 점검할 때는 다음 읽기 전용 SQL을 활용할 수 있습니다.

```sql
SELECT game, source_tier, category, sub_type, count(*) AS n
FROM videos WHERE active = 1 GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4;

SELECT source_id, decision, count(*) AS n
FROM observations GROUP BY 1, 2 ORDER BY 1, 2;

SELECT source_id, seen, accepted, skipped, error, created_at
FROM scans ORDER BY id DESC LIMIT 20;
```
