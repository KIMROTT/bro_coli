# 05. 상태 머신 · 전이표 · 스위퍼 · 정책표 · 도구 계약 — Hermes KR

> v2.1 1.2 / 1.1 / 1.1.1 / 1.1.2 / 2.2 / 2.4 / 3.1 의 PC 앱 적용판. 규칙이 바뀌면 이 문서를 먼저 고친다.

---

## 1. 상태

```
created ──▶ queued ──▶ running ──▶ completed | failed | canceled | expired
                         │  ▲            (종료 상태 — 불변)
                         │  └── queued   (재개 요청: 승인·입력·인계 복귀 / lease 만료)
                         ├──▶ waiting_input      (planner: ask_user)
                         ├──▶ waiting_approval   (policy: needs_approval = L2)
                         └──▶ handover           (인계: 로그인·2FA·캡차·결제 확인 등)
```

- `queued`(실행 대기)와 `running`(실행기가 lease를 잡고 실행 중)을 반드시 구분한다.
- `waiting_input`은 **`ask_user`로만** 들어간다. `waiting_approval`은 **`needs_approval`로만** 들어간다.
- `denied`(정책상 영구 금지)는 상태가 아니라 관찰(`policy_denied`)이다 — run을 멈추지 않는다.

## 2. 전이표 (코드 상수 `orchestrator/states.py`와 1:1)

| # | from → to | 트리거 / 조건 | 누가 | 비고 |
|---|---|---|---|---|
| 1 | `created` → `queued` | `POST /api/runs` 또는 `POST /api/sessions/{id}/messages` 접수 | API | `queued_at=now` |
| 2 | `queued` → `running` | 실행기가 lease 획득: `worker_id`, `lease_expires_at=now+lease_s` | runner | `version+1` |
| 3 | `queued` → `canceled` | `POST /runs/{id}/cancel` | API | reason `user_canceled` |
| 4 | `queued` → `expired` | `deadline_at < now` | 스위퍼 ③ | reason `deadline_exceeded` |
| 5 | `running` → `waiting_approval` | `policy.check == needs_approval` → `pause(...)`: `pending_tool_call_id`, `tool_calls.status='waiting_approval'`, `approvals` 행 생성 | loop | `worker_id=NULL, lease=NULL` |
| 6 | `running` → `waiting_input` | `plan.action == "ask_user"` → `pause(...)`: `pending_question=plan.question` | loop | `worker_id=NULL, lease=NULL` |
| 7 | `running` → `handover` | 인계 트리거(로그인/2FA/캡차/결제 확인) | loop | `worker_id=NULL, lease=NULL` |
| 8 | `running` → `queued` | lease 만료(heartbeat 끊김·앱 강제 종료 후 재기동) | 스위퍼 ① | `attempt+1`, `worker_id=NULL`, 각주: attempt 상한 초과 시 → `failed`(`attempts_exhausted`) |
| 9 | `running` → `completed` / `failed` / `canceled` / `expired` | `finish(run, status, reason)` (정상 응답 / 오류 / 취소 경계 통과 / deadline) | loop / API / 스위퍼③ | `final_text`, `finish_reason` 기록 |
| 10 | `waiting_*` / `handover` → `queued` | 승인 결정(`approval`)·사용자 입력(`input`)·인계 복귀(`handover`) 수신 | API | **`resume_kind` 기록**, `worker_id=NULL`, `queued_at=now` |
| 11 | `waiting_approval` → `canceled` | 최신 승인 `expires_at < now` (또는 사용자가 거부: decision=denied) | 스위퍼 ② / API | reason `approval_expired` / `approval_denied` |
| 12 | `waiting_input` / `waiting_approval` / `handover` → `expired` | `deadline_at < now` | 스위퍼 ③ | reason `deadline_exceeded` |
| 13 | `running` → `canceled` | `cancel_requested=1`을 루프가 도구 경계에서 확인 | loop | reason `user_canceled` |
| 14 | 위 표에 없는 전이 | — | — | `InvalidTransition` 예외 (테스트에서 전수 확인) |

- 전이는 항상 `run_events(event_type='status', data={from,to,reason})`에 append-only로 기록.
- 종료 상태(`completed/failed/canceled/expired`)는 불변 — 어떤 전이도 거부.
- 모든 UPDATE는 `WHERE id=? AND version=?` + `version=version+1` (낙관적 잠금).

### 2.1 `pause()` 가 저장하는 것
현재 `step_no`(스텝 커밋), `tool_call`(=`runs.pending_tool_call_id`, waiting_approval일 때), 질문 원문(=`runs.pending_question`, waiting_input일 때), 이미 받은 결과 요약, `approvals` 행(nonce·expires_at·request_payload). `pause()`도 현재 스텝 버퍼를 커밋한다.

### 2.2 `resume_kind` 재개 규칙 (고정)
- `runs.resume_kind`(`NULL|approval|input|handover`)는 전이 10에서 기록. 실행기가 `running` 진입 시 읽어 `run_loop(run, resume=run.resume_kind)`로 넘기고 `NULL`로 지운다.
- **`approval`**: `planner` 호출 금지. `pending_tool_call_id`로 저장된 `tool_call` 로드 → 최신 승인 1건(`(tool_call_id, created_at DESC)`) → `decision=='approved'`·`expires_at>now`·`args_hash==tool_calls.args_hash` 확인 → `idempotency_key` 확인(이미 `succeeded`면 저장 출력 재사용) → `reconcile` 훅(외부 상태 재확인) → `execute` → `verify` → `persist_step` → 다음 반복은 신규 계획.
  - decision이 `denied`/`expired`이거나 만료 → `finish(canceled, "approval_not_granted")`.
  - `args_hash` 불일치 → `pause(waiting_approval, call)` 로 **재승인** 요청(새 nonce).
- **`input`**: 새 관찰(`user_input`, 답변) 기록 → `planner.next()`부터 계속. `pending_question` 폐기.
- **`handover`**: 외부 상태 재확인(reconcile) 결과를 새 관찰(`handover_resumed`)로 기록 → `planner.next()`부터. **새 run 금지**.

### 2.3 루프 규칙 (v2.1 1.1 그대로)
- `run_loop(run, resume=None)`:
  1. `run.step_no >= run.max_steps` → `finish(failed, "max_steps_exceeded")`
  2. `budget.exceeded(run)` → `finish(failed, "budget_exhausted")`
  3. `resume == "approval"` → §2.2 (planner 미호출)
  4. 아니면 `plan = planner.next(run)`: `INVALID` → `failed("planner_output_invalid")` / `ask_user` → pause(waiting_input) / `respond` → `finish(completed, plan.text)`
  5. `call = registry.bind(plan.tool, plan.args)`; `INVALID` → `observe("tool_bind_error")` 후 continue
  6. `decision = policy.check(run, call)`: `needs_approval` → pause(waiting_approval) / `denied` → `observe("policy_denied")` 후 continue / `allow` → 아래
  7. `result = executor.execute(call)` (타임아웃·재시도·서킷브레이커·`reconcile`·redact 포함)
  8. `verdict = verify(run, call, result)` → `observe(ok | verification_failed)` → `persist_step(...)` (여기서만 `step_no += 1`)
- `step_no`는 **루프 1회당 정확히 1** 증가, 증가는 `persist_step`(=`run_steps` INSERT) 한 곳에서만. `observe()`는 스텝 버퍼에 추가만 한다.
- 같은 도구·같은 `args_hash`로 `verification_failed` 2회 연속 → 재시도 금지(관찰에 "다른 접근 필요") → 그래도 미해결이면 `handover` 또는 `failed("verification_failed")`.
- `policy_denied`가 같은 도구에 한 run 3회 초과 → `handover`.

---

## 3. 스위퍼 (시간 기반 잡 4종)

앱 내 asyncio 태스크. **시작 시 1회 + 30초마다**. 각 잡은 `BEGIN IMMEDIATE` 트랜잭션 안에서 조건부 UPDATE로 처리(프로세스 1개라 `SKIP LOCKED` 불필요; 앱 단일 인스턴스는 포트/락 파일로 보장). 처리 결과는 `run_events`에 남긴다.

| # | 조건 | 처리 | 사유 코드 | 단계 |
|---|---|---|---|---|
| ① | `status='running' AND lease_expires_at < now` | `running → queued`, `attempt += 1`, `worker_id=NULL`, `lease_expires_at=NULL`; `attempt > 3`이면 대신 `failed("attempts_exhausted")` | `lease_expired` | M1 |
| ② | `status='waiting_approval'` AND 최신 승인 `decision IS NULL AND expires_at < now` | 승인 `decision='expired'`, run `waiting_approval → canceled` | `approval_expired` | M1 |
| ③ | `status IN ('queued','running','waiting_input','waiting_approval','handover') AND deadline_at IS NOT NULL AND deadline_at < now` | run → `expired` | `deadline_exceeded` | M1 |
| ④ | `schedules.enabled=1 AND next_at <= now AND (expires_at IS NULL OR expires_at > now)` | 새 run 생성(`queued`, goal=payload.goal), `last_run_at=now`, `next_at` 재계산(없으면 `enabled=0`) | `schedule_due` | M2 |

- ②는 "기본값은 거부" 원칙(응답 없음·TTL 만료 → 실행 안 함)의 구현이다.
- ①의 원래 워커가 살아 있으면 자신의 lease 상실을 감지(`version`·`worker_id` 비교)하고 즉시 중단한다.
- 각 잡 배치 상한 100건. 테스트는 시각을 주입(fake clock)해 검증한다.
- ③은 `deadline_at`이 있는 run에만 해당. `expired`는 종료 상태라 불변.

---

## 4. `planner` · `verify` 계약 요약 (v2.1 1.1.1 / 1.1.2)

### 4.1 `planner.next(run)` — 유일한 LLM 계층
- **출력(JSON Schema 강제)**:
```json
{ "action": "tool_call | respond | ask_user",
  "tool": "string (action=tool_call일 때 필수, 레지스트리 이름)",
  "args": "object (해당 도구 input_schema 만족)",
  "text": "string (action=respond일 때 필수)",
  "question": "string (action=ask_user일 때 필수)",
  "reason": "string (1문장, 감사·트레이스용, 사용자 비노출)" }
```
- 파싱·스키마 실패: 오류를 붙여 **1회 재시도**, 2회 연속 실패 → `failed("planner_output_invalid")`. `args`가 도구 스키마 위반 → 재시도 없이 `tool_bind_error` 관찰 후 continue.
- `ask_user`: 정보가 없어 진행 불가할 때만. `runs.pending_question` 저장, `waiting_input` 정지. 답변은 `POST /input` → observation → `resume_kind="input"`.
- **컨텍스트 조립 순서(고정)**: ① 시스템 프롬프트(불변, 버전 해시 기록) → ② 장기 기억(검색된 것만, 출처 표기) → ③ 회기 요약 → ④ 작업 기억(최근 N턴 원문) → ⑤ 이번 run의 관찰·계획 이력(오래된 것은 요약 치환).
- **모델 폴백**: 1순위 타임아웃/5xx/429 → 2순위(`llm.fallback_model`, 설정 시). 429는 `Retry-After` 준수. 폴백 사용 사실을 `run_events`에 기록. 둘 다 실패 → `failed("planner_unavailable")`.
- **토큰·비용**: 호출 직전 예상 입력 토큰으로 상한 확인(초과 예상이면 호출 없이 `budget_exhausted`), 호출 직후 확정 usage로 `runs.token_used`·`runs.cost_usd`·`llm_usage` 커밋(실패·재시도·폴백·verify LLM 판정 모두 차감).
- **결정성**: temperature 0~0.3. 프롬프트 버전 해시·모델 ID를 `run_events`·`run_steps.payload`에 기록.

### 4.2 `verify(run, call, result)` — 2단계
1. **결정적 규칙 우선**: 도구 `verify_rules`(output_schema 검증, 필수 필드, 목표 조건 비교). 규칙으로 판정되면 LLM 호출 안 함.
2. **LLM 판정(보조)**: 규칙 불가 목표(요약 품질 등)만. 별도 프롬프트로 `{"ok": bool, "reason": str, "fix_hint": str}` JSON. **판정 호출 자체가 실패(타임아웃·파싱 오류)하면 1회 재시도 후 `verification_failed`** (판정 불가를 통과로 취급하지 않는다).
3. 실패 시: `verification_failed` 관찰(`reason`+`fix_hint`) + step 소모 후 루프 계속 → planner가 재계획/1회 재시도. 같은 도구·같은 `args_hash` 2회 연속 실패 → 재시도 금지.
4. verify는 부작용을 되돌리지 않는다. 되돌리기(취소·환불·삭제)는 L2 승인을 받는 새 도구 호출.

---

## 5. 도구 계약과 M1 도구

### 5.1 도구 계약 필드 (모든 도구가 선언)
| 필드 | 설명 |
|---|---|
| `name`, `description` | 모델이 선택에 쓰는 유일한 정보. 부작용·제약 명시 |
| `input_schema` | JSON Schema. 실행 전 검증, 실패 시 모델에 오류 반환 |
| `output_schema` | 고정 필드(자유 텍스트 남발 금지) |
| `verify_rules` | 결정적 판정 규칙. 없으면 `null` + LLM 판정 허용 표시 |
| `side_effect` | `read` / `write_reversible` / `irreversible_external` |
| `requires_approval` | 정책 테이블에서 파생(도구 자체 선언을 신뢰하지 않음) |
| `reconcile` | `write` 계열 필수: 재개 전 외부 상태 확인 훅. `read` 도구는 `null` |
| `credential_ref` | Vault 참조 ID(평문 아님). 시크릿 불필요 시 `null` |
| `timeout_s`, `retry_policy`, `idempotent` | 실행기 설정 |
| `error_taxonomy` | `transient` / `auth` / `permanent` / `policy` |

### 5.2 M1 도구 2개
| 도구 | 등급 | 입력 | 출력 | verify_rules | 비고 |
|---|---|---|---|---|---|
| `get_current_time` | L0 | `{ "tz"?: "Asia/Seoul" }` | `{ "iso": "...", "date": "YYYY-MM-DD", "weekday_ko": "화요일" }` | `iso`가 비지 않음 | 현재 시각. 외부 호출 없음 |
| `fetch_url` | L0 | `{ "url": "https://..." }` | `{ "source_url", "final_url", "title", "text", "chars", "truncated", "content_type" }` | `text` 길이 ≥ 1(빈 본문 → 실패 관찰) | 정적 HTML/텍스트만. 타임아웃 15초, 최대 20,000자(초과 시 `truncated=true`), 리다이렉트 3회, **http/https만**, 사설 IP·localhost 차단(SSRF), 크기 상한 2MB |

- `fetch_url`의 `retry_policy`: GET·멱등 → transient 2회 재시도(백오프+jitter). 429는 `Retry-After` 준수. 401/403/404 → `permanent`(재시도 금지).
- 두 도구 모두 `credential_ref=null`. (후속 `web_search`: 게이트웨이 SEARCH 또는 네이버 키 — `credential_ref="naver_search"`)

---

## 6. 정책 테이블 — `policy/permissions.yaml` (초안)

```yaml
version: 1
default_level: L2            # 표에 없는 도구는 승인 필요(안전한 기본값)
levels:
  L0: { requires_approval: false }
  L1: { requires_approval: false, notify_after: true }
  L2: { requires_approval: true }

tools:
  # ── M1
  fetch_url:           { level: L0, side_effect: read }
  get_current_time:    { level: L0, side_effect: read }
  # ── 후속
  web_search:          { level: L0, side_effect: read }
  save_memo:           { level: L1, side_effect: write_reversible }
  add_calendar_event:  { level: L1, side_effect: write_reversible }
  purchase_prepare:    { level: L1, side_effect: write_reversible }   # 주문서 작성까지. 결제는 사용자가 직접
  send_kakao_message:  { level: L2, side_effect: irreversible_external }
  send_email:          { level: L2, side_effect: irreversible_external }
  confirm_reservation: { level: L2, side_effect: irreversible_external }
  delete_data:         { level: L2, side_effect: irreversible_external }
  purchase_confirm:    { level: L2, side_effect: irreversible_external }  # + 사용자 직접 결제 원칙

denied:                      # 정책상 영구 금지 — 승인으로도 실행 불가 (policy_denied 관찰)
  - change_account_password
  - wire_transfer
```

### 판정 규칙 (`policy/gate.py`)
1. 도구가 `denied` 목록 → `denied` (영구 금지). 모델에 `policy_denied` 관찰 반환, run 계속. 같은 도구 3회 초과 → `handover`.
2. 등급 L0/L1 → `allow`. L1은 실행 후 `notifications`(in_app) 1건.
3. 등급 L2 → `needs_approval` → `pause(waiting_approval)`. **L2에 `policy_denied`를 반환하지 않는다.**
4. 표에 없는 도구 → `default_level`(L2) 적용.
5. 파라미터에 따라 등급이 달라지면(예: 금액 한도) 정책 함수로 계산하고 계산 결과를 `run_events`(감사)에 기록. **모델의 말로 등급을 낮출 수 없다.**
6. `args_hash` = 정규화 JSON(키 정렬, 숫자/공백 정규화, 유니코드 NFC)의 SHA-256. `tool_calls.args_hash`와 `approvals.args_hash`를 비교.
7. 재승인: 승인 후 인자가 달라졌으면(`args_hash` 불일치) 실행하지 않고 새 승인 요청. 같은 도구를 인자만 바꿔 반복 호출하는 우회 패턴은 `run_events`에서 탐지해 차단(같은 run에서 동일 도구 승인 요청 5회 초과 → handover).
8. 승인 TTL 기본 900초(`approval.ttl_s`). 만료·무응답 → 실행 안 함(스위퍼 ②).

---

## 7. 예산 규칙 (월 1만 원)

| 항목 | 기본값 | 설명 |
|---|---|---|
| 월 상한 | 10,000원 | `budget.monthly_krw` |
| 일 상한 | 1,000원 | `budget.daily_krw` — 자동으로 걸리는 하루 상한 |
| run당 토큰 상한 | 60,000 | `budget.max_tokens_per_run` |
| run당 스텝 상한 | 12 | `runs.max_steps` |
| 환율 | 1,400원/USD | `budget.exchange_rate_krw_per_usd` (수동) |
| 비용 계산 | `usd = prompt_tokens×pricing.prompt + completion_tokens×pricing.completion`, `krw = usd×환율` | `/v1/models` pricing(USD/token) 사용 |

- **호출 직전 검사**: 예상 입력 토큰(프롬프트 토큰 근사: 문자수/3 + 고정 여유)으로 ① run 토큰 상한 ② 오늘 합계 ③ 이번 달 합계를 확인. 초과 예상이면 **호출하지 않고** `finish(failed, "budget_exhausted")` (planner 단계) 또는 verify 실패 처리.
- **호출 직후**: 확정 usage로 `runs.token_used`·`cost_usd`·`llm_usage` 커밋. 표시용 금액은 소수 1자리 원.
- 사용량 화면: `GET /api/usage` (오늘/이번 달/남은 한도).

---

## 8. 오류 분류와 대응 (v2.1 5.1)

| 분류 | 예 | 대응 |
|---|---|---|
| `transient` | 5xx, 타임아웃, 연결 끊김 | 지수 백오프+jitter, 최대 3회(도구별 `retry_policy`), 실패 시 대체 경로 |
| `rate_limit` | 429, 쿼터 | `Retry-After` 준수, 호스트별 토큰 버킷, 작업 지연 재예약 |
| `auth` | 401/403, 키 만료 | 자동 우회 금지 → 사용자에게 "설정에서 키/연결 확인" 안내(`planner`면 `failed("llm_auth")`, 도구면 인계) |
| `human_required` | 캡차·2FA·결제 확인 | 즉시 `handover`, 현재 상태 보존 |
| `permanent` | 404, 구조 변경, 정책 위반 | 재시도 금지, 원인 보고, 대안 제시 |
| `policy` | 정책상 영구 금지(`denied`) | 실행 차단 + `policy_denied` 관찰. L2 `needs_approval`은 오류가 아니라 승인 대기 경로 |

- 서킷 브레이커(호스트·도구 단위 `closed→open→half_open`), 재시도는 멱등 도구만, `write` 계열은 재시도 전 `reconcile`.
- LLM 호출 실패도 같은 표: 5xx/429 → 폴백 모델, 반복 실패 → `failed("planner_unavailable")`.

---

## 9. M1 완료 기준(테스트와 1:1)

- [ ] 사용자 요청 → 도구 2회 이상 호출 → 최종 한국어 응답 (`tests/integration/test_api_flow.py`)
- [ ] `waiting_*` 후 앱 재시작/재접속 → 같은 지점에서 재개 (`test_resume_after_kill.py`, `test_loop.py`)
- [ ] 실행기 강제 종료 후 재기동 → 부작용이 **한 번만** (idempotency_key + 성공 출력 재사용)
- [ ] `denied`는 run을 멈추지 않음: `policy_denied` 관찰 후 다음 계획 실행
- [ ] L2 도구는 항상 `needs_approval` → `waiting_approval`로 가고 승인 없이 실행되지 않음
- [ ] 승인 재개 시 `planner` 미호출(가짜 LLM 호출 카운트 0), `args_hash` 불일치면 재승인
- [ ] `ask_user` → `waiting_input` → `POST /input` → 관찰 기록 후 planner부터 재개
- [ ] `verify` 실패(LLM 판정 실패 포함) → `verification_failed` 관찰 + step 소모 후 재계획(무한 반복 없음)
- [ ] `step_no`는 루프 1회당 정확히 1 증가(`persist_step`에서만)
- [ ] 상태 전이 단위 테스트(표 1~13의 허용 + 비허용 전부)
- [ ] 스위퍼 ①②③ 단위 테스트(fake clock)
- [ ] 예산 초과 시 호출 없이 `budget_exhausted` 종료, `llm_usage` 합계 정확
- [ ] API 키 평문이 DB·로그·`run_events`·`tool_calls.output` 어디에도 없음(grep 테스트)
- [ ] `fetch_url` SSRF 차단(localhost·사설 IP 거부), 20,000자 제한
