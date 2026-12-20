"""M4-2 quick_commands — 자주 쓰는 프롬프트 단축어(저장·수정·삭제·사용 횟수)."""

from __future__ import annotations

import re
import sqlite3

from ..db import repo

NAME_RE = re.compile(r"^[가-힣A-Za-z0-9_-]{1,24}$")
BODY_MAX = 4000
DESC_MAX = 80
MAX_COMMANDS = 50


class QuickCommandError(ValueError):
    """단축어 규칙 위반(사용자에게 보여 줄 한국어 메시지)."""


def _clean_name(raw) -> str:
    name = str(raw or "").strip()
    if name.startswith("/"):
        name = name[1:].strip()
    if not name:
        raise QuickCommandError("단축어 이름을 입력해 주세요.")
    if not NAME_RE.match(name):
        raise QuickCommandError("단축어 이름은 한글·영문·숫자·_·- 로 1~24자여야 해요(공백·/ 불가).")
    return name


def _clean_body(raw) -> str:
    body = str(raw or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not body:
        raise QuickCommandError("단축어 본문을 입력해 주세요.")
    if len(body) > BODY_MAX:
        raise QuickCommandError(f"단축어 본문이 너무 길어요(최대 {BODY_MAX:,}자).")
    return body


def _clean_desc(raw) -> str:
    desc = " ".join(str(raw or "").split())
    if len(desc) > DESC_MAX:
        raise QuickCommandError(f"단축어 설명이 너무 길어요(최대 {DESC_MAX}자).")
    return desc


def _public(row: sqlite3.Row | dict) -> dict:
    return {
        "id": int(row["id"]),
        "name": row["name"],
        "description": row["description"] or "",
        "body": row["body"],
        "use_count": int(row["use_count"] or 0),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_commands(conn: sqlite3.Connection) -> list[dict]:
    """자주 쓰는 순 → 이름순."""
    rows = conn.execute(
        "SELECT id, name, description, body, use_count, created_at, updated_at "
        "FROM quick_commands ORDER BY use_count DESC, name COLLATE NOCASE ASC"
    ).fetchall()
    return [_public(r) for r in rows]


def get_command(conn: sqlite3.Connection, cmd_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, name, description, body, use_count, created_at, updated_at FROM quick_commands WHERE id = ?",
        (int(cmd_id),),
    ).fetchone()
    return _public(row) if row else None


def _check_duplicate(conn: sqlite3.Connection, name: str, exclude_id: int | None = None) -> None:
    row = conn.execute(
        "SELECT id FROM quick_commands WHERE name = ? COLLATE NOCASE" + (" AND id <> ?" if exclude_id is not None else ""),
        (name, int(exclude_id)) if exclude_id is not None else (name,),
    ).fetchone()
    if row:
        raise QuickCommandError("같은 이름의 단축어가 이미 있어요.")


def create_command(conn: sqlite3.Connection, *, name, body, description="") -> dict:
    cmd_name = _clean_name(name)
    cmd_body = _clean_body(body)
    cmd_desc = _clean_desc(description)
    count = conn.execute("SELECT COUNT(*) FROM quick_commands").fetchone()[0]
    if int(count) >= MAX_COMMANDS:
        raise QuickCommandError(f"단축어는 최대 {MAX_COMMANDS}개까지 저장할 수 있어요.")
    _check_duplicate(conn, cmd_name)
    ts = repo.now_iso()
    try:
        with repo.tx(conn):
            cur = conn.execute(
                "INSERT INTO quick_commands(name, body, description, use_count, created_at, updated_at) VALUES (?,?,?,0,?,?)",
                (cmd_name, cmd_body, cmd_desc, ts, ts),
            )
    except sqlite3.IntegrityError:
        raise QuickCommandError("같은 이름의 단축어가 이미 있어요.") from None
    item = get_command(conn, int(cur.lastrowid))
    assert item is not None
    return item


def update_command(conn: sqlite3.Connection, cmd_id: int, *, name=None, body=None, description=None) -> dict | None:
    current = get_command(conn, cmd_id)
    if current is None:
        return None
    cmd_name = _clean_name(current["name"] if name is None else name)
    cmd_body = _clean_body(current["body"] if body is None else body)
    cmd_desc = _clean_desc(current["description"] if description is None else description)
    _check_duplicate(conn, cmd_name, exclude_id=int(cmd_id))
    ts = repo.now_iso()
    try:
        with repo.tx(conn):
            conn.execute(
                "UPDATE quick_commands SET name = ?, body = ?, description = ?, updated_at = ? WHERE id = ?",
                (cmd_name, cmd_body, cmd_desc, ts, int(cmd_id)),
            )
    except sqlite3.IntegrityError:
        raise QuickCommandError("같은 이름의 단축어가 이미 있어요.") from None
    return get_command(conn, cmd_id)


def delete_command(conn: sqlite3.Connection, cmd_id: int) -> bool:
    with repo.tx(conn):
        cur = conn.execute("DELETE FROM quick_commands WHERE id = ?", (int(cmd_id),))
    return cur.rowcount > 0


def mark_used(conn: sqlite3.Connection, cmd_id: int) -> dict | None:
    if get_command(conn, cmd_id) is None:
        return None
    with repo.tx(conn):
        conn.execute("UPDATE quick_commands SET use_count = use_count + 1 WHERE id = ?", (int(cmd_id),))
    return get_command(conn, cmd_id)


__all__ = ["QuickCommandError", "NAME_RE", "BODY_MAX", "DESC_MAX", "MAX_COMMANDS",
           "list_commands", "get_command", "create_command", "update_command", "delete_command", "mark_used"]
