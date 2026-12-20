"""M3-8: 스킬을 실제로 써서 더 나아지면 '스킬 향상됨 · 사유' — reflection 이벤트·사유 fallback·노트 재생·post_run SSE 유예."""

from __future__ import annotations

import json
import threading
import time

from broccoli.api import routes_chat
from broccoli.core import reflection, skills
from broccoli.db import repo
from broccoli.db.connection import connect


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


MEM_EMPTY = json.dumps({"items": [], "memory_md_patch": ""}, ensure_ascii=False)


def _update_json(slug: str, *, reason: str | None = "함정을 먼저 확인하는 단계를 넣었어요") -> str:
    data = {
        "should_save": True,
        "update_slug": slug,
        "name": "메모 정리",
        "description": "메모 파일을 정리할 때 쓴다",
        "triggers": ["메모", "정리"],
        "body": "## 언제 쓰나\n메모 파일을 정리할 때.\n\n## 절차\n1. fs_read로 스킬을 확인한다.\n"
                "2. fs_list로 폴더를 본다.\n3. fs_read로 메모를 읽는다.\n\n## 주의\n- 한글 파일은 UTF-8로 저장한다.",
    }
    if reason is not None:
        data["improved_reason"] = reason
    return json.dumps(data, ensure_ascii=False)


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


def _wait_run(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in ("completed", "failed", "canceled"):
            return status
        time.sleep(0.04)
    return status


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


def _make_skill(client, auth, body="## 절차\n1. fs_list로 폴더를 본다.\n2. fs_read로 읽는다."):
    created = client.post("/api/skills", headers=auth, json={
        "name": "메모 정리", "description": "메모 파일을 정리할 때 쓴다", "triggers": ["메모", "정리"], "body": body,
    }).json()["skill"]
    assert created["slug"] == "메모-정리" and created["version"] == 1
    return created


def test_used_skill_update_emits_improved_event_with_reason(reflect_client, auth, fake_llm, tmp_path):
    """D1~D4: 이번 실행에서 fs_read 로 스킬을 써서 그 스킬이 보강되면 improved=True + 사유가 이벤트·notes API 에 남는다."""
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "todo.txt"
    memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    _make_skill(client, auth)
    skill_file = settings.data_dir / "skills" / "메모-정리.md"
    assert skill_file.exists()

    reason = "한글 메모는 UTF-8로 읽는 단계를 먼저 넣었어요"
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(skill_file)}, thought="스킬 본문 보기"),
        _plan("tool", tool="fs_list", args={"path": str(work)}, thought="폴더 보기"),
        _plan("tool", tool="fs_read", args={"path": str(memo)}, thought="메모 읽기"),
        _plan("respond", text="메모를 정리했어요."),
        MEM_EMPTY, _update_json("메모-정리", reason=reason),
    ]
    sid, run_id = _start(client, auth, "메모 파일을 정리해서 알려줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    assert _wait_for(lambda: _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_used'", (run_id,)))
    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_updated'", (run_id,)))
    assert events, "skill_updated 이벤트가 없습니다"
    payload = json.loads(events[0]["payload_json"])
    assert payload["slug"] == "메모-정리" and payload["version"] == 2
    assert payload["improved"] is True and payload["used"] is True
    assert payload["improved_reason"] == reason

    # 판단용 LLM 요청에 이번 실행에서 사용한 스킬과 improved_reason 지침이 들어갔다
    sent = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"][-1]
    assert "improved_reason" in sent["messages"][0]["content"]
    assert "[이번 실행에서 사용한 스킬]" in sent["messages"][1]["content"]
    assert "메모-정리" in sent["messages"][1]["content"]

    # D4: 다시 열 때 재생할 notes API 가 저장된 skill_updated 이벤트를 돌려준다
    notes = client.get(f"/api/sessions/{sid}/notes", headers=auth)
    assert notes.status_code == 200
    items = notes.json()["events"]
    assert len(items) == 1 and items[0]["type"] == "skill_updated"
    assert items[0]["data"]["improved"] is True and items[0]["data"]["improved_reason"] == reason
    assert client.get("/api/sessions/없는세션/notes", headers=auth).status_code == 404


def test_unused_skill_update_is_not_improved(reflect_client, auth, fake_llm, tmp_path):
    """D2: 그 스킬을 읽어 쓰지 않은 실행에서 보강하면 improved=False(사유 없음) — 기존 '보강됨' 표시."""
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "todo.txt"
    memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    _make_skill(client, auth)

    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}, thought="폴더 보기"),
        _plan("tool", tool="fs_read", args={"path": str(memo)}, thought="메모 읽기"),
        _plan("tool", tool="fs_search", args={"path": str(work), "pattern": "브로콜리"}, thought="검색하기"),
        _plan("respond", text="정리했어요."),
        MEM_EMPTY, _update_json("메모-정리", reason=None),
    ]
    sid, run_id = _start(client, auth, "메모 파일을 정리해서 알려줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_updated'", (run_id,)))
    assert events
    payload = json.loads(events[0]["payload_json"])
    assert payload["version"] == 2
    assert payload["improved"] is False and payload["used"] is False
    assert payload["improved_reason"] == ""
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_used'", (run_id,)) == []


def test_improved_reason_falls_back_when_llm_omits_it(reflect_client, auth, fake_llm, tmp_path):
    """D1 fallback: 스킬을 썼고 보강됐는데 LLM 이 사유를 안 주면 기본 문장으로 채운다."""
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "todo.txt"
    memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    _make_skill(client, auth)
    skill_file = settings.data_dir / "skills" / "메모-정리.md"

    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(skill_file)}, thought="스킬 보기"),
        _plan("tool", tool="fs_list", args={"path": str(work)}, thought="폴더 보기"),
        _plan("tool", tool="fs_search", args={"path": str(work), "pattern": "브로콜리"}, thought="검색하기"),
        _plan("respond", text="정리했어요."),
        MEM_EMPTY, _update_json("메모-정리", reason=None),
    ]
    sid, run_id = _start(client, auth, "메모 파일을 정리해서 알려줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_updated'", (run_id,)))
    assert events
    payload = json.loads(events[0]["payload_json"])
    assert payload["improved"] is True
    assert payload["improved_reason"] == reflection.DEFAULT_IMPROVED_REASON == "이번 작업에서 더 나은 절차를 반영했어요"
    assert len(payload["improved_reason"]) <= reflection.IMPROVED_REASON_MAX


def test_ask_mode_suggestion_carries_improved_reason(reflect_client, auth, fake_llm, tmp_path):
    """D5: '물어보고 저장' 모드 제안 카드에도 향상 여부·사유가 실린다(자동 저장은 안 함)."""
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], skill_save_mode="ask")
    _make_skill(client, auth)
    skill_file = settings.data_dir / "skills" / "메모-정리.md"

    reason = "폴더를 먼저 보는 단계를 추가했어요"
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(skill_file)}, thought="스킬 보기"),
        _plan("tool", tool="fs_list", args={"path": str(work)}, thought="폴더 보기"),
        _plan("tool", tool="fs_search", args={"path": str(work), "pattern": "브로콜리"}, thought="검색하기"),
        _plan("respond", text="정리했어요."),
        MEM_EMPTY, _update_json("메모-정리", reason=reason),
    ]
    sid, run_id = _start(client, auth, "메모 파일을 정리해서 알려줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_suggested'", (run_id,)))
    assert events
    payload = json.loads(events[0]["payload_json"])
    assert payload["update_slug"] == "메모-정리" and payload["update"] is True
    assert payload["improved"] is True and payload["improved_reason"] == reason
    assert skills.read_skill(settings, "메모-정리")["version"] == 1  # ask 모드: 아직 파일을 고치지 않는다


def test_post_run_stream_waits_for_background_events(client, auth, fake_llm, settings, monkeypatch):
    """D4: post_run=1 스트림은 완료 뒤에도 유예 시간 동안 백그라운드 이벤트를 받는다. 기본 스트림은 즉시 끝난다."""
    _setup(client, auth, fake_llm)
    fake_llm.script = [_plan("respond", text="완료했어요.")]
    sid, run_id = _start(client, auth, "인사")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    done = _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'done'", (run_id,))
    assert done and done[0]["id"]
    done_id = done[0]["id"]

    # 기본 스트림(post_run 없음)은 남은 이벤트가 없으면 바로 끝난다
    t0 = time.time()
    r0 = client.get(f"/api/runs/{run_id}/events", headers=auth, params={"last_event_id": done_id})
    assert time.time() - t0 < 0.5 and r0.text.strip() == ""

    monkeypatch.setattr(routes_chat, "POST_RUN_GRACE_S", 1.2)

    def emit_later():
        time.sleep(0.25)
        conn = connect(settings.db_path)
        try:
            repo.add_event(conn, run_id, "skill_updated", {"slug": "메모-정리", "name": "메모 정리", "version": 2,
                                                           "improved": True, "improved_reason": "더 나은 순서를 반영했어요"})
        finally:
            conn.close()

    thread = threading.Thread(target=emit_later)
    thread.start()
    t0 = time.time()
    r1 = client.get(f"/api/runs/{run_id}/events", headers=auth, params={"post_run": 1, "last_event_id": done_id})
    elapsed = time.time() - t0
    thread.join()
    assert r1.status_code == 200
    assert "skill_updated" in r1.text and "더 나은 순서를 반영했어요" in r1.text
    assert elapsed >= 0.25 and elapsed < 3.0  # 이벤트를 기다리는 동안 열려 있다가 유예가 끝나면 닫힌다


def test_m38_ui_wiring_guards(client):
    """UI 가드: 향상 노트·사유·notes 재생·post_run 스트림·제안 카드 사유."""
    chat = client.get("/chat.js").text
    for needle in ["자동 저장", "auto-save-line", "noteAutoSave", "improved_reason", "/notes", "replaySkillNotes",
                   "post_run=1", "POST_RUN_WATCH_MS", "appendSkillUpdated", "card-reason"]:
        assert needle in chat, needle
    assert "17000" in chat  # 유예 15초 + 여유 2초
    style = client.get("/style.css").text
    for sel in [".skill-reason", ".card-reason"]:
        assert sel in style, sel
