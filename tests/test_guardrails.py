"""M3-1 A: 반복 호출 가드(tool_loop_guardrails) — 같은 호출 반복 감지·경고(steer)·하드스톱.

- 순수 함수(analyze·web_search_cap_reached·load_config) 단위 검사 + 실행기 통합 검사.
- 경고는 도구 결과 관찰 끝에 붙고, 하드스톱은 run 을 failed(loop_detected) 로 끝낸다.
- 카운트는 DB(tool_calls) 기록으로만 계산 → 승인 대기로 재개돼도 이어진다.
"""

from __future__ import annotations

import json
import time

from broccoli.core import guardrails
from broccoli.db.connection import connect


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _call(tool: str, args_hash: str = "a", status: str = "failed", output_json: str | None = None) -> dict:
    return {"tool": tool, "args_hash": args_hash, "status": status, "output_json": output_json}


def _setup(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _wait(client, auth, run_id, statuses=("completed", "failed", "canceled"), timeout=8.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.04)
    return status


def _planner_calls(fake_llm):
    return [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _fail_reads(work, names):
    return [_plan("tool", tool="fs_read", args={"path": str(work / name)}, thought="읽기") for name in names]


# ── 순수 함수 ──────────────────────────────────────────────
def test_exact_failure_warns_at_two_and_stops_at_five():
    assert guardrails.analyze([]) is None
    assert guardrails.analyze([_call("fs_read")]) is None
    warn = guardrails.analyze([_call("fs_read"), _call("fs_read")])
    assert warn and warn.action == "warn" and warn.kind == "exact_failure" and warn.count == 2
    assert "[반복 감지]" in warn.message
    assert guardrails.analyze([_call("fs_read", args_hash="a"), _call("fs_read", args_hash="b")]) is None
    stop = guardrails.analyze([_call("fs_read") for _ in range(5)])
    assert stop and stop.action == "stop" and stop.kind == "exact_failure" and stop.count == 5
    assert "5번 실패" in stop.message


def test_same_tool_failure_counts_different_args_and_warns_at_three():
    three = [_call("fs_read", args_hash=h) for h in ("a", "b", "c")]
    assert guardrails.analyze(three[:2]) is None  # 다른 인자라 exact 실패는 1회뿐
    warn = guardrails.analyze(three)
    assert warn and warn.action == "warn" and warn.kind == "same_tool_failure" and warn.count == 3
    stop = guardrails.analyze([_call("fs_read", args_hash=h) for h in "abcdefgh"])
    assert stop and stop.action == "stop" and stop.kind == "same_tool_failure" and stop.count == 8
    # 중간에 성공이 끼면 연속 실패가 끊긴다
    mixed = [_call("fs_read"), _call("fs_read"), _call("fs_read", status="succeeded", output_json="{}"),
             _call("fs_read"), _call("fs_read")]
    assert guardrails.analyze(mixed).kind == "exact_failure" and guardrails.analyze(mixed).count == 2


def test_denied_and_canceled_count_as_failure():
    two = [_call("fs_write", status="denied"), _call("fs_write", status="denied")]
    verdict = guardrails.analyze(two)
    assert verdict and verdict.kind == "exact_failure" and verdict.count == 2


def test_idempotent_no_progress_warns_at_two_and_stops_at_five():
    same = lambda: _call("fs_read", args_hash="r", status="succeeded", output_json="{\"text\": \"같은 내용\"}")
    assert guardrails.analyze([same()]) is None
    warn = guardrails.analyze([same(), same()])
    assert warn and warn.action == "warn" and warn.kind == "idempotent_no_progress" and warn.count == 2
    stop = guardrails.analyze([same() for _ in range(5)])
    assert stop and stop.action == "stop" and stop.kind == "idempotent_no_progress" and stop.count == 5
    # 같은 호출이 다른 결과를 주면 진행이 있었다 → 무진행으로 세지 않는다
    progress = [_call("fs_read", args_hash="r", status="succeeded", output_json="{\"text\": \"v1\"}"),
                _call("fs_read", args_hash="r", status="succeeded", output_json="{\"text\": \"v2\"}")]
    assert guardrails.analyze(progress) is None
    # 쓰기 도구·실패는 무진행 판정 대상이 아니다
    writes = [_call("fs_write", args_hash="w", status="succeeded", output_json="{}") for _ in range(3)]
    assert guardrails.analyze(writes) is None


def test_web_search_cap_and_config_loading():
    calls = [_call("web_search", status="succeeded", output_json="{}") for _ in range(50)]
    assert guardrails.web_search_cap_reached(calls, 50) is True
    assert guardrails.web_search_cap_reached(calls[:49], 50) is False
    assert guardrails.web_search_cap_reached(calls, 0) is False  # 0 = 상한 없음
    cfg = guardrails.load_config(lambda key, default: {"tool_loop_guardrails.warn_after.exact_failure": "3",
                                                      "tool_loop_guardrails.hard_stop_after.exact_failure": 0,
                                                      "tool_loop_guardrails.loop_caps.max_web_searches": "bad"}.get(key, default))
    assert cfg.warn_exact == 3 and cfg.stop_exact == 0 and cfg.max_web_searches == 50
    assert cfg.warn_same_tool == 3 and cfg.stop_no_progress == 5
    # 하드스톱 0 = 끄기 → 5번 실패해도 경고만
    verdict = guardrails.analyze([_call("fs_read") for _ in range(5)], cfg)
    assert verdict and verdict.action == "warn"
    assert guardrails.GuardConfig().stop_same_tool == 8


# ── 실행기 통합 ────────────────────────────────────────────
def test_same_call_failure_twice_appends_warning_to_observation(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = _fail_reads(work, ["missing.txt", "missing.txt"]) + [_plan("respond", text="파일이 없어요.")]
    sid, run_id = _start(client, auth, "메모 읽어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 2
    calls = _planner_calls(fake_llm)
    assert len(calls) == 3
    # 첫 실패 뒤에는 경고가 없다
    assert not any("[반복 감지]" in m["content"] for m in calls[1]["messages"])
    # 두 번째 실패 뒤(세 번째 계획 호출)에는 경고가 관찰에 붙는다
    assert any(m["role"] == "user" and "[반복 감지]" in m["content"] and "2번 실패" in m["content"]
               for m in calls[2]["messages"])
    rows = _db(settings_from(client), "SELECT observation FROM run_steps WHERE run_id = ? AND step_no = 1", (run_id,))
    assert "[반복 감지]" in rows[0]["observation"]


def settings_from(client):
    return client.app.state.settings


def test_read_no_progress_warns_then_hard_stops_at_five(client, auth, fake_llm, tmp_path, monkeypatch):
    # M4-4: fs_read 같은 경로는 실행 단위 중복 차단으로 먼저 걸리므로, 중복 차단 대상이 아닌 fetch_url 로
    # 반복 가드(같은 인자·같은 결과 = 무진행)의 warn/stop 경로를 검증한다.
    from broccoli.tools import TOOLS
    # M4-15: fetch_url 은 검색·페이지 읽기 예산(4회)에 걸리므로 반복 가드만 검증할 때는 fs_search 를 쓴다.
    monkeypatch.setattr(TOOLS["fs_search"], "handler", lambda args, ctx: {"pattern": "같음", "hits": [{"path": "same", "line": 1}], "count": 1})
    _setup(client, auth, fake_llm)
    fake_llm.script = [_plan("tool", tool="fs_search", args={"pattern": "같음", "path": "."}, thought="검색")] * 6
    sid, run_id = _start(client, auth, "계속 읽어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "loop_detected"
    assert status["step_no"] == 5 and "5번" in (status.get("error") or "")
    calls = _planner_calls(fake_llm)
    assert len(calls) == 5  # 5번째에서 멈춰 6번째 계획은 요청하지 않는다
    assert any("[반복 감지]" in m["content"] and "같은 결과" in m["content"] for m in calls[2]["messages"])
    events = _db(settings_from(client), "SELECT type FROM run_events WHERE run_id = ? ORDER BY id", (run_id,))
    assert events[-1]["type"] == "done"


def test_exact_failure_five_times_stops_with_loop_detected(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = _fail_reads(work, ["missing.txt"] * 6)
    sid, run_id = _start(client, auth, "읽어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "loop_detected"
    assert status["step_no"] == 5
    assert "5번 실패" in (status.get("error") or "")
    assert len(_planner_calls(fake_llm)) == 5


def test_guard_count_survives_question_pause_and_resume(client, auth, fake_llm, tmp_path, settings):
    """질문 카드로 멈췄다 재개돼도(새 실행 스레드) 반복 횟수는 DB 기록에서 이어진다."""
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(work / "missing.txt")}, thought="읽기"),
        _plan("ask_user", question="어떤 파일을 읽을까요?"),
        _plan("tool", tool="fs_read", args={"path": str(work / "missing.txt")}, thought="다시 읽기"),
        _plan("respond", text="파일이 없어요."),
    ]
    sid, run_id = _start(client, auth, "메모 읽어줘")
    status = _wait(client, auth, run_id, ("waiting_input", "completed", "failed", "canceled"))
    assert status["status"] == "waiting_input" and status["pending_question"] == "어떤 파일을 읽을까요?"
    r = client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "missing.txt"})
    assert r.status_code == 200, r.text
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 3
    calls = _planner_calls(fake_llm)
    assert len(calls) == 4
    # 재개 뒤 두 번째 실패에서 '같은 호출 2회 실패' 경고가 붙는다
    assert any(m["role"] == "user" and "[반복 감지]" in m["content"] and "2번 실패" in m["content"]
               for m in calls[3]["messages"])


def test_guard_thresholds_can_be_disabled_via_settings_api(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    r = client.put("/api/settings", headers=auth, json={
        "tool_loop_guardrails.warn_after.exact_failure": 0,
        "tool_loop_guardrails.hard_stop_after.exact_failure": 0,
        "tool_loop_guardrails.warn_after.same_tool_failure": 0,
        "tool_loop_guardrails.hard_stop_after.same_tool_failure": 0,
        "tool_loop_guardrails.warn_after.idempotent_no_progress": 0,
        "tool_loop_guardrails.hard_stop_after.idempotent_no_progress": 0,
    })
    assert r.status_code == 200, r.text
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = _fail_reads(work, ["missing.txt"] * 5) + [_plan("respond", text="없어요.")]
    sid, run_id = _start(client, auth, "읽어줘")
    status = _wait(client, auth, run_id, timeout=10.0)
    assert status["status"] == "completed" and status["step_no"] == 5
    assert not any("[반복 감지]" in m["content"] for b in _planner_calls(fake_llm) for m in b["messages"])


def test_guard_settings_validation_and_roundtrip(client, auth):
    ok = client.put("/api/settings", headers=auth, json={"tool_loop_guardrails.warn_after.exact_failure": 3})
    assert ok.status_code == 200
    assert ok.json()["settings"]["tool_loop_guardrails.warn_after.exact_failure"] == 3
    assert client.put("/api/settings", headers=auth, json={"tool_loop_guardrails.warn_after.exact_failure": "셋"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"tool_loop_guardrails.warn_after.exact_failure": -1}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"tool_loop_guardrails.warn_after.exact_failure": True}).status_code == 422


__all__ = []
