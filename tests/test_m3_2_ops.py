"""M3-2 E~G: 기억 넛지·상한 · 세션 자동 정리 · 웹 검색 캐시 · 압축 보호 구간/재시도 · 도구 출력 상한 · 로그 회전."""

from __future__ import annotations

import json
import time

from broccoli.core import compression, maintenance, memory, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import get_tool
from broccoli.tools.base import ToolContext

TERMINAL = ("completed", "failed", "canceled")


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


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=8.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.03)
    return status


def _planner_calls(fake_llm):
    return [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def _long(i: int) -> str:
    return f"옛날이야기-{i:03d} " + "내용 " * 100


# ── E. 기억 넛지 · 상한 ───────────────────────────────────
def test_memory_char_limit_setting_controls_prompt_and_patch(client, auth, settings):
    long_text = "# 장기 기억\n" + ("- 사용자는 긴 문서를 자주 요약해 달라고 한다\n" * 20)
    assert len(long_text) > 300
    r = client.put("/api/settings", headers=auth, json={"memory.memory_char_limit": 120})
    assert r.status_code == 200
    put = client.put("/api/memory", headers=auth, json={"content": long_text})
    assert put.status_code == 200 and put.json()["prompt_limit"] == 120 and put.json()["over_limit"] is True
    got = client.get("/api/memory", headers=auth).json()
    assert got["prompt_limit"] == 120 and got["over_limit"] is True

    conn = connect(settings.db_path)
    try:
        prompt_text = memory.memory_prompt_text(conn, settings)
        assert "…(요약 상한을 넘어 뒤쪽은 생략)" in prompt_text
        assert len(prompt_text.split("…(요약 상한")[0].rstrip()) <= 120
        # 자동 패치도 같은 상한 — 120자를 넘기면 붙이지 않는다
        assert memory.append_memory_patch(settings, "- 새 기억 한 줄", limit=memory.char_limit(conn)) is False
        # 0 = 상한 없음
        repo.set_setting(conn, "memory.memory_char_limit", 0)
        full = memory.memory_prompt_text(conn, settings)
        assert "…(요약 상한" not in full and long_text.strip()[:200] in full
        assert memory.write_memory_md(settings, long_text, limit=memory.char_limit(conn))["over_limit"] is False
        assert memory.append_memory_patch(settings, "- 새 기억 한 줄", limit=memory.char_limit(conn)) is True
    finally:
        conn.close()
    assert client.put("/api/settings", headers=auth, json={"memory.memory_char_limit": -1}).status_code == 422
    # 기본값은 2,200자
    assert memory.MEMORY_PROMPT_LIMIT == 2200


def test_memory_nudge_interval_fires_on_tenth_user_turn(client, auth, fake_llm):
    _setup(client, auth, fake_llm)
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    for i in range(9):
        fake_llm.script = [_plan("respond", text=f"답 {i}")]
        run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": f"질문 {i}"}).json()["run_id"]
        assert _wait(client, auth, run_id)["status"] == "completed"
    calls_before = len(_planner_calls(fake_llm))
    assert not any("기억할 것" in m.get("content", "") for b in _planner_calls(fake_llm) for m in b["messages"])

    # 10번째 사용자 메시지 — [안내] + 기억 넛지가 프롬프트 메시지에 들어간다
    fake_llm.script = [_plan("respond", text="답 9")]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "질문 9"}).json()["run_id"]
    assert _wait(client, auth, run_id)["status"] == "completed"
    tenth = _planner_calls(fake_llm)[calls_before]
    nudge_msgs = [m for m in tenth["messages"] if m["role"] == "user" and "기억할 것" in m["content"]]
    assert nudge_msgs and "오래 남을 사실" in nudge_msgs[0]["content"]

    # 11번째에는 다시 없다
    fake_llm.script = [_plan("respond", text="답 10")]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "질문 10"}).json()["run_id"]
    assert _wait(client, auth, run_id)["status"] == "completed"
    eleventh = _planner_calls(fake_llm)[-1]
    assert not any("기억할 것:" in m.get("content", "") or "오래 남을 사실" in m.get("content", "") for m in eleventh["messages"])

    # 간격을 바꾸면 그 간격으로 동작(2로 두면 12번째에서 다시)
    assert client.put("/api/settings", headers=auth, json={"memory.nudge_interval": 2}).status_code == 200
    fake_llm.script = [_plan("respond", text="답 11")]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "질문 11"}).json()["run_id"]
    assert _wait(client, auth, run_id)["status"] == "completed"
    twelfth = _planner_calls(fake_llm)[-1]
    assert any("오래 남을 사실" in m.get("content", "") for m in twelfth["messages"])


# ── F. 자동 정리 · 웹 캐시 · 압축 보호 ────────────────────
def test_prune_sessions_respects_auto_prune_retention_and_active_runs(settings):
    conn = connect(settings.db_path)
    try:
        old = repo.create_session(conn, "아주 오래된 대화")
        recent = repo.create_session(conn, "최근 대화")
        busy = repo.create_session(conn, "오래됐지만 실행 중")
        repo.create_run(conn, busy["id"], "계속 도는 중", status="running")
        conn.execute("UPDATE sessions SET updated_at = '2020-01-01T00:00:00+09:00' WHERE id IN (?, ?)", (old["id"], busy["id"]))
        conn.commit()

        # 기본은 꺼짐 — 아무것도 지우지 않는다
        assert maintenance.prune_sessions(conn) == {"enabled": False, "deleted": 0}
        assert repo.get_setting(conn, maintenance.SETTING_LAST_PRUNE, None) is None

        # 켜면 90일 지난 대화만 삭제. 진행 중 실행이 있는 대화·최근 대화는 남긴다
        repo.set_setting(conn, "sessions.auto_prune", True)
        res = maintenance.prune_sessions(conn)
        assert res["enabled"] is True and res["deleted"] == 1
        left = {row["id"] for row in conn.execute("SELECT id FROM sessions").fetchall()}
        assert left == {recent["id"], busy["id"]}
        last = repo.get_setting(conn, maintenance.SETTING_LAST_PRUNE, None)
        assert last["deleted"] == 1 and last["at"]

        # 24시간 안에 다시 부르면 건너뛴다
        repo.create_session(conn, "새 대화")
        old2 = repo.create_session(conn, "또 오래된 대화")
        conn.execute("UPDATE sessions SET updated_at = '2020-01-01T00:00:00+09:00' WHERE id = ?", (old2["id"],))
        conn.commit()
        again = maintenance.prune_sessions(conn)
        assert again["deleted"] == 0 and again.get("skipped") is True
        # 강제 실행하면 간격을 무시한다
        forced = maintenance.prune_sessions(conn, force=True)
        assert forced["deleted"] == 1
    finally:
        conn.close()


def test_web_search_cache_hit_ttl_and_not_cached_on_empty(client, monkeypatch, settings):
    import broccoli.tools.web as web

    calls = []

    def fake_search(query, n):
        calls.append(query)
        if query == "빈결과":
            return [], "fake", ["boom"]
        return ([{"title": "결과", "url": "https://example.com/a", "snippet": f"{query} 요약"}], "fake", [])

    monkeypatch.setattr(web, "search_web", fake_search)
    conn = connect(settings.db_path)
    try:
        ctx = ToolContext(settings=settings, conn=conn)
        handler = get_tool("web_search").handler

        first = handler({"query": "브로콜리"}, ctx)
        assert first["count"] == 1 and "cached" not in first and len(calls) == 1
        cache_dir = settings.data_dir / "cache" / "web"
        files = list(cache_dir.glob("*.json"))
        assert len(files) == 1

        # 같은 검색(대소문자만 다름) → 캐시 적중, 엔진 호출 없음
        second = handler({"query": "브로콜리 "}, ctx)
        assert second["cached"] is True and second["results"][0]["url"] == "https://example.com/a"
        assert second["query"] == "브로콜리" and len(calls) == 1

        # TTL 지난 캐시는 다시 검색
        data = json.loads(files[0].read_text(encoding="utf-8"))
        data["ts"] = time.time() - 3600
        files[0].write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        third = handler({"query": "브로콜리"}, ctx)
        assert "cached" not in third and len(calls) == 2

        # different max_results is a separate cache entry
        _ = handler({"query": "브로콜리", "max_results": 3}, ctx)
        assert len(calls) == 3

        # 빈 결과·오류는 캐시하지 않는다
        empty1 = handler({"query": "빈결과"}, ctx)
        empty2 = handler({"query": "빈결과"}, ctx)
        assert empty1["count"] == 0 and empty2["count"] == 0 and calls.count("빈결과") == 2

        # 설정을 끄면 캐시를 쓰지 않는다
        repo.set_setting(conn, "web.cache_enabled", False)
        _ = handler({"query": "브로콜리"}, ctx)
        _ = handler({"query": "브로콜리"}, ctx)
        assert calls.count("브로콜리") == 5  # 앞의 3(첫 검색·TTL 만료·max_results 3) + 꺼진 상태 2번
    finally:
        conn.close()


def test_compression_protects_first_messages_and_tail_user_message(settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "보호 구간")
        # 0~13: 사용자/도우미 번갈아, 14~25: 전부 도우미(꼬리 12개에 사용자 메시지가 없음)
        for i in range(26):
            role = ("user" if i % 2 == 0 else "assistant") if i < 14 else "assistant"
            repo.add_message(conn, session["id"], role, f"옛날이야기-{i:03d} " + "내용 " * 130)
        seen = []

        def summarize(previous, transcript):
            seen.append(transcript)
            return "요약"

        info = compression.maybe_compress(conn, session["id"], summarize=summarize)
        assert info is not None
        transcript = seen[0]
        # 첫 3개(0·1·2)는 보호 → 3부터 시작
        assert "옛날이야기-000" not in transcript and "옛날이야기-003" in transcript
        # 꼬리 12개(14~25)에는 사용자 메시지가 없어 12번(사용자)까지 원문 유지 → 요약은 3~11 (9개)
        assert info["count"] == 9 and "옛날이야기-011" in transcript and "옛날이야기-012" not in transcript

        # 설정으로 보호 구간을 끌 수 있다(protect_first_n=0, min_tail_user=0 → 예전처럼 최근 12개만 원문)
        repo.set_setting(conn, "compression.protect_first_n", 0)
        repo.set_setting(conn, "compression.min_tail_user_messages", 0)
        compression.clear_summary(conn, session["id"])
        seen.clear()
        info2 = compression.maybe_compress(conn, session["id"], summarize=summarize)
        assert info2 is not None and info2["count"] == 14 and "옛날이야기-000" in seen[0]
    finally:
        conn.close()


def test_compression_retries_summarize_up_to_max_attempts(settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "재시도")
        for i in range(26):
            repo.add_message(conn, session["id"], "user" if i % 2 == 0 else "assistant", _long(i))
        attempts = []

        def flaky(previous, transcript):
            attempts.append(1)
            if len(attempts) <= 1:
                raise RuntimeError("공급자 일시 오류")
            return "두 번째에 성공한 요약"

        info = compression.maybe_compress(conn, session["id"], summarize=flaky)
        assert info is not None and info["text"] == "두 번째에 성공한 요약" and len(attempts) == 2

        # max_attempts=1 이면 한 번 실패하고 포기
        compression.clear_summary(conn, session["id"])
        repo.set_setting(conn, "compression.max_attempts", 1)
        attempts.clear()
        info2 = compression.maybe_compress(conn, session["id"], summarize=flaky)
        assert info2 is None and len(attempts) == 1

        # 빈 요약·예외가 계속되면 None(0 이하는 1회로 취급)
        repo.set_setting(conn, "compression.max_attempts", 0)
        empty_calls = []

        def empty_summary(previous, transcript):
            empty_calls.append(1)
            return ""

        assert compression.maybe_compress(conn, session["id"], summarize=empty_summary) is None
        assert len(empty_calls) == 1
    finally:
        conn.close()


# ── G. 도구 출력 상한 · 로그 회전 ─────────────────────────
def test_tool_output_limits_clip_observation(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    big = work / "big.txt"
    big.write_text("가" * 600, encoding="utf-8")
    # 단위: 줄·줄길이·전체 길이 상한이 각각 적용된다
    cfg = {"tool_output": {"max_chars": 160, "max_lines": 3, "max_line_chars": 20}}
    out = runner._obs_text("가" * 50 + "\n" + "\n".join(f"line-{i}" for i in range(10)), cfg)
    assert " …" in out and "줄 생략" in out and len(out) <= 160 + 20
    cfg_lines_only = {"tool_output": {"max_chars": 0, "max_lines": 2, "max_line_chars": 0}}
    out2 = runner._obs_text("a\nb\nc\nd", cfg_lines_only)
    assert out2 == "a\nb\n…(2줄 생략)"
    out3 = runner._obs_text("x" * 5000, None)
    assert out3.endswith(" …(생략)") and len(out3) <= runner.MAX_OBSERVATION + 10

    # 통합: 설정을 줄이면 실제 관찰이 잘려 모델에게 간다
    r = client.put("/api/settings", headers=auth, json={"tool_output.max_chars": 150})
    assert r.status_code == 200
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(big)}, thought="읽기"),
        _plan("respond", text="읽었어요."),
    ]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "big.txt 읽어줘"}).json()["run_id"]
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed"
    obs = [m for m in _planner_calls(fake_llm)[1]["messages"] if m["role"] == "user" and "[도구 결과]" in m["content"]]
    assert obs and obs[-1]["content"].endswith(" …(생략)") and "가" * 600 not in obs[-1]["content"]
    assert len(obs[-1]["content"]) <= 150 + len("[도구 결과]\n") + 12
    assert client.put("/api/settings", headers=auth, json={"tool_output.max_chars": -5}).status_code == 422


def test_rotate_logs_shifts_and_keeps_backup_count(tmp_path):
    logs = tmp_path / "logs"; logs.mkdir()
    log = logs / "app.log"

    def write(size: int) -> None:
        log.write_bytes(b"x" * size)

    write(250)
    assert maintenance.rotate_logs(logs, max_bytes=100, backup_count=3) == ["app.log"]
    assert not log.exists() and (logs / "app.log.1").exists() and not (logs / "app.log.2").exists()

    for _ in range(4):
        write(250)
        maintenance.rotate_logs(logs, max_bytes=100, backup_count=3)
    names = sorted(p.name for p in logs.iterdir())
    assert names == ["app.log.1", "app.log.2", "app.log.3"]      # 4개째는 지워진다
    # 작은 파일은 회전하지 않는다
    write(10)
    assert maintenance.rotate_logs(logs, max_bytes=100, backup_count=3) == []
    assert log.exists() and (logs / "app.log.1").exists()
    # backup_count=0 이면 백업 없이 지운다(작은 app.log 도 상한 10 을 넘으면 함께 정리된다)
    other = logs / "win.log"; other.write_bytes(b"y" * 50)
    assert maintenance.rotate_logs(logs, max_bytes=10, backup_count=0) == ["app.log", "win.log"]
    assert not other.exists() and not (logs / "win.log.1").exists() and not log.exists()
    # 상한 0 = 회전 안 함
    assert maintenance.rotate_logs(logs, max_bytes=0, backup_count=3) == []

    # Health reports last prune field (None until first prune)
    health = maintenance  # keep import used
    assert health.SETTING_LAST_PRUNE == "sessions.last_prune"
