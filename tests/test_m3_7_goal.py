"""M3-7 자율 목표 모드 — 턴/시간/월 한도 안전장치 · autonomy 승인 거부 · ask_user 재개 · 설정 검증."""

from __future__ import annotations

import json
from pathlib import Path

from broccoli.core import goals
from broccoli.db import repo
from broccoli.db.connection import connect
from m37_helpers import db_rows, new_session, plan, post_message, setup_provider, wait_run


def _allow_tmp(client, auth, settings):
    r = client.put("/api/settings", headers=auth, json={"allowed_folders": [str(settings.data_dir.parent)]})
    assert r.status_code == 200, r.text


def _notices(settings, run_id):
    return [json.loads(e["payload_json"])["text"] for e in
            db_rows(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'notice'", (run_id,))]


def _system_prompt(fake_llm):
    posts = [req[2] for req in fake_llm.requests if req[0] == "POST"]
    return [m["content"] for m in posts[-1]["messages"] if m["role"] == "system"][0]


def test_goals_settings_validation_and_clamping(client, auth):
    for body in ({"goals.max_turns": 2}, {"goals.max_turns": 51}, {"goals.max_minutes": 0},
                 {"goals.max_minutes": 121}, {"goals.max_turns": "many"}, {"goals.max_turns": True}):
        assert client.put("/api/settings", headers=auth, json=body).status_code == 422, body
    ok = client.put("/api/settings", headers=auth, json={"goals.max_turns": 7, "goals.max_minutes": 11})
    assert ok.status_code == 200, ok.text
    comp = ok.json()["composer"]["goal"]
    assert comp["max_turns"] == 7 and comp["max_minutes"] == 11
    assert "used_pct" in comp and "cap_krw" in comp
    # 경계값 허용
    assert client.put("/api/settings", headers=auth, json={"goals.max_turns": 3, "goals.max_minutes": 120}).status_code == 200
    assert client.put("/api/settings", headers=auth, json={"goals.max_turns": 50, "goals.max_minutes": 1}).status_code == 200
    cfg = goals.config_from(lambda key, default: {"goals.max_turns": "bad", "goals.max_minutes": 999}.get(key, default))
    assert cfg == {"max_turns": 20, "max_minutes": 120}


def test_goal_run_uses_turns_time_autonomy_and_prompt_note(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm, **{"goals.max_turns": 7, "goals.max_minutes": 11, "approval_mode": "approve"})
    fake_llm.script = [plan("respond", text="목표 달성")]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="조사해서 보고해줘", goal_mode=True, reasoning="medium")
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    status = wait_run(client, auth, run_id)
    assert status["status"] == "completed", status
    assert status["goal_mode"] is True and status["max_steps"] == 7
    assert status["reasoning_level"] == "medium" and status["created_at"]
    run = db_rows(settings, "SELECT goal_mode, max_steps, reasoning_level FROM runs WHERE id = ?", (run_id,))[0]
    assert run == {"goal_mode": 1, "max_steps": 7, "reasoning_level": "medium"}
    system = _system_prompt(fake_llm)
    assert "## 자율 목표 모드" in system and "남은 턴: 7/7" in system and "최대 11분" in system
    # 평소 실행에는 자율 목표 안내가 없다
    fake_llm.script = [plan("respond", text="일반 답변")]
    r2 = post_message(client, auth, sid, content="보통 질문")
    assert wait_run(client, auth, r2.json()["run_id"])["status"] == "completed"
    assert "## 자율 목표 모드" not in _system_prompt(fake_llm)


def test_goal_mode_blocked_when_monthly_budget_reached(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm, **{"budget.monthly_cap_krw": 1000, "budget.usd_krw_rate": 1400})
    conn = connect(settings.db_path)
    try:
        repo.record_usage(conn, run_id=None, purpose="chat", provider="custom", model="fake/model-a",
                          prompt_tokens=10, completion_tokens=10, cost_usd=1.0)  # ₩1,400 > ₩1,000
    finally:
        conn.close()
    sid = new_session(client, auth)
    blocked = post_message(client, auth, sid, content="자율로 조사해", goal_mode=True)
    assert blocked.status_code == 422, blocked.text
    assert "이번 달 사용 한도" in blocked.json()["error"]["message"]
    # 일반 메시지는 막지 않는다
    fake_llm.script = [plan("respond", text="일반은 돼요")]
    normal = post_message(client, auth, sid, content="일반 질문")
    assert normal.status_code == 200
    assert wait_run(client, auth, normal.json()["run_id"])["status"] == "completed"


def test_goal_run_stops_when_monthly_budget_exceeded_mid_run(client, auth, fake_llm, settings, monkeypatch):
    setup_provider(client, auth, fake_llm)
    _allow_tmp(client, auth, settings)
    calls = {"n": 0}
    real_budget_state = goals.budget_state

    def fake_budget(conn):
        calls["n"] += 1
        # route 시작 전 검사(1) · 프롬프트(2) · 첫 루프(3) 는 정상, 도구 실행 뒤 두 번째 루프(4) 에서 초과
        if calls["n"] >= 4:
            return {"used_pct": 105.0, "used_krw": 10500, "cap_krw": 10000}
        return {"used_pct": 10.0, "used_krw": 1000, "cap_krw": 10000}

    monkeypatch.setattr(goals, "budget_state", fake_budget)
    fake_llm.script = [plan("tool", tool="fs_list", args={"path": str(settings.data_dir.parent)}),
                       plan("respond", text="여기까지")]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="오래 조사해", goal_mode=True, reasoning="auto")
    status = wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "failed", status
    assert status["stop_reason"] == "budget_exceeded"
    assert "이번 달 사용 한도" in status["error"] and "멈췄어요" in status["error"]
    assert calls["n"] >= 4
    assert callable(real_budget_state)


def test_goal_run_stops_at_max_turns(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm, **{"goals.max_turns": 3})
    _allow_tmp(client, auth, settings)
    tool_plan = plan("tool", tool="fs_list", args={"path": str(settings.data_dir.parent)})
    fake_llm.script = [tool_plan, tool_plan, tool_plan, plan("respond", text="도달하지 않음")]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="턴 상한 테스트", goal_mode=True)
    status = wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "failed" and status["stop_reason"] == "max_steps_exceeded"
    assert "최대 턴(3)" in status["error"] and "자율 목표 모드" in status["error"]
    assert len([x for x in fake_llm.requests if x[0] == "POST"]) == 3


def test_goal_run_stops_at_time_budget(client, auth, fake_llm, settings, monkeypatch):
    setup_provider(client, auth, fake_llm)
    _allow_tmp(client, auth, settings)
    monkeypatch.setattr(goals, "config_from", lambda get: {"max_turns": 6, "max_minutes": 0.012})  # 0.72초
    fake_llm.delay = 0.45
    tool_plan = plan("tool", tool="fs_list", args={"path": str(settings.data_dir.parent)})
    fake_llm.script = [tool_plan, tool_plan, plan("respond", text="도달하지 않음")]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="시간 상한 테스트", goal_mode=True)
    status = wait_run(client, auth, r.json()["run_id"], timeout=15.0)
    assert status["status"] == "failed" and status["stop_reason"] == "run_budget_exceeded"
    assert "자율 목표 모드 최대 시간" in status["error"]


def test_goal_mode_denies_protected_write_without_approval_card(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm, **{"approval_mode": "approve"})
    protected = settings.data_dir / "MEMORY.md"
    protected.parent.mkdir(parents=True, exist_ok=True)
    protected.write_text("원래 내용\n", encoding="utf-8")
    fake_llm.script = [
        plan("tool", tool="fs_write", args={"path": str(protected), "content": "덮어쓰기 시도"}),
        plan("respond", text="보호 파일은 못 썼어요"),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="메모리 고쳐줘", goal_mode=True)
    run_id = r.json()["run_id"]
    status = wait_run(client, auth, run_id)
    assert status["status"] == "completed", status
    assert db_rows(settings, "SELECT id FROM approvals") == [], "자율 목표 모드에서는 승인 카드를 만들면 안 된다"
    calls = db_rows(settings, "SELECT status, error FROM tool_calls WHERE run_id = ?", (run_id,))
    assert len(calls) == 1 and calls[0]["status"] == "denied"
    assert "보호" in (calls[0]["error"] or "")  # 감사 M7: 보호 파일은 하드 거부
    assert protected.read_text(encoding="utf-8") == "원래 내용\n"


def test_goal_mode_ask_user_waits_and_resumes_with_mode_kept(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("ask_user", question="어느 폴더를 볼까요?"), plan("respond", text="그 폴더로 끝냈어요")]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="알아서 정리해줘", goal_mode=True)
    run_id = r.json()["run_id"]
    waiting = wait_run(client, auth, run_id, statuses=("waiting_input",) + ("completed", "failed", "canceled"))
    assert waiting["status"] == "waiting_input" and waiting["pending_question"] == "어느 폴더를 볼까요?"
    answer = client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "문서 폴더"})
    assert answer.status_code == 200, answer.text
    done = wait_run(client, auth, run_id)
    assert done["status"] == "completed", done
    assert done["goal_mode"] is True and done["max_steps"] == 20
    assert "## 자율 목표 모드" in _system_prompt(fake_llm)
    assert db_rows(settings, "SELECT goal_mode FROM runs WHERE id = ?", (run_id,))[0]["goal_mode"] == 1
