# M3-5 계획서 — 예약 작업(cron): 앱 안 가벼운 스케줄러

- 작성: 2026-12-16, 브로콜리(`hermes-kr`) 개발 세션
- 상태: **승인 대기** (구현 전 — 이 문서로 D1~D9 를 확정한 뒤 착수)
- 기준선: HEAD `182ae22` (M3-4), `uv run pytest -p no:warnings` → **266 passed**, 스키마 **v7**, 설정 키 81개
- 원본 감사: `docs/hermes-agent-feature-audit.md` B1 `cron.*` (20키) — 이번 마일스톤은 B급 보류 해제 1건
- 연계: M3-4 `timezone` 설정(기본 `Asia/Seoul`)을 그대로 사용 · **tool_search(D3)·쉘 훅(A6)은 계속 제외**

## 한 줄 요약

**별도 Windows 서비스·외부 큐 없이**, 앱 프로세스 안의 **데몬 스레드 1개**(15초 tick)가 `cron_jobs` 를 보고 때가 되면
기존 대화 실행기(`runner.start_run_thread`)로 run 을 하나 만들어 돌린다. 예약은 **사용자만** 등록한다(에이전트 도구 없음, D6).
결과는 job 전용 대화 세션 + `cron_runs` 기록 + '예약' 화면의 최근 결과/안 읽음 배지로 본다.
**앱이 꺼져 있으면 실행되지 않는다**(UI 에 명시). 스키마 **v7 → v8**(새 테이블 2개, 기존 테이블 변경 없음).

## 결정 요약 (승인 받을 항목)

| # | 결정 | 추천 A안 | 대안 B |
|---|---|---|---|
| **D1** | 스케줄 식 | 표준 5필드 cron(`분 시 일 월 요일`) + **`croniter` 패키지 추가**(순수 파이썬, 의존성 1개 추가). UI 는 프리셋(매일 09:00 · 매주 월 09:00 · 매시 정각 · 매월 1일 09:00) + 직접 입력, 저장 시 다음 실행 시각을 계산해 검증(불가능한 식은 422) | 자체 파서(의존성 없음). `*`, 목록, 범위, 스텝만 지원하고 `L`·`W`·`#` 같은 확장은 미지원 |
| **D2** | 놓친 예약(앱이 꺼져 있던 동안) | **켜진 직후 1회 보완** — 마지막 예정 시각이 지났고 지금이 그 시각 + `cron.missed_grace_hours`(24시간) 이내면 **job 당 최대 1회** `catch_up` 실행(몇 번을 놓쳤든 1회). 유예 밖이면 기록만(`skipped`, skip_reason `missed`) 남기고 다음 예정으로 | **항상 건너뛰기** — 놓친 실행은 기록만 남기고 다음 예정부터(보완 없음). 유예 시간 기본값은 함께 조정 가능 |
| **D3** | 백그라운드 실행의 승인·자율 | job 마다 **`readonly`(기본) / `autonomy`(명시 선택)** 2종. `readonly` = 쓰기·삭제·셸 도구는 정책 오류로 거부(모델이 다른 방법을 찾거나 보고). `autonomy` = 자율 모드와 같은 규칙(금지 규칙·차단 목록·도구 출력 상한 그대로)이되 **승인이 필요한 도구(보호 파일 쓰기·`fs_delete`)는 승인 카드를 띄우지 않고 거부**(사유를 관찰에 적음 — 예약 실행은 삭제 불가). `ask_user`(질문) 계획이 나오면 **즉시 `failed`/`needs_user`** 로 멈추고 사유를 기록. 시스템 프롬프트에 "예약 실행이라 질문·승인 카드를 쓸 수 없다" 안내 1블록 추가 | **모든 예약 `readonly` 고정**(자율 선택 자체를 없앰 — 파일을 쓰는 예약은 불가) |
| **D4** | 턴·시간·비용 안전 상한 | job 기본 **`max_steps` 6(1~20)** · **`max_budget_seconds` 180초(0 = 전역 `agent.run_budget_seconds` 따름)**. **월 한도(`budget.monthly_cap_krw`) 이상이면 실행 건너뛰기(켜짐)** · **동시에 도는 예약 실행 최대 1개**(넘으면 `skipped`/`busy`) · **연속 실패 3회면 자동 일시정지**(성공 시 0으로, 재개는 수동) · job 당 `cron_runs` **50개 보관**(오래된 것 삭제). 예약 실행 뒤 reflection(기억·스킬 정리)은 기존대로 돎 | 같은 구조로 수치만 변경(아래 "바꿀 수 있는 값" 표 참조) |
| **D5** | 예약 실행의 대화 기록 | **job 당 전용 대화 1개**(제목 `예약 · <이름>`). 실행할 때마다 그 대화에 사용자 메시지(프롬프트)+콜리 답이 쌓이고, 사이드바에서 일반 대화처럼 열어 맥락을 볼 수 있음. '예약' 화면의 [대화 열기]로 이동 | 실행마다 새 대화(`예약 · <이름> · 12-17 09:00`) — 기록은 분리되지만 사이드바가 어수선해짐 |
| **D6** | 에이전트가 예약을 만들 수 있게 할지 | **이번 마일스톤 제외** — 예약 등록·수정은 사용자(예약 화면·API)만. `cron.allow_agent_scheduling` 키도 넣지 않음 | 채팅 도구 `schedule_create` 추가(기본 꺼짐, `cron.allow_agent_scheduling=false`; 켜면 승인 카드로 확인 후 등록) — 범위 +0.5일 |
| **D7** | 알림 | **앱 안 알림만** — 사이드바 '예약' 메뉴에 **안 읽은 결과 개수 배지**, '예약' 화면을 열면 읽음 처리 | Windows 토스트 알림까지(pywebview/OS 알림 — 범위 증가, 이번엔 제외 권장) |
| **D8** | 시간대 | M3-4 `timezone` 설정 사용. 계산·표시는 설정 시간대, DB 저장은 UTC ISO(문자열 비교). 설정을 바꾸면 **모든 job 의 `next_run_at` 재계산**(PUT /api/settings 훅) | (선택지 없음 — D8 은 확인용. "job 마다 시간대 고정"을 원하면 B) |
| **D9** | DB 스키마 | **v7 → v8**, 새 테이블 `cron_jobs`·`cron_runs` 2개 + 인덱스 추가. **기존 테이블(`runs`·`sessions`…) 변경 없음** — 예약 실행의 모드·상한은 `cron_runs`→`cron_jobs` 조회로 runner 에 주입. 업그레이드는 기존처럼 백업 후 `schema.sql` 재적용(IF NOT EXISTS) | (없음) |

## 구조

```
[예약 화면 cron.js] ──REST──> [api/routes_cron.py] ──> [core/cron.py]
                                                           │  데몬 스레드 1개 (15초 tick, Settings.scheduler_enabled)
                                                           │  due 판정 → cron_runs(queued) → run 생성
                                                           ▼
                                [core/runner.py execute_run] ── 완료(_finish) ──> cron.on_run_finished()
                                   ▲ 모드/예산/스텝 override          cron_runs 상태·결과 갱신, 실패 카운트, 자동 일시정지
                                   │
                     기존: planner · policy · 승인(approve→거부 처리) · 도구 · 스트리밍 · reflection · usage
```

- **스케줄러 스레드**: `core/cron.py` `Scheduler` — `threading.Event.wait(15)` 루프(종료 신호에 즉시 반응). 매 tick 마다 **자기 sqlite 연결**을 열고(기존 관례) due job 을 처리. 앱 시작(`create_app`, `maintenance.startup` 다음)에서 시작, FastAPI shutdown/lifespan 종료에서 `stop()`.
  테스트 기본은 `Settings.scheduler_enabled = False`(신규 필드, `conftest.settings`/`reflect_client` 에서 끔) — 테스트는 `cron.tick(settings, now=...)` 를 직접 불러 결정적으로 검증한다.
- **due 판정**: `enabled=1 AND paused=0 AND next_run_at <= now_utc`. 처리 후 `next_run_at` 을 다음 미래 시각으로.
- **실행 1건**: job 전용 세션 확보(없으면 생성, 제목 `예약 · 이름`) → `repo.create_run(conn, session_id, goal=job.prompt, max_steps=job.max_steps)` → `cron_runs` 행(queued, scheduled_for, trigger) → `runner.start_run_thread(settings, run.id)`.
- **종료 반영**: `runner._finish` 에서 `cron.on_run_finished(conn, run_id)` 호출 — `cron_runs.status`(completed/failed/canceled), `finished_at`, `result_text`(최종 답변 앞 2,000자 또는 오류 문구), job `last_run_at`·`last_status`·`consecutive_failures`(성공 0 / 실패 +1 → `cron.failure_pause_after` 도달 시 `paused=1`, `pause_reason='failures'`), 오래된 `cron_runs` 정리(`cron.output_retention`).
- **앱이 실행 중 죽은 경우**: 시작 직후 정리(`cron.reconcile_startup`) — `cron_runs` 가 queued/running 인데 연결된 run 이 이미 종료 상태면 그 상태로, run 이 running 인 채 남았으면 `canceled`/`interrupted` 로 닫는다(자동 재실행 안 함).
- **단일 프로세스 전제**: 스케줄러는 앱 프로세스 당 1개(테스트·개발 중 이중 실행은 문서로 주의). 이중 실행 방지용 잠금은 두지 않는다(SQLite WAL + 시작 시 reconcile 로 충분).

## 파트 A. cron 식과 다음 실행 시각

- `core/cron.py`: `validate_schedule(expr) -> str`(정규화: 공백 정리, 5필드 확인), `next_run(expr, *, after: datetime, tz: str) -> datetime`(tz-aware, croniter), `describe(expr) -> str`(프리셋이면 "매일 09:00" 같은 한국어, 아니면 식 그대로).
- 지원: `*`, 목록 `1,15`, 범위 `1-5`, 스텝 `*/10`·`0-30/5`, 요일 `0~7`(0·7=일요일). `@daily` 류 별칭은 받지 않음(프리셋이 대신).
- 저장: `schedule` 원문(정규화) + 계산된 `next_run_at`(UTC ISO `YYYY-MM-DDTHH:MM:SS+00:00`). 응답에는 `next_run_local`(설정 tz 기준 `YYYY-MM-DD HH:MM`)도 함께.
- `croniter` 는 `uv add croniter` 1개 추가(D1 A안). 텍스트 테스트는 `zoneinfo` 로 `Asia/Seoul`·`UTC`·`America/New_York`(DST 전환일 포함)·월말(31일)·윤년을 확인.

## 파트 B. 스케줄러 tick 과 놓친 예약

`cron.tick(settings, conn, *, now: datetime) -> dict` (스레드는 이 함수를 15초마다 호출):

1. `cron.enabled` 가 꺼져 있으면 아무것도 안 함.
2. **놓친 예약**: `next_run_at <= now` 인 job 마다 — 마지막 예정 시각 = `next_run_at`(직전 계산값).
   - `cron.missed_policy == "once"` 이고 `now - 예정시각 <= cron.missed_grace_hours` → `trigger='catch_up'` 으로 **큐에 1개만** 넣는다(몇 개를 놓쳤든 1개).
   - 그 외 → `cron_runs(status='skipped', skip_reason='missed')` 기록 후 다음 예정으로.
   - `"skip"` 정책이면 항상 기록만.
3. **정시 실행**: `next_run_at` 이 `now` 이전(또는 같음)인 enabled·not paused job → 아래 순서로 거른다:
   - 그 job 의 활성 cron_run(queued/running) 있음 → `skipped`/`overlap`
   - 활성 예약 실행 총 수 ≥ `cron.max_parallel_jobs` → `skipped`/`busy`
   - `cron.skip_when_over_budget` 이고 이번 달 사용량이 `budget.monthly_cap_krw` 이상(`usage_summary` 의 `used_pct >= 100`) → `skipped`/`budget`
   - 통과 → 실행 1건 만들고 `next_run_at` = 다음 미래 시각.
4. 반환 요약 `{started: [...], skipped: [...], advanced: n}` — 로그(debug)와 테스트용.

`PATCH 일시정지/재개`: 재개 시 `next_run_at` 을 "지금 이후 다음 정시"로 다시 계산(재개 직후 과거 시각이 몰려 실행되지 않게), `consecutive_failures=0`.

## 파트 C. 백그라운드 실행의 안전장치 (runner 연동)

- **모드 주입**: `execute_run` 에서 `cfg = _config(conn, settings)` 직후 `cron.for_run(conn, run_id)` → `(job_id, mode, max_budget_seconds)` 가 있으면:
  `cfg["mode"] = mode`(`readonly`|`autonomy`), `cfg["cron"] = True`, `cfg["run_budget_seconds"] = min(전역값, job 값)`(job 값 > 0 일 때만), `cfg["memory_nudge_interval"] = 0`(예약 대화에서 "기억할 것:" 넛지를 넣지 않음).
- **승인 카드가 필요한 도구는 거부**(D3): `runner` 에서 승인 카드를 만들 상황(`policy.check` 결과 `approve`)인데 `cfg["cron"]` 이면 — approval 행을 만들지 않고 그 tool_call 을 `denied` 로 닫으며 관찰을
  `"예약 실행에서는 승인이 필요한 도구(보호 파일 쓰기·삭제 등)를 쓸 수 없어요. 다른 방법을 찾거나 할 수 없다고 보고하세요."` 로 남긴다. (`readonly` 모드의 쓰기 거부는 기존 정책 오류 그대로, `fs_delete` 는 `autonomy` 에서도 이 경로로 거부.)
- **질문 금지**: `plan.action == "ask_user"` 이고 `cfg["cron"]` 이면 `_finish(conn, run_id, "failed", "needs_user", error="예약 실행이라 사용자 질문이 필요해 멈췄어요: <질문 앞 200자>")`.
- **프롬프트 안내**: `prompts.CRON_RUN_NOTE` 1블록("지금은 예약 실행이다. 사용자에게 질문할 수 없고 승인 카드도 뜨지 않는다. 가능한 데까지 하고 결과를 보고하라.")을 시스템 프롬프트에 추가(`build_system_prompt(..., extra_notes=)` 인자 신설).
- **턴·시간**: `runs.max_steps` = job `max_steps`(기존 max_steps 상한 로직 그대로), `run_budget_seconds` override 로 기존 시간 예산 로직(80% 안내·초과 시 `run_budget_exceeded`) 그대로 동작. `empty_response_guard`·반복 가드·도구 출력 상한·스트리밍·폴백 목록·채팅 캡처는 기존 설정 그대로.
- **보안 설정 승계**: `approvals.deny`(금지 규칙)·`security.website_blocklist`·보호 파일 목록·`tool_output.*`·`web.cache_*` 는 `_config` 가 그대로 읽으므로 예약 실행에도 똑같이 적용된다(테스트로 확인).
- **usage**: 예약 실행도 `llm_usage` 에 같은 purpose(`chat`, `compress`, `memory`…)로 쌓인다 → 사용량 위젯·월 한도에 포함.

## 파트 D. DB 스키마 v8

`schema.sql` 에 추가(모두 `IF NOT EXISTS` — 기존 업그레이드 경로가 그대로 새 테이블을 만든다):

```sql
CREATE TABLE IF NOT EXISTS cron_jobs (
  id               TEXT PRIMARY KEY,
  name             TEXT NOT NULL,
  prompt           TEXT NOT NULL,
  schedule         TEXT NOT NULL,                 -- 5필드 cron (설정 timezone 기준)
  mode             TEXT NOT NULL DEFAULT 'readonly' CHECK (mode IN ('readonly','autonomy')),
  max_steps        INTEGER NOT NULL DEFAULT 6,
  max_budget_seconds INTEGER NOT NULL DEFAULT 180, -- 0 = 전역 agent.run_budget_seconds
  enabled          INTEGER NOT NULL DEFAULT 1,
  paused           INTEGER NOT NULL DEFAULT 0,
  pause_reason     TEXT,                           -- 'failures' | 'user' | NULL
  session_id       TEXT REFERENCES sessions(id) ON DELETE SET NULL,
  next_run_at      TEXT,                           -- UTC ISO
  last_run_at      TEXT,
  last_status      TEXT,                           -- completed | failed | canceled | skipped
  consecutive_failures INTEGER NOT NULL DEFAULT 0,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cron_jobs_due ON cron_jobs(enabled, paused, next_run_at);

CREATE TABLE IF NOT EXISTS cron_runs (
  id             TEXT PRIMARY KEY,
  job_id         TEXT NOT NULL REFERENCES cron_jobs(id) ON DELETE CASCADE,
  run_id         TEXT REFERENCES runs(id) ON DELETE SET NULL,
  scheduled_for  TEXT NOT NULL,                   -- 이 실행이 대표하는 예정 시각(UTC ISO)
  trigger        TEXT NOT NULL DEFAULT 'schedule' CHECK (trigger IN ('schedule','manual','catch_up')),
  status         TEXT NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued','running','completed','failed','canceled','skipped')),
  skip_reason    TEXT,                            -- missed | overlap | busy | budget | interrupted
  started_at     TEXT,
  finished_at    TEXT,
  result_text    TEXT,                            -- 최종 답변 앞 2,000자(또는 오류 문구)
  created_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cron_runs_job ON cron_runs(job_id, created_at);
CREATE INDEX IF NOT EXISTS idx_cron_runs_run ON cron_runs(run_id);
```

- `SCHEMA_VERSION = 8`. 업그레이드(v7→v8)는 기존 경로: 백업 파일 생성 → `schema.sql` 재적용(새 테이블만 추가) → 버전 기록. 리터럴 갱신: `tests/test_db.py`·`tests/test_kb.py`(`== 7`→`8`), `tests/test_web.py`·`settings.js`("스키마 v7"→"v8").
- `cron_runs.status` 는 스케줄러·`_finish` 훅이 갱신. `sessions`·`runs`·`messages` 는 변경 없음.
- 예약 화면 상단에 "브로콜리가 켜져 있을 때만 실행돼요" 안내 문구.

## 파트 E. API (`api/routes_cron.py` 신규, `create_app` 에 등록)

| 메서드·경로 | 하는 일 |
|---|---|
| `GET /api/cron` | `{jobs:[{id,name,prompt,schedule,describe,mode,max_steps,max_budget_seconds,enabled,paused,pause_reason,next_run_at,next_run_local,last_run_at,last_status,consecutive_failures,is_running,session_id}], settings:{cron.*}, unread:int, timezone}` |
| `POST /api/cron` | 등록 `{name, prompt, schedule, mode, max_steps, max_budget_seconds}` → 201 `{job}`. 검증: 이름 1~60자, prompt 1~4000자, schedule `validate_schedule`(422), mode 2종, max_steps 1~20, max_budget_seconds 0~3600. `next_run_at` 즉시 계산 |
| `PUT /api/cron/{id}` | 수정(부분 필드) → `{job}`. schedule 변경 시 `next_run_at` 재계산 |
| `PATCH /api/cron/{id}` | `{enabled}` 토글(일시정지/재개). 재개 시 `consecutive_failures=0`, 다음 정시로 재계산 |
| `POST /api/cron/{id}/run` | 즉시 실행(`trigger='manual'`, paused 여도 실행) → `{cron_run_id, run_id}`. 그 job 의 활성 실행이 있으면 409 |
| `DELETE /api/cron/{id}` | 삭제(cron_runs cascade; 대화 세션은 남음) |
| `GET /api/cron/{id}/runs?limit=20` | 최근 실행 기록(최신순): `{id, run_id, trigger, status, skip_reason, scheduled_for, started_at, finished_at, result_text(앞 200자)}` |
| `GET /api/cron/runs/{cron_run_id}` | 상세: 위 + repo 의 `tool_calls` 요약 `[{tool, status, summary}]`(생략 시 빈 배열) |
| `POST /api/cron/seen` | '예약' 화면 열람 → `app_settings cron.seen_at = now` (안 읽음 배지 계산 기준) |

- 안 읽음 수 = `cron_runs` 중 `finished_at > cron.seen_at` 이고 status in (completed, failed, canceled) 인 행 수.
- 인증·토큰 검사·오류 형식은 기존 라우트와 동일(`_err`/`_bad` 패턴).

## 파트 F. 설정 키 10개 (81 → 91)

| 키 | 기본 | 설명 |
|---|---|---|
| `cron.enabled` | true | 예약 실행 마스터 스위치(끄면 tick 이 아무것도 안 함) |
| `cron.missed_policy` | `"once"` | `"once"`(유예 안 1회 보완) / `"skip"`(항상 건너뜀) |
| `cron.missed_grace_hours` | 24 (1~168) | 보완 실행을 허용하는 유예 시간 |
| `cron.max_parallel_jobs` | 1 (1~5) | 동시에 도는 예약 실행 수(넘으면 skipped/busy) |
| `cron.default_mode` | `"readonly"` | 새 예약 폼의 기본 모드 |
| `cron.default_max_steps` | 6 (1~20) | 새 예약 기본 최대 단계 |
| `cron.default_max_budget_seconds` | 180 (0~3600) | 새 예약 기본 최대 실행 시간(0=전역 따름) |
| `cron.skip_when_over_budget` | true | 월 한도 이상이면 실행 건너뜀 |
| `cron.failure_pause_after` | 3 (0=끔) | 연속 실패 시 자동 일시정지 |
| `cron.output_retention` | 50 (5~200) | job 당 보관하는 실행 기록 수 |

- `USER_SETTING_KEYS` 에 추가, 숫자·불리언·enum(`missed_policy`) 검증(422)은 기존 패턴 그대로. `cron.seen_at` 은 내부 키(노출 안 함).

## 파트 G. 화면 (`web/cron.js` 신규 뷰 + 내비)

- `index.html`: 사이드바 `<nav>` 에 **예약** 버튼(`data-view="cron"`, Phosphor `clock`/`calendar-dots` 아이콘, `<span class="nav-badge" id="nav-cron-badge">`), `<script src="/cron.js"></script>` 추가.
- `app.js`: `VIEW_TITLES.cron = "예약"`; 예약 뷰 라우팅(기존 해시 라우터 `#/cron` 그대로 동작); `loadCronBadge()` — `GET /api/cron` 의 `unread` 로 배지 표시(앱 로드·`loadSessions` 뒤·60초 간격 갱신 수준, 가볍게).
- `cron.js` (다른 뷰와 같은 IIFE·`window.HermesViews` 패턴, `tokens.css` 변수만 사용·색 리터럴 금지):
  - **상단 안내**: "브로콜리가 켜져 있을 때만 실행돼요 · 시간대 Asia/Seoul(설정에서 변경)".
  - **예약 목록**(카드): 이름 · 스케줄("매일 09:00" 또는 식) · 다음 실행(로컬) · 배지(켜짐/일시정지/실패로 일시정지/실행 중) · 최근 실행 결과(✅ 완료 / ❌ 실패 / ⏭ 건너뜀 + 시각 + 결과 한 줄) · 버튼 [지금 실행] [일시정지|재개] [대화 열기] [편집] [삭제(확인)].
  - **새 예약/편집 폼**(모달 대신 인라인 패널): 이름, 프롬프트(여러 줄 — 예: "어제 대화를 5줄로 요약해 줘"), 스케줄 프리셋 버튼 4개(매일 09:00 `0 9 * * *` · 매주 월 09:00 `0 9 * * 1` · 매시 정각 `0 * * * *` · 매월 1일 09:00 `0 9 1 * *`) + cron 식 입력, 실행 모드 2개(읽기 전용 / 자율 — 자율 선택 시 "삭제·보호 파일 수정은 예약 실행에서 거부돼요" 경고 문구), 최대 단계·최대 실행 시간, [저장]. 저장 후 다음 실행 시각을 즉시 보여 준다.
  - **최근 실행 기록**(선택한 job): 최신 20건 — 상태 배지, 예정/시작/끝 시각(로컬), 건너뜀 사유(한국어 매핑: 놓침·겹침·다른 작업 실행 중·월 한도 초과), 결과 요약 2줄, [자세히] → 도구 호출 요약 펼침, [대화 열기] → `#/chat/{session_id}`.
  - **공통 설정**(접기 패널): 위 `cron.*` 10키 편집 → `PUT /api/settings` → [저장].
  - 빈 상태: "아직 예약 작업이 없어요. [새 예약]으로 매일 아침 요약 같은 일을 맡겨 보세요."
  - 뷰 진입 시 `POST /api/cron/seen` → 배지 0.
- `web/style.css`: 예약 카드·배지·폼·실행 기록 행 스타일(기존 `.panel`·`.badge`·`.btn`·`.input`·`.field`·`.row` 클래스 재사용, 새 클래스 최소).

## 파트 H. 테스트 계획 (예상 +30~34 → 266 → 약 296~300)

신규 `tests/test_cron.py`:
1. **식·다음 시각 단위**(7): `validate_schedule` 정상/불량(필드 수·범위·문자 → 오류), `next_run` `Asia/Seoul` 매일 09:00, 매시 정각, 매주 월요일, 매월 31일(다음 달엔 30일 → 건너뜀), `UTC`, `America/New_York` DST 전환일, `describe` 프리셋 문구.
2. **스케줄러 tick**(9, `now` 주입·가짜 공급자 없이): due job → run·cron_run(queued) 생성 + next_run 전진 / due 아님 → 아무것도 안 함 / paused·disabled·`cron.enabled=false` → 안 함 / overlap skipped / max_parallel 초과 busy skipped / 월 한도 초과 budget skipped(usage 행 심음) / 놓침 `once` 유예 안 → catch_up 1회만(여러 개 놓쳐도 1행) / 유예 밖 → skipped missed + 다음 예정 / `skip` 정책 → skipped missed.
3. **실행기 연동**(8, 가짜 LLM): `readonly` job 의 `fs_write` → 정책 거부 관찰, run completed / `autonomy` job 의 `fs_write` → 승인 행 0개로 실행됨 / `autonomy` job 의 보호 파일(`MEMORY.md`) 쓰기 → approval 행 없음·tool_call denied·관찰 문구 / `autonomy` job 의 `fs_delete` → 거부 / `ask_user` 계획 → `failed`/`needs_user` + 오류 문구 / job `max_steps=1` → 2번째 계획 없이 종료 / job `max_budget_seconds` 소액 → `run_budget_exceeded` / `_finish` 가 cron_runs·job(last_status·consecutive_failures·result_text) 갱신.
4. **실패·일시정지·정리**(4): 연속 실패 3회 → paused + pause_reason failures / 성공 시 카운터 0 / 재개(PATCH) → paused 0·카운터 0·next_run 미래 / `output_retention` 초과 시 오래된 cron_runs 삭제.
5. **시작 정리·시간대**(3): queued/running 잔여 cron_run → `canceled`/`interrupted` / PUT `timezone` 변경 → 전 job `next_run_at` 재계산 / `Settings.scheduler_enabled=False` 면 스레드가 시작되지 않음(스레드 목록 확인).
6. **API**(5): CRUD·검증 422(식·모드·스텝·빈 프롬프트) / 즉시 실행(`manual`, paused 에서도; 활성 중 409) / runs 목록·상세(tool_calls 요약) / 안 읽음 배지 수·`seen` 후 0 / 삭제 cascade(cron_runs 지워지고 세션은 남음).
7. **UI 정적 가드**(1, `test_web.py` 또는 test_cron): `cron.js` 존재·`/api/cron` 호출 경로·프리셋 4개·`VIEW_TITLES.cron`·`data-view="cron"`·`nav-cron-badge`·"켜져 있을 때만 실행" 문구·`index.html` 스크립트 포함·금지 패턴 없음.
8. **마이그레이션**(`test_db.py` 1개): v7 DB(또는 v7 로 내린 DB) → `init_db` → 8, 백업 파일, `cron_jobs`·`cron_runs` 테이블 존재, 기존 세션·메시지 보존.

기존 테스트 갱신: `test_db.py`·`test_kb.py` 의 `== 7`→`== 8`(replace_all 시 `== 70` 같은 값 주의), `test_web.py` "스키마 v7"→"v8", `settings.js` 표기, `conftest.py` 두 픽스처 `Settings(..., scheduler_enabled=False)`.

**브라우저 실측**(가짜 공급자 18901 · 임시 데이터 폴더 · 1280×900): 예약 화면에서 `0 * * * *`(매시) 또는 "매분" `* * * * *` job 등록(읽기 전용) → 다음 실행 시각 표시 확인 → tick(15초) 지나 자동 실행 → 예약 화면 최근 결과 "완료"+결과 요약 → [대화 열기] 로 `예약 · 이름` 세션 확인 → [지금 실행] → [일시정지] 후 다음 tick 에 실행 안 됨 확인 → [재개] → 임시로 월 한도 1원 설정 후 실행 → "월 한도 초과" 건너뜀 표시 → 배지 0 확인. 스크린샷 `docs/screenshots/m3-5-cron.png`.

## 예상 규모·일정

- 코드: `core/cron.py`(신규 ~450줄) · `api/routes_cron.py`(신규 ~300줄) · `web/cron.js`(신규 ~450줄) · `runner.py` 훅(~40줄) · `prompts.py` 안내 블록 · `api/app.py` 스케줄러 시작·종료 · `api/routes_settings.py` 키 10개+timezone 훅 · `schema.sql`·`migrate.py`·`config.py`(v8) · `web/index.html`·`app.js`·`style.css` · `conftest.py`.
- 테스트 +30~34, 브라우저 실측 1회. 예상 2~2.5일(감사 문서 견적 2~3일).

## 리스크·주의

- **앱 종료 중 실행**: 실행 스레드는 데몬이라 종료와 함께 끊긴다 — `cron_runs` 는 다음 시작 때 `interrupted` 로 정리(자동 재실행 없음). 종료 전에 돌던 실행 결과는 유실될 수 있음을 문서화.
- **권한**: 예약은 사용자가 만든 job 만(에이전트 도구 없음). `autonomy` job 은 사용자가 명시적으로 고른 경우에만 — UI 경고 문구 + 기본값 `readonly`.
- **비용**: 월 한도 초과 시 건너뛰기(켜짐), job 당 시간·턴 상한, 실패 3회 자동 일시정지. 예약 실행도 `llm_usage` 에 쌓여 사용량 위젯에 보인다.
- **스키마**: 기존 테이블 변경 없는 새 테이블 추가(백업 후 업그레이드). 다운그레이드 금지(기존 규칙).
- **동시성**: `tick` 은 스레드 1개 전제. sqlite 는 기존 WAL·busy_timeout 사용, tick 마다 짧은 연결.
- **시간대**: croniter + `zoneinfo`(tzdata 는 M3-4 에서 추가됨). `next_run_at` 은 UTC 저장으로 tz 변경·DST 와 무관하게 비교.

## 아웃 오브 스코프 (계속 제외)

- `tool_search`(D3)·쉘 훅(A6) · 에이전트 자율 예약 도구(D6 A안) · Windows 서비스/트레이 상주·OS 토스트 알림(D7 A안) · 외부 메신저 발송·이메일 보고 · cron 실행 결과의 자동 메일/알림 전송 · `delivery.*`·`script_timeout_seconds` 등 감사 문서의 나머지 cron 키(필요 시 후속) · 스케줄 간 우선순위 큐/재시도 정책(실패는 다음 정시에 다시, 그 외 자동 재시도 없음).

## 승인 요청

"D1~D9 A안(또는 지정)으로 진행"이라고 주시면 `core/cron.py` 부터 파트 A→B→C→D→E→F→G→H 순서로 구현하고, 각 파트가 끝날 때마다 테스트를 돌려 확인한 뒤 커밋하겠습니다. 수치(D4)나 정책(D2·D3)을 바꾸고 싶으시면 해당 항목만 지정해 주세요.
