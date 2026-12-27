<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/broccoli-lockup-horizontal-ko-white.svg">
    <img src="docs/assets/brand/broccoli-lockup-horizontal-ko.svg" alt="브로콜리 (Broccoli)" width="420">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/KIMROTT/bro_coli/releases/latest"><img alt="최신 릴리스" src="https://img.shields.io/github/v/release/KIMROTT/bro_coli?display_name=tag&style=flat-square"></a>
  <img alt="라이선스: MIT" src="https://img.shields.io/badge/license-MIT-22C55E?style=flat-square">
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%2F11-0078D4?style=flat-square">
  <img alt="한국어" src="https://img.shields.io/badge/한국어-Korean-22C55E?style=flat-square">
</p>

# 브로콜리 (Broccoli)

내 PC 위에서 실제로 일하는 한국어 AI 에이전트 데스크톱 앱입니다 (Windows 10/11 · BYOK · 서버 없음).  
프로그램 이름은 **브로콜리**, 도우미 캐릭터 이름은 **콜리**입니다. MIT 라이선스로 공개된 오픈소스 프로젝트입니다.

[**최신 릴리스 다운로드**](https://github.com/KIMROTT/bro_coli/releases/latest) · [소개 페이지](https://kimrott.github.io/bro_coli/) · [45초 소개 영상](https://kimrott.github.io/bro_coli/assets/teaser.mp4) · [화면 흐름 63장 (v0.8.0 앱 화면 지도)](https://kimrott.github.io/bro_coli/wireflow.html)

## 주요 기능

- **폴더 정리** — 다운로드·문서 폴더처럼 정리할 폴더를 맡기면 안전 이동 도구 4종(`fs_mkdir`·`fs_move`·`fs_batch_move`·`fs_plan_organize`)으로 이동 계획을 세우고, 승인 카드 1장으로 일괄 정리합니다. 정리한 뒤에는 `[정리 되돌리기]`로 되돌릴 수 있고, 기본 스킬 `folder-organizer`가 이 흐름을 안내합니다.
- **한글(.hwpx) 공문서·양식·지출결의서** — 한컴오피스 없이 순수 파이썬 엔진(`python-hwpx-automation 8.3.1`)으로 `.hwpx` 읽기·검수(`hwpx_read`·`hwpx_check`), 서식 그대로 양식 채우기·새 문서 생성(`hwpx_fill`·`hwpx_create`·`hwpx_convert`)을 합니다. 영수증 사진은 `hwpx_expense`·`hwpx_expense_batch`로 지출결의서(`.hwpx`)와 엑셀 품의서(`.xlsx`)로 만들고 `check_all` 점검과 합계 확인까지 마칩니다. 여러 장은 승인 카드 1장으로 최대 20건까지 한 번에 만듭니다.
- **내 PC 브라우저 연동** — PC에 이미 설치된 Microsoft Edge(없으면 Chrome)를 브로콜리 전용 프로필로 창 없이(헤드리스) 띄워 페이지를 읽고 클릭·입력합니다. 로그인·2단계 인증·캡차처럼 직접 조작이 필요할 때만 바탕화면에 실제 브라우저 창을 띄우고, 채팅의 **[조작 완료 · 계속 진행]** 카드로 이어받습니다. `file://`·localhost·사설망은 막고, 결제·제출 같은 위험 조작은 승인을 받으며, 민감 입력칸 입력은 거부합니다.
- **한국형 PII 가림** — 외부 AI로 보내기 전에 주민등록번호·전화번호·카드번호·계좌번호를 `[PII_종류_N]` 토큰으로 가리고, 응답은 로컬 메모리 매핑으로 복원합니다(DB·로그·파일에 저장하지 않습니다).
- **Google Gemini 무료 키로 1분 시작** — 온보딩·설정 › AI 연결 맨 위의 Google Gemini(카드 없이 무료 · 1분 완료)를 고르면 3단계 마법사가 안내합니다. Google AI Studio 열기와 단계별 이미지 가이드, 마법사가 열려 있는 동안 클립보드에서 `AIza…`/`AQ.…` 키 감지, 연결 확인 후 기본 모델(메인 Gemini Flash · 보조 Flash-Lite) 자동 설정까지 마치며, 키는 내 PC의 DPAPI 금고에만 암호화해 저장합니다.

## 지금 상태 (v0.9.4)

- **v0.9.4**: 로고를 새 미니멀 벡터 로고(오디오 파형)로 바꿨습니다. 어두운 타일(#0A0F0C) 위에 둥근 막대 5개(#22C55E)가 선 오디오 파형 모양이고, 앱 아이콘(16~256px 9프레임)·트레이 아이콘(흰색/먹색)·파비콘·앱 사이드바·실행 로딩·소개 페이지 헤더와 히어로·공유 배너까지 한 모양으로 맞췄습니다. 작은 크기(16~48px)는 막대 사이 간격이 뭉개지지 않도록 정수 픽셀 기준으로 따로 그려 16px에서도 막대 5개가 분리되어 보입니다. 기능·음성·보안 로직은 바뀐 것이 없습니다.
- **v0.9.3**: 속도·알람음·UX 패치입니다. "스크롤 좀 많이 내려줘"·"좀만 더"·"위로 올려줘" 같은 단순 스크롤과 직전 명령 이어받기를 LLM 없이 바로 실행하고, "네이버 열어줘, 네이버."처럼 반복·구어체가 섞인 단순 사이트 열기도 즉시 URL로 엽니다. 화면 조작에서는 요청하지 않은 클릭을 막고 목표 사이트가 열리면 바로 끝내며, 캡처 1장으로 키·문자 입력을 연속 3동작까지 할 수 있게 해 불필요한 캡처와 모델 왕복을 줄였습니다. 세션이 없을 때 전역 단축키로 단순 명령을 내려도 새 대화가 몰래 생기지 않고, 외부 TTS 대신 완료·승인 필요·오류 때만 0.18~0.25초짜리 로컬 알람음이 울립니다(설정에서 끄기 가능). 말풍선은 짧은 답변도 한 줄로 자연스럽게 보이게 다듬고 시스템 응답 문구를 "~했어요"체로 통일했습니다.
- **v0.9.2**: 보안·안정성 패치입니다. 다운로드·첨부·메일에서 읽은 파일 내용이 이어지는 간접 인젝션을 막도록 파일 읽기를 오염원으로 넣고, 오염 상태에서 터미널·파일 쓰기·삭제·외부 전송·브라우저 조작은 승인 카드를 거치게 했습니다. 승인 카드에는 어떤 파일·출처의 문구에 따라 호출됐는지 함께 보여 줍니다. 보기만 하기에서도 주소·검색어에 긴 문장·비밀값·base64·16진 토큰·잘게 나눈 토큰이 실리면 막습니다. 모델이 다른 도구 문법(DSML)을 쓰거나 JSON 이 잘리거나 action 을 틀리면 형식 오류로 분류해 한 번만 다시 요청하고, 빈 응답의 `finish_reason` 과 형식 오류율·유형을 상태와 로그에 남깁니다. 비밀값을 가려 보여 준 경우에는 답변 끝에 안내를 자동으로 붙이고, 설정 화면의 즉시 명령 수 표기도 실제 130개로 맞췄습니다.
- **v0.9.1**: 전역 단축키 핫픽스입니다. v0.9.0에서 어떤 단축키를 눌러도 아무 반응이 없던 문제를 고쳤습니다. 원인은 전역 키 감지 코드에서 시간 모듈을 불러오지 않아 실제 키 이벤트마다 오류가 나고, 그 오류가 조용히 묻히던 것이었습니다. 이제 어떤 조합으로 바꿔도 즉시 동작하고, 단축키 등록 실패·처리 오류·훅 중단은 설정 화면의 음성 상태 줄과 `logs\voice.log` 파일에 함께 남습니다.
- **v0.9.0**: 음성·화면 조작 구조를 비동기로 다시 짰습니다. 말하는 것(마이크·인식·단계 말풍선)과 일하는 것(Drive·브라우저·문서 실행)을 분리해 작업 중에도 대화와 취소가 멈추지 않습니다. Shift 를 먼저 떼도 PTT 가 끝나지 않던 잠김 버그, PTT 키 입력이 진행 중 조작을 일시정지로 실패시키던 충돌, 창 제목만 보고 실패로 단정하던 확인 오판을 근본 수정했습니다. 화면 조작은 상주 UI Automation(좌표 없이 버튼 실행)과 브라우저 DOM/CDP 를 먼저 쓰고, 유튜브 타임라인 이동·재생, Gmail 작성, 최근 문서·한글 문서 열기는 LLM 없이 바로 실행하는 단골 앱 레시피로 처리합니다. 짧은 확인음(TTS, 기본 꺼짐)과 말하는 동안 중간 글자 미리 보기(대형 모델 0.5초 간격), 상시 모드 무음 0.6초 끝점 검출을 더했습니다.
- **v0.8.6**: 긴급 안정화·보안 패치입니다. 음성 인식 실패·시간 초과와 화면 조작 실패 때 말풍선이 멈춰 있던 문제를 고치고, 두 대화가 동시에 마이크·화면을 쓰지 못하게 전역 락을 걸었습니다. 화면 조작은 단축키·글자 찾기 → 좌표 클릭 → 2회 실패 시 정지 순서로 바뀌었고, 빈 홈 화면에는 [새 대화 시작하기] 버튼과 음성 PC 조작 안내가 생겼습니다. Whisper가 이미 설치돼 있으면 다시 내려받지 않고, 보안 감사에서 나온 Win+R·실행 창 입력 차단, 화면 캡처 오염 처리, 업데이트 주소 제한, 자체 데이터 폴더 보호를 반영했습니다.
- **v0.8.5**: v0.8.4.1 핫픽스와 같은 내용을 3자리 버전으로 다시 올렸습니다. 기존 v0.8.4 앱은 3자리 버전만 비교하므로, 이제 v0.8.4 사용자도 인앱 업데이트 알림으로 v0.8.5를 받습니다. Drive 마지막 스크린샷 뒤 모델이 빈 응답을 3번 보내도 실패로 끝내지 않고 완료된 도구 단계 기반 요약으로 정상 완료합니다. 빈 응답 원인(`finish_reason`, `http_status`, `model`, `response_chars`, `completion_tokens`)은 실행 진단 이벤트와 warning 로그에 남깁니다.
- **음성 인식 개선** — 로컬 Whisper **Small(CPU 전용)** 과 **Large-v3-turbo-q5_0(GPU 전용·CUDA)** 를 설정과 최초 음성 설정 모달에서 고르고, Large 선택 시 NVIDIA 그래픽 카드 스캔 결과를 확인한 뒤 설치합니다. 한국어 기본 명령어와 자주 쓰는 영문 앱·기능 용어를 `initial_prompt` 힌트로 넣어 한·영 혼합 발화를 인식하고, 무음·환각 필터와 구어체 정규화는 그대로 유지합니다. Large(GPU) 서버는 백그라운드에서 0.5초 무음으로 미리 예열해 첫 발화 지연을 줄입니다.
- **Drive·음성 응답 속도** — Drive 화면 캡처를 WebP로 축소·전송하고 미지원 모델은 PNG로 자동 폴백합니다. 축소본 좌표는 원본 화면 좌표로 정확히 되돌리고, 정밀 재시도가 필요하거나 연속 실패하면 원본 해상도 PNG로 다시 보냅니다. 음성 명령·Drive 조작에만 쓸 초고속 모델을 일반 대화 모델과 따로 지정할 수 있고, 키가 없으면 일반 대화 모델로 폴백합니다.
- **Drive 복구·브라우저 검색** — 연속 스크린샷은 모델 요청에 최신 1장만 유지하고 이전 캡처는 짧은 텍스트로 바꿉니다. 빈 응답이 오면 이미지를 축소·PNG↔WebP 변환하고 단축키·텍스트 안내 힌트를 붙여 재시도하며 원인을 로그에 남깁니다. "현재 브라우저 검색창에 ~ 검색해줘"·"주소창에 ~ 쳐줘"는 마우스 좌표 클릭 대신 브라우저 포커스 확인 후 `Ctrl+L` → 입력 → `Enter`로 처리합니다.
- **UI 다듬기** — 테마 전환은 클릭한 버튼 중심에서 화면 끝까지 둥글게 퍼지는 0.5초 애니메이션으로 바꾸고 잔상·늦게 바뀌는 타이틀바·클릭 후 포커스 테두리를 정리했습니다. 전역 단축키 모달은 안내 박스를 클릭한 뒤 단축키를 받고, `Ctrl+Space`·`Shift+F9`·마우스 측면 버튼 지정을 안내합니다.
- **이어지는 기능** — 무료 즉시 명령 130개, PTT 선점과 말풍선, 10분 주기 업데이트 알림, PC 마이크 선택·레벨/녹음 테스트, Whisper 무음·환각 차단, 내 PC Edge/Chrome 연동, 한글(.hwpx) 문서 도구.
- **규모** — 내장 도구 **45개**(Drive 7종 · 단골 앱 레시피 1종 포함) · 기본 스킬 **43종** · 세부 설정 **144개** · 테스트 **1614 passed · 2 skipped** (2026-12-27, 네트워크 없이; 실제 Windows 훅 테스트 1개는 환경변수를 켤 때만 실행)
- 릴리스 노트: [`docs/RELEASE-0.9.4.md`](docs/RELEASE-0.9.4.md) · [`docs/RELEASE-0.9.3.md`](docs/RELEASE-0.9.3.md) · [`docs/RELEASE-0.9.2.md`](docs/RELEASE-0.9.2.md) · [`docs/RELEASE-0.9.1.md`](docs/RELEASE-0.9.1.md) · [`docs/RELEASE-0.9.0.md`](docs/RELEASE-0.9.0.md) · 설계 문서: [`docs/PLAN-v0.9.0.md`](docs/PLAN-v0.9.0.md) (이전 노트: [`docs/RELEASE-0.8.6.md`](docs/RELEASE-0.8.6.md) · [`docs/RELEASE-0.8.5.md`](docs/RELEASE-0.8.5.md))

## 실행 (개발) & 다운로드

**바로 실행 (Windows 10/11)** — [Broccoli-Setup-0.9.4.exe](https://github.com/KIMROTT/bro_coli/releases/latest/download/Broccoli-Setup-0.9.4.exe)를 내려받아 실행합니다. Release [v0.9.4](https://github.com/KIMROTT/bro_coli/releases/latest)에 `Broccoli-Setup-0.9.4.exe.sha256`가 함께 있습니다. 사용자 단위 설치라 관리자 권한이 필요 없고, 제거해도 데이터(`%LOCALAPPDATA%\Broccoli`)는 보존됩니다. 코드 서명이 없어 SmartScreen 경고가 뜨면 [추가 정보] → [실행]을 눌러 주세요.

**소스에서 실행**

```powershell
cd <프로젝트 폴더>
uv venv                        # 최초 1회
uv pip install -e ".[dev]"     # 최초 1회 (또는 의존성 변경 시)
uv run python -m broccoli --no-browser
# → 콘솔에 나오는 "화면 주소(토큰 포함)"를 브라우저에 붙여넣습니다
```

- 테스트: `uv run pytest -p no:warnings` → **1614 passed · 2 skipped** (가짜 공급자·가짜 MCP 서버·가짜 CDP 서버, 네트워크 없이)
- 데이터 폴더(개발): `BROCCOLI_DATA_DIR=.\data` (`scripts/dev.ps1`이 설정해 줍니다)
- 포장(선택): `powershell -ExecutionPolicy Bypass -File scripts\build.ps1 [-Installer]` → `dist\Broccoli\Broccoli.exe`(창 모드, 인자 없이 실행) · `dist\Broccoli-portable-0.9.4.zip` · (`-Installer`) `dist\Broccoli-Setup-0.9.4.exe`. 창 모드 강제 `--window`, 끄기 `--no-window`. 라이선스 고지 `THIRD_PARTY_NOTICES.md`·`LICENSE`·`licenses/`가 배포 폴더 최상위와 `_internal` 양쪽에 들어갑니다.
- 공개 배포: 소개 페이지 **https://kimrott.github.io/bro_coli/** (저장소 `KIMROTT/bro_coli`의 루트 `index.html`·`assets/`가 소개 페이지이고, 앱 소스·테스트·문서도 MIT로 함께 공개합니다) · 앱 업데이트 확인 기본 저장소(`updates.repo`)도 `KIMROTT/bro_coli`입니다.

## 기여하기

브로콜리는 MIT 라이선스 오픈소스입니다. 버그 제보·기능 제안·새 스킬 제안·코드 수정 모두 환영합니다.

- 시작하기: [CONTRIBUTING.md](CONTRIBUTING.md)
- 보안 문제 신고: [SECURITY.md](SECURITY.md) (공개 이슈에 비밀값을 적지 마세요)
- 이슈 템플릿: 버그 신고 · 기능 제안 · 새 스킬 제안 (`.github/ISSUE_TEMPLATE/`)
- PR 전에 `uv run pytest -p no:warnings -o addopts="" -q`를 돌려 주세요.

## 라이선스

- 앱 코드·문서: [MIT License](LICENSE)
- 기본 스킬 일부와 hangeul-gosu 등 제3자 구성요소: 각 원저작물 라이선스 — [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), 원문 모음 `licenses/`
- 글꼴: NemoBandeut(네모반듯체)·Paperlogy·PixelKkwakchan13 — SIL Open Font License 1.1 (`licenses/fonts/`)
- 브랜드 로고·심볼·클레이 에셋: 브로콜리 프로젝트 소유 (워드마크 글꼴은 NemoBandeut, OFL 1.1)

## 폴더

```
docs/                 설계 문서 (00-master-spec-v1.7.md 가 기준, screenshots/ 화면 캡처)
src/broccoli/        앱 코드 (api / core / llm / tools / secrets / db / web)
tests/                테스트 (네트워크 없이 실행)
scripts/              개발 도우미 (dev.ps1, fake_openai.py — 수동 UI 확인용 가짜 AI 서버)
packaging/            PyInstaller 스펙(broccoli.spec)·진입점·Inno Setup 설치 스크립트(installer.iss)
LICENSE               앱 자체 라이선스(MIT) · THIRD_PARTY_NOTICES.md 제3자 고지 요약 · licenses/ 라이선스 원문 모음
CONTRIBUTING.md       기여 안내(한국어) · SECURITY.md 보안 신고 · .github/ 이슈·PR 템플릿
data/                 개발용 데이터 (git 제외)
dist/                 빌드 산출물 (git 제외, scripts/build.ps1 로 재생성)
```

## 화면 구성 (web/)

| 파일 | 역할 |
|---|---|
| `tokens.css` | 디자인 토큰 단일 파일 — 색·폰트 크기·여백·둥글기·모션·라이트/다크·유리·브랜드 (다른 CSS에는 색 상수를 쓰지 않습니다) |
| `style.css` | 레이아웃·컴포넌트 (`var(--…)` 만 사용). 유리 효과는 사이드바·툴바·입력 도크에만 씁니다 |
| `icons.js` | Phosphor Icons(MIT) 스프라이트 헬퍼 `phIcon("이름")` |
| `app.js` | 해시 라우터·실행 토큰·`/api/usage` 위젯·`settings.js` 지연 로드 |
| `chat.js` / `skills.js` / `memory.js` / `settings.js` / `onboarding.js` / `voice.js` | 화면별 렌더 (대화·승인/질문 카드 · 스킬 편집기 · 기억/성격 탭 · 설정 + '사용량 상세' · 온보딩 4단계 · 음성·PTT 설정과 모드/단축키 모달) |
| `kb.js` / `cron.js` / `gemini_wizard.js` / `api_help.js` / `bell.js` / `vault_ux.js` / `modal.js` / `motion.js` | 내 자료 · 예약 · Google Gemini 키 마법사 · API 키 도움말 · 완료 알림음 · 키 금고 UX · 모달 · 모션 |
| `assets/api-guide/` | Google Gemini 무료 키 발급 단계별 안내 이미지 6장 (`gemini-step1~6.webp`) |
| `fonts/` | Paperlogy · NemoBandeut · PixelKkwakchan13 글꼴 (OFL 1.1) — `fonts/README.md` |
| `brand/` | 브랜드 SVG — 다크 타일(#0A0F0C) 위 파형 5막대(#22C55E) `broccoli-app-icon.svg` · 투명 파형 `broccoli-symbol.svg` (아이콘·파비콘 일괄 생성: `scripts/build_brand_assets.py`) |
| `vendor/` | 오프라인 벤더링(MIT): Phosphor 스프라이트(`phosphor/phosphor-sprite.svg`, `@phosphor-icons/core` 2.1.1, 아이콘 23종) — 출처는 `vendor/README.md`에 있습니다 |

- **Windows 데스크톱 전용** — 모바일/좁은 화면 레이아웃은 두지 않습니다.

<details>
<summary>이전 버전 및 마일스톤 기록 보기 (v0.5.0 ~ v0.8.0 · M1~M5)</summary>

### 이전 릴리스 노트 (v0.7.5 ~ v0.5.1)
- **v0.8.0 — 승인 카드 축소 · 첫 화면 지연 로드 · 쉬운 문구**: ① 스마트 모드 세션·영구 허용, 위험 클릭 범주 기억, 승인 전 대상·지출 값·OCR 원문 검증, `hwpx_expense_batch` 승인 카드 1장(최대 20건), 허용 폴더 안 새 한글 문서 자동 생성. ② 첫 화면 JS 855 KB → 439 KB(−49%). ③ 시작 카드·설정 문구를 쉬운 말로 다듬고 옛 키 관련 표현을 정리했습니다. 릴리스 노트: [`docs/archive/releases/RELEASE-0.8.0.md`](docs/archive/releases/RELEASE-0.8.0.md)

- **v0.7.5 — 핫픽스: 업데이트 버전 표시 · 영수증 OCR·환각 방지 · Gmail 첫 클릭 · 클릭 안전장치**: ① 설정 › 앱 정보의 업데이트 안내가 이전 버전을 캐시해 보여 주던 문제를 고쳐, 버전을 `__init__.py` 한 곳에서만 읽고 앱 버전이 바뀌면 캐시된 업데이트 상태를 다시 계산합니다. ② 한 사진에 좌우로 나란히 놓인 영수증 2장을 세로 여백으로 나눠 각각 OCR하고, 깨진 OCR·저해상도 이미지는 안내와 `[판독 불가]` 가드레일로 추측·복붙을 막습니다. `hwpx_expense`는 넘긴 거래처·날짜·금액·주소가 OCR 원문에 없으면 승인 카드와 결과에 경고를 띄웁니다. ③ Gmail 보내기 첫 클릭은 이름이 정확히 같은 요소를 우선 선택해 `보내기 옵션 더보기`와의 혼동을 없앴습니다. ④ 브라우저 클릭은 비활성·가려진 요소를 먼저 제외하고, 화면 변화가 없던 같은 요소를 반복 클릭하지 않고 다른 후보를 안내합니다. 릴리스 노트: [`docs/archive/releases/RELEASE-0.7.5.md`](docs/archive/releases/RELEASE-0.7.5.md)
- **v0.7.4 — 핫픽스: 영수증 한글 OCR · Gmail 보내기 첫 클릭**: ① 휴대폰으로 찍은 세로 영수증 사진은 EXIF 회전 정보를 픽셀에 반영해 OCR 전에 바로 세우고, 투명 배경은 흰색으로 깔고, 작은 영수증은 확대·회색·대비 보정합니다. OCR은 한글 인식기(`ko`)가 있을 때만 돌고, PowerShell 출력이 CP949여도 한글이 깨지지 않게 읽습니다. ② Gmail 보내기 버튼처럼 `aria-label`·`data-tooltip`·`innerText`에 양방향 제어 문자(`U+202A`~`U+202E`, `U+200E`, `U+200F`)가 섞여 있어도 제거한 뒤 부분 매칭해 첫 클릭에 바로 누릅니다. 릴리스 노트: [`docs/archive/releases/RELEASE-0.7.4.md`](docs/archive/releases/RELEASE-0.7.4.md)
- **v0.7.3 — 핫픽스: Gmail 보내기 iframe 오인 · 지정 영수증 출처 보호 · 지출결의서/품의서 둘 다 만들기 · UI 문구**: ① Gmail `contacts.google.com/widget/hovercard` 같은 서브프레임 이동이 현재 탭 URL·직접 조작 카드 사이트·요소 탐색을 덮어쓰지 않도록 항상 최상위 프레임(top frame) 기준으로 읽고 클릭합니다. 메인 프레임(mail.google.com)에서 보내기 버튼(`role=button`, aria-label·글자 보내기/Send, `div[data-tooltip*="보내기"]`)을 우선 탐지합니다. ② 사용자가 특정 영수증 이미지 경로를 지정하면 그 파일만 `fs_read`로 읽어 OCR·이미지 결과를 사용하고, 같은 폴더의 `expense_data.json`·임시 문서를 뒤져 값을 대체하지 못하게 가드·시스템 규칙·영수증 정리 스킬을 보강했습니다. ③ 지출결의서와 품의서를 함께 요청하면 `.hwpx`와 `.xlsx`를 둘 다 만들고 최종 답에 두 파일 경로를 모두 표시합니다. ④ 도구 칩의 `skills/expense-report.md 읽기` 같은 내부 스킬 경로·영문 슬러그를 "영수증 정리 안내 읽기"처럼 쉬운 한국어로 정리했습니다. ⑤ README의 테스트 수·규모 문구와 실제로 없는 트레이 아이콘 언급을 정리했습니다. 릴리스 노트: [`docs/RELEASE-0.7.3.md`](docs/RELEASE-0.7.3.md)
- **v0.7.2 — 멀티턴 첨부 맥락·Gmail 받는사람·2FA 오판·UI 문구·브랜드 v1.1·MIT 오픈소스**: ① 직전 턴 이미지의 글자 추출과 직전 답변을 다음 턴 프롬프트에 계속 전달하고, 이미지가 생략된 후속 스텝에서도 추출 내용을 유지. 저장 위치를 말하지 않거나 "임의로" 맡긴 요청은 다시 묻지 않고 기본 폴더(`문서\브로콜리`) 또는 지정 폴더에 바로 저장. ② Gmail 같은 로그인된 앱 화면을 2단계 인증 대기로 오판하던 가드를 제거하고, 받는사람 콤보박스 입력·Enter 칩 확정·제목·본문 연속 입력을 실제 DOM 에서 확인. 같은 화면의 `browser_read` 재호출은 입력 결과 캐시로 차단. ③ 진행률 문구 중복(`직접 조작 요청 · 직접 조작 요청: …`), 단계 수 불일치(스킬 칩 제외), 내부 영문 도구·스킬 이름 노출, 경로 마크다운 이스케이프 오타 수정. ④ 브랜드 v1.1 적용 — 앱 `.ico`, 파비콘·PWA 아이콘, 클레이 히어로·OG 썸네일, README 한글 락업. ⑤ MIT 라이선스 전환, 한국어 기여·보안 안내, 이슈·PR 템플릿, 제3자 라이선스 원문(`licenses/`)·설치 파일 포함 검증.
- **v0.7.1 — 핫픽스: 지출결의서·품의서 내장 도구 · 맥락 이어받기 · Gmail 받는사람 입력 · 제목 번호 · 진행률 문구**: ① 지출결의서(.hwpx)·엑셀 품의서(.xlsx)를 새 내장 도구 `hwpx_expense`가 브로콜리 안에서 만들고 `check_all` 점검(`고칠 것 0`)·합계 확인까지 마침 (외부 파이썬·pip 설치 불필요, 동결 EXE용 내장 파이썬 실행기·gosu `hwpx` 이름 충돌 제거 포함). ② 동적 프롬프트에 `직전 턴 이어받기`·`이 대화에서 이미 확인한 것`을 붙이고, 이미 불러온 `tool_load` 그룹·검색한 `skill_search` 질문·읽은 스킬은 다시 실행하지 않고 캐시 안내만 반환. ③ 화면 요소 수집이 입력칸을 먼저 모으고 조상 `aria-label` 별칭(받는사람·참조·제목…)을 찾아 Gmail 받는사람 combobox 입력 성공, `browser_read`는 같은 화면에서 두 번째부터 `repeated: true`. ④ hangeul-gosu 제목 번호 중복 정리(`## I. 계약 당사자` → `1. 계약 당사자`). ⑤ 진행률 바는 단계 계획이 있을 때만 `완료/계획 · %`, 없으면 `실행 중 · N단계`(max_steps를 분모로 쓰지 않음). ⑥ 단순 텍스트 정리는 파일 탐색을 건너뛰고, 답변 본문에 내부 도구 이름 대신 쉬운 말을 씀. 릴리스 노트: [`docs/archive/releases/RELEASE-0.7.1.md`](docs/archive/releases/RELEASE-0.7.1.md)
- **v0.7.0 — 토큰 절감·리치 에디터·PII 가림·hangeul-gosu·진행률 바·친근한 비서형**: ① 도구 그룹 지연 로딩(`tool_load`)과 스킬 인덱스 온디맨드(`skill_search`)로 일반 질문 프롬프트 15,874→6,614자(-58.3%), 정적 프리픽스 12,931→6,390자(-50.6%, 캐시 구조 유지). ② `browser_type`이 `contenteditable`·`role="textbox"`·`aria-label` 리치 에디터를 실제 클릭·키보드 입력으로 지원(Gmail 받는사람 칩 Enter 확정 포함). ③ 외부 AI 전송 전 주민등록번호·전화번호·카드·계좌번호를 `[PII_종류_N]` 토큰으로 가리고 응답에서 로컬 메모리 매핑으로 복원(DB·로그·파일 미저장). ④ hangeul-gosu(MIT) 엔진·`fill_form.py`·`check_all.py`·견본/프리셋 이식, 깨진 양식 4종 삭제, 한국형 스킬 3종(영수증→지출결의서/엑셀 품의서, 9개 사이트 본인인증 바통터치, 비즈니스 메일·카톡 톤) 추가(스킬 43개, 번들 v8). ⑤ 입력창 위 실시간 진행률 바(클릭 시 파일·도구 목록 펼침), 「내 자료」 화면 정리(임베딩 설정 개발자 모드 이동·폴더 버튼·제목 가독성), Press Scale·Spring 모션. ⑥ 기본 SOUL 프리셋 '친근한 비서형' 추가·기본 적용. 릴리스 노트: [`docs/archive/releases/RELEASE-0.7.0.md`](docs/archive/releases/RELEASE-0.7.0.md)
- **v0.6.4 — 캐시 계측·프리픽스 고정·입력창·로그인 승인**: ① 프롬프트 캐시 적중 계측 — `llm_usage`에 `cache_read_tokens`·`cache_write_tokens` 추가(스키마 v13), OpenAI·DeepSeek·Gemini·Anthropic 응답에서 캐시 토큰을 읽어 저장하고 `input_cache_read` 할인 단가가 있는 모델은 적중분에 할인 단가 적용. 사용량 상세에 캐시 적중이 있을 때만 `캐시 적중 N (P%)` 표시. ② 정적 프롬프트 프리픽스 고정 — 한글·브라우저 조건부 규칙, 장기 기억, 목표 관련 스킬 후보를 동적 꼬리로 옮기고 스킬 카탈로그는 고정 순서 유지(내용 손실 없음). ③ `fs_search` 시간·파일 수·용량 상한으로 넓은 폴더의 `env` 검색 지연 방어(정상 `env.md` 검색 유지). ④ 입력창 순서 `[모델] [생각 깊이] [↑]`, 드롭다운 모델명 `회사/` 접두사 제거(내부 ID 유지), 좁은 창 겹침 수정. ⑤ 같은 사이트 저장 로그인(아이디·비밀번호·로그인 버튼) 최초 1회 묶음 승인(다른 도메인 이동 시 해제), 로그인 버튼 클릭 전 종료·2단계 인증 대기 전환 가드. 릴리스 노트: [`docs/archive/releases/RELEASE-0.6.4.md`](docs/archive/releases/RELEASE-0.6.4.md)
- **v0.6.3 — 핫픽스·UI 정리**: ① 취소된 브라우저 작업 잔존 루프 수정 — 직접 조작 카드 [취소] 시 대기 목표·입력 상태·브라우저 창을 완전히 정리하고, 대기 중 취소도 대화 이력에 턴 종료를 남기며, 바로 앞 실행이 브라우저 대기 중 취소됐으면 새 질문의 시스템 안내에 '이전 작업 재개 금지·취소된 스킬 재실행 금지'를 넣음. ② 민감 파일·보안 금고 거부는 다른 검색·셸 명령으로 우회하지 않고 즉시 일반적인 거절 답변으로 종료(안내·사유에서 내부 파일명 제거). ③ 직접 조작 카드 대기 중에는 '승인됐어요' 안내를 숨기고 [조작 완료 · 계속 진행] 뒤에만 표시(승인 배지가 엉뚱한 칩에 붙던 매칭도 수정). ④ 생각 깊이 조절을 입력창 모델 선택 바로 왼쪽으로 꺼내고 더보기 메뉴에는 자율 목표·대화 내보내기만. ⑤ 설정 › 앱 정보를 한 줄 상태 + [업데이트 확인] + [변경 내역 보기]로 간결하게(일반 모드), 개발자 저장소 편집은 두 줄 + 줄바꿈 방지. ⑥ 사용량 '요금 단위' → '토큰', 모델명 `models/` 접두사 제거·합산. ⑦ 개발자 고급 값 모달 제목·안내 중복 제거. 릴리스 노트: [`docs/archive/releases/RELEASE-0.6.3.md`](docs/archive/releases/RELEASE-0.6.3.md)
- **v0.6.2 — 진단 보고서 반영(보안·버그·토큰·문구)**: ① 보안: 셸 `Get-Content .env`·와일드카드·상대경로 민감 파일/금고 접근 차단, 프롬프트 인젝션 후 `browser_open`·`web_search` 반출 검사, 유니코드 점 SSRF 우회 차단, 마스킹 패턴 확장(`glpat-`·`npm_`·`pypi-`·`ya29.`·`SG.`·`dop_v1_`·`token=` 등), MCP 등록 비밀값 금고 참조 저장·응답 마스킹, 삭제 미리보기 정션 차단, 업데이트 주소 호스트 엄격 검증, 기억 추출 개인정보 제외·중복 사실 병합. ② 버그: 간편인증 페이지에서 2FA 카드 대신 실제 브라우저 창·안내 유지, 대화 재진입 시 승인/질문/조작/로그인 카드 복원, 시작 마법사 재실행 시 SOUL·설정 보호, 제안 카드 버튼 잠금 제외, 사용량 위젯에서 상세 팝업 열기, 보안 로그인 카드 성공 후 제거, SSE 재연결 상한 시 잠금 해제·카드 복구, 오류 원문 숨김, `approval_auto`·`browser_login_filled` 표시. ③ 토큰: 도구 카탈로그 13,731→5,189자, 스킬 인덱스 7,862→약 2,400자(목표 기반 20개), 한글·브라우저 장문 규칙 조건부 분리로 실제 목표 기준 정적 프롬프트 31,482→약 17,500자(-44%), 오래된 스텝 관찰 요약·최근 2스텝만 원문, 첨부는 첫 호출만 원문, 기억/스킬 정리 게이트 강화·기존 스킬 본문 예산 7,000→2,000자, 변이 블록을 카탈로그 뒤로 옮겨 캐시 접두 보존, 스트리밍 `include_usage` 요청·스마트 판정 `judge` 사용량 기록. ④ 문구·설정: 설정 분류/항목 수 동적 표시, 자주 쓰는 설정 일반 모드 승격, 중복 모델 설정 통합·`YOLO` 제거, 자율 목표·생각 깊이·내보내기를 더보기 메뉴로, 첫 화면·도움말·스킬·내 자료의 개발자 용어 순화. 릴리스 노트: [`docs/archive/releases/RELEASE-0.6.2.md`](docs/archive/releases/RELEASE-0.6.2.md)
- **v0.6.1 — 키 금고 타이밍 · 모델 배지/공급자 탭 · 유료 전용 모델 즉시 중단**: ① 저장/연결 시 스크램블 1.0초 → `••••••••` 잠금 → SVG 체크 드로우 + "내 PC 금고에 안전하게 암호화됐어요" 안내를 최소 2.0초 유지한 뒤 다음 단계/모달 닫기(온보딩·마법사·설정 3곳 공통), ② Hold to Delete 2.0초로 연장하고 짧게 눌렀다 떼면 "2초 동안 길게 눌러 주세요" 안내, ③ 모델 바꾸기 상단 탭은 키를 저장했거나 URL 연결을 완료한 공급자만 노출(미설정 직접 입력·내 PC 숨김), ④ 모델 목록에서 `gemini-omni-*`·`gemini-4-argon` 제외, ⑤ 모든 채팅 모델에 배지 부착(신형 `gemini-4-hydrogen`/`helium` 포함, 기본 `(표준)`), ⑥ 유료 전용 모델(`gemini-4-carbon`·`neon`·`gemini-3.1-pro-preview`·`gemini-pro-latest` 등)이 무료 키 403/429/권한 오류를 내면 flash-lite 폴백·재시도 없이 즉시 중단하고 한국어 안내 표시, ⑦ 자동 스킬 저장 게이트 강화 — 끝까지 성공(done)·검증 완료한 복잡한 다단계 절차만 스킬 후보로 올리고 실패·중단·사용자 넘김(handover/blocked/failed) 작업과 도구 1~2회 단순 작업은 스킬로 저장하지 않음(반복 성공·사용자가 저장을 요청한 경우 예외). 릴리스 노트: [`docs/archive/releases/RELEASE-0.6.1.md`](docs/archive/releases/RELEASE-0.6.1.md)
- **v0.6.0 — 무료 키 지연·실패 근본 수정 · 키 금고 UX · 랜딩 개편**: ① 채팅 모델만 노출(이미지·음성·임베딩 등 비채팅 모델과 `models/` 접두사 제거, 폴백 후보에서도 `nano-banana` 등 차단), ② 온보딩 무료 시작은 `gemini-3.5-flash-lite`, 우측 Google Gemini·설정 직접 입력은 `gemini-3.8-flash` 기본, ③ 요청 타임아웃 60→30초·일시 오류 재시도 2→1회(최대 2회 시도)·재시도 중 실시간 안내, ④ 내 자료 폴더 0건이면 `kb_search` 도구 노출 안 함, ⑤ flash-lite용 플래너 JSON 파서·프롬프트 강건화, ⑥ API 키 스크램블 잠금·체크 드로우·오류 흔들림·1초 길게 눌러 삭제(마법사·온보딩·설정 3곳), ⑦ 채팅방 모델 바꾸기에서 키 있는 모든 공급자 전환, ⑧ 채팅·알림 마이크로 인터랙션(Shimmer·텍스트 스왑·토스트 스택·삭제 접힘·입력 디졸브, 300ms 이하·모션 축소 대응), ⑨ 소개 페이지 밝은 화이트+그린 개편(분량 35%, 높이 38%, 전후 슬라이더·3D tilt·카드 묶음·카운트업·자석 호버). 릴리스 노트: [`docs/archive/releases/RELEASE-0.6.0.md`](docs/archive/releases/RELEASE-0.6.0.md)
- **v0.5.8 — Google AI Studio 신형 `AQ.` 키 긴급 패치 · 인앱 'API 발급 도우미' 이미지 가이드**: ① AI Studio 가 새로 발급하는 인증 키(`AQ.` + 42~120자, 보통 53자)를 마법사 클립보드 감지·수동 입력 검증·저장 엔드포인트에서 모두 허용(`AIza` 키는 그대로), ② 목록에 줄여 보인 키(…)나 잘린 키를 붙여넣으면 "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요" 안내(클라이언트·서버 양쪽), ③ 검증 중 401/403 이 나오면 `aiplatform.googleapis.com` 에 가벼운 실호출로 Vertex(Agent Platform) 전용 키인지 판별해 결과를 설정(`providers.gemini.key_kind`)에 남김 — Vertex 전용 키는 금고에 저장하지 않고 AI Studio 용 키를 안내, ④ 방금 만든 키의 활성화 지연(최대 1분, 401 UNAUTHENTICATED)은 1회 자동 재시도 후 "방금 만든 키는 활성화까지 최대 1분 걸릴 수 있습니다" 안내, ⑤ 안내 문구 "AIza 또는 AQ.로 시작하는 키" 로 수정, ⑥ 인앱 'API 키 도움말' 의 Google Gemini 탭에 실제 AI Studio 화면 캡처(6단계, 개인정보는 불투명 검은 박스로 가림·빨간 번호/박스/화살표 주석)로 만든 단계별 이미지 가이드 + 마법사 1단계 **[발급 가이드 보기]** 버튼, ⑦ 로그 마스킹·기억 차단·의심 URL 반출 패턴에 `AQ.` 키 추가, ⑧ 실측 중 발견한 버그 수정 — 연결 확인용 프로브 모델이 `geMINI` 의 'mini' 키워드에 걸려 Live API 전용 모델(예: `gemini-4-live`)을 골라 실패하던 문제(이제 `pick_gemini_models` 로 고른 채팅 모델 사용). 실측: 실제 발급한 `AQ.` 키로 온보딩 검증 통과 → 실제 Gemini 채팅 응답 성공(응답 "안녕하세요, 저는 사용자님의 브로, 콜리에요!") → 테스트 키 삭제·401 확인·프로젝트 제거. 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.8.md`](docs/archive/releases/RELEASE-0.5.8.md)
- **v0.5.7 — 보안 패치**: 보안 점검에서 확인된 항목을 고쳤습니다. ① 브라우저 도구의 숫자형 IPv4(`127.1`·`2130706433`·`0x7f000001`·`0177.0.0.1`) SSRF 우회 차단 + 차단 페이지 즉시 폐기 + `browser_read`·`browser_screenshot` 현재 페이지 재검사, ② `fs_search`·`fs_large_files`·`fs_plan_organize`·KB 색인이 NTFS 정션을 따라 허용 폴더 밖을 읽던 문제 수정, ③ 외부 콘텐츠를 읽은 뒤 의심스러운 외부 GET 파라미터 반출만 승인 카드로(정상 날씨·뉴스·검색 조회는 그대로), ④ 마스킹 확장(GitHub/AWS/JWT/Basic/`password=`·쿠키·URL 자격증명 + 키 이름 기반 마스킹), ⑤ `.ssh`·`.env`·인증서 같은 민감 폴더·파일을 파일 도구에서 보호, ⑥ Host 헤더 검증·보안 응답 헤더·`shell_exec` 하드 블록 보강·`/api/system/open` 실행 파일 차단. 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.7.md`](docs/archive/releases/RELEASE-0.5.7.md)
- **v0.5.6 — 승인 카드·채팅 이벤트 렌더링 버그 수정 · 경과 시간 유지**: 승인 버튼 클릭 즉시 카드 잠금/성공 즉시 닫힘·승인 배지 1회·이미 처리된 승인 ID 멱등 응답(에러 중복 제거), approval 이벤트 선커밋 + SSE 20ms로 카드 즉시 표시 + 자동 스크롤, 이벤트 ID 기준 도구 단계·배지 중복 렌더 제거, 다른 방을 다녀와도 백엔드 `started_at` 기준으로 `답변 작성 중… N초` 경과 시간 유지(완료·중지 실행엔 표시 안 함). 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.6.md`](docs/archive/releases/RELEASE-0.5.6.md)
- **v0.5.5 — 온보딩·승인 카드 UX 대개편 · 채팅 첨부 한글(.hwpx) · 성능·토큰 효율 개선**: 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.5.md`](docs/archive/releases/RELEASE-0.5.5.md)
- **v0.5.4 — browser_open Edge 즉시 종료(exit 0) 근본 수정 · 기본 브라우저 설정 · 대화 내보내기 [다른 이름으로 저장] · [폴더 찾기] 대화상자 · 시작 시 자동 정리**: 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.4.md`](docs/archive/releases/RELEASE-0.5.4.md)
- **v0.5.3 — 인앱 원클릭 자동 업데이트 · 상황별 알림 · 말투·성격 프리셋 개편 · 대기열 바 입력창 위로**: 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.3.md`](docs/archive/releases/RELEASE-0.5.3.md)
- **v0.5.2 — 브라우저 로그인 유지·AI 비노출 보안 로그인 카드**: 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.2.md`](docs/archive/releases/RELEASE-0.5.2.md)
- **v0.5.1 — 상단 스크롤 블러 복원**: 툴바 뒤로 지나가는 내용이 위에서 진하게 흐려지고 아래로 풀리는 3겹 점진 블러(하단 입력 도크 블러와 같은 세기)를 되살렸습니다. 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.1.md`](docs/archive/releases/RELEASE-0.5.1.md)

### 그 밖의 기능 기록

- **Google Gemini 무료 키 1분 시작 마법사**: 온보딩·설정 › AI 연결의 공급자 맨 위에 Google Gemini(추천 배지: 카드 없이 무료 · 1분 완료). 3단계 마법사 — ① [Google AI Studio 열기] + 3줄 안내 + **[발급 가이드 보기]**(단계별 이미지 가이드) ② 마법사가 열려 있는 동안에만 클립보드에서 AIza... / AQ.... 키 감지·마스킹 확인 후 채움 ③ 연결 확인 후 기본 모델(메인 Gemini Flash · 보조 Flash-Lite) 자동 설정 → 채팅 화면. 무료 한도(429)는 "무료 호출 한도에 잠시 도달했어요…"로 안내, 키는 DPAPI 금고에만 암호화 저장.
- **같은 키 안 자동 폴백 체인**: 메인 모델이 429·503 등으로 실패하면 등록된 같은 공급자·같은 키의 가벼운 모델로 자동 전환(예: Gemini Pro → Flash → Flash-Lite). 등록하지 않은 공급자·모델은 시도하지 않음. 일반 모드는 조용히 동작, 개발자 모드 [모델·도구]에서 켜기/끄기·순서 조정.
- **첫 화면 '바로 시켜보기' 카드 4종**(이모지 없음): 다운로드 폴더 정리 · 한글(.hwpx) 양식 채우기 · 브라우저로 최신 정보 찾기 · 내 PC 사양 확인. 클릭하면 입력창에 채워지고 Enter로 실행.
- **소개 페이지 모바일 안내**: iOS/Android 접속 시 "Windows 10/11 PC에서 열어 주세요" 배너 + [소개 페이지 링크 복사], 다운로드 버튼 대신 PC 안내.
- **확장 1차 — 내 자료 형식 확장**: KB 가 `.docx .xlsx .pptx .html .htm .csv .hwpx` 까지 색인·검색(PDF·MD·TXT 유지, DB 스키마 v12).
- **확장 1차 — OCR**: 이미지 첨부·글자층 없는 PDF를 Windows 내장 OCR(또는 선택 설치된 rapidocr)로 글자 추출(설정 `ocr.enabled`·`ocr.max_pages`, 새 의존성 0).
- **확장 1차 — 외부 도구 진단**: 설정 › 진단의 '외부 도구(선택)' — CLI 8종·파이썬 모듈 9종 설치 여부를 warn/ok 로만 표시(전체 진단 유지).
- **온보딩·승인 카드 UX 대개편 (v0.5.5)**: 첫 화면은 Google 계정으로 무료 시작 중심의 단일 화면(모드·말투·데이터 폴더·저장 방식은 기본값 자동 세팅 후 설정에 위임). 모델 미연결 상태로 메시지를 보내면 연결 마법사를 띄워 연결 후 그 문장을 자동 전송하고, 키 미입력 시 [다음] 비활성. 온보딩 푸터 sticky 고정, loadSettings 완료 후 화면 전환·배너 동기화. 승인 카드는 자연어 질문 + 짧은 파일명/경로, 원시 JSON·요청 해시·도구명은 고급 승인 옵션 안(비어 있으면 숨김), 자동 취소 안내는 문장. 스마트 모드는 읽기·정리는 바로, 새로 쓰기·삭제·외부 전송은 먼저 확인.
- **채팅 첨부 한글(.hwpx) (v0.5.5)**: 파일 선택창에 .hwpx 추가, kordoc으로 본문·표 텍스트 추출 + 원본 경로 제공으로 AI가 바로 내용을 읽고 수정 작업까지 이어감. 구형 .hwp는 임시 변환 후 [다른 이름으로 저장 → 한글 문서(*.hwpx)] 안내.
- **성능·토큰 효율 (v0.5.5)**: 프롬프트 정적/동적 분리 + Anthropic cache_control·max_tokens 8192, httpx 공유 keep-alive(HTTP/2), 스트리밍 즉시 전달·0.12s 갱신·증분 파서, 긴 도구 인자 컨텍스트 요약, 기억/스킬 추출 게이트, 압축 1회 재시도, KB 임베딩 게이트.
- **승인 카드·이벤트 렌더링·경과 시간 수정 (v0.5.6)**: 승인/취소 버튼을 누르는 즉시 카드의 모든 버튼·입력을 잠그고, 성공 응답 즉시 카드를 제거하며 `승인됐어요` 배지는 승인 ID 당 1회만 표시합니다. 이미 처리된 승인 ID는 서버가 멱등 성공으로 응답해 `지금 기다리는 승인 요청이 아닙니다` 오류가 쌓이지 않습니다. approval 이벤트를 `waiting_approval` 상태보다 먼저 커밋하고 SSE 20ms 폴링으로 전달하며, 새 승인 카드가 그려지면 채팅을 맨 아래로 자동 스크롤합니다. 도구 단계·스킬 칩·승인 배지는 이벤트 ID 기준으로 중복 제거합니다. 실행 경과 시간은 방을 옮겨도 백엔드 `started_at` 기준으로 이어 표시합니다.
- **한글(.hwpx) 양식 채우기 기본 규칙 (v0.5.6 · 번들 v7)**: `hwpx-docs` 기본 스킬과 시스템 프롬프트에 ① 원본 표 칸의 기존 글자 수·줄 수 분량을 파악해 넘기지 않게 조절(너비·여백 조정 불가 시 문장 간결화, 사용자 분량 확대 요청이나 핵심·가독성 손상 예외 시 페이지 증가 허용) ② 채우는 텍스트의 불필요한 빈 줄·연속 공백·어색한 강제 줄바꿈 정리 ③ `hwpx_fill` 뒤 `hwpx_read`로 전체 문서를 다시 읽어 옛 지명·기관명·날짜 등 옛 값·누락 칸 0개를 확인·보고하는 규칙을 추가했습니다.
- **2단계 인증·조작 요청 카드·브라우저 명시 (v0.5.6)**: 휴대폰(다른 기기) 앱 승인형 2단계 인증 화면에서는 브라우저 세션을 닫거나 새 창을 띄우지 않고 `휴대폰(다른 기기)에서 2단계 인증 알림을 승인한 뒤 [인증 완료 · 계속 진행]을 눌러 주세요` 대기 카드만 표시합니다. 지난 조작 요청 카드는 이벤트 ID 기준 replay 필터로 다시 붙지 않습니다. `browser_open(browser="chrome"|"edge")`로 사용자가 명시한 브라우저를 기본 설정·기존 세션과 무관하게 엽니다.

- 기준 문서: `docs/00-master-spec-v1.7.md` (M5-3 한글(.hwpx) 공문서·양식 비서 추가 · v1.6: `docs/archive/specs/00-master-spec-v1.6.md` · M5-2 내 PC 브라우저 연동 · v1.5: `docs/archive/specs/00-master-spec-v1.5.md` · v1.4: `docs/archive/specs/00-master-spec-v1.4.md` · v1.3: `docs/archive/specs/00-master-spec-v1.3.md` · v1.2: `docs/archive/specs/00-master-spec-v1.2.md`, v1.1: `docs/archive/specs/00-master-spec-v1.1.md`, 원문 v1.0: `docs/archive/specs/00-master-spec.md`, 폐기 문서: `docs/archive/legacy/_legacy_2026-12-15/`)
- 릴리스 노트: [`docs/archive/releases/RELEASE-0.5.1.md`](docs/archive/releases/RELEASE-0.5.1.md) · [`docs/archive/releases/RELEASE-0.5.0.md`](docs/archive/releases/RELEASE-0.5.0.md) · 계획: [`docs/archive/plans/plan-v0.5.md`](docs/archive/plans/plan-v0.5.md) · 확장 1차: [`docs/archive/plans/plan-expansion-p1.md`](docs/archive/plans/plan-expansion-p1.md) · 상세 기록: [`docs/PROGRESS.md`](docs/PROGRESS.md)

### 마일스톤 (M1 ~ M5)

- **M1-1 ~ M1-4 완료** (2026-12-16 추가: 툴바 모델 선택기, 사이드바 상태줄 제거, 정체성 프롬프트 보강) — 자세한 기록·인수 조건 체크·임의 결정은 [`docs/PROGRESS.md`](docs/PROGRESS.md)에 있습니다.
- **M5-3 완료** — 차별화 3단계: 한글(.hwpx) 공문서·양식 비서. 한컴오피스 없이 순수 파이썬 엔진(`python-hwpx-automation 8.3.1`)으로 `.hwpx` 읽기·검수(`hwpx_read`·`hwpx_check`)와 **서식 그대로 양식 채우기**·새 문서 생성(`hwpx_fill`·`hwpx_create`·`hwpx_convert`, 승인 카드 1장·원본 덮어쓰기 금지), 행안부 공문 규약(□○-※·금액 한글 병기·날짜/요일) 검수 8종, 표준 템플릿 4종(공문서·보고서·계획서·회의록)과 기본 스킬 `hwpx-docs`(40개·번들 v7), 구형 `.hwp` 안전 처리.
- **M5-2 완료** — 차별화 2단계: 내 PC 브라우저 연동. PC에 이미 설치된 Microsoft Edge(없으면 Chrome)를 **브로콜리 전용 프로필**로 **창 없이(헤드리스)** 띄워 페이지를 읽고 클릭·입력하는 브라우저 도구 7종(`browser_open`·`browser_read`·`browser_click`·`browser_type`·`browser_screenshot`·`browser_takeover`·`browser_close`). 로그인·2단계 인증·캡차처럼 직접 조작이 필요할 때만 바탕화면에 **실제 브라우저 창**을 띄우고 채팅의 **[조작 완료 · 계속 진행]** 카드로 이어받습니다. `file://`·localhost·사설망 차단, 결제·제출 같은 위험 조작 승인, 민감 입력칸 입력 거부. 설정 › 브라우저에서 켜기/끄기·상태·데이터 지우기.
- **M5-1 완료** — 차별화 1단계: 윈도우 폴더 정리 비서. 안전 이동 도구 4종(`fs_mkdir`·`fs_move`·`fs_batch_move`·`fs_plan_organize`), 승인 카드 1장으로 일괄 정리, `[정리 되돌리기]`(스키마 v11), 기본 스킬 `folder-organizer`.
- **M2-8 완료** — MCP 서버 연결(설정 → MCP 서버): stdio(명령) 우선 + Streamable HTTP 2순위, [연결 테스트]로 도구 발견, 발견된 도구는 기본 꺼짐·사용자가 켜고 `읽기 자동`/`쓰기 승인` 등급 선택, 켠 도구만 `mcp_<별칭>_<도구>` 로 에이전트 도구 목록에 추가(결과 redact·20,000자 제한).
- **M2-7 완료** — 진짜 프로그램 포장: pywebview(Edge WebView2) 창 모드, PyInstaller onedir `Broccoli.exe`(창 모드·문자 B 아이콘), 포터블 zip(`scripts/build.ps1`). **EXE 재포장 + Inno Setup 설치 파일 완료(2026-12-17, 당시 v0.1.0 기준)**: `dist/Broccoli/`(85.2MB) · `dist/Broccoli-portable-0.1.0.zip`(43.5MB) · `dist/Broccoli-Setup-0.1.0.exe`(36.4MB, 사용자 단위 설치 — 관리자 권한 불필요, 제거 시 데이터 `%LOCALAPPDATA%\Broccoli` 보존, 코드 서명 없음 → SmartScreen 경고 시 [추가 정보] → [실행]). 상세 `docs/archive/plans/plan-packaging.md`.
- **M2-6 완료** — 첫 실행 마법사 5단계(언어·데이터 폴더 바꾸기(포인터 파일)·테마), 좌상단 타이틀 '브로, 콜리'.
- **M2-5 완료** — 대화 검색(Ctrl+K, FTS5)·이름 변경, 대화 내보내기(Markdown zip), 전체 백업·복원(zip, `--restore` CLI).
- **M2-4 완료** — 스킬 버전 기록·되돌리기, 같은 실패 3회 → 스킬 수정안 카드(diff), 기억 '물어보고 저장' 카드, 승인 카드 '이번 대화 동안 허용'(같은 폴더 쓰기·같은 호스트/메서드만, 삭제·셸 제외).
- **M2-3 완료** — 보조 모델 슬롯(`llm.aux_model`: 기억·스킬 정리·긴 대화 요약을 싼 모델로), 파일 체크포인트·'이번 작업 되돌리기'·승인 카드 diff 미리보기, 긴 대화 요약 압축.
- **M2-2 완료** — `http_request` 도구(스킬용 외부 API 호출, 금고의 이름 있는 키 `named:<이름>` 참조) + 설정 '외부 API 키' 관리.
- **M2-1 완료** — 내 자료(지식 베이스, §18): PDF·MD·TXT 폴더 색인(문단 분할·FTS5·선택적 임베딩) + `kb_search` 도구 + 출처 표기 프롬프트 주입 + '내 자료' 화면. **내 자료 폴더는 사용자가 직접 고른 폴더를 읽는 의도된 기능으로, 파일 도구의 허용 폴더(`allowed_folders`)와는 별개이며 데이터 폴더만 등록이 막힙니다** — 화면 안내 문구를 참고하세요.

### 그 밖의 기록

- 할 수 있는 것: 온보딩 5단계(언어·데이터 폴더·테마) → 대화(스트리밍 아님·JSON 계획 루프) → 파일 조회/검색(무승인)·쓰기/삭제/터미널(승인 카드)·웹 검색/본문 읽기 → MCP 서버 도구(켠 도구만·등급별 자동/승인) → 거부/만료/자율/읽기전용 → `ask_user` 되묻기 → 완료 후 기억·스킬 정리 → 스킬/기억/성격/설정/내 자료 화면 → 대화 검색(Ctrl+K)·내보내기·백업/복원 → 앱 창(exe).
- 화면 캡처: `docs/screenshots/m1-*.png`

</details>
