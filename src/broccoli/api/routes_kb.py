"""내 자료 폴더(지식 베이스) API (§18.7, M2)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from ..config import Settings
from ..core import kb
from ..db import repo
from ..db.connection import connect


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _bad(message: str) -> JSONResponse:
    return _err(422, "validation_error", message)


def register(app: FastAPI, settings: Settings) -> None:
    @app.get("/api/kb/sources")
    async def list_kb_sources():
        conn = connect(settings.db_path)
        try:
            sources = kb.list_sources(conn)
            return {
                "sources": sources, "count": len(sources),
                "embedding_enabled": bool(repo.get_setting(conn, "kb.embedding_enabled", False)),
                "embedding_model": str(repo.get_setting(conn, "kb.embedding_model", "") or ""),
            }
        finally:
            conn.close()

    @app.post("/api/kb/sources")
    async def add_kb_source(payload: dict):
        conn = connect(settings.db_path)
        try:
            body = payload or {}
            try:
                source = kb.add_source(settings, conn, str(body.get("path") or ""),
                                       alias=body.get("alias") if isinstance(body.get("alias"), str) else None)
            except kb.KBError as exc:
                return _bad(str(exc))
            kb.start_index_thread(settings, source["id"])
            return JSONResponse(status_code=201, content={"ok": True, "source": kb.get_source(conn, source["id"]) or source})
        finally:
            conn.close()

    @app.post("/api/kb/sources/{source_id}/reindex")
    async def reindex_kb_source(source_id: str):
        conn = connect(settings.db_path)
        try:
            if kb.get_source(conn, source_id) is None:
                return _err(404, "not_found", "등록된 폴더를 찾을 수 없어요.")
            kb.start_index_thread(settings, source_id)
            return {"ok": True, "status": "indexing"}
        finally:
            conn.close()

    @app.delete("/api/kb/sources/{source_id}")
    async def delete_kb_source(source_id: str):
        conn = connect(settings.db_path)
        try:
            if not kb.remove_source(conn, source_id):
                return _err(404, "not_found", "등록된 폴더를 찾을 수 없어요.")
            return {"ok": True, "deleted": True}
        finally:
            conn.close()

    @app.get("/api/kb/search")
    async def kb_search(q: str = "", top_k: int = kb.DEFAULT_TOP_K, source: str | None = None):
        query = str(q or "").strip()
        if not query:
            return _bad("검색어(q)가 필요합니다.")
        if top_k < 1 or top_k > kb.MAX_TOP_K:
            return _bad(f"top_k 는 1~{kb.MAX_TOP_K} 사이여야 합니다.")
        conn = connect(settings.db_path)
        try:
            embedder = kb.embedder_for(conn, settings)
            result = kb.search(conn, query, top_k=top_k, source=(source or None), embedder=embedder)
            return {"query": query, **result}
        finally:
            conn.close()
