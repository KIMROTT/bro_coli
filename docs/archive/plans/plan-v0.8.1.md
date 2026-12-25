# 브로콜리 v0.8.1 구현 계획: PTT 음성 제어 · 한국어 즉시 명령 · 화면 조작(Drive) · 사이드바 개편

작성일: 2026-12-24
상태: 검토 대기 (승인 전까지 commit / push / tag / release 금지)
기준 커밋: `d3fd40a` (v0.8.0)

## 0. 측정한 현재 상태

| 항목 | 값 (실측) |
|---|---|
| 버전 | v0.8.0 (`src/broccoli/__init__.py`) |
| 테스트 | 1091 passed, 1 skipped (317초, `uv run pytest -p no:warnings -o addopts="" -q --color=no`) |
| 내장 도구 | 37개 (`tests/test_tools.py::ALL_NAMES`) |
| 설정 키 | 127개 (일반 14 · 개발자 113) |
| DB 스키마 | v13 |
| 기본 스킬 | 43종 |
| 기존 음성·PTT·whisper·컴퓨터 제어 코드 | 없음 (src 전체 grep 0건). 새로 만든다 |
| 창/트레이 | pywebview 단일 창, 트레이 없음. 창을 닫으면 프로세스 종료 |
| 사이드바 | 설정 1개만 고정. 사용량·기억·성격은 설정 > 고급으로 이동된 상태 |
| "AI 열쇠" 문구 | 화면 파일 41곳 (`api_help.js` 3, `onboarding.js` 17, `settings.js` 21) + 이를 검사하는 기존 테스트 다수 |
| z-index 버그 | `.goal-modal` 55 (`style.css:1080`) < `.settings-modal-root` 70 (`style.css:1268`). `#btn-goal` 이 설정 > 고급 팝업 안으로 옮겨지면서 경고 모달이 설정 팝업 뒤에 깔린다 (원인 확인됨). 같은 원인으로 API 도움말(60)·가이드(80)도 설정 팝업(70)보다 낮거나 경계선에 걸린다 |

원칙

- 승인 전까지 commit, push, tag, release 하지 않는다.
- 새 pip 의존성은 넣지 않는다(아래 D2 확정 시). Windows API는 ctypes 로만 쓴다.
- API 키·토큰·개인 폴더 경로는 코드, 로그, 화면, 스크린샷, 테스트에 남기지 않는다. 키는 DPAPI 금고(`provider.openai.api_key`)에만 저장하고 응답에는 `has_key`/`last4` 만 보낸다.
- 테스트는 네트워크 없이 돈다. OpenAI STT 와 whisper.cpp 는 127.0.0.1 가짜 서버로 검증한다.

## 1. 파트와 우선순위

| 순서 | 파트 | 내용 | 예상 테스트 |
|---|---|---|---|
| P0 | 문구·버그 수정 | "AI 열쇠" → "API 키" 전면 정정, 고급 경고 모달 z-index 수정(+ API 도움말 z-index), 캐시 버전 갱신 | 기존 6~10개 수정 + 3개 신규 |
| P1 | 사이드바 개편 | 하단 고정(테마 전환 위, 설정 아래), 커스텀 바로가기 최대 4개 기본 배치 + `+` 선택 팝업 | 12~16 |
| P2 | 한국어 무료 즉시 명령 | 파서·명령 표(동의어 포함 약 118문구, 기능 80종 이상), 가드, 복합 문장 판정, 15초 반복, 위험 명령 1초 확인, Win32 입력 실행 | 45~60 |
| P3 | PTT · 전역 단축키 · STT | ON/OFF 토글, 켤 때 모드 선택 모달, 글로벌 훅(Ctrl/Shift+키, 마우스 측면 버튼), 단축키 충돌 차단, 금고 스캔, OpenAI STT, 로컬 whisper.cpp(루프백 전용), 테스트 버튼 | 30~40 |
| P4 | 말풍선 오버레이 | 우측 상단 항상 위 말풍선(포커스 안 뺏김·클릭 통과), 말하는 동안 실시간 텍스트, 실행 결과 문구 | 8~12 |
| P5 | Drive 모드(AI 화면 조작) | `drive_*` 도구 5종, 즉시 명령에 없을 때만 AI 실행, 입력 감지 일시정지, Esc 2회 긴급 정지, 화면 전송 배지 | 25~35 |
| P6 | 트레이 · 창 숨김 | 트레이 아이콘과 메뉴, PTT 켜진 상태에서 창 닫으면 트레이로 숨김(종료는 메뉴에서) | 6~10 |
| P7 | 문서 · 버전 | PROGRESS/README/릴리스 노트, 버전 0.8.1, 캐시 쿼리. **승인 후**에만 | 기존 문서 가드 수정 |

P0~P2 는 서로 독립이라 먼저 끝낼 수 있다. P3 는 P2 파서와 P4 오버레이를 호출하고, P5 는 P3 파이프라인 끝에 붙는다.

## 2. 파트별 상세

### P0. 문구 통일과 z-index 수정

- 바꿀 문구
  - "AI 서비스·AI 열쇠·모델 선택" → "AI 서비스·API 키·모델 선택" (`settings.js` SETTINGS_CATEGORIES)
  - "AI 회사에서 받은 AI 열쇠로 연결해요. 발급 방법이 궁금하면 물음표 버튼을 눌러 보세요." → "AI 회사에서 받은 API 키로 연결해요. 발급 방법이 궁금하면 물음표 버튼을 눌러 보세요."
  - "? AI 열쇠 도움말" → "? API 키 도움말"
  - 나머지 `api_help.js`·`onboarding.js`·`settings.js` 의 "AI 열쇠" 전부 "API 키" 로 (조사는 그대로 자연스럽다: 키가/키를/키는)
  - `src/broccoli/web/` 전체에서 "AI 열쇠" 0건을 테스트로 고정
  - 기존 테스트가 옛 문구를 검사한다(`tests/test_m4_5.py`, `test_m4_6.py`, `test_web.py`, `test_v062_web.py`, `test_v0_5_5.py`, `test_v0_5_8_aq_keys.py` 등). 같은 커밋에서 새 문구로 바꾼다.
- z-index
  - `.goal-modal` 55 → 75, `.api-help-root` 60 → 75 (`api-guide-root` 80 유지). 설정 팝업 70 위에 뜨게 한다.
  - 검증: 브라우저에서 설정 > 고급 팝업을 연 뒤 모드 버튼을 눌러, 모달 상단 좌표의 `document.elementFromPoint` 가 모달 안쪽 요소인지 확인한다.
- 캐시: `index.html` 의 `?v=20261221-v080` → 새 버전 값, `app.js` `ASSET_VERSION` 함께. 이 값을 박아 둔 `tests/test_audit_fixes.py:323`, `tests/test_m5_2_browser.py:980` 도 같이 갱신.

### P1. 사이드바 개편

- `index.html` 사이드바 하단 `.side-nav`:
  - 테마 전환 버튼(`#btn-theme-toggle`, 해/달 아이콘, `aria-label="다크/라이트 테마 전환"`)을 설정 버튼 **위**에 고정
  - 설정 버튼은 고정(제거 불가)
- 커스텀 바로가기 영역(`#side-shortcuts`): 설정·테마 전환 제외, 최대 4개
  - 기본값: 사용량(`usage`), 말투·성격(`soul`)
  - 맨 위 `+` 버튼 → 팝업에 세부 설정 목록(사용량, 말투·성격, 내 자료, 스킬, 예약)을 체크박스로 표시. 4개가 차면 나머지는 비활성 + 안내
  - 사용량 바로가기: 현재처럼 사용량 상세를 연다(설정 > 사용량 팝업 또는 기존 위젯 동작과 동일하게 연결). 말투·성격은 `#/memory/soul`. 내 자료/스킬/예약은 해당 화면.
  - 저장: 설정 키 `ui.sidebar_shortcuts` (목록, 기본 `["usage","soul"]`). 서버에서 중복 제거, 허용 id 만, 최대 4개, `usage`/`soul`/`kb`/`skills`/`cron` 외 값 거부.
- `app.js`: 바로가기 렌더·클릭 위임, 테마 토글(현재 유효 테마의 반대로 `theme` 에 light/dark 저장, `setTheme` 재사용), 설정 화면에서 돌아올 때 활성 표시.
- 기존 `.nav-item` 처리(설정 active 표시)는 유지한다. 동적 버튼에는 `data-shortcut` 를 쓰고 `.nav-item` 클래스는 주지 않는다(기존 일괄 핸들러와 충돌 방지).

### P2. 한국어 무료 즉시 명령 (AI 호출 0원, ~1ms)

새 파일 `src/broccoli/core/freefall.py` (순수 파서, Windows 호출 없음) + `src/broccoli/core/drive.py` 중 로컬 실행부.

명령 표(문구 항목 약 118개, 동의어 포함. 기능 기준 80종 이상)

| 묶음 | 문구(동의어 포함) | 동작 |
|---|---|---|
| 스크롤 | 아래로 내려, 위로 올려, 조금/많이, N칸, 한 페이지, 반 페이지, 스크롤 내려/올려 | 마우스 휠, 페이지/반 페이지는 PageDown/Up·휠 다단 |
| 15초 반복 | 다시, 한번 더, 계속 내려, 계속 올려, 조금 더, 한 페이지 더 | 15초 안의 직전 스크롤/동작을 같은 방향으로 반복. 없으면 AI |
| 탭 이동 | 다음 탭, 이전 탭 | Ctrl+Tab / Ctrl+Shift+Tab |
| 확대·축소 | 확대해, 키워, 축소해, 줄여 | Ctrl+= / Ctrl+- |
| 브라우저 전용 | 찾기, 뒤로 가, 앞으로 가, 새로고침, 새 탭 | Ctrl+F, Alt+Left/Right, F5, Ctrl+T |
| 되돌리기 | 실행 취소, 되돌려 | Ctrl+Z |
| 클릭 | 클릭, 여기 눌러, 더블 클릭, 우클릭 | 현재 커서 위치 클릭 |
| 열기 | `<이름> 열어` | 허용 목록(앱·폴더·URL)만 셸 실행. 예: 메모장, 계산기, 크롬, 다운로드 폴더, https://… |
| 입력 | `<문구> 입력해` | 유니코드 타이핑(SendInput) |
| 단축키 | `<키> 눌러` | "ctrl shift s", "alt f4" 같은 조합을 파싱해 전송 |
| 창 제어 | 창 닫아, 최소화, 최대화, 이전 창, 다음 창, 바탕화면 보여줘, 왼쪽 분할, 오른쪽 분할, 다른 모니터로 옮겨 | Alt+F4, Win+Down/Up, Alt+Tab, Win+D, Win+←/→, Win+Shift+←/→ |
| 탭·브라우저 | 탭 닫아, 닫은 탭 다시 열어, 주소창, 시크릿 창, 북마크, 다운로드 목록, 원래 크기, 전체화면, 맨 위로, 맨 아래로, 1~8번 탭, 마지막 탭 | Ctrl+W, Ctrl+Shift+T, Ctrl+L, Ctrl+Shift+N, Ctrl+Shift+B, Ctrl+J, Ctrl+0, F11, Ctrl+Home/End, Ctrl+1~8, Ctrl+9 |
| 편집·클립보드 | 복사해, 붙여넣기, 서식 없이 붙여넣기, 클립보드 기록, 잘라내기, 전체 선택, 저장해, 다시 실행, 지워, 엔터/확인, 줄 바꿈, 한영 전환, 취소/ESC, 새로 만들기, 인쇄 | Ctrl+C/V/Shift+V/Win+V/X/A/S/Y, Delete, Enter, Shift+Enter, 한/영 키(VK_HANJA), Esc, Ctrl+N, Ctrl+P |
| 소리·미디어 | 볼륨 올려/내려/음소거, 재생/일시정지, 다음 곡/이전 곡, 10초 앞으로/뒤로, 자막 켜/꺼 | 미디어 키(VK_VOLUME_*, VK_MEDIA_*), 일부는 앱 단축키 |
| 화면·시스템 | 화면 캡처/스크린샷, 밝기 올려/내려, 화상 키보드, 돋보기 켜/꺼, 탐색기 열어, 설정 열어, 작업 관리자, 실행 창, 화면 잠궈, 이모지 창, 알림 창, 빠른 설정, 작업 보기, 새 데스크톱, 다음/이전 데스크톱 | Win+Shift+S/PrintScreen, 밝기 키, osk.exe, magnify.exe, explorer.exe, ms-settings:, taskmgr.exe, Win+R, Win+L, Win+., Win+N, Win+A, Win+Tab, Win+Ctrl+D, Win+Ctrl+←/→ |
| 탐색기 전용 | 새 폴더, 이름 바꾸기, 상위 폴더, 속성 보기, 새로고침 | Ctrl+Shift+N, F2, Alt+Up, Alt+Enter, F5 |
| 자주 쓰는 폴더 | 다운로드/바탕화면/문서 폴더 열어 | `%USERPROFILE%` 기준 실제 폴더를 탐색기로 연다 |

안전 가드

- `BROWSER_ONLY`: 앞 창이 chrome / msedge / whale / firefox / brave / opera (프로세스 이름)일 때만 로컬 실행, 아니면 AI 로 넘긴다.
- `EXPLORER_ONLY`: 앞 창이 explorer.exe(파일 탐색기)일 때만 로컬 실행, 아니면 AI 로 넘긴다.
- 복합 문장: "하고", "그리고", "한 다음", "뒤에", 쉼표로 두 동작 이상이 이어지면(예: "크롬 열고 다크모드 켜줘") 즉시 명령으로 처리하지 않고 AI 로 넘긴다.
- 위험 명령: 창 닫아, 화면 잠궈, 지워(휴지통/삭제 키), 작업 관리자, 실행 창, 종료 계열. 기본은 1초 확인(말풍선에 "창 닫을까요? 1초 뒤 실행 · Esc 취소") 후 실행. 설정 `voice.confirm_danger` 를 끄면 바로 실행.
- 허용 목록 밖의 `<이름> 열어`(임의 경로/명령)는 로컬에서 실행하지 않고 AI 로 넘긴다.
- 목록에 없는 문장은 AI 로 넘긴다 (`voice.ai_fallback` 이 켜져 있을 때).

### P3. PTT · 전역 단축키 · STT

새 파일: `core/win_hooks.py`, `core/voice.py`, `api/routes_voice.py`, `web/voice.js`.

- ON/OFF 토글 (`voice.ptt_enabled`, 기본 꺼짐)
  - 켤 때마다 모드 선택 모달: ① PTT(누르고 말할 때만, 기본 권장) ② 실시간 상시 작동(요금 경고를 빨간 박스로 크게). 모달의 취소를 누르면 토글은 꺼진 상태로 돌아간다.
  - 최초 1회 전역 단축키 지정: 모달에서 키를 누르거나 마우스 측면 버튼을 클릭해 등록.
    - 허용: 마우스 측면 버튼(XBUTTON1/2, 가운데 버튼) 또는 Ctrl / Shift + 키 하나 (A~Z, 0~9, F1~F12, Space, 방향키)
    - 차단: 수식키 없는 단독 알파벳/키, Alt 조합, 일반 좌/우 클릭
    - Windows 충돌 차단 목록: Ctrl+C/V/X/Z/Y/S/A/F/P/N/O/T/W/L/R, Ctrl+Shift+Esc, Shift+Delete, Ctrl+Shift+T/N/W, Ctrl+Shift+S/Q/E/O, Alt+F4, Ctrl+Alt+Del. 선택 시 "Windows 기본 단축키라 쓸 수 없어요" 경고 후 저장 거부.
    - 표시 이름은 사람이 읽는 형식("Ctrl+Shift+Space", "마우스 뒤로 버튼")으로 저장·표시.
- 글로벌 훅
  - `SetWindowsHookExW(WH_KEYBOARD_LL)` + `WH_MOUSE_LL` 를 전용 메시지 루프 스레드에서 돌린다. 창 숨김/최소화/트레이에서도 동작.
  - 주의: 관리자 권한으로 실행된 창 위에서는 Windows 보안 정책상 키가 전달되지 않는다. 설정 화면에 이 한계를 적는다.
  - PTT 모드: 키/버튼을 누르는 동안 녹음, 떼면 최종 인식 후 실행.
  - 실시간 모드: 에너지 기반 무음 감지(약 0.8초 무음이면 한 문장 끝)로 계속 듣는다.
- 녹음: `waveIn` (winmm, ctypes) 16kHz 모노 16비트. 장치 없음/권한 오류는 말풍선에 한국어 안내만 띄우고 앱은 살아 있다. 테스트용으로 FakeRecorder 를 주입한다.
- STT 선택과 테스트 버튼 (`PUT /api/voice/config`, `POST /api/voice/stt/test`)
  - 금고에서 `provider.openai.api_key` 자동 스캔(값은 읽지 않고 존재 여부만).
  - OpenAI 키 있음: ① 기존 OpenAI 키 자동 사용 ② 로컬 whisper.cpp 설치. 없음: ① OpenAI 키 입력(설정 > AI 연결로 안내/여기서 저장 아님) ② 로컬 whisper.cpp 설치.
  - OpenAI STT: `POST https://api.openai.com/v1/audio/transcriptions`, `model=gpt-4o-mini-transcribe` (실패 시 `whisper-1` 1회 대체), `language=ko`, multipart WAV. 금고 키를 Authorization 헤더로만 보낸다.
  - 로컬 whisper.cpp: 공식 릴리스 zip 과 모델(`ggml-small.bin`, 한국어 품질 우선)을 `<data_dir>/whisper/` 에 내려받는다. 구현 시 실제 다운로드 URL·SHA256 을 확인해 고정하고, 해시가 다르면 실행하지 않는다. `whisper-server.exe --host 127.0.0.1 --port <임의>` 로만 띄우고, 요청은 `http.client.HTTPConnection("127.0.0.1", port)` 로 직결한다. 프록시 환경변수 무시, 3xx 리다이렉트 거부, Host/대상이 127.0.0.1 이 아니면 거부. 앱 종료 시 프로세스 정리.
  - 테스트 버튼: OpenAI 키 유무와 로컬 설치 완료 여부를 스캔 → 둘 다 되면 둘 중 고르게, 하나만 되면 그 박스에 강조 테두리 애니메이션 + "이걸로 바로 쓸 수 있어요".
- 상태 API: `GET /api/voice/status` (enabled, mode, hotkey, recording, drive_running, badge, openai_ready, local_installed, local_ready)
- 진행 표시: 말하는 동안 말풍선에 "듣는 중…" + 실시간 인식 텍스트.

### P4. 말풍선 오버레이

새 파일 `core/overlay.py`. Win32 레이어드 창(ctypes): `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST`, 우측 상단(작업 표시줄 영역 피함), 둥근 모서리, 큰 글씨, 자동 줄바꿈, 몇 초 뒤 자동 숨김. 포커스를 뺏지 않고 클릭도 통과한다.

- 표시 내용: 말하는 중 인식 텍스트(실시간), "듣는 중…", 위험 명령 1초 카운트다운, 실행 결과("스크롤 내렸습니다", "올렸습니다", "실행했습니다", "조절했습니다", "닫았습니다", "옮겼습니다", "열었습니다", "입력했습니다", "찾을 수 없어 AI에게 넘깁니다" 등), 오류 안내, Drive 화면 전송 배지.
- 실시간 인식(D6): 녹음 중 1.5초 간격으로 지금까지의 오디오를 임시 인식해 갱신, 손을 떼면 최종 인식으로 교체. 앞선 요청이 아직 진행 중이면 건너뛴다. 설정 `voice.live_preview` 로 끌 수 있다(끄면 "듣는 중…"만 표시).
- 테스트는 그리기 대상(창 관리자)을 가짜로 바꿔 텍스트·배치·자동 숨김 시간을 검증한다.

### P5. Drive 모드 (AI 화면 조작)

새 파일 `core/drive.py`(실행 엔진), `tools/drive.py`(도구 5종). 도구 수 37 → 42.

| 도구 | 인자 | 권한 성격 |
|---|---|---|
| `drive_screenshot` | `target`(화면 전체/앞 창), `max_width` | 읽기(화면이 모델로 전송됨 → 배지 표시) |
| `drive_mouse` | `action`(move/click/double/right/drag/scroll), `x`, `y`, `amount` | 조작 |
| `drive_keys` | `keys`("ctrl+s", "enter", "alt+tab" 등, 최대 3키 조합), `repeat` | 조작 |
| `drive_type` | `text`(유니코드) | 조작 |
| `drive_wait` | `ms`(최대 5000) | 대기 |

- 모두 `SendInput` (ctypes) 로 실제 마우스·키보드를 움직인다. 좌표는 가상 화면 기준, 화면 크기 밖은 거부.
- 실행 흐름: PTT 인식문 → `freefall.parse()` → 즉시 명령이면 로컬 실행, 아니면 전용 대화방("음성 명령")에 사용자 메시지로 넣고 그 실행에 `drive_mode` 표시(run_events 에 `drive_mode` 기록, 스키마 변경 없음) → 러너가 `drive_*` 도구를 카탈로그에 넣고, 일반 채팅 실행에는 넣지 않는다. 모델에는 "지금은 음성 명령 Drive 모드다. 화면을 먼저 보고 한 단계씩 조작하라" 는 짧은 지침을 준다.
- 안전장치 3가지
  1. 사용자 입력 감지: 훅에서 `LLKHF_INJECTED`/`LLMHF_INJECTED` 가 아닌 입력(실제 마우스·키보드)이 들어오면 진행 중인 Drive 조작을 즉시 일시정지하고 말풍선에 "사용자 입력을 감지해 멈췄습니다" 표시. 재개는 다음 음성 명령으로.
  2. Esc 2회(1초 이내) 긴급 정지: 키보드 훅에서 감지, 진행 중인 조작 루프와 AI 실행 취소(`runner.request_cancel`)까지 중단.
  3. 화면 전송 배지: `drive_screenshot` 결과가 모델로 들어가는 순간부터 결과가 돌아올 때까지 말풍선에 "화면 보는 중" 배지를 눈에 띄게 표시.
- 설정 `drive.enabled`(기본 true), `voice.ai_fallback`(기본 true).
- 위험 키 차단: Ctrl+Alt+Del 은 Windows 가 막지만 시도하지 않는다. Win+L(화면 잠금), Alt+F4, Win+R, 종료 계열은 AI 도구로 바로 실행하지 않고 1초 확인을 거친다.
- 일반 채팅에서 모델이 `drive_*` 를 부르면 승인 카드(쓰기 계열) 또는 거부(읽기 전용 모드). Drive 실행(P5 파이프라인)에서만 자동 허용.

### P6. 트레이와 창 숨김

새 파일 `core/tray.py` (Shell_NotifyIconW + 팝업 메뉴). `app.py` 창 모드에서만 동작.

- 트레이 메뉴: 브로콜리 열기, PTT 켜기/끄기, 종료.
- 설정 `voice.close_to_tray` (기본 true): PTT 가 켜져 있을 때 창 닫기를 누르면 종료하지 않고 숨긴다. 트레이 더블클릭 또는 "열기" 로 다시 보인다. "종료" 메뉴나 PTT 꺼진 상태의 닫기는 기존처럼 종료.
- 자동 업데이트 종료 훅(`_close_window_for_update`)은 트레이를 거치지 않고 바로 창을 없앤다(플래그).
- 브라우저 모드(`uv run python -m broccoli`, `--no-window`)에서는 창/트레이가 없으므로 PTT 는 "서버가 살아 있는 동안" 동작하고 설정에 그렇게 안내한다.

### P7. 문서와 버전 (승인 후)

- `__version__` / pyproject 0.8.1, `docs/PROGRESS.md` 상단 표·마일스톤 절, `README.md` 숫자(도구 42, 설정 키 138, 테스트 수), `docs/RELEASE-0.8.1.md` 는 릴리스 승인 때.

## 3. 새 설정 키 (127 → 138)

| 키 | 종류 | 기본값 | 설명 |
|---|---|---|---|
| `voice.ptt_enabled` | bool | false | 음성 제어 켜기 |
| `voice.mode` | string(enum) | `ptt` | `ptt` \| `always` |
| `voice.hotkey` | string | `""` | 없으면 켤 때 지정. 허용/차단 규칙은 서버 검증 |
| `voice.stt_backend` | string(enum) | `openai` | `openai` \| `local` |
| `voice.live_preview` | bool | true | 말하는 동안 실시간 인식 표시 |
| `voice.confirm_danger` | bool | true | 위험 명령 1초 확인 |
| `voice.overlay_enabled` | bool | true | 말풍선 오버레이 |
| `voice.ai_fallback` | bool | true | 목록에 없으면 AI(Drive) 로 |
| `voice.close_to_tray` | bool | true | PTT 켜짐 상태에서 창 닫으면 트레이로 |
| `drive.enabled` | bool | true | 화면 조작 도구 사용 |
| `ui.sidebar_shortcuts` | list | `["usage","soul"]` | 최대 4, 허용 id만 |

(D7 결정안으로 `drive.enabled` 1개 포함, 합계 11개 → 138. 최종 승인 때 표를 확정한다.)

- `routes_settings.py` 의 USER/LIST/NUMBER/BOOL 집합에 반영, enum·핫키·바로가기 검증 추가. `tests/test_m4_5.py` 의 키 개수·분류(127/122), `test_m4_6.py` 분류 수, README/PROGRESS 숫자도 같은 커밋에서 갱신.

## 4. API 초안 (`api/routes_voice.py`, 모두 토큰 인증)

| 메서드 | 경로 | 하는 일 |
|---|---|---|
| GET | `/api/voice/status` | 켜짐/모드/단축키/녹음 중/Drive 상태/배지/STT 준비 상태 |
| PUT | `/api/voice/config` | 켜기·끄기, 모드, 단축키, STT 선택 저장. 검증 실패는 422 한국어 메시지 |
| POST | `/api/voice/hotkey/validate` | 단축키 후보 검사(허용/충돌 사유) |
| POST | `/api/voice/stt/test` | 금고 스캔 + 로컬 설치 확인 → 고를 수 있는 선택지와 강조 대상 반환 |
| POST | `/api/voice/stt/install` | whisper.cpp + 모델 다운로드 시작(작업 id) |
| GET | `/api/voice/stt/install/status` | 다운로드 진행률·완료·실패 사유 |
| POST | `/api/voice/dispatch` | 인식문 하나를 즉시 명령/Drive 로 보내고 결과 문구 반환(테스트·자동화용) |

설정 `Settings.voice_enabled` (앱 창/서버 실행에서 true, 테스트 기본 false)로 훅·마이크·트레이 스레드를 아예 띄우지 않는다. 테스트가 실제 키보드/마우스를 건드리지 않게 하기 위함이다.

## 5. 결정 사항 (승인 요청)

| 번호 | 질문 | A (추천) | B (대안) | 왜 A |
|---|---|---|---|---|
| D1 | PTT 를 어디서 돌리나 | 백엔드(Python 서버 프로세스) | 화면 JS(WebView) | 창 숨김·최소화·트레이에서도 동작. 브라우저 모드도 동일 |
| D2 | 마이크 녹음 | Win32 `waveIn` ctypes | `sounddevice` 의존성 추가 | 새 의존성·PyInstaller 크기 없음. 장치 없는 환경은 가짜 녹음기로 테스트 |
| D3 | 전역 입력 감지 | 저수준 훅(`WH_KEYBOARD_LL`+`WH_MOUSE_LL`) 전용 스레드 | `RegisterHotKey`+마우스 훅 | 마우스 버튼, 누르는 동안/떼기, Esc 2회, 사용자 입력 감지, 주입 입력 구분을 한 구조로 |
| D4 | 트레이 | `Shell_NotifyIconW` 트레이 + 창 닫으면 숨김(`close_to_tray` 기본 켜짐) | 최소화만 지원 | 요구 "트레이 상태여도" 충족. 메뉴에 종료가 있어 빠져나갈 길 보장 |
| D5 | 말풍선 오버레이 | Win32 레이어드 창(ctypes) | 두 번째 pywebview 창 | 메인 창 숨김/최소화여도 표시, 클릭 통과·포커스 안 뺏김 보장 |
| D6 | 말하는 중 실시간 텍스트 | 1.5초마다 지금까지 구간 임시 인식 → 말풍선 갱신, 떼면 최종 인식 | 떼고 나서 최종 텍스트만 표시 | "실시간으로 채워짐" 요구 충족. OpenAI 는 임시 인식에도 요금이 들므로 끄는 설정(`voice.live_preview`) 제공 |
| D7 | OpenAI STT 모델 | `gpt-4o-mini-transcribe`(실패 시 `whisper-1` 1회) | `whisper-1` 고정 | 최신 모델이 더 정확하고 저렴. 실패 대체 경로로 호환 |
| D8 | 로컬 whisper.cpp 모델 | `ggml-small.bin`(약 466MB, 한국어 품질 우선) | `ggml-base.bin`(약 142MB) | 한국어 받아쓰기 정확도. 앱 기본 용량에는 안 들어감(별도 다운로드) |
| D9 | Drive 도구 수 | 5종 통합(`drive_screenshot`/`drive_mouse`/`drive_keys`/`drive_type`/`drive_wait`) | 동작별 8~10종 세분 | 모델이 쓰기 쉽고 카탈로그·테스트 갱신이 작음 |
| D10 | Drive 실행 권한 | PTT 에서 넘어온 Drive 실행만 안전장치 하에 자동, 일반 채팅은 승인 카드/거부 | 항상 승인 카드 | 음성 핸즈프리 목적. 위험 동작은 1초 확인 유지 |
| D11 | 사이드바 바로가기 저장 | 설정 키 `ui.sidebar_shortcuts`(목록, 서버 검증) | localStorage | 백업·화면 간 일관성, 최대 4개를 서버에서 검증 |
| D12 | 위험 명령 | 1초 유예 + 말풍선 카운트다운 + Esc 취소(`voice.confirm_danger` 기본 켜짐) | 즉시 실행 | "창 닫아·화면 잠궈" 작업 손실 방지 |
| D13 | AI 로 넘어갈 때 대화방 | "음성 명령" 전용 대화방 하나를 만들어 재사용 | 매번 새 대화 | 대화 목록이 지저분해지지 않고 직전 문맥("그거 더")을 쓸 수 있음 |
| D14 | 사이드바 테마 전환 | 밝게/어둡게 2단 토글(현재 유효 테마의 반대) | system→light→dark 3단 순환 | 요청 문구가 "다크/라이트 전환". system 은 설정 화면에 그대로 유지 |
| D15 | Drive 실행 표시 저장 | 기존 `run_events` 에 `drive_mode` 이벤트 기록 | `runs` 테이블에 컬럼 추가(스키마 v14) | 스키마·마이그레이션 테스트를 건드리지 않고 재시작 후에도 유지 |

승인 예시: "승인, D1~D15 모두 A로" 또는 "D4 B, D6 B, 나머지 A"

## 6. 주요 파일과 위험 지점

| 파일 | 하는 일 | 위험 |
|---|---|---|
| `core/freefall.py`(신규) | 명령 표, 파서, 가드, 복합 문장, 15초 반복 | 문구 오인식. 테스트로 80종 이상 문장 고정 |
| `core/drive.py`(신규) | Win32 입력 실행, 일시정지·Esc 정지·배지 | 실제 마우스·키보드를 움직임. 테스트는 가짜 백엔드. 위험 키 확인 |
| `core/win_hooks.py`(신규) | 저수준 훅, 핫키 규칙, 앞 창 프로세스 | 훅 콜백 지연 시 Windows 가 훅을 뺌. 콜백에서 무거운 일 금지(큐로 넘김). 관리자 권한 창 위에서는 안 됨 |
| `core/voice.py`(신규) | 상태 기계, 녹음, OpenAI/로컬 STT, whisper 설치 | 다운로드·외부 전송. SHA256 고정, 루프백 직결, 키 미노출 |
| `core/overlay.py`(신규) | 말풍선 창 | GDI 자원 누수. 창 1개 재사용·종료 시 정리 |
| `core/tray.py`(신규) | 트레이 아이콘 | 아이콘 핸들 누수, 업데이트 종료 훅과 충돌. 플래그로 우회 |
| `tools/drive.py`(신규)+`tools/base.py`/`__init__.py` | 도구 5종 등록, 그룹 | `test_tools.py::ALL_NAMES`, 그룹·카탈로그 테스트 개수 갱신 |
| `core/policy.py`/`runner.py`/`prompts.py` | drive 실행 표시, 권한, 문구 | 기존 정책 테스트와 충돌. drive 도구는 Drive 실행 밖에서는 기본 거부 |
| `api/routes_voice.py`(신규)+`api/app.py` | API 등록, 시작·종료 | 테스트에서 훅이 실제로 뜨지 않게 `Settings.voice_enabled=False` 기본 |
| `routes_settings.py` | 새 키 11개, enum·단축키·바로가기 검증 | 키 개수 가드(`test_m4_5.py` 127/122) |
| `web/index.html`/`app.js`/`style.css`/`voice.js`(신규) | 사이드바, 테마 토글, 음성 설정, 모달 | `style.css` 는 hex/`rgba(`/`@media (max-width` 금지 가드. 새 JS 는 `test_web.py::STATIC_FILES` 에 추가 |
| `web/api_help.js`/`onboarding.js`/`settings.js` | "API 키" 정정, z-index | 옛 문구를 검사하는 테스트 여러 개 |
| `app.py` | 트레이, 창 숨김, 음성 엔진 시작·종료 | pywebview 닫기 이벤트 취소가 업데이트 훅을 막지 않게 |

기타 위험

- 백신이 키보드 훅·합성 입력을 의심할 수 있다. 숨긴 동작 없이 화면에 표시(배지), Esc 2회 정지, 자동 시작 등록 없음. README·설정에 고지.
- OpenAI STT 는 음성을 OpenAI 로 보낸다. 모드/STT 선택 화면과 설정에 짧게 알리고 로컬 선택지를 둔다.
- whisper.cpp 다운로드 주소는 구현 시 실제 릴리스 자산을 확인한 뒤 고정한다(추측 금지). 실패 시 "로컬 설치를 못 했어요. OpenAI 키를 쓰거나 다시 시도해 주세요." 만 표시.
- 실시간 임시 인식은 요금이 늘 수 있어 기본 켜짐 + 끄는 설정 + 첫 켤 때 안내.
- 테스트에서 실제 훅·마이크·SendInput 을 절대 띄우지 않는다(`Settings.voice_enabled` 기본 false, 드라이브 백엔드 주입). 실제 동작 확인은 별도 스크래치 데이터 폴더에서 수동으로 하고 로그·스크린샷을 남긴다.

## 7. 테스트 계획

신규 테스트 파일

1. `tests/test_v081_freefall.py`
   - 묶음별 한국어 문장 → 기대 동작 매핑(스크롤·반복·탭·확대·브라우저·되돌리기·클릭·열기·입력·단축키·창·클립보드·미디어·시스템·탐색기·폴더) 80개 이상
   - BROWSER_ONLY: 크롬 앞 → 로컬 실행 / 메모장 앞 → AI 전달
   - EXPLORER_ONLY: 탐색기 앞 → 실행 / 다른 앱 → AI 전달
   - 복합 문장("크롬 열고 다크모드 켜줘", "메모장 열고 글 써줘") → AI 전달
   - 15초 반복: 15초 안 → 직전 동작 반복 / 15초 뒤 → AI 전달 / 반복 대상 없음 → AI
   - 위험 명령 1초 확인: 확인 대기 상태·Esc 취소·`confirm_danger=false` 즉시 실행
   - 허용 목록 밖 열기 → AI 전달
2. `tests/test_v081_hotkey_voice.py`
   - 핫키 파서·검증: Ctrl+Shift+Space 허용, Ctrl+C·Ctrl+Shift+Esc·Shift+Delete·단독 A·Alt+X·좌클릭 거부, 마우스 XBUTTON1/2 허용
   - 금고 스캔: OpenAI 키 있음/없음별 선택지와 강조 대상
   - OpenAI STT: 가짜 127.0.0.1 서버로 multipart 요청 확인, 키는 헤더에만, 실패 시 whisper-1 대체 1회, 금고 키가 응답·로그에 없음
   - 로컬 whisper 클라이언트: 127.0.0.1 만 허용, 다른 호스트·3xx 리다이렉트·프록시 설정 거부
   - 설치: 가짜 zip/모델로 다운로드·SHA256 불일치 차단·진행률 상태
   - 설정 검증: enum, hotkey 차단, `/api/voice/*` 인증(토큰 없으면 401)
   - PTT 상태 기계: 누름→녹음→떼기→인식→실행, 실시간 모드 무음 감지, 실패 안내
3. `tests/test_v081_drive_overlay.py`
   - drive 도구 5종 가짜 백엔드 호출 인자 검증(좌표 밖 거부, 대기 상한)
   - Drive 실행 표시(`drive_mode` 이벤트)가 있는 실행에만 도구 노출, 일반 채팅은 승인 카드/거부
   - 사용자 입력 감지 → 일시정지, Esc 2회(1초 안) → 정지, 1초 넘으면 정지 안 함
   - 화면 전송 배지 켜짐/꺼짐 이벤트
   - 오버레이: 텍스트 갱신·줄바꿈·자동 숨김·결과 문구(내렸습니다/올렸습니다/실행했습니다/닫았습니다/옮겼습니다)
4. `tests/test_v081_web.py`
   - 사이드바: 하단 순서 테마→설정, 고정 항목 제거 불가, 기본 바로가기 2개, 최대 4개 제한(서버·화면), `+` 팝업 목록, 허용 id 외 거부
   - `src/broccoli/web/*` 에 "AI 열쇠" 0건, 새 문구 3개 존재
   - z-index: `.goal-modal`·`.api-help-root` > `.settings-modal-root` (CSS 값 검사) + 브라우저 `elementFromPoint` 확인
   - 새 `voice.js` 서빙·정적 가드(`glass` 금지 등)·`STATIC_FILES` 포함, 캐시 버전 쿼리
   - 모드 선택 모달 경고 문구(요금), 설정 키 127+11=138 분류

기존 테스트 갱신: `test_tools.py::ALL_NAMES`(42), `test_m4_5.py` 키 개수, `test_web.py` STATIC_FILES, `test_audit_fixes.py`/`test_m5_2_browser.py` 캐시 쿼리, "AI 열쇠" 문구를 검사하는 테스트들, 도구·그룹 카탈로그 개수 테스트.

실제 화면 확인(수동, 증거 남김)

- 스크래치 데이터 폴더 + 고정 토큰으로 소스 앱 실행(창 모드). OpenAI STT 는 가짜 로컬 서버, 로컬 whisper 는 루프백 가짜 서버로 대체.
- 설정 > 음성: 켜기 → 모드 모달, 단축키 캡처(Ctrl+C 거부, Ctrl+Shift+Space 등록), 테스트 버튼 강조, STT 선택 저장.
- 실제 훅으로 PTT: 누르고 "아래로 내려" → 메모장 스크롤 + 말풍선 결과. "크롬 열고 다크모드 켜줘" → AI Drive 로 넘어가는지. Drive 중 마우스 흔들기 → 일시정지, Esc 두 번 → 정지, 화면 캡처 시 배지 표시.
- 사이드바 스크린샷(기본 2개, 4개 채움, + 팝업), 테마 토글, z-index `elementFromPoint`.
- 스크린샷은 `docs/screenshots/v081-*.png`, 개인 경로·키가 보이지 않는지 확인.

최종 통합: 전체 테스트 실행. 기준선 1091 passed, 1 skipped 가 깨지지 않아야 하고 신규 120~150개가 통과해야 한다. 최종 개수는 마지막 실행 결과로만 기록한다.

## 8. 하지 않는 것

- 모바일 화면, 계정/서버, 클라우드 동기화.
- 앱 시작 시 자동 실행 등록, 관리자 권한 요청.
- 새 pip 패키지(결정 D2=A 기준). whisper.cpp 실행 파일과 모델은 앱에 넣지 않고 처음 쓸 때 내려받는다.
- 실제 API 키로 자동 테스트. 실키 확인은 승인 뒤 사용자가 직접.
- commit / push / tag / release (승인 전 금지).

## 9. 감사관 체크 (계획 근거 확인)

- [x] 기준선 실측: 1091 passed, 1 skipped (317초)
- [x] 기존 음성/PTT/whisper/Drive 코드 없음(grep 0건) 확인
- [x] z-index 원인 확인: `style.css:1080` `.goal-modal` 55 < `style.css:1268` `.settings-modal-root` 70, `#btn-goal` 이 `advanced-dock` 으로 설정 > 고급 팝업 안으로 이동(`settings.js openSettingsCategory`)
- [x] "AI 열쇠" 41곳(화면 파일) 및 이를 검사하는 테스트 목록 확인
- [x] 사이드바 현 구조(설정 1개, 사용량·기억은 설정 > 고급으로 이동)와 `usage-widget`·`#/memory/soul` 연결 지점 확인
- [x] 설정 키 127개, 도구 37개, 스키마 v13, 기본 스킬 43종 (README·테스트 가드와 일치)
- [x] 도구 추가 시 `tests/test_tools.py::ALL_NAMES`, `test_m4_5.py` 키 파티션, `test_web.py::STATIC_FILES`, 캐시 쿼리 가드(`test_audit_fixes.py:323`, `test_m5_2_browser.py:980`)를 같이 고쳐야 함을 확인
- [x] `/api/voice/*` 는 기존 토큰 미들웨어 안에 들어가고 `/api/health` 만 공개임을 확인(`api/app.py`)
- [x] 테스트 기본에서 훅/마이크/트레이가 뜨지 않게 `Settings.voice_enabled=False` 기본 + 앱 실행 시 true 필요
- [ ] whisper.cpp 릴리스 URL·SHA256, 모델 URL·SHA256: 구현 시 실제 자산으로 확인 후 고정(계획 단계에서 추측하지 않음)
- [ ] OpenAI `gpt-4o-mini-transcribe` 동작: 가짜 서버·실제 키는 승인 후 확인

## 10. 남은 불확실성

1. pywebview 창 닫기 취소(`closing` 이벤트)와 트레이 숨김의 실제 동작은 구현 중 실측이 필요하다. 안 되면 창 최소화 + 트레이 아이콘으로 대체한다.
2. WebView2 가 숨김 상태에서 화면 갱신을 멈춰도 말풍선은 백엔드 창이라 영향이 없다. 다만 설정 화면의 상태 표시는 폴링 대신 이벤트가 필요할 수 있다.
3. 실시간 임시 인식의 체감 지연(로컬 small 모델 CPU)은 PC 성능에 따라 다르다. 1.5초 간격은 조절 가능한 상수로 둔다.
