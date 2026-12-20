"""SQLite 연결과 트랜잭션 도우미.

규칙(v1.1 §8.1): WAL, foreign_keys=ON, busy_timeout=5000, synchronous=NORMAL.
쓰기는 반드시 ``tx(conn)``(BEGIN IMMEDIATE)로 묶는다.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


def connect(db_path: Path | str) -> sqlite3.Connection:
    """SQLite 연결을 만들고 PRAGMA를 적용한다."""
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


@contextmanager
def tx(conn: sqlite3.Connection, immediate: bool = True) -> Iterator[sqlite3.Connection]:
    """쓰기 트랜잭션. 기본은 BEGIN IMMEDIATE(동시 쓰기 충돌을 미리 막는다)."""
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")
