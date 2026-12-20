"""에이전트 루프(plan→policy→execute→persist) — 승인·거부·만료·질문·자율/읽기전용·재시도."""

from __future__ import annotations

import json
import time

from broccoli.db.connection import connect


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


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


TERMINAL = ("completed", "failed", "canceled")


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=8.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.04)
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


def _planner_calls(fake_llm):
    return [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def test_loop_respond_only_and_system_prompt_has_tools(client, auth, fake_llm):
    _setup(client, auth, fake_llm)
    fake_llm.script = [_plan("respond", text="안녕하세요, 콜리예요!")]
    sid, run_id = _start(client, auth, "인사해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 0

    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[-1]["content"] == "안녕하세요, 콜리예요!"

    events = _sse(client, auth, run_id)
    assert events[-1][0] == "done" and events[-1][1]["status"] == "completed"
    assert any(t == "message" and d["text"] == "안녕하세요, 콜리예요!" for t, d in events)

    first = _planner_calls(fake_llm)[0]
    system = first["messages"][0]["content"]
    assert first["messages"][0]["role"] == "system"
    for needle in ("fs_list", "fs_write", "shell_exec", "web_search", "ask_user", "respond"):
        assert needle in system, needle


def test_loop_runs_read_tool_without_approval_then_responds(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "memo.txt"
    memo.write_text("브로콜리는 초록색이에요", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(memo)}, thought="메모를 읽어야 해"),
        _plan("respond", text="메모에 브로콜리는 초록색이라고 적혀 있어요."),
    ]
    sid, run_id = _start(client, auth, "메모 읽어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1

    events = _sse(client, auth, run_id)
    steps = [d for t, d in events if t == "step"]
    assert steps and steps[0]["tool"] == "fs_read" and steps[0]["ok"] is True
    assert not any(t == "approval" for t, _ in events)

    calls = _planner_calls(fake_llm)
    assert len(calls) == 2
    second = calls[1]["messages"]
    assert any(m["role"] == "user" and "브로콜리는 초록색이에요" in m["content"] and "[도구 결과]" in m["content"] for m in second)
    assert any(m["role"] == "assistant" and "fs_read" in m["content"] for m in second)

    rows = _db(settings, "SELECT tool, status, args_hash, idempotency_key FROM tool_calls WHERE run_id = ?", (run_id,))
    assert len(rows) == 1 and rows[0]["tool"] == "fs_read" and rows[0]["status"] == "succeeded"
    assert rows[0]["idempotency_key"] == f"{run_id}:0:fs_read" and len(rows[0]["args_hash"]) == 64
    run_steps = _db(settings, "SELECT step_no, observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
    assert len(run_steps) == 1 and "초록색" in run_steps[0]["observation"]

    msg_rows = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msg_rows[-1]["role"] == "assistant"
    usage = client.get("/api/usage?range=today", headers=auth).json()
    assert usage["today"]["calls"] == 2  # 플래너 호출 2번 모두 기록


def test_loop_write_waits_for_approval_then_runs_exactly_once(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "memo.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "# 메모\n콜리"}, thought="메모 저장"),
        _plan("respond", text="메모 파일을 만들었어요."),
    ]
    sid, run_id = _start(client, auth, "메모 저장해줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    assert not target.exists()  # 승인 전에는 실행되지 않는다

    events = _sse(client, auth, run_id)
    approvals = [d for t, d in events if t == "approval"]
    assert len(approvals) == 1
    data = approvals[0]
    assert data["tool"] == "fs_write" and "memo.md" in data["summary"] and len(data["args_hash"]) == 64
    assert data["args"]["content"] == "# 메모\n콜리" and data["expires_at"]

    row = _db(settings, "SELECT status FROM tool_calls WHERE run_id = ?", (run_id,))[0]
    assert row["status"] == "waiting_approval"

    # 잘못된 승인 id / 잘못된 decision
    bad = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": "ap_wrong", "decision": "approved"})
    assert bad.status_code == 409
    bad2 = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": data["approval_id"], "decision": "maybe"})
    assert bad2.status_code == 422
    still = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert still["status"] == "waiting_approval" and not target.exists()

    ok = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": data["approval_id"], "decision": "approved"})
    assert ok.status_code == 200 and ok.json() == {"ok": True, "run_status": "queued"}
    status2 = _wait(client, auth, run_id)
    assert status2["status"] == "completed" and status2["step_no"] == 1
    assert target.read_text(encoding="utf-8") == "# 메모\n콜리"

    calls = _planner_calls(fake_llm)
    assert len(calls) == 2  # 승인 후에는 계획을 다시 묻는다(저장된 호출을 실행한 뒤)
    assert any("memo.md" in m["content"] and m["role"] == "user" and "[도구 결과]" in m["content"] for m in calls[1]["messages"])
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msgs[-1]["content"] == "메모 파일을 만들었어요."
    tc = _db(settings, "SELECT status FROM tool_calls WHERE run_id = ?", (run_id,))
    assert [r["status"] for r in tc] == ["succeeded"]  # 한 번만 실행(호출 1건)
    ap = _db(settings, "SELECT decision FROM approvals")
    assert ap[0]["decision"] == "approved"

    # 이미 처리된 승인 ID 재전송(중복 클릭·replay)은 v0.5.6부터 멱등 성공 — 에러 문구를 쌓지 않는다
    again = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": data["approval_id"], "decision": "approved"})
    assert again.status_code == 200
    body_again = again.json()
    assert body_again["ok"] is True and body_again["already_handled"] is True and body_again["decision"] == "approved"


def test_loop_reject_does_not_execute_and_replans(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "nope.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "x"}, thought="저장"),
        _plan("respond", text="알겠어요. 파일은 만들지 않았어요."),
    ]
    sid, run_id = _start(client, auth, "저장해줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    data = [d for t, d in _sse(client, auth, run_id) if t == "approval"][0]

    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": data["approval_id"], "decision": "rejected"})
    assert r.status_code == 200 and r.json()["ok"] is True
    status2 = _wait(client, auth, run_id)
    assert status2["status"] == "completed" and status2["step_no"] == 1
    assert not target.exists()

    calls = _planner_calls(fake_llm)
    assert any("거부" in m["content"] and m["role"] == "user" for m in calls[1]["messages"])
    events = _sse(client, auth, run_id)
    assert any(t == "notice" and "취소" in d.get("text", "") for t, d in events)
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msgs[-1]["content"] == "알겠어요. 파일은 만들지 않았어요."


def test_loop_expired_approval_is_canceled_and_not_executed(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "late.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_ttl_s=2)
    fake_llm.script = [_plan("tool", tool="fs_write", args={"path": str(target), "content": "x"})]
    sid, run_id = _start(client, auth, "저장해줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    data = [d for t, d in _sse(client, auth, run_id) if t == "approval"][0]

    time.sleep(2.4)  # TTL(2초) 지나게 둔다
    after = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert after["status"] == "canceled" and after["stop_reason"] == "approval_expired"
    assert not target.exists()
    assert _db(settings, "SELECT decision FROM approvals")[0]["decision"] == "expired"
    assert _db(settings, "SELECT status FROM tool_calls")[0]["status"] == "canceled"
    late = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": data["approval_id"], "decision": "approved"})
    assert late.status_code == 409 and not target.exists()


def test_loop_ask_user_then_continue_with_answer(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    fake_llm.script = [
        _plan("ask_user", question="어느 폴더를 말씀하시는 건가요?"),
        _plan("respond", text="다운로드 폴더를 확인했어요."),
    ]
    sid, run_id = _start(client, auth, "그 폴더 좀 봐줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_input",))
    assert status["status"] == "waiting_input" and status["pending_question"] == "어느 폴더를 말씀하시는 건가요?"
    events = _sse(client, auth, run_id)
    assert events[-1][0] == "question" and events[-1][1]["question"] == "어느 폴더를 말씀하시는 건가요?"

    # 잘못된 입력
    assert client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "  "}).status_code == 422
    assert client.post("/api/runs/nope/input", headers=auth, json={"answer": "x"}).status_code == 404

    r = client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "다운로드 폴더요"})
    assert r.status_code == 200 and r.json()["ok"] is True
    status2 = _wait(client, auth, run_id)
    assert status2["status"] == "completed" and status2["step_no"] == 1 and status2["pending_question"] is None

    calls = _planner_calls(fake_llm)
    assert len(calls) == 2
    assert any(m["role"] == "user" and m["content"] == "다운로드 폴더요" for m in calls[1]["messages"])
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert [m["role"] for m in msgs] == ["user", "user", "assistant"]
    assert msgs[-1]["content"] == "다운로드 폴더를 확인했어요."
    # 순서: 질문 단계의 관찰이 저장돼 있다
    steps = _db(settings, "SELECT step_no, observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
    assert steps[0]["observation"] == "사용자 답변: 다운로드 폴더요"
    # 이미 완료된 실행에 input → 409
    assert client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "또"}).status_code == 409


def test_loop_autonomy_writes_without_approval_but_delete_asks(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "auto.txt"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="autonomy")
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "자율 모드"}, thought="저장"),
        _plan("tool", tool="fs_delete", args={"path": str(target)}, thought="정리"),
        _plan("respond", text="정리했어요."),
    ]
    sid, run_id = _start(client, auth, "파일 만들고 지워줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval" and status["step_no"] == 1
    assert target.exists() and target.read_text(encoding="utf-8") == "자율 모드"  # 쓰기는 승인 없이 실행됐다
    data = [d for t, d in _sse(client, auth, run_id) if t == "approval"][-1]
    assert data["tool"] == "fs_delete"

    ok = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": data["approval_id"], "decision": "approved"})
    assert ok.status_code == 200
    status2 = _wait(client, auth, run_id)
    assert status2["status"] == "completed" and status2["step_no"] == 2
    assert not target.exists()  # 지워졌다(휴지통으로)
    assert list((tmp_path / "Broccoli" / "trash").glob("*auto.txt"))


def test_loop_readonly_mode_denies_write_as_observation(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "blocked.txt"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="readonly")
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "x"}),
        _plan("respond", text="읽기 전용 모드라 파일을 만들 수 없어요."),
    ]
    sid, run_id = _start(client, auth, "저장해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    assert not target.exists()
    events = _sse(client, auth, run_id)
    assert not any(t == "approval" for t, _ in events)
    assert any(t == "step" and d["ok"] is False for t, d in events)
    calls = _planner_calls(fake_llm)
    assert any("읽기 전용" in m["content"] for m in calls[1]["messages"])


def test_loop_invalid_args_and_unknown_tool_become_observations(client, auth, fake_llm):
    _setup(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={}),
        _plan("tool", tool="no_such_tool", args={}),
        _plan("respond", text="죄송해요, 다시 시도했지만 읽지 못했어요."),
    ]
    sid, run_id = _start(client, auth, "뭔가 읽어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 2
    calls = _planner_calls(fake_llm)
    assert len(calls) == 3
    assert any("필수 인자 'path'" in m["content"] for m in calls[1]["messages"])
    assert any("no_such_tool" in m["content"] and "없습니다" in m["content"] for m in calls[2]["messages"])


def test_loop_planner_invalid_three_times_stops_with_empty_response_guard(client, auth, fake_llm):
    # M3-1: 빈/해석 불가 플래너 응답이 3회 누적되면 agent.empty_response_guard 로 멈춘다(가드를 끄면 예전처럼 2회에서 planner_output_invalid).
    _setup(client, auth, fake_llm)
    fake_llm.script = ["이건 JSON 이 아니에요", "여전히 JSON 이 아니에요", "세 번째도 JSON 이 아니에요"]
    sid, run_id = _start(client, auth, "안녕")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "empty_response_guard"
    events = _sse(client, auth, run_id)
    types = [t for t, _ in events]
    assert "error" in types and types[-1] == "done" and events[-1][1]["status"] == "failed"
    calls = _planner_calls(fake_llm)
    assert len(calls) == 3 and any("올바른 JSON" in m["content"] for m in calls[1]["messages"])
    assert any("올바른 JSON" in m["content"] for m in calls[2]["messages"])


def test_loop_max_steps_exceeded(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    # 반복 가드(같은 호출·같은 결과 무진행)에 걸리지 않게 서로 다른 파일을 읽는다
    files = []
    for i in range(61):
        path = work / f"m{i}.txt"
        path.write_text(f"내용 {i}", encoding="utf-8")
        files.append(path)
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [_plan("tool", tool="fs_read", args={"path": str(p)}) for p in files]
    sid, run_id = _start(client, auth, "계속 보기")
    status = _wait(client, auth, run_id, timeout=35.0)
    assert status["status"] == "failed" and status["stop_reason"] == "max_steps_exceeded"
    assert status["step_no"] == 60
    assert len(_planner_calls(fake_llm)) == 60


def test_loop_cancel_while_waiting_and_while_running(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "c.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [_plan("tool", tool="fs_write", args={"path": str(target), "content": "x"})]
    sid, run_id = _start(client, auth, "저장")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    r = client.post(f"/api/runs/{run_id}/cancel", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "canceled" and r.json()["cancel_requested"] is False
    events = _sse(client, auth, run_id)
    assert events[-1] == ("done", {"status": "canceled"})
    assert not target.exists()
    # 이미 취소된 실행을 다시 취소하면 ok False
    r2 = client.post(f"/api/runs/{run_id}/cancel", headers=auth)
    assert r2.json()["ok"] is False and r2.json()["status"] == "canceled"


def test_crash_restart_resumes_from_saved_step_without_double_write(client, auth, fake_llm, tmp_path, settings):
    """인수 조건: 강제 종료 후 재시작해도 저장된 단계부터 이어지고, 쓰기 부작용이 두 번 일어나지 않는다."""
    from broccoli.core import runner
    from broccoli.db import repo

    work = tmp_path / "work"
    work.mkdir()
    target = work / "memo.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "v1"}, thought="저장"),
        _plan("respond", text="저장했어요."),
    ]
    sid, run_id = _start(client, auth, "저장해줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    data = [d for t, d in _sse(client, auth, run_id) if t == "approval"][0]

    # 승인 응답을 저장한 직후 프로세스가 강제 종료됐다고 가정(스레드는 아직 시작 못 함)
    conn = connect(settings.db_path)
    try:
        repo.decide_approval(conn, data["approval_id"], "approved")
        repo.update_run(conn, run_id, status="queued", resume_kind="approval", pending_tool_call_id=data["tool_call_id"])
    finally:
        conn.close()

    # 재시작: 메모리에 아무것도 없는 상태에서 저장된 DB만 보고 이어 달린다
    runner.execute_run(settings, run_id)
    st = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert st["status"] == "completed" and st["step_no"] == 1
    assert target.read_text(encoding="utf-8") == "v1"

    # 같은 실행 지점이 다시 전달돼도(크래시 직후 재시도) 이미 성공한 도구 호출은 다시 실행하지 않는다
    target.write_text("사용자가 나중에 고친 내용", encoding="utf-8")
    fake_llm.script = [_plan("respond", text="이미 저장돼 있어요.")]
    conn = connect(settings.db_path)
    try:
        repo.update_run(conn, run_id, status="queued", resume_kind="approval",
                        pending_tool_call_id=data["tool_call_id"], step_no=0)
    finally:
        conn.close()
    runner.execute_run(settings, run_id)
    st2 = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert st2["status"] == "completed"
    assert target.read_text(encoding="utf-8") == "사용자가 나중에 고친 내용"  # 덮어쓰지 않았다
    assert len(_db(settings, "SELECT id FROM tool_calls WHERE run_id = ?", (run_id,))) == 1
    assert len(_db(settings, "SELECT id FROM run_steps WHERE run_id = ? AND step_no = 0", (run_id,))) == 1
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert [m["content"] for m in msgs if m["role"] == "assistant"] == ["저장했어요.", "이미 저장돼 있어요."]
    assert _db(settings, "SELECT COUNT(*) AS n FROM run_events WHERE run_id = ? AND type = 'done'", (run_id,))[0]["n"] >= 1
