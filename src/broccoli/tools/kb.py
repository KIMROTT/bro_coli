"""kb_search — 내 자료(지식 베이스) 문단 검색 도구 (L0 읽기, §18.5, M2)."""

from __future__ import annotations

from ..core import kb as kb_core
from .base import ToolContext, ToolError, ToolSpec, register


def _kb_search(args: dict, ctx: ToolContext) -> dict:
    conn = ctx.conn
    if conn is None:
        raise ToolError("지식 베이스(DB)에 연결하지 못했어요.", "transient")
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolError("검색어(query)가 비어 있습니다.")
    top_k = max(1, min(int(args.get("top_k") or 4), 8))
    source = str(args.get("source") or "").strip() or None
    if not kb_core.has_sources(conn):
        raise ToolError("등록된 내 자료 폴더가 없어요. 사용자가 '내 자료' 화면에서 폴더를 먼저 추가해야 해요.", "permanent")
    source_note = ""
    if source:
        known = {str(s.get("id")) for s in kb_core.list_sources(conn)} | {str(s.get("alias")) for s in kb_core.list_sources(conn)}
        if source not in known:
            # 모델이 파일명을 source 로 잘못 넘기는 경우가 있어 — 전체 자료로 검색하고 문서 목록을 함께 보여 준다.
            source_note = f"요청한 source({source})를 찾지 못해 전체 내 자료에서 검색했어요. "
            source = None
    try:
        embedder = kb_core.embedder_for(conn, ctx.settings) if ctx.settings is not None else None
        result = kb_core.search(conn, query, top_k=top_k, source=source, embedder=embedder)
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001 — DB 잠금 등은 일시 오류
        raise ToolError(f"지식 베이스 검색에 실패했어요: {exc}", "transient") from None
    out = {"hits": result["hits"], "total_candidates": result["total_candidates"], "mode": result["mode"],
           "documents": kb_core.documents(conn, source=source, limit=20)}
    if not result["hits"]:
        out["note"] = (source_note + "자료에서 관련 문단을 찾지 못했어요. documents 목록에서 관련 파일 1개만 "
                       "path 로 fs_read 확인하거나, 일반 지식으로 답하려면 그렇다고 밝히세요.")
    elif out["documents"]:
        out["note"] = source_note + "검색에 없는 사실이 있을 수 있으니 필요하면 documents 의 관련 파일 1개만 path 로 fs_read 확인하세요."
    elif source_note:
        out["note"] = source_note.rstrip()
    return out


def _register() -> None:
    register(ToolSpec(
        name="kb_search",
        description="내 자료 폴더(지식 베이스)에서 질문과 관련된 문단을 찾는다. 출처 파일명과 문단 번호를 함께 "
                    "돌려준다. 개인 문서에 대해 묻는 질문은 이 도구를 먼저 쓴다(읽기 전용, 승인 불필요).",
        input_schema={"type": "object", "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
            "top_k": {"type": "integer", "minimum": 1, "maximum": 8},
            "source": {"type": "string", "maxLength": 120},
        }, "required": ["query"]},
        side_effect="read", handler=_kb_search, timeout_s=5.0, idempotent=True,
        summarize=lambda a: f"내 자료 검색: {str(a.get('query') or '')[:60]}",
    ))


_register()
