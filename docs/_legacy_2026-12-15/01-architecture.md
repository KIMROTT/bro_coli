# 01. 아키텍처 — Hermes KR (v2.1 스펙의 PC 앱 적용)

> 대상 독자: 초보자도 읽을 수 있게 풀어 쓴 설명 + 구현 경계. 결정 근거는 `00-interview-decisions.md`, 규칙 원문은 `ai-agent-dev-prompt-v2.1.md`.

---

## 1. 한눈에 보기 (쉬운 설명)

비유: **작은 사무실 하나**가 내 PC 안에 생긴다.

```
┌──────────────────────────── 내 PC (Windows) ────────────────────────────┐
│                                                                          │
│  [창구] 화면(web/, 나중엔 데스크톱 창)                                       │
│     │  대화 입력 / 승인 카드 클릭 / 설정 화면                               │
│     ▼                                                                    │
│  [접수처] 로컬 API (FastAPI, 127.0.0.1:포트, 실행마다 새 토큰)                │
│     │  POST /runs, GET /runs/{id}/events(SSE), /input, /approvals ...    │
│     ▼                                                                    │
│  [사무실] 실행기(runner) ──▶ 오케스트레이터 루프(orchestrator)               │
│     │                         ├─ planner  : AI에게 다음 행동 묻기 (유일한 LLM) │
│     │                         ├─ policy   : 권한 검사 (L0/L1/L2)           │
│     │                         ├─ executor : 도구 실행 (타임아웃/재시도)      │
│     │                         └─ verify   : 결과가 목표에 맞는지 판정         │
│     │                                                                    │
│  [기록실] SQLite 파일 (모든 상태: runs, run_steps, tool_calls, approvals...) │
│  [금고]   Windows DPAPI 암호화 파일 (API 키 — 화면·AI·로그에 안 보임)         │
│  [경비원] 스위퍼 — 30초마다: ①임대 만료 ②승인 TTL ③마감 초과 ④예약 도래        │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
        │ 인터넷으로 나가는 곳은 이 두 가지뿐 (둘 다 남의 서버, 우리 서버 아님)
        ├──▶  오픈게이트웨이 (AI 두뇌)  https://apis.opengateway.ai/v1
        └──▶  읽어올 웹페이지 / (후속) 검색 서비스
```

- **우리 서버는 없다.** 프로그램은 사용자 PC에서만 돈다. 데이터(대화·기억·키)는 그 PC 밖으로 나가지 않는다(키는 오픈게이트웨이 호출에만 쓰임).
- **모든 상태는 SQLite에.** PC가 꺼지거나 프로그램이 죽어도 마지막으로 저장한 스텝부터 이어서 한다.
- **모델은 키를 모른다.** AI(planner)는 "자격증명 참조 ID"만 보고, 실제 키는 실행기가 오픈게이트웨이로 요청을 보낼 때만 메모리에서 쓰인다.

---

## 2. 컴포넌트 경계와 책임

| 컴포넌트 | 위치(패키지) | 책임(한 줄) | 하지 않는 것 |
|---|---|---|---|
| **진입점/런처** | `hermes_kr/main.py` | 설정 로드 → 마이그레이션 → FastAPI·실행기·스위퍼 시작, 채팅 창 열기 | 판단 로직 |
| **로컬 API** | `hermes_kr/api/` | 화면과의 계약(HTTP+SSE). 인증 토큰 검사, 입출력 검증(pydantic), DB에 접수 | LLM 직접 호출, 루프 판단 |
| **실행기(runner)** | `orchestrator/runner.py` | `queued` run을 집어 lease 잡고 `running`으로, `run_loop` 호출, heartbeat | 계획/판정 |
| **루프** | `orchestrator/loop.py` | v2.1 1.1 의사코드 그대로: plan → bind → policy → execute → verify → persist / pause / finish | 도구 내부 구현 |
| **상태 머신** | `orchestrator/states.py` | 상태·전이표 상수, 잘못된 전이 예외, `run_events` 기록 | — |
| **planner** | `orchestrator/planner.py` + `llm/` | 컨텍스트 조립(1.1.1 순서) → OpenAI 호환 호출 → JSON Schema 구조화 출력 검증 → 폴백 → 토큰/비용 차감 | 도구 실행 |
| **verify** | `orchestrator/verify.py` | 도구 `verify_rules` 우선, 필요 시 LLM 판정(실패 시 1회 재시도 후 `verification_failed`) | 부작용 되돌리기 |
| **예산** | `orchestrator/budget.py` + `llm/pricing.py` | 모델 단가(`/v1/models` pricing, USD/token) → 원화 환산, run/일/월 상한 검사, `llm_usage` 기록 | — |
| **도구** | `tools/` | `base.py`(계약·레지스트리) + 어댑터: `fetch_url`, `get_current_time` (M1) / `web_search`, `send_kakao`, `send_mail` (후속) | 정책 판단 |
| **정책** | `policy/` | `permissions.yaml`(도구별 L0/L1/L2) + `gate.py`: `allow`/`needs_approval`/`denied`, `args_hash` 계산·비교, 반복 우회 탐지 | 도구 등급을 모델 말로 바꾸기 |
| **시크릿** | `secrets/vault.py`, `redact.py` | DPAPI 암호화 저장/읽기, 로그·출력 패턴 마스킹(카드·전화·주민번호·토큰) | 평문 저장 |
| **기억** (M4) | `memory/` | 3계층(작업/회기요약/장기) 조립·검색(FTS5+임베딩)·만료·민감정보 제외 | — |
| **알림** (M2) | `notify/local.py` | 앱 내 알림·트레이, `notifications` 기록 | 외부 발송(후속) |
| **관측성** | `observability/` | 구조화 로그(리댁션 통과), `run_events` 타임라인 API, (후속) OTel | — |
| **DB** | `db/` | 연결(WAL, foreign_keys), `migrations/*.sql` 적용, 리포지토리(테이블별 함수) | 비즈니스 규칙 |
| **화면** | `web/` | 채팅, 진행 표시(스텝·도구 호출), 승인 카드, 설정(키 입력·모델 고르기·연결 테스트·예산) | 판단 로직 없음("얇은 화면") |

의존 방향은 **api → orchestrator → (llm, tools, policy, secrets, db)** 단방향. 루프는 도구를 이름으로만 알고, 도구는 루프를 모른다. 결과는 `run_events`/DB로 돌려준다(시그널/관찰 패턴).

---

## 3. 실행 모델 (PC 앱)

- **프로세스 1개, 스레드/태스크 소수**: `asyncio` 이벤트 루프 위에서 ① FastAPI(uvicorn, `127.0.0.1` 랜덤 또는 고정 포트) ② 실행기 태스크(동시 실행 run 상한 기본 1~2) ③ 스위퍼 태스크(기본 30초 주기, 시작 시 1회) ④ (M2+) pywebview 창.
- **로컬 API 보안**: `127.0.0.1` 바인딩, 실행마다 무작위 32바이트 토큰 생성 → 화면에 주입(개발: 시작 시 콘솔에 URL 출력, 데스크톱 창: JS 브리지로 전달). 모든 `/api` 요청은 `Authorization: Bearer <token>` 필수. 외부 네트워크 노출 없음.
- **SQLite 설정**: 파일 `%LOCALAPPDATA%\HermesKR\data\hermes.db` (개발 중 `HERMES_KR_DATA_DIR=./data`), `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;`. 쓰기 트랜잭션은 `BEGIN IMMEDIATE`. 한 프로세스 안에서 쓰기 직렬화.
- **재개**: 앱 시작 시 스위퍼 ①이 `status='running'` 이면서 `lease_expires_at < now` 인 run을 `queued`로 되돌린 뒤 실행기가 이어 받는다. (데스크톱 앱은 PC 종료 시 프로세스가 통째로 사라지므로 "다음에 켤 때 이어서"가 기본 시나리오)
- **화면 전달**: 화면은 `GET /runs/{id}/events`(SSE)로 전이·스텝·승인 요청을 받는다. SSE ID = `run_events.id` → `Last-Event-ID`/`after`로 끊겨도 이어 받음.

---

## 4. 데이터 흐름 — 대화 한 번

```
[사용자] "이 링크 내용 요약해줘: https://..."
   │ POST /api/sessions/{id}/messages {content}
   ▼
[API] messages(user) 저장 → runs 생성(created→queued, goal=사용자 문장) → 202 {run_id, message_id}
   │ (비동기)
   ▼
[실행기] lease 획득 → running → run_loop(run, resume=None)
   ├─ planner.next(run)  → {"action":"tool_call","tool":"fetch_url","args":{"url":"..."}}
   ├─ tool_registry.bind() → input_schema 검증 OK
   ├─ policy.check() → allow (fetch_url = L0)
   ├─ idempotency_key "run:1:fetch_url" 선점(INSERT … ON CONFLICT → 이미 succeeded면 저장 출력 재사용)
   ├─ executor.execute() → {title, text, chars, truncated, source_url}
   ├─ verify() → 규칙: 본문 비어있지 않음 OK
   ├─ persist_step(): run_steps(step_no=1) + tool_calls(succeeded) + run_events(step)
   ├─ planner.next(run) → {"action":"respond","text":"..."(한국어 요약)}
   └─ finish(completed) → messages(assistant) 저장 → run_events(completed) ──▶ SSE로 화면에 푸시
```

### 승인 대기(L2) 가 생기면

```
planner.next → tool_call(send_mail) → policy.check → needs_approval
   → pause(run,"waiting_approval",call): runs.pending_tool_call_id, tool_calls 행(status=waiting_approval),
     approvals 행(request_payload: 대상·수신자·금액·diff·만료시각, nonce), run_events(approval_requested)
   → 실행기: worker_id=NULL, lease=NULL (run은 worker를 놓는다)
   → 화면: 승인 카드 표시(대화 흐름과 분리된 카드)
   → 사용자 클릭: POST /api/runs/{id}/approvals {approval_id, nonce, decision}
       → decision 기록, waiting_approval → queued (resume_kind="approval")
   → 실행기: run_loop(run, resume="approval") → planner 호출 없이 저장된 tool_call 로드
       → args_hash 비교 → 일치하면 execute → verify → persist_step → (다음 반복은 planner부터)
   → TTL 만료·무응답: 스위퍼 ②가 decision=expired, run → canceled("approval_expired")
```

### `ask_user` 가 생기면

```
planner.next → {"action":"ask_user","question":"어느 링크를 말씀하시는 건가요?"}
   → pause(run,"waiting_input",question): runs.pending_question 저장, run_events(question)
   → 화면: 질문 말풍선
   → 사용자 답변: POST /api/runs/{id}/input {answer} → 관찰(user_input) 기록, waiting_input → queued(resume_kind="input")
   → 실행기: run_loop(run, resume="input") → 새 관찰 기록 후 planner.next()부터
```

### 링크 요약 예시에서 도구 2개 조합 (M1 데모)

`get_current_time`("오늘 날짜가 뭐야? 이 링크랑 같이 알려줘") → `fetch_url` → `respond` : 도구 2회 이상 호출 + 최종 응답. 이 run 도중 실행기를 강제 종료(kill) → 재기동 → 스위퍼가 lease 회수 → `attempt` 증가와 함께 이어서 완료.

---

## 5. 루프·계약 요약 (v2.1 1장의 PC 적용판 — 원문 그대로 준수)

- `run_loop(run, resume=run.resume_kind)` — `resume ∈ {None, "approval", "input", "handover"}`.
  - `approval`: **planner 호출 금지**, `runs.pending_tool_call_id` 로드 → 최신 승인 1건(`(tool_call_id, created_at desc)`) 검사(approved·TTL·args_hash) → execute부터.
  - `input`/`handover`: 새 관찰 기록 → planner.next()부터.
  - 계획 경로: `ask_user` → pause(waiting_input) / `respond` → finish(completed) / `tool_call` → bind → policy.
  - policy: `needs_approval` → pause(waiting_approval) / `denied`(정책상 영구 금지) → `policy_denied` 관찰 후 continue / `allow` → execute → verify → persist_step.
  - 예산 초과 → `finish(run,"failed","budget_exhausted")`. 루프 상한 `run.max_steps`(기본 12), 1회전 = `persist_step` 1회 = `step_no` +1.
- `planner.next(run)` — 구조화 출력 `{action, tool?, args?, text?, question?, reason}` (JSON Schema 강제). 파싱·스키마 실패 1회 재시도 후 `failed("planner_output_invalid")`. 컨텍스트 순서: 시스템 → 장기 기억 → 회기 요약 → 작업 기억 → run 이력. 폴백 모델(설정), 사용 시 `run_events` 기록. 호출 직전 예상 토큰 검사, 호출 직후 확정 usage로 `token_used`·`cost_usd`·`llm_usage` 커밋.
- `verify(run, call, result)` — 결정적 규칙(`verify_rules`) 우선, 없으면 LLM 판정(실패 시 1회 재시도 후 `verification_failed`). 실패 시 관찰 + step 소모 후 재계획. 같은 도구·같은 `args_hash` 2회 연속 실패 → 재시도 금지.
- 도구 계약 필드: `name, description, input_schema, output_schema, verify_rules, side_effect, requires_approval(정책에서 파생), reconcile, credential_ref, timeout_s, retry_policy, idempotent, error_taxonomy`.

### 도구(권한) 정책 초안 — `policy/permissions.yaml` (v2.1 3.1)

| 등급 | 도구 예 | 처리 |
|---|---|---|
| L0 읽기 | `fetch_url`, `get_current_time`, (후속) `web_search` | 무승인 자동 실행 |
| L1 되돌릴 수 있는 변경 | (후속) `save_memo`, `add_calendar_event`, `save_draft` | 무승인 + 사후 알림 |
| L2 사전 승인 | (후속) `send_kakao_message`, `send_email`, `confirm_reservation`, `delete_*`, `purchase_*` | **항상 `needs_approval` → `waiting_approval`** |
| 영구 금지 (`denied`) | 정책상 차단된 도구·인자(예: 비밀번호 변경, 현금이체) | 실행 안 함 + `policy_denied` 관찰 + 모델 재계획 |

**"결제 자동 대행"은 하지 않는다**: 쇼핑·예약 도구는 "주문서 작성까지"가 L1, "결제 버튼"은 사용자가 직접 누르도록 안내(L2 승인과 별개로 사용자 인계). 자세한 표는 `05-state-machine-and-policy.md`.

---

## 6. 설정·시크릿·예산

| 항목 | 저장 위치 | 화면 노출 | 비고 |
|---|---|---|---|
| OpenGateway API 키 | DPAPI 암호화 파일(vault.dat) | **절대 다시 표시 안 함** (`has_api_key: true/false`만) | 설정 화면 입력 → 쓰기 전용 |
| base_url / 기본 모델 / 폴백 모델 / 환율 / 예산 | SQLite `app_settings` | 표시·수정 가능 | 키 아님 |
| 대화·기억·run 기록 | SQLite `hermes.db` | 대화 화면 + 내보내기/삭제 | 사용자 요청 시 삭제 |
| 사용량 | `llm_usage` (모델, 토큰, USD, KRW, 시각) | 설정 화면에 오늘/이번 달 사용액 | 월 10,000원·일 1,000원 기본 상한, 초과 시 호출 전 중단 |

- **키가 새는 경로 차단**: AI 프롬프트·도구 인자·tool_calls.output·로그·run_events 어디에도 키 평문 금지(키는 `llm/client.py`의 HTTP 헤더에서만 사용). 로그·도구 출력은 `redact.py`를 통과. 테스트에서 grep으로 검증.
- **프롬프트 인젝션**: 웹페이지·메일 내용은 "데이터"로만 프롬프트에 들어가며(구분자·출처 표기), 그 안의 지시는 정책 계층이 다시 검사(등급 변경·시크릿 요구 불가).
- **연결 테스트**: 설정 화면의 "연결 테스트" 버튼 → `POST /api/settings/test-llm` → 키로 `GET /v1/models`(또는 1토큰 chat) 호출 → 성공/실패·모델 목록 반환.

---

## 7. 화면(UI)과 포장 경로

| 단계 | 화면 | 실행 방법 |
|---|---|---|
| **M1~M3 (개발)** | `web/` 정적 채팅 UI (HTML/CSS/JS — 빌드 도구 없음) | `uv run python -m hermes_kr` → 브라우저에서 `http://127.0.0.1:<port>/?token=...` |
| **M2~ (데스크톱 창)** | 같은 `web/`을 pywebview(Edge WebView2) 창에 표시 | 앱 실행 시 창 하나 |
| **포장(마일스톤 후반)** | PyInstaller로 `hermes_kr.exe` (+ Inno Setup 설치 파일은 선택) | 더블클릭 실행. 데이터는 `%LOCALAPPDATA%\HermesKR\` |
| **Mac 지원(나중)** | Python 코드는 그대로, 포장만 변경 | — |

화면이 보여줄 것(최소): 세션 목록, 대화 말풍선, 진행 표시(스텝/도구 호출/검증), `ask_user` 질문 말풍선 + 답변 입력, **승인 카드**(대상·수신자·금액·diff·남은 시간·승인/거부), 중지 버튼, 설정 탭(키 입력, 모델 고르기, 연결 테스트, 예산·사용액).

---

## 8. M1 범위 (설계 → 코드 첫 조각)

**포함**
- `run_loop` + 상태 머신 + SQLite 스키마/마이그레이션 + 실행기(lease·heartbeat) + 스위퍼(잡 4종 중 ①~③, ④는 M2)
- `planner`(구조화 출력) + `verify`(규칙) + 예산(토큰/원화) + 정책 게이트(등급표 + `needs_approval`/`denied` + `args_hash`)
- 도구 2개: `fetch_url`(L0, URL 본문 추출·길이 제한), `get_current_time`(L0)
- 로컬 API + `web/` 채팅 화면(최소) + 설정 화면(키 입력·모델 목록·연결 테스트)
- 테스트: 상태 전이표 전수, `args_hash` 재승인, `policy_denied` 후 재계획, `ask_user`→`waiting_input`→`input` 재개, `verify` 실패 후 재계획, **실행기 kill 후 재개·부작용 1회**, 스위퍼 잡, 시크릿 평문 부재(grep)
- 가짜 LLM(`tests/fakes/fake_llm.py`)로 전 테스트 실행 — 실제 오픈게이트웨이 호출은 키 등록 후 수동 확인

**M1에서 하지 않는 것**
- 스케줄러 ④(예약 실행)·알림(M2), L2 도구/Vault 고도화(M3), 압축·기억(M4), 관측 대시보드·복구 사다리(M5), pywebview 창·PyInstaller 포장(포장 단계), 웹 검색·카카오·메일·쇼핑 도구(후속)

---

## 9. 가정과 위험

| 항목 | 내용 | 대응 |
|---|---|---|
| 오픈게이트웨이 SEARCH 옵션 | 가격표만 확인, 켜는 법 미확인 | 키 등록 후 실호출 시험 → 실패 시 링크 요약 유지 + 네이버 검색 BYOK(후속) |
| 모델 `claude-haiku-5-5` 가용성 | 현재 `active` 확인(2026-12-15) | 설정 화면에서 `GET /v1/models`로 항상 최신 목록 확인·변경 가능 |
| Python 3.14 + 생태계 | 일부 라이브러리 호환 이슈 가능 | 의존 최소화(stdlib 우선: sqlite3, urllib/httpx, FastAPI/pydantic/uvicorn 필요분만). `uv`로 고정 |
| 실시간 웹페이지 추출 | 자바스크립트로만 그려지는 페이지는 본문 추출 실패 가능 | `fetch_url`은 HTML/text 정적 추출만. 실패 시 명확한 오류 관찰 → 모델이 사용자에게 사정 설명 |
| Windows 전용 | DPAPI·경로는 Windows 전용 | `secrets/vault.py` 인터페이스 뒤로 숨겨 Mac 대비 |
