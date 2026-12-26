# 브로콜리 v0.9.0 설계·구현 기록 (PLAN)

이 문서는 v0.9.0 아키텍처 개편(Phase 0~4)의 승인된 결정, 바뀐 구조, 보안 가드 호환성, 검증 결과를 한곳에 남긴다.
코드 위치는 `src/broccoli/` 기준이다.

## 0. 승인된 결정 사항

- **웹 제어 범위**: 브로콜리 전용 브라우저는 DOM/CDP 1순위, 사용자 브라우저는 단축키·주소·UIA 우선. 별도 프로필 원격 디버깅 연결 옵션은 기본 경로에 넣지 않고 P2b 검토 항목으로 남긴다(전용 브라우저의 레시피 연동은 완료).
- **짧은 TTS 확인음**: 기본 꺼짐, 설정 › 음성에서 켠다. PTT 를 누르면 즉시 발화 중단(barge-in). 고정된 짧은 문장만 읽고 개인정보·메일 본문은 읽지 않는다.
- **범위**: P0, P1, P2a, P2b, P3a, P3b, P4 전체.
- **릴리스**: v0.8.7 별도 핫픽스 없이 v0.9.0 하나로 커밋·릴리즈한다.
- **커밋 제외**: `docs/SECURITY-AUDIT-2026-12-25.md`, `docs/wireflow-v0.8.0-{dialog,hover,preview,zoom}.png` 는 계속 커밋하지 않는다.

---

## 1. Phase 0 — 재현 버그 근본 원인과 수정

### 1.1 실제 사용 DB 에서 확인한 원인

- 첫 명령(YouTube 영상 열기) run `r_668054c35ce3`: step 2 `drive_verify(expect="한상현")` 가 실제 창 제목 `"YouTube - Chrome"` 과 비교해 실패로 기록(당시 영상은 이미 열려 있었고 채널명은 화면에도 없었음). step 4 `drive_find("한상현")` 은 "사용자 입력을 감지해 멈췄어요"로 실패, run 은 canceled 로 종료.
- 두 번째 PTT 발화("타임라인을 7분 26초로 바꿔줘")는 `runs`·`messages`·`events` 어디에도 0건. 즉 세션 라우팅·DB 이전, **키를 떼는 순간부터 `dispatch_transcript` 사이**에서 사라졌다.
- 사용자 설정 단축키는 `shift+q`. 재현 결과 Shift 를 먼저 떼고 Q 를 떼면 `HotkeyMatcher.matches_key(Q, {})` 가 False 라 `on_up` 이 오지 않고 `_down`·`recording` 이 영구 래치된다.

### 1.2 원인 파일·함수와 수정

| 위치 | 원인 | 수정 |
|---|---|---|
| `core/win_hooks.py` `HookThread._on_key/_on_mouse` | 떼기 판정을 현재 수식키 상태로 계산 → Shift 먼저 떼면 종료 이벤트 유실. 뗌이 누름보다 먼저 처리되는 경합, 30초 상한 뒤에도 `_down` 잔류 | 핫키 판정을 `on_user_input` 보다 먼저 수행(핫키 입력은 사용자 개입으로 보지 않음). 주 키 key-up 이면 수식키와 무관하게 종료. `_down` 32초 자동 해제. 마우스 버튼도 동일. 판정 로직을 순수 메서드로 분리해 테스트 가능하게 함 |
| `core/voice.py` `VoiceEngine.start_recording/finish_recording/cancel_recording`, `Utterance` | 공유 불리언 `recording` 래치. up-선행 경합 시 `finish_recording` 이 즉시 반환하고 뒤이은 시작이 `recording=True` 잔류. 녹음기가 30초 상한으로 끝나도 상태를 안 풂 | 발화마다 `Utterance`(id·stop_event·상한 타이머)를 두고 누름/뗌을 단일 직렬 큐(`_intake_q`)로 처리. 상한+0.75초에 자동 마무리(`_on_utterance_deadline`). `finally` 로 상태 해제 |
| `core/voice.py` `_preempt_previous/cancel_active_drive`, `core/runner.py` `execute_run_safe` finally | PC 락·`drive_running` 해제를 `follow_run` 감시자가 맡아, 감시자가 "선점됨"으로 빠지면 아무도 안 풂 | 실행 종료 `finally` 에서 `voice.on_run_terminal(settings, run_id, status, message)` 호출(정리 책임을 실행 주인에게 이전). `follow_run` 은 표시만 담당 |
| `core/drive.py` `verify_target` | 창 제목 하나만 비교. 불일치를 무조건 실패로 세고 streak 가 화면 변화·새 스크린샷에도 초기화되지 않음 | `matched: true/false/null`. 근거: 창 제목 + 상주 UIA 글자(제목·탭) + 주소(`url`) + 전용 브라우저의 `document.title/location.href/본문`. 제목만으로 판단 불가면 `null`("확인할 수 없어요") 로 실패 처리하지 않음. 확정 오조작(false)만 2회 누적 시 정지, 스크린샷마다 streak 초기화 |
| `core/voice.py` `_preempt_previous` + `win_hooks` | PTT 키 입력이 `on_user_input` → `note_user_input` → `paused=True` 로 진행 중 도구를 "사용자 입력 감지" 실패로 만든 뒤 취소 | 핫키 이벤트는 사용자 개입으로 보내지 않음. PTT 는 선점 취소 경로만 탄다 |
| `api/routes_voice.py`, `api/routes_chat.py`, `api/deps.py` | `async def` 핸들러가 이벤트 루프에서 동기 DB·전사·브라우저 호출을 그대로 처리해 UI 가 멈춤. SSE 생성기 SQLite 폴링도 루프에서 실행 | 블로킹 핸들러를 `def` 로 바꿔 스레드풀 실행. `run_events` SSE 는 전용 스레드 1개에서 폴링. `/api/voice/events` 추가 및 쿼리 토큰 허용 |

회귀 테스트: `tests/test_v087_ptt_latch.py` (핫키·래치·경합·상한·강제 오류·verify 근거·정리 책임·워치독·기록·비블로킹 API·200회 스트레스 등).

---

## 2. Phase 1 — 말하는 것과 일하는 것 분리

### 2.1 새 모듈

- `core/command_bus.py` — **CommandBus**: 설정별 잡 상태 1개를 단일 작성자로 관리. 상태 `idle → listening → transcribing → routing → acked → working → done | failed | canceled`. 단계별 마감(`STAGE_LIMIT_S`), 워치독 타이머, 이벤트 구독(SSE 용), `begin/set_stage/set_detail/attach_run/finish/cancel_current/snapshot/subscribe`. 잡 전체 마감(`JOB_TIMEOUT_S=120`) 도달 시 `on_timeout` 콜백으로 실행 취소.
- `core/leases.py` — **LeaseManager**: 마이크(audio)·화면(desktop)·웹(web) 점유권을 한 곳에서 관리. TTL·`renew`·`sweep`·`force` 선점. `drive.acquire_pc_lock/release_pc_lock/pc_lock_owner/renew_pc_lock/sweep_pc_lock` 은 이 매니저의 얇은 래퍼로 유지(기존 API·테스트 호환).

### 2.2 바뀐 흐름

```
훅(경량) → PTT 직렬 큐(voice-intake) → Utterance(녹음·상한·취소)
   → 전사(전용 스레드, 타임아웃) → 분류(freefall → recipes → AI)
   → 즉시 명령/레시피: 결과 말풍선·기록 후 종료
   → AI: runner.start_run_thread (기존 실행기 재사용) + follow_run(표시 전담)
오버레이: 인식 중… / 할 일 정하는 중… / 실행 중… + 경과 초(1초 이상)
```

- 단계 문구는 `overlay.show_thinking/update_thinking/show_stage` 와 `snapshot.thinking.elapsed_s` 로 전달. 생각 중 말풍선 TTL 은 30초(기존 200초 제거), 단계별 TTL 은 `단계 마감 + 3초`.
- 세션 고정: 발화 시작 시 `presence` 스냅샷으로 세션을 정하고 `_fresh_session_id()` 가 이를 우선 사용. 즉시 명령·실패 안내·AI 위임 모두 user/assistant 메시지를 `_record_quick_turn` 으로 남긴다(발화가 조용히 사라지지 않음).
- API: `/api/voice/status` 응답에 `job`, `live_preview_partial`, `tts_ack_enabled`, `tts` 추가. `GET /api/voice/events` SSE(첫 이벤트 `event: job`, 변경 시 push, 15초 ping).
- 워커 분리: 녹음·전사·실행이 서로 다른 스레드/큐에서 돌고, PTT 직렬 큐는 접수만 담당하므로 작업 중에도 새 발화·취소가 즉시 들어간다.
- 병렬 도구 배치에서 `drive_*`·`browser_*`·`app_recipe` 는 단일 tool 호출만 허용(PC 하나를 공유).

---

## 3. Phase 2 — 화면 조작을 "구조 직접 읽기" 우선으로

- `core/uia_host.py` (신규): PowerShell(UIAutomationClient) **상주 프로세스 1개**. JSON Lines 로 `snapshot`/`invoke`/`ping`/`quit`. 앞 창(`GetForegroundWindow`) 또는 지정 `hwnd` 기준. 동작 가능한 컨트롤(Button/Hyperlink/Edit/ComboBox/CheckBox/RadioButton/ListItem/MenuItem/TabItem/TreeItem/Slider/Text + 구형 Win32/WinForms 가 Pane 으로 노출하는 작은 이름 있는 컨트롤)만 최대 120개. 요소마다 `patterns`(invoke/value/toggle/select/expand), `value`(비밀번호 칸 `IsPassword` 는 미수집), `_token`·`_index` 스냅샷 캐시. 동작은 패턴 우선, 스냅샷 토큰 무효화, 1.5초 조회 캐시(동작 전송 시 폐기), 요청 타임아웃 시 프로세스 재시작, 유휴 10분 종료.
- `core/win_uia.py`: `list_elements` 가 상주 호스트 → 실패 시 기존 일회성 스크립트 순. `host_invoke` 추가.
- `core/ui_route.py` (신규): 라우팅 사다리 `DOM → recipe → shortcut → uia → coords`(데스크톱은 recipe → uia → shortcut → coords). `match_elements`(컨테이너 제외, 작은 면적 우선), `pick_action`, `uia_find`, `uia_act`, `dom_ready`, `strategy_for`.
- `core/drive.py`: `find_text` 가 상주 UIA 요소에 동작 패턴이 있고 `_via=uia_host` 이면 **좌표 클릭 없이** `InvokePattern` 등으로 실행. 패턴이 없거나 실패하면 기존 좌표 클릭으로 폴백. H-1 가드(터미널·실행 창)는 UIA Invoke 앞에서도 동일하게 차단. 입력칸 값(`value`)도 글자 찾기 대상에 포함. legacy Pane 은 호스트가 고른 작은 이름 있는 것만 허용.
- `core/runner.py`: `DRIVE_MODE_NOTE` 를 새 순서(레시피 → 전용 브라우저 DOM → 사용자 브라우저 단축키·주소·UIA → 스크린샷 좌표 → verify, 제목만으로 판단 금지, null 안내, 2회 확정 실패 정지)로 갱신. drive 모드에서 `drive` 와 함께 `recipes` 도구 그룹을 노출.
- P2b: 전용 브라우저 레시피 연동은 `core/recipes/base.py` `navigate_web`(CDP 우선, URL 정책 `web_policy.browser_url_error` 통과)과 `youtube` 고정 JS 로 구현. 별도 프로필 원격 디버깅 연결은 이번 범위에서 기본 경로에 넣지 않음(후속 검토 항목).

---

## 4. Phase 3 — 단골 앱 레시피

- `core/recipes/` 신규 패키지
  - `base.py`: `RecipeCall/RecipeContext/RecipeResult`, `@action(recipe, action, safety=...)`, 레지스트리, `execute`(irreversible 은 확인 없으면 실행 안 함, `needs_confirm`), `parse_clock_seconds`, `fmt_clock`, `navigate_web`(전용 브라우저 CDP → 사용자 브라우저 주소창), `send_keys_guarded`(H-1 가드), `current_browser_url`(UIA 주소창 값 → 없으면 Ctrl+L 로 열어 읽고 Esc), `js_json`(고정 스크립트만 실행).
  - `intents.py`: 한국어 문장 → 레시피 호출(규칙, LLM 없음). 타임라인(분/초·mm:ss), 재생/일시정지/다음/이전/음소거/배속, 유튜브 검색, Gmail 작성(이메일 주소 필요)·검색·폴더, 최근 문서·사진·영상, 최근 한글 문서, 네이버/구글 검색 URL.
  - `youtube.py`: `search/seek/play/pause/toggle/next/previous/mute/unmute/speed`. 전용 브라우저는 `video.currentTime`·`play()/pause()`·`.ytp-next-button` 클릭 JS, 사용자 브라우저는 현재 주소를 읽어 `watch?v=…&t=초` 로 이동하거나 YouTube 단축키(k·Shift+N·Shift+P·m).
  - `gmail.py`: 작성 URL(`view=cm&fs=1&to&su&body`) 로 작성 창만 연다(전송 안 함). 전송은 `irreversible` 등급, 확인 후에만 전용 브라우저에서 보내기 버튼 클릭. 검색·폴더 URL.
  - `files.py`: 최근 파일 스캔(문서·사진·영상·전체, 홈 표준 폴더 2단계) → 목록/열기, 폴더 열기.
  - `hwpx.py`: 최근 한글(.hwpx/.hwp) 문서 목록/열기. 문서 생성·양식은 기존 `hwpx_*` 도구 담당.
  - `websearch.py`: 네이버/구글/유튜브 검색 URL.
- `core/voice.py` `dispatch_transcript`: 분류 순서 **freefall → recipes → AI**. 레시피가 잡히면 `_run_recipe` 로 실행하고 LLM 을 부르지 않는다(실패도 레시피가 솔직히 보고, AI 로 넘기지 않음).
- `tools/recipes.py` (신규): AI 용 `app_recipe(recipe, action, args, confirmed)` 도구. 동작 목록을 설명에 포함, 다른 대화의 PC 점유 시 차단, irreversible 은 `confirmed=true` 없으면 `needs_confirm` 반환.
- `core/policy.py`: `app_recipe` 를 동작 안전 등급으로 판정 — `read` 허용, `readonly` 에서 `ui_write`/`irreversible` 거부, `irreversible` 은 yolo·drive 모드에서도 항상 승인(사람 확인). 보조 판정(smart judge) 제외, `UNTRUSTED_SOURCE_TOOLS` 에 추가(레시피가 읽은 페이지 글자·제목도 외부 콘텐츠).
- `tools/base.py`: 도구 그룹 `recipes` 추가(키워드로 로드, drive 모드에서는 자동 포함).

---

## 5. Phase 4 — 음성 스트리밍·짧은 확인음

- 부분 인식(`core/voice.py`): `_preview_plan()` 이 `voice.live_preview_partial`(auto/on/off)·`voice.stt_backend`·`voice.local_model` 로 결정.
  - 대형 CUDA(`local`+`large` 또는 openai 등): 0.5초 간격, 최근 8초 구간만.
  - CPU 소형(`local`+`small`): `auto` → 끔(기본 꺼짐), `on` → 1.5초 간격·최근 3초로 축소.
  - `off` → 항상 끔. 부분 인식은 한 번에 1개만(`_preview_busy`), 정식 전사 전에 미리보기 스레드를 멈춘다.
- 상시 모드 끝점(`_always_block_once`): 녹음 중 0.05초마다 `peek_pcm()` 을 보고 끝에 **무음 0.6초**(`ALWAYS_ENDPOINT_SILENCE_S`)가 이어지면 그 자리에서 잘라 전사·실행. 앞 무음 제거(`_trim_leading_silence`). 블록 최대 30초.
- TTS(`core/tts.py`, 신규): PowerShell + `System.Speech.Synthesis` 상주 워커. JSON Lines `say/stop/ping/quit`. 한국어 음성(Heami 우선, 없으면 설치된 한국어 음성), `SpeakAsync`+`SpeakAsyncCancelAll`(barge-in), 문장 정리(`sanitize_text`, 최대 80자·줄바꿈/제어문자 제거), 유휴 5분 종료, SAPI 없으면 조용히 비활성.
- `core/voice.py`: `_say` 가 설정 `voice.tts_ack_enabled` 가 켜져 있고 60자 이하·한 줄·주소/오류 상세가 아닌 문장만 `tts_speak` 로 읽는다. `start_recording` 시작 시 `tts_stop` 으로 즉시 끊는다. `VoiceRuntime` 이 `tts.speak/tts.stop` 을 연결.
- 설정·UI: `voice.tts_ack_enabled`(기본 false), `voice.live_preview_partial`(기본 auto) — `routes_settings.py`·`routes_voice.py` 화이트리스트/기본값/검증, `web/voice.js` 토글·선택 상자 추가. `GET /api/voice/tts`, `POST /api/voice/tts/test`(고정 문장만). `voice_status` 에 `tts` 상태 포함.
- 실기기 20건 검증 스크립트: `scripts/verify_v090_voice_live.py` (사용자 발화 필요, 결과 JSON 저장).

---

## 6. 보안 가드 호환성

| 가드 | 유지 방법 |
|---|---|
| H-1 (Win 조합 금지, 터미널·실행 창 앞 입력 차단) | `win_input.send_keys` 의 기존 가드 유지. 레시피 키 입력은 `send_keys_guarded`(Win 조합 거부, `forbidden_input_foreground` 확인) 경유. `drive.find_text` 의 UIA Invoke 도 `_guard_input_foreground()` 뒤에만 실행되고 터미널 앞 창에서는 거부(테스트 있음). 레시피는 키 조합 대신 URL·CDP 고정 스크립트 우선 |
| M-1 (오염 소스) | `drive_screenshot` 유지 + `app_recipe` 추가. 클립보드·환경변수 조회 금지 유지 |
| M-2 (읽기 전용) | `DRIVE_ACTION_TOOLS` 거부 유지 + `app_recipe` 의 `ui_write`/`irreversible` 거부, `read` 만 허용 |
| M-3/M-5 | 업데이트 호스트 화이트리스트·CDP 유휴 2분 변경 없음. 상주 UIA/TTS 프로세스는 표준 입출력 파이프만 사용(네트워크·포트 없음), 유휴 종료 |
| M-4 (보조 판정) | `app_recipe` 는 `smart_judge_eligible=False`, `irreversible` 은 yolo·drive 에서도 승인 카드 |
| 자체 데이터 폴더·민감값 | 레시피·UIA·TTS 는 `%LOCALAPPDATA%\Broccoli` 를 읽지 않음. UIA `IsPassword` 값 미수집, DOM 민감 칸 마스킹 유지. 음성 원본 미저장, TTS 는 고정 문장만. 새 코드·문서에 개인 경로·토큰 없음 |

---

## 7. 테스트

- 신규: `tests/test_v087_ptt_latch.py`, `tests/test_v090_uia.py`, `tests/test_v090_recipes.py`, `tests/test_v090_voice_stream.py`.
- 갱신(도구 45종·설정 143키·프롬프트 크기 등 의도 변경): `test_tools.py`, `test_m5_2_browser.py`, `test_m5_3_hwpx.py`, `test_v081_drive_overlay.py`, `test_m4_5.py`, `test_v083.py`(말풍선 단계 문구), `test_m4_3_bundle.py`, `docs/PROGRESS.md`, `README.md`, `docs/landing/index.html`, `packaging/installer.iss`.
- 전체 결과: **1575 passed, 1 skipped** (아래 실행 로그).

---

## 8. 실측 검증 결과

### 8.1 Phase 0·1 (자동 테스트, 2026-12-26)

| 항목 | 결과 |
|---|---|
| Shift 먼저 떼기 20회(핫키 이벤트 → 엔진 종료 → 실행) | 20/20 정상, 합계 0.62초 |
| 무작위 PTT 200회(직렬 큐·직접 호출 혼합) | 200회 모두 처리, 잠김 0회, 1.98초 |
| PTT 중 Drive 선점 취소 5회 | 0.5~0.8ms (기준 1초 이내) |
| 강제 오류(마이크 열기 실패·전사 예외·전사 타임아웃) | 각각 즉시 상태 해제, 다음 발화 정상 |
| 전사 중 `/api/voice/status` | 첫 요청 워밍업 후 전사 중 3회 중앙값 16.6~28.9ms, 전용 측정 20회 p50 18.8ms·최대 38.4ms (기준 100ms 이내) |
| 상태 조회 DB 연결 수·CI 판정(v0.9.1 정정) | 상태 조회 한 번에 SQLite 연결을 최대 6개 열던 것을 `voice_status` 가 연 1개 연결을 재사용하도록 `scan_stt/install_status/tts.status` 에 선택 인자를 추가해 **연결 1개**로 줄임(실측 1회). 다만 v0.9.1 CI 실측에서 `/api/health` 기준값이 144.3ms 로, GitHub Windows 러너는 **HTTP 왕복 자체가 ~145ms** 임을 확인. 그래서 테스트는 핸들러 직접 호출 3회 중앙값(100ms 미만)과 HTTP 중앙값(기준값이 50ms 이상이면 기준값+100ms 미만, 그보다 빠른 환경이면 100ms 미만)으로 판정 |
| SSE `/api/voice/events` 첫 이벤트 | `event: job`, 10.2ms |

### 8.2 Phase 2a — 상주 UIA (WPF 테스트 창, 실제 PowerShell 자동화)

| 항목 | 결과 |
|---|---|
| 첫 조회(프로세스 시작 + Add-Type 포함) | 0.595초 |
| 새 스냅샷 20회(캐시 없이) | **p50 24.8ms**, 최소 18.0ms, 최대 42.6ms (기준 150ms 이하) |
| 좌표 없이 버튼 실행 | `저장` 버튼 `patterns=["invoke"]` → `InvokePattern` 성공(99.9ms), 버튼 클릭 처리로 파일 생성·버튼 글자 `저장됨` 변경 확인 |
| 입력칸 값 설정 | `ValuePattern.SetValue("안녕 브로콜리")` 성공, 재조회 값 일치 |
| 기존 일회성 스크립트 1회 | 982.3ms(같은 창 기준 1회 비용) |
| 큰 창(120개 상한, Electron 앱) | 콜드 약 0.41~0.44초, 1.5초 내 재조회는 캐시로 수 ms. UIA 요소가 없는 게임 창은 15.6ms(0개) |

참고: 구형 WinForms 컨트롤은 UIA 에서 `Pane`(이름=버튼 글자)으로 노출되고 동작 패턴이 없다. 호스트가 "이름 있고 창의 30% 이하인 Pane" 만 남기도록 해 글자 찾기·좌표 폴백은 가능하지만, 패턴 Invoke 는 표준 UIA(WPF·WinUI 등) 앱에서 동작한다.

### 8.3 Phase 2b·3a — 브라우저 CDP 와 레시피

| 항목 | 결과 |
|---|---|
| 전용 브라우저(Edge 헤드리스) 기동 | 1.04초 |
| 레시피 고정 스크립트 `_js_seek(1.0)` (로컬 테스트 영상 1.53초) | `ok`, `currentTime=1.0`, `paused=false`, 0.8ms |
| `pause`/`play` 스크립트 | 각각 `paused=true/false` 확인 |
| 음성 분류·실행 `"타임라인을 7분 26초로 바꿔줘"` | 7.7ms, `currentTime=446.0`, **LLM 호출 0·AI 호출 0** |
| YouTube 실사이트 | 자동 검증은 로컬 영상·대역 CDP 로 확인. 실사이트 확인은 사용자 1회 발화로 가능(네트워크·로그인 필요) |

### 8.4 Phase 4 — 음성

- 이전 측정(합성 음성 7.21초, whisper-server 직접 호출): large CUDA 0.15초(첫 요청 3.81초), small CPU 1.22초.
- TTS 워커: 첫 ping 0.404초(음성 `Microsoft Heami Desktop` 선택), 이후 ping 1ms, `say` 접수 16ms.
- 실제 마이크 발화 20건 전/후 비교표: **`scripts/verify_v090_voice_live.py` 실행 필요(사용자 목소리)**. 이 문서 작성 시점에는 미실행.

---

## 9. 승인 전 남은 수동 확인(사용자 환경 1회)

1. 실제 키보드로 `Shift+Q` 를 20회(Shift 먼저 떼기 포함) 눌러 20/20 종료 확인(자동 검증은 핫키 이벤트 주입 20/20).
2. 실제 YouTube 페이지에서 "타임라인을 7분 26초로 바꿔줘" → 446초 이동 확인(브라우저를 앞에 둔 상태).
3. 앱을 끄고 `python scripts/verify_v090_voice_live.py --takes 20` 실행 → 발화 20건 표 작성.
4. 설정 › 음성에서 "짧은 확인음을 소리로 듣기" 켜고 실제 소리 확인.

## 10. 알려진 한계·후속

- YouTube 실사이트는 로그인·쿠키 상태에 따라 사용자 브라우저 주소 이동 방식이 필요하다(전용 브라우저는 별도 프로필).
- `drive_verify` 의 UIA 글자 근거는 Chromium 페이지 내용을 잘 못 읽는다(제목·주소 위주). 그래서 null 을 실패로 세지 않는다.
- 상주 UIA 호스트는 표준 UIA 패턴이 없는 구형 컨트롤에서는 좌표 폴백을 쓴다(글자 찾기는 가능).
- TTS 실제 재생 지연(스피커까지)은 앱 안에서 정밀 계측하지 않고 요청 접수 시간만 잰다.
- 별도 프로필 원격 디버깅 연결(사용자 브라우저 CDP)은 후속 검토.
