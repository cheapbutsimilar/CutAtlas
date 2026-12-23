# CutAtlas

게임 시네마틱, 인게임 컷신, 전투 VFX를 찾고 샷 단위로 검토하는 Windows용 로컬 보관함입니다. FastAPI가 React/Vite 화면과 미디어를 같은 주소에서 제공합니다. 검색과 분류는 SQLite에서 처리하며 다운로드는 선택한 영상에만 실행됩니다.

- [브라우저 열기](http://127.0.0.1:8765/) · [API 문서](http://127.0.0.1:8765/docs) · [수집 출처](games.yaml)
- [출처 확장·분류·LLM 설정](docs/configuration.md) · [실제 검증 기록](docs/verification.md)
- [공개 정적 카탈로그](https://cheapbutsimilar.github.io/CutAtlas/) — 설치 없이 2,143건을 둘러보는 GitHub Pages 화면

## 공개 정적 카탈로그

설치 없이 웹에서 색인 2,143건을 검색·필터·정렬하고 Wall View와 Card Grid로 둘러볼 수 있습니다. 영상 상세는 YouTube 임베드와 `YouTube에서 열기` 링크만 제공하는 읽기 전용 화면입니다. 다운로드, 샷 분석, 클립 내보내기, 북마크, 분류 편집은 로컬 앱에서만 동작합니다.

`.github/workflows/pages.yml`이 `python -m tools.build_static`으로 `web/public/catalog.json`과 `config.json`을 만들고 `VITE_STATIC_MODE=1 VITE_BASE=/CutAtlas/`로 빌드해 GitHub Pages에 올립니다.

## GitHub에서 설치

저장소 최상단의 `catalog.json`은 9개 게임, 영상 2,143건의 색인 사본입니다. 앱이 수집과 편집에 사용하는 `data/`는 Git에서 제외됩니다. 색인에 저장된 다운로드·샷 경로는 원래 PC의 상대 경로입니다. 영상, 샷 이미지, 개인 DB, 북마크 메모, 작업 기록은 저장소에 포함되지 않습니다.

아래 설치 명령은 Git이 설치된 PowerShell에서 실행합니다. 필요한 Python, Node.js, FFmpeg 버전과 설치 명령은 아래에 있습니다.

```powershell
git clone https://github.com/cheapbutsimilar/CutAtlas.git
Set-Location -LiteralPath .\CutAtlas
powershell.exe -NoProfile -File .\setup.ps1
.\.venv\Scripts\python.exe -m tools.restore_catalog
.\.venv\Scripts\python.exe -m cutatlas verify
.\CutAtlas.cmd
```

`tools.restore_catalog`는 새로 설치한 빈 보관함에서 한 번만 실행합니다. 빈 상태로 시작하려면 이 줄을 건너뛰세요. 영상 정보, 분류, 캐릭터와 태그로 검색 색인을 만들고, 미디어가 없는 새 PC에서는 모든 항목을 미다운로드 상태로 표시합니다. 영상마다 대표 출처 하나를 복원합니다. 원래 수집 이력, 위키 원본 표와 수동 편집 이력은 JSON에 없으므로 이후 규칙을 다시 적용하면 분류 결과가 달라질 수 있습니다.

저장소의 색인은 업로드 시점의 사본입니다. 로컬에서 수집한 변경 사항은 자동으로 GitHub에 올라가지 않습니다. 앱을 사용한 뒤에는 평소처럼 `CutAtlas.cmd`만 실행하면 됩니다.

## 설치한 PC에서 실행

설치가 끝난 이 작업 폴더에서는 **CutAtlas.cmd**를 더블클릭하세요. 같은 보관함과 설정으로 서버가 이미 실행 중이면 [라이브러리](http://127.0.0.1:8765/)만 다시 엽니다. 브라우저를 닫아도 대기열은 계속 실행됩니다. 종료하려면 서버 창에서 `Ctrl+C`를 누르세요.

```powershell
.\CutAtlas.cmd
```

샘플이 들어 있는 작업 폴더에서 [펠리카 궁극기 25.000–28.566초](http://127.0.0.1:8765/?v=LYciJtjyAnQ&t=25.000&out=28.566)를 열면 시작 프레임에서 멈춰 있습니다. `L`을 누르면 선택 구간이 반복 재생됩니다. [전체 전투 시연](http://127.0.0.1:8765/?v=LYciJtjyAnQ)의 **북마크**와 **클립**에서도 이 구간을 찾을 수 있습니다.

같은 영상에서 구간별 연출을 비교해 보세요. 색인 포함판에서는 펠리카 원본을 다운로드하면 아래 링크를 사용할 수 있습니다.

| 구간 | 관찰할 연출 |
|---|---|
| [16.533–17.967초](http://127.0.0.1:8765/?v=LYciJtjyAnQ&t=16.533&out=17.967) | 기본 공격에서 카메라를 낮추고 기울여 타격을 강조하는 구도 |
| [17.967–20.683초](http://127.0.0.1:8765/?v=LYciJtjyAnQ&t=17.967&out=20.683) | 피니셔 동작과 타격 직후 카메라가 바뀌는 시점 |
| [20.683–23.983초](http://127.0.0.1:8765/?v=LYciJtjyAnQ&t=20.683&out=23.983) | 연계기의 푸른 섬광과 전장 전체가 어두워지는 타이밍 |
| [25.000–28.566초](http://127.0.0.1:8765/?v=LYciJtjyAnQ&t=25.000&out=28.566) | 손을 뻗는 클로즈업에서 광역 낙뢰로 이어지는 궁극기 |

검색창에 `펠리카 낙뢰`를 입력하면 캐릭터 이름과 북마크 메모가 함께 일치하는 영상을 찾습니다. 메모는 로컬 검색에만 쓰며 `catalog.json`에서는 제외합니다. **캐릭터** 필터의 목록 검색에는 `Perlica`나 `ペリカ`처럼 사전에 등록된 다른 언어의 이름도 사용할 수 있습니다.

## 새 PC 또는 ZIP에서 설치

두 Windows 압축 파일 중 하나를 **새 폴더**에 풉니다. 기존 보관함 위에 압축을 풀면 데이터베이스를 덮어쓸 수 있습니다.

| 파일 | 처음 실행했을 때 |
|---|---|
| `CutAtlas-windows-indexed.zip` | `CutAtlas-Indexed` 폴더에 9개 게임의 영상 2,143건이 공개일·재생 시간과 함께 색인되어 있습니다. 썸네일은 화면에 등장할 때 가져옵니다. |
| `CutAtlas-windows.zip` | `CutAtlas` 폴더에 빈 보관함을 만들고, 직접 고른 출처부터 수집합니다. |

두 파일 모두 원본 영상, 썸네일, 개인 태그·북마크·클립, 작업 이력, 브라우저 정보가 없습니다. 색인 포함판은 등록된 공개 출처와 일치하는 수집 기록, 위키 명단과 표로 새 DB를 만들고 기본 규칙으로 다시 분류한 결과입니다. 원본을 보관하려면 원하는 영상의 다운로드 아이콘을 누르세요.

Windows 10/11 64비트, Python 3.12, Node.js 22.13 이상, FFmpeg와 FFprobe가 필요합니다. Node.js는 yt-dlp의 YouTube 자바스크립트 처리에도 쓰입니다. 필수 도구 중 없는 것만 PowerShell에서 설치하세요.

```powershell
winget install --id Python.Python.3.12 --exact
winget install --id OpenJS.NodeJS.LTS --exact
winget install --id Gyan.FFmpeg --exact
```

압축을 풀고 `README.md`가 보이는 폴더에서 새 PowerShell을 여세요. 기본 설치는 ZIP에 포함된 빌드 결과를 사용합니다. 소스에 `web\dist`가 없으면 프런트엔드도 빌드합니다.

```powershell
py -3.12 --version
node.exe --version
ffmpeg.exe -version
ffprobe.exe -version
powershell.exe -NoProfile -File .\setup.ps1
.\CutAtlas.cmd
```

스크립트 실행이 제한된 환경에서는 아래 명령으로 직접 설치할 수 있습니다. 가상환경을 활성화할 필요는 없습니다.

```powershell
$env:PYTHONUTF8 = '1'
py -3.12 -m venv .venv
$ca = '.\.venv\Scripts\python.exe'
& $ca -m pip install -r .\requirements.txt
& $ca -m pip check
Push-Location .\web
npm.cmd ci
npm.cmd run build
Pop-Location
& $ca -m cutatlas init
& $ca -m cutatlas serve --port 8765 --open
```

기본 주소는 `http://127.0.0.1:8765`입니다. 서버는 이 PC의 루프백 주소에만 바인딩합니다. 포트가 사용 중이면 `.\CutAtlas.cmd --port 8877`로 바꿀 수 있습니다.

## 화면에서 자료 찾기

처음에는 **Wall View**가 열립니다. 상단에서 **Card Grid**로 바꿔도 검색어와 필터가 유지됩니다. 보기 방식, 월 뷰의 탐색 단위, 썸네일 크기와 사이드바 접힘 상태는 이 브라우저에 저장됩니다.

| 보기 | 사용법 |
|---|---|
| Wall View → 영상 | 화면을 채운 썸네일 위에 포인터를 올리면 게임, 제목, 재생 시간과 빠른 작업이 나타납니다. |
| Wall View → 추출 샷 | 여러 게임의 키프레임을 함께 봅니다. 아래 5색 띠에 포인터를 올려 HEX 값을 확인하고, 이미지를 클릭해 해당 샷의 첫 프레임으로 이동합니다. 필터 옆 숫자도 샷 수로 바뀝니다. |
| Card Grid | 제목, 게임, 분류, 출처와 길이를 항상 표시합니다. 우측 상단의 크기 슬라이더로 한 줄에 보이는 썸네일 수를 조절합니다. |
| 플레이어 | 샷 스트립에서 원하는 컷을 고르고, 팔레트에서 색을 클릭해 HEX 값을 복사합니다. 상단에서 정보 패널을 접을 수 있습니다. 모바일에서는 정보 탭이 영상 아래에 있습니다. |

두 보기 모두 **다운로드한 영상**에 포인터를 올리면 소리 없이 반복 재생합니다. 추출 샷에서는 그 샷의 구간만 반복합니다. 포인터가 벗어나면 재생을 멈춥니다. 미보관 영상에는 정지 썸네일을 표시합니다. 터치 화면에서는 **…** 로 빠른 작업을 열고 **×** 로 닫습니다.

왼쪽 **로컬 전용**을 켜면 내려받은 자료만 남습니다. 게임은 **다중 선택**을 켜거나 `Ctrl` 또는 `Shift`를 누른 채 선택합니다. **카테고리**를 고르면 **하위 유형** 항목이 나타납니다. 게임, 분류, 캐릭터, 출처, 언어 등 서로 다른 조건은 모두 충족해야 하고 같은 항목 안에서는 여러 선택 중 하나가 맞으면 됩니다. **연출 태그**는 선택한 태그가 모두 있는 항목만 표시합니다.

**색상 · 톤**은 색상 8개, 웜 톤·쿨 톤·무채색, 밝기 3단계를 조합합니다. 예를 들어 파랑과 보라에 어두움을 더하면 두 색 중 적어도 하나가 두드러지는 어두운 화면을 찾습니다. 영상은 **캐시된 썸네일**, 샷과 플레이어 팔레트는 **FFmpeg가 추출한 각 샷의 첫 프레임** 기준입니다. 단색 장면은 같은 색이 반복될 수 있습니다. 결과는 장면 안에서 색이 변해도 다음 샷 경계까지 유지됩니다.

처음 색상 필터를 열면 로컬 이미지를 나눠 분석하며 진행 건수가 표시됩니다. 처음 설치한 색인 포함판에서 영상 전체의 색상을 검색하려면 아래 명령으로 썸네일을 먼저 받은 뒤 색상 필터를 다시 여세요. 원본 영상은 다운로드하지 않습니다.

```powershell
.\.venv\Scripts\python.exe -m cutatlas cache-images --limit 0
```

## 첫 자료 수집과 클립 내보내기

1. **영상 수집**에서 게임과 출처를 고릅니다. **현재 목록 전체 선택**은 지금 표시한 출처에만 적용됩니다. 수집할 개수는 출처별 10~500개입니다.
2. **대기열**에서 진행 상황을 확인합니다. 같은 YouTube ID는 한 번만 표시되며 각 채널 및 재생목록과의 연결은 유지됩니다.
3. 미보관 영상도 빠른 작업의 **영상 북마크**로 저장할 수 있습니다. 이 북마크는 0초에 저장되며 다운로드를 시작하지 않습니다. 샷의 북마크는 해당 샷의 시작 시각에 저장됩니다. 이미 표시된 북마크 아이콘을 누르면 기존 메모를 엽니다.
4. 미보관 영상의 다운로드 아이콘을 누르면 원본 저장 후 샷 분석까지 진행합니다. 여러 건은 **선택 → 이 페이지 전체 → 다운로드**를 사용합니다. **일괄 편집**으로 태그를 추가·제거하고 캐릭터, 세부 분류와 버전을 정리할 수 있습니다.
5. 보관한 영상을 열고 샷을 클릭하면 해당 위치로 이동합니다. **콘택트 시트**와 **타임스탬프**로 분석 결과를 열 수 있습니다. **북마크**는 같은 시각에 한 번만 저장됩니다. 메모는 Enter 또는 입력란을 벗어날 때 저장됩니다.
6. **IN**, **OUT** 버튼으로 현재 위치를 잡거나 시각을 입력합니다. 구간 입력란 옆 필름 아이콘으로 **현재 샷을 IN/OUT으로 설정**할 수도 있습니다. **정밀** 또는 **빠른 복사**를 고르고 **클립 내보내기**를 누릅니다. **클립** 탭에서 재생·저장하거나 기존 구간을 다시 불러올 수 있습니다.
7. 파일을 만들지 않고 구간을 다시 보려면 **선택 구간 로컬 링크 복사**를 누르세요. 링크의 `v`는 영상 ID, `t`와 `out`은 초 단위 시작과 끝입니다. 해당 영상을 보관한 PC에서 서버를 실행한 상태로 열면 재생 위치와 구간이 복원됩니다. 로컬 링크로 원본 파일이 외부에 공유되지는 않습니다.

플레이어 상단의 이전·다음 버튼은 현재 목록 순서대로 이동합니다. **추출 샷**에서 열었을 때는 필터를 통과한 샷을, **영상**에서 열었을 때는 영상을 비교합니다. 48개 단위의 페이지 경계에서도 검색 조건과 정렬을 유지합니다. 플레이어를 닫으면 마지막으로 연 항목으로 돌아갑니다.

| 단축키 | 동작 |
|---|---|
| `Ctrl+K` 또는 `/` | 라이브러리 검색 |
| `Space` | 재생·일시 정지 |
| `←` / `→` | 2초 이동 |
| `[` / `]` | 이전·다음 샷의 첫 프레임으로 이동 |
| `,` / `.` | 이전·다음 프레임으로 이동. 가변 프레임률 영상은 평균 FPS 기준 |
| `I` / `O` | 현재 위치를 시작·끝으로 지정 |
| `L` | 선택 구간 반복 재생·중지 |
| `M` | 현재 시각 북마크 |
| `Esc` | 열린 메뉴 또는 대화 상자 닫기 |

## 명령줄 사용

아래 명령은 프로젝트 루트에서 실행합니다. 브라우저 서버가 켜져 있다면 다른 PowerShell 창을 사용하세요. 새 창마다 다음 두 변수를 먼저 설정합니다.

```powershell
$env:PYTHONUTF8 = '1'
$ca = '.\.venv\Scripts\python.exe'
```

### 채널, 재생목록, 위키 색인

```powershell
& $ca -m cutatlas sources --game genshin
& $ca -m cutatlas sources --game hsr --source-tier curated_cutscene_rip
& $ca -m cutatlas index --source genshin.demo --source genshin.noxxis --source hsr.trailers --source hsr.elehayym --source wuwa.combat --source wuwa.ryu --limit 20
& $ca -m cutatlas index --game endfield --source endfield.combat --limit 60
& $ca -m cutatlas wiki --game genshin --game hsr
& $ca -m cutatlas stats
& $ca -m cutatlas list --game endfield --character 펠리카 --limit 5
```

| 게임 키 | 게임 | 게임 키 | 게임 |
|---|---|---|---|
| `genshin` | 원신 | `hsr` | 붕괴: 스타레일 |
| `wuwa` | 명조: 워더링 웨이브 | `zzz` | 젠레스 존 제로 |
| `endfield` | 명일방주: 엔드필드 | `nte` | 이환 / Neverness to Everness |
| `promilia` | 아주르 프로밀리아 | `pgr` | 퍼니싱: 그레이 레이븐 |
| `silver` | 실버 팰리스 | | |

각 게임에 `KR`, `EN`, `JP`, `CN` 공식 채널과 별도 커뮤니티 출처를 구성했습니다. 언어는 등록된 채널 기준입니다. `CN`에는 간체와 번체를 쓰는 공식 중국어권 YouTube 채널이 포함됩니다. 아주르 프로밀리아 영어 출처는 SEA 공식 영문 채널입니다.

수집기는 `yt-dlp --flat-playlist --dump-single-json`과 공개 RSS를 사용합니다. `index --limit 0`은 선택한 출처의 전체 목록을 요청합니다. 채널별 제공 범위와 일시적인 서비스 제한이 있으므로 큰 채널은 `--start`와 `--limit`으로 나눠 수집하는 편이 좋습니다. 재실행 시 영상 ID로 갱신합니다. 아래 명령은 필요한 범위만 골라 실행하세요.

```powershell
# 전체 등록 출처에서 최근 항목을 최대 50개씩 확인
& $ca -m cutatlas index --limit 50 --delay 2
# 특정 재생목록의 51~100번째 항목
& $ca -m cutatlas index --source genshin.demo --start 51 --limit 50
# 한국어 공식 재생목록에 한정
& $ca -m cutatlas index --locale KR --source-tier official --playlists-only --limit 50
# 등록한 위키 표 수집과 아직 연결되지 않은 영상 10개에 대한 공식 업로더 확인
& $ca -m cutatlas wiki --resolve --limit 10
# 공개일 또는 길이가 없는 항목을 최대 25개 보강
& $ca -m cutatlas enrich --limit 25 --delay 4
# 현재 필터에 해당하는 썸네일을 오프라인용으로 미리 저장
& $ca -m cutatlas cache-images --game endfield --limit 100
```

`enrich`는 확인된 값을 매 건 저장합니다. HTTP 401·403·429 또는 4건 연속 메타데이터 확인 실패 시 멈춥니다. 공개일은 확인할 수 있을 때만 저장합니다. `index --details`는 선택한 출처의 누락된 메타데이터를 yt-dlp로 별도 조회하므로 요청이 많아질 수 있습니다. 비공개·유료·로그인 전용·방송 중인 자료나 업로더가 일치하지 않는 재생목록 항목은 제외합니다.

### 다운로드와 재개

```powershell
# 작업 전 대상 확인
& $ca -m cutatlas list --game hsr --category ultimate_cutscene --source-tier curated_cutscene_rip --no-downloaded --limit 3
# 일시 정지하고 대기열에만 등록
& $ca -m cutatlas pause
& $ca -m cutatlas queue --game hsr --category ultimate_cutscene --source-tier curated_cutscene_rip --rate 4M --sleep 3 --limit 3
& $ca -m cutatlas jobs --limit 10
& $ca -m cutatlas resume
& $ca -m cutatlas work --limit 3

# 별도 예시. 지정한 공식 영상 한 건만 다운로드하고 기본 기준으로 샷 분석
& $ca -m cutatlas download --id LYciJtjyAnQ --height 1080 --rate 5M --sleep 2
```

- `queue`는 등록만 하고 `download`는 등록 후 해당 작업을 실행합니다. 웹 서버가 켜져 있으면 같은 대기열을 자동으로 처리합니다. `work`는 기본적으로 현재 대기 작업을 모두 처리하고 종료합니다. 다운로드 대상 기본값은 미보관 항목입니다. 필터와 `--limit` 없이 실행하면 대상이 매우 많을 수 있습니다.
- `pause`는 진행 중인 작업을 마친 뒤 다음 작업부터 멈춥니다. `resume`은 일시 정지를 풉니다. 웹 서버가 꺼져 있으면 이어서 `work`를 실행하세요. 예를 들어 실패한 12번 작업은 `& $ca -m cutatlas retry 12`, 아직 시작하지 않은 13번은 `& $ca -m cutatlas cancel 13`으로 처리합니다.
- 프로세스가 중단되면 다음 웹 서버 또는 `work`가 남은 작업을 복구합니다. `.incoming`의 `.part` 파일과 `--download-archive`를 사용합니다. 샷 분석 중 중단된 경우 이미 저장된 MP4를 사용합니다. 한 보관함에서는 한 번에 한 작업만 실행됩니다.
- 수집이나 다운로드 작업이 HTTP 429 요청 제한으로 실패하면 대기열이 자동으로 일시 정지됩니다. 이후 작업은 대기 상태로 보존됩니다. 서비스 안내에 따라 제한이 해제된 뒤 **대기열 → 실패 → 재시도**를 누르고 **다시 시작**하세요. CLI의 `index`도 제한이 감지되면 나머지 출처 조회를 중단하고 완료한 결과를 저장합니다.
- `--height`는 최대 세로 해상도입니다. 1080p 이하에서는 H.264/AAC를 우선하고 필요하면 브라우저용 MP4로 변환합니다. `--no-shots`로 자동 분석을 생략할 수 있습니다. `--sleep 2`는 다운로드 전 2~3초 대기, `--rate 4M`은 전송 속도 상한입니다.
- 본인이 접근할 수 있고 보관 권한이 있는 자료만 이용하세요. 필요한 경우 `--cookies-from-browser edge` 또는 `--cookies-from-browser chrome`을 `index`, `wiki --resolve`, `queue`, `download`에 지정할 수 있습니다. 기본 동작은 쿠키를 읽지 않습니다. 쿠키 값, 키와 개인 보관함을 공유하지 마세요.

### 샷과 클립

```powershell
& $ca -m cutatlas shots --id LYciJtjyAnQ --threshold 0.35
& $ca -m cutatlas clip LYciJtjyAnQ --in 00:00:25.000 --out 00:00:28.566 --mode accurate
& $ca -m cutatlas clip LYciJtjyAnQ --start 4.25 --end 9.75 --mode copy
```

첫 프레임과 FFmpeg `gt(scene,0.35)`를 통과한 프레임을 키프레임으로 저장합니다. 시각은 영상 PTS를 기준으로 계산합니다. `shots.json`의 `time_sec`과 `end_sec`은 초 단위이며 `scene_score`는 전환 점수입니다. 시트는 25컷마다 새 페이지를 만듭니다. 전환이 약한 장면은 기준을 낮추세요. 강한 섬광이나 충격 프레임이 많은 영상은 기준을 높이면 과다 검출을 줄일 수 있습니다. 재분석이 성공하면 이전 자동 생성 샷 파일은 교체됩니다.

`accurate`는 H.264/AAC로 다시 인코딩합니다. `copy`는 FFmpeg `-ss … -to … -c copy`를 써서 빠르며 원본 키프레임에 따라 시작 위치와 길이가 달라질 수 있습니다. 최소 구간은 0.04초입니다. 같은 ID·밀리초 구간·방식을 다시 내보내면 같은 파일을 갱신합니다.

### 분류 변경

```powershell
& $ca -m cutatlas retag --game wuwa --character 금희 --category special_skill_cutscene --add-tag impact_frames
& $ca -m cutatlas retag --id LYciJtjyAnQ --set-category combat_showcase --set-sub-type moveset --add-tag cel_shading
& $ca -m cutatlas reclassify --game wuwa
& $ca -m cutatlas export
```

분류와 하위 유형은 함께 변경합니다. `retag`에 필터를 지정하지 않으면 `--all`을 명시해야 합니다. 수동 편집은 재색인 후에도 유지됩니다. [설정 안내](docs/configuration.md)에 JSON 규칙과 LLM 옵션을 정리했습니다.

## 파일과 백업

기본 보관 위치는 프로젝트의 `data\`입니다. 대용량 원본을 다른 드라이브에 저장하려면 서버를 실행하기 전에 `$env:CUTATLAS_HOME = 'D:\CutAtlasData'`를 지정하세요. CLI에서는 `& $ca -m cutatlas --home 'D:\CutAtlasData' stats`처럼 하위 명령 앞에 지정합니다. 빈 경로를 지정하면 새 보관함으로 열립니다.

```text
data/
  archive.db                    원본 관측, 분류, 편집, 북마크, 클립, 작업 상태
  catalog.json                  활성 영상만 담은 UTF-8 JSON 배열
  download-archive.txt          yt-dlp의 완료 기록
  images/games/  images/posters/  게임 아이콘과 썸네일 캐시
  .cache/tones-v1.db            썸네일·샷의 색상 필터 캐시
  videos/<game>/<id>.mp4        브라우저 재생용 MP4
  shots/<game>/<id>/scan-*/     shots.json, shot-*.jpg, contact-*.jpg
  clips/<game>/<id>/            내보낸 MP4
  .incoming/                    재개용 임시 파일
```

`archive.db`가 기준입니다. JSON은 원자적으로 교체하는 스냅샷입니다. 보관 경로는 `data` 기준 상대 경로입니다. 백업·이동 전 서버와 CLI를 모두 종료하고 `data` 전체와 직접 변경한 `games.yaml`, `overrides.json`, `classifier/characters.json`을 함께 복사하세요. JSON 단독으로는 북마크와 작업을 복원할 수 없습니다.

색상 캐시는 백업에서 생략할 수 있습니다. 샷 재분석이나 썸네일 변경 시 해당 색상을 다시 계산합니다. 기존 보관함에서 새 화면을 쓰려면 서버를 종료하고 **프로그램 파일만** 갱신한 뒤 다시 실행하세요. 기존 `data`와 직접 수정한 설정 파일은 유지합니다. 색상과 샷 탐색을 위해 기존 DB나 `shots.json`을 변환할 필요는 없습니다.

## 문제 해결과 개발

수집·편집·내보내기가 끝난 뒤 아래 명령으로 파일을 변경하지 않고 일관성을 확인할 수 있습니다. 첫 명령은 SQLite 무결성, JSON 일치 여부, 등록 출처와 분류를 검사합니다. 두 번째 명령은 미디어·샷·콘택트 시트와 활성 영상 전체 썸네일까지 검사합니다. 썸네일은 기본적으로 화면을 열 때 가져오므로 전체 검사를 원할 때만 `cache-images`를 먼저 실행하세요.

```powershell
.\.venv\Scripts\python.exe -m cutatlas verify
.\.venv\Scripts\python.exe -m cutatlas verify --media --images
```

| 증상 | 확인할 사항 |
|---|---|
| 수집 항목이 0개 | 대기열 오류, 게임·출처 키, 제목 필터를 확인합니다. 출처에 영상이 있어도 제외 규칙 때문에 0개일 수 있습니다. |
| YouTube 추출 오류 | `& $ca -m pip install --upgrade "yt-dlp[default]"` 후 Node.js 버전을 확인합니다. 차단·요청 제한이 표시되면 중지하고 서비스의 안내를 따르세요. |
| 영상이 사라졌거나 분석 결과가 없음 | `& $ca -m cutatlas reconcile`로 사라진 로컬 경로를 정리하고 해당 ID로 다시 다운로드 또는 분석합니다. |
| 카탈로그가 오래됨 | `& $ca -m cutatlas export` 실행 후 브라우저를 새로 고칩니다. |
| 포트 충돌 | 기존 CutAtlas 창을 확인하거나 `.\CutAtlas.cmd --port 8877`로 실행합니다. |
| Vite 개발 서버에서 API 오류 | 기본 백엔드 8765와 프런트엔드 5173을 각각 실행합니다. 일반 사용은 8765만 필요합니다. |

```powershell
powershell.exe -NoProfile -File .\setup.ps1 -Dev
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m tools.benchmark --rows 100000
Push-Location .\web
npm.cmd run check
npm.cmd run build
npm.cmd run test:e2e
Pop-Location
```

브라우저 테스트는 설치된 Chrome과 18876 포트를 사용합니다. Edge를 사용하려면 `$env:CUTATLAS_TEST_BROWSER = 'msedge'`를 먼저 설정하세요. 테스트와 벤치마크는 별도 임시 보관함에서 실행합니다. React 소스를 수정할 때는 `web`에서 `npm.cmd run dev`를 실행하고, 완료 후 `npm.cmd run build`로 로컬 서버용 빌드를 갱신하세요.

## License

이 저장소의 소스 코드는 [MIT License](LICENSE)로 제공됩니다.

`catalog.json`과 `games.yaml`에 담긴 YouTube 메타데이터(영상 제목, 채널명, 원본 URL 등), 게임 명칭, 그리고 연결된 제3자 영상·썸네일은 각 소유자의 권리이며 MIT 라이선스가 적용되지 않습니다. 공개 정적 카탈로그는 해당 영상을 YouTube 임베드와 원본 링크로만 보여줍니다.

프런트엔드에 번들된 제3자 패키지와 글꼴의 라이선스 고지는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 있습니다.
