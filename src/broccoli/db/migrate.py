"""DB 초기화·마이그레이션.

- ``schema.sql``(v1 + v2 지식 베이스)을 적용하고 ``schema_version``을 확인한다(v<SCHEMA_VERSION 이면 백업 후 마이그레이션).
- FTS5 를 지원하지 않는 SQLite 빌드에서는 ``-- >>> fts5:begin`` ~ ``-- <<< fts5:end``
  블록(memory_fts + 트리거)을 건너뛴다(앱은 LIKE 검색으로 떨어진다).
- DB가 앱보다 최신 스키마면 거부한다(자동 다운그레이드 금지).
- 앞으로 스키마가 바뀌면: 백업 → 새 마이그레이션 적용(§8.5).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from ..config import DB_FILENAME, LEGACY_DB_FILENAME, SCHEMA_VERSION
from .connection import connect, tx

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
FTS_BEGIN = "-- >>> fts5:begin"
FTS_END = "-- <<< fts5:end"


def has_fts5(conn: sqlite3.Connection) -> bool:
    """이 SQLite 빌드가 FTS5를 지원하는지 확인한다."""
    try:
        conn.execute("CREATE VIRTUAL TABLE temp.__fts5_probe USING fts5(x)")
        conn.execute("DROP TABLE temp.__fts5_probe")
        return True
    except sqlite3.OperationalError:
        return False


def _schema_sql(conn: sqlite3.Connection) -> str:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    if not has_fts5(conn):
        # fts5:begin ~ fts5:end 블록이 여러 개(memory_fts, kb_chunks_fts)일 수 있다 — 전부 걷어 낸다.
        def _drop(match: re.Match) -> str:
            inner = match.group(0)
            return "-- (FTS5 미지원 빌드: FTS 테이블·트리거 생략, 앱은 LIKE 검색)\n" if "VIRTUAL TABLE" in inner else ""

        sql = re.sub(re.escape(FTS_BEGIN) + r".*?" + re.escape(FTS_END), _drop, sql, flags=re.S)
    return sql


def current_version(conn: sqlite3.Connection) -> int:
    """schema_version 테이블의 버전. 테이블이 없으면 0."""
    try:
        row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0]) if row else 0


def _rebuild_message_fts(conn: sqlite3.Connection) -> None:
    """v5 마이그레이션: 이미 있던 메시지로 messages_fts 를 다시 채운다(FTS5 지원 빌드만)."""
    if not has_fts5(conn):
        return
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'messages_fts'").fetchone()
    if not row:
        return
    try:
        conn.execute("INSERT INTO messages_fts(messages_fts) VALUES ('rebuild')")
    except sqlite3.OperationalError:
        pass


USAGE_PURPOSES = ("chat", "skill", "memory", "verify", "test", "compress", "title", "judge")


def _ensure_usage_purposes(conn: sqlite3.Connection) -> None:
    """옛 DB의 llm_usage CHECK 에 새 purpose('compress'·'title'·'judge')를 추가한다 — 새 정의로 옮겨 담는다."""
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'llm_usage'").fetchone()
    sql = (row[0] if row else "") or ""
    if not sql or all(f"'{p}'" in sql for p in USAGE_PURPOSES):
        return
    purposes = ",".join(f"'{p}'" for p in USAGE_PURPOSES)
    conn.executescript(
        "BEGIN;\n"
        "ALTER TABLE llm_usage RENAME TO llm_usage_old;\n"
        "CREATE TABLE llm_usage (\n"
        "  id TEXT PRIMARY KEY, run_id TEXT,\n"
        f"  purpose TEXT NOT NULL DEFAULT 'chat' CHECK (purpose IN ({purposes})),\n"
        "  provider TEXT NOT NULL, model TEXT NOT NULL,\n"
        "  prompt_tokens INTEGER NOT NULL DEFAULT 0, completion_tokens INTEGER NOT NULL DEFAULT 0,\n"
        "  cost_usd REAL, created_at TEXT NOT NULL);\n"
        "INSERT INTO llm_usage(id, run_id, purpose, provider, model, prompt_tokens, completion_tokens, cost_usd, created_at) "
        "SELECT id, run_id, purpose, provider, model, prompt_tokens, completion_tokens, cost_usd, created_at FROM llm_usage_old;\n"
        "DROP TABLE llm_usage_old;\n"
        "COMMIT;\n")
    conn.execute("PRAGMA foreign_keys=ON")


def _ensure_v13_usage_cache_columns(conn: sqlite3.Connection) -> None:
    """v13: llm_usage 에 프롬프트 캐시 적중·기록 토큰 컬럼을 추가한다(기존 행은 기본값 0)."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(llm_usage)").fetchall()}
    if not cols:
        return
    if "cache_read_tokens" not in cols:
        conn.execute("ALTER TABLE llm_usage ADD COLUMN cache_read_tokens INTEGER NOT NULL DEFAULT 0")
    if "cache_write_tokens" not in cols:
        conn.execute("ALTER TABLE llm_usage ADD COLUMN cache_write_tokens INTEGER NOT NULL DEFAULT 0")


def _ensure_v9_columns(conn: sqlite3.Connection) -> None:
    """v9: runs 에 추론 강도·자율 목표 컬럼을 추가한다(있으면 건너뜀 — ALTER TABLE ADD COLUMN 은 멱등이 아니라 직접 확인)."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
    if not cols:
        return
    if "reasoning_level" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN reasoning_level TEXT")
    if "goal_mode" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN goal_mode INTEGER NOT NULL DEFAULT 0")



def migrate_legacy_db(db_path: Path | str) -> dict | None:
    """옛 DB 파일(hermes.db)을 새 이름(broccoli.db)으로 안전하게 한 번 옮긴다.

    - 새 DB 가 이미 있으면 아무것도 하지 않는다(덮어쓰기 금지).
    - SQLite backup API 로 WAL 내용까지 포함한 일관 사본을 만든 뒤 quick_check 를 통과해야 교체한다.
    - 옛 파일은 `legacy-db-backup-<시각>.db` 로 이름만 바꿔 보관하고 WAL/SHM 도 함께 옮긴다(데이터 보존).
    - 반환: {"db": 새 파일, "backup": 옛 파일 보관 경로} 또는 None.
    """
    db_path = Path(db_path)
    if db_path.name != DB_FILENAME:
        return None
    legacy = db_path.with_name(LEGACY_DB_FILENAME)
    if not legacy.is_file() or db_path.exists():
        return None
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(db_path.name + ".migrating")
    for suffix in ("", "-wal", "-shm"):
        side = Path(str(tmp) + suffix)
        if side.exists():
            side.unlink()
    source = None
    dest = None
    try:
        source = sqlite3.connect(str(legacy))
        dest = sqlite3.connect(str(tmp))
        source.backup(dest)
        ok = dest.execute("PRAGMA quick_check").fetchone()[0]
        if str(ok).lower() != "ok":
            raise RuntimeError("옛 데이터베이스가 손상돼 새 이름으로 옮기지 못했어요.")
    except Exception:
        if dest is not None:
            dest.close()
        if source is not None:
            source.close()
        for suffix in ("", "-wal", "-shm"):
            side = Path(str(tmp) + suffix)
            if side.exists():
                side.unlink()
        raise
    dest.close()
    source.close()
    os.replace(tmp, db_path)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = legacy.with_name(f"legacy-db-backup-{stamp}.db")
    n = 1
    while backup.exists():
        backup = legacy.with_name(f"legacy-db-backup-{stamp}-{n}.db")
        n += 1
    os.replace(legacy, backup)
    for suffix in ("-wal", "-shm"):
        old_side = Path(str(legacy) + suffix)
        if old_side.exists():
            os.replace(old_side, Path(str(backup) + suffix))
    return {"db": str(db_path), "backup": str(backup)}



def migrate_legacy_backup_names(db_path: Path | str) -> list[str]:
    """옛 이름으로 남은 스키마 업그레이드 백업(hermes.db.bak-*)을 새 이름(broccoli.db.bak-*)으로 바꾼다."""
    db_path = Path(db_path)
    if db_path.name != DB_FILENAME:
        return []
    folder = db_path.parent
    renamed: list[str] = []
    if not folder.is_dir():
        return renamed
    for old in sorted(folder.glob(LEGACY_DB_FILENAME + ".bak-*")):
        new = folder / (DB_FILENAME + old.name[len(LEGACY_DB_FILENAME):])
        if new.exists():
            n = 1
            while new.exists():
                new = folder / (DB_FILENAME + old.name[len(LEGACY_DB_FILENAME):] + f"-{n}")
                n += 1
        try:
            os.replace(old, new)
            renamed.append(str(new))
        except OSError:
            continue
    return renamed

def _migrate_v040_approval_mode(conn: sqlite3.Connection) -> None:
    """v0.4.0 승인 모드 마이그레이션(1회).

    - 기존 'approve' → 'smart' (v0.4.0 업그레이드 시 기본값인 smart 로 전환; 이후 설정에서 ask/yolo 변경 가능)
    - 기존 'autonomy' → 'yolo'
    - 신규 설치(설정 없음) → 'smart'
    - 'readonly' 와 이미 smart/ask/yolo 인 값은 유지
    """
    done = conn.execute("SELECT 1 FROM app_settings WHERE key = 'migrations.v040_approval_mode'").fetchone()
    if done:
        return
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'approval_mode'").fetchone()
    mode = None
    if row is not None:
        try:
            mode = json.loads(row[0])
        except (TypeError, ValueError):
            mode = None
    if row is None or mode in (None, "", "approve"):
        new_mode = "smart"
    elif mode == "autonomy":
        new_mode = "yolo"
    elif mode in ("smart", "ask", "yolo", "readonly"):
        new_mode = mode
    else:
        new_mode = "smart"
    ts = datetime.now().isoformat(timespec="seconds")
    with tx(conn):
        conn.execute(
            "INSERT INTO app_settings(key, value_json, updated_at) VALUES ('approval_mode', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
            (json.dumps(new_mode, ensure_ascii=False), ts),
        )
        conn.execute(
            "INSERT INTO app_settings(key, value_json, updated_at) VALUES ('migrations.v040_approval_mode', 'true', ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
            (ts,),
        )


_KNOWLEDGE_DOCS_V12_DDL = """
CREATE TABLE knowledge_docs_new (                         -- 파일 1개 (v12: KB 형식 확장)
  id          TEXT PRIMARY KEY,
  source_id   TEXT NOT NULL REFERENCES knowledge_sources(id) ON DELETE CASCADE,
  rel_path    TEXT NOT NULL,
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
)
"""


def _migrate_v12_kb_exts(conn: sqlite3.Connection) -> bool:
    """v11→v12: knowledge_docs.ext CHECK 제약을 새 KB 형식(docx·xlsx·pptx·html·csv·hwpx)까지 넓힌다.

    SQLite 는 CHECK 를 직접 못 바꾸므로 표를 새로 만들어 복사한다. knowledge_chunks 의 외래키
    (ON DELETE CASCADE)가 복사 중에 문단을 지우지 않도록 foreign_keys 를 잠시 끈다.
    """
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='knowledge_docs'").fetchone()
    if row is None or "'hwpx'" in str(row[0] or ""):
        return False
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        with tx(conn):
            conn.execute("DROP TABLE IF EXISTS knowledge_docs_new")
            conn.execute(_KNOWLEDGE_DOCS_V12_DDL)
            conn.execute(
                "INSERT INTO knowledge_docs_new(id, source_id, rel_path, title, ext, size_bytes, mtime_ns, "
                "content_hash, chunk_count, status, error, indexed_at) "
                "SELECT id, source_id, rel_path, title, ext, size_bytes, mtime_ns, content_hash, chunk_count, "
                "status, error, indexed_at FROM knowledge_docs")
            conn.execute("DROP TABLE knowledge_docs")
            conn.execute("ALTER TABLE knowledge_docs_new RENAME TO knowledge_docs")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_kb_docs_source ON knowledge_docs(source_id)")
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise RuntimeError("지식 베이스 표를 옮기는 중 외래키 검사에 실패했어요.")
    finally:
        conn.execute("PRAGMA foreign_keys=ON")
    return True


def init_db(db_path: Path | str) -> int:
    """DB 폴더 생성 → 스키마 준비 → 현재 스키마 버전 반환."""
    db_path = Path(db_path)
    migrate_legacy_db(db_path)
    migrate_legacy_backup_names(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        version = current_version(conn)
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"DB 스키마 버전({version})이 이 앱이 아는 버전({SCHEMA_VERSION})보다 최신입니다. "
                "더 새 버전의 브로콜리로 열어 주세요."
            )
        if version == 0:
            conn.executescript(_schema_sql(conn))
            _ensure_v9_columns(conn)
            _ensure_v13_usage_cache_columns(conn)
            _migrate_v12_kb_exts(conn)
            with tx(conn):
                conn.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION,))
            version = current_version(conn)
        elif version < SCHEMA_VERSION:
            # 스키마 변경 시: 백업 → 새 스키마 적용(IF NOT EXISTS 로 새 테이블·트리거만 추가) → 버전 기록(§8.5)
            backup = db_path.with_name(f"{db_path.name}.bak-{datetime.now():%Y%m%d-%H%M%S}")
            shutil.copy2(db_path, backup)
            conn.executescript(_schema_sql(conn))
            _ensure_usage_purposes(conn)
            _ensure_v9_columns(conn)
            _ensure_v13_usage_cache_columns(conn)
            _migrate_v12_kb_exts(conn)
            _rebuild_message_fts(conn)
            with tx(conn):
                conn.execute("UPDATE schema_version SET version = ?", (SCHEMA_VERSION,))
            version = current_version(conn)
        _migrate_v040_approval_mode(conn)
        _ensure_usage_purposes(conn)  # v0.6.2: purpose='judge' 추가(이미 있으면 no-op)
        _ensure_v13_usage_cache_columns(conn)  # v0.6.4: 캐시 토큰 컬럼(테이블 재생성 뒤에도 보장)
        return version
    finally:
        conn.close()
