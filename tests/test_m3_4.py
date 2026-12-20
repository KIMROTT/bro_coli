"""M3-4: 모델·도구 확장 — 작업별 보조 모델 슬롯 · 자동 제목 · 폴백 목록 · 폴더 지침 · 상태 진단/시간대 · 외부 스킬."""

from __future__ import annotations

import json
import time
from pathlib import Path

from broccoli.core import doctor, instructions, title
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import registry

TERMINAL = ("completed", "failed", "canceled")


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


MEM_EMPTY = json.dumps({"items": [], "memory_md_patch": ""}, ensure_ascii=False)


def _setup(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def _start(client, auth, text="요청", session_id=None):
    sid = session_id or client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _wait(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in TERMINAL:
            return status
        time.sleep(0.03)
    return status


def _wait_for(fn, timeout=8.0, step=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(step)
    return None


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _calls(fake_llm, model=None):
    out = [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    if model is not None:
        out = [b for b in out if b.get("model") == model]
    return out


def _events(client, auth, run_id):
    out = []
    with client.stream("GET", f"/api/runs/{run_id}/events", headers=auth) as resp:
        etype = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                etype = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                out.append((etype, json.loads(line.split(":", 1)[1].strip())))
    return out


# ── A. 작업별 보조 모델 슬롯 · 자동 제목 ─────────────────────────────────
def test_slot_target_priority_and_settings_validation(client, auth, settings):
    slot = {"provider": "custom", "model": "fake/model-b"}
    r = client.put("/api/settings", headers=auth, json={"auxiliary.compression": slot})
    assert r.status_code == 200 and r.json()["settings"]["auxiliary.compression"] == slot
    conn = connect(settings.db_path)
    try:
        assert registry.slot_target(conn, "compression") == slot
        assert registry.aux_target(conn, "compression") == slot
        assert registry.aux_target(conn, "title") is None          # 슬롯 없음 → aux_model 도 없음 → None
        repo.set_setting(conn, "llm.aux_model", {"provider": "custom", "model": "fake/model-a"})
        assert registry.aux_target(conn, "title") == {"provider": "custom", "model": "fake/model-a"}  # 슬롯 → aux_model
        assert registry.aux_target(conn, "compression") == slot     # 슬롯이 aux_model 보다 우선
        assert registry.aux_target(conn) == {"provider": "custom", "model": "fake/model-a"}           # 하위 호환
        try:
            registry.slot_target(conn, "approval")  # 없는 슬롯
            raise AssertionError("알 수 없는 슬롯은 ValueError 여야 한다")
        except ValueError:
            pass
    finally:
        conn.close()
    # 지우기(null) · 잘못된 값 422
    cleared = client.put("/api/settings", headers=auth, json={"auxiliary.compression": None})
    assert cleared.status_code == 200 and cleared.json()["settings"].get("auxiliary.compression") is None
    assert client.put("/api/settings", headers=auth, json={"auxiliary.title": {"provider": "nope", "model": "x"}}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"auxiliary.reflection": {"provider": "custom", "model": " "}}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"auxiliary.title": "model"}) .status_code == 422


def test_runner_compression_uses_compression_slot_first(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm,
           **{"llm.aux_model": {"provider": "custom", "model": "fake/model-a"},
              "auxiliary.compression": {"provider": "custom", "model": "fake/model-b"}})
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    conn = connect(settings.db_path)
    try:
        for i in range(26):
            repo.add_message(conn, sid, "user" if i % 2 == 0 else "assistant", f"옛날이야기-{i:03d} " + "가나다라마바사 " * 40)
    finally:
        conn.close()
    fake_llm.script = [
        "오래된 대화 요약: 예산 4200만원",
        _plan("respond", text="기억하고 있어요."),
    ]
    sid, run_id = _start(client, auth, "우리 예산 얼마였지?", session_id=sid)
    assert _wait(client, auth, run_id)["status"] == "completed"
    compress_calls = [b for b in _calls(fake_llm) if "긴 대화의 앞부분을 요약" in b["messages"][0]["content"]]
    assert len(compress_calls) == 1 and compress_calls[0]["model"] == "fake/model-b"   # 슬롯 모델(aux_model 아님)
    chat_call = [b for b in _calls(fake_llm) if b not in compress_calls][-1]
    assert chat_call["model"] == "fake/model-a"
    assert "## 이전 대화 요약 (오래된 메시지는 압축됨)" in chat_call["messages"][0]["content"]
    usages = _db(settings, "SELECT model FROM llm_usage WHERE purpose = 'compress'")
    assert [u["model"] for u in usages] == ["fake/model-b"]


def test_reflection_targets_use_reflection_slot_then_aux_then_primary(settings):
    from broccoli.core import reflection

    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.primary_model", {"provider": "custom", "model": "fake/model-a"})
        repo.set_setting(conn, "llm.fallback_models", [{"provider": "custom", "model": "fake/fb1"}])
        assert reflection._targets(conn, "reflection") == [
            {"provider": "custom", "model": "fake/model-a"}, {"provider": "custom", "model": "fake/fb1"}]
        repo.set_setting(conn, "llm.aux_model", {"provider": "custom", "model": "fake/model-aux"})
        assert reflection._targets(conn, "reflection") == [{"provider": "custom", "model": "fake/model-aux"}]
        repo.set_setting(conn, "auxiliary.reflection", {"provider": "custom", "model": "fake/model-r"})
        assert reflection._targets(conn, "reflection") == [{"provider": "custom", "model": "fake/model-r"}]
        assert reflection._targets(conn) == [{"provider": "custom", "model": "fake/model-aux"}]  # 슬롯 없으면 aux_model
    finally:
        conn.close()


def test_sanitize_title_rules():
    s = title.sanitize_title
    assert s('  "브로콜리 영양 팁"  ') == "브로콜리 영양 팁"
    assert s("# 대화 제목: 파이썬 정렬 질문") == "파이썬 정렬 질문"
    assert s("제목: 「정리」\n설명은 무시") == "「정리」"
    assert s("```\n첫 줄 제목\n둘째 줄\n```") == "첫 줄 제목"
    assert s("- 불릿 제목") == "불릿 제목"
    long = "가" * 40
    assert s(long) == "가" * title.TITLE_MAX_CHARS
    assert s("   \n  ") == ""


def test_title_direct_success_uses_slot_records_usage_and_clears_marker(client, auth, fake_llm, settings):
    slot = {"provider": "custom", "model": "fake/model-b"}
    _setup(client, auth, fake_llm, **{"auxiliary.title": slot, "title.auto": True})
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "새 대화")
        sid = sess["id"]
        repo.update_session(conn, sid, title="브로콜리 영양 성분과 조리 팁 알려줘 그리고 더 길게")
        title.mark_auto_title(conn, sid)
        assert title.is_auto_title(conn, sid)
        run = repo.create_run(conn, sid, "브로콜리 영양 성분과 조리 팁 알려줘", status="completed")
        fake_llm.script = ['제목: "브로콜리 영양과 조리 팁"\n설명은 버린다']
        got = title.maybe_generate_title(settings, conn, run["id"])
        assert got == "브로콜리 영양과 조리 팁"
        assert repo.get_session(conn, sid)["title"] == got
        assert not title.is_auto_title(conn, sid)                         # 표식 제거 → 다시 짓지 않는다
        calls = _calls(fake_llm, "fake/model-b")
        assert len(calls) == 1 and "제목" in calls[0]["messages"][0]["content"]
        usage = _db(settings, "SELECT purpose, provider, model FROM llm_usage WHERE purpose = 'title'")
        assert usage == [{"purpose": "title", "provider": "custom", "model": "fake/model-b"}]
        ev = _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'title'", (run["id"],))
        assert len(ev) == 1 and json.loads(ev[0]["payload_json"]) == {"session_id": sid, "title": got}
        # 표식이 없으면 다시 불러도 호출하지 않는다
        before = len(fake_llm.requests)
        assert title.maybe_generate_title(settings, conn, run["id"]) is None
        assert len(fake_llm.requests) == before
    finally:
        conn.close()


def test_title_gives_up_after_three_failures(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm, **{"title.auto": True})
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "새 대화")
        sid = sess["id"]
        repo.update_session(conn, sid, title="처음 채운 제목")
        title.mark_auto_title(conn, sid)
        run = repo.create_run(conn, sid, "요청", status="completed")
        fake_llm.script = ["   ", "\n\n", "  "]
        assert title.maybe_generate_title(settings, conn, run["id"]) is None
        assert repo.get_setting(conn, title.marker_key(sid)) == 1
        assert title.maybe_generate_title(settings, conn, run["id"]) is None
        assert repo.get_setting(conn, title.marker_key(sid)) == 2
        assert title.maybe_generate_title(settings, conn, run["id"]) is None
        assert repo.get_setting(conn, title.marker_key(sid)) is None     # 3회 실패 → 포기
        assert repo.get_session(conn, sid)["title"] == "처음 채운 제목"    # 원래 제목 유지
        before = len(fake_llm.requests)
        assert title.maybe_generate_title(settings, conn, run["id"]) is None
        assert len(fake_llm.requests) == before
    finally:
        conn.close()


def test_title_not_generated_for_user_titled_session_or_when_auto_off(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm, **{"title.auto": True})
    # 사용자가 제목을 정해 만든 대화 → 첫 메시지가 제목을 덮지도, 표식을 남기지도 않는다
    sid = client.post("/api/sessions", headers=auth, json={"title": "내가 정한 제목"}).json()["id"]
    fake_llm.script = [_plan("respond", text="네.")]
    _sid, run_id = _start(client, auth, "첫 질문입니다", session_id=sid)
    assert _wait(client, auth, run_id)["status"] == "completed"       # 스레드가 끝난 뒤에 요청 수를 센다
    conn = connect(settings.db_path)
    try:
        sess = repo.get_session(conn, sid)
        assert sess["title"] == "내가 정한 제목" and not title.is_auto_title(conn, sid)
        run = repo.create_run(conn, sid, "첫 질문입니다", status="completed")
        before = len(fake_llm.requests)
        assert title.maybe_generate_title(settings, conn, run["id"]) is None
        # title.auto=false 면 표식이 있어도 호출하지 않고 표식을 남긴다
        repo.set_setting(conn, "title.auto", False)
        sid2 = repo.create_session(conn, "새 대화")
        repo.update_session(conn, sid2["id"], title="자동 제목")
        title.mark_auto_title(conn, sid2["id"])
        run2 = repo.create_run(conn, sid2["id"], "요청", status="completed")
        assert title.maybe_generate_title(settings, conn, run2["id"]) is None
        assert len(fake_llm.requests) == before and title.is_auto_title(conn, sid2["id"])
    finally:
        conn.close()


def test_title_generated_in_background_after_first_run(reflect_client, auth, fake_llm):
    client, rsettings = reflect_client
    _setup(client, auth, fake_llm, **{"title.auto": True})
    fake_llm.script = [
        _plan("respond", text="브로콜리에는 비타민C가 많아요."),
        '제목: "브로콜리 영양 질문"',
        MEM_EMPTY,
    ]
    sid, run_id = _start(client, auth, "브로콜리 영양 성분이 뭐가 있어?")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed"
    # 첫 메시지 시점에는 첫 40자가 임시 제목
    ev = _wait_for(lambda: _db(rsettings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'title'", (run_id,)))
    assert ev, "백그라운드 제목 이벤트가 없습니다"
    assert json.loads(ev[0]["payload_json"])["title"] == "브로콜리 영양 질문"
    assert _db(rsettings, "SELECT title FROM sessions WHERE id = ?", (sid,))[0]["title"] == "브로콜리 영양 질문"
    assert not title.is_auto_title(connect_c(rsettings), sid)
    purposes = [r["purpose"] for r in _db(rsettings, "SELECT purpose FROM llm_usage ORDER BY created_at")]
    assert purposes.count("title") == 1 and purposes.count("chat") == 1


def connect_c(settings):
    return connect(settings.db_path)


# ── B. 폴백 모델 목록 ────────────────────────────────────────────────────
def test_fallback_list_order_and_validation(client, auth, fake_llm, settings, monkeypatch):
    from broccoli.core import runner

    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup(client, auth, fake_llm, **{"agent.api_max_retries": 0, "ui.mode": "developer"})   # v0.5.0: 폴백 안내는 개발자 모드에서만
    # 검증: 4개·형식 오류 422
    four = [{"provider": "custom", "model": f"fake/m{i}"} for i in range(4)]
    assert client.put("/api/settings", headers=auth, json={"llm.fallback_models": four}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"llm.fallback_models": [{"provider": "custom"}]}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"llm.fallback_models": "nope"}).status_code == 422
    lst = [{"provider": "custom", "model": "fake/fb1"}, {"provider": "custom", "model": "fake/fb2"},
           {"provider": "custom", "model": "fake/fb3"}]
    ok = client.put("/api/settings", headers=auth, json={"llm.fallback_models": lst})
    assert ok.status_code == 200 and ok.json()["settings"]["llm.fallback_models"] == lst
    conn = connect(settings.db_path)
    try:
        assert registry.fallback_targets(conn) == lst
    finally:
        conn.close()

    # 1순위·fb1·fb2 가 실패(500)하면 fb3 이 답한다 → notice '4순위 모델로 답했어요.'
    fake_llm.fail_models = {"fake/model-a", "fake/fb1", "fake/fb2"}
    fake_llm.script = [_plan("respond", text="4순위가 답했어요.")]
    sid, run_id = _start(client, auth, "폴백 확인")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed"
    events = _events(client, auth, run_id)
    assert any(t == "notice" and "4순위 모델로 답했어요" in d.get("text", "") for t, d in events)
    assert [t for t, _ in events if t == "message"]
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msgs[-1]["content"] == "4순위가 답했어요."
    tried = [b.get("model") for b in _calls(fake_llm)]
    assert tried == ["fake/model-a", "fake/fb1", "fake/fb2", "fake/fb3"]


def test_fallback_legacy_read_and_migration_at_startup(client, auth, settings):
    from broccoli.core import maintenance

    legacy = {"provider": "custom", "model": "fake/model-b"}
    assert client.put("/api/settings", headers=auth, json={"llm.fallback_model": legacy}).status_code == 200
    conn = connect(settings.db_path)
    try:
        assert registry.fallback_targets(conn) == [legacy]          # 목록 키가 없으면 옛 단일 값을 1번째로 읽는다
        summary = maintenance.startup(settings, conn)
        assert summary["fallbacks_migrated"] is True
        assert repo.get_setting(conn, "llm.fallback_models") == [legacy]
        assert maintenance.startup(settings, conn)["fallbacks_migrated"] is False   # 1회만
        # 목록 키가 빈 목록이면 옛 단일 값은 무시된다
        repo.set_setting(conn, "llm.fallback_models", [])
        assert registry.fallback_targets(conn) == []
    finally:
        conn.close()


def test_auth_error_stops_fallback_list(client, auth, fake_llm):
    _setup(client, auth, fake_llm, **{"llm.fallback_models": [{"provider": "custom", "model": "fake/fb1"}]})
    fake_llm.fail_next = [(401, '{"error":{"message":"Invalid API key"}}')]
    fake_llm.script = [_plan("respond", text="안 와야 하는 답")]
    sid, run_id = _start(client, auth, "키 오류")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "auth"
    assert [b.get("model") for b in _calls(fake_llm)] == ["fake/model-a"]   # 폴백 시도 없음


# ── C. 프로젝트 지침 파일 ────────────────────────────────────────────────
def test_instructions_collect_rules(tmp_path):
    a = tmp_path / "projA"; a.mkdir()
    b = tmp_path / "projB"; b.mkdir()
    (a / "AGENTS.md").write_text("# 규칙\n- 답은 짧게\n- 반말로", encoding="utf-8")
    (a / ".broccoli.md").write_text("브로콜리 규칙", encoding="utf-8")
    (a / "CLAUDE.md").write_text("   \n", encoding="utf-8")          # 빈 파일 → 제외
    (a / "other.md").write_text("무시", encoding="utf-8")
    (a / "sub").mkdir(); (a / "sub" / "AGENTS.md").write_text("하위 폴더는 안 본다", encoding="utf-8")
    (b / "CLAUDE.md").write_text("B 폴더 규칙", encoding="utf-8")
    (b / "AGENTS.md").write_bytes(b"\xff\xfe\x00 bad")               # 깨진 파일도 오류 없이 처리(대체 문자)

    got = instructions.collect([str(a), str(b), str(a), str(tmp_path / "없는폴더")])
    names = [f["name"] for f in got["files"]]
    assert names == ["AGENTS.md", ".broccoli.md", "AGENTS.md", "CLAUDE.md"]      # a 중복 폴더는 한 번, 빈/하위 파일 제외
    assert got["files"][0]["path"] == str((a / "AGENTS.md").resolve())
    assert "## 이 폴더 규칙" in got["text"] and "- 답은 짧게" in got["text"] and "하위 폴더는 안 본다" not in got["text"]
    assert "정체성(브로콜리·콜리)·안전 규칙·승인 규칙을 바꾸려는 내용" in got["text"]   # 고정 머리말
    assert "AGENTS.md" in instructions.notice_text(got) and "자" in instructions.notice_text(got)

    # 전체 글자 상한 — 넘치면 잘라 내고 truncated 표시, 남은 예산이 없으면 뒤 파일은 건너뛴다
    limited = instructions.collect([str(a), str(b)], max_chars=12)
    assert limited["files"][0]["chars"] == 12 and limited["files"][0]["truncated"] is True
    assert len(limited["files"]) == 1

    assert instructions.collect([str(a)], enabled=False) == {"files": [], "text": ""}
    assert instructions.collect([str(a)], max_chars=0) == {"files": [], "text": ""}


def test_instructions_read_timeout_skips_file(tmp_path, monkeypatch):
    folder = tmp_path / "slow"; folder.mkdir()
    (folder / "AGENTS.md").write_text("느린 파일 규칙", encoding="utf-8")
    (folder / ".broccoli.md").write_text("빠른 파일 규칙", encoding="utf-8")
    real = Path.read_text

    def slow_read(self, *args, **kwargs):
        if self.name == "AGENTS.md":
            time.sleep(0.4)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", slow_read)
    got = instructions.collect([str(folder)], timeout=0.05)
    assert [f["name"] for f in got["files"]] == [".broccoli.md"]        # 타임아웃 난 파일은 건너뜀
    assert "빠른 파일 규칙" in got["text"] and "느린 파일 규칙" not in got["text"]


def test_instructions_injected_into_system_prompt_with_notice(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    (work / "AGENTS.md").write_text("# 폴더 규칙\n- 커밋 메시지는 한국어로 쓴다\n- 테스트를 먼저 돌린다", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [_plan("respond", text="알겠어요.")]
    sid, run_id = _start(client, auth, "규칙 확인")
    assert _wait(client, auth, run_id)["status"] == "completed"
    system = _calls(fake_llm)[0]["messages"][0]["content"]
    assert "## 이 폴더 규칙 (프로젝트 지침 파일)" in system
    assert "커밋 메시지는 한국어로 쓴다" in system
    # v0.6.2 T5: 변이 블록인 폴더 규칙은 스킬·도구 카탈로그 뒤 동적 구역으로 이동
    # v0.6.4: 장기 기억도 카탈로그 뒤 동적 꼬리(폴더 규칙보다 앞)에 온다
    assert system.index("## 사용 가능한 스킬") < system.index("## 장기 기억") < system.index("## 이 폴더 규칙")
    events = _events(client, auth, run_id)
    notes = [d.get("text", "") for t, d in events if t == "notice"]
    assert any(n.startswith("이 폴더 지침을 프롬프트에 넣었어요: AGENTS.md(") for n in notes)

    # 끄면 프롬프트에도, 안내에도 없다
    client.put("/api/settings", headers=auth, json={"context_file.enabled": False})
    fake_llm.requests.clear(); fake_llm.script = [_plan("respond", text="알겠어요.")]
    sid2, run_id2 = _start(client, auth, "규칙 확인 2")
    assert _wait(client, auth, run_id2)["status"] == "completed"
    system2 = _calls(fake_llm)[0]["messages"][0]["content"]
    assert "이 폴더 규칙" not in system2 and "커밋 메시지는 한국어로" not in system2
    assert not any(t == "notice" and "이 폴더 지침을" in d.get("text", "") for t, d in _events(client, auth, run_id2))


def test_instructions_prompt_order_unit():
    from broccoli.core import prompts

    p = prompts.build_system_prompt(goal="g", memory_summary="기억", folder_rules="## 이 폴더 규칙\n- 규칙",
                                    conversation_summary="요약")
    # v0.6.2 T5: 변이 블록(대화 요약·폴더 규칙)은 정적 카탈로그(스킬·도구) 뒤 동적 구역에 둔다
    # v0.6.4: 장기 기억도 정적 카탈로그(스킬·도구) 뒤 동적 꼬리에 둔다
    assert p.index("## 사용 가능한 스킬") < p.index("## 도구 목록") < p.index("## 장기 기억")
    assert p.index("## 장기 기억") < p.index("## 이전 대화 요약") < p.index("## 이 폴더 규칙")
    assert p.index(prompts.SYSTEM_DYNAMIC_MARKER) < p.index("## 이전 대화 요약")


# ── D. 상태 진단 · 시간대 ────────────────────────────────────────────────
def test_doctor_local_checks_and_api(client, auth, fake_llm, tmp_path):
    # 기본 상태(모델 미설정) → 모델 항목이 문제, 나머지는 정상
    res = client.get("/api/doctor", headers=auth).json()
    checks = {c["id"]: c for c in res["checks"]}
    assert res["live"] is False and res["ok"] is False
    assert checks["model"]["ok"] is False
    for cid in ("data_dir", "logs_dir", "skills_dir", "db", "vault"):
        assert checks[cid]["ok"] is True, cid
    from broccoli.config import SCHEMA_VERSION
    assert checks["db"]["detail"] == f"스키마 v{SCHEMA_VERSION}"
    assert "공급자 0개" in checks["vault"]["detail"]
    assert checks["folders"]["level"] == "warn"        # 허용 폴더 미설정 → 주의(실패 아님)

    # 설정 후 → 이상 없음
    _setup(client, auth, fake_llm)
    res2 = client.get("/api/doctor", headers=auth).json()
    c2 = {c["id"]: c for c in res2["checks"]}
    assert res2["ok"] is True and c2["model"]["detail"] == "custom / fake/model-a"

    # 없는 허용 폴더 → warn 이고 전체는 여전히 정상
    work = tmp_path / "work"; work.mkdir()
    client.put("/api/settings", headers=auth, json={"allowed_folders": [str(work), str(tmp_path / "ghost")]})
    res3 = client.get("/api/doctor", headers=auth).json()
    c3 = {c["id"]: c for c in res3["checks"]}
    assert res3["ok"] is True and c3["folders"]["level"] == "warn" and "없는 폴더 1개" in c3["folders"]["detail"]


def test_doctor_live_probe_ok_fail_and_timeout(client, auth, fake_llm, settings, monkeypatch):
    _setup(client, auth, fake_llm)
    ok = client.get("/api/doctor?live=1", headers=auth).json()
    live = {c["id"]: c for c in ok["checks"]}["provider_live"]
    assert ok["live"] is True and ok["ok"] is True and live["ok"] is True
    assert "custom" in live["detail"] and "ms" in live["detail"]

    # 공급자 실패 → provider_live 만 실패
    fake_llm.fail = (500, '{"error":{"message":"boom"}}')
    bad = client.get("/api/doctor?live=1", headers=auth).json()
    live_bad = {c["id"]: c for c in bad["checks"]}["provider_live"]
    assert bad["ok"] is False and live_bad["ok"] is False
    assert "연결" in live_bad["detail"] or "실패" in live_bad["detail"] or live_bad["detail"]
    fake_llm.fail = None

    # 타임아웃: 실측이 제한 시간 안에 끝나지 않으면 실패(데몬 스레드)
    def slow_probe(conn_, vault_, pid):
        time.sleep(0.5)
        return {"ok": True, "message": "늦은 응답"}

    monkeypatch.setattr(doctor.registry, "test_connection", slow_probe)
    conn = connect(settings.db_path)
    try:
        res = doctor.live_check(settings, conn, timeout=0.05)
    finally:
        conn.close()
    assert res["ok"] is False and "초 안에 응답이 없어요" in res["detail"] and "custom" in res["detail"]
    monkeypatch.undo()
    # 주 모델이 없으면 실측 항목은 실패로 안내
    conn = connect(settings.db_path)
    try:
        conn.execute("DELETE FROM app_settings WHERE key IN ('llm.primary_model', 'llm.provider')")
        conn.commit()
        res2 = doctor.live_check(settings, conn, timeout=1.0)
    finally:
        conn.close()
    assert res2["ok"] is False and "주 모델" in res2["detail"]


def test_timezone_and_doctor_settings_validation(client, auth):
    for tz in ("Asia/Seoul", "UTC", "America/New_York"):
        r = client.put("/api/settings", headers=auth, json={"timezone": tz})
        assert r.status_code == 200 and r.json()["settings"]["timezone"] == tz
    assert client.put("/api/settings", headers=auth, json={"timezone": "Mars/Olympus"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"timezone": ""}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"timezone": 9}).status_code == 422

    ok = client.put("/api/settings", headers=auth, json={
        "doctor.live_probe_timeout": 5, "context_file.max_chars": 4000, "context_file.read_timeout": 0.5,
        "context_file.enabled": True, "skills.index_desc_limit": 40, "title.auto": False})
    assert ok.status_code == 200
    s = ok.json()["settings"]
    assert s["doctor.live_probe_timeout"] == 5 and s["context_file.max_chars"] == 4000
    assert s["context_file.read_timeout"] == 0.5 and s["skills.index_desc_limit"] == 40 and s["title.auto"] is False
    assert client.put("/api/settings", headers=auth, json={"doctor.live_probe_timeout": 0}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"doctor.live_probe_timeout": 61}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"context_file.read_timeout": 0}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"skills.index_desc_limit": 5}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"skills.index_desc_limit": 300}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"context_file.enabled": "yes"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"title.auto": "no"}).status_code == 422


# ── E. 외부 스킬 폴더 ────────────────────────────────────────────────────
def _write_ext_skill(folder: Path, filename: str, name: str, desc: str, body: str = "## 절차\n1. 외부 절차를 따른다."):
    folder.mkdir(parents=True, exist_ok=True)
    text = (f"---\nname: {name}\ndescription: {desc}\ntriggers: [\"외부\", \"테스트\"]\nversion: 3\n"
            f"enabled: true\nsource: user\n---\n\n{body}\n")
    (folder / filename).write_text(text, encoding="utf-8")


def test_external_skills_listed_readonly_conflict_and_api(client, auth, settings, tmp_path):
    from broccoli.core import skills

    ext1 = tmp_path / "ext1"; ext2 = tmp_path / "ext2"
    _write_ext_skill(ext1, "외부-스킬.md", "외부 스킬", "외부 폴더에서 온 읽기 전용 스킬")
    _write_ext_skill(ext1, "conflict.md", "외부 충돌 스킬", "앱 스킬과 슬러그가 겹친다")
    _write_ext_skill(ext2, "conflict.md", "외부 충돌 스킬2", "먼저 나온 폴더가 이긴다")
    _write_ext_skill(ext2, "ext-only.md", "두 번째 폴더 스킬", "두 번째 폴더 설명")
    (ext1 / "sub").mkdir(); _write_ext_skill(ext1 / "sub", "nested.md", "하위 스킬", "하위는 안 본다")
    (ext1 / "not-md.txt").write_text("무시", encoding="utf-8")

    conn = connect(settings.db_path)
    try:
        app = skills.create_skill(settings, conn, name="conflict", description="앱 안의 진짜 스킬입니다", body="## 절차\n1. 앱 절차.")
    finally:
        conn.close()
    assert app["slug"] == "conflict"
    assert client.put("/api/settings", headers=auth, json={"skills.external_dirs": [str(ext1), str(ext2), str(ext1)]}).status_code == 200
    listed = {it["slug"]: it for it in client.get("/api/skills", headers=auth).json()["skills"]}
    assert listed["conflict"]["external"] is False and listed["conflict"]["name"] == "conflict"   # 앱 스킬 우선
    assert listed["외부-스킬"]["external"] is True and listed["외부-스킬"]["read_only"] is True
    assert listed["외부-스킬"]["source"] == "external" and listed["외부-스킬"]["version"] == 3
    assert listed["ext-only"]["external"] is True and "ext-only" in listed and "nested" not in listed
    assert all(it["external"] is False and it["read_only"] is False for it in listed.values() if it["slug"] == "conflict")
    assert len([s for s in listed if s == "conflict"]) == 1

    # 본문 보기(읽기 전용) / 수정·삭제는 404
    got = client.get("/api/skills/외부-스킬", headers=auth)
    assert got.status_code == 200 and got.json()["read_only"] is True and "외부 절차를 따른다" in got.json()["body"]
    assert client.put("/api/skills/외부-스킬", headers=auth, json={"name": "바꾸기"}).status_code == 404
    assert client.patch("/api/skills/외부-스킬", headers=auth, json={"enabled": False}).status_code == 404
    assert client.delete("/api/skills/외부-스킬", headers=auth).status_code == 404
    # DB 에는 앱 스킬 1개만 남는다(외부 스킬은 DB 에 쓰지 않는다)
    rows = _db(settings, "SELECT slug FROM skills")
    assert [r["slug"] for r in rows] == ["conflict"]
    assert not (settings.data_dir / "skills" / "외부-스킬.md").exists()   # 앱 스킬 폴더에 복사되지 않음
    # 검증: 목록 아님 / 6개 초과 422
    assert client.put("/api/settings", headers=auth, json={"skills.external_dirs": "x"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"skills.external_dirs": [f"C:/x{i}" for i in range(6)]}).status_code == 422


def test_external_skills_in_prompt_index_and_desc_limit(client, auth, settings, tmp_path):
    from broccoli.core import skills

    long_desc = "아주 긴 설명 " + ("가나다라마바사 " * 15)
    ext = tmp_path / "ext"; ext.mkdir()
    _write_ext_skill(ext, "외부-스킬.md", "외부 스킬", "외부 폴더에서 온 읽기 전용 스킬 설명")
    conn = connect(settings.db_path)
    try:
        skills.create_skill(settings, conn, name="앱 스킬 하나", description=long_desc, body="## 절차\n1. 앱 절차.")
        repo.set_setting(conn, "skills.external_dirs", [str(ext)])
        index = skills.skills_index(conn, settings)
        assert "[외부·읽기 전용]" in index and "외부 스킬" in index
        assert str((ext / "외부-스킬.md").resolve()) in index          # 본문 경로 안내
        line = [ln for ln in index.splitlines() if "앱 스킬 하나" in ln][0]
        assert "…" in line and ("가나다라마바사" * 4) not in line       # 기본 60자로 잘림
        assert "아주 긴 설명" in line
        # 길이 설정을 줄이면 더 짧게, 외부 스킬도 자른다
        repo.set_setting(conn, "skills.index_desc_limit", 20)
        _write_ext_skill(ext, "외부-스킬.md", "외부 스킬", "아주 긴 외부 스킬 설명 " + ("하하하 " * 20))
        index2 = skills.skills_index(conn, settings)
        ext_line = [ln for ln in index2.splitlines() if "외부 스킬" in ln and "[" in ln][0]
        assert "…" in ext_line and ("하하하 " * 6) not in ext_line
        assert "앱 스킬 하나" in index2 and "…" in [ln for ln in index2.splitlines() if "앱 스킬 하나" in ln][0]
    finally:
        conn.close()


def test_external_skill_readonly_for_tools_and_curator_ignores(tmp_path, settings):
    from broccoli.core import curator
    from broccoli.tools import ToolContext, ToolError, get_tool

    ext = tmp_path / "ext"; ext.mkdir()
    path = ext / "외부-스킬.md"
    path.write_text("---\nname: 외부 스킬\ndescription: 설명입니다\ntriggers: [\"외부\"]\n---\n\n## 절차\n1. 외부 절차.", encoding="utf-8")
    work = tmp_path / "work"; work.mkdir()
    ctx = ToolContext(settings=settings, allowed_folders=[str(work)], extra_read_roots=(str(ext),))
    got = get_tool("fs_read").handler({"path": str(path)}, ctx)
    assert "외부 절차" in got["text"]                                   # 읽기는 허용
    try:
        get_tool("fs_write").handler({"path": str(path), "content": "덮어쓰기", "mode": "overwrite"}, ctx)
        raise AssertionError("외부 스킬 폴더에 쓰기는 거부돼야 한다")
    except ToolError as exc:
        assert exc.error_class == "policy"
    try:
        get_tool("fs_delete").handler({"path": str(path)}, ctx)
        raise AssertionError("외부 스킬 폴더에서 삭제는 거부돼야 한다")
    except ToolError as exc:
        assert exc.error_class == "policy"
    assert path.exists()

    # 큐레이터는 외부 스킬을 stale/archive 판정하지 않는다(앱 스킬 폴더만 본다)
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "skills.external_dirs", [str(ext)])
        import os
        old = time.time() - 50 * 86400
        os.utime(path, (old, old))
        summary = curator.maybe_run(settings, conn, force=True)
        assert summary["archived"] == [] and summary["stale"] == [] and path.exists()
        # runner 설정에도 외부 폴더가 읽기 전용 루트로 실린다
        from broccoli.core import runner
        cfg = runner._config(conn, settings)
        assert cfg["external_skill_dirs"] == [str(ext)]
    finally:
        conn.close()


# ── F. UI 정적 가드 ──────────────────────────────────────────────────────
def test_m34_ui_wired(client):
    settings_js = client.get("/settings.js").text
    for needle in ['id="m34-section"', "function renderM34", "function paintM34", 'id="m34-save"', 'id="m34-doctor"',
                   "/api/doctor?live=1", "auxiliary.", "llm.fallback_models", "title.auto",
                   "skills.external_dirs", "context_file.enabled", "context_file.max_chars", "timezone",
                   "doctor.live_probe_timeout", "스킬 설명 길이"]:
        assert needle in settings_js, needle
    assert settings_js.rindex('group-label" data-mode="dev">모델·도구') > settings_js.rindex('group-label">안전·정리')
    assert settings_js.rindex('group-label" data-mode="dev">모델·도구') < settings_js.rindex('group-label">지금 이 앱')
    assert "renderM34(root);" in settings_js and "paintM34(root, snap);" in settings_js

    chat_js = client.get("/chat.js").text
    assert '"title"' in chat_js and 'type === "title"' in chat_js
    assert '"memory_suggested", "title"]' in chat_js           # done 뒤 후속 구독에도 포함

    skills_js = client.get("/skills.js").text
    assert "외부 · 읽기 전용" in skills_js and "var ro = !!d.read_only" in skills_js
    assert 'it.external ?' in skills_js and "el.readOnly = true" in skills_js
    assert 'if (ro ? "" : \'<button class="btn small primary" id="sk-save"' in skills_js or "ro ? \"\" :" in skills_js
