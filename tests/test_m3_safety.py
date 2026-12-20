"""M3-1 B~E: 프롬프트 실행 규율 · 검증 강제(verify_on_stop) · 실행 안전 4종 · 질문 만료(clarify_timeout)."""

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


def _model_calls(fake_llm, model: str):
    return [b for b in _planner_calls(fake_llm) if b.get("model") == model]


def _messages(client, auth, sid):
    return client.get(f"/api/sessions/{sid}/messages", headers=auth).json()


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _exec_sql(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


# ── B. 프롬프트 실행 규율 블록 ─────────────────────────────
def test_prompt_guidance_blocks_default_on_and_can_be_empty():
    from broccoli.core import prompts

    prompt = prompts.build_system_prompt(goal="안녕")
    for header in ("## 실행 규율 — 끝까지", "## 도구 사용", "## 실행 규율 — 확인", "## 스스로 검증", "## 정보 모으기"):
        assert header in prompt, header
    # 지침 블록은 불변 규칙(HARD_RULES)보다 앞, 기존 규칙·이름 규칙은 그대로
    assert prompt.index("## 정보 모으기") < prompt.index("## 지켜야 할 규칙 (변경 불가)")
    assert "저는 사용자님의 브로, 콜리에요!" in prompt and "## 응답 형식" in prompt
    # 특정 블록만 켜기 / 빈 집합이면 모두 빠진다
    only = prompts.build_system_prompt(goal="안녕", guidance=frozenset({"execution"}))
    assert "## 실행 규율 — 확인" in only and "## 도구 사용" not in only and "## 스스로 검증" not in only
    none = prompts.build_system_prompt(goal="안녕", guidance=frozenset())
    for header in ("## 실행 규율 — 끝까지", "## 도구 사용", "## 실행 규율 — 확인", "## 스스로 검증", "## 정보 모으기"):
        assert header not in none, header


def test_runner_passes_only_enabled_guidance_blocks(client, auth, fake_llm):
    _setup(client, auth, fake_llm)
    fake_llm.script = [_plan("respond", text="안녕하세요!")]
    sid, run_id = _start(client, auth, "인사")
    assert _wait(client, auth, run_id)["status"] == "completed"
    system = _planner_calls(fake_llm)[0]["messages"][0]["content"]
    for header in ("## 실행 규율 — 끝까지", "## 도구 사용", "## 실행 규율 — 확인", "## 스스로 검증", "## 정보 모으기"):
        assert header in system, header

    r = client.put("/api/settings", headers=auth, json={
        "agent.task_completion_guidance": False, "agent.execution_guidance": False,
        "agent.parallel_tool_call_guidance": False, "agent.verify_on_stop": False,
    })
    assert r.status_code == 200, r.text
    fake_llm.script = [_plan("respond", text="또 안녕하세요!")]
    sid2, run_id2 = _start(client, auth, "인사 둘")
    assert _wait(client, auth, run_id2)["status"] == "completed"
    system2 = _planner_calls(fake_llm)[1]["messages"][0]["content"]
    assert "## 도구 사용" in system2
    for header in ("## 실행 규율 — 끝까지", "## 실행 규율 — 확인", "## 스스로 검증", "## 정보 모으기"):
        assert header not in system2, header
    # 불리언 설정에 문자열을 넣으면 422
    assert client.put("/api/settings", headers=auth, json={"agent.verify_on_stop": "yes"}).status_code == 422


# ── C. 검증 강제(verify_on_stop) ───────────────────────────
def test_verify_on_stop_nudges_once_after_code_write_until_read_back(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"; work.mkdir()
    target = work / "tool.py"
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "print('hi')\n"}, thought="코드 작성"),
        _plan("respond", text="다 됐어요."),
        _plan("tool", tool="fs_read", args={"path": str(target)}, thought="다시 읽어 확인"),
        _plan("respond", text="확인했어요. print('hi') 한 줄짜리 파일이에요."),
    ]
    sid, run_id = _start(client, auth, "파이썬 파일 만들어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 3
    assert target.read_text(encoding="utf-8") == "print('hi')\n"

    calls = _planner_calls(fake_llm)
    assert len(calls) == 4
    # 두 번째 respond 는 막히고, 넛지 문구가 다음 계획 호출의 메시지에 들어간다
    assert any(m["role"] == "user" and "검증한 기록이 없어요" in m["content"] for m in calls[2]["messages"])
    nudges = [r for r in _db(settings, "SELECT plan_json, observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
              if "verify_nudge" in r["plan_json"]]
    assert len(nudges) == 1 and "검증한 기록이 없어요" in nudges[0]["observation"]
    msgs = _messages(client, auth, sid)
    assert [m["content"] for m in msgs if m["role"] == "assistant"] == ["확인했어요. print('hi') 한 줄짜리 파일이에요."]


def test_verify_on_stop_skips_docs_and_lets_answer_through_after_max_nudges(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    # ① 문서(.md)만 고치면 검증을 요구하지 않는다
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(work / "notes.md"), "content": "# 메모"}, thought="메모 저장"),
        _plan("respond", text="메모를 저장했어요."),
    ]
    sid, run_id = _start(client, auth, "메모 저장해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    assert len(_planner_calls(fake_llm)) == 2
    assert not _db(settings, "SELECT id FROM run_steps WHERE run_id = ? AND plan_json LIKE '%verify_nudge%'", (run_id,))

    # ② 코드 파일을 고친 뒤 검증 없이 계속 답해도 넛지 상한(기본 2회)을 채우면 통과시킨다
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(work / "app.py"), "content": "x = 1\n"}, thought="코드 작성"),
        _plan("respond", text="끝1"),
        _plan("respond", text="끝2"),
        _plan("respond", text="끝3"),
    ]
    sid2, run_id2 = _start(client, auth, "앱 만들어줘")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed" and status2["step_no"] == 3
    nudges = _db(settings, "SELECT id FROM run_steps WHERE run_id = ? AND plan_json LIKE '%verify_nudge%'", (run_id2,))
    assert len(nudges) == 2
    assert _messages(client, auth, sid2)[-1]["content"] == "끝3"
    assert len(_planner_calls(fake_llm)) == 6


# ── D. 실행 안전 4종 ───────────────────────────────────────
def test_transient_error_is_retried_on_same_model_then_succeeds(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner

    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup(client, auth, fake_llm)
    # v0.6.0: 기본 재시도 1회(최대 2회 시도) → 실패 1번 + 두 번째에 성공
    fake_llm.fail_next = [(500, '{"error":{"message":"temporary boom"}}')]
    fake_llm.script = [_plan("respond", text="다시 성공했어요.")]
    sid, run_id = _start(client, auth, "재시도 확인")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    calls = _model_calls(fake_llm, "fake/model-a")
    assert len(calls) == 2  # 실패 1번 + 두 번째에 성공
    assert _messages(client, auth, sid)[-1]["content"] == "다시 성공했어요."
    usage = client.get("/api/usage?range=today", headers=auth).json()
    assert usage["today"]["calls"] == 1  # 성공한 호출만 사용량에 남는다


def test_auth_error_is_not_retried_and_does_not_fall_back(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner

    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup(client, auth, fake_llm, **{"llm.fallback_model": {"provider": "custom", "model": "fake/model-b"}})
    fake_llm.fail_next = [(401, '{"error":{"message":"Invalid API key"}}')]
    fake_llm.script = [_plan("respond", text="안 와야 하는 답")]
    sid, run_id = _start(client, auth, "키 오류 확인")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "auth"
    assert len(_model_calls(fake_llm, "fake/model-a")) == 1
    assert len(_model_calls(fake_llm, "fake/model-b")) == 0

    # 영구 오류(400)는 재시도하지 않고 바로 2순위 모델로 넘어간다
    fake_llm.requests.clear()
    fake_llm.fail_next = [(400, '{"error":{"message":"bad request"}}')]
    fake_llm.script = [_plan("respond", text="2순위가 답했어요.")]
    sid2, run_id2 = _start(client, auth, "영구 오류 확인")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed"
    assert len(_model_calls(fake_llm, "fake/model-a")) == 1
    assert len(_model_calls(fake_llm, "fake/model-b")) == 1
    assert _messages(client, auth, sid2)[-1]["content"] == "2순위가 답했어요."


def test_run_budget_seconds_exceeded_stops_run(client, auth, fake_llm):
    assert client.put("/api/settings", headers=auth, json={"agent.run_budget_seconds": -1}).status_code == 422
    _setup(client, auth, fake_llm)
    # 아주 짧은 예산 → 첫 계획 요청 전에 멈춘다
    ok = client.put("/api/settings", headers=auth, json={"agent.run_budget_seconds": 0.000001})
    assert ok.status_code == 200 and ok.json()["settings"]["agent.run_budget_seconds"] == 0.000001
    fake_llm.script = [_plan("respond", text="안 불려야 함")]
    sid, run_id = _start(client, auth, "시간 예산")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "run_budget_exceeded"
    assert "시간" in (status.get("error") or "")
    assert len(_planner_calls(fake_llm)) == 0


def test_step_budget_warning_hint_appears_at_75_percent(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    files = []
    for i in range(45):
        path = work / f"f{i}.txt"
        path.write_text(f"내용 {i}", encoding="utf-8")
        files.append(path)
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [_plan("tool", tool="fs_read", args={"path": str(p)}, thought="읽기") for p in files] + [
        _plan("respond", text="45개 다 읽었어요.")]
    sid, run_id = _start(client, auth, "파일 45개 읽어줘")
    status = _wait(client, auth, run_id, timeout=25.0)
    assert status["status"] == "completed" and status["step_no"] == 45
    calls = _planner_calls(fake_llm)
    assert len(calls) == 46
    # 기본 상한 60단계의 75%(45단계)를 쓴 뒤(46번째 계획 호출) 단계 상한 임박 안내가 붙는다
    assert not any("단계 상한이 가까워요" in m["content"] for m in calls[44]["messages"])
    assert any(m["role"] == "user" and "단계 상한이 가까워요" in m["content"] for m in calls[45]["messages"])


def test_empty_response_guard_stops_after_three_bad_replies(client, auth, fake_llm):
    _setup(client, auth, fake_llm)
    fake_llm.script = ["빈 응답 1", "빈 응답 2", "빈 응답 3", _plan("respond", text="안 와야 함")]
    sid, run_id = _start(client, auth, "빈 응답")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "empty_response_guard"
    assert "빈 응답" in (status.get("error") or "")
    calls = _planner_calls(fake_llm)
    assert len(calls) == 3
    assert not any("올바른 JSON" in m["content"] for m in calls[0]["messages"])
    assert all(any("올바른 JSON" in m["content"] for m in c["messages"]) for c in calls[1:3])

    # 두 번 틀리고 세 번째에 바른 JSON 이면 그대로 진행한다
    fake_llm.script = ["빈 응답", "또 빈 응답", _plan("respond", text="세 번째에 성공했어요.")]
    sid2, run_id2 = _start(client, auth, "교정 성공")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed"
    assert _messages(client, auth, sid2)[-1]["content"] == "세 번째에 성공했어요."
    assert len(_planner_calls(fake_llm)) == 6

    # 가드를 끄면 예전처럼 두 번에서 planner_output_invalid 로 멈춘다
    assert client.put("/api/settings", headers=auth, json={"agent.empty_response_guard": False}).status_code == 200
    fake_llm.script = ["빈 응답", "또 빈 응답"]
    sid3, run_id3 = _start(client, auth, "가드 끔")
    status3 = _wait(client, auth, run_id3)
    assert status3["status"] == "failed" and status3["stop_reason"] == "planner_output_invalid"
    assert len(_planner_calls(fake_llm)) == 8


# ── E. 질문 만료(clarify_timeout) ──────────────────────────
def test_clarify_timeout_cancels_unanswered_question(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    fake_llm.script = [_plan("ask_user", question="어떤 폴더를 볼까요?")]
    sid, run_id = _start(client, auth, "폴더 목록 보여줘")
    status = _wait(client, auth, run_id, ("waiting_input", "completed", "failed", "canceled"))
    assert status["status"] == "waiting_input" and status["pending_question"] == "어떤 폴더를 볼까요?"

    # 방금 띄운 질문은 아직 만료되지 않는다
    assert client.get(f"/api/runs/{run_id}", headers=auth).json()["status"] == "waiting_input"

    # 질문을 띄운 시각을 91초 전으로 되돌린다 → 다음 조회에서 만료 정리
    _exec_sql(settings, "UPDATE runs SET updated_at = '2020-01-01T00:00:00+09:00' WHERE id = ?", (run_id,))
    status = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert status["status"] == "canceled" and status["stop_reason"] == "clarify_timeout"
    assert status["pending_question"] is None
    events = _db(settings, "SELECT type, payload_json FROM run_events WHERE run_id = ? ORDER BY id", (run_id,))
    assert events[-1]["type"] == "done" and json.loads(events[-1]["payload_json"])["status"] == "canceled"
    assert any(e["type"] == "notice" and "답이 없어" in json.loads(e["payload_json"])["text"] for e in events)
    # 만료된 실행에는 답을 넣을 수 없다(409)
    r = client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "바탕화면"})
    assert r.status_code == 409


def test_clarify_timeout_zero_disables_expiry(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    assert client.put("/api/settings", headers=auth, json={"agent.clarify_timeout": 0}).status_code == 200
    assert client.put("/api/settings", headers=auth, json={"agent.clarify_timeout": "90초"}).status_code == 422
    fake_llm.script = [_plan("ask_user", question="계속할까요?")]
    sid, run_id = _start(client, auth, "계속할까")
    status = _wait(client, auth, run_id, ("waiting_input", "completed", "failed", "canceled"))
    assert status["status"] == "waiting_input"
    _exec_sql(settings, "UPDATE runs SET updated_at = '2020-01-01T00:00:00+09:00' WHERE id = ?", (run_id,))
    assert client.get(f"/api/runs/{run_id}", headers=auth).json()["status"] == "waiting_input"
    # 0 = 끄기 → 아무리 오래돼도 그대로 대기. 답을 넣으면 정상 재개된다
    fake_llm.script = [_plan("respond", text="좋아요, 계속할게요.")]
    r = client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "응"})
    assert r.status_code == 200
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed"
