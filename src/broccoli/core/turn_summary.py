"""M4-2 turn_summary — 실행(run) 1건의 소요 시간·도구 단계·실패·도구별 횟수를 구조화해 돌려준다.

문장 포맷은 클라이언트가 한다(도구 한국어 라벨 설정을 존중하기 위해 서버는 번역하지 않는다).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _summarize(run: dict, events: list[dict]) -> dict:
    steps = 0
    failures = 0
    by_tool: dict[str, int] = {}
    done_at = None
    for ev in events:
        etype = ev.get("type")
        data = ev.get("data") or {}
        if etype == "step":
            steps += 1
            tool = str(data.get("tool") or "unknown")
            by_tool[tool] = by_tool.get(tool, 0) + 1
            if data.get("ok") is False:
                failures += 1
        elif etype == "done":
            done_at = ev.get("created_at")
    start = _parse_dt(run.get("created_at"))
    end = _parse_dt(done_at) or _parse_dt(run.get("updated_at"))
    duration_ms = 0
    if start is not None and end is not None:
        duration_ms = max(0, int((end - start).total_seconds() * 1000))
    return {"duration_ms": duration_ms, "steps": steps, "failures": failures, "by_tool": by_tool}


def summarize_run(conn: sqlite3.Connection, run_id: str | None) -> dict | None:
    if not run_id:
        return None
    row = conn.execute("SELECT id, created_at, updated_at FROM runs WHERE id = ?", (str(run_id),)).fetchone()
    if row is None:
        return None
    events = []
    for ev in conn.execute(
        "SELECT type, payload_json, created_at FROM run_events WHERE run_id = ? AND type IN ('step','done') ORDER BY id ASC",
        (str(run_id),),
    ).fetchall():
        try:
            data = json.loads(ev["payload_json"] or "{}")
        except (TypeError, ValueError):
            data = {}
        events.append({"type": ev["type"], "data": data if isinstance(data, dict) else {}, "created_at": ev["created_at"]})
    return _summarize({"id": row["id"], "created_at": row["created_at"], "updated_at": row["updated_at"]}, events)


def summaries_for_runs(conn: sqlite3.Connection, run_ids: list[str | None]) -> dict[str, dict | None]:
    """여러 실행의 요약을 배치로(쿼리 2개) — 메시지 목록의 N+1 방지."""
    ids: list[str] = []
    for rid in run_ids:
        if rid and str(rid) not in ids:
            ids.append(str(rid))
    result: dict[str, dict | None] = {rid: None for rid in run_ids if rid}
    if not ids:
        return result
    marks = ",".join("?" * len(ids))
    runs = {r["id"]: {"id": r["id"], "created_at": r["created_at"], "updated_at": r["updated_at"]}
            for r in conn.execute(f"SELECT id, created_at, updated_at FROM runs WHERE id IN ({marks})", ids).fetchall()}
    events_by_run: dict[str, list[dict]] = {}
    for ev in conn.execute(
        f"SELECT run_id, type, payload_json, created_at FROM run_events WHERE run_id IN ({marks}) "
        "AND type IN ('step','done') ORDER BY id ASC",
        ids,
    ).fetchall():
        try:
            data = json.loads(ev["payload_json"] or "{}")
        except (TypeError, ValueError):
            data = {}
        events_by_run.setdefault(ev["run_id"], []).append(
            {"type": ev["type"], "data": data if isinstance(data, dict) else {}, "created_at": ev["created_at"]})
    for rid in ids:
        run = runs.get(rid)
        result[rid] = _summarize(run, events_by_run.get(rid, [])) if run is not None else None
    return result


__all__ = ["summarize_run", "summaries_for_runs"]
