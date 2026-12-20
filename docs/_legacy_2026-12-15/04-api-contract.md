# 04. API 계약 — 로컬 API (Hermes KR)

> 화면(web/)과 앱 내부(FastAPI) 사이의 계약. **127.0.0.1 에서만** 듣고, 모든 `/api/*` 요청은 실행마다 새로 만든 **토큰**이 필요하다.
> FastAPI가 `/openapi.json`·`/docs`를 자동 생성하므로 **기계용 계약은 코드(pydantic)**, 이 문서는 **행동 계약**(에러 코드, 상태 조건, SSE, 멱등)을 정의한다.

---

## 1. 공통 규칙

| 항목 | 값 |
|---|---|
| Base URL | `http://127.0.0.1:{port}` (기본 포트 8765, 사용 중이면 빈 포트 자동 선택) |
| 인증 | `Authorization: Bearer <launch_token>` — 앱 시작 시 무작위 생성, 같은 PC의 다른 프로그램이 API를 못 부르게 함. `GET /events`(EventSource)와 화면 로딩은 예외적으로 `?token=<launch_token>` 허용 |
| 형식 | 요청/응답 `application/json; charset=utf-8` (SSE는 `text/event-stream`) |
| ID | UUIDv4 문자열 |
| 시각 | ISO-8601 UTC `2026-12-15T00:41:00.000Z` |
| 에러 본문 | `{"error": {"code": "invalid_state", "message": "사람이 읽을 한국어 설명"}}` |
| 공통 에러 코드 | `unauthorized`(401), `not_found`(404), `invalid_state`(409), `validation_error`(422), `approval_expired`(410), `budget_exhausted`(402), `llm_unavailable`(503), `internal`(500) |

**HTTP 상태 코드** — 생성 접수는 `202 Accepted`(실행은 백그라운드), 조회 `200`, 생성 `201`, 삭제 `204`, 상태 충돌 `409`.

---

## 2. 엔드포인트 목록

| 메서드 | 경로 | 단계 | 역할 |
|---|---|---|---|
| `GET` | `/health` | M1 | 살아있음 확인 `{ok, version}` (인증 불필요) |
| `GET` | `/api/settings` | M1 | 설정 조회(키는 `has_api_key`만) |
| `PUT` | `/api/settings` | M1 | 설정 변경(키는 쓰기 전용) |
| `POST` | `/api/settings/test-llm` | M1 | 연결 테스트(키·주소·모델 확인) |
| `GET` | `/api/models` | M1 | 게이트웨이 모델 목록(공개 `/v1/models` 프록시, 캐시) |
| `GET` | `/api/usage` | M1 | 오늘/이번 달 사용액·남은 한도 |
| `GET` | `/api/sessions` | M1 | 세션 목록 |
| `POST` | `/api/sessions` | M1 | 새 세션 |
| `GET` | `/api/sessions/{id}/messages` | M1 | 메시지 목록(원문) |
| `DELETE` | `/api/sessions/{id}` | M1 | 세션 삭제(메시지 CASCADE) |
| `POST` | `/api/sessions/{id}/messages` | M1 | 사용자 메시지 추가 + **run 생성(202)** |
| `POST` | `/api/runs` | M1 | run 직접 생성(202) |
| `GET` | `/api/runs/{id}` | M1 | run 상태·최근 스텝·대기 승인 |
| `GET` | `/api/runs/{id}/events` | M1 | **SSE** 진행 구독(`after=<run_events.id>`) |
| `POST` | `/api/runs/{id}/input` | M1 | `waiting_input`에 답변 주입 → `queued` |
| `POST` | `/api/runs/{id}/cancel` | M1 | 취소 요청 |
| `GET` | `/api/runs/{id}/approvals` | M1 | 승인 요청 목록(카드 표시용) |
| `POST` | `/api/runs/{id}/approvals` | M1 | 승인/거부 결정 |
| `GET` / `POST` | `/api/schedules` | M2 | 예약 조회·생성 |
| `DELETE` | `/api/schedules/{id}` | M2 | 예약 비활성화 |
| `GET` | `/api/notifications` | M2 | 알림 이력 |
| `POST` | `/api/notifications/{id}/read` | M2 | 알림 읽음 |

---

## 3. 설정·모델

### `GET /api/settings` → 200
```json
{
  "llm": { "base_url": "https://apis.opengateway.ai/v1", "model": "anthropic/claude-haiku-5-5",
           "fallback_model": null, "temperature": 0.2, "has_api_key": true },
  "budget": { "monthly_krw": 10000, "daily_krw": 1000, "exchange_rate_krw_per_usd": 1400,
              "month_spent_krw": 2310.5, "today_spent_krw": 180.2 },
  "approval": { "ttl_s": 900 }
}
```

### `PUT /api/settings` — body(부분 수정 가능)
```json
{ "llm": { "model": "openai/gpt-5-mini", "api_key": "<여기에만 키를 넣는다. 응답에 절대 다시 나오지 않음>" },
  "budget": { "monthly_krw": 10000, "daily_krw": 1000 } }
```
- `api_key`는 쓰기 전용: 저장 시 DPAPI로 암호화(`vault.dat`), 이후 어떤 응답·로그에도 평문 없음. `null`로 지우기 가능.
- 잘못된 키 형식/공백만 있는 값 → `422 validation_error`. 모델 이름은 자유 문자열(목록은 `GET /api/models`).

### `POST /api/settings/test-llm` — body `{ "api_key"?: str, "base_url"?: str, "model"?: str }` → 200
```json
{ "ok": true, "model": "anthropic/claude-haiku-5-5", "models_available": 127, "latency_ms": 412, "error": null }
```
- body에 키가 없으면 저장된 키 사용. 실패 시 `ok:false` + `error.code`(`auth`/`transient`/`permanent`) + 한국어 메시지(HTTP는 200, 연결 테스트 결과를 본문으로).
- 실제 호출: `GET {base_url}/models` (Authorization 헤더) + 필요 시 1토큰 chat로 모델 가용성 확인. **테스트 호출 비용은 `llm_usage`(purpose=`test`)에 기록**.

### `GET /api/models` → 200
```json
{ "source": "https://apis.opengateway.ai/v1", "cached_at": "2026-12-15T00:50:00.000Z",
  "models": [ { "id": "anthropic/claude-haiku-5-5", "status": "active",
                "endpoints": ["chat_completions","messages","responses"], "context_window": 1000000,
                "pricing_usd_per_mtok": {"prompt": 0.10, "completion": 0.50} } ] }
```
- 캐시 24시간(수동 새로고침 `?refresh=1`). 네트워크 실패 시 마지막 캐시 반환 + `stale: true`.

### `GET /api/usage?period=today|month` → 200
```json
{ "period": "month", "krw": 2310.5, "usd": 1.65, "prompt_tokens": 310000, "completion_tokens": 42000,
  "limit_krw": 10000, "remaining_krw": 7689.5 }
```

---

## 4. 세션·메시지

### `POST /api/sessions` — body `{ "title"?: str }` → 201 `{ "id", "title", "created_at", "updated_at" }`

### `GET /api/sessions` → 200 `{ "sessions": [ {id, title, created_at, updated_at, last_message_preview} ] }` (최신순)

### `POST /api/sessions/{id}/messages` — body
```json
{ "content": "이 링크 요약해줘: https://example.com/news", "idempotency_key": "클라이언트가 만든 UUID(선택)" }
```
→ **202**
```json
{ "run_id": "8f14e...", "message_id": "b23c...", "status": "queued" }
```
- 처리: `messages(role=user)` 저장 → `runs` 생성(`created`→`queued`, `goal=content`, `session_id`) → 응답. 세션 `updated_at` 갱신.
- `idempotency_key`는 `messages.client_key`에 저장된다(부분 유니크 인덱스 `(session_id, client_key)`). 같은 세션에서 같은 키로 재전송하면 새 메시지·run을 만들지 않고 **이전 응답(run_id, message_id)을 그대로** 돌려준다(네트워크 재전송 대비).
- `content` 빈 문자열/공백만 → 422. 8,000자 초과 → 422(세션에선 자르지 않음).

### `GET /api/sessions/{id}/messages?limit=100` → 200 `{ "messages": [ {id, role, content, run_id, created_at} ] }` (시간 오름차순)

### `DELETE /api/sessions/{id}` → 204 (세션·메시지·요약 삭제. run은 `session_id=NULL`로 보존)

---

## 5. Runs

### `POST /api/runs` — body
```json
{ "session_id": "optional", "goal": "…", "deadline_at": "optional ISO",
  "budget": { "max_steps": 12, "max_tokens": 60000 } }
```
→ 202 `{ "run_id", "status": "queued" }`

### `GET /api/runs/{id}` → 200
```json
{ "id": "8f14e...", "session_id": "…", "status": "waiting_approval", "step_no": 2, "max_steps": 12,
  "attempt": 0, "token_used": 1830, "cost_krw": 12.4, "resume_kind": null,
  "pending_question": null, "finish_reason": null, "final_text": null,
  "active_approval": { "approval_id": "…", "tool_call_id": "…", "tool_name": "send_kakao_message",
                       "request_payload": {…}, "expires_at": "…", "nonce": "…", "created_at": "…" },
  "recent_steps": [ { "step_no": 1, "kind": "tool_call", "payload": {…}, "created_at": "…" } ],
  "created_at": "…", "updated_at": "…" }
```

### `GET /api/runs/{id}/events?after=0&token=…` → `text/event-stream`
```
id: 41
event: status
data: {"run_id":"8f14e...","event_type":"status","data":{"from":"queued","to":"running","reason":"lease_acquired"},"created_at":"…"}

id: 42
event: step
data: {"run_id":"…","event_type":"step","data":{"step_no":1,"kind":"tool_call","tool_name":"fetch_url","ok":true},"created_at":"…"}

: ping
```
- `after`(또는 `Last-Event-ID`) 이후의 `run_events`를 순서대로 보낸다. 15초마다 `: ping` 하트비트.
- `event:` 값 = `event_type`: `status`, `step`, `observation`, `question`, `approval_requested`, `approval_decided`, `completed`, `error`.
- run이 종료 상태에 도달해 `completed`/`error` 이벤트를 보내면 서버가 스트림을 닫는다. 화면은 재접속 시 `after=마지막 id`로 이어 받는다.
- `approval_requested` data 예: `{ "approval_id","tool_call_id","tool_name","request_payload","expires_at","nonce" }` — 화면은 이걸로 승인 카드를 띄운다.

### `POST /api/runs/{id}/input` — body `{ "answer": "…", "idempotency_key": "UUID" }` → 202
```json
{ "run_id": "…", "status": "queued", "run_event_id": 55 }
```
- 조건: run이 `waiting_input`일 때만(아니면 409 `invalid_state`). 처리: 답변을 `observation`(user_input)으로 기록, `pending_question=NULL`, `waiting_input → queued` (`resume_kind="input"`), `run_events(question_answered)`.
- 같은 `idempotency_key` 재전송 → 같은 응답(멱등). `run_events.data`에 `client_key` 저장해 판별.
- (곧바로 `running`으로 가지 않는다 — 실행기가 lease를 잡는다.)

### `POST /api/runs/{id}/cancel` — body `{ "idempotency_key"?: "UUID" }` → 202
```json
{ "run_id": "…", "status": "canceled", "cancel_requested": false }
```
- `created/queued/waiting_input/waiting_approval/handover` → 즉시 `canceled`(`user_canceled`), 대기 중 승인은 `denied`로 마감.
- `running` → `cancel_requested=1`만 세우고 `202 {status:"running", cancel_requested:true}`. 루프가 **도구 경계**(실행 직전·직후)에서 확인하고 `running → canceled`(`user_canceled`). 이미 나간 부작용은 되돌리지 않고 결과에 명시.
- 이미 종료 상태 → 409 `invalid_state`(단 `canceled` 재요청은 200 멱등).

### `GET /api/runs/{id}/approvals` → 200
```json
{ "approvals": [ { "approval_id", "tool_call_id", "tool_name", "args_hash", "request_payload",
                   "decision": "pending|approved|denied|expired", "expires_at", "nonce", "created_at" } ] }
```
(`decision`은 DB NULL을 API에서 `"pending"`으로 표현)

### `POST /api/runs/{id}/approvals` — body `{ "approval_id": "…", "nonce": "…", "decision": "approved" | "denied" }` → 200
```json
{ "run_id": "…", "approval_id": "…", "decision": "approved", "run_status": "queued" }
```
규칙(v2.1 1.4.1):
1. `approval_id`가 이 run의 것이 아니거나, `decision`이 이미 `approved`/`denied`와 다른 값이면 409. 같은 값 재전송은 **멱등**(같은 응답).
2. `nonce` 불일치 → 403 `forbidden`(코드 `invalid_nonce`).
3. `expires_at < now()` → `decision='expired'`로 마감, 410 `approval_expired`. (스위퍼가 먼저 마감했으면 "이미 만료"로 410 또는 멱등 응답.)
4. run이 `waiting_approval`이 아니면 409 `invalid_state`.
5. 성공 시: `approvals.decision`·`decided_by='local_user'`·`decided_at` 기록, 최신 승인이 아니면(그 사이 새 승인 요청이 생겼으면) 409.
6. 결과 처리:
   - `approved` → run `waiting_approval → queued` (`resume_kind="approval"`). 실행기가 이어서 저장된 `tool_call`을 실행한다.
   - `denied` → run `waiting_approval → canceled` (`finish_reason="approval_denied"`) 즉시 마감. 실행기는 관여하지 않는다.
   - (v2.1 1.1 의사코드의 "승인 재개 후 `finish(canceled, "approval_not_granted")`"와 결과는 같고, 거부 시 불필요한 큐잉·실행기 점유를 없앤 형태다. 전이표 05의 #11.)
7. `run_events(approval_decided)` 기록.

---

## 6. 스케줄·알림 (M2 — 계약만 미리 고정)

| 메서드 | 경로 | 요청 | 응답 |
|---|---|---|---|
| `GET` | `/api/schedules` | — | `{schedules:[{id,kind,cron_expr,run_at,tz,goal,next_at,last_run_at,enabled,expires_at}]}` |
| `POST` | `/api/schedules` | `{kind:"cron"|"once"|"watch", cron_expr?, run_at?, tz?, goal, expires_at?, watch?:{target, condition, interval_s}}` | 201 `{id, next_at}`. `watch`에 `expires_at` 없으면 422 |
| `DELETE` | `/api/schedules/{id}` | — | 204 (`enabled=0`) |
| `GET` | `/api/notifications?limit=50` | — | `{notifications:[{id,run_id,channel,payload,status,created_at,sent_at}]}` |
| `POST` | `/api/notifications/{id}/read` | — | 200 `{id, status:"read"}` |

---

## 7. 화면(web/)이 지켜야 할 것

- 화면은 판단하지 않는다: 상태 표시·입력 전달·승인 카드 표시만.
- 승인 카드에는 `request_payload`의 **대상·수신자·금액·변경 전후 diff·만료까지 남은 시간**을 그대로 보여주고, 승인/거부 버튼을 **대화 입력창과 분리된 카드**로 둔다.
- SSE가 끊기면 1초→2→4→…(최대 15초) 백오프로 재접속하며 `after=마지막 이벤트 id`를 보낸다.
- `waiting_input`이면 질문 말풍선과 답변 입력칸(같은 입력창 재사용 가능)을 보여주고, 보낼 때 `POST /api/runs/{id}/input`.
- 설정 화면: 키 입력칸은 `type=password`, 저장 후에는 값 대신 "저장됨(••••)" 표시. "연결 테스트" 버튼 → `test-llm`.

---

## 8. M1에서 실제로 검증할 흐름 (통합 테스트 시나리오)

1. 설정 저장(가짜 base_url + 테스트 키) → `test-llm` 성공.
2. 세션 생성 → 메시지 "오늘 날짜와 이 링크 요약해줘: https://example.com" → 202 `run_id`.
3. SSE 구독: `status(queued→running)` → `step(1, get_current_time)` → `step(2, fetch_url)` → `step(3, respond)` → `completed`. 메시지 목록에 assistant 응답.
4. 도중 실행기 강제 종료 → 재기동 → 스위퍼 ① → `queued`(`attempt=1`) → 같은 run 이어서 완료, `tool_calls` 부작용 1회.
5. `ask_user` 시나리오: `question` 이벤트 → `POST /input` → 재개 → `completed`.
6. 승인 시나리오(가짜 L2 도구): `approval_requested` → 승인 전 실행 안 됨 → `POST /approvals` → `queued` → 완료. TTL 만료 → `canceled`(`approval_expired`).
