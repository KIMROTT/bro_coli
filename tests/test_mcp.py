"""MCP 서버 연결(M2-8) — 등록·연결 테스트(도구 발견)·레지스트리/정책·호출·대화 통합.

가짜 MCP stdio 서버(tests/fakes/fake_mcp_server.py)와 실제 `mcp` SDK 클라이언트로 왕복한다.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import mcp, policy
from broccoli.db.connection import connect
from broccoli.tools.base import TOOLS, ToolError, get_tool, tool_catalog_text

FAKE = str(Path(__file__).parent / "fakes" / "fake_mcp_server.py")
TERMINAL = ("completed", "failed", "canceled")
ALL_TOOLS = ["add_note", "big", "echo", "fail", "leak"]


@pytest.fixture
def clean_mcp():
    """전역 TOOLS/정책(MCP 등급)을 테스트 뒤 원상복구한다."""
    yield
    for name in [n for n in list(TOOLS) if n.startswith(mcp.REGISTERED_PREFIX)]:
        TOOLS.pop(name, None)
    policy.clear_mcp_tools()


def _conn(settings: Settings):
    return connect(settings.db_path)


def _db(settings, sql, params=()):
    conn = _conn(settings)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _add_fake(conn, alias="demo", tmp_path=None, pid=False):
    args = [FAKE]
    if pid and tmp_path is not None:
        args = [FAKE, "--pid-file", str(tmp_path / "mcp.pid")]
    return mcp.add_server(conn, alias=alias, transport="stdio", command=sys.executable, args=args)


def _pid_alive(pid: int) -> bool:
    """Windows: OpenProcess + WaitForSingleObject(0) — 종료된 프로세스면 False."""
    import ctypes
    from ctypes import wintypes

    if os.name != "nt":  # pragma: no cover — 이 프로젝트는 Windows 전용
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SYNCHRONIZE = 0x00100000
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, int(pid))
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) != 0  # 0 = WAIT_OBJECT_0(이미 종료)
    finally:
        kernel32.CloseHandle(handle)


# ── 등록 검증 ────────────────────────────────────────────────
def test_add_server_validation_and_args_parsing(settings):
    conn = _conn(settings)
    try:
        for bad in ("A", "1abc", "", "한글", "a b", "x" * 21, "a-b"):
            with pytest.raises(mcp.McpError, match="별칭"):
                mcp.add_server(conn, alias=bad, command="uv")
        with pytest.raises(mcp.McpError, match="command"):
            mcp.add_server(conn, alias="okay", command="")
        with pytest.raises(mcp.McpError, match="transport"):
            mcp.add_server(conn, alias="okay", transport="ws", command="uv")
        with pytest.raises(mcp.McpError, match="http"):
            mcp.add_server(conn, alias="okay", transport="http", url="ftp://x")
        with pytest.raises(mcp.McpError, match="http"):
            mcp.add_server(conn, alias="okay", transport="http", url="")

        srv = mcp.add_server(conn, alias="Notes", command="uv", args='run "my server.py" --flag')
        assert srv["alias"] == "notes" and srv["transport"] == "stdio" and srv["enabled"] is True
        assert srv["args"] == ["run", "my server.py", "--flag"]
        assert srv["tools"] == [] and srv["status"] is None and srv["last_error"] is None
        assert srv["command"] == "uv" and srv["url"] == ""

        http = mcp.add_server(conn, alias="remote", transport="http", url="http://127.0.0.1:9000/mcp")
        assert http["transport"] == "http" and http["url"] == "http://127.0.0.1:9000/mcp" and http["args"] == []

        with pytest.raises(mcp.McpError, match="이미"):
            mcp.add_server(conn, alias="notes", command="uv")
    finally:
        conn.close()


def test_update_and_delete_server(settings):
    conn = _conn(settings)
    try:
        srv = mcp.add_server(conn, alias="one", command="uv")
        other = mcp.add_server(conn, alias="two", command="uv")
        with pytest.raises(mcp.McpError, match="이미"):
            mcp.update_server(conn, srv["id"], alias="two")
        with pytest.raises(mcp.McpError, match="별칭"):
            mcp.update_server(conn, srv["id"], alias="B")
        assert mcp.update_server(conn, srv["id"], alias="renamed", enabled=False)["enabled"] is False
        assert mcp.get_server(conn, srv["id"])["alias"] == "renamed"
        assert mcp.update_server(conn, "missing", enabled=False) is None
        assert mcp.delete_server(conn, srv["id"]) is True and mcp.delete_server(conn, srv["id"]) is False
        assert mcp.get_server(conn, other["id"]) is not None
    finally:
        conn.close()


# ── 연결 테스트(도구 발견) ───────────────────────────────────
def test_probe_discovers_tools_defaults_off_and_preserves_choices(settings, clean_mcp):
    conn = _conn(settings)
    try:
        srv = mcp.add_server(conn, alias="demo", command=sys.executable, args=[FAKE])
        res = mcp.probe_and_save(conn, settings, srv)
        assert res["ok"] is True and res["error"] is None and res["count"] == len(ALL_TOOLS)
        tools = res["tools"]
        assert [t["name"] for t in tools] == ALL_TOOLS
        assert all(t["enabled"] is False and t["approval"] == "write" for t in tools)  # 기본 꺼짐·쓰기 승인
        echo = next(t for t in tools if t["name"] == "echo")
        assert echo["full_name"] == "mcp_demo_echo"
        assert echo["input_schema"]["required"] == ["text"] and "text" in echo["input_schema"]["properties"]
        assert echo["description"] == "받은 글을 그대로 돌려준다"
        fresh = mcp.get_server(conn, srv["id"])
        assert fresh["status"] == "ok" and fresh["last_error"] is None and fresh["last_checked_at"]

        # 사용자가 켜고 등급을 바꾼 뒤 다시 연결 테스트 → 선택 유지
        assert mcp.set_tool(conn, srv["id"], "echo", enabled=True, approval="read")["enabled"] is True
        res2 = mcp.probe_and_save(conn, settings, mcp.get_server(conn, srv["id"]))
        echo2 = next(t for t in res2["tools"] if t["name"] == "echo")
        assert echo2["enabled"] is True and echo2["approval"] == "read"
        assert next(t for t in res2["tools"] if t["name"] == "big")["enabled"] is False

        # 서버가 더 이상 알려 주지 않는 도구는 목록에서 지운다
        kept = mcp.save_discovered_tools(conn, srv["id"], [t for t in res["tools"] if t["name"] == "echo"])
        assert [t["name"] for t in kept] == ["echo"]

        # 잘못된 이름·중복은 무시
        weird = mcp.save_discovered_tools(conn, srv["id"], [
            {"name": "echo", "description": "x", "inputSchema": {"type": "object", "properties": {}}},
            {"name": "echo", "description": "중복"},
            {"name": "bad/name", "description": "슬래시"},
            {"name": "", "description": "빈 이름"},
        ])
        assert [t["name"] for t in weird] == ["echo"]
    finally:
        conn.close()


def test_probe_failure_records_error(settings, clean_mcp):
    conn = _conn(settings)
    try:
        srv = mcp.add_server(conn, alias="broken", command=sys.executable, args=["-c", "print('not mcp')"])
        res = mcp.probe_and_save(conn, settings, srv)
        assert res["ok"] is False and res["count"] == 0 and res["tools"] == []
        assert res["error"] and isinstance(res["error"], str)
        fresh = mcp.get_server(conn, srv["id"])
        assert fresh["status"] == "error" and fresh["last_error"] == res["error"] and fresh["last_checked_at"]
        assert res["server"]["status"] == "error"

        missing = mcp.add_server(conn, alias="ghost", command=str(Path(settings.data_dir) / "no-such-cmd.exe"))
        res2 = mcp.probe_and_save(conn, settings, missing)
        assert res2["ok"] is False and res2["error"]
        assert mcp.get_server(conn, missing["id"])["status"] == "error"
    finally:
        conn.close()


# ── 레지스트리·정책 ──────────────────────────────────────────
def test_sync_registry_and_policy_grades(settings, clean_mcp):
    conn = _conn(settings)
    try:
        srv = mcp.add_server(conn, alias="demo", command=sys.executable, args=[FAKE])
        assert mcp.probe_and_save(conn, settings, srv)["ok"] is True
        assert not [n for n in TOOLS if n.startswith("mcp_")]  # 발견만으로는 등록되지 않는다(기본 꺼짐)

        mcp.set_tool(conn, srv["id"], "echo", enabled=True, approval="read")
        mcp.set_tool(conn, srv["id"], "add_note", enabled=True, approval="write")
        assert mcp.sync_tool_registry(settings, conn) == 2
        assert "mcp_demo_echo" in TOOLS and "mcp_demo_add_note" in TOOLS
        assert "mcp_demo_big" not in TOOLS and "mcp_demo_leak" not in TOOLS
        catalog = tool_catalog_text()
        assert "mcp_demo_echo" in catalog and "받은 글을 그대로 돌려준다" in catalog
        spec = get_tool("mcp_demo_echo")
        assert spec.side_effect == "read" and spec.summarize({}) == "MCP demo · echo 호출"

        # 읽기 등급: 읽기 전용에서도 허용
        assert policy.check("mcp_demo_echo", {}, mode="approve")[0] == policy.VERDICT_ALLOW
        assert policy.check("mcp_demo_echo", {}, mode="readonly")[0] == policy.VERDICT_ALLOW
        # 쓰기 등급: 승인 카드 / 자율 허용 / 읽기 전용 거부
        assert policy.check("mcp_demo_add_note", {}, mode="approve")[0] == policy.VERDICT_APPROVAL
        assert policy.check("mcp_demo_add_note", {}, mode="autonomy")[0] == policy.VERDICT_ALLOW
        assert policy.check("mcp_demo_add_note", {}, mode="readonly")[0] == policy.VERDICT_DENY
        # 꺼진 MCP 도구는 목록 밖 → 거부
        assert policy.check("mcp_demo_big", {}, mode="approve")[0] == policy.VERDICT_DENY

        # 도구 끄기 → 레지스트리·정책에서 제거
        mcp.set_tool(conn, srv["id"], "echo", enabled=False)
        assert mcp.sync_tool_registry(settings, conn) == 1
        assert "mcp_demo_echo" not in TOOLS and "mcp_demo_echo" not in policy.MCP_TOOL_GRADES
        assert policy.check("mcp_demo_echo", {}, mode="approve")[0] == policy.VERDICT_DENY

        # 서버 끄기 → 도구 모두 빠진다 · 다시 켜면 돌아온다
        mcp.update_server(conn, srv["id"], enabled=False)
        assert mcp.sync_tool_registry(settings, conn) == 0
        assert not [n for n in TOOLS if n.startswith("mcp_")] and not policy.MCP_TOOL_GRADES
        mcp.update_server(conn, srv["id"], enabled=True)
        assert mcp.sync_tool_registry(settings, conn) == 1 and "mcp_demo_add_note" in TOOLS

        # 서버 삭제 → 남아 있던 등록도 정리
        assert mcp.delete_server(conn, srv["id"]) is True
        assert mcp.sync_tool_registry(settings, conn) == 0 and "mcp_demo_add_note" not in TOOLS
    finally:
        conn.close()


# ── 호출: 결과·크기 제한·redact·오류·프로세스 정리 ──────────
def test_handler_call_result_limit_redact_and_cleanup(settings, clean_mcp, tmp_path):
    conn = _conn(settings)
    try:
        srv = _add_fake(conn, alias="demo", tmp_path=tmp_path, pid=True)
        assert mcp.probe_and_save(conn, settings, srv)["ok"] is True
        for name in ALL_TOOLS:
            mcp.set_tool(conn, srv["id"], name, enabled=True, approval="read")
        mcp.sync_tool_registry(settings, conn)

        out = get_tool("mcp_demo_echo").handler({"text": "안녕"}, None)
        assert out["ok"] is True and out["text"] == "echo: 안녕" and out["truncated"] is False
        assert out["server"] == "demo" and out["tool"] == "echo"

        mcp.sync_tool_registry(settings, conn)
        note = get_tool("mcp_demo_add_note").handler({"text": "메모 하나"}, None)
        assert note["text"].startswith("note added: 메모 하나 (#1)")  # 호출마다 새 프로세스(상태 공유 없음)

        big = get_tool("mcp_demo_big").handler({"chars": 50000}, None)
        assert big["truncated"] is True
        assert big["text"].startswith("가" * 100)
        assert "잘랐어요" in big["text"]
        assert len(big["text"]) <= mcp.MAX_RESULT_CHARS + 100

        leak = get_tool("mcp_demo_leak").handler({}, None)
        assert "sk-abcdefgh" + "ijklmnop1234" not in leak["text"] and "[KEY]" in leak["text"]

        with pytest.raises(ToolError) as ei:
            get_tool("mcp_demo_fail").handler({}, None)
        assert ei.value.error_class == "permanent" and "무언가 잘못됐어요" in str(ei.value)

        # 호출 후 자식 프로세스는 정리돼야 한다
        pid_file = tmp_path / "mcp.pid"
        assert pid_file.exists() and pid_file.read_text(encoding="utf-8").strip().isdigit()
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        deadline = time.time() + 3.0
        while time.time() < deadline and _pid_alive(pid):
            time.sleep(0.05)
        assert not _pid_alive(pid), "MCP 호출 뒤 서버 프로세스가 남아 있으면 안 된다"

        # 도구를 끄면(레지스트리 갱신 전이라도) 핸들러가 거부한다
        mcp.set_tool(conn, srv["id"], "echo", enabled=False)
        with pytest.raises(ToolError) as ei2:
            get_tool("mcp_demo_echo").handler({"text": "x"}, None)
        assert ei2.value.error_class == "policy"
        # 서버를 켜 두고 도구를 다시 켠 뒤 서버를 꺼도 거부
        mcp.set_tool(conn, srv["id"], "echo", enabled=True)
        mcp.update_server(conn, srv["id"], enabled=False)
        with pytest.raises(ToolError) as ei3:
            get_tool("mcp_demo_echo").handler({"text": "x"}, None)
        assert ei3.value.error_class == "policy"

        # 서버가 사라져도 안전하게 거부
        assert mcp.delete_server(conn, srv["id"]) is True
        with pytest.raises(ToolError):
            get_tool("mcp_demo_echo").handler({"text": "x"}, None)
    finally:
        conn.close()


# ── API ─────────────────────────────────────────────────────
def test_api_mcp_crud_flow(client, auth, settings, clean_mcp):
    assert client.get("/api/mcp/servers").status_code == 401
    r = client.get("/api/mcp/servers", headers=auth)
    assert r.status_code == 200 and r.json() == {"servers": [], "count": 0, "active_tools": 0}

    bad = client.post("/api/mcp/servers", headers=auth, json={"alias": "B", "command": "uv"})
    assert bad.status_code == 422 and "별칭" in bad.json()["error"]["message"]
    bad2 = client.post("/api/mcp/servers", headers=auth, json={"alias": "okay", "command": ""})
    assert bad2.status_code == 422 and "command" in bad2.json()["error"]["message"]

    r = client.post("/api/mcp/servers", headers=auth, json={
        "alias": "demo", "transport": "stdio", "command": sys.executable, "args": [FAKE]})
    assert r.status_code == 201
    srv = r.json()["server"]
    assert srv["alias"] == "demo" and srv["tools"] == [] and srv["status"] is None

    r = client.post(f"/api/mcp/servers/{srv['id']}/test", headers=auth)
    assert r.status_code == 200
    res = r.json()
    assert res["ok"] is True and res["count"] == len(ALL_TOOLS)
    assert [t["name"] for t in res["tools"]] == ALL_TOOLS
    assert all(t["enabled"] is False and t["approval"] == "write" for t in res["tools"])
    assert res["server"]["status"] == "ok"

    r = client.patch(f"/api/mcp/servers/{srv['id']}/tools/echo", headers=auth,
                     json={"enabled": True, "approval": "read"})
    assert r.status_code == 200 and r.json()["tool"]["enabled"] is True and r.json()["tool"]["approval"] == "read"
    assert "mcp_demo_echo" in TOOLS
    assert client.get("/api/mcp/servers", headers=auth).json()["active_tools"] == 1

    assert client.patch(f"/api/mcp/servers/{srv['id']}/tools/echo", headers=auth,
                        json={"approval": "admin"}).status_code == 422
    assert client.patch(f"/api/mcp/servers/{srv['id']}/tools/nope", headers=auth,
                        json={"enabled": True}).status_code == 404

    # 서버 끄기 → 도구가 레지스트리에서 빠지고 active_tools 0
    r = client.patch(f"/api/mcp/servers/{srv['id']}", headers=auth, json={"enabled": False})
    assert r.status_code == 200 and r.json()["server"]["enabled"] is False
    assert "mcp_demo_echo" not in TOOLS
    assert client.get("/api/mcp/servers", headers=auth).json()["active_tools"] == 0
    assert client.patch(f"/api/mcp/servers/{srv['id']}", headers=auth, json={"alias": "B"}).status_code == 422

    assert client.post("/api/mcp/servers/nope/test", headers=auth).status_code == 404
    assert client.patch("/api/mcp/servers/nope", headers=auth, json={"enabled": True}).status_code == 404
    assert client.delete("/api/mcp/servers/nope", headers=auth).json() == {"ok": False}

    r = client.delete(f"/api/mcp/servers/{srv['id']}", headers=auth)
    assert r.status_code == 200 and r.json() == {"ok": True}
    data = client.get("/api/mcp/servers", headers=auth).json()
    assert data["count"] == 0 and "mcp_demo_echo" not in TOOLS


def test_api_syncs_registry_on_app_boot(settings, clean_mcp):
    """앱을 다시 켜도 켜 둔 MCP 도구가 레지스트리에 올라온다(시작 준비)."""
    from fastapi.testclient import TestClient
    from broccoli.api.app import create_app

    conn = _conn(settings)
    try:
        srv = _add_fake(conn, alias="boot")
        assert mcp.probe_and_save(conn, settings, srv)["ok"] is True
        mcp.set_tool(conn, srv["id"], "echo", enabled=True, approval="write")
    finally:
        conn.close()
    for name in [n for n in list(TOOLS) if n.startswith("mcp_")]:
        TOOLS.pop(name, None)
    policy.clear_mcp_tools()

    with TestClient(create_app(settings), base_url="http://127.0.0.1") as c:
        assert "mcp_boot_echo" in TOOLS and policy.MCP_TOOL_GRADES.get("mcp_boot_echo") == "write"
        assert c.get("/api/mcp/servers", headers={"Authorization": f"Bearer {settings.token}"}).json()["active_tools"] == 1


# ── 대화 통합(플래너 → 정책 → 승인 카드 → 실제 호출) ─────────
def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup_llm(client, auth, fake_llm):
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    })
    assert r.status_code == 200, r.text


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=20.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.05)
    return status


def _sse(client, auth, run_id):
    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events", headers=auth) as resp:
        assert resp.status_code == 200
        etype = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                etype = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                events.append((etype, json.loads(line.split(":", 1)[1].strip())))
    return events


def test_chat_uses_enabled_mcp_tools_with_grades(client, auth, fake_llm, settings, clean_mcp):
    _setup_llm(client, auth, fake_llm)

    r = client.post("/api/mcp/servers", headers=auth, json={
        "alias": "demo", "transport": "stdio", "command": sys.executable, "args": [FAKE]})
    srv = r.json()["server"]
    assert client.post(f"/api/mcp/servers/{srv['id']}/test", headers=auth).json()["ok"] is True
    client.patch(f"/api/mcp/servers/{srv['id']}/tools/echo", headers=auth, json={"enabled": True, "approval": "read"})
    client.patch(f"/api/mcp/servers/{srv['id']}/tools/add_note", headers=auth, json={"enabled": True, "approval": "write"})
    assert "mcp_demo_echo" in TOOLS and "mcp_demo_add_note" in TOOLS and "mcp_demo_big" not in TOOLS

    # 1) 읽기 등급 도구는 승인 카드 없이 실행되고, 결과가 다음 플래너 호출에 들어간다
    fake_llm.script = [
        _plan("tool", tool="mcp_demo_echo", args={"text": "안녕"}, thought="MCP 읽기 도구 확인"),
        _plan("respond", text="MCP 도구로 확인했어요."),
    ]
    sid, run_id = _start(client, auth, "MCP 에코 도구로 인사해줘")
    assert _wait(client, auth, run_id)["status"] == "completed"
    events = _sse(client, auth, run_id)
    assert not [d for t, d in events if t == "approval"]  # 읽기 자동 → 카드 없음
    calls = _db(settings, "SELECT tool, status, output_json FROM tool_calls WHERE run_id = ?", (run_id,))
    assert len(calls) == 1 and calls[0]["tool"] == "mcp_demo_echo" and calls[0]["status"] == "succeeded"
    assert "echo: 안녕" in calls[0]["output_json"]
    steps = _db(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
    assert "echo: 안녕" in steps[0]["observation"]
    assert any("mcp_demo_echo" in json.dumps(body, ensure_ascii=False)
               for method, path, body in fake_llm.requests if method == "POST" and body)

    # 2) 쓰기 등급 도구는 승인 카드 → 승인 후 실행
    fake_llm.script = [
        _plan("tool", tool="mcp_demo_add_note", args={"text": "메모 저장"}, thought="MCP 쓰기 도구"),
        _plan("respond", text="메모를 저장했어요."),
    ]
    _, run2 = _start(client, auth, "노트에 저장해줘")
    assert _wait(client, auth, run2, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    card = [d for t, d in _sse(client, auth, run2) if t == "approval"][-1]
    assert card["tool"] == "mcp_demo_add_note"
    assert _db(settings, "SELECT status FROM tool_calls WHERE run_id = ?", (run2,))[0]["status"] == "waiting_approval"
    r = client.post(f"/api/runs/{run2}/approvals", headers=auth, json={
        "approval_id": card["approval_id"], "decision": "approved"})
    assert r.status_code == 200
    assert _wait(client, auth, run2)["status"] == "completed"
    calls2 = _db(settings, "SELECT tool, status, output_json FROM tool_calls WHERE run_id = ?", (run2,))
    assert len(calls2) == 1 and calls2[0]["tool"] == "mcp_demo_add_note" and calls2[0]["status"] == "succeeded"
    assert "note added: 메모 저장" in calls2[0]["output_json"]

    # 3) 꺼진 도구를 플래너가 부르면 '없는 도구'로 알려 준다(실행 안 됨)
    fake_llm.script = [
        _plan("tool", tool="mcp_demo_big", args={"chars": 10}, thought="꺼진 도구"),
        _plan("respond", text="그 도구는 쓸 수 없어요."),
    ]
    _, run3 = _start(client, auth, "긴 글 만들어줘")
    assert _wait(client, auth, run3)["status"] == "completed"
    ev3 = _sse(client, auth, run3)
    assert not [d for t, d in ev3 if t == "approval"]
    assert not _db(settings, "SELECT 1 FROM tool_calls WHERE run_id = ?", (run3,))  # 실행 자체가 없다
    steps3 = _db(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run3,))
    assert steps3 and "mcp_demo_big" in steps3[0]["observation"] and "없" in steps3[0]["observation"]

    # 4) 도구를 끄면 다음 대화의 도구 목록(프롬프트)에서 빠진다
    client.patch(f"/api/mcp/servers/{srv['id']}/tools/echo", headers=auth, json={"enabled": False})
    assert "mcp_demo_echo" not in TOOLS
    fake_llm.script = [
        _plan("tool", tool="mcp_demo_echo", args={"text": "또"}, thought="꺼진 도구"),
        _plan("respond", text="이제 못 써요."),
    ]
    _, run4 = _start(client, auth, "다시 해줘")
    assert _wait(client, auth, run4)["status"] == "completed"
    assert not [d for t, d in _sse(client, auth, run4) if t == "approval"]
    assert not _db(settings, "SELECT 1 FROM tool_calls WHERE run_id = ?", (run4,))
    # 마지막 대화의 플래너 요청: 시스템 프롬프트의 도구 목록에는 켜 둔 도구만 남는다
    last_body = [b for _, _, b in fake_llm.requests if isinstance(b, dict) and b.get("messages")][-1]
    sys_text = next((m.get("content") or "" for m in last_body["messages"] if m.get("role") == "system"), "")
    assert "mcp_demo_add_note" in sys_text and "mcp_demo_echo" not in sys_text and "mcp_demo_big" not in sys_text
    # 오류 안내의 '쓸 수 있는 도구' 목록에도 켜진 MCP 도구만 보인다
    obs = " ".join((m.get("content") or "") for m in last_body["messages"] if m.get("role") == "user" and "쓸 수 있는 도구" in (m.get("content") or ""))
    assert "mcp_demo_add_note" in obs and "mcp_demo_echo" not in obs.split("쓸 수 있는 도구:")[-1]
