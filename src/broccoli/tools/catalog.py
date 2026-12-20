"""v0.7.0 A1/A2 메타 도구 — 도구 그룹 지연 로딩(tool_load) · 스킬 인덱스 온디맨드 검색(skill_search)."""

from __future__ import annotations

import re
from typing import Any

from .base import (
    TOOL_GROUPS, ToolContext, ToolError, ToolSpec, all_tools, get_tool, group_catalog_text,
    group_index_text, register, resolve_tool_group, tool_group_of,
)


def _group_list_text() -> str:
    return ", ".join(f"{g['id']}({g['label']})" for g in TOOL_GROUPS)


def _search_groups(query: str) -> list[str]:
    """그룹 이름·라벨·설명·키워드와 소속 도구 이름·설명에서 검색어(토큰)와 맞는 그룹 id를 점수순으로."""
    q = " ".join(str(query or "").split()).casefold()
    if not q:
        return []
    tokens = [t for t in re.split(r"\s+", q) if t]
    hits: list[tuple[int, str]] = []
    for group in TOOL_GROUPS:
        gid = str(group["id"])
        hay = " ".join([gid, str(group.get("label") or ""), str(group.get("description") or ""),
                        *[str(k) for k in (group.get("keywords") or ())]]).casefold()
        score = 0
        if q in hay:
            score += 3
        for tok in tokens:
            if tok and tok in hay:
                score += 2
        for spec in all_tools():
            if tool_group_of(spec.name) != gid:
                continue
            thay = (spec.name + " " + spec.description).casefold()
            if q and q in thay:
                score += 1
            elif any(tok and len(tok) >= 2 and tok in thay for tok in tokens):
                score += 1
        if score > 0:
            hits.append((score, gid))
    hits.sort(key=lambda pair: (-pair[0], pair[1]))
    return [gid for _score, gid in hits]


def _tool_load(args: dict, ctx: ToolContext) -> dict:
    """tool_load(group=그룹 id | query=검색어) — 그룹 도구 카탈로그를 돌려준다.

    - group: 그룹 id(또는 라벨·별칭) 하나를 불러온다.
    - query: 그룹 이름/설명/키워드와 도구 이름/설명을 검색해 맞는 그룹을 불러온다.
    - 둘 다 없으면 쓸 수 있는 그룹 목록(한 줄씩)을 돌려준다 — 그 목록의 id 로 바로 다시 호출하면 된다.
    """
    _ = ctx
    group_raw = str(args.get("group") or "").strip()
    query = str(args.get("query") or "").strip()
    if group_raw:
        gid = resolve_tool_group(group_raw)
        if gid is None:
            raise ToolError(
                f"'{group_raw}' 도구 그룹이 없습니다. 쓸 수 있는 그룹: {_group_list_text()}. "
                f'tool_load(group="{group_raw}") 대신 위 그룹 id로 불러오세요.'
            )
        groups = [gid]
    elif query:
        groups = _search_groups(query)
        if not groups:
            return {
                "ok": True, "loaded_groups": [], "groups": [],
                "message": f"'{query}'와 맞는 도구 그룹이 없습니다. 쓸 수 있는 그룹: {_group_list_text()}",
                "catalog": "", "hint": 'tool_load(group="fs")처럼 그룹 id로 불러올 수 있어요.',
            }
    else:
        return {
            "ok": True, "loaded_groups": [], "groups": [],
            "available_groups": [{"id": g["id"], "label": g["label"], "description": g["description"]}
                                 for g in TOOL_GROUPS],
            "catalog": group_index_text(),
            "hint": 'tool_load(group="fs") 또는 tool_load(query="한글")처럼 불러온 뒤 그 도구를 바로 호출하세요.',
        }
    catalog = group_catalog_text(groups)
    return {
        "ok": True, "loaded_groups": groups, "groups": groups, "catalog": catalog,
        "hint": "이제 이 그룹의 도구를 바로 호출할 수 있습니다. 인자는 위 카탈로그의 형식을 따른다.",
    }


def _skill_search(args: dict, ctx: ToolContext) -> dict:
    """skill_search(query=검색어) — 관련 스킬 줄(슬러그·이름·설명·트리거)과 본문 읽기 안내를 돌려준다."""
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolError('검색어(query)가 비어 있습니다. 예: skill_search(query="hwpx")')
    try:
        limit = int(args.get("limit") or 8)
    except (TypeError, ValueError):
        limit = 8
    limit = max(1, min(limit, 20))
    settings = ctx.settings
    if settings is None:
        raise ToolError("스킬을 검색하려면 데이터 폴더 설정이 필요합니다.")
    conn = ctx.conn
    close = False
    if conn is None:
        db_path = getattr(settings, "db_path", None)
        if db_path is not None:
            from ..db.connection import connect
            conn = connect(db_path)
            close = True
    try:
        from ..core import skills as skills_core
        result = skills_core.skill_search(conn, settings, query, limit=limit)
    finally:
        if close and conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    out: dict[str, Any] = {
        "query": query, "count": int(result.get("count") or 0), "slugs": list(result.get("slugs") or []),
        "catalog": str(result.get("text") or ""),
    }
    if result.get("count"):
        out["hint"] = '관련 스킬 본문은 fs_read("skills/<슬러그>.md")로 읽어 절차를 따른다.'
    elif result.get("hint"):
        out["hint"] = str(result["hint"])
    return out


def _register() -> None:
    register(ToolSpec(
        name="tool_load",
        description='도구 그룹 불러오기 — group(그룹 id) 또는 query(검색). 인자 없으면 그룹 목록.',
        input_schema={
            "type": "object",
            "properties": {
                "group": {"type": "string", "maxLength": 40},
                "query": {"type": "string", "maxLength": 200},
            },
        },
        side_effect="read",
        handler=_tool_load,
        summarize=lambda a: f"도구 그룹 불러오기: {a.get('group') or a.get('query') or '그룹 목록'}",
    ))
    register(ToolSpec(
        name="skill_search",
        description='스킬 검색 — 관련 스킬 줄 반환. 본문은 fs_read("skills/<슬러그>.md").',
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
        side_effect="read",
        handler=_skill_search,
        summarize=lambda a: f"스킬 검색: {a.get('query') or ''}",
    ))


_register()

__all__ = ["_tool_load", "_skill_search"]
