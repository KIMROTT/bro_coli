"""v0.6.1 — 자동 스킬 저장 게이트 강화 (미완결·단순 1회성 작업 차단)."""

from __future__ import annotations

import json
import time

from broccoli.core import reflection
from broccoli.db import repo
from broccoli.db.connection import connect

TERMINAL = ("completed", "failed", "canceled")
MEM_EMPTY = json.dumps({"items": [], "memory_md_patch": ""})
SKILL_OK = json.dumps({
    "should_save": True,
    "name": "폴더 목록 정리 메모",
    "description": "허용 폴더의 파일 목록을 확인해 정리할 때 쓴다",
    "triggers": ["폴더", "목록", "정리"],
    "body": "## 언제 쓰나\n허용 폴더의 파일 목록을 확인할 때.\n\n## 절차\n1. fs_list로 본다.\n2. fs_search로 찾는다.",
}, ensure_ascii=False)


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _wait(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in TERMINAL:
            return status
        time.sleep(0.03)
    return status


def _custom_setup(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _wait_for(fn, timeout=8.0, step=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(step)
    return None


def test_skill_gate_blocks_run_with_failed_tool(reflect_client, auth, fake_llm, tmp_path):
    """도구는 여러 번 성공했지만 중간에 실패한 미완결 절차는 스킬로 저장하지 않는다."""
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "a.txt"; memo.write_text("내용", encoding="utf-8")
    _custom_setup(client, auth, fake_llm, allowed_folders=[str(work)])
    missing = work / "missing.txt"
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("tool", tool="fs_read", args={"path": str(missing)}),   # 실패
        _plan("tool", tool="fs_search", args={"path": str(work), "pattern": "내용"}),
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("respond", text="화면이 안 열려서 직접 확인해 주세요."),
        MEM_EMPTY, SKILL_OK,
    ]
    _sid, run_id = _start(client, auth, "브라우저 화면 열어서 정리해 줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    assert _wait_for(lambda: _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'memory'"))
    time.sleep(0.4)
    assert _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'skill'") == []
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type IN ('skill_saved','skill_suggested')", (run_id,)) == []
    assert client.get("/api/skills", headers=auth).json()["count"] == 0


def test_skill_gate_blocks_unverified_code_edit(reflect_client, auth, fake_llm, tmp_path):
    """코드 파일을 고친 뒤 검증 기록이 없는 작업은 스킬로 저장하지 않는다."""
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    code = work / "app.py"
    _custom_setup(client, auth, fake_llm, allowed_folders=[str(work)],
                  approval_mode="yolo", **{"agent.verify_on_stop": False})
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("tool", tool="fs_write", args={"path": str(code), "content": "print(1)\n"}),
        _plan("tool", tool="fs_search", args={"path": str(work), "pattern": "print"}),
        _plan("respond", text="고쳤어요."),
        MEM_EMPTY, SKILL_OK,
    ]
    _sid, run_id = _start(client, auth, "파이썬 파일을 고쳐서 정리해 줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    assert _wait_for(lambda: _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'memory'"))
    time.sleep(0.4)
    assert _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'skill'") == []
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run_id,)) == []


def test_skill_gate_blocks_handover_blocked_and_failed_eligibility(reflect_client, auth, fake_llm):
    client, settings = reflect_client
    _custom_setup(client, auth, fake_llm)

    def completed_run(text: str) -> str:
        fake_llm.script = [_plan("respond", text="완료")]
        _sid, run_id = _start(client, auth, text)
        status = _wait(client, auth, run_id)
        assert status["status"] == "completed", status
        return run_id

    conn = connect(settings.db_path)
    try:
        r1 = completed_run("확인")
        assert reflection.skill_save_eligibility(conn, repo.get_run(conn, r1)) == (True, "ok")

        r2 = completed_run("확인")
        repo.add_event(conn, r2, "browser_takeover", {"reason": "로그인"})
        assert reflection.skill_save_eligibility(conn, repo.get_run(conn, r2)) == (False, "handover")

        r3 = completed_run("확인")
        call = repo.add_tool_call(conn, r3, 0, "browser_read", {}, "h1", status="succeeded")
        repo.update_tool_call(conn, call["id"], output_json=json.dumps({"blocked": True}))
        assert reflection.skill_save_eligibility(conn, repo.get_run(conn, r3)) == (False, "blocked")

        r4 = completed_run("확인")
        repo.add_tool_call(conn, r4, 0, "browser_open", {}, "h2", status="failed")
        assert reflection.skill_save_eligibility(conn, repo.get_run(conn, r4)) == (False, "failed_tool")

        r5 = completed_run("확인")
        call5 = repo.add_tool_call(conn, r5, 0, "browser_search", {}, "h3", status="succeeded")
        repo.update_tool_call(conn, call5["id"], output_json=json.dumps({"blocked_hint": True}))
        assert reflection.skill_save_eligibility(conn, repo.get_run(conn, r5)) == (False, "blocked")
    finally:
        conn.close()


def test_skill_gate_blocks_incomplete_run_status(reflect_client, auth, fake_llm):
    """상태가 completed 가 아닌 실행(실패·중단·대기)은 후보에서 제외한다."""
    client, settings = reflect_client
    _custom_setup(client, auth, fake_llm)
    conn = connect(settings.db_path)
    try:
        for status in ("failed", "canceled", "waiting_input"):
            assert reflection.skill_save_eligibility(conn, {"id": "x", "status": status}) == (False, "not_completed")
        assert reflection.skill_save_eligibility(conn, None) == (False, "not_completed")
    finally:
        conn.close()


def test_trivial_two_calls_skipped_unless_user_requests_skill(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "a.txt"; memo.write_text("내용", encoding="utf-8")
    _custom_setup(client, auth, fake_llm, allowed_folders=[str(work)])

    # 도구 2회 일회성 → 사용자가 저장을 요청하지 않았으면 스킬 판단 LLM 을 부르지 않는다
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("tool", tool="fs_read", args={"path": str(memo)}),
        _plan("respond", text="확인했어요."),
        MEM_EMPTY,
    ]
    _sid, run1 = _start(client, auth, "폴더 안 파일 내용을 확인해서 알려 줘")
    assert _wait(client, auth, run1)["status"] == "completed"
    assert _wait_for(lambda: _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'memory'"))
    time.sleep(0.4)
    assert _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'skill'") == []
    assert client.get("/api/skills", headers=auth).json()["count"] == 0

    # 사용자가 저장을 분명히 요청하면 2회 호출 작업도 스킬 후보로 올린다
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("tool", tool="fs_read", args={"path": str(memo)}),
        _plan("respond", text="확인했어요."),
        MEM_EMPTY, SKILL_OK,
    ]
    _sid2, run2 = _start(client, auth, "이 절차를 스킬로 저장해 줘")
    assert _wait(client, auth, run2)["status"] == "completed"
    saved = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run2,)))
    assert saved, "사용자 저장 요청인데 스킬이 저장되지 않았습니다"

    assert reflection.user_requested_skill_save("이 절차를 스킬로 저장해 줘") is True
    assert reflection.user_requested_skill_save("스킬로 저장하지 말아 줘") is False
    assert reflection.user_requested_skill_save("폴더 내용 확인해 줘") is False
