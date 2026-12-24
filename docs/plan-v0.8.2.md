# 브로콜리 v0.8.2 계획서: UX 완성도 개선 + v0.8.1 실전 버그 수정

- 상태: **대기(승인 전)**. 승인 전에는 코드 수정·커밋·푸시·태그·릴리즈를 하지 않습니다.
- 기준: `main` `a4d89d9` (v0.8.1 릴리즈 + 공개 Pages v0.8.1 반영), 테스트 **1313 passed · 1 skipped** (2026-12-24), 버전 0.8.1.
- 공통 유지: `uv.lock` 변경 금지, 앱 소스·문서의 옛 키 표현 0건 유지, `v0.7.3-ci-check` Draft 릴리즈 미변경, commit/push/tag/release는 최종 확인 후 별도 승인.
- 제외: UI Automation 2단 백그라운드 조작(v0.8.3 후보).

## 1. 코드 확인으로 드러난 현재 상태

| 항목 | 현재 코드 | 확인한 사실 |
|---|---|---|
| 1. 업데이트 | `core/updates.py:36` `CACHE_TTL_HOURS=24`, `:76` `_fetch_latest`, `:183` `check`, `:515` `start_check_async` | 앱 시작 때 **한 번만** 확인. ETag/If-None-Match 없음. `app.py:1086,1412`에서 1회 호출. |
| 1. 우측 상단 종 | `web/index.html:72-90` `.topbar-right`에는 `#chat-more`만 있음. `web/bell.js`는 **완료 알림음(Web Audio)** 모듈 | 종 아이콘 배지와 "[지금 업데이트]"로 들어가는 우측 상단 경로가 **아직 없음**. 현재 새 버전 배지는 사이드바 설정 옆 `#nav-update-dot`(`index.html:62`)과 설정 › 앱 정보(`settings.js:1673-1867`)뿐. |
| 2. 사이드바 | `web/index.html:52-67` `#side-shortcuts` 다음 바로 `.side-nav` | 두 영역 사이 구분선 없음(`style.css:112,139`). |
| 3. 마이크 버튼 | `web/index.html:97-123` 입력창 오른쪽에는 `#btn-stop`, `#btn-send`만 | 파란 마이크 버튼 없음. 모드 모달은 `voice.js:290-360`에 있으나 설정 패널 안에서만 호출되고 외부 공개 함수 없음(`voice.js:553`). |
| 4. 마이크 선택/테스트 | `core/win_audio.py:118` `waveInOpen(..., 0xFFFFFFFF, ...)` 기본 장치 고정 | 장치 목록(waveInGetCaps) 없음, `voice.input_device` 설정 없음. |
| 5. 모델·생각 깊이 | `web/index.html:115` 주석 "v0.8.0: 설정 > 고급으로 옮김", 실제 DOM은 `#advanced-dock`(`:175-218`)의 `#model-picker`·`#btn-reasoning` | 채팅 입력창/우측 상단이 아니라 설정 › 고급 팝업으로 이동된 상태. 이를 고정한 테스트 다수(`test_web.py:272-277`, `test_m3_7_ui.py:18-24`, `test_v062_web.py:182-187`, `test_v063.py:295-299`, `test_v064.py:314-322`). |
| 6. 테마 전환 | `web/app.js:527-575` `applyTheme`/`setTheme`/`syncWindowTheme`, DWM 브리지 `app.py:632` | 즉시 색 교체만 있음. View Transitions·원형 clip-path·DWM 타이밍 연동 없음. |
| 7. 무료 명령 목록 | `core/freefall.py` 규칙 테이블은 내부 전용, API 없음 | 화면에 보여 줄 공개 카탈로그/`/api/voice/commands` 없음. |
| 8. 첫 화면 카드 | `web/chat.js:186-189` 4개 `starter-card`, 첫 카드 `영수증으로 지출결의서 만들어 줘.` | 클릭하면 입력창에 문장을 채움(`chat.js:199-207`). |
| 9. 무음/환각 | `core/voice.py:275` `finish_recording`은 0.05초 미만만 거부, `is_silent` 검사 없음. `:358` 상시 모드만 `is_silent` 검사 | PTT 경로는 무음이어도 STT 호출. 환각 문구 필터 없음. 로컬 서버 실행 인자는 `stt.py:260` `--host --port -m`뿐. |
| 10. 음성 세션 | `core/voice.py:18,402-422` `_ensure_voice_session`가 제목 `"음성 명령"` 세션을 찾거나 새로 만듦 | 항상 별도 세션. 현재 화면/대화방은 `core/presence.py`의 `snapshot()`에 이미 있다(`app.js:942-950`가 10초마다 전송). |
| 11. freefall/Drive | `freefall.py:55` `_OPEN_RE = ^(?:(...) )?열어(?:줘)?$`, `:17-45` 앱·폴더 목록 | `켜/실행해/띄워/틀어/열기/실행` 미인식. `keynames.py:45,98` `hanja -> 0x19`(VK_HANJA, 잘못됨; VK_HANGUL=0x15). `win_input.py:116-139` `send_keys`가 수식키와 본키를 **한 번의 SendInput**으로 보냄. `drive.py:365-373`은 Win+L·Win+R을 아예 거부. `drive.py:331` `require_fresh_shot`는 캡처 후 1회만 허용하므로 조작 없이 다시 찍는 중복 호출은 그대로 새 캡처/첨부를 만듦. |
| 12. 말풍선 | `core/overlay.py:17-18` 2.8초/20초, `:372-405` GDI `CreateSolidBrush(0x00261C1C)` + `FillRect` + `TextOutW` | 각진 불투명 네모, 앱 글꼴 아님, 좌우 구분·타자기·페이드 없음. 창 위치 `y = work_area.top + 18`(`:359`)로 타이틀바 버튼 줄과 겹칠 수 있음. |
| 13. Drive 일시정지 | `core/win_hooks.py:205-217` `ms_proc`가 **모든** 비주입 마우스 메시지에서 `on_user_input` 호출 | 마우스 단순 이동(`WM_MOUSEMOVE`)에도 일시정지됨. 말풍선에 Esc 안내 없음. |

## 2. 수정 범위 (13개 항목)

### 1) 10분 주기 업데이트 알림 + ETag + 종 배지
- `core/updates.py`: `CHECK_INTERVAL_S=600`, `CACHE_TTL_MINUTES=10`. `_fetch_latest(repo_id, etag="")`가 `If-None-Match`를 보내고 304면 기존 캐시를 유지하며 `checked_at`만 갱신(네트워크 본문 0, 한도 절약). ETag는 `updates.last_check` JSON 안에 저장(새 설정 키 없음).
- `start_check_async(settings)`를 중지 가능한 10분 반복 루프로 변경(초기 1회 확인 후 600초 대기, `stop_event` 지원). 앱 시작 호출부(`app.py`)는 그대로.
- `web/bell.js`: 기존 알림음 기능은 유지하고, 업데이트 종 아이콘의 배지 상태(`setUpdateBadge(latest)`)와 열기 콜백을 추가. `index.html` `.topbar-right`에 `#btn-update-bell`(종 아이콘) + `#update-bell-dot` 배지 추가. 현재 사이드바 `#nav-update-dot`도 유지.
- 종 클릭 시 새 버전이면 릴리스 요약 + **[지금 업데이트]** 버튼이 있는 작은 모달을 열고, 기존 `/api/updates/download` → `/api/updates/install` 흐름(설치형 EXE에서만, 아니면 안내)을 재사용.
- 새 버전 발견 시 같은 버전당 1회만 토스트: `localStorage`에 버전별 확인 표시를 저장. 프론트는 `/api/updates`를 10분마다 + 창 포커스/visibility 시 재조회(로컬 캐시 조회라 외부 호출 없음).

### 2) 사이드바 구분선
- `index.html`: `#side-shortcuts`와 `.side-nav` 사이에 `<div class="side-sep" role="separator">`.
- `style.css`: `1px` `var(--separator)` 얇은 선. 바로가기 0개여도 고정 영역 위 구분선은 유지.

### 3) 입력창 오른쪽 파란 마이크(PTT) 버튼
- `index.html`: `#composer` 안, `#composer-input` 오른쪽·`#btn-stop`/`#btn-send` 왼쪽에 `#btn-mic`(파란 원형, `aria-pressed`). `style.css`에서 `.composer > .mic-btn { align-self: center }`로 세로 중앙 정렬.
- `voice.js`: 외부 공개 함수 `BroccoliVoice.openEnableModal()`, `toggle()`, `syncButton()`, `highlightMic()` 추가. 꺼짐 클릭 → 기존 모드 선택 모달(PTT / 실시간 상시 작동, 요금 경고 그대로). 켜짐 클릭 → `enabled:false`로 바로 끄기(버튼 문구/툴팁 안내).
- 활성 상태: 버튼 테두리 빛 + 흰색 그라데이션이 도는 CSS 애니메이션 상시 표시. `@media (prefers-reduced-motion: reduce)`에서는 정적 파란 링만.
- 상태 동기화: 설정 변경 이벤트와 `/api/voice/status` 응답으로 버튼 상태 갱신(설정 화면 열려 있지 않아도 동작).

### 4) PC 마이크 선택 + 직접 들어보기 테스트
- `core/win_audio.py`: `list_input_devices()`가 `waveInGetNumDevs`+`waveInGetDevCapsW`로 `[{index, name}]` 반환. `WinRecorder(device_id=None)`가 선택 장치로 `waveInOpen`(빈 값이면 기존 WAVE_MAPPER). 새 설정 키 `voice.input_device`(문자열, 기본 `""`, 138→139개).
- `core/voice.py`: PTT·상시 모드 녹음기가 설정된 장치를 사용.
- `api/routes_voice.py`: `GET /api/voice/mic/devices`, `POST /api/voice/mic/level`(약 200ms 샘플 RMS·0~100 레벨·`too_quiet`), `POST /api/voice/mic/record`(약 3초 WAV base64 + RMS, 직접 재생용). 테스트에서는 recorder 팩토리 주입.
- `voice.js` 음성 · PTT 화면: 장치 드롭다운(`#voice-mic-device`), [마이크 테스트] 영역에 실시간 볼륨 막대, 낮으면 "조금만 더 크게 말씀해 주세요", [짧게 녹음해서 들어보기] 버튼(녹음 후 `<audio>`로 재생). 설정 팝업이 닫히면 폴링 중지.

### 5) 모델 선택 · 생각 깊이 우측 상단 복귀
- `index.html`: `#composer-model`(`#model-picker`, `#model-menu`)와 `#composer-reasoning`(`#btn-reasoning`, `#reasoning-pop`)을 `#advanced-dock`에서 꺼내 `.topbar-right`의 `#chat-more` 왼쪽으로 이동. 채팅 화면에서만 보이도록 `showView`에서 `hidden = name !== "chat"` 처리(더보기와 동일).
- `style.css`: 드롭다운을 우측 상단 기준(`top: calc(100% + 8px); right: 0`)으로 정렬, 좁은 폭에서 겹치지 않게 최대 폭 조정. `#advanced-dock`은 화면 메뉴·사용량·자율 목표만 남김.
- 기존 `app.js`/`chat.js`의 id 기반 바인딩은 그대로 동작. 위치를 고정한 테스트 5개 파일을 새 배치로 갱신.

### 6) 글래스모피즘 물방울 다크↔라이트 전환
- `app.js` `setTheme`: `document.startViewTransition` 지원 + 모션 축소 아님일 때만 버튼 중심 좌표 기준 `clip-path: circle()` 반경을 화면 대각선 끝까지 확장. 미지원·모션 축소면 즉시 전환.
- `style.css`: View Transition 의사요소에 유리 광택 링(`conic-gradient`는 토큰으로만), 안쪽 살짝 블러(`backdrop-filter`), 은은한 프리즘 하이라이트를 `transform`/`clip-path` 위주로 가볍게. 새 색상 상수는 `tokens.css`에만 추가.
- DWM 타이틀바: 전환 원이 화면 상단에 닿는 시점(반경/최대 반경 비율로 계산한 지연)에 `set_window_theme` 브리지를 호출하도록 `syncWindowTheme` 호출 시점 분리.

### 7) 무료 명령어 예제 보기
- `core/freefall.py`: `command_catalog()` 추가. 실제 명령 정의(카테고리, 대표 문구들, 결과 설명)를 규칙 테이블에서 뽑아 반환하고, 카탈로그의 각 대표 문구가 실제로 파싱되는지 테스트로 고정.
- `api/routes_voice.py`: `GET /api/voice/commands` (카테고리 목록 + 명령 목록 + 총 개수).
- `voice.js`: 음성 · PTT 화면에 [무료 명령어 예제 보기] 버튼. 모달에서 카테고리 칩 + 키워드 검색창 + 명령 카드 목록 표시. 문구는 하드코딩하지 않고 API 응답만 렌더.

### 8) 첫 화면 '바로 시켜보기' 카드 교체
- `chat.js`: 첫 카드를 `음성으로 내 PC 조작하기`로 교체하고, 클릭 시 입력창을 채우거나 전송하지 않고 `BroccoliVoice.highlightMic()` 실행(마이크 버튼 위로 유리 광택이 2~3회 지나가는 CSS 애니메이션, 글자를 채우지 않음). 나머지 카드 3개는 유지.
- 테스트 `test_v0_5_web.py`, `test_web.py`의 첫 카드 문구 고정값을 새 카드로 갱신.

### 9) Whisper 한국어 무음 환각·소리 미달 수정
- `core/voice.py`: 공통 `speech_gate(pcm)` 추가. `finish_recording`에서 0.25초 미만 또는 RMS < `SILENCE_RMS(420)`이면 **STT 호출 자체를 건너뛰고** 말풍선에 "소리가 작아요 - 조금만 더 크게 말씀해 주세요" 표시. 상시 모드·실시간 미리보기(`_start_live_preview`)에도 같은 기준 적용(무음 조각은 전사하지 않음).
- `core/stt.py`: 인식 결과 뒤 `drop_hallucination(text)` 적용. 한국어 대표 환각 문구(MBC 뉴스, KBS 뉴스, 시청해 주셔서 감사합니다, 구독과 좋아요, 자막 제공 등)와 무음 환각을 폐기(빈 문자열 반환)해 AI Drive로 넘기지 않음. `voice.py`는 빈 결과면 "무슨 말인지 못 들었어요"만 표시.
- 로컬 whisper.cpp: 실행 인자에 `--no-speech-thold 0.6 --suppress-nst` 추가, `/inference` 멀티파트에 `no_speech_thold=0.6`, `suppress_non_speech=true` 전달. VAD 모델 `ggml-silero-v6.2.0.bin`(약 864KB)을 설치 시 함께 받아 SHA256 확인 후 `--vad -vm <모델>` 활성화(모델이 없으면 no-speech-thold만으로 동작). (whisper.cpp b5907 README·server.cpp에서 플래그·멀티파트 필드 지원 확인함. 모델 URL·해시는 구현 시 확인해 상수 고정.)
- OpenAI STT는 `language=ko` 유지를 유지하고, 응답이 `verbose_json`일 때 `no_speech_prob`가 높은 구간만 있는 결과도 폐기하는 방어 로직을 추가.

### 10) 음성 명령 현재 세션 통합
- `core/voice.py` `start_ai_drive`: `presence.snapshot()`이 신선하고(`fresh`), `view == "chat"`, `session_id`가 존재하며 보관되지 않은 세션이면 **그 세션을 그대로 사용**. 없을 때만 새 세션 생성(제목 "음성 명령"). `start_ai_drive(settings, text, session_id=None)`로 명시 지정도 허용(테스트·API용).
- 현재 세션에서 시작된 음성 Drive 실행을 화면에도 보이도록: `/api/voice/status`에 `active_drive`(`run_id`, `session_id`) 추가, `chat.js`가 음성 켜짐 상태에서 2초 간격으로 확인해 현재 열린 세션과 같고 아직 붙지 않은 실행이면 기존 실행 추적 경로(`attachRun`/`loadMessages` 활성 run 분기)로 연결. (새 SSE 인프라 없이 기존 경로 재사용.)

### 11) freefall 누락 명령·버그 + Drive 실전 버그
- `freefall.py`:
  - `_OPEN_RE`를 `열어/켜/실행해/띄워/틀어/열기/실행` + 선택적 `줘/주세요/봐`로 확장. 동사가 이름 일부인 일반 문장은 기존처럼 허용 목록에 없으면 AI로 전달.
  - 스크롤 구어체: `좀 내려/올려`, `쭉 내려/올려` 추가(기존 `조금/많이/N칸/페이지/반 페이지` 유지).
  - 앱 추가: 브라우저·웹 브라우저·인터넷(기본 브라우저), 카톡·카카오톡, 디스코드, 슬랙, 노션, 스포티파이, VS코드, 파워포인트·PPT, 한글·한컴, 터미널·CMD. 실행 파일 후보를 허용 목록에 추가하고, 없으면 "○○ 앱을 찾지 못했어요" 안내.
  - 사이트 추가(기본 브라우저): 유튜브, 네이버, 구글, 깃허브, 지메일, 넷플릭스. 폴더 추가: 사진(Pictures), 동영상·영상(Videos), 음악(Music).
  - 한영 전환: `keynames.py` `hanja`/`hangul` 모두 `VK_HANGUL(0x15)`로 수정(기존 테스트 0x19 갱신).
- `win_input.py`: `send_keys`가 Win/Ctrl/Alt/Shift 수식키 keydown을 먼저 따로 보내고 짧게(약 20ms) 대기한 뒤 본키 down/up, 마지막에 수식키 up을 따로 보내도록 순차 전송. Win+R·Win+D·Win+Shift+Right 등이 실제로 먹히는지 로컬 프로브(실행 창 열고 Esc로 닫기)로 확인.
- `drive.py` `press_keys`: Win+L(화면 잠금)은 계속 거부하되 Win+R 등 일반 Win 조합은 허용(스크린샷 직후 1회 제한·승인 정책은 유지). 테스트의 "Win+L 거부"는 유지하고 Win+R 허용 테스트 추가.
- 앱 실행 요청이 브라우저 "직접 조작 요청"으로 새지 않게: `runner.py`에서 `drive_mode` 실행이면 `browser_takeover`·`browser_login_request`를 도구 목록에서 제외하고 직접 호출도 거부. `DRIVE_MODE_NOTE`에 "앱 실행은 freefall 또는 drive_keys 로 하고 직접 조작 요청을 띄우지 않는다" 추가.
- `drive_screenshot` 중복 방지: `tools/drive.py`에서 직전 캡처 이후 조작이 없고(`action_since_shot == False`) 같은 대상이며 화면 지문이 같고 2.5초 이내면 새 캡처·첨부·이미지 전송 없이 텍스트 관찰만 반환(“방금 본 화면과 같아요. 바로 조작하세요.”). 조작 뒤 캡처는 항상 정상 수행.

### 12) 우측 상단 말풍선 오버레이 리디자인
- `core/overlay.py`: 단일 `text` 상태를 `user`(오른쪽 파란 말풍선)와 `assistant`(왼쪽 브로콜리 말풍선)로 분리하고 타자기 공개 글자 수·TTL을 순수 타임라인으로 계산(`tick(now)`). 말풍선 모양(둥근 모서리, 살짝 투명, 앱 글꼴 Paperlogy)은 기존 Pillow 의존성으로 미리 렌더한 RGBA 비트맵을 `UpdateLayeredWindow`(32비트 알파)로 표시. GDI 사각형 `FillRect`/`TextOutW` 제거.
- 위치: 작업 영역 오른쪽 위에서 `TOP_MARGIN = 46px` 아래(창 닫기/최소화/최대화 줄을 가리지 않음).
- 동작: PTT 시작 "듣는 중…" → 0.8~1.2초 간격 임시 인식 결과를 오른쪽 말풍선에 타자기로 추가, 브로콜리 답변이 나올 때까지 유지. 결과/답변은 왼쪽 말풍선에 타자기로 표시. 타자기 완료 시점부터 TTL: 짧은 즉시 명령 2.0~2.5초, 긴 AI 답변은 글자 수에 비례해 4~7초 유지 후 페이드아웃.
- 배지("● 화면 보는 중")와 Drive 안내("멈추려면 Esc 두 번")는 말풍선 하단 작은 줄로 표시하고 Drive 종료 시 제거.
- 기존 `set_sink`/headless 테스트 경로와 `show_text`/`show_listening`/`hide` 호출부는 호환 유지(내부에서 새 타임라인 호출).

### 13) Drive 사용자 개입 완화 + Esc 안내
- `win_hooks.py` `ms_proc`: `WM_MOUSEMOVE`(이동)에서는 `on_user_input`을 부르지 않음. 마우스 버튼 클릭(좌/우/중/측면)과 휠에서만 호출. 키보드 입력·Esc 2회는 그대로.
- `voice.py` Esc 처리: 기존 1초 내 2회 긴급 정지 유지.
- 말풍선에 Drive 실행 중 "멈추려면 Esc 두 번" 작은 안내 표시(드라이브 시작/종료에서 설정).

## 3. 결정 항목 (D1~D15, 모두 A 추천)

| ID | 주제 | A안 (추천) | B안 | A를 추천하는 이유 |
|---|---|---|---|---|
| D1 | 업데이트 확인 저장 | `CACHE_TTL_MINUTES=10`, 600초 반복 스레드, ETag를 `updates.last_check` JSON에 저장, 304면 `checked_at`만 갱신 | 24시간 캐시 유지 + 별도 10분 ETag 프로브 | 요구한 "10분마다 + 한도 절약"을 한 경로로 단순하게 충족. `updates.*` 설정 키 증가 없음. |
| D2 | 업데이트 알림 UI | 우측 상단 종 버튼 `#btn-update-bell`+배지, 클릭 시 [지금 업데이트] 모달, 토스트는 버전당 localStorage 1회, 기존 사이드바 점 유지 | 우측 상단에 종 대신 설정으로 이동하는 텍스트 링크 | 요구한 종 배지·업데이트 진입 경로를 만들면서 기존 배지 호환 유지. `bell.js`는 소리 모듈이라 배지 헬퍼만 얹음. |
| D3 | 마이크 버튼 토글 | 꺼짐 클릭 → 기존 모드 모달, 켜짐 클릭 → 즉시 끄기 | 켜짐 클릭 → 모드/끄기 메뉴 | 요구 문구("켜져 있을 때 다시 누르면 끄기")와 일치. |
| D4 | 마이크 테스트 방식 | 백엔드 waveIn 장치 열거 + 200ms 레벨 샘플 + 3초 녹음 WAV를 API로 받아 브라우저에서 재생 | 브라우저 `getUserMedia`/Web Audio | WebView2 마이크 권한·보안 컨텍스트 변수 없이 기존 waveIn과 같은 장치를 씀. 설정 키 `voice.input_device` 1개 추가(139개). |
| D5 | 모델·생각 깊이 위치 | `.topbar-right`에서 `#chat-more` 왼쪽, 채팅 화면에서만 표시, 드롭다운 우측 정렬 | 입력창 안으로 복귀 | 요구("채팅 화면 우측 상단으로 복귀")와 일치. id 유지로 스크립트 수정 최소. |
| D6 | 테마 전환 | `startViewTransition` + clip-path 원 확장 + 유리 링/블러/프리즘 CSS, DWM은 원이 상단에 닿는 비율에 맞춰 호출 | 색상 페이드만 | 요구한 물방울 효과를 구현하되 미지원·모션 축소에서는 즉시 전환. |
| D7 | 무료 명령 목록 | `freefall.command_catalog()` + `GET /api/voice/commands`, 모달에 카테고리 칩+검색 | 프론트에 정적 배열 | 하드코딩 금지 요구 충족, 파서와 목록이 어긋나지 않음을 테스트로 고정. |
| D8 | 첫 카드 동작 | 카드 클릭은 마이크 버튼 하이라이트만(2~3회), 입력창/전송 없음 | 클릭 시 음성 설정 열기 | 요구한 반짝 하이라이트와 일치. |
| D9 | 음성 게이트 기준 | 무음 RMS < 420 또는 0.25초 미만이면 STT 생략, 마이크 테스트 "조금 더 크게" 안내는 RMS < 700 | 기존 0.05초만, 테스트 안내 기준 420 | 실제 무음·저음량을 막으면서 정상 작은 목소리까지 막지 않음. 상수로 분리해 조정 가능. |
| D10 | VAD 적용 | 로컬 whisper.cpp에 `--no-speech-thold 0.6 --suppress-nst` 상시 + Silero VAD 모델(약 0.9MB) 설치 시 `--vad -vm` 활성화, 환각 문구 필터 공통 적용 | VAD 모델 없이 no-speech-thold만 | 요구한 no_speech_prob/VAD 필터를 실제로 적용. 모델이 없어도 동작. |
| D11 | 음성 세션 | `presence.snapshot()`의 현재 채팅 세션이 신선하면 그 세션 사용, 없을 때만 새 세션("음성 명령") | 항상 현재 화면 세션 id를 프론트가 요청마다 전달 | 이미 있는 presence를 재사용해 호출 경로 변경이 적고 PTT 훅에서도 동작. |
| D12 | 앱 실행 takeover 금지 | `drive_mode`에서 `browser_takeover`/`browser_login_request`를 도구 목록·실행 양쪽에서 차단하고 프롬프트로 앱 실행은 drive/freefall 사용 | 프롬프트 지시만 | 모델이 실수로도 "직접 조작 요청"을 띄우지 못하게 코드로 막음. |
| D13 | Win 조합키와 drive_keys | `send_keys` 순차 전송으로 Win 조합 동작 수정. `drive_keys`는 Win+L만 거부하고 Win+R 등은 허용(스크린샷 직후 1회·승인 정책 유지) | 모든 Win 조합을 계속 차단 | 요구한 win+r 등 Win 조합 실패 수정과 안전 정책을 동시에 만족. |
| D14 | 스크린샷 중복 | 조작 없는 동일 화면 재캡처가 2.5초 이내면 새 이미지/첨부 없이 텍스트 안내만 반환 | 매번 새 캡처 | 불필요한 이미지 토큰·첨부·전송 배지를 줄임. 조작 뒤 캡처는 그대로 허용. |
| D15 | 말풍선 구현 | Pillow로 RGBA 말풍선 렌더 + `UpdateLayeredWindow` 픽셀 알파, 두 말풍선(오른쪽 파란 사용자/왼쪽 어시스턴트), 타자기·TTL은 순수 타임라인, `TOP_MARGIN=46` | GDI+ 직접 그리기 | 기존 Pillow 의존성과 번들 Paperlogy 글꼴을 그대로 쓰므로 새 의존성 없이 둥근 모서리·반투명·글꼴이 정확함. |

## 4. 수정·추가 파일

**수정**
- `src/broccoli/core/updates.py`, `src/broccoli/core/voice.py`, `src/broccoli/core/stt.py`, `src/broccoli/core/win_audio.py`, `src/broccoli/core/freefall.py`, `src/broccoli/core/keynames.py`, `src/broccoli/core/win_input.py`, `src/broccoli/core/drive.py`, `src/broccoli/core/win_hooks.py`, `src/broccoli/core/overlay.py`, `src/broccoli/core/runner.py`, `src/broccoli/api/routes_voice.py`, `src/broccoli/api/routes_settings.py`(새 키), `src/broccoli/api/app.py`(필요 시).
- `src/broccoli/web/index.html`, `app.js`, `chat.js`, `settings.js`, `voice.js`, `bell.js`, `style.css`, `tokens.css`, `src/broccoli/app.py`(DWM 타이밍 호출 경로 확인 시).
- `docs/PROGRESS.md`, `README.md`, `docs/RELEASE-0.8.2.md`(구현·릴리즈 승인 시), `docs/landing/index.html` 및 루트 `index.html`(버전 반영 시), `pyproject.toml`, `src/broccoli/__init__.py`, `packaging/installer.iss`.
- 테스트 갱신: `test_m3_7_updates.py`, `test_m3_7_ui.py`, `test_m4_5.py`, `test_m4_6.py`, `test_web.py`, `test_v0_5_web.py`, `test_v062_web.py`, `test_v063.py`, `test_v064.py`, `test_v081_freefall.py`, `test_v081_hotkey_voice.py`, `test_v081_drive_overlay.py`, `test_v081_web.py`, `test_m4_3_bundle.py`.

**신규(안)**
- `tests/test_v082_updates_bell.py`, `tests/test_v082_voice_mic.py`, `tests/test_v082_freefall_drive.py`, `tests/test_v082_overlay.py`, `tests/test_v082_web.py` (또는 기존 v081 테스트에 섹션 추가).

## 5. 테스트 계획 (예상 신규 약 130~150개, 최종 약 1440~1460개)

- **업데이트**: 10분 TTL, 600초 루프 1회 후 대기, If-None-Match 헤더 전송, 304 응답 시 캐시 유지·checked_at 갱신, 403/네트워크 실패 시 기존 결과 유지, 같은 버전 토스트 1회(버전 바뀌면 다시 1회), 종 배지 표시/숨김, [지금 업데이트] 모달 버튼 조건.
- **사이드바/마이크 버튼/첫 카드**: 구분선 DOM·CSS, `#btn-mic` 위치·클래스, 꺼짐 클릭→모드 모달, 켜짐 클릭→끄기, 활성 애니메이션·모션 축소 규칙, 첫 카드 교체·클릭 시 입력창 변경 없음·하이라이트 클래스 2~3회.
- **모델·생각 깊이/테마**: topbar-right 배치, 설정 고급에서 제거, chat 외 화면 숨김, 테마 전환 함수가 클립 원 중심·반경 계산, 축소 모션 지원 분기, DWM 지연 호출.
- **마이크**: 장치 목록 파싱(가짜 caps), 장치 선택 저장·녹음기 전달, 레벨 샘플 `too_quiet`, 녹음 WAV 헤더·재생 데이터, 설정 키 139개 분류 테스트.
- **명령 목록/환각/세션**: 카탈로그 모든 대표 문구 파싱 일치, API 응답 카테고리·총 개수, 무음·저음량이면 transcribe 호출 0회+말풍선 문구, 환각 문구 폐기, no_speech_thold/VAD 인자 확인, 현재 채팅 세션 재사용·세션 없을 때만 생성, 세션에 메시지·drive_mode 이벤트 기록.
- **freefall/Drive**: 새 동사·앱·사이트·폴더·스크롤 문구 파싱, 허용 목록 밖은 AI, Win 조합 순차 SendInput(가짜 backend), hanja VK 0x15, Win+R 허용·Win+L 거부, drive_mode에서 takeover 도구 제외·직접 호출 거부, 중복 스크린샷 2.5초 규칙.
- **오버레이/개입**: 사용자/어시스턴트 타임라인, 타자기 글자 수 증가, TTL(짧은 2~2.5초·긴 4~7초, 글자 수 비례), 사용자 버블이 답변까지 유지, 말풍선 레이아웃(둥근/두 개/상단 여백 46), 마우스 이동 시 일시정지 안 함·클릭/휠/키보드 시 일시정지, Esc 2회 정지, Esc 안내 문구.
- **회귀**: 전체 `uv run pytest -p no:warnings -o addopts="" -q --color=no`, `uv.lock` diff 0, 옛 키 표현 0건, 소스 앱 브라우저 실측(테마 전환·마이크 버튼·모델 메뉴·명령 모달·업데이트 배지·말풍선).

## 6. 위험과 완화

| 위험 | 완화 |
|---|---|
| Windows SendInput Win 조합은 실제 데스크톱에서만 검증 가능 | 구현 중 로컬 프로브로 Win+R 실행 창 열기/Esc 닫기 확인. 수식키 분리 전송+짧은 지연. 실패 시 `keybd_event`/스캔코드 대안. |
| 말풍선을 Pillow+UpdateLayeredWindow로 바꾸며 Win32 핸들·알파 문제 | 기존 ctypes argtypes/restype 규칙 유지, 실제 창 표시·숨김·투명도 로컬 프로브, 실패 시 GDI 폴백. |
| 레이어드 창 타자기 갱신이 CPU를 먹음 | 글자 변경 시에만 다시 렌더(약 30~40ms 간격 제한), 캔버스 재사용. |
| 현재 세션 통합 시 화면에 실행이 안 보일 수 있음 | `/api/voice/status`의 활성 실행을 프론트가 확인해 기존 `attachRun` 경로로 연결, 테스트로 폴링 조건 고정. |
| 테스트가 옛 배치·문구를 고정 | `test_web.py` 등 5개 파일의 위치·첫 카드·문구 어서션을 같은 커밋에서 갱신. |
| 새 설정 키 1개로 개수 테스트·문서 어긋남 | `voice.input_device`를 `USER_SETTING_KEYS`·타입 분류·snapshot·test_m4_5 v082_keys·PROGRESS/README 139개에 동시 반영. |
| VAD 모델 추가 다운로드 | 크기 약 0.9MB, SHA256 고정, 실패해도 기본 no-speech-thold로 동작. 설치 테스트는 가짜 다운로더 사용. |
| 테마 View Transition이 WebView2 버전에 따라 미지원 | `document.startViewTransition` 존재 확인 후 폴백 즉시 전환. |
| 마이크 테스트가 실제 장치를 점유 | 테스트는 가짜 recorder, 실제 앱에서는 설정 팝업을 닫거나 녹음이 끝나면 즉시 장치 닫음. |

## 7. 감사관 체크 (파일:줄 근거)

- 업데이트 1회 실행·24시간 캐시·ETag 없음: `core/updates.py:36,76,183,515`, `app.py:1086,1412`.
- 우측 상단 종 없음·bell.js는 소리만: `web/index.html:72-90`, `web/bell.js:1-76`, `web/app.js:1308-1315`, `web/settings.js:1673-1867`.
- 사이드바 구분선 없음: `web/index.html:52-67`, `web/style.css:112,139`.
- 마이크 버튼 없음·모드 모달 비공개: `web/index.html:97-123`, `web/voice.js:290-360,553`.
- 마이크 장치 기본 고정: `core/win_audio.py:118`, `api/routes_voice.py` (장치·레벨·녹음 API 없음).
- 모델·생각 깊이가 advanced-dock에 있음: `web/index.html:115,175-218`, 고정 테스트 `tests/test_web.py:272-277`, `tests/test_m3_7_ui.py:18-24`, `tests/test_v062_web.py:182-187`, `tests/test_v063.py:295-299`, `tests/test_v064.py:314-322`.
- 테마 전환 단순 색 교체·DWM 브리지: `web/app.js:527-575`, `app.py:632`.
- 무료 명령 목록 API 없음: `core/freefall.py` 전체, `api/routes_voice.py`.
- 첫 카드 문구·클릭 동작: `web/chat.js:186-207`, `tests/test_v0_5_web.py:12,30`, `tests/test_web.py:491`.
- PTT 무음 미검사·환각 필터 없음·로컬 서버 인자: `core/voice.py:275-345,356-359`, `core/stt.py:147-190,253-280`.
- 음성 별도 세션: `core/voice.py:18,402-422`, 현재 화면 상태는 `core/presence.py`에 있음.
- freefall 열기 동사·앱 목록·한영 VK: `core/freefall.py:17-45,55,184-188,251-274`, `core/keynames.py:45,98`.
- Win 조합 단일 SendInput·drive_keys 차단: `core/win_input.py:116-139`, `core/drive.py:365-373`.
- Drive takeover 도구 노출: `core/runner.py:160-174,2350-2359,2958-3036`, `core/policy.py:37,52-53,1255-1277`.
- 스크린샷 중복: `core/drive.py:265-285`, `tools/drive.py:38-95`.
- 말풍선 각진 GDI·상단 18px: `core/overlay.py:17-18,51-59,348-405`.
- 마우스 이동에도 일시정지: `core/win_hooks.py:205-217`, `core/drive.py:222-234`.
- whisper.cpp b5907 옵션·요청 필드 확인: GitHub `ggml-org/whisper.cpp` 태그 `b5907` `examples/server/README.md` 54-67행(`--no-speech-thold`, `--vad`, `--vad-model`), `examples/server/server.cpp` 531행(`no_speech_thold`), 599행(`vad`).
- 구현 시 확인 필요: Silero VAD 모델 URL·SHA256, 실제 마이크 RMS 임계값(420/700), 이 PC에서 Win+R SendInput 프로브 결과, PyInstaller 번들에서 `web/fonts` 경로.
