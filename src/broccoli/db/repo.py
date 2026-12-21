"""테이블별 SQL 함수 모음(리포지토리). 비즈니스 규칙은 두지 않는다.

- 설정(app_settings), 대화방·메시지(sessions/messages), 실행(runs/run_events), 사용량(llm_usage) 함수.
- 시각은 모두 KST 오프셋이 붙은 ISO-8601 문자열(§9.0).
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .connection import connect, tx
from .migrate import current_version

KST = timezone(timedelta(hours=9))
TERMINAL_RUN_STATUSES = ("completed", "failed", "canceled")
TAKEOVER_TIMEOUT_S = 600   # M5-2: 브라우저 직접 조작(takeover) 대기 상한(초)
WAITING_RUN_STATUSES = ("waiting_approval", "waiting_input")


def now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _row(row: sqlite3.Row | tuple | None) -> dict | None:
    if row is None:
        return None
    return dict(row) if isinstance(row, sqlite3.Row) else dict(row)


def ping(db_path: Path) -> bool:
    """DB에 접속해 한 줄 읽어 본다."""
    conn = connect(db_path)
    try:
        return conn.execute("SELECT 1").fetchone()[0] == 1
    finally:
        conn.close()


def schema_version(db_path: Path) -> int:
    conn = connect(db_path)
    try:
        return current_version(conn)
    finally:
        conn.close()


# ── 설정(app_settings) ─────────────────────────────────────
def get_setting(conn: sqlite3.Connection, key: str, default=None):
    """app_settings 의 JSON 값. 없거나 깨졌으면 default."""
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value_json"] if isinstance(row, sqlite3.Row) else row[0])
    except (TypeError, ValueError):
        return default


def set_setting(conn: sqlite3.Connection, key: str, value) -> None:
    """app_settings 저장(없으면 추가)."""
    payload = json.dumps(value, ensure_ascii=False)
    with tx(conn):
        conn.execute(
            "INSERT INTO app_settings(key, value_json, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
            (key, payload, now_iso()),
        )



def set_settings_bulk(conn: sqlite3.Connection, updates: dict) -> None:
    """여러 설정을 한 트랜잭션으로 저장한다(하나라도 실패하면 전부 롤백)."""
    if not updates:
        return
    ts = now_iso()
    with tx(conn):
        for key, value in updates.items():
            conn.execute(
                "INSERT INTO app_settings(key, value_json, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
                (key, json.dumps(value, ensure_ascii=False), ts),
            )


def all_settings(conn: sqlite3.Connection) -> dict:
    rows = conn.execute("SELECT key, value_json FROM app_settings ORDER BY key").fetchall()
    out: dict = {}
    for row in rows:
        try:
            out[row["key"]] = json.loads(row["value_json"])
        except (TypeError, ValueError):
            continue
    return out


# ── 대화방·메시지 ───────────────────────────────────────────
def create_session(conn: sqlite3.Connection, title: str = "새 대화") -> dict:
    sid = new_id("s")
    ts = now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO sessions(id, title, created_at, updated_at, archived) VALUES (?,?,?,?,0)",
            (sid, (title or "새 대화").strip()[:80] or "새 대화", ts, ts),
        )
    return {"id": sid, "title": title, "created_at": ts, "updated_at": ts}


def get_session(conn: sqlite3.Connection, session_id: str) -> dict | None:
    return _row(conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone())


def list_sessions(conn: sqlite3.Connection, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT s.id, s.title, s.created_at, s.updated_at, s.archived, "
        "  (SELECT m.content FROM messages m WHERE m.session_id = s.id ORDER BY m.created_at DESC, m.rowid DESC LIMIT 1) AS last_message "
        "FROM sessions s WHERE s.archived = 0 ORDER BY s.updated_at DESC, s.rowid DESC LIMIT ?",
        (max(1, min(int(limit), 200)),),
    ).fetchall()
    out = []
    for row in rows:
        item = _row(row)
        if item.get("last_message"):
            item["last_message"] = str(item["last_message"])[:120]
        out.append(item)
    return out


def update_session(conn: sqlite3.Connection, session_id: str, *, title: str | None = None,
                   archived: bool | None = None) -> bool:
    sets, params = [], []
    if title is not None:
        sets.append("title = ?")
        params.append(title.strip()[:80] or "새 대화")
    if archived is not None:
        sets.append("archived = ?")
        params.append(1 if archived else 0)
    if not sets:
        return False
    sets.append("updated_at = ?")
    params.append(now_iso())
    params.append(session_id)
    with tx(conn):
        cur = conn.execute(f"UPDATE sessions SET {', '.join(sets)} WHERE id = ?", params)
    return cur.rowcount > 0


def delete_session(conn: sqlite3.Connection, session_id: str) -> bool:
    with tx(conn):
        cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return cur.rowcount > 0


def touch_session(conn: sqlite3.Connection, session_id: str) -> None:
    with tx(conn):
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now_iso(), session_id))


def add_message(conn: sqlite3.Connection, session_id: str, role: str, content: str,
                run_id: str | None = None) -> dict:
    mid = new_id("m")
    ts = now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO messages(id, session_id, role, content, run_id, created_at) VALUES (?,?,?,?,?,?)",
            (mid, session_id, role, str(content), run_id, ts),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (ts, session_id))
    return {"id": mid, "session_id": session_id, "role": role, "content": content, "run_id": run_id, "created_at": ts}


def list_messages(conn: sqlite3.Connection, session_id: str, limit: int = 200) -> list[dict]:
    """오래된 순. 최근 limit 개만."""
    rows = conn.execute(
        "SELECT id, role, content, run_id, created_at FROM ("
        "  SELECT id, role, content, run_id, created_at, rowid AS rid FROM messages "
        "  WHERE session_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?"
        ") ORDER BY created_at ASC, rid ASC",
        (session_id, max(1, min(int(limit), 500))),
    ).fetchall()
    return [_row(r) for r in rows]


# ── 실행(runs · run_events) ──────────────────────────────────
_RUN_UPDATE_COLUMNS = {
    "status", "step_no", "stop_reason", "resume_kind", "pending_tool_call_id",
    "pending_question", "cancel_requested", "error", "max_steps",
}


# ── 대화 검색 (M2-5, §10) ───────────────────────────────────
def _like_pattern(text: str) -> str:
    """LIKE 부분 일치 패턴 — %, _, \\ 는 글자 그대로 찾도록 이스케이프한다(ESCAPE '\\')."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return "%" + escaped + "%"


def _search_snippet(text: str, tokens: list[str], width: int = 70) -> str:
    """일치한 곳 주변을 잘라 보여 준다(앞뒤에 …)."""
    body = (text or "").replace("\r", "").replace("\n", " ")
    low = body.lower()
    for tok in tokens:
        pos = low.find(tok.lower())
        if pos >= 0:
            start = max(0, pos - 24)
            end = min(len(body), pos + len(tok) + width)
            piece = body[start:end].strip()
            return ("…" if start > 0 else "") + piece + ("…" if end < len(body) else "")
    return body[:width] + ("…" if len(body) > width else "")


def search_conversations(conn: sqlite3.Connection, query: str, limit: int = 20) -> list[dict]:
    """대화 검색 — 제목 일치(앞) + 메시지 내용 일치(FTS5 접두 매칭, 실패·빈 결과면 LIKE).

    결과 항목: session_id, title, updated_at, matched('title'|'message'), role, message_id, snippet, created_at
    """
    limit = max(1, min(int(limit), 50))
    q = (query or "").strip()
    tokens = [t for t in re.split(r"\s+", q) if t][:8]
    if not tokens:
        return []
    results: list[dict] = []

    # 1) 제목 일치
    for row in conn.execute(
        "SELECT id, title, updated_at FROM sessions WHERE archived = 0 AND title LIKE ? ESCAPE '\\' "
        "ORDER BY updated_at DESC, rowid DESC LIMIT ?",
        (_like_pattern(q), limit),
    ).fetchall():
        results.append({
            "session_id": row["id"], "title": row["title"], "updated_at": row["updated_at"],
            "matched": "title", "role": None, "message_id": None, "snippet": "", "created_at": row["updated_at"],
        })

    # 2) 메시지 내용 일치 — FTS5 우선, 실패·0건이면 LIKE 로 떨어진다
    match = " AND ".join('"' + tok.replace('"', '""') + '"*' for tok in tokens)
    rows = []
    try:
        rows = conn.execute(
            "SELECT m.id AS message_id, m.session_id, m.role, m.content, m.created_at, s.title AS title, "
            "       s.updated_at AS updated_at "
            "FROM messages m JOIN sessions s ON s.id = m.session_id "
            "JOIN messages_fts f ON f.rowid = m.rowid "
            "WHERE s.archived = 0 AND messages_fts MATCH ? "
            "ORDER BY m.rowid DESC LIMIT ?",
            (match, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    if not rows:
        clause = " AND ".join(["(m.content LIKE ? ESCAPE '\\')"] * len(tokens))
        rows = conn.execute(
            "SELECT m.id AS message_id, m.session_id, m.role, m.content, m.created_at, s.title AS title, "
            "       s.updated_at AS updated_at "
            "FROM messages m JOIN sessions s ON s.id = m.session_id "
            "WHERE s.archived = 0 AND " + clause + " ORDER BY m.rowid DESC LIMIT ?",
            (*[_like_pattern(tok) for tok in tokens], limit),
        ).fetchall()
    for row in rows:
        if len(results) >= limit:
            break
        results.append({
            "session_id": row["session_id"], "title": row["title"], "updated_at": row["updated_at"],
            "matched": "message", "role": row["role"], "message_id": row["message_id"],
            "snippet": _search_snippet(row["content"], tokens), "created_at": row["created_at"],
        })
    return results[:limit]


def create_run(conn: sqlite3.Connection, session_id: str, goal: str, *,
               max_steps: int = 12, status: str = "queued",
               reasoning_level: str | None = None, goal_mode: bool = False) -> dict:
    rid = new_id("r")
    ts = now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO runs(id, session_id, goal, status, step_no, max_steps, reasoning_level, goal_mode, created_at, updated_at) "
            "VALUES (?,?,?,?,0,?,?,?,?,?)",
            (rid, session_id, str(goal)[:4000], status, int(max_steps), reasoning_level, 1 if goal_mode else 0, ts, ts),
        )
    return get_run(conn, rid)


def get_run(conn: sqlite3.Connection, run_id: str) -> dict | None:
    return _row(conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone())


def update_run(conn: sqlite3.Connection, run_id: str, **fields) -> bool:
    sets, params = [], []
    for key, value in fields.items():
        if key not in _RUN_UPDATE_COLUMNS:
            raise ValueError(f"runs.{key} 는 바꿀 수 없습니다.")
        sets.append(f"{key} = ?")
        params.append(value)
    if not sets:
        return False
    sets.append("updated_at = ?")
    params.append(now_iso())
    params.append(run_id)
    with tx(conn):
        cur = conn.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id = ?", params)
    return cur.rowcount > 0



def transition_run(conn: sqlite3.Connection, run_id: str, from_status: str, to_status: str, **fields) -> bool:
    """run 상태를 `from_status` → `to_status` 로 조건부 전이한다(동시 요청 중 승자 1명만 True)."""
    sets, params = ["status = ?"], [to_status]
    for key, value in fields.items():
        if key not in _RUN_UPDATE_COLUMNS or key == "status":
            raise ValueError(f"runs.{key} 는 전이 필드로 쓸 수 없습니다.")
        sets.append(f"{key} = ?")
        params.append(value)
    sets.append("updated_at = ?")
    params.append(now_iso())
    params.extend([run_id, from_status])
    with tx(conn):
        cur = conn.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id = ? AND status = ?", params)
    return cur.rowcount > 0


def add_event(conn: sqlite3.Connection, run_id: str, event_type: str, data: dict | None = None) -> int:
    with tx(conn):
        cur = conn.execute(
            "INSERT INTO run_events(run_id, type, payload_json, created_at) VALUES (?,?,?,?)",
            (run_id, event_type, json.dumps(data or {}, ensure_ascii=False), now_iso()),
        )
    return int(cur.lastrowid)


def list_events(conn: sqlite3.Connection, run_id: str, after_id: int = 0, limit: int = 500) -> list[dict]:
    rows = conn.execute(
        "SELECT id, type, payload_json, created_at FROM run_events WHERE run_id = ? AND id > ? ORDER BY id ASC LIMIT ?",
        (run_id, int(after_id), max(1, min(int(limit), 1000))),
    ).fetchall()
    out = []
    for row in rows:
        item = _row(row)
        try:
            item["data"] = json.loads(item.pop("payload_json") or "{}")
        except ValueError:
            item["data"] = {}
        out.append(item)
    return out


def latest_event_id(conn: sqlite3.Connection, run_id: str) -> int:
    row = conn.execute("SELECT COALESCE(MAX(id), 0) AS mid FROM run_events WHERE run_id = ?", (run_id,)).fetchone()
    return int(row["mid"] or 0) if row is not None else 0


def latest_input_card_event(conn: sqlite3.Connection, run_id: str) -> dict | None:
    """v0.5.6: waiting_input 카드(조작 요청·보안 로그인·질문·폴더 허용)의 마지막 이벤트 — 재접속 replay 필터용."""
    row = conn.execute(
        "SELECT id, type FROM run_events WHERE run_id = ? "
        "AND type IN ('browser_takeover', 'browser_login', 'question', 'allow_folder') "
        "ORDER BY id DESC LIMIT 1",
        (run_id,),
    ).fetchone()
    return _row(row) if row is not None else None


def list_session_events(conn: sqlite3.Connection, session_id: str, types: tuple[str, ...] = ("skill_updated",),
                        limit: int = 200) -> list[dict]:
    """세션 안 모든 실행의 특정 타입 이벤트(오래된 순) — M3-8: 다시 열어도 스킬 향상 노트를 재생한다."""
    kinds = tuple(str(t) for t in types if str(t))
    if not kinds:
        return []
    marks = ",".join("?" * len(kinds))
    rows = conn.execute(
        "SELECT e.id, e.run_id, e.type, e.payload_json, e.created_at FROM run_events e "
        "JOIN runs r ON r.id = e.run_id "
        f"WHERE r.session_id = ? AND e.type IN ({marks}) ORDER BY e.id ASC LIMIT ?",
        (session_id, *kinds, max(1, min(int(limit), 500))),
    ).fetchall()
    out = []
    for row in rows:
        item = _row(row)
        try:
            item["data"] = json.loads(item.pop("payload_json") or "{}")
        except ValueError:
            item["data"] = {}
        out.append(item)
    return out


def list_session_tool_events(conn: sqlite3.Connection, session_id: str, *, limit: int = 500) -> list[dict]:
    """M4-2 D7: 세션 안 모든 실행의 도구 단계(step)·스킬 사용(skill_used) 이벤트 — 칩 그룹 재생용(오래된 순)."""
    rows = conn.execute(
        "SELECT e.id, e.run_id, e.type, e.payload_json, e.created_at FROM run_events e "
        "JOIN runs r ON r.id = e.run_id "
        "WHERE r.session_id = ? AND e.type IN ('step','skill_used','browser_shot') ORDER BY e.id ASC LIMIT ?",
        (session_id, max(1, min(int(limit), 1000))),
    ).fetchall()
    out = []
    for row in rows:
        item = _row(row)
        try:
            item["data"] = json.loads(item.pop("payload_json") or "{}")
        except ValueError:
            item["data"] = {}
        out.append(item)
    return out


def usage_for_run(conn: sqlite3.Connection, run_id: str | None) -> dict | None:
    """실행 1건의 토큰·비용 합계(M3-11 S7 답변 아래 표시용). 기록이 없으면 None."""
    if not run_id:
        return None
    row = conn.execute(
        "SELECT COUNT(*) AS calls, COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens, "
        "COALESCE(SUM(completion_tokens), 0) AS completion_tokens, "
        "COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens, "
        "COALESCE(SUM(cache_write_tokens), 0) AS cache_write_tokens, "
        "COALESCE(SUM(cost_usd), 0.0) AS cost_usd, "
        "COALESCE(SUM(CASE WHEN cost_usd IS NOT NULL THEN 1 ELSE 0 END), 0) AS priced_calls "
        "FROM llm_usage WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    if row is None or int(row["calls"] or 0) == 0:
        return None
    priced = int(row["priced_calls"] or 0)
    return {
        "calls": int(row["calls"]),
        "prompt_tokens": int(row["prompt_tokens"] or 0),
        "completion_tokens": int(row["completion_tokens"] or 0),
        "cache_read_tokens": int(row["cache_read_tokens"] or 0),
        "cache_write_tokens": int(row["cache_write_tokens"] or 0),
        "cost_usd": round(float(row["cost_usd"] or 0.0), 8) if priced > 0 else None,
        "priced_calls": priced,
    }


# ── 사용량(llm_usage) ────────────────────────────────────────
def record_usage(conn: sqlite3.Connection, *, run_id: str | None, purpose: str, provider: str,
                 model: str, prompt_tokens: int, completion_tokens: int,
                 cost_usd: float | None, cache_read_tokens: int = 0,
                 cache_write_tokens: int = 0) -> str:
    uid = new_id("u")
    with tx(conn):
        conn.execute(
            "INSERT INTO llm_usage(id, run_id, purpose, provider, model, prompt_tokens, completion_tokens, "
            "cache_read_tokens, cache_write_tokens, cost_usd, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (uid, run_id, purpose, provider, model, int(prompt_tokens or 0), int(completion_tokens or 0),
             max(0, int(cache_read_tokens or 0)), max(0, int(cache_write_tokens or 0)), cost_usd, now_iso()),
        )
    return uid


__all__ = [
    "KST", "TERMINAL_RUN_STATUSES", "WAITING_RUN_STATUSES", "now_iso", "new_id",
    "connect", "tx", "ping", "schema_version",
    "get_setting", "set_setting", "all_settings",
    "create_session", "get_session", "list_sessions", "update_session", "delete_session", "touch_session",
    "add_message", "list_messages",
    "create_run", "get_run", "update_run", "add_event", "list_events", "list_session_tool_events",
    "record_usage",
    "list_tool_calls", "list_session_tool_calls", "expire_stale", "latest_event_id", "latest_input_card_event",
    # M3-7 첨부
    "add_attachment", "get_attachment", "list_attachments", "attachments_for_messages",
    "bind_attachments", "pending_attachments_before", "delete_attachment_rows", "all_attachment_rows",
]


# ── 첨부(attachments) — M3-7 ─────────────────────────────────
_ATTACHMENT_PUBLIC = ("id", "session_id", "message_id", "kind", "filename", "mime", "bytes",
                      "width", "height", "sha256", "chars", "truncated", "created_at")


def _attachment_row(row, *, with_text: bool = False) -> dict | None:
    item = _row(row)
    if item is None:
        return None
    if not with_text:
        item.pop("text_content", None)
    return item


def add_attachment(conn: sqlite3.Connection, *, att_id: str, kind: str, filename: str, mime: str,
                   nbytes: int, width: int = 0, height: int = 0, sha256: str = "",
                   text_content: str | None = None, chars: int = 0, truncated: bool = False,
                   created_at: str | None = None) -> dict:
    ts = created_at or now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO attachments(id, session_id, message_id, kind, filename, mime, bytes, width, height, "
            "  sha256, text_content, chars, truncated, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (att_id, None, None, kind, filename, mime, int(nbytes), int(width or 0), int(height or 0),
             sha256, text_content, int(chars or 0), 1 if truncated else 0, ts),
        )
    return get_attachment(conn, att_id)


def get_attachment(conn: sqlite3.Connection, att_id: str, *, with_text: bool = False) -> dict | None:
    row = conn.execute("SELECT * FROM attachments WHERE id = ?", (att_id,)).fetchone()
    return _attachment_row(row, with_text=with_text)


def list_attachments(conn: sqlite3.Connection, session_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM attachments WHERE session_id = ? ORDER BY created_at ASC, rowid ASC", (session_id,)
    ).fetchall()
    return [_attachment_row(r) for r in rows]


def attachments_for_messages(conn: sqlite3.Connection, message_ids: list[str]) -> dict[str, list[dict]]:
    """{message_id: [첨부…]} — text_content 포함(LLM 메시지 조립용). N+1 방지."""
    out: dict[str, list[dict]] = {}
    ids = [str(m) for m in message_ids if m]
    if not ids:
        return out
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT * FROM attachments WHERE message_id IN ({marks}) ORDER BY created_at ASC, rowid ASC", ids
    ).fetchall()
    for row in rows:
        item = _row(row)
        out.setdefault(item["message_id"], []).append(item)
    return out


def bind_attachments(conn: sqlite3.Connection, att_ids: list[str], session_id: str, message_id: str) -> int:
    """업로드만 된 첨부를 메시지에 묶는다(이미 묶였거나 없으면 조용히 건너뜀 — 호출 전에 검증할 것)."""
    ids = [str(a) for a in att_ids if a]
    if not ids:
        return 0
    marks = ",".join("?" for _ in ids)
    with tx(conn):
        cur = conn.execute(
            f"UPDATE attachments SET session_id = ?, message_id = ? WHERE id IN ({marks}) AND message_id IS NULL",
            (session_id, message_id, *ids),
        )
    return cur.rowcount


def pending_attachments_before(conn: sqlite3.Connection, cutoff_iso: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM attachments WHERE message_id IS NULL AND created_at <= ?", (cutoff_iso,)
    ).fetchall()
    return [_attachment_row(r) for r in rows]


def delete_attachment_rows(conn: sqlite3.Connection, att_ids: list[str]) -> int:
    ids = [str(a) for a in att_ids if a]
    if not ids:
        return 0
    marks = ",".join("?" for _ in ids)
    with tx(conn):
        cur = conn.execute(f"DELETE FROM attachments WHERE id IN ({marks})", ids)
    return cur.rowcount


def all_attachment_rows(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM attachments ORDER BY created_at ASC, rowid ASC").fetchall()
    return [_attachment_row(r) for r in rows]


# ── 도구 호출·승인·단계(run_steps · tool_calls · approvals) ──────────
def tool_call_idempotency_key(run_id: str, step_no: int, tool: str, suffix: str = "") -> str:
    """도구 호출 1회를 유일하게 표시하는 키(멱등 키, §8.4).

    suffix 는 M4-4 병렬 tool_batch 에서 같은 스텝에 같은 도구가 여러 번 불릴 때만 쓴다(예: b0, b1).
    """
    base = f"{run_id}:{step_no}:{tool}"
    return f"{base}:{suffix}" if suffix else base


def add_tool_call(conn: sqlite3.Connection, run_id: str, step_no: int, tool: str, args: dict,
                  args_hash: str, status: str = "running", key_suffix: str = "") -> dict:
    cid = new_id("tc")
    ts = now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO tool_calls(id, run_id, step_no, tool, args_json, args_hash, status, idempotency_key, started_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (cid, run_id, int(step_no), tool, json.dumps(args or {}, ensure_ascii=False), args_hash, status,
             tool_call_idempotency_key(run_id, step_no, tool, key_suffix), ts if status == "running" else None),
        )
    return get_tool_call(conn, cid)


def _decode_tool_call(row) -> dict | None:
    item = _row(row)
    if item is None:
        return None
    try:
        item["args"] = json.loads(item.get("args_json") or "{}")
    except ValueError:
        item["args"] = {}
    if item.get("output_json"):
        try:
            item["output"] = json.loads(item["output_json"])
        except ValueError:
            item["output"] = None
    else:
        item["output"] = None
    return item


def get_tool_call(conn: sqlite3.Connection, call_id: str) -> dict | None:
    return _decode_tool_call(conn.execute("SELECT * FROM tool_calls WHERE id = ?", (call_id,)).fetchone())


def update_tool_call(conn: sqlite3.Connection, call_id: str, **fields) -> bool:
    allowed = {"status", "output_json", "error", "started_at", "finished_at"}
    sets, params = [], []
    for key, value in fields.items():
        if key not in allowed:
            raise ValueError(f"tool_calls.{key} 는 바꿀 수 없습니다.")
        sets.append(f"{key} = ?")
        params.append(value)
    if not sets:
        return False
    params.append(call_id)
    with tx(conn):
        cur = conn.execute(f"UPDATE tool_calls SET {', '.join(sets)} WHERE id = ?", params)
    return cur.rowcount > 0


def create_approval(conn: sqlite3.Connection, tool_call_id: str, expires_at: str) -> dict:
    aid = new_id("ap")
    with tx(conn):
        conn.execute(
            "INSERT INTO approvals(id, tool_call_id, decision, expires_at, created_at) VALUES (?,?,?,?,?)",
            (aid, tool_call_id, "pending", expires_at, now_iso()),
        )
    return get_approval(conn, aid)


def get_approval(conn: sqlite3.Connection, approval_id: str) -> dict | None:
    return _row(conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone())


def latest_approval(conn: sqlite3.Connection, tool_call_id: str) -> dict | None:
    return _row(conn.execute(
        "SELECT * FROM approvals WHERE tool_call_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (tool_call_id,)
    ).fetchone())


def approval_decisions_for_run(conn: sqlite3.Connection, run_id: str) -> dict[str, str]:
    """run 에 속한 승인들의 처리 상태(approval_id → decision) — 화면 재접속 시 이미 처리된 승인 카드를 다시 그리지 않기 위해."""
    rows = conn.execute(
        "SELECT a.id, a.decision FROM approvals a JOIN tool_calls t ON t.id = a.tool_call_id "
        "WHERE t.run_id = ? ORDER BY a.created_at ASC",
        (run_id,),
    ).fetchall()
    return {str(r["id"]): str(r["decision"]) for r in rows}


def decide_approval(conn: sqlite3.Connection, approval_id: str, decision: str) -> bool:
    with tx(conn):
        cur = conn.execute(
            "UPDATE approvals SET decision = ?, decided_at = ? WHERE id = ? AND decision = 'pending'",
            (decision, now_iso(), approval_id),
        )
    return cur.rowcount > 0


def upsert_run_step(conn: sqlite3.Connection, run_id: str, step_no: int, plan_json: str,
                    observation: str | None) -> None:
    with tx(conn):
        conn.execute(
            "INSERT INTO run_steps(id, run_id, step_no, plan_json, observation, created_at) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(run_id, step_no) DO UPDATE SET plan_json = excluded.plan_json, observation = excluded.observation",
            (new_id("st"), run_id, int(step_no), plan_json, observation, now_iso()),
        )


def get_run_step(conn: sqlite3.Connection, run_id: str, step_no: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM run_steps WHERE run_id = ? AND step_no = ?", (run_id, int(step_no))).fetchone())


def list_run_steps(conn: sqlite3.Connection, run_id: str) -> list[dict]:
    rows = conn.execute("SELECT * FROM run_steps WHERE run_id = ? ORDER BY step_no ASC", (run_id,)).fetchall()
    return [_row(r) for r in rows]


def _int_setting(conn: sqlite3.Connection, key: str, default: int) -> int:
    """숫자 설정 읽기 — 없거나 이상한 값이면 default."""
    value = get_setting(conn, key, default)
    if isinstance(value, bool) or value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def expire_stale(conn: sqlite3.Connection, now: str | None = None) -> int:
    """housekeeping — ① TTL 이 지난 pending 승인을 expired 로 닫고, ② 답 없는 질문(waiting_input)을 정리한다.

    - ①은 그 실행을 canceled(approval_expired) 로 끝낸다.
    - ②는 `agent.clarify_timeout`(초, 기본 90, 0 = 끄기)이 지난 waiting_input 실행을
      canceled(clarify_timeout) 로 끝내고 안내 이벤트를 남긴다. 타이머 스레드 없이 이 함수를
      부르는 곳(라우트·runner)에서 지연 정리된다.
    """
    now = now or now_iso()
    rows = conn.execute(
        "SELECT a.id AS approval_id, a.tool_call_id, t.run_id FROM approvals a "
        "JOIN tool_calls t ON t.id = a.tool_call_id "
        "WHERE a.decision = 'pending' AND a.expires_at <= ?",
        (now,),
    ).fetchall()
    count = 0
    for row in rows:
        with tx(conn):
            conn.execute("UPDATE approvals SET decision = 'expired', decided_at = ? WHERE id = ? AND decision = 'pending'",
                         (now, row["approval_id"]))
            conn.execute("UPDATE tool_calls SET status = 'canceled', finished_at = ? WHERE id = ? AND status = 'waiting_approval'",
                         (now, row["tool_call_id"]))
        run = get_run(conn, row["run_id"])
        if run and run["status"] == "waiting_approval":
            update_run(conn, row["run_id"], status="canceled", stop_reason="approval_expired", pending_tool_call_id=None)
            add_event(conn, row["run_id"], "done", {"status": "canceled"})
        count += 1

    # ② 질문 카드 만료(clarify_timeout) — M5-2: 브라우저 takeover 대기(browser_takeover 스텝)는 별도 600초
    try:
        timeout_s = _int_setting(conn, "agent.clarify_timeout", 90)
    except sqlite3.Error:
        timeout_s = 0
    try:
        now_dt = datetime.fromisoformat(now)
    except ValueError:
        now_dt = None
    if now_dt is not None:
        waiting_rows = conn.execute(
            "SELECT id, updated_at FROM runs WHERE status = 'waiting_input'").fetchall()
        for row in waiting_rows:
            takeover = False
            try:
                rr = conn.execute("SELECT step_no FROM runs WHERE id = ?", (row["id"],)).fetchone()
                step_no = int(rr["step_no"] or 0) if rr is not None else 0
                if step_no > 0:
                    prow = conn.execute(
                        "SELECT plan_json FROM run_steps WHERE run_id = ? AND step_no = ?",
                        (row["id"], step_no - 1)).fetchone()
                    plan = json.loads((prow["plan_json"] if prow is not None else "") or "{}")
                    takeover = isinstance(plan, dict) and plan.get("tool") == "browser_takeover"
            except (sqlite3.Error, ValueError, TypeError):
                takeover = False
            limit = TAKEOVER_TIMEOUT_S if takeover else timeout_s
            if limit <= 0:
                continue
            try:
                updated = datetime.fromisoformat(str(row["updated_at"] or ""))
            except ValueError:
                continue
            if (now_dt - updated).total_seconds() < limit:
                continue
            reason_code = "takeover_timeout" if takeover else "clarify_timeout"
            notice = ("브라우저 조작 대기가 길어져 이번 실행을 정리했어요." if takeover
                      else "질문에 답이 없어 이번 실행을 정리했어요.")
            with tx(conn):
                cur = conn.execute(
                    "UPDATE runs SET status = 'canceled', stop_reason = ?, pending_question = NULL, "
                    "updated_at = ? WHERE id = ? AND status = 'waiting_input'",
                    (reason_code, now, row["id"]),
                )
            if cur.rowcount:
                add_event(conn, row["id"], "notice", {"text": notice})
                add_event(conn, row["id"], "done", {"status": "canceled"})
                count += 1
    return count


def list_tool_calls(conn: sqlite3.Connection, run_id: str) -> list[dict]:
    """한 실행의 도구 호출 기록(시간순) — 반복 가드·검증 판정이 기록만으로 계산되게 한다."""
    rows = conn.execute(
        "SELECT * FROM tool_calls WHERE run_id = ? ORDER BY step_no ASC, rowid ASC", (run_id,)
    ).fetchall()
    return [_decode_tool_call(r) for r in rows]


def list_session_tool_calls(conn: sqlite3.Connection, session_id: str, *, tools: tuple[str, ...] = (),
                            limit: int = 30) -> list[dict]:
    """한 대화 세션의 최근 도구 호출 기록(최신순) — 이전 턴의 OCR 원문 확인 등에 쓴다."""
    params: list = [str(session_id or "")]
    sql = ("SELECT tc.* FROM tool_calls tc JOIN runs r ON r.id = tc.run_id "
           "WHERE r.session_id = ? AND tc.status = 'succeeded'")
    if tools:
        sql += " AND tc.tool IN (" + ",".join("?" for _ in tools) + ")"
        params.extend(tools)
    sql += " ORDER BY tc.rowid DESC LIMIT ?"
    params.append(max(1, int(limit)))
    rows = conn.execute(sql, params).fetchall()
    return [_decode_tool_call(r) for r in rows]


def get_tool_call_by_key(conn: sqlite3.Connection, idempotency_key: str) -> dict | None:
    return _decode_tool_call(conn.execute("SELECT * FROM tool_calls WHERE idempotency_key = ?", (idempotency_key,)).fetchone())


# ── M5-1 파일 이동 기록(되돌리기) — move_batches / move_ops ─────────────
def create_move_batch(conn: sqlite3.Connection, run_id: str, tool_call_id: str | None = None) -> dict:
    bid = new_id("mvb")
    now = now_iso()
    with tx(conn):
        conn.execute(
            "INSERT INTO move_batches(id, run_id, tool_call_id, created_at) VALUES (?,?,?,?)",
            (bid, str(run_id or ""), tool_call_id or None, now),
        )
    return get_move_batch(conn, bid) or {"id": bid, "run_id": str(run_id or ""), "created_at": now, "undone_at": None}


def get_move_batch(conn: sqlite3.Connection, batch_id: str) -> dict | None:
    return _row(conn.execute("SELECT * FROM move_batches WHERE id = ?", (batch_id,)).fetchone())


def add_move_op(conn: sqlite3.Connection, batch_id: str, seq: int, src: str, dst: str, *,
                state: str = "pending", error: str | None = None) -> dict:
    with tx(conn):
        cur = conn.execute(
            "INSERT INTO move_ops(batch_id, seq, src, dst, state, error) VALUES (?,?,?,?,?,?)",
            (batch_id, int(seq), str(src), str(dst), state, error),
        )
        op_id = cur.lastrowid
    return get_move_op(conn, int(op_id)) or {"id": op_id, "batch_id": batch_id, "seq": int(seq), "src": src, "dst": dst,
                                             "state": state, "error": error, "restored_at": None}


def get_move_op(conn: sqlite3.Connection, op_id: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM move_ops WHERE id = ?", (op_id,)).fetchone())


def update_move_op(conn: sqlite3.Connection, op_id: int, **fields) -> bool:
    allowed = {"dst", "state", "error", "restored_at"}
    sets, params = [], []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            params.append(value)
    if not sets:
        return False
    params.append(int(op_id))
    with tx(conn):
        cur = conn.execute(f"UPDATE move_ops SET {', '.join(sets)} WHERE id = ?", params)
    return cur.rowcount > 0


def list_move_ops(conn: sqlite3.Connection, batch_id: str) -> list[dict]:
    rows = conn.execute("SELECT * FROM move_ops WHERE batch_id = ? ORDER BY seq ASC, id ASC", (batch_id,)).fetchall()
    return [dict(r) for r in rows]


def list_move_batches_for_run(conn: sqlite3.Connection, run_id: str, *, only_pending: bool = True) -> list[dict]:
    sql = "SELECT * FROM move_batches WHERE run_id = ?"
    if only_pending:
        sql += " AND undone_at IS NULL"
    sql += " ORDER BY created_at ASC, rowid ASC"
    return [dict(r) for r in conn.execute(sql, (run_id,)).fetchall()]


def move_restorable_count(conn: sqlite3.Connection, run_id: str) -> int:
    """되돌릴 수 있는 이동 항목 수(아직 되돌리지 않은 moved·pending op)."""
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM move_ops o JOIN move_batches b ON b.id = o.batch_id "
            "WHERE b.run_id = ? AND b.undone_at IS NULL AND o.restored_at IS NULL "
            "AND o.state IN ('moved','pending')", (run_id,)).fetchone()
        return int(row["n"] or 0)
    except sqlite3.OperationalError:
        return 0


def mark_move_batch_undone(conn: sqlite3.Connection, batch_id: str) -> bool:
    with tx(conn):
        cur = conn.execute("UPDATE move_batches SET undone_at = ? WHERE id = ? AND undone_at IS NULL",
                           (now_iso(), batch_id))
    return cur.rowcount > 0
