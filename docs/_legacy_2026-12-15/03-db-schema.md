# 03. DB 스키마 + 마이그레이션 — Hermes KR (SQLite)

> 마이그레이션 파일: `migrations/0001_init.sql` (실질 계약). 이 문서는 **왜 이렇게 생겼는지**를 초보자도 읽게 풀어 쓴 해설 + 테이블별 규칙.
> v2.1 1.3/2.3/4.3의 PostgreSQL 스키마를 SQLite로 옮긴 것. 차이점은 §1.

---

## 1. v2.1(Postgres) → SQLite 변환 규칙

| v2.1 (Postgres) | Hermes KR (SQLite) | 이유 |
|---|---|---|
| `uuid` 타입 | `TEXT` (UUIDv4 문자열) | SQLite에 uuid 타입 없음 |
| `jsonb` | `TEXT` + `CHECK(json_valid(col))` | JSON 함수는 SQLite 내장(JSON1) |
| `bigserial` | `INTEGER PRIMARY KEY AUTOINCREMENT` | SQLite 관용 |
| `timestamptz` | `TEXT` ISO-8601 UTC 고정폭(`2026-12-15T00:41:00.000Z`) | 문자열 비교 = 시간 비교 |
| `boolean` | `INTEGER CHECK (x IN (0,1))` | SQLite 관용 |
| `vector(1536)` (pgvector) | `BLOB`(float32) + `embedding_model`/`embedding_dim` | 검색은 파이썬 코사인(brute force), 소량 데이터에 충분 |
| `FOR UPDATE SKIP LOCKED` | 불필요 — 앱 프로세스 1개에서 `BEGIN IMMEDIATE` + 조건부 `UPDATE … WHERE status=…` | 쓰기 직렬화 |
| FTS (미정) | `FTS5` 가상 테이블 `memories_fts` + 트리거 동기화 | 키워드 검색 |
| 스키마 추가 칼럼 | `runs.cancel_requested`, `runs.final_text`, `runs.finish_reason`, `runs.max_steps`, `runs.cost_usd`, `approvals.created_at`, `llm_usage`, `messages`, `sessions`, `app_settings` | v2.1의 규칙(취소·종료 사유·상한·최신 승인 조회·원문 보존·예산)을 컬럼으로 뒷받침 |

---

## 2. 테이블 관계(텍스트)

```
sessions 1───N messages
   │ 1
   └──N runs 1───N run_steps (UNIQUE run_id, step_no)
            │ 1───N tool_calls (UNIQUE idempotency_key)
            │           │ 1
            │           └──N approvals   (최신 1건: ORDER BY created_at DESC LIMIT 1)
            │ 1───N run_events (AUTOINCREMENT id = SSE 커서)
            │ 1───N llm_usage (run_id는 ON DELETE SET NULL)
            └──▶ sessions
schedules 1───N watches 1───N watch_checks
notifications ──▶ runs (nullable)
memories / memories_fts / conversation_summaries   (세션과 간접 연결, M4)
app_settings (key/value JSON)
```

---

## 3. 테이블별 책임과 규칙

### 3.1 `sessions`, `messages` — 대화 원문
- `messages`는 **원문을 삭제하지 않는다**(v2.1 4.2 "요약은 대체가 아니라 인덱스"). 요약(M4)은 `conversation_summaries`에 쌓고 원문은 그대로 둔다.
- 사용자 메시지 1개 → run 1개. `messages.run_id`로 연결(assistant 응답 메시지는 run이 `completed`일 때 저장).
- `messages.client_key`는 `POST /api/sessions/{id}/messages`의 `idempotency_key` 저장용(부분 유니크 인덱스 `(session_id, client_key)` — 같은 키 재전송 시 새 run 없이 기존 응답 재사용).
- 세션 삭제(`DELETE /api/sessions/{id}`) → 메시지·요약 CASCADE, run은 `session_id=NULL`로 남음(감사 기록 보존). "대화 삭제" 요청 시 화면에서 확인 후 실행.
- `title`은 첫 사용자 메시지 앞 40자로 자동 설정(앱에서).

### 3.2 `runs` — run의 모든 상태(단일 진실)
| 컬럼 | 규칙 |
|---|---|
| `status` | 10개 값만. **종료 상태**(`completed/failed/canceled/expired`)는 불변 |
| `step_no` | 루프 1회전 = +1. **증가는 `run_steps` INSERT 시점(스텝 커밋)에서만** |
| `max_steps` | run 예산. 기본 12. `POST /runs`의 `budget.max_steps`로 지정 가능 |
| `token_used`, `cost_usd` | planner/verify 호출 직후 확정 usage로 누적(실패·재시도·폴백 포함) |
| `deadline_at` | 있으면 스위퍼 ③이 초과 시 `expired` |
| `queued_at` | `queued` 진입 때마다 갱신(대기 시간 지표) |
| `worker_id`, `lease_expires_at` | `running`일 때만 값. heartbeat(주기 `visibility_timeout/3` 이하)로 갱신. `queued`/대기 상태에서는 NULL |
| `attempt` | 스위퍼 ① 회수·재큐 시 +1. 상한(기본 3) 초과 → `failed`(`attempts_exhausted`) 또는 DLQ 격리(앱은 `failed`) |
| `pending_tool_call_id` | `waiting_approval`일 때 승인 대기 중인 `tool_calls.id`. 재개 시 그대로 로드 |
| `pending_question` | `waiting_input`일 때 `ask_user` 질문 원문. 재개(`/input`) 시 폐기 |
| `resume_kind` | `waiting_*`/`handover` → `queued` 전이 때 `approval`/`input`/`handover` 기록. 실행기가 `running` 진입 시 읽고 `NULL`로 지움 |
| `cancel_requested` | 실행 중 취소 요청 플래그. 루프가 도구 경계에서 확인 → `running → canceled`(`user_canceled`) |
| `final_text`, `finish_reason` | `finish(run, status, reason)`의 결과. `finish_reason` 예: `approval_not_granted`, `budget_exhausted`, `max_steps_exceeded`, `planner_output_invalid`, `planner_unavailable`, `verification_failed`, `user_canceled`, `approval_expired`, `deadline_exceeded` |
| `version` | 낙관적 잠금. 모든 전이 UPDATE는 `WHERE id=? AND version=?` + `version=version+1` |

**불변식(테스트로 검증)**
1. `status='running'`이면 `worker_id IS NOT NULL AND lease_expires_at IS NOT NULL`.
2. `status IN ('queued','waiting_input','waiting_approval','handover','completed','failed','canceled','expired')`이면 `worker_id IS NULL AND lease_expires_at IS NULL`.
3. `status='waiting_input'`이면 `pending_question IS NOT NULL`. `status='waiting_approval'`이면 `pending_tool_call_id IS NOT NULL`.
4. `status='queued'`이고 `resume_kind IS NULL`이면 신규/재큐(planner부터). `resume_kind='approval'`이면 `pending_tool_call_id IS NOT NULL`.

### 3.3 `run_steps` — 스텝당 정확히 1행 (재개 지점)
- `UNIQUE(run_id, step_no)` — 중복 스텝 번호 금지.
- `kind`: `plan`(계획), `tool_call`(도구 호출+결과+판정), `observation`(ask_user 질문·정책 거부·오류 등 도구 없는 관찰), `approval`(승인 결정 기록), `final`(종료).
- `payload`(JSON) 예:
  ```json
  {"plan": {"action":"tool_call","tool":"fetch_url","args":{"url":"https://..."},"reason":"..."},
   "call": {"id":"...","args_hash":"...","idempotency_key":"<run>:1:fetch_url"},
   "observation": {"ok":true,"type":"tool_result","output":{...},"verdict":{"ok":true,"reason":"..."}}}
  ```
- `step_no`가 증가하는 곳은 **여기뿐**(`db/repos/steps.py`의 `insert_step`). `observe()`는 메모리 버퍼에 모으고 `persist_step()`/`pause()`가 이 함수를 호출.

### 3.4 `tool_calls` — 도구 호출 1건 + 멱등 키
- `idempotency_key = "<run_id>:<step_no>:<tool_name>"`, `UNIQUE`.
- **선점 절차(재개·중복 방지의 핵심)**:
  1. `INSERT … ON CONFLICT(idempotency_key) DO NOTHING` → 새로 만들어졌으면 `pending`(또는 승인 필요 시 `waiting_approval`).
  2. 이미 있으면 그 행을 읽는다. `status='succeeded'` → **실행하지 않고 `output` 재사용**. `status IN ('pending','executing')`(이전 호출이 결과 저장 전에 죽음) → `reconcile` 훅(외부 상태 재확인) 후 실행 또는 저장된 결과 사용.
- `args_hash`는 `tool_calls`와 `approvals` **양쪽**에 저장. 정규화 = 키 정렬 + 숫자/공백 정규화 후 SHA-256(유니코드 NFC 고정).
- 상태: `pending → (waiting_approval →) executing → succeeded | failed | denied | canceled`.
- `output`·`error_class`는 저장 전 `redact.py`를 통과.
- `attempt`: 같은 호출의 재시도 횟수(실패 3회 상한 등).

### 3.5 `approvals` — 승인 게이트
- 행 생성 시점: `policy.check → needs_approval` → `pause(waiting_approval)`. `request_payload`에 **대상·수신자·금액·변경 전후 diff·요약·만료 시각**을 구조화해 담는다.
- `decision`: `NULL`(대기) / `approved` / `denied` / `expired`. `decided_by`는 로컬 앱에서 `"local_user"`.
- `nonce`: 1회용. `POST /api/runs/{id}/approvals`가 같은 nonce로 다시 오면 **멱등**(같은 응답, 새 행 없음).
- **최신 1건 조회**: `SELECT * FROM approvals WHERE tool_call_id=? ORDER BY created_at DESC LIMIT 1` (인덱스 `idx_approvals_lookup`).
- 기본값은 거부: TTL(`expires_at`, 기본 15분, 설정 가능) 지나면 스위퍼 ②가 `decision='expired'`, run `canceled`(`approval_expired`).
- 재승인: `approvals.args_hash != tool_calls.args_hash`면 실행하지 않고 새 승인 요청(pause). 이전 행은 이력으로 남는다.

### 3.6 `run_events` — append-only 타임라인(SSE)
- `event_type` 예: `status`(전이), `step`(스텝 커밋), `observation`, `question`, `approval_requested`, `approval_decided`, `completed`, `error`.
- `id`가 SSE `id:` 값. 화면은 마지막으로 받은 id를 `after=`로 보내 끊긴 곳부터 이어 받는다.
- **수정·삭제 금지**(앱 코드에 UPDATE/DELETE 없음).

### 3.7 `schedules`, `watches`, `watch_checks`, `notifications` (M2)
- `kind='cron'`: `cron_expr` + `tz` → `next_at` 사전 계산. `once`: `run_at`. `watch`: `expires_at` **필수**(CHECK).
- `payload` = `{"goal": "...", "session_id": null}` — 트리거 시 이 goal로 새 run 생성.
- `watches`: `condition`(결정적 평가식/파라미터), `last_state`, `consecutive_failures`. **상태 변화(edge)에서만** 트리거. 연속 실패 시 백오프 후 자동 중지(`enabled=0`) + 알림 1회.
- `watch_checks`: 매 폴링 결과(감사·디버그).
- `notifications`: 앱 내 알림 기록. `channel='in_app'`(M2), `'kakao'`(후속). `payload`에 딥링크(`{"run_id": "..."}`).

### 3.8 `memories`, `memories_fts`, `conversation_summaries` (M4)
- `memories.type`: `preference|fact|relationship|history|task`.
- `sensitivity=1`(건강·금융·신원)은 **기본 주입 제외**. `expires_at` 지난 기억 주입 금지.
- 읽기: FTS5 키워드 + 임베딩 코사인(있으면) 하이브리드, `top_k ≤ 8`, 임계 미달이면 **빈 결과**. 주입 시 출처(`source_ref`) 표기.
- **한국어 검색 주의**: FTS5 `unicode61`은 공백 단위로 자르므로 "한국어로"에서 "한국어"를 찾으려면 **접두 매칭(`한국어*`)** 을 써야 한다(조사가 붙기 때문). 더 정확한 검색이 필요하면 `trigram` 토크나이저 또는 형태소 분석을 M4에서 검토.
- `confidence` 낮은 추론 기억은 "확인 전에는 행동 근거로 쓰지 않는다".
- 원문(`messages`)은 삭제하지 않음. 요약은 `conversation_summaries`에 버전(`summarizer_version`)과 함께 누적.

### 3.9 `app_settings`, `llm_usage` — 설정·예산
- `app_settings` 키(JSON 값):
  | key | 기본값 | 설명 |
  |---|---|---|
  | `llm.base_url` | `https://apis.opengateway.ai/v1` | 오픈AI 호환 주소 |
  | `llm.model` | `anthropic/claude-haiku-5-5` | 기본 모델 |
  | `llm.fallback_model` | `null` | 1순위 실패 시 폴백(설정 시) |
  | `llm.temperature` | `0.2` | 0~0.3 권장 |
  | `budget.monthly_krw` | `10000` | 월 상한 |
  | `budget.daily_krw` | `1000` | 일 상한(자동) |
  | `budget.exchange_rate_krw_per_usd` | `1400` | 원화 환산 환율(수동 설정) |
  | `budget.max_tokens_per_run` | `60000` | run당 토큰 상한(입력+출력) |
  | `approval.ttl_s` | `900` | 승인 유효 시간(초) |
  | `llm.search_mode` | `"off"` | `off|gateway_search`(후속 시험용) |
- **비밀값(API 키)은 `app_settings`에 넣지 않는다** → `vault.dat`(DPAPI).
- `llm_usage`: planner/verify/요약/기억 등 **모든 LLM 호출**을 기록(purpose로 구분). `krw = usd × exchange_rate`(호출 시점 환율). 일/월 합계는 `created_at`을 Asia/Seoul 날짜로 변환해 조회.
- 비용 계산: `/v1/models`의 `pricing.prompt`·`pricing.completion`(USD per token) × 토큰 수. 단가를 못 찾으면 설정에 입력한 단가(`llm.pricing_override_usd_per_mtok`)을 쓰고, 그것도 없으면 호출 전에 사용자에게 경고 후 진행 중단(보수적).

---

## 4. 데이터 보존·삭제 (개인정보보호법 대비)

| 요청 | 처리 |
|---|---|
| 대화 삭제 | `DELETE /api/sessions/{id}` → 세션·메시지·요약 CASCADE, run은 `session_id=NULL`로 보존 |
| 기억 삭제 | `DELETE FROM memories WHERE id=?` → FTS 트리거로 검색에서도 즉시 제외 |
| 전체 삭제 | 데이터 폴더(`hermes.db`, `vault.dat`, 로그) 삭제 안내 + 설정 화면 "모든 데이터 삭제" 버튼 |
| 내보내기 | (M1에선 보류, M4) 세션 JSON/Markdown 내보내기 |

---

## 5. 마이그레이션 규칙

- 파일명 `NNNN_이름.sql` (4자리 순번). `db/migrate.py`가 `schema_migrations`에 없는 파일을 순번대로 실행.
- 각 파일은 트랜잭션 안에서 실행(`BEGIN IMMEDIATE … COMMIT`). 실패 시 롤백 후 앱 시작 중단(반쯤 적용된 스키마 금지).
- `0001_init.sql`은 새 DB에서 그대로 실행되어야 한다: `sqlite3.connect(':memory:').executescript(sql)`로 테스트.
- 스키마 변경 시: 새 파일 추가(기존 파일 수정 금지) + 이 문서 갱신 + `test_migration` 테스트.

---

## 6. 검증 쿼리 (개발 중 자주 쓰는 것)

```sql
-- 재개 대상: lease가 끝난 running run (스위퍼 ①)
SELECT id, attempt FROM runs WHERE status='running' AND lease_expires_at < :now;

-- 승인 TTL 만료 (스위퍼 ②)
SELECT a.id, a.run_id FROM approvals a
JOIN runs r ON r.id = a.run_id
WHERE r.status='waiting_approval' AND a.decision IS NULL AND a.expires_at < :now;

-- deadline 초과 (스위퍼 ③)
SELECT id FROM runs WHERE status IN ('queued','running','waiting_input','waiting_approval','handover')
  AND deadline_at IS NOT NULL AND deadline_at < :now;

-- 예약 도래 (스위퍼 ④, M2)
SELECT id FROM schedules WHERE enabled=1 AND next_at <= :now AND (expires_at IS NULL OR expires_at > :now);

-- 오늘 사용액(원화, KST 기준)
SELECT COALESCE(SUM(krw),0) FROM llm_usage WHERE created_at >= :today_start_utc;

-- 최신 승인 1건
SELECT * FROM approvals WHERE tool_call_id = :call_id ORDER BY created_at DESC LIMIT 1;
```
