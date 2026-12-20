"""M4-2: Broccoli S급 잔여 6종 — quick_commands·paste_collapse·tool_progress_grouping·turn_summary·tool_preview_length·bell_on_complete."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from broccoli.core import quick_commands, turn_summary
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import current_version, init_db
from m37_helpers import db_rows, new_session, plan, post_message, setup_provider, wait_run


# ── D1~D3 quick_commands ─────────────────────────────────────
def test_quick_commands_crud_validation_and_usage(client, auth):
    r = client.get("/api/quick-commands", headers=auth)
    assert r.status_code == 200 and r.json() == {"items": [], "count": 0}

    created = client.post("/api/quick-commands", headers=auth,
                          json={"name": "/번역", "body": "다음 내용을 영어로 자연스럽게 번역해 줘:", "description": "영어로 번역해요"})
    assert created.status_code == 201, created.text
    item = created.json()["item"]
    assert item["name"] == "번역" and item["description"] == "영어로 번역해요" and item["use_count"] == 0
    assert item["body"].startswith("다음 내용을") and item["id"] > 0 and item["created_at"]

    second = client.post("/api/quick-commands", headers=auth,
                         json={"name": "요약", "body": "핵심만 세 줄로 요약해 줘."})
    assert second.status_code == 201
    sid = second.json()["item"]["id"]

    # 검증: 빈 이름·공백·특수문자·너무 긴 이름 / 빈 본문·긴 본문 / 긴 설명 / 중복(대소문자 무시)
    bad_payloads = [
        {"name": "", "body": "x"}, {"name": "   ", "body": "x"}, {"name": "a b", "body": "x"},
        {"name": "a/b", "body": "x"}, {"name": "가" * 25, "body": "x"},
        {"name": "본문없음", "body": "   "}, {"name": "긴본문", "body": "가" * 4001},
        {"name": "긴설명", "body": "x", "description": "가" * 81},
    ]
    for payload in bad_payloads:
        resp = client.post("/api/quick-commands", headers=auth, json=payload)
        assert resp.status_code == 422, (payload, resp.status_code, resp.text)
    dup = client.post("/api/quick-commands", headers=auth, json={"name": "번역", "body": "다른 본문"})
    assert dup.status_code == 422 and "같은 이름" in dup.json()["error"]["message"]

    # 사용 횟수 → 정렬(자주 쓰는 순)
    used = client.post(f"/api/quick-commands/{sid}/used", headers=auth, json={})
    assert used.status_code == 200 and used.json()["item"]["use_count"] == 1
    listed = client.get("/api/quick-commands", headers=auth).json()
    assert listed["count"] == 2 and [it["name"] for it in listed["items"]] == ["요약", "번역"]

    # 수정: 이름·본문·설명 / 중복 이름 거부 / 없는 id 404
    upd = client.put(f"/api/quick-commands/{sid}", headers=auth, json={"name": "세줄요약", "body": "세 줄로 요약해 줘.", "description": "짧게"})
    assert upd.status_code == 200
    it2 = upd.json()["item"]
    assert it2["name"] == "세줄요약" and it2["body"] == "세 줄로 요약해 줘." and it2["description"] == "짧게" and it2["use_count"] == 1
    assert client.put(f"/api/quick-commands/{sid}", headers=auth, json={"name": "번역"}).status_code == 422
    assert client.put("/api/quick-commands/9999", headers=auth, json={"name": "없음"}).status_code == 404
    # 부분 수정(name 만) — 나머지 유지
    only_name = client.put(f"/api/quick-commands/{sid}", headers=auth, json={"name": "세줄"}).json()["item"]
    assert only_name["name"] == "세줄" and only_name["body"] == "세 줄로 요약해 줘."

    # 삭제 / 없는 것 404
    assert client.delete(f"/api/quick-commands/{sid}", headers=auth).status_code == 200
    assert client.delete(f"/api/quick-commands/{sid}", headers=auth).status_code == 404
    assert client.post("/api/quick-commands/9999/used", headers=auth, json={}).status_code == 404
    assert client.get("/api/quick-commands", headers=auth).json()["count"] == 1


def test_quick_commands_core_limit_and_direct_helpers(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        monkeypatch.setattr(quick_commands, "MAX_COMMANDS", 2)
        a = quick_commands.create_command(conn, name="one", body="first")
        quick_commands.create_command(conn, name="two", body="second")
        with pytest.raises(quick_commands.QuickCommandError, match="최대 2개"):
            quick_commands.create_command(conn, name="three", body="third")
        # 대소문자 무시 유일성
        with pytest.raises(quick_commands.QuickCommandError):
            quick_commands.create_command(conn, name="ONE", body="dup")
        assert quick_commands.get_command(conn, a["id"])["name"] == "one"
        assert quick_commands.mark_used(conn, a["id"])["use_count"] == 1
    finally:
        conn.close()


def test_v9_to_v10_adds_quick_commands_with_backup(tmp_path):
    db = tmp_path / "broccoli.db"
    assert init_db(db) == 13
    conn = connect(db)
    try:
        assert "quick_commands" in {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.execute("DROP TABLE quick_commands")
        conn.execute("UPDATE schema_version SET version = 9")
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s_keep','기존 대화','2026-12-16T00:00:00+09:00','2026-12-16T00:00:00+09:00')")
    finally:
        conn.close()
    assert init_db(db) == 13
    assert list(db.parent.glob("broccoli.db.bak-*")), "v9→v10 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        assert current_version(conn) == 13
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "quick_commands" in tables
        idx = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert "idx_quick_commands_order" in idx
        assert conn.execute("SELECT COUNT(*) FROM sessions WHERE id='s_keep'").fetchone()[0] == 1
        cols = {r[1] for r in conn.execute("PRAGMA table_info(quick_commands)").fetchall()}
        assert {"id", "name", "body", "description", "use_count", "created_at", "updated_at"} <= cols
    finally:
        conn.close()


# ── D4~D5 · D6~D11 설정 검증 ────────────────────────────────
def test_m42_settings_new_keys_defaults_and_validation(client, auth):
    good = {
        "display.paste_collapse": False, "display.paste_collapse_lines": 20, "display.paste_collapse_chars": 3000,
        "display.tool_progress_grouping": False, "display.turn_summary": False,
        "display.tool_preview_length": 120, "display.bell_on_complete": True, "display.bell_volume": 40,
    }
    r = client.put("/api/settings", headers=auth, json=good)
    assert r.status_code == 200, r.text
    s = r.json()["settings"]
    for k, v in good.items():
        assert s[k] == v, (k, s.get(k), v)

    for payload in (
        {"display.paste_collapse": "yes"}, {"display.tool_progress_grouping": 1},
        {"display.turn_summary": "on"}, {"display.bell_on_complete": 1},
        {"display.paste_collapse_lines": 3}, {"display.paste_collapse_lines": 61},
        {"display.paste_collapse_chars": 199}, {"display.paste_collapse_chars": 20001},
        {"display.tool_preview_length": 1}, {"display.tool_preview_length": 19},
        {"display.tool_preview_length": 301}, {"display.tool_preview_length": -5},
        {"display.bell_volume": -1}, {"display.bell_volume": 101}, {"display.bell_volume": True},
    ):
        bad = client.put("/api/settings", headers=auth, json=payload)
        assert bad.status_code == 422, (payload, bad.status_code, bad.text)

    # 경계값 허용
    for payload in (
        {"display.paste_collapse_lines": 4, "display.paste_collapse_chars": 200},
        {"display.paste_collapse_lines": 60, "display.paste_collapse_chars": 20000},
        {"display.tool_preview_length": 0}, {"display.tool_preview_length": 20},
        {"display.tool_preview_length": 300}, {"display.bell_volume": 0}, {"display.bell_volume": 100},
    ):
        ok = client.put("/api/settings", headers=auth, json=payload)
        assert ok.status_code == 200, (payload, ok.status_code, ok.text)


# ── D7 · D8 API: tool-steps 재생 · turn summary ────────────
def test_tool_steps_and_turn_summary_from_run(client, auth, fake_llm, settings, tmp_path):
    setup_provider(client, auth, fake_llm, allowed_folders=[str(tmp_path)])
    note = tmp_path / "note.txt"
    note.write_text("메모 파일 내용", encoding="utf-8")
    fake_llm.script = [
        plan("tool", tool="fs_read", args={"path": str(note)}),
        plan("tool", tool="fs_list", args={"path": str(tmp_path)}),
        plan("respond", text="두 단계 마쳤어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="메모 읽고 폴더 목록 보여줘")
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st

    summary = st["summary"]
    assert isinstance(summary, dict)
    assert summary["steps"] == 2 and summary["failures"] == 0
    assert summary["by_tool"] == {"fs_read": 1, "fs_list": 1}
    assert isinstance(summary["duration_ms"], int) and summary["duration_ms"] >= 0

    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assistant = [m for m in msgs if m["role"] == "assistant"][-1]
    user = [m for m in msgs if m["role"] == "user"][-1]
    assert assistant["summary"]["steps"] == 2 and assistant["summary"]["by_tool"]["fs_read"] == 1
    assert user["summary"] is None

    steps = client.get(f"/api/sessions/{sid}/tool-steps", headers=auth)
    assert steps.status_code == 200
    runs = steps.json()["runs"]
    assert len(runs) == 1 and runs[0]["run_id"] == run_id
    evs = runs[0]["events"]
    assert [e["type"] for e in evs] == ["step", "step"]
    assert evs[0]["step_no"] == 0 and evs[0]["tool"] == "fs_read" and evs[0]["ok"] is True
    assert "note.txt" in evs[0]["summary"]
    assert evs[1]["step_no"] == 1 and evs[1]["tool"] == "fs_list"
    assert client.get("/api/sessions/없는세션/tool-steps", headers=auth).status_code == 404


def test_turn_summary_helper_counts_failures_and_zero_steps(settings):
    conn = connect(settings.db_path)
    try:
        sid = repo.create_session(conn, "요약 테스트")["id"]
        # 도구 없는 실행
        run0 = repo.create_run(conn, sid, "인사")
        repo.add_event(conn, run0["id"], "done", {"status": "completed"})
        repo.update_run(conn, run0["id"], status="completed")
        s0 = turn_summary.summarize_run(conn, run0["id"])
        assert s0["steps"] == 0 and s0["failures"] == 0 and s0["by_tool"] == {} and s0["duration_ms"] >= 0

        # 실패 섞인 실행
        run1 = repo.create_run(conn, sid, "도구 실패")
        repo.add_event(conn, run1["id"], "step", {"step_no": 0, "tool": "fs_read", "ok": False, "summary": "없는 파일"})
        repo.add_event(conn, run1["id"], "step", {"step_no": 1, "tool": "shell_exec", "ok": False, "summary": "명령 거부"})
        repo.add_event(conn, run1["id"], "step", {"step_no": 2, "tool": "fs_read", "ok": True, "summary": "읽음"})
        repo.add_event(conn, run1["id"], "done", {"status": "completed"})
        s1 = turn_summary.summarize_run(conn, run1["id"])
        assert s1["steps"] == 3 and s1["failures"] == 2
        assert s1["by_tool"] == {"fs_read": 2, "shell_exec": 1}

        batch = turn_summary.summaries_for_runs(conn, [run0["id"], run1["id"], "없는-실행", None])
        assert batch[run0["id"]]["steps"] == 0 and batch[run1["id"]]["failures"] == 2 and batch["없는-실행"] is None
        assert turn_summary.summarize_run(conn, None) is None
    finally:
        conn.close()


# ── UI 정적 가드 ────────────────────────────────────────────
def test_m42_ui_and_bell_guards(client):
    index = client.get("/index.html").text
    assert index.index("/bell.js") < index.index("/chat.js")
    for needle in ['id="paste-collapse-bar"', 'id="quick-pop"']:
        assert needle in index, needle

    chat = client.get("/chat.js").text
    for needle in [
        "/api/quick-commands", "selectQuick", "paintQuickPopup", "isComposing", "quick-pop", "quick-item",
        "paste-collapse-bar", "paste-collapsed", "syncPasteState", "display.paste_collapse",
        "display.paste_collapse_lines", "display.paste_collapse_chars",
        "display.tool_progress_grouping", "activity-group", "activity-toggle", "activity-chips",
        "/tool-steps", "replayToolSteps", "data-ev-key", "data-run-id",
        "display.turn_summary", "turn-summary", "turnSummaryText", "fmtDuration", "attachRunSummary",
        "clipPreview", "display.tool_preview_length",
        "BroccoliBell.playComplete", 'status === "completed" && window.BroccoliBell',
    ]:
        assert needle in chat, needle

    app = client.get("/app.js").text
    assert "BroccoliChat.onKeyDown" in app

    settings = client.get("/settings.js").text
    for needle in [
        "quick-commands-section", "renderQuickCommands", "/api/quick-commands", "qc-name", "qc-body", "qc-save",
        "set-display-turn-summary", "set-display-grouping", "set-preview-length", "set-preview-save",
        "set-paste-collapse", "set-paste-lines", "set-paste-chars", "set-paste-save",
        "set-bell-on", "set-bell-volume", "set-bell-save", "set-bell-preview",
        "display.turn_summary", "display.tool_progress_grouping", "display.tool_preview_length",
        "display.paste_collapse", "display.bell_on_complete", "display.bell_volume", "BroccoliBell.preview",
        "SQLite 파일 1개 · 스키마 v13",
    ]:
        assert needle in settings, needle

    bell = client.get("/bell.js").text
    for needle in ["AudioContext", "createOscillator", "playComplete", "preview", "display.bell_on_complete",
                   "display.bell_volume", "pointerdown"]:
        assert needle in bell, needle

    style = client.get("/style.css").text
    for sel in [".paste-collapse-bar", ".quick-pop", ".quick-item", ".activity-group", ".activity-toggle",
                ".activity-chips", ".turn-summary", ".qc-row", "textarea.paste-collapsed"]:
        assert sel in style, sel
