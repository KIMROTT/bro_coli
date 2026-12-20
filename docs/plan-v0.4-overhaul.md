# 브로콜리 v0.4 전면 개편 수정 계획서

작성일: 2026-12-17
상태: **계획 승인 대기(구현 전)**
범위: 승인 엔진 · 실행 루프/도구 · 브라우저 · UI 정리

> 참고: 승인 엔진은 NousResearch/hermes-agent `security.md` 의 3단 구조(절대 차단 / 자동 허용 / 위험 시 승인 + smart 보조 판정)를 브로콜리 토대에 맞게 이식한다. 브로콜리의 기존 안전장치(보호 파일, 민감 입력, 샌드박스 경로 검사, 체크포인트)는 유지한다.

---

## 0. 현황 요약 (코드 기준)

| 영역 | 현재 구현 | 문제 |
|---|---|---|
| 승인 엔진 `core/policy.py` | 모드 `approve`(항상 승인) / `autonomy`(자율) / `readonly`. 읽기 도구만 자동 허용, 쓰기·삭제·셸은 대체로 승인. `DEFAULT_DENY` 사용자 편집 가능 패턴 5개 | 화이트리스트 중심이라 읽기 전용 명령·허용 폴더 내 생성/수정도 카드가 뜸. `fs_delete`는 무조건 카드. smart 판정 없음 |
| 승인 UI/API `api/routes_chat.py` | `run.status=waiting_approval`, `pending_tool_call_id` 1건 기준. 승인 1건당 도구 호출 1건 | 다중 파일 삭제가 카드 여러 장. `tool_batch`는 `allow` 도구만 실행 가능 |
| 실행 루프 `core/runner.py` | `max_steps` 기본 12(로컬 6), `respond`면 즉시 완료. 경로 안내는 `prompts.py`의 "사용자가 말한 그대로, 모르면 ask_user" | "이어서 하겠습니다" 식 중간 종료, 발견 경로 재사용 약함, 단계 한도 작음 |
| 도구 `tools/*` | `hwpx_*` 내장 도구 있음. `system_info` 없음. `fs_delete` 단일 경로. `_preview_fs_delete`가 파일 앞 4000바이트를 무조건 디코드해 표시 | 사양 질문이 shell_exec로 감. 바이너리 삭제 카드에 `PK...`·XML 원문 노출 |
| 브라우저 `core/browser.py` | 전용 프로필 + `--remote-debugging-port=0` + `DevToolsActivePort` 대기. 기존 프로필 좀비 정리 로직 있음 | 일반 Chrome/Edge가 떠 있을 때 `browser_open`이 종료 코드 0으로 실패·핸드오프. DevToolsActivePort/포트 대기·Edge 시작 부스트 충돌 의심 |
| UI `web/*` | `.topbar::before` + `.topbar-blur` 3겹 backdrop blur/mask, `#run-live-status` 알약(`생각 중… 0초` 등), `window.confirm` 17곳·`window.prompt` 2곳·`window.alert` 0곳 | 제목 옆 흐릿한 덩어리, 좌상단 중복 상태 배지, WebView2 기본 대화상자에 `127.0.0.1:8765` 출처 표시 |

---

## 1. 승인 엔진 전면 개편 (`core/policy.py` + `core/runner.py` + `api/routes_chat.py` + `api/routes_settings.py` + 설정 UI)

### 1.1 3단 판정 구조

새 판정 결과를 명시적으로 분리한다.

- `HARD_DENY` — **절대 차단**. 자율(YOLO)·smart·예약 실행 포함 어떤 모드에서도 실행 불가. 설정에서 해제 불가.
- `ALLOW` — **무승인 자동 통과**. 읽기 전용 조회, 허용 폴더 내 읽기/검색/생성/수정, 내장 `system_info`.
- `NEEDS_APPROVAL` — **위험 작업**. 삭제, 외부 전송, 레지스트리/시스템 설정 변경, 허용 폴더 밖 쓰기, 알 수 없는 실행 파일/스크립트 등.
- `DENY` — 정책상 거부(읽기 전용 모드, 보호 파일, 기능 꺼짐, 사용자 금지 규칙).

#### 하드 블랙리스트(초안, 테스트로 고정)

명령 정규화(소문자화, 공백 정리, `cmd /c`·PowerShell 별칭·전체 경로 `*.exe`·드라이브 문자 정규화) 후 규칙 매칭:

- 볼륨/디스크 파괴: `Format-Volume`, `Clear-Disk`, `Initialize-Disk`, `Remove-Partition`, `diskpart` + `clean`/`format`, `format <드라이브>:`
- 루트/시스템 삭제: `rd /s /q C:\*`, `rmdir /s /q C:\*`, `Remove-Item -Recurse -Force C:\*` 및 시스템 드라이브(`%SystemDrive%`/`C:`) 루트·`Windows`·`Program Files` 대상 재귀 강제 삭제, `del /s /q C:\*`
- 전원/복구 불가: `Restart-Computer`, `Stop-Computer`, `shutdown /s|/r|/p`, `bcdedit` 파괴 옵션, `cipher /w`, `vssadmin delete shadows`, `wbadmin delete`, `reg delete HKLM\SYSTEM` 등
- 보호 파일(`SOUL.md`, `MEMORY.md`, `vault.dat`, DB, 스킬 `.md`)은 기존처럼 어떤 모드에서도 파일 도구로 변경·삭제 불가

기존 `approvals.deny`(사용자 편집 가능 금지 규칙)는 `HARD_DENY` 와 별도로 유지한다. `HARD_DENY` 는 smart 판정보다 우선하며 우회 불가.

#### 무승인 자동 허용

- **읽기 전용 셸 명령**: `Get-CimInstance`, `systeminfo`, `nvidia-smi`, `dir`, `ls`, `git status`, `git diff`, `git log`, `git show`, `python --version`, `node --version`, `ipconfig`, `whoami`, `Get-Process`, `Get-Service` 등. 읽기 전용 조각끼리의 파이프(`|`)만 허용, 리다이렉트(`>`, `>>`), 체인(`&&`, `;`), 변수/홈 확장(`$env:`, `~`, `%VAR%`)은 승인 대상 유지.
- **허용 폴더 내 파일 작업**: `fs_read`, `fs_list`, `fs_search`, `fs_disk_usage`, `fs_large_files`, `fs_write`, `fs_mkdir`, `fs_move`, `fs_batch_move`, `hwpx_read`, `hwpx_check`, `hwpx_create`, `hwpx_fill`, `hwpx_convert` 중 대상 경로가 허용 폴더 안이고 보호 파일이 아니면 승인 카드 없이 실행.
  - 기존처럼 쓰기 전 체크포인트(되돌리기)는 유지.
  - 허용 폴더 밖 쓰기/이동은 승인 대상.
- **내장 `system_info`**: PC 사양 조회 전용 읽기 도구(§2.4). 정책상 `READ_TOOLS` 로 자동 허용.

#### 위험 작업(승인 대상)

- 파일/폴더 삭제(`fs_delete`, `fs_batch_delete`, 삭제성 셸 명령)
- 외부로 데이터 전송: `http_request` 의 쓰기 메서드(POST/PUT/PATCH/DELETE), 비밀키/사용자 헤더 포함 요청, 셸의 업로드/전송 명령(`curl -d/-F`, `Invoke-WebRequest -Method POST`, `scp`, `ftp` 등)
- 레지스트리/시스템 설정 변경: `reg add/delete`, `Set-ItemProperty`(HKLM/HKCU 정책), 서비스/예약 작업/방화벽/전원/드라이버 변경, `schtasks`, `sc config`, `netsh` 설정 변경
- 알 수 없는 실행 파일/스크립트: 허용 목록 밖 `.exe`, `.bat`, `.cmd`, `.ps1`, `.vbs`, 파이썬 스크립트 임의 실행, `cmd /c`·`powershell -Command` 로 우회한 미분류 명령
- 브라우저의 위험 조작(결제·제출·삭제 키워드, `submit=true`), 민감 입력칸은 기존처럼 항상 거부

### 1.2 smart 자동 판정 모드 (기본값)

- 설정 `approval_mode` 값을 `smart`(기본) / `ask`(항상 묻기) / `yolo`(자율) 로 재정의한다. 기존 `approve`→`ask`, `autonomy`→`yolo` 로 마이그레이션하고, `readonly` 는 안전 옵션으로 남길지 §6 결정 항목에서 확정한다.
- `smart` 처리 순서:
  1. `HARD_DENY` / `DENY` / `ALLOW` 는 보조 모델 없이 즉시 확정.
  2. `NEEDS_APPROVAL` 이면 **보조 슬롯 모델**에게 1차 위험도 판정 요청.
  3. 응답은 엄격한 JSON: `{"decision":"allow"|"approval","risk":"low"|"medium"|"high","reason":"..."}`.
  4. `decision=allow` 이고 `risk=low` 일 때만 자동 통과. JSON 오류·타임아웃·모호함·중위험 이상은 **fail-closed(승인 카드)**.
- 보조 슬롯: `llm/registry.py` 의 `aux_target(conn, "approval_judge")` 슬롯 추가(없으면 기존 `llm.aux_model`, 그것도 없으면 승인 카드로 폴백). 판정은 도구·스트리밍 없이 짧은 프롬프트/낮은 온도/타임아웃 3~5초.
- 판정 결과·사유는 `run_events` 에 `approval_auto` 로 기록해 투명성 확보(UI에는 과한 카드 없이 필요 시 상세에서 확인).
- 자동 통과한 호출도 `tool_calls` 에 `policy_verdict`, `policy_reason`, `judge_model` 을 남긴다.
- 안전 예외(권장 기본값, §6 확정 필요): `fs_delete`/`fs_batch_delete`, 보호 파일 접근, 민감 입력, 외부 전송은 smart 판정으로 자동 통과시키지 않고 사람 승인 유지. 그 외 셸/시스템/미분류 명령은 smart 판정 허용.
- `yolo`(자율) 에서도 `HARD_DENY`, 보호 파일, 민감 입력은 차단. `ask`(항상 묻기)는 `NEEDS_APPROVAL` 전부 카드 표시.

### 1.3 다중 파일 삭제 일괄 승인

- 새 도구 `fs_batch_delete` 추가: `{"paths":[...], "permanent":false}`, 최대 개수 제한(예: 200), 허용 폴더·보호 파일·루트 삭제 금지 검사, 항목별 체크포인트/휴지통 이동, 부분 실패 결과 반환.
- `tool_batch` 에서 `fs_delete` 가 2건 이상 오면 하나의 합성 배치 호출로 묶어 **승인 카드 1장**만 띄우도록 runner 를 보강(플래너가 `fs_batch_delete` 를 쓰는 것을 1순위, 기존 모델 출력도 1장으로 합침).
- 승인 카드 미리보기: 대상 목록(파일명 · 용량 · 수정일 · 종류), 전체 개수/총 용량, 영구 삭제 여부, 휴지통 이동 여부. 목록이 길면 카드 내 스크롤.
- 승인 1회로 배치 전체를 실행하고, 개별 실패는 결과 observation 에 요약.

### 1.4 삭제 미리보기 바이너리 안전화

- `_preview_fs_delete` / 배치 미리보기 공통 포맷터:
  - 확장자 목록(`.hwpx`, `.hwp`, `.docx`, `.xlsx`, `.pptx`, `.pdf`, `.zip`, `.7z`, `.rar`, `.exe`, `.dll`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.bmp`, `.mp3`, `.mp4` 등) 또는 NUL 바이트/비텍스트 sniff 시 **파일명 · 용량 · 수정일**만 표시.
  - 텍스트 파일도 작은 크기(예: 8KB 이하)이고 UTF-8 로 안전하게 디코드될 때만 앞 몇 줄 표시. XML 원문·ZIP 시그니처(`PK`)·깨진 문자 덤프 금지.
  - 폴더는 파일 개수·총 용량·영구/휴지통 여부만.

### 1.5 설정 UI

- `settings.js` 승인 모드 세그먼트: `스마트(기본)` / `항상 묻기` / `자율(YOLO)` + 모드별 설명.
- 보조 판정 슬롯(approval_judge) 선택 UI(기존 보조 슬롯 설정 패턴 재사용). 미설정 시 "스마트 판정 불가 시 승인 카드로 폴백" 안내.
- `routes_settings.py` 검증·기본값·마이그레이션, 관련 테스트 갱신.

---

## 2. 실행 루프 · 도구 사용 개선

### 2.1 말만 하고 턴 끊기 금지

- `prompts.py` 지침 강화:
  - "이어서 생성하겠습니다", "다음 턴에서 저장하겠습니다", "곧 진행하겠습니다"처럼 **말만 하고 턴을 끝내지 말 것**.
  - 파일 생성/수정/브라우저 조작 등 남은 작업이 있으면 같은 턴 안에서 도구 호출을 계속해 끝낼 것. 최종 응답은 실제 완료/검증 결과를 담아야 함.
- `runner.py` 안전망:
  - `plan.action == "respond"` 인데 텍스트가 미완료 예고 패턴(이어서/다음 턴/곧/예정/하겠습니다 + 저장·생성·작성 등)이고 남은 단계가 있으면 완료 처리하지 않고 시스템 넛지를 붙여 계속 진행(최대 2회, 이후에는 무한 방지 위해 종료 허용).
  - 직전 스텝이 도구 호출이었고 아직 최종 결과 확인이 없으면 기존 verify nudge 와 함께 완료 보류 규칙 유지.
- 단계 한도:
  - `api/routes_chat.py` 기본 `max_steps` 12(로컬 6) → 일반/스마트/YOLO 모두 **30** 수준으로 확대(설정 가능, 목표 모드는 기존 `goal_limits.max_turns` 유지).
  - 단계 경고(75%) 이후에도 작업 중이면 계속 도구 호출 가능하며, 상한 도달 시에만 `max_steps_exceeded`. 턴 중간 "다음 턴" 종료 금지.

### 2.2 찾은 경로 재사용

- 현재 `prompts.py` 의 "경로는 사용자가 말한 그대로 쓰고 모르면 ask_user" 문구를 다음으로 교체:
  - 같은 대화/실행에서 `fs_list` · `fs_search` · `fs_disk_usage` · `system_info` 등으로 **확인된 절대경로를 최우선**으로 사용.
  - 사용자가 파일명만 말했으면 허용 폴더에서 먼저 검색하고, 후보가 여러 개거나 없을 때만 `ask_user`.
  - `C:\Users\HOME-MAIN\...` 같은 옛/추측 경로, 한국어 상대경로를 새로 지어내지 말 것.
- runner 에서 **확인된 경로 레지스트리**를 세션/실행 컨텍스트로 유지: 도구 결과의 `path`/`root`/`files[].path`, 사용자 메시지의 경로를 정규화해 프롬프트에 `[이 대화에서 확인한 실제 경로]` 블록으로 주입(최근 N개, 상한 길이).
- 경로 오류 observation 에 "이 대화에서 확인한 경로" 후보를 함께 제시.

### 2.3 내장 도구 우선 (HWPX · 사양 조회)

- `prompts.py` + 관련 번들 스킬 지침 강화:
  - `.hwpx` 읽기/검증/생성/수정은 반드시 `hwpx_read` · `hwpx_check` · `hwpx_create` · `hwpx_fill` · `hwpx_convert`(kordoc) 만 사용.
  - 임의 파이썬 `zipfile`/XML 스크립트를 만들어 `shell_exec` 로 실행하거나, 작업마다 새 스킬로 저장하지 말 것.
  - `shell_exec` 로 `.hwpx` 를 직접 조작하는 스크립트가 감지되면 observation 에 "내장 hwpx_* 도구를 사용하세요" 넛지를 붙이고, 반복 시 승인 카드/거부 대상으로 올린다(§6 정책 범위 확정).
- `system_info` 내장 도구 신규 추가(`tools/system.py` 또는 `tools/fs.py` 인접):
  - 반환: OS/버전, CPU(모델·코어·논리 프로세서), RAM(총/가용), GPU(가능 시), 디스크 목록/여유, 호스트명, 앱 버전.
  - 읽기 전용·부작용 없음, `policy.READ_TOOLS` 에 포함되어 무승인. Windows 는 표준 라이브러리 + 읽기 전용 시스템 조회로 구현(가능하면 셸 호출 최소화), 실패 항목은 `unknown` 처리.
  - 프롬프트: "내 PC 사양" 질문은 `shell_exec` 대신 `system_info` 사용.
  - 테스트: 도구 등록, 정책 ALLOW, 반환 스키마, 프롬프트/툴 카탈로그 포함.

### 2.4 브라우저 도구 턴 완주

- `browser_close` 후 같은 요청에서 `browser_open` 재오픈까지 "다음 턴" 없이 한 턴에 끝내도록 §2.1 지침·테스트에 포함.

---

## 3. 브라우저(`browser_open` 종료 코드 0) 근본 수정 (`core/browser.py` + `tools/browser.py`)

### 3.1 먼저 내 PC에서 재현·증거 수집 (수정 전)

- 사용자 일반 Chrome/Edge 프로세스는 **절대 종료하지 않고** PID·명령줄 스냅샷만 기록.
- 재현 매트릭스:
  1. 일반 Chrome/Edge 실행 중 + `browser_open` (헤드리스/헤드풀)
  2. `browser_close` 직후 즉시 재오픈, 반복 오픈
  3. 브로콜리 전용 프로필 좀비/이전 세션 존재 시
  4. Edge 시작 부스트·백그라운드 프로세스 존재 시
- 각 경우 수집: 실행 명령줄, 루트 PID와 종료 코드/시각, 프로필 폴더의 `DevToolsActivePort`·락 파일 내용/신선도, 포트 LISTEN 소켓, `/json/version` 응답, 프로세스 트리, 실패 시 `BrowserError` 메시지. 종료 코드 0 핸드오프인지 포트/파일 대기 실패인지 증거로 확정한다.

### 3.2 근본 해결 방향(증거에 따라 확정)

- **전용 프로필 격리 강화**: `--user-data-dir` 경로 정규화·절대경로 고정, 브로콜리 전용임을 식별하는 마커/프로필 네이밍, 일반 브라우저 프로필과 절대 섞이지 않게 보장. 프로필을 물고 있는 기존 프로세스는 정확 일치하는 것만 트리 종료.
- **핸드오프/시작 부스트 차단**: Edge/Chrome 단일 인스턴스 위임과 백그라운드 유지 기능을 끄는 플래그 적용(`--disable-background-mode`, `--disable-features=msEdgeStartupBoost,msEdgeFirstRunExperience`, 시작 부스트/컴포넌트 업데이트 관련 플래그는 재현 결과로 확정). 루트 프로세스가 CDP 준비 전에 exit 0 으로 끝나면 성공으로 보지 않고 실패/핸드오프로 분류.
- **포트·CDP 대기 신뢰성**:
  - 가능하면 런치 전 루프백 임시 포트를 예약해 `--remote-debugging-port=<port>` 로 명시(또는 `port=0` + `DevToolsActivePort` 신선도 검증 병행).
  - `DevToolsActivePort` 파일 존재만 보지 말고 TCP 연결 + HTTP `/json/version` + WebSocket URL + `Target.getTargets` 까지 단계별 타임아웃으로 확인. 이전 실행의 낡은 파일은 실행 시각/PID 기준으로 무시.
  - 루트 프로세스가 살아있고 실제 CDP 가 우리 프로세스 트리 것인지 확인.
- **복구·재시도**: 실패 시 이 프로필을 물고 있는 비정상 프로세스만 정리하고 1회 재시도. 사용자의 일반 Chrome/Edge 프로세스 불침해 테스트 유지.
- **`browser_close`**: 프로필 트리 전체 종료·프로세스 종료/PID 대기·포트 해제·DevToolsActivePort 정리까지 확인. 직후 `browser_open` 이 같은 턴에서 성공하도록 테스트.
- **도구 반환/로그**: exit 0 핸드오프를 명확한 오류 코드·안내로 변환하고, 성공 시 PID/모드/포트/URL 반환. 불필요한 자동 재시도 루프로 턴이 끊기지 않게 정리.
- **테스트**: 기존 `tests/test_browser_process_recovery.py`, `tests/test_m5_2_browser.py` 확장 + Windows 실제 재현 스크립트(사용자 브라우저 불침해 검증 포함).

---

## 4. UI 정리 (`web/style.css`, `web/app.js`, `web/chat.js`, `web/settings.js`, `web/*.js`)

### 4.1 상단 바 블러/페이드 덩어리 제거

- `.topbar::before` 의 `backdrop-filter: blur(...)`, `.topbar-blur` 3겹 레이어, `mask-image` 페이드 제거(또는 상단 바는 단색 `--content-bg` + 필요 시 얇은 구분선).
- `.topbar-title` 은 `white-space: nowrap; overflow: hidden; text-overflow: ellipsis;` 만 사용하고 mask/filter/pseudo-element 장식 금지.
- `index.html`/`chat.js` 에 `.topbar-blur` DOM 이 있으면 삭제. (하단 컴포저 블러는 이번 요구 범위 밖이므로 유지 여부 확인 후 결정)

### 4.2 좌상단 중복 상태 알약 배지 컴포넌트 제거

- `chat.js` 의 `#run-live-status` DOM, `renderLive`/`setLive` 관련 알약 렌더링, `setLive("think", "생각 중…")`, `setLive("approval", "승인을 기다리는 중…")` 호출 제거.
- `style.css` 의 `.run-live-status`(sticky pill, 점 애니메이션 포함) 스타일 제거.
- 승인 대기는 승인 카드/토스트/단계 칩으로, 진행 표시는 기존 도구 단계 칩·타이핑 점 등 다른 피드백으로 유지(중복 금지). 호출부·테스트(예: `test_web.py` 의 live-status 기대) 정리.

### 4.3 커스텀 모달로 window.confirm/alert/prompt 전면 교체

- `app.js` 공통 모듈(예: `BroccoliModal`) 추가:
  - `confirm({title, message, confirmText, cancelText, danger})`, `prompt({title, label, value, maxLength, placeholder})`, `alert({title, message})` — Promise 기반.
  - 앱 테마/폰트/토큰 사용, 배경 딤 + 카드, ESC/바깥 클릭 취소, Enter 확인, 포커스 트랩·초기 포커스, 중복 열림 방지, HTML 이스케이프.
  - WebView2 기본 대화상자를 쓰지 않으므로 `127.0.0.1:8765` 출처 문구가 사라짐.
- 교체 대상(검색 기준 17 confirm + 2 prompt + 0 alert):
  - `web/app.js`: 대화 이름 변경(prompt, 467행), 대화 삭제 확인(504행)
  - `web/cron.js`: 예약 삭제 확인(155행)
  - `web/memory.js`: 전체 삭제·내용 수정(prompt)·항목 삭제·프리셋 되돌리기·프리셋 덮어쓰기(145/181/188/255/270행)
  - `web/settings.js`: API 키 삭제·단축어 삭제·MCP 서버 삭제·백업 복원·브라우저 데이터 삭제·성격 프리셋 덮어쓰기(240/600/796/859/1038/1827행)
  - `web/skills.js`: 미저장 변경 버리기·다른 스킬 열기·버전 되돌리기·기본 스킬 초기화·스킬 삭제(43/119/291/317/331행)
- 각 호출부를 async/Promise 흐름으로 바꾸되 기존 로직(삭제 API, 저장, 취소 시 원복) 유지. `node --check` + 잔존 `window.confirm/alert/prompt` 0건 테스트 추가.

---

## 5. 구현 순서(우선순위) 및 검증

### 우선순위
1. **P0 — 브라우저 근본 수정**: 실사용을 막는 종료 코드 0 실패. 먼저 재현 스크립트로 원인 증거 확정 → 수정 → `browser_open`/`close`/재오픈 테스트.
2. **P1 — 승인 엔진 3단 전환 + smart 기본값**: `policy.py` 판정 구조, `system_info`, `fs_batch_delete`·바이너리 미리보기, 설정/마이그레이션, 정책 테스트.
3. **P2 — 실행 루프·도구 사용**: 턴 완주 가드·단계 한도, 경로 재사용 레지스트리, HWPX 내장 도구 강제 프롬프트/넛지.
4. **P3 — UI 정리**: 상단 블러 제거, 상태 알약 컴포넌트 제거, 커스텀 모달 교체.
5. **P4 — 통합 검증·빌드**: 전체 pytest, 실사용 시나리오 스모크(승인 카드/다중 삭제/사양 조회/브라우저/HWPX/UI), EXE·Setup 재빌드, 문서·버전 갱신.

### 검증 계획
- 단위/통합 테스트:
  - 정책: 하드 차단이 smart/YOLO에서도 불변, 읽기 전용 셸/허용 폴더 쓰기 자동 허용, 위험만 승인, smart 판정 JSON/타임아웃 fail-closed, 보조 슬롯 미설정 폴백.
  - 승인/삭제: 다중 삭제 1카드, 바이너리 미리보기에 raw bytes 없음, 부분 실패 처리.
  - 루프: "다음 턴" 응답 넛지 후 계속, `max_steps` 확대, 발견 경로 재사용, `.hwpx` shell 스크립트 넛지, `browser_close`→`browser_open` 한 턴.
  - UI: `window.confirm/alert/prompt` 0건, `#run-live-status`/`.topbar-blur` 부재, 모달 동작(브라우저 JS 테스트 또는 DOM 검증), `node --check`.
- 실사용 스모크: 일반 Chrome/Edge 실행 상태에서 `browser_open`; 다중 파일 삭제 카드 1장; "내 PC 사양" → `system_info` 무승인; `.hwpx` 요청 → 내장 도구만; 채팅 상단 바/알약/모달 화면 확인.
- 빌드: 전체 테스트 통과 후 `scripts/build.ps1 -Installer` 로 `Broccoli.exe`·`Broccoli-Setup-*.exe` 재빌드 및 실행 스모크.

---

## 6. 승인 전 확정이 필요한 결정 (권장안 포함)

1. **smart 자동 판정 범위**: 권장 — `fs_delete`/`fs_batch_delete`, 보호 파일, 민감 입력, 외부 전송은 smart/YOLO에서도 **사람 승인 유지**; 그 외 셸/시스템/미분류 명령만 smart 자동 통과. (파일 삭제까지 smart 자동 통과를 원하면 알려 주세요.)
2. **읽기 전용 모드**: 권장 — 기존 `readonly` 를 네 번째 안전 옵션으로 유지(UI에는 스마트/항상 묻기/자율(YOLO) + 고급에서 읽기 전용). 제거를 원하면 `readonly` 관련 테스트·UI도 정리.
3. **보조 판정 슬롯**: 권장 — 전용 `approval_judge` 슬롯 신설, 미설정 시 `llm.aux_model` → 없으면 승인 카드 폴백. 스마트 기본값은 보조 슬롯이 없어도 동작해야 함.
4. **스마트 판정 예외**: `http_request` 외부 전송(POST/PUT/PATCH/DELETE)은 권장 — 자동 통과 금지(항상 승인). 셸을 통한 업로드도 동일.
5. **`.hwpx` 임의 스크립트 차단 강도**: 권장 — 프롬프트/넛지 + 감지 시 승인 요구(강제 차단은 오탐 위험). 완전 차단을 원하면 알려 주세요.
6. **상단 바 처리**: 권장 — `.topbar` 블러/마스크/페더 전부 제거하고 단색 배경 + `text-overflow: ellipsis` 만 유지. 하단 컴포저 블러는 유지.
7. **기본 `max_steps`**: 권장 — 일반/스마트 기본 30(로컬 LLM 30), 목표 모드는 기존 설정 유지. 비용이 걱정되면 20으로 조정 가능.
8. **버전/마이그레이션**: 새 기능 묶음을 v0.4.0으로 올리고 DB 설정 마이그레이션(`approval_mode: approve→ask`, `autonomy→yolo`, 신규 설치는 `smart`)을 포함할지 확정.
