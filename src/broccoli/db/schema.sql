-- 브로콜리 SQLite 스키마 — v1(부록 D) + v2(§18 지식 베이스) + v3(파일 체크포인트) + v4(스킬 버전 기록) + v5(대화 검색) + v6(MCP 서버) + v7(사용 용도) + v8(예약) + v9(첨부·추론·자율 목표)
-- PRAGMA(journal_mode=WAL, foreign_keys, busy_timeout, synchronous)는 db/connection.py 가 적용한다.
-- FTS5 미지원 빌드에서는 db/migrate.py 가 fts5:begin~end 블록을 건너뛴다.

CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
INSERT INTO schema_version(version) SELECT 6 WHERE NOT EXISTS (SELECT 1 FROM schema_version);

CREATE TABLE IF NOT EXISTS sessions (
  id          TEXT PRIMARY KEY,
  title       TEXT NOT NULL DEFAULT '새 대화',
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  archived    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS messages (
  id          TEXT PRIMARY KEY,
  session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  role        TEXT NOT NULL CHECK (role IN ('user','assistant','system','tool')),
  content     TEXT NOT NULL,
  run_id      TEXT,
  summary     TEXT,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at);

CREATE TABLE IF NOT EXISTS runs (
  id                 TEXT PRIMARY KEY,
  session_id         TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  goal               TEXT NOT NULL,
  status             TEXT NOT NULL CHECK (status IN
                       ('created','queued','running','waiting_approval','waiting_input',
                        'completed','failed','canceled')),
  step_no            INTEGER NOT NULL DEFAULT 0,
  max_steps          INTEGER NOT NULL DEFAULT 12,
  stop_reason        TEXT,
  resume_kind        TEXT CHECK (resume_kind IN ('approval','input') OR resume_kind IS NULL),
  pending_tool_call_id TEXT,
  pending_question   TEXT,
  cancel_requested   INTEGER NOT NULL DEFAULT 0,
  error              TEXT,
  reasoning_level    TEXT,                               -- v9: 그 실행의 추론 강도(auto/low/medium/high/ultra/max, NULL=auto)
  goal_mode          INTEGER NOT NULL DEFAULT 0,         -- v9: 자율 목표 모드로 시작한 실행인가
  created_at         TEXT NOT NULL,
  updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status, updated_at);

CREATE TABLE IF NOT EXISTS run_steps (
  id           TEXT PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  step_no      INTEGER NOT NULL,
  plan_json    TEXT NOT NULL,
  observation  TEXT,
  created_at   TEXT NOT NULL,
  UNIQUE (run_id, step_no)
);

CREATE TABLE IF NOT EXISTS tool_calls (
  id              TEXT PRIMARY KEY,
  run_id          TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  step_no         INTEGER NOT NULL,
  tool            TEXT NOT NULL,
  args_json       TEXT NOT NULL,
  args_hash       TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN
                    ('waiting_approval','running','succeeded','failed','denied','canceled')),
  output_json     TEXT,
  error           TEXT,
  idempotency_key TEXT NOT NULL UNIQUE,
  started_at      TEXT,
  finished_at     TEXT
);

CREATE TABLE IF NOT EXISTS approvals (
  id            TEXT PRIMARY KEY,
  tool_call_id  TEXT NOT NULL REFERENCES tool_calls(id) ON DELETE CASCADE,
  decision      TEXT NOT NULL CHECK (decision IN ('pending','approved','rejected','expired')),
  decided_at    TEXT,
  expires_at    TEXT NOT NULL,
  created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_events (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  type         TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_run ON run_events(run_id, id);

CREATE TABLE IF NOT EXISTS skills (
  slug        TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  description TEXT NOT NULL,
  path        TEXT NOT NULL,
  enabled     INTEGER NOT NULL DEFAULT 1,
  version     INTEGER NOT NULL DEFAULT 1,
  source      TEXT NOT NULL CHECK (source IN ('auto','user')),
  use_count   INTEGER NOT NULL DEFAULT 0,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_items (
  id                TEXT PRIMARY KEY,
  kind              TEXT NOT NULL CHECK (kind IN ('fact','preference','project','contact','rule')),
  text              TEXT NOT NULL,
  source_message_id TEXT,
  pinned            INTEGER NOT NULL DEFAULT 0,
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL,
  last_used_at      TEXT
);

-- >>> fts5:begin
-- FTS5 가용성은 migrate.py가 먼저 검사한다. 미지원 빌드면 이 블록 전체를 건너뛰고 앱은 LIKE 검색으로 떨어진다.
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts
  USING fts5(text, content='memory_items', content_rowid='rowid', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS memory_items_ai AFTER INSERT ON memory_items BEGIN
  INSERT INTO memory_fts(rowid, text) VALUES (new.rowid, new.text);
END;
CREATE TRIGGER IF NOT EXISTS memory_items_ad AFTER DELETE ON memory_items BEGIN
  INSERT INTO memory_fts(memory_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
END;
CREATE TRIGGER IF NOT EXISTS memory_items_au AFTER UPDATE ON memory_items BEGIN
  INSERT INTO memory_fts(memory_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
  INSERT INTO memory_fts(rowid, text) VALUES (new.rowid, new.text);
END;
-- <<< fts5:end

CREATE TABLE IF NOT EXISTS llm_usage (
  id                TEXT PRIMARY KEY,
  run_id            TEXT,
  purpose           TEXT NOT NULL DEFAULT 'chat'
                    CHECK (purpose IN ('chat','skill','memory','verify','test','compress','title','judge')),
  provider          TEXT NOT NULL,
  model             TEXT NOT NULL,
  prompt_tokens     INTEGER NOT NULL DEFAULT 0,
  completion_tokens INTEGER NOT NULL DEFAULT 0,
  cache_read_tokens  INTEGER NOT NULL DEFAULT 0,
  cache_write_tokens INTEGER NOT NULL DEFAULT 0,
  cost_usd          REAL,
  created_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
  key        TEXT PRIMARY KEY,
  value_json TEXT NOT NULL,
  updated_at TEXT NOT NULL
);


-- ══════════════════════════════════════════════════════════
-- v2 (§18 지식 베이스 / 내 자료 폴더) — 마이그레이션 0002
-- ══════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS knowledge_sources (            -- 등록한 폴더
  id          TEXT PRIMARY KEY,
  path        TEXT NOT NULL UNIQUE,                       -- 절대 경로
  alias       TEXT NOT NULL,                              -- 화면 표시 이름
  enabled     INTEGER NOT NULL DEFAULT 1,
  status      TEXT NOT NULL DEFAULT 'idle' CHECK (status IN ('idle','indexing','ready','error')),
  error       TEXT,
  last_indexed_at TEXT,
  created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_docs (               -- 파일 1개
  id          TEXT PRIMARY KEY,
  source_id   TEXT NOT NULL REFERENCES knowledge_sources(id) ON DELETE CASCADE,
  rel_path    TEXT NOT NULL,                              -- 폴더 기준 상대 경로(출처 표기용)
  title       TEXT,
  ext         TEXT NOT NULL CHECK (ext IN ('pdf','md','txt','docx','xlsx','pptx','html','htm','csv','hwpx')),
  size_bytes  INTEGER NOT NULL,
  mtime_ns    INTEGER NOT NULL,
  content_hash TEXT,
  chunk_count INTEGER NOT NULL DEFAULT 0,
  status      TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','skipped','error')),
  error       TEXT,
  indexed_at  TEXT NOT NULL,
  UNIQUE (source_id, rel_path)
);
CREATE INDEX IF NOT EXISTS idx_kb_docs_source ON knowledge_docs(source_id);

CREATE TABLE IF NOT EXISTS knowledge_chunks (             -- 문단 1개 = 검색 단위
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_id      TEXT NOT NULL REFERENCES knowledge_docs(id) ON DELETE CASCADE,
  chunk_no    INTEGER NOT NULL,                           -- 파일 안 순서(1부터)
  heading     TEXT,                                       -- 제목 경로(md) / NULL
  text        TEXT NOT NULL,
  char_count  INTEGER NOT NULL,
  embedding   BLOB,                                       -- float32 배열(없으면 NULL)
  embed_model TEXT,                                       -- 임베딩 모델 이름(바뀌면 재색인)
  UNIQUE (doc_id, chunk_no)
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON knowledge_chunks(doc_id);

-- >>> fts5:begin
CREATE VIRTUAL TABLE IF NOT EXISTS kb_chunks_fts
  USING fts5(text, content='knowledge_chunks', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS kb_chunks_ai AFTER INSERT ON knowledge_chunks BEGIN
  INSERT INTO kb_chunks_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS kb_chunks_ad AFTER DELETE ON knowledge_chunks BEGIN
  INSERT INTO kb_chunks_fts(kb_chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS kb_chunks_au AFTER UPDATE OF text ON knowledge_chunks BEGIN
  INSERT INTO kb_chunks_fts(kb_chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
  INSERT INTO kb_chunks_fts(rowid, text) VALUES (new.id, new.text);
END;
-- <<< fts5:end

-- ══════════════════════════════════════════════════════════
-- v3 (M2 파일 체크포인트 — 되돌리기) — 마이그레이션 0003
-- ══════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS file_checkpoints (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id       TEXT NOT NULL,
  tool_call_id TEXT,
  tool         TEXT NOT NULL,              -- fs_write | fs_delete
  path         TEXT NOT NULL,              -- 절대 경로
  existed      INTEGER NOT NULL,           -- 바꾸기 전에 파일이 있었나
  backup_rel   TEXT,                       -- checkpoints/ 아래 백업 파일 상대 경로(없으면 NULL)
  backup_bytes INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  restored_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_ckpt_run ON file_checkpoints(run_id);

-- ══════════════════════════════════════════════════════════
-- v4 (M2 스킬 버전 기록) — 마이그레이션 0004
-- ══════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS skill_versions (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  slug          TEXT NOT NULL,
  version       INTEGER NOT NULL,
  name          TEXT NOT NULL,
  description   TEXT NOT NULL,
  triggers_json TEXT NOT NULL DEFAULT '[]',
  body          TEXT NOT NULL,
  source        TEXT NOT NULL DEFAULT 'user',
  created_at    TEXT NOT NULL,
  UNIQUE (slug, version)
);
CREATE INDEX IF NOT EXISTS idx_skill_versions_slug ON skill_versions(slug, id);

-- ══════════════════════════════════════════════════════════
-- v5 (M2-5 대화 검색 — 메시지 FTS5) — 마이그레이션 0005
-- ══════════════════════════════════════════════════════════
-- >>> fts5:begin
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts
  USING fts5(content, content='messages', content_rowid='rowid', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
  INSERT INTO messages_fts(rowid, content) VALUES (new.rowid, new.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, content) VALUES ('delete', old.rowid, old.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE OF content ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, content) VALUES ('delete', old.rowid, old.content);
  INSERT INTO messages_fts(rowid, content) VALUES (new.rowid, new.content);
END;
-- <<< fts5:end

-- ══════════════════════════════════════════════════════════
-- v6 (M2-8 MCP 서버 연결) — 마이그레이션 0006
-- ══════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS mcp_servers (
  id              TEXT PRIMARY KEY,
  alias           TEXT NOT NULL UNIQUE,                  -- 영문 소문자 슬러그 — 도구 이름 mcp_<alias>_<도구>
  transport       TEXT NOT NULL CHECK (transport IN ('stdio','http')),
  command         TEXT,                                  -- stdio: 실행 파일
  args_json       TEXT NOT NULL DEFAULT '[]',
  url             TEXT,                                  -- http: Streamable HTTP 주소
  enabled         INTEGER NOT NULL DEFAULT 1,
  last_status     TEXT,                                  -- ok | error
  last_error      TEXT,
  last_checked_at TEXT,
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mcp_tools (
  server_id         TEXT NOT NULL REFERENCES mcp_servers(id) ON DELETE CASCADE,
  name              TEXT NOT NULL,                       -- 서버가 알려 준 도구 이름(원래 이름)
  description       TEXT,
  input_schema_json TEXT NOT NULL DEFAULT '{}',
  enabled           INTEGER NOT NULL DEFAULT 0,          -- 기본 꺼짐(사용자가 켠 도구만 모델이 쓴다)
  approval          TEXT NOT NULL DEFAULT 'write' CHECK (approval IN ('read','write')),
  discovered_at     TEXT NOT NULL,
  PRIMARY KEY (server_id, name)
);

-- ── M3-5 예약 작업(cron) — v8 ─────────────────────────────────
CREATE TABLE IF NOT EXISTS cron_jobs (
  id                 TEXT PRIMARY KEY,
  name               TEXT NOT NULL,
  prompt             TEXT NOT NULL,
  schedule           TEXT NOT NULL,                      -- 5필드 cron (설정 timezone 기준)
  mode               TEXT NOT NULL DEFAULT 'readonly' CHECK (mode IN ('readonly','autonomy')),
  max_steps          INTEGER NOT NULL DEFAULT 6,
  max_budget_seconds INTEGER NOT NULL DEFAULT 180,       -- 0 = 전역 agent.run_budget_seconds
  enabled            INTEGER NOT NULL DEFAULT 1,         -- 사용자 켜기/끄기(일시정지)
  paused             INTEGER NOT NULL DEFAULT 0,         -- 자동 일시정지(연속 실패)
  pause_reason       TEXT,                               -- 'failures' | 'user'
  session_id         TEXT REFERENCES sessions(id) ON DELETE SET NULL,  -- job 전용 대화
  next_run_at        TEXT,                               -- UTC ISO
  last_run_at        TEXT,
  last_status        TEXT,                               -- running | completed | failed | canceled | skipped
  consecutive_failures INTEGER NOT NULL DEFAULT 0,
  created_at         TEXT NOT NULL,
  updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cron_jobs_due ON cron_jobs(enabled, paused, next_run_at);

CREATE TABLE IF NOT EXISTS cron_runs (
  id             TEXT PRIMARY KEY,
  job_id         TEXT NOT NULL REFERENCES cron_jobs(id) ON DELETE CASCADE,
  run_id         TEXT REFERENCES runs(id) ON DELETE SET NULL,
  scheduled_for  TEXT NOT NULL,                          -- 예정 시각(UTC ISO)
  trigger        TEXT NOT NULL DEFAULT 'schedule' CHECK (trigger IN ('schedule','manual','catch_up')),
  status         TEXT NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued','running','completed','failed','canceled','skipped')),
  skip_reason    TEXT,                                   -- missed | overlap | busy | budget | interrupted
  started_at     TEXT,
  finished_at    TEXT,
  result_text    TEXT,                                   -- 최종 답변 앞 2,000자(또는 오류 문구)
  created_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cron_runs_job ON cron_runs(job_id, created_at);
CREATE INDEX IF NOT EXISTS idx_cron_runs_run ON cron_runs(run_id);

-- ── M3-7 첨부(이미지·파일) — v9 ─────────────────────────────
CREATE TABLE IF NOT EXISTS attachments (
  id            TEXT PRIMARY KEY,              -- att_<12hex>
  session_id    TEXT REFERENCES sessions(id) ON DELETE CASCADE,   -- 업로드 직후엔 NULL(메시지 전송 때 바인딩)
  message_id    TEXT REFERENCES messages(id) ON DELETE CASCADE,
  kind          TEXT NOT NULL CHECK (kind IN ('image','file')),
  filename      TEXT NOT NULL DEFAULT '',      -- 표시용 원본 이름(저장 경로엔 쓰지 않는다)
  mime          TEXT NOT NULL,
  bytes         INTEGER NOT NULL,
  width         INTEGER NOT NULL DEFAULT 0,
  height        INTEGER NOT NULL DEFAULT 0,
  sha256        TEXT NOT NULL DEFAULT '',
  text_content  TEXT,                          -- 파일에서 추출한 텍스트(이미지면 NULL)
  chars         INTEGER NOT NULL DEFAULT 0,
  truncated     INTEGER NOT NULL DEFAULT 0,
  created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attachments_session ON attachments(session_id, created_at);
CREATE INDEX IF NOT EXISTS idx_attachments_message ON attachments(message_id);

-- ── M4-2 자주 쓰는 프롬프트 단축어 — v10 ─────────────────────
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

-- ── M5-1 파일 이동 기록(되돌리기) — v11 ─────────────────────
CREATE TABLE IF NOT EXISTS move_batches (
  id           TEXT PRIMARY KEY,                       -- mvb_<12hex>
  run_id       TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  tool_call_id TEXT,
  created_at   TEXT NOT NULL,
  undone_at    TEXT
);
CREATE TABLE IF NOT EXISTS move_ops (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id    TEXT NOT NULL REFERENCES move_batches(id) ON DELETE CASCADE,
  seq         INTEGER NOT NULL,
  src         TEXT NOT NULL,                           -- 옮기기 전 경로
  dst         TEXT NOT NULL,                           -- 옮긴 뒤 경로
  state       TEXT NOT NULL CHECK (state IN ('pending','moved','skipped','failed')),
  error       TEXT,
  restored_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_move_ops_batch ON move_ops(batch_id);
CREATE INDEX IF NOT EXISTS idx_move_batches_run ON move_batches(run_id);
