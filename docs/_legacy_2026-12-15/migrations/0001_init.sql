-- 0001_init.sql — Hermes KR 초기 스키마 (SQLite 3.35+)
-- 규약
--  * id       : TEXT (UUIDv4 문자열, 앱에서 생성)
--  * 시각      : TEXT ISO-8601 UTC 고정폭 ('2026-12-15T00:41:00.000Z') — 문자열 비교로 시간 비교 가능
--  * bool     : INTEGER 0/1
--  * JSON     : TEXT + CHECK(json_valid(col))
--  * 로컬 1인 앱. user_id 컬럼은 미래의 다중 사용자 대비(기본값 'local')
--  * 비밀값(API 키)은 DB에 넣지 않는다 → Windows DPAPI 암호화 파일(vault.dat)

CREATE TABLE schema_migrations (
  version    INTEGER PRIMARY KEY,
  name       TEXT NOT NULL,
  applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

-- ───────────────────────────── 대화 (세션·메시지)
CREATE TABLE sessions (
  id         TEXT PRIMARY KEY,
  title      TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE messages (
  id         TEXT PRIMARY KEY,
  session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  role       TEXT NOT NULL CHECK (role IN ('user','assistant','system')),
  content    TEXT NOT NULL,
  run_id     TEXT,
  client_key TEXT,                           -- POST 메시지의 idempotency_key(재전송 시 기존 run 재사용)
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_messages_session ON messages(session_id, created_at, id);
CREATE UNIQUE INDEX idx_messages_client_key ON messages(session_id, client_key) WHERE client_key IS NOT NULL;

-- ───────────────────────────── runs (한 번의 사용자 요청 = 하나의 run)
CREATE TABLE runs (
  id                   TEXT PRIMARY KEY,
  user_id              TEXT NOT NULL DEFAULT 'local',
  session_id           TEXT REFERENCES sessions(id) ON DELETE SET NULL,
  goal                 TEXT NOT NULL,
  status               TEXT NOT NULL CHECK (status IN (
                         'created','queued','running','waiting_input','waiting_approval',
                         'handover','completed','failed','canceled','expired')),
  step_no              INTEGER NOT NULL DEFAULT 0 CHECK (step_no >= 0),
  max_steps            INTEGER NOT NULL DEFAULT 12 CHECK (max_steps > 0),
  token_used           INTEGER NOT NULL DEFAULT 0 CHECK (token_used >= 0),
  cost_usd             REAL NOT NULL DEFAULT 0,
  deadline_at          TEXT,
  queued_at            TEXT,
  worker_id            TEXT,                 -- 점유 실행기 ID. queued/대기 상태에서는 NULL
  lease_expires_at     TEXT,                 -- heartbeat로 갱신. 지나면 스위퍼 ①이 회수
  attempt              INTEGER NOT NULL DEFAULT 0 CHECK (attempt >= 0),
  pending_tool_call_id TEXT,                 -- waiting_approval: 저장된 대기 호출(재개 지점)
  pending_question     TEXT,                 -- waiting_input: planner ask_user 질문 원문
  resume_kind          TEXT CHECK (resume_kind IS NULL OR resume_kind IN ('approval','input','handover')),
  cancel_requested     INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0,1)),
  final_text           TEXT,
  finish_reason        TEXT,
  version              INTEGER NOT NULL DEFAULT 0,   -- 낙관적 잠금
  created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_runs_status   ON runs(status);
CREATE INDEX idx_runs_lease    ON runs(status, lease_expires_at);
CREATE INDEX idx_runs_deadline ON runs(status, deadline_at);
CREATE INDEX idx_runs_queue    ON runs(status, queued_at);
CREATE INDEX idx_runs_session  ON runs(session_id, created_at);

-- run_steps: 1행 = 1스텝. step_no 증가는 이 테이블 INSERT 한 곳에서만 일어난다.
CREATE TABLE run_steps (
  id           TEXT PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  step_no      INTEGER NOT NULL CHECK (step_no >= 1),
  kind         TEXT NOT NULL CHECK (kind IN ('plan','tool_call','observation','approval','final')),
  payload      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload)),
  tool_call_id TEXT,
  created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE (run_id, step_no)
);

-- tool_calls: 도구 호출 1건. idempotency_key 선점(UNIQUE)으로 중복 실행 방지.
CREATE TABLE tool_calls (
  id              TEXT PRIMARY KEY,
  run_id          TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  step_no         INTEGER NOT NULL CHECK (step_no >= 1),
  tool_name       TEXT NOT NULL,
  args            TEXT NOT NULL CHECK (json_valid(args)),
  args_hash       TEXT NOT NULL,             -- 정규화 인자 SHA-256
  idempotency_key TEXT NOT NULL UNIQUE,      -- run_id:step_no:tool_name
  status          TEXT NOT NULL CHECK (status IN (
                    'pending','waiting_approval','executing','succeeded','failed','denied','canceled')),
  output          TEXT CHECK (output IS NULL OR json_valid(output)),
  error_class     TEXT,
  attempt         INTEGER NOT NULL DEFAULT 0 CHECK (attempt >= 0),
  started_at      TEXT,
  ended_at        TEXT,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_tool_calls_run ON tool_calls(run_id, step_no);

-- approvals: 승인 요청/결정. 한 tool_call에 여러 행(재승인) 가능 → 최신 1건은 (tool_call_id, created_at DESC)
CREATE TABLE approvals (
  id              TEXT PRIMARY KEY,
  run_id          TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  tool_call_id    TEXT NOT NULL REFERENCES tool_calls(id) ON DELETE CASCADE,
  args_hash       TEXT NOT NULL,             -- ★ 재승인 비교의 유일한 기준
  request_payload TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(request_payload)),
                                                 -- {target, recipient, amount, diff, summary, ...}
  decision        TEXT CHECK (decision IS NULL OR decision IN ('approved','denied','expired')),
                                                 -- NULL = 아직 결정 안 됨
  decided_by      TEXT,
  decided_at      TEXT,
  expires_at      TEXT NOT NULL,
  nonce           TEXT NOT NULL UNIQUE,      -- 1회용 승인 토큰
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_approvals_lookup  ON approvals(tool_call_id, created_at DESC);
CREATE INDEX idx_approvals_pending ON approvals(decision, expires_at);

-- run_events: append-only 타임라인. SSE 커서(id)로 사용.
CREATE TABLE run_events (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id     TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  event_type TEXT NOT NULL,                  -- status|step|observation|question|approval_requested|...|completed|error
  data       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(data)),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_run_events_run ON run_events(run_id, id);

-- ───────────────────────────── 스케줄·감시·알림 (M2 주로)
CREATE TABLE schedules (
  id          TEXT PRIMARY KEY,
  user_id     TEXT NOT NULL DEFAULT 'local',
  kind        TEXT NOT NULL CHECK (kind IN ('cron','once','watch')),
  cron_expr   TEXT,
  run_at      TEXT,
  tz          TEXT NOT NULL DEFAULT 'Asia/Seoul',
  payload     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload)),  -- {"goal": "...", "session_id": null}
  next_at     TEXT,                          -- 다음 실행 시각(사전 계산)
  last_run_at TEXT,
  enabled     INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0,1)),
  expires_at  TEXT,
  created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  CHECK (kind <> 'cron'  OR cron_expr IS NOT NULL),
  CHECK (kind <> 'once'  OR run_at IS NOT NULL),
  CHECK (kind <> 'watch' OR expires_at IS NOT NULL)   -- v2.1: expires_at 없는 감시 금지
);
CREATE INDEX idx_schedules_due ON schedules(enabled, next_at);

CREATE TABLE watches (
  id                   TEXT PRIMARY KEY,
  schedule_id          TEXT NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
  target               TEXT NOT NULL,
  condition            TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(condition)),
  interval_s           INTEGER NOT NULL CHECK (interval_s > 0),
  last_state           TEXT,
  consecutive_failures INTEGER NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),
  created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_watches_schedule ON watches(schedule_id);

CREATE TABLE watch_checks (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  watch_id   TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
  checked_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  state      TEXT,
  ok         INTEGER NOT NULL CHECK (ok IN (0,1)),
  detail     TEXT
);
CREATE INDEX idx_watch_checks_watch ON watch_checks(watch_id, checked_at DESC);

CREATE TABLE notifications (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  run_id     TEXT REFERENCES runs(id) ON DELETE SET NULL,
  channel    TEXT NOT NULL DEFAULT 'in_app' CHECK (channel IN ('in_app','toast','kakao')),
  payload    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(payload)),
  status     TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','failed','read')),
  sent_at    TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_notifications_user ON notifications(user_id, created_at DESC);

-- ───────────────────────────── 기억 (M4)
CREATE TABLE memories (
  id              TEXT PRIMARY KEY,
  user_id         TEXT NOT NULL DEFAULT 'local',
  type            TEXT NOT NULL CHECK (type IN ('preference','fact','relationship','history','task')),
  content         TEXT NOT NULL,
  source_ref      TEXT,                      -- 출처(대화 id, run id 등)
  confidence      REAL NOT NULL DEFAULT 1.0 CHECK (confidence >= 0 AND confidence <= 1),
  sensitivity     INTEGER NOT NULL DEFAULT 0 CHECK (sensitivity IN (0,1)),  -- 1이면 기본 주입 제외
  embedding       BLOB,                      -- float32 배열(직렬화), 없으면 NULL(키워드만)
  embedding_model TEXT,
  embedding_dim   INTEGER,
  created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  expires_at      TEXT                       -- 만료된 기억은 주입 금지
);
CREATE INDEX idx_memories_user ON memories(user_id, type, updated_at DESC);
CREATE INDEX idx_memories_expiry ON memories(expires_at);

-- 키워드 검색(FTS5). 동기화는 아래 트리거가 담당.
CREATE VIRTUAL TABLE memories_fts USING fts5(
  content,
  content='memories',
  content_rowid='rowid',
  tokenize='unicode61'
);
CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
  INSERT INTO memories_fts(rowid, content) VALUES (new.rowid, new.content);
END;
CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, content) VALUES ('delete', old.rowid, old.content);
END;
CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, content) VALUES ('delete', old.rowid, old.content);
  INSERT INTO memories_fts(rowid, content) VALUES (new.rowid, new.content);
END;

CREATE TABLE conversation_summaries (
  id                 TEXT PRIMARY KEY,
  session_id         TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  range_from_msg_id  TEXT NOT NULL,
  range_to_msg_id    TEXT NOT NULL,
  summary            TEXT NOT NULL,
  summarizer_version TEXT NOT NULL,
  token_count        INTEGER,
  created_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_summaries_session ON conversation_summaries(session_id, created_at);

-- ───────────────────────────── 설정·사용량(예산)
CREATE TABLE app_settings (
  key        TEXT PRIMARY KEY,               -- 'llm.base_url', 'llm.model', 'budget.monthly_krw' ...
  value      TEXT NOT NULL,                  -- JSON 인코딩 값
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE llm_usage (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id            TEXT REFERENCES runs(id) ON DELETE SET NULL,
  step_no           INTEGER,
  purpose           TEXT NOT NULL CHECK (purpose IN ('plan','verify','summary','memory','test')),
  model             TEXT NOT NULL,
  prompt_tokens     INTEGER NOT NULL DEFAULT 0,
  completion_tokens INTEGER NOT NULL DEFAULT 0,
  usd               REAL NOT NULL DEFAULT 0,
  krw               REAL NOT NULL DEFAULT 0,
  created_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_llm_usage_created ON llm_usage(created_at);

INSERT INTO schema_migrations (version, name) VALUES (1, '0001_init');
