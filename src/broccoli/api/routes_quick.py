"""M4-2 quick_commands API — 자주 쓰는 프롬프트 단축어 CRUD·사용 횟수."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from ..config import Settings
from ..core import quick_commands
from ..db.connection import connect


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _bad(message: str) -> JSONResponse:
    return _err(422, "validation_error", message)


def register(app: FastAPI, settings: Settings) -> None:
    @app.get("/api/quick-commands")
    async def list_quick_commands():
        conn = connect(settings.db_path)
        try:
            items = quick_commands.list_commands(conn)
            return {"items": items, "count": len(items)}
        finally:
            conn.close()

    @app.post("/api/quick-commands")
    async def create_quick_command(payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                item = quick_commands.create_command(
                    conn, name=body.get("name"), body=body.get("body"), description=body.get("description", ""))
            except quick_commands.QuickCommandError as exc:
                return _bad(str(exc))
            return JSONResponse(status_code=201, content={"ok": True, "item": item})
        finally:
            conn.close()

    @app.put("/api/quick-commands/{cmd_id}")
    async def update_quick_command(cmd_id: int, payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                item = quick_commands.update_command(
                    conn, cmd_id,
                    name=body.get("name") if "name" in body else None,
                    body=body.get("body") if "body" in body else None,
                    description=body.get("description") if "description" in body else None,
                )
            except quick_commands.QuickCommandError as exc:
                return _bad(str(exc))
            if item is None:
                return _err(404, "not_found", "단축어를 찾을 수 없습니다.")
            return {"ok": True, "item": item}
        finally:
            conn.close()

    @app.delete("/api/quick-commands/{cmd_id}")
    async def delete_quick_command(cmd_id: int):
        conn = connect(settings.db_path)
        try:
            if not quick_commands.delete_command(conn, cmd_id):
                return _err(404, "not_found", "단축어를 찾을 수 없습니다.")
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/api/quick-commands/{cmd_id}/used")
    async def used_quick_command(cmd_id: int):
        conn = connect(settings.db_path)
        try:
            item = quick_commands.mark_used(conn, cmd_id)
            if item is None:
                return _err(404, "not_found", "단축어를 찾을 수 없습니다.")
            return {"ok": True, "item": item}
        finally:
            conn.close()
