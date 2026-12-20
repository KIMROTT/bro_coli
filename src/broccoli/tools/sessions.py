"""session_search — 다른 대화방 기록 검색 도구(읽기 전용)."""

from __future__ import annotations

from ..db import repo
from .base import ToolContext, ToolError, ToolSpec, register


def _session_search(args: dict, ctx: ToolContext) -> dict:
    conn = ctx.conn
    if conn is None:
        raise ToolError("대화 기록(DB)에 연결하지 못했어요.", "transient")
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolError("검색어(query)가 비어 있습니다.")
    try:
        limit = max(1, min(int(args.get("limit") or 5), 10))
    except (TypeError, ValueError):
        limit = 5
    include_current = bool(args.get("include_current"))
    rows = repo.search_conversations(conn, query, limit=limit * 3)
    hits = []
    for row in rows:
        if not include_current and ctx.session_id and row.get("session_id") == ctx.session_id:
            continue
        hits.append({
            "session_id": row.get("session_id"), "title": row.get("title"),
            "matched": row.get("matched"), "role": row.get("role"),
            "snippet": row.get("snippet"), "created_at": row.get("created_at"),
        })
        if len(hits) >= limit:
            break
    out = {"query": query, "hits": hits, "note": "다른 대화방만 검색했습니다." if not include_current else "현재 대화방도 포함했습니다."}
    if not hits:
        out["note"] += " 관련 대화를 찾지 못했어요."
    return out


def _register() -> None:
    register(ToolSpec(
        name="session_search",
        description="다른 대화방(이전 대화)의 제목·메시지 내용을 검색해 관련 대화와 발췌문을 찾는다(읽기 전용, 승인 불필요). "
                    "사용자가 '전에 다른 대화에서 말한 것'을 물으면 이 도구를 먼저 쓴다.",
        input_schema={"type": "object", "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
            "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            "include_current": {"type": "boolean"},
        }, "required": ["query"]},
        side_effect="read", handler=_session_search, timeout_s=5.0, idempotent=True,
        summarize=lambda a: f"대화 기록 검색: {str(a.get('query') or '')[:60]}",
    ))


_register()
