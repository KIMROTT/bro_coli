"""테스트용 최소 MCP stdio 서버 — 줄 단위 JSON-RPC 2.0(실제 MCP SDK 클라이언트와 왕복 확인용).

도구:
- echo(text)        : 받은 글을 그대로 돌려준다(읽기 등급 연습용)
- add_note(text)    : 메모를 목록에 추가한다(쓰기 등급 연습용)
- big(chars)        : 아주 긴 글을 돌려준다(크기 제한 확인용)
- leak()            : 비밀 키 모양이 섞인 글을 돌려준다(redact 확인용)
- fail()            : isError 결과를 돌려준다(오류 처리 확인용)

실행: python tests/fakes/fake_mcp_server.py   (stdin/stdout 로 MCP 대화)
"""
from __future__ import annotations

import json
import sys

TOOLS = [
    {"name": "echo", "description": "받은 글을 그대로 돌려준다",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "add_note", "description": "메모를 목록에 추가한다",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "big", "description": "아주 긴 글을 돌려준다",
     "inputSchema": {"type": "object", "properties": {"chars": {"type": "integer", "minimum": 1, "maximum": 200000}},
                     "required": ["chars"]}},
    {"name": "leak", "description": "비밀 키 모양이 섞인 글을 돌려준다",
     "inputSchema": {"type": "object", "properties": {}, "required": []}},
    {"name": "fail", "description": "오류(isError)를 돌려준다",
     "inputSchema": {"type": "object", "properties": {}, "required": []}},
]
NOTES: list[str] = []


def send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def result(req_id, payload: dict) -> None:
    send({"jsonrpc": "2.0", "id": req_id, "result": payload})


def error(req_id, code: int, message: str) -> None:
    send({"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}})


def call_tool(name: str, arguments: dict) -> dict:
    if name == "echo":
        return {"content": [{"type": "text", "text": "echo: " + str(arguments.get("text", ""))}], "isError": False}
    if name == "add_note":
        NOTES.append(str(arguments.get("text", "")))
        return {"content": [{"type": "text", "text": f"note added: {NOTES[-1]} (#{len(NOTES)})"}], "isError": False}
    if name == "big":
        chars = int(arguments.get("chars") or 1)
        return {"content": [{"type": "text", "text": "가" * max(1, min(chars, 200000))}], "isError": False}
    if name == "leak":
        text = "키는 sk-abcdefgh" + "ijklmnop1234 이고 비밀번호는 hunter2 이야"
        return {"content": [{"type": "text", "text": text}], "isError": False}
    if name == "fail":
        return {"content": [{"type": "text", "text": "무언가 잘못됐어요"}], "isError": True}
    raise KeyError(name)


def main() -> None:
    # MCP stdio 는 UTF-8 줄 단위 — Windows 기본 콘솔 인코딩(cp949)을 UTF-8 로 바꾼다
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    # 테스트용: --pid-file <경로> 를 주면 자기 PID 를 적어 둔다(호출 뒤 프로세스가 정리됐는지 확인용)
    if "--pid-file" in sys.argv:
        import os
        idx = sys.argv.index("--pid-file")
        with open(sys.argv[idx + 1], "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        method = msg.get("method") or ""
        req_id = msg.get("id")
        params = msg.get("params") or {}
        if method == "initialize":
            result(req_id, {
                "protocolVersion": params.get("protocolVersion") or "2025-06-18",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "fake-mcp", "version": "0.1.0"},
            })
        elif method.startswith("notifications/"):
            continue
        elif method == "tools/list":
            result(req_id, {"tools": TOOLS})
        elif method == "tools/call":
            try:
                result(req_id, call_tool(params.get("name") or "", params.get("arguments") or {}))
            except KeyError:
                error(req_id, -32602, f"unknown tool: {params.get('name')}")
        elif method == "ping":
            result(req_id, {})
        elif req_id is not None:
            error(req_id, -32601, f"method not found: {method}")


if __name__ == "__main__":
    main()
