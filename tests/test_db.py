"""SQLite 초기화·마이그레이션(schema_version) 확인 — v1.1 부록 D 스키마."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from broccoli.db.connection import connect
from broccoli.db.migrate import current_version, has_fts5, init_db

CORE_TABLES = {
    "schema_version", "sessions", "messages", "runs", "run_steps", "tool_calls",
    "approvals", "run_events", "skills", "memory_items", "llm_usage", "app_settings",
    "knowledge_sources", "knowledge_docs", "knowledge_chunks", "file_checkpoints", "skill_versions", "quick_commands",
    "move_batches", "move_ops",
}


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {r[0] for r in rows}


def _cols(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def test_fresh_init_creates_schema(tmp_path: Path):
    db = tmp_path / "data" / "broccoli.db"
    version = init_db(db)
    assert version == 13
    assert db.exists()

    conn = connect(db)
    try:
        tables = _tables(conn)
        assert CORE_TABLES <= tables
        assert current_version(conn) == 13
        # v1.1 패치 컬럼
        assert "cancel_requested" in _cols(conn, "runs")
        assert "summary" in _cols(conn, "messages")
        assert "purpose" in _cols(conn, "llm_usage")
        # PRAGMA
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_init_is_idempotent(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    assert init_db(db) == 13
    assert init_db(db) == 13  # 두 번째 호출은 아무것도 다시 만들지 않는다
    conn = connect(db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 1
    finally:
        conn.close()


def test_newer_schema_version_is_rejected(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    init_db(db)
    conn = connect(db)
    try:
        conn.execute("UPDATE schema_version SET version = 99")
    finally:
        conn.close()
    with pytest.raises(RuntimeError, match="최신"):
        init_db(db)


def test_foreign_keys_cascade(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    init_db(db)
    conn = connect(db)
    try:
        now = "2026-12-15T00:00:00+09:00"
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s1','대화',?,?)", (now, now))
        conn.execute(
            "INSERT INTO messages(id,session_id,role,content,created_at) VALUES('m1','s1','user','안녕',?)",
            (now,),
        )
        conn.execute("DELETE FROM sessions WHERE id='s1'")
        assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    finally:
        conn.close()


def test_memory_fts_triggers_and_korean_prefix(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    init_db(db)
    conn = connect(db)
    try:
        if not has_fts5(conn):
            pytest.skip("이 SQLite 빌드는 FTS5 미지원")
        now = "2026-12-15T00:00:00+09:00"
        conn.execute(
            "INSERT INTO memory_items(id,kind,text,created_at,updated_at) VALUES('m1','preference','한국어로 답해줘',?,?)",
            (now, now),
        )
        hit = lambda q: conn.execute(
            "SELECT COUNT(*) FROM memory_fts WHERE memory_fts MATCH ?", (q,)
        ).fetchone()[0]
        assert hit("한국어") == 0          # 어절 단위 토큰이라 부분은 안 잡힘
        assert hit("한국어*") == 1         # 접두 매칭은 잡힘
        conn.execute("UPDATE memory_items SET text='짧게 답해줘' WHERE id='m1'")
        assert hit("한국어*") == 0 and hit("짧게") == 1
        conn.execute("DELETE FROM memory_items WHERE id='m1'")
        assert hit("짧게") == 0
    finally:
        conn.close()


def test_llm_usage_purpose_check(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    init_db(db)
    conn = connect(db)
    try:
        now = "2026-12-15T00:00:00+09:00"
        conn.execute(
            "INSERT INTO llm_usage(id,purpose,provider,model,created_at) VALUES('u1','skill','x','m',?)", (now,)
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO llm_usage(id,purpose,provider,model,created_at) VALUES('u2','bogus','x','m',?)",
                (now,),
            )
    finally:
        conn.close()


def test_messages_fts_triggers(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    init_db(db)
    conn = connect(db)
    try:
        if not has_fts5(conn):
            pytest.skip("이 SQLite 빌드는 FTS5 미지원")
        now = "2026-12-15T00:00:00+09:00"
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s1','대화',?,?)", (now, now))
        conn.execute(
            "INSERT INTO messages(id,session_id,role,content,created_at) VALUES('m1','s1','user','브로콜리 키우는 법을 알려줘',?)",
            (now,),
        )
        hit = lambda q: conn.execute("SELECT COUNT(*) FROM messages_fts WHERE messages_fts MATCH ?", (q,)).fetchone()[0]
        assert hit("브로콜리*") == 1 and hit("없는단어*") == 0
        conn.execute("DELETE FROM messages WHERE id='m1'")
        assert hit("브로콜리*") == 0
    finally:
        conn.close()


def test_v4_to_v5_migration_backs_up_and_rebuilds_message_search(tmp_path: Path):
    db = tmp_path / "broccoli.db"
    assert init_db(db) == 13
    conn = connect(db)
    try:
        if not has_fts5(conn):
            pytest.skip("이 SQLite 빌드는 FTS5 미지원")
        for name in ("messages_ai", "messages_ad", "messages_au"):
            conn.execute(f"DROP TRIGGER IF EXISTS {name}")
        conn.execute("DROP TABLE messages_fts")
        now = "2026-12-15T00:00:00+09:00"
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s1','대화',?,?)", (now, now))
        conn.execute(
            "INSERT INTO messages(id,session_id,role,content,created_at) VALUES('m1','s1','user','예전 메시지도 검색돼야 한다',?)",
            (now,),
        )
        conn.execute("UPDATE schema_version SET version = 4")
    finally:
        conn.close()
    assert init_db(db) == 13
    assert list(db.parent.glob("broccoli.db.bak-*")), "v4→v5 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        assert current_version(conn) == 13
        assert conn.execute("SELECT COUNT(*) FROM messages_fts WHERE messages_fts MATCH ?", ('"예전"*',)).fetchone()[0] == 1
    finally:
        conn.close()


def test_v7_to_v8_adds_cron_tables_with_backup(tmp_path):
    db = tmp_path / "broccoli.db"
    assert init_db(db) == 13
    conn = connect(db)
    try:
        conn.execute("DROP TABLE cron_runs")
        conn.execute("DROP TABLE cron_jobs")
        conn.execute("UPDATE schema_version SET version = 7")
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s_keep','기존 대화','2026-12-16T00:00:00+09:00','2026-12-16T00:00:00+09:00')")
    finally:
        conn.close()
    assert init_db(db) == 13
    assert list(db.parent.glob("broccoli.db.bak-*")), "v7→v8 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        assert current_version(conn) == 13
        tables = _tables(conn)
        assert {"cron_jobs", "cron_runs"} <= tables
        assert conn.execute("SELECT COUNT(*) FROM sessions WHERE id='s_keep'").fetchone()[0] == 1
        idx = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert {"idx_cron_jobs_due", "idx_cron_runs_job", "idx_cron_runs_run"} <= idx
    finally:
        conn.close()


def test_v10_to_v11_adds_move_tables_with_backup(tmp_path: Path):
    """M5-1: v10 DB 업그레이드 — move_batches·move_ops 생성, 기존 데이터 보존, 백업 생성."""
    db = tmp_path / "broccoli.db"
    assert init_db(db) == 13
    conn = connect(db)
    try:
        conn.execute("DROP TABLE move_ops")
        conn.execute("DROP TABLE move_batches")
        conn.execute("UPDATE schema_version SET version = 10")
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s_keep','기존 대화','2026-12-17T00:00:00+09:00','2026-12-17T00:00:00+09:00')")
    finally:
        conn.close()
    assert init_db(db) == 13
    assert list(db.parent.glob("broccoli.db.bak-*")), "v10→v11 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        assert current_version(conn) == 13
        tables = _tables(conn)
        assert {"move_batches", "move_ops"} <= tables
        assert conn.execute("SELECT COUNT(*) FROM sessions WHERE id='s_keep'").fetchone()[0] == 1
        again = init_db(db)
        assert again == 13 and current_version(conn) == 13  # 멱등
    finally:
        conn.close()
