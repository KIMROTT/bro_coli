"""MCP 서버 API (M2-8) — 등록·연결 테스트(도구 발견)·켜기/승인 등급·삭제.

- 등록한 서버만 실행한다(등록 자체가 승인). 발견된 도구는 기본 꺼짐·쓰기 승인.
- 도구를 켜면 `core.mcp.sync_tool_registry` 가 `mcp_<별칭>_<도구>` 로 TOOLS 레지스트리에 반영한다(플래너가 쓸 수 있게).
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from ..config import Settings
from ..core import mcp
from ..db.connection import connect
from ..secrets.vault import Vault


def _err(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": "validation_error", "message": message}})


def register(app: FastAPI, settings: Settings) -> None:
    def vault() -> Vault:
        return Vault(settings.data_dir / "vault.dat")

    @app.get("/api/mcp/servers")
    def list_mcp_servers():
        conn = connect(settings.db_path)
        try:
            servers = mcp.list_servers(conn)
        finally:
            conn.close()
        active = sum(1 for s in servers if s["enabled"] for t in s["tools"] if t["enabled"])
        return {"servers": servers, "count": len(servers), "active_tools": active}

    @app.post("/api/mcp/servers")
    def add_mcp_server(payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                server = mcp.add_server(
                    conn, alias=body.get("alias"), transport=body.get("transport") or "stdio",
                    command=body.get("command") or "", args=body.get("args"), url=body.get("url") or "",
                    vault=vault())
            except mcp.McpError as exc:
                return _err(422, str(exc))
        finally:
            conn.close()
        return JSONResponse(status_code=201, content={"ok": True, "server": server})

    @app.post("/api/mcp/servers/{server_id}/test")
    def test_mcp_server(server_id: str):
        conn = connect(settings.db_path)
        try:
            server = mcp.get_server(conn, server_id)
            if server is None:
                raise HTTPException(404, "MCP 서버를 찾을 수 없습니다.")
            return mcp.probe_and_save(conn, settings, server)
        finally:
            conn.close()

    @app.patch("/api/mcp/servers/{server_id}")
    def patch_mcp_server(server_id: str, payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                server = mcp.update_server(
                    conn, server_id, alias=body.get("alias"),
                    enabled=body.get("enabled") if "enabled" in body else None,
                    command=body.get("command") if "command" in body else None,
                    args=body.get("args") if "args" in body else None,
                    url=body.get("url") if "url" in body else None,
                    vault=vault())
            except mcp.McpError as exc:
                return _err(422, str(exc))
            if server is None:
                raise HTTPException(404, "MCP 서버를 찾을 수 없습니다.")
            mcp.sync_tool_registry(settings, conn)
            return {"ok": True, "server": server}
        finally:
            conn.close()

    @app.delete("/api/mcp/servers/{server_id}")
    def remove_mcp_server(server_id: str):
        conn = connect(settings.db_path)
        try:
            ok = mcp.delete_server(conn, server_id, vault=vault())
            mcp.sync_tool_registry(settings, conn)
            return {"ok": ok}
        finally:
            conn.close()

    @app.patch("/api/mcp/servers/{server_id}/tools/{tool_name}")
    def patch_mcp_tool(server_id: str, tool_name: str, payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            if mcp.get_server(conn, server_id) is None:
                raise HTTPException(404, "MCP 서버를 찾을 수 없습니다.")
            try:
                tool = mcp.set_tool(conn, server_id, tool_name,
                                    enabled=body.get("enabled") if "enabled" in body else None,
                                    approval=body.get("approval") if "approval" in body else None)
            except mcp.McpError as exc:
                return _err(422, str(exc))
            if tool is None:
                raise HTTPException(404, "MCP 도구를 찾을 수 없습니다.")
            mcp.sync_tool_registry(settings, conn)
            return {"ok": True, "tool": tool}
        finally:
            conn.close()
