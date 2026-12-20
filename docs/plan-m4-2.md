# M4-2 계획서 — Hermes 감사 S급 잔여 6종 마감 (승인 요청)

> 작성일: 2026-12-16
> 기준선: HEAD `7550628` (M4-1 완료) · **392 passed** · DB 스키마 **v9** · 설정 키 **110개** · 웹 UI Apple HIG
> 관련 감사 문서: `docs/hermes-agent-feature-audit.md` S7(display 8종)·S8(quick_commands)
> 비고: 예전 이미지 입력 초안 `plan-m4-2` 는 M3-7 로 흡수·삭제됐고, 이 문서가 새 M4-2 다.
> **이 문서는 승인용 계획서다 — 승인 전까지 코드 변경 없음.**

---

## 한 줄 요약

Hermes 감사 S급에서 남은 6개 — `quick_commands` · `paste_collapse` · `tool_progress_grouping` · `turn_summary` · `tool_preview_length` · `bell_on_complete` — 를 한 마일스톤(M4-2)으로 묶어 구현한다. 새 설정 키 8개, DB 스키마 v10(`quick_commands` 테이블 1개 추가), 예상 테스트 +25~30개(392 → 417~422), 예상 작업량 반나절~1일.

---

## 1. 범위

| # | 기능 | 한 줄 | 감사 출처 |
|---|---|---|---|
| 1 | `quick_commands` | 자주 쓰는 프롬프트를 `/이름` 단축어로 입력창에 불러오기 | S8 |
| 2 | `paste_collapse` | 긴 텍스트를 붙여넣으면 입력창을 접고 "N줄 · M자 [펼치기]" 바 표시 | S7 |
| 3 | `tool_progress_grouping` | 한 턴의 도구 단계 칩을 접이식 그룹으로 묶고, 새로고침 후에도 재생 | S7 |
| 4 | `turn_summary` | 답변 아래 "12.4초 · 도구 4단계 (파일 읽기 2 · …)" 한 줄 요약 | S7 |
| 5 | `tool_preview_length` | 도구 칩의 인자 미리보기 글자 수 제한(말줄임 + 툴팁) | S7 |
| 6 | `bell_on_complete` | 답변 완료 시 알림음(Web Audio 합성) + 설정 켜기/끄기·볼륨·미리 듣기 | S7 |

**이번에 하지 않는 것(사용자 지시)**: EXE 재포장 · 배포용 글꼴(OFL 교체) · Inno Setup 설치 파일 — 모두 보류.
**이번에 하지 않는 것(감사 문서)**: `tool_search`(보류) · 쉘 훅(제외) · 음성 TTS/STT(제외) · 코드 실행 커널(제외).
**M4-1 후속**: 기본 스킬 39개 한국어 재작성·원문 동봉 파일 선별은 M4-3(다음 작업)으로 분리한다.

---

## 2. 결정 요약 (승인 받을 항목 — 추천 A)

| # | 결정 | A안 (추천) | B안 (대안) | 왜 A인가 |
|---|---|---|---|---|
| **D1** | quick_commands 저장소 | **DB `quick_commands` 테이블(스키마 v10) + `/api/quick-commands` CRUD** | `app_settings` JSON 한 덩어리로 저장(스키마 변경 없음), 설정 화면 텍스트 편집만 | DB 백업·이전에 자동 포함, 사용 횟수·정렬·개별 수정/삭제 가능, 검증 규칙을 한 곳에 |
| **D2** | `/단축어` 선택 후 동작 | **입력창에 본문을 채움(자동 전송 안 함)** · `/이름 뒤 추가 텍스트`는 본문 끝에 빈 줄과 함께 붙임 | 선택 즉시 전송 | 실수 전송 방지, 첨부·수정 후 보내기 가능, 기존 전송 흐름과 충돌 없음 |
| **D3** | quick_commands 입력 UI | **입력창에서 `/`로 시작 → 팝오버 메뉴(필터·↑↓·Enter/Tab 선택·Esc 닫기)** + 관리 UI는 설정 | 툴바의 [단축어] 버튼 팝오버만(슬래시 없음) | "빠른 입력"이 핵심. 키보드만으로 호출·선택 가능 |
| **D4** | paste_collapse 형태 | **입력창(컴포저)에서 접기** — 기준(12줄 또는 1,500자) 넘으면 입력창을 3줄 높이로 접고 위에 "긴 텍스트 붙여넣음 · N줄 · M자 [펼치기] ×" 바 | 보낸 말풍선(대화 기록)에서만 접기 | 사용자가 요청한 "붙여넣기 접기"의 원래 의도. 입력값은 그대로 유지되어 전송에 영향 없음 |
| **D5** | paste_collapse 설정 | **설정 키 3개**(`display.paste_collapse`, `display.paste_collapse_lines`, `display.paste_collapse_chars`) | 상수 고정(설정 없음) | 줄/글자 기준을 사용자 작업 스타일에 맞게 조절 가능 |
| **D6** | tool_progress_grouping 표시 | **실행 중 최근 2개만 + "이전 N단계 ▸", 완료 시 그룹 전체를 "도구 N단계 ▸"로 접음** (클릭해 펼침) · 설정 `display.tool_progress_grouping`(기본 켜짐, 끄면 현재처럼 낱개) | 완료 시에도 낱개 유지하고 칩 하나만 "N단계 중 최신"으로 덮어쓰기 | 대화가 길어져도 화면이 깔끔하고, 필요하면 전체 단계를 펼쳐 볼 수 있음 |
| **D7** | tool_progress_grouping 새로고침 재생 | **저장된 `run_events`(`step`·`skill_used`)를 `/api/sessions/{id}/tool-steps`로 읽어 재생** | 실시간만 묶고 재생은 안 함(현재처럼 새로고침 후 칩 사라짐) | 턴 요약·재생 일관성. DB 에 이미 이벤트가 있어 서버 변경이 작음 |
| **D8** | turn_summary 계산·복원 | **서버가 기존 테이블(`runs`·`run_events`·`llm_usage`)에서 구조화 데이터를 계산** — `{duration_ms, steps, failures, by_tool}`. 클라이언트가 한국어 문장으로 포맷(도구 라벨 설정 반영). `/api/sessions/{id}/messages`의 어시스턴트 메시지에 `summary` 추가 + `GET /api/runs/{id}`에 `summary` 추가 | 클라이언트가 SSE 이벤트만 세어 표시(새로고침 후 사라짐) | 새로고침·재접속 후에도 정확한 소요 시간(서버 `done` 이벤트 시각 기준)과 요약이 남음. 스키마 변경 없음 |
| **D9** | tool_preview_length 적용 위치 | **표시 전용(클라이언트)** — 칩의 인자 미리보기만 말줄임(`…`), 전체 요약은 `title` 툴팁. 저장 데이터·승인 카드·서버 요약은 원문 유지 | 서버가 이벤트 저장 시점에 자름 | 비파괴적. 설정을 바꾸면 과거 기록도 즉시 새 길이로 보이고 승인 카드 정보 손실 없음 |
| **D10** | bell_on_complete 소리 | **Web Audio API 합성 2음 차임**(외부 파일 없음) · `completed`로 끝난 포그라운드 실행에서만 재생(실패·취소·예약 실행·새로고침 재생 제외) · `display.bell_on_complete`(기본 꺼짐), `display.bell_volume`(0~100, 기본 60) | `web/assets/notify.ogg` 오디오 자산 + `<audio>` | 바이너리 자산 없이 볼륨 조절·테스트 스텁이 쉬움. 자산 관리 부담 없음 |
| **D11** | bell 설정 UI | **체크박스 + 볼륨 슬라이더/숫자 + [미리 듣기] 버튼** | 체크박스만 | 볼륨을 귀에 맞게 조절하고 그 자리에서 확인 가능 |

> 승인 문구 예: "D1~D11 전부 A안으로 진행해 줘." (일부만 B로 바꾸고 싶으면 해당 번호만 말씀해 주세요.)

---

## 3. 공통 설계

### 3.1 새 설정 키 8개 (110 → 118)

| 키 | 기본값 | 허용 범위/검증 | 설명 |
|---|---:|---|---|
| `display.paste_collapse` | `true` | bool | 긴 붙여넣기 접기 사용 |
| `display.paste_collapse_lines` | `12` | 정수 4~60 | 이 줄 수를 넘으면 접음 |
| `display.paste_collapse_chars` | `1500` | 정수 200~20000 | 이 글자 수를 넘으면 접음 (줄/글자 중 먼저 넘는 쪽) |
| `display.tool_progress_grouping` | `true` | bool | 도구 단계 칩 묶기 (끄면 현재처럼 낱개) |
| `display.turn_summary` | `true` | bool | 답변 아래 턴 요약 한 줄 표시 |
| `display.tool_preview_length` | `80` | `0` 또는 정수 20~300 | 도구 인자 미리보기 최대 글자 수, 0=제한 없음 |
| `display.bell_on_complete` | `false` | bool | 완료 알림음 |
| `display.bell_volume` | `60` | 정수 0~100 | 알림음 볼륨 |

- `api/routes_settings.py`: BOOL/NUMBER 목록과 범위 검증에 추가. 범위 밖이면 기존 방식대로 422.
- 설정 화면(`web/settings.js` `paintBehavior` — "행동" 섹션의 "화면 표시" 묶음)에 체크박스·숫자 입력·[미리 듣기]를 추가한다. 체크박스는 기존처럼 즉시 저장, 숫자 입력은 해당 묶음의 [저장] 버튼으로 저장(기존 타이핑 지연 입력과 같은 패턴).

### 3.2 스키마·API 변경 요약

| 구분 | 내용 |
|---|---|
| DB 스키마 | **v9 → v10**: `quick_commands` 테이블 추가(아래 DDL). 기존 마이그레이션 메커니즘(자동 백업 후 적용) 그대로. 기존 테이블 변경 없음. |
| 신규 API | `GET/POST /api/quick-commands`, `PUT/DELETE /api/quick-commands/{id}`, `POST /api/quick-commands/{id}/used` · `GET /api/sessions/{session_id}/tool-steps` |
| 기존 API 확장 | `GET /api/sessions/{session_id}/messages` — 어시스턴트 메시지에 `summary`(구조화) 추가 · `GET /api/runs/{run_id}` — `summary` 추가 |
| 신규 파일 | `src/hermes_kr/core/quick_commands.py` · `src/hermes_kr/core/turn_summary.py` · `src/hermes_kr/api/routes_quick.py` · `src/hermes_kr/web/bell.js` |
| 수정 파일 | `db/schema.sql` · `db/migrate.py` · `db/repo.py` · `api/app.py` · `api/routes_chat.py` · `api/routes_settings.py` · `web/index.html` · `web/app.js` · `web/chat.js` · `web/settings.js` · `web/style.css` · 해당 테스트 |

```sql
-- v10 (M4-2 D1)
CREATE TABLE IF NOT EXISTS quick_commands (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL UNIQUE COLLATE NOCASE,  -- 슬래시 제외 이름 (예: 번역)
  body        TEXT NOT NULL,                        -- 입력창에 채워질 본문 (최대 4,000자)
  description TEXT NOT NULL DEFAULT '',             -- 한 줄 설명 (최대 80자, 선택)
  use_count   INTEGER NOT NULL DEFAULT 0,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quick_commands_order ON quick_commands(use_count DESC, name ASC);
```

### 3.3 설정 키 검증·테스트 영향

- 스키마 버전 리터럴(v9)을 단언하는 기존 테스트(`tests/test_db.py`·`test_kb.py`·`test_web.py` 등)와 설정 안내 문구를 **v10**으로 갱신한다(이전 마이그레이션과 같은 패턴).
- `tests/test_db.py`에 v9→v10 업그레이드(자동 백업·기존 데이터 보존·새 테이블 생성) 테스트 추가.
- `tests/test_m3_11_display.py` 등 기존 UI 가드는 유지되고 깨지지 않아야 한다.

---

## 4. 기능별 상세 사양

### 4.1 quick_commands (D1·D2·D3 + D11 외 관리 UI)

**저장 규칙**
- 이름: 앞의 `/` 제거·trim 후 1~24자, `^[가-힣A-Za-z0-9_-]+$` (공백·`/` 불가). 대소문자 무시 유일(`COLLATE NOCASE`). 중복이면 422 `"같은 이름의 단축어가 이미 있어요."`
- 본문: trim 후 1~4,000자. 설명: 0~80자.
- 개수 상한 50개. 정렬은 `use_count DESC, name ASC`(자주 쓰는 순).

**API**
- `GET /api/quick-commands` → `{items:[{id,name,description,body,use_count,created_at,updated_at}], count}`
- `POST /api/quick-commands` `{name, body, description?}` → `{ok:true, item}` (422: 이름/본문 검증·중복·상한)
- `PUT /api/quick-commands/{id}` `{name?, body?, description?}` → `{ok:true, item}` (404 없음)
- `DELETE /api/quick-commands/{id}` → `{ok:true}`
- `POST /api/quick-commands/{id}/used` → `use_count+1` 후 `{ok:true, item}`
- 모든 요청은 기존 Bearer 토큰 인증을 따른다.

**입력창(컴포저) UI**
- 입력창 값이 `/`로 시작하면(첫 줄) 입력창 **위**에 팝오버 표시. `/` 뒤 첫 공백까지를 검색어로 이름·설명 부분일치 필터.
- 각 항목: `이름` + 한 줄 설명(있으면) + `사용 N회`. ↑/↓ 이동, Enter/Tab/클릭 선택, Esc 닫기. 한글 IME 조합 중(`e.isComposing`)의 Enter는 선택으로 처리하지 않는다(조합 확정 우선).
- 선택 시: 입력값이 `/이름` 뿐이면 → 본문으로 교체. `/이름 추가 텍스트`면 → `본문 + "\n\n" + "추가 텍스트"`로 교체. 커서는 끝으로, 자동 전송 안 함. 선택한 단축어에 `POST .../used` 호출.
- 선택 후 팝오버 닫힘. 입력창이 비거나 `/`로 시작하지 않게 되면 팝오버 닫힘. 단축어가 하나도 없으면 팝오버에 `"저장된 단축어가 없어요 — 설정 → 자주 쓰는 프롬프트에서 추가해 주세요."` 표시.
- 팝오버가 열려 있고 선택 가능한 항목이 있을 때만 Enter를 가로챈다(그 외 Enter는 기존처럼 전송). Esc는 팝오버만 닫고 입력값 유지.

**설정 관리 UI** (`settings.js` — "행동" 섹션 아래 또는 별도 `#quick-commands-section`)
- 목록: 이름·설명·사용 횟수·[편집]·[삭제(confirm)]. 빈 상태 안내.
- 추가/편집 폼: 이름(앞에 고정 `/` 표시), 한 줄 설명, 본문 textarea, [저장]/[취소]. 오류 메시지 그대로 표시.
- 편집 중 설정 값을 다시 불러오는 다른 저장(`put`)과 충돌하지 않도록 `paintBehavior`와 독립된 `paintQuickCommands(root, snap)`로 관리한다.

**파일**: `db/schema.sql`, `db/migrate.py`, `core/quick_commands.py`, `api/routes_quick.py`, `api/app.py`, `web/chat.js`(팝오버·키 핸들링), `web/settings.js`, `web/style.css`.
**테스트(+8 예상)**: v9→v10 업그레이드/백업, CRUD, 이름·본문·중복·상한·404 검증, used 카운트, 정렬, UI 가드(chat.js `/api/quick-commands`·`isComposing`·팝오버 클래스, settings.js 관리 UI), 브라우저 실측.

---

### 4.2 paste_collapse (D4·D5)

**동작**
- `paste` 이벤트의 `text/plain`만 대상으로 한다(이미지 붙여넣기 첨부 로직은 기존 그대로 — 현재 `chat.js` paste 핸들러는 이미지 파일만 처리하므로 텍스트 경로를 추가).
- 붙여넣기 후 입력창 전체 값이 `lines > display.paste_collapse_lines` **또는** `chars > display.paste_collapse_chars`이면 접힌 상태로 전환(설정 `display.paste_collapse`가 꺼져 있으면 아무것도 안 함).
- 접힌 상태:
  - 입력창은 3줄 높이(약 68px)로 고정하고 스크롤 가능. 전체 텍스트는 textarea 값에 그대로 남아 있으며 전송 시 **전문이 그대로 전송**된다.
  - 입력창 바로 위(컴포저 도구줄 아래)에 바 표시: `긴 텍스트 붙여넣음 · 42줄 · 3,210자 [펼치기] [×]`
  - [펼치기] → 입력창을 원래 자동 높이(최대 160px)로 펼치고 버튼 라벨 [접기]. [×] → 입력값 비우고 바·상태 초기화(기존 `updateComposer` 호출).
- 접힌 상태에서 사용자가 직접 타이핑/삭제해 값이 기준 아래로 내려가면 바를 숨기고 접힘 해제. 전송·세션 이동 시 상태 초기화.
- 접힌 상태에서도 `updateComposer()`가 높이를 덮어쓰지 않도록 `composer.pasteCollapsed` 플래그를 둔다.
- 기준은 붙여넣기로 판단하되, 이미 접힌 상태에서 추가 붙여넣기도 다시 기준 검사.
- 설정이 꺼져 있으면 현재와 동일(최대 160px 자동 높이).

**파일**: `web/chat.js`, `web/style.css`(`.paste-collapse-bar`, `.composer-input.collapsed` 등), `api/routes_settings.py`.
**테스트(+4 예상)**: 설정 키 3개 범위/기본값, UI 가드, 브라우저 실측(긴 텍스트 40줄 붙여넣기 → 바 문구·입력창 높이·펼치기/접기/×, 전송 후 API에 저장된 사용자 메시지가 원문 전체인지 확인).

---

### 4.3 tool_progress_grouping (D6·D7)

**표시 규칙**
- 설정 `display.tool_progress_grouping`이 켜져 있으면(기본) 한 실행(run)의 도구 단계 칩(`step`)과 스킬 칩(`skill_used`)을 `<div class="activity-group" data-run-id="…">` 하나로 묶는다.
- 실행 중: 그룹 안에 **최근 2개** 칩만 보이고, 앞의 것들은 숨김. 그룹 머리에 `이전 N단계 ▸` 토글(있을 때만) 표시. 클릭 시 전체 펼침/접기.
- 완료 시(`done` 이벤트·`finishRun`): 그룹을 접힌 요약 헤더 하나로 표시: `도구 N단계 ▸` (실패가 있으면 ` · 실패 F`). 클릭하면 모든 칩 펼침.
  - 단계가 0개면 그룹을 만들지 않는다. 1개면 지금처럼 칩 하나만 보여 준다.
- 설정이 꺼져 있으면 현재와 동일하게 낱개 칩(`.activity > .chip`)을 순서대로 표시한다(그룹 헤더 없음).
- 각 칩은 지금 형식 유지: `[n] 도구라벨 · 요약 (실패)` + 성공/실패 아이콘. D9(미리보기 길이) 적용.
- 새 메시지 전송 시: 기존 코드는 이전 `.activity` 를 지워 버리는데, 그룹(`.activity-group`)은 남기고 이번 실행 전용 컨테이너만 새로 만든다. (이전 턴의 칩이 사라지지 않음)

**재생(D7)**
- `GET /api/sessions/{session_id}/tool-steps` (404: 세션 없음)
  ```json
  {"runs": [
    {"run_id": "r_…", "events": [
      {"type": "step", "step_no": 0, "tool": "fs_read", "ok": true, "summary": "note.txt 읽기"},
      {"type": "skill_used", "slug": "메모-정리", "use_count": 2, "step_no": 1}
    ]}
  ]}
  ```
  - `run_events` JOIN `runs` 로 세션의 `step`·`skill_used` 이벤트를 오래된 순으로 최대 500개, `run_id` 별로 묶어 반환.
- 대화 불러오기(`loadMessages`) 때 `run_id`가 있는 어시스턴트 말풍선에 `data-run-id` 를 붙이고, 재생 응답의 각 run 그룹을 **해당 어시스턴트 말풍선 바로 위**에 삽입한다(없으면 세션 끝에). 완료된 실행이므로 접힌 헤더 상태로 표시.
- 실행 중 새로고침: `loadMessages` 후 진행 중 run의 기존 이벤트를 재생한 그룹에 새 이벤트가 이어 붙는다. 같은 `(run_id, step_no, type)` 키로 중복 삽입 방지(`data-ev-key`).
- 세션을 전환하면 재생 응답이 늦게 와도 `currentSessionId` 가드로 무시(기존 `replaySkillNotes` 와 같은 패턴).

**파일**: `web/chat.js`, `web/style.css`, `api/routes_chat.py`, `db/repo.py`.
**테스트(+6 예상)**: tool-steps API(순서·run 그룹·skill_used 포함·최대 개수·404), UI 가드(`activity-group`, `tool_progress_grouping`, `tool-steps`), 브라우저 실측(3단계 도구 실행 → 실행 중/완료 접힘·펼침, 새로고침 후 그룹이 해당 답변 위에 재생, 설정 끄기 → 낱개 표시).

---

### 4.4 turn_summary (D8)

**데이터(구조화)**
- `core/turn_summary.py` `summarize_run(conn, run_id)` 및 배치 `summaries_for_runs(conn, run_ids)`:
  - `duration_ms`: `runs.created_at` → 해당 run의 마지막 `done` 이벤트 `created_at`(없으면 `runs.updated_at`). 음수는 0으로.
  - `steps`: `run_events` 의 `type='step'` 개수, `failures`: 그중 `payload.ok == false` 개수.
  - `by_tool`: step 이벤트의 `tool` 별 개수.
  - (도구 이름은 서버에서 번역하지 않는다 — 클라이언트가 `toolLabel()` 로 표시하므로 `display.friendly_tool_labels` 설정을 그대로 존중)
- 응답 예: `{"duration_ms": 12400, "steps": 4, "failures": 1, "by_tool": {"fs_read": 2, "fs_write": 1, "shell_exec": 1}}`
- `GET /api/sessions/{id}/messages`: 어시스턴트 메시지(마지막이 아니라 **모든** 어시스턴트 메시지)에 `summary` 필드 추가. `run_id` 없는 메시지는 `null`. 메시지 최대 200개라 `summaries_for_runs` 로 배치 조회(쿼리 2~3개).
- `GET /api/runs/{id}` 에 `summary` 추가.

**표시(클라이언트)**
- 설정 `display.turn_summary`(기본 켜짐)이 켜져 있을 때만 어시스턴트 말풍선의 `.msg-tools` 아래(또는 그 안 오른쪽)에 `.turn-summary` 한 줄을 표시.
- 포맷:
  - `steps == 0` → `"3.2초 · 답변만"`
  - `steps > 0` → `"12.4초 · 도구 4단계 (파일 읽기 2 · 파일 쓰기 1 · 명령 실행 1)"` + 실패가 있으면 `" · 실패 1"`
  - 도구 종류가 4개 이상이면 많은 순 상위 3개 + `"외 N"`.
  - 시간: 1초 미만 `"0.6초"`, 60초 이상 `"1분 12초"`.
- 실시간: 완료(`finishRun`에서 `status === "completed"`) 시 `GET /api/runs/{id}` 를 불러 `summary` 를 해당 어시스턴트 말풍선(`data-message-id` 또는 `data-run-id`)에 붙인다. 실패·취소로 끝난 실행에도 `summary`는 표시(어시스턴트 말풍선이 없으면 생략). `GET` 실패는 조용히 넘어감.
- 새로고침: `/api/sessions/{id}/messages` 의 `summary` 로 말풍선 생성 시 바로 렌더.
- 설정을 끄면 새로 보이는 말풍선에서는 숨김(이미 그려진 DOM 은 새로고침 시 반영 — 단순함 우선).
- `display.show_cost`(토큰/비용)는 기존 `.msg-cost` 그대로 두고 중복 표기하지 않는다.

**파일**: `core/turn_summary.py`(신규), `api/routes_chat.py`, `web/chat.js`, `web/style.css`, `api/routes_settings.py`.
**테스트(+5 예상)**: `summarize_run` 포맷 데이터(0단계·실패·시간 포맷용 원시값), messages 응답 summary 포함·run_id 없는 메시지 null, runs/{id} summary, UI 가드(`turn-summary`, `display.turn_summary`), 브라우저 실측(도구 3단계 실행 후 요약 줄 표시·새로고침 유지·설정 끄기).

---

### 4.5 tool_preview_length (D9)

- 설정 `display.tool_preview_length` (기본 80, 0=제한 없음, 20~300).
- 적용 대상: 도구 단계 칩의 **인자 미리보기 부분**(현재 `data.summary`), 실시간·그룹 재생·낱개 모두 동일. `toolLabel()` 로 만든 도구 이름과 `[n]` 접두어, `스킬 사용` 칩은 자르지 않는다.
- 동작: `String(summary).length > n` 이면 앞 `n`자 + `…` 로 표시하고, 칩에 `title` 속성으로 **원문 전체**(`[n] 도구 · 원문`)를 넣는다. n=0이면 현재와 동일하게 전문 표시.
- 승인 카드(`data.preview`), 턴 요약, 알림 노트, 서버에 저장되는 `run_events`/`tool_calls` 값은 자르지 않는다.
- `clipPreview(text, n)` 헬퍼는 `chat.js`에 둔다. (그룹·재생 렌더 경로가 모두 이 헬퍼를 통과)
- **파일**: `web/chat.js`, `api/routes_settings.py`.
- **테스트(+4 예상)**: 설정 범위(0 허용, 1~19·301 이상 422), UI 가드, 브라우저 실측(긴 인자(예: 긴 쿼리로 `fs_search`/`shell_exec`) 실행 → 칩 글자 수 n+1 이하·말줄임·`title` 원문, 설정 0 → 전문, 새로고침 재생 칩에도 적용).

---

### 4.6 bell_on_complete (D10·D11)

- **새 파일 `web/bell.js`** (index.html에서 `bell.js` 를 settings.js·chat.js 보다 먼저 로드):
  - `window.HermesBell = { unlock(), playComplete(), preview(volume) }`
  - Web Audio: 첫 사용자 제스처(`pointerdown`·`keydown` 1회성, 캡처)에서 `AudioContext` 생성/resume. 브라우저가 막으면 조용히 넘어간다(오류 표시 없음).
  - `playComplete()`: 설정 `display.bell_on_complete` 가 true일 때만. `display.bell_volume`/100 × 0.25 마스터 게인. 두 음(예: 880Hz → 1318.5Hz, 각 ~0.16초, 지수 감쇠)을 순서대로 재생. `AudioContext` 미지원 환경은 no-op.
  - `preview(volume)`: 설정 화면 [미리 듣기] 버튼에서 호출(켜짐 여부와 무관하게 볼륨으로 재생).
- **재생 시점**: `chat.js` `finishRun(status, runId)` 에서 `status === "completed"` 일 때만 `HermesBell.playComplete()` 호출. 실패·취소·`onerror` 복구 완료·새로고침 복원·예약(cron) 백그라운드 실행·타이핑 지연 중간에는 울리지 않는다.
- **설정 UI**: "화면 표시" 아래 "완료 알림음" 묶음 — 체크박스 `완료되면 알림음 재생`, 볼륨 숫자/슬라이더(0~100), [미리 듣기]. 체크박스·볼륨 모두 `PUT /api/settings` 로 저장하며 설정 스냅샷(`Hermes.state.settings`)도 갱신.
- **파일**: `web/bell.js`(신규), `web/index.html`, `web/chat.js`, `web/settings.js`, `web/style.css`, `api/routes_settings.py`.
- **테스트(+4 예상)**: bell.js 정적 가드/로드 순서, 설정 키 기본·범위, chat.js 완료 시 호출 조건 가드, 브라우저 실측(`AudioContext` 스텁으로 oscillator start 횟수 기록 → 켜짐일 때 완료 후 2회·꺼짐일 때 0회, [미리 듣기] 동작, 볼륨 저장).

---

## 5. 구현 순서

1. **공통 토대**: 스키마 v10(`quick_commands`) + 마이그레이션 + 기존 스키마 리터럴 테스트 갱신 + 설정 키 8개 검증 + `core/quick_commands.py` + `api/routes_quick.py` (+ 테스트).
2. **quick_commands UI**: 입력창 `/` 팝오버 + 설정 관리 UI + 브라우저 실측.
3. **paste_collapse**: 컴포저 붙여넣기 접기·바 + CSS + 실측.
4. **tool_progress_grouping + 재생**: `tool-steps` API + `chat.js` 그룹 렌더/재생 + CSS + 실측.
5. **turn_summary**: `core/turn_summary.py` + messages/runs API + 클라이언트 표시 + 실측.
6. **tool_preview_length**: `clipPreview` 적용(실시간·그룹·재생 공통) + 설정 + 실측.
7. **bell_on_complete**: `web/bell.js` + `finishRun` 연결 + 설정 UI + 실측.
8. **마무리**: 전체 테스트(`uv run pytest -p no:warnings -o addopts="" -q`) 392+ 신규 전부 통과, `node --check`, `docs/PROGRESS.md` M4-2 절 기록, 감사 문서 잔여 표시 갱신, 커밋 `M4-2: … + 테스트 N개(NNN passed)`.

각 단계마다: 테스트 추가 → 가짜 공급자 기준 자동 테스트 통과 → 브라우저 실측(스크래치 데이터 폴더, 화면 스크린샷) → 다음 단계. 실제 API 키·유료 호출은 이번에도 쓰지 않는다(가짜 LLM 스크립트만 사용).

---

## 6. 예상 테스트 수

| 영역 | 예상 추가 |
|---|---:|
| quick_commands(스키마·API·UI) | +8 |
| paste_collapse | +4 |
| tool_progress_grouping(+재생 API) | +6 |
| turn_summary | +5 |
| tool_preview_length | +4 |
| bell_on_complete | +4 |
| **합계** | **+31 내외 (392 → 약 423, 417~425 범위 예상)** |

---

## 7. 위험과 완화

| 위험 | 완화 |
|---|---|
| 스키마 v10 마이그레이션 | 기존 자동 백업·마이그레이션 경로 그대로, v9→v10 업그레이드 보존 테스트 + 기존 스키마 리터럴 테스트 갱신 |
| 한글 IME 조합 중 Enter 로 단축어/전송 오작동 | `e.isComposing`이면 팝오버 선택 Enter 처리 보류, 조합 종료 후 처리 |
| slash 팝오버 Enter 가 전송과 충돌 | 팝오버 열림 + 선택 가능 항목 있을 때만 `preventDefault`; 그 외는 기존 전송 |
| 긴 붙여넣기 접힘 후 높이 계산 덮어쓰기 | `composer.pasteCollapsed` 플래그를 `updateComposer`보다 우선; 전송·비우기에서 초기화 |
| 재생 그룹 중복·순서 어긋남 | `data-ev-key`(run_id:type:step_no) 중복 방지, 어시스턴트 말풍선에 `data-run-id` 부여, 세션 가드 |
| 메시지 목록에서 요약 N+1 쿼리 | `summaries_for_runs` 배치 조회(run_ids IN …) |
| 브라우저 자동재생 정책으로 알림음 무음 | 첫 사용자 제스처에서 unlock, 미리 듣기 버튼 제공, 실패 시 조용히 무시 |
| 설정 범위 밖 값으로 UI 깨짐 | 서버 422 + 클라이언트 입력 min/max/기본값 fallback |
| 기존 기능 회귀(칩·시각·비용·스킬 노트 재생) | 기존 392 테스트 전부 유지 + UI 가드·실측 항목에 기존 표시 확인 포함 |

---

## 8. 승인 요청

- **D1 ~ D11 전부 A안**으로 진행해도 될까요?
- B안으로 바꾸고 싶은 번호가 있으면 말씀해 주세요.
- 승인해 주시면 구현 순서 1번(공통 토대·quick_commands)부터 바로 시작하고, 단계별로 테스트·브라우저 실측 후 보고하겠습니다.

## 구현 결과 (2026-12-16, D1~D11 전부 A안)
- 완료: `quick_commands` 스키마 v10·API·`/` 팝오버·설정 관리, `paste_collapse`(접힘 84px — 실측 후 68→84 보정), `tool_progress_grouping`+`/tool-steps` 재생, `turn_summary`(구조화 API+클라이언트 포맷, 0ms는 "1초 미만"), `tool_preview_length`(`clipPreview`), `bell_on_complete`(`web/bell.js`+`[미리 듣기]`), 설정 키 8개(110→118).
- 계획과 달라진 점: (1) 붙여넣기 접힘 높이 68px→84px(3줄 하단 잘림 방지). (2) 새로고침 재생 그룹은 진행 중이 아니면 접힌 상태로, 진행 중이면 펼친 상태로 표시. (3) 실시간 턴 요약은 해당 run 의 말풍선(`data-run-id`)이 있을 때만 부착(실패 실행이 다른 말풍선을 덮지 않음).
- 테스트: `tests/test_m4_2.py` 7개(여러 단언 포함) → 전체 399 passed. 브라우저 실측 8791(가짜 LLM) 완료.
