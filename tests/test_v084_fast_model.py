"""v0.8.4 음성·화면 조작(Drive) 전용 초고속 모델 분리 테스트."""

from __future__ import annotations

import json
import time

from broccoli.core import runner, voice
from broccoli.db import repo
from broccoli.db.connection import connect


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup(settings, fake_llm, *, fast=None, primary_model="fake/model-a"):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.provider", "custom")
        repo.set_setting(conn, "providers.custom.base_url", fake_llm.openai_base)
        repo.set_setting(conn, "llm.primary_model", {"provider": "custom", "model": primary_model})
        if fast is not None:
            repo.set_setting(conn, "drive.fast_model", fast)
    finally:
        conn.close()


def _make_run(settings, *, drive_mode: bool):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], "지금 화면 확인해줘", max_steps=3)
        if drive_mode:
            repo.add_event(conn, run["id"], "drive_mode", {"source": "voice"})
        return run["id"]
    finally:
        conn.close()


def _chat_models(fake_llm):
    return [b.get("model") for (m, path, b) in fake_llm.requests
            if path == "/v1/chat/completions" and isinstance(b, dict)]


def _events(settings, run_id, kind=None):
    conn = connect(settings.db_path)
    try:
        rows = conn.execute("SELECT type, payload_json FROM run_events WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
        out = []
        for r in rows:
            try:
                data = json.loads(r["payload_json"] or "{}")
            except ValueError:
                data = {}
            if kind is None or r["type"] == kind:
                out.append((r["type"], data))
        return out
    finally:
        conn.close()


def test_drive_run_uses_fast_model_when_key_exists(settings, fake_llm):
    _setup(settings, fake_llm, fast={"provider": "custom", "model": "fake/model-b"})
    run_id = _make_run(settings, drive_mode=True)
    fake_llm.script = [_plan("respond", text="화면을 확인했어요.")]
    runner.execute_run(settings, run_id)
    models = _chat_models(fake_llm)
    assert models and models[0] == "fake/model-b"
    assert "fake/model-a" not in models


def test_drive_run_falls_back_to_chat_model_when_fast_key_missing(settings, fake_llm):
    _setup(settings, fake_llm, fast={"provider": "openai", "model": "gpt-4o-mini"})
    run_id = _make_run(settings, drive_mode=True)
    fake_llm.script = [_plan("respond", text="일반 모델로 진행했어요.")]
    runner.execute_run(settings, run_id)
    models = _chat_models(fake_llm)
    assert models and models[0] == "fake/model-a"
    notices = [d.get("text", "") for t, d in _events(settings, run_id, "notice")]
    assert any("빠른 모델의 API 키가 없어" in t for t in notices)

    st = voice.voice_status(settings)
    assert st["fast_model"] == {"provider": "openai", "model": "gpt-4o-mini"}
    assert st["fast_model_ready"] is False
    assert "일반 대화 모델로 진행" in st["fast_model_note"]


def test_normal_chat_run_ignores_fast_model(settings, fake_llm):
    _setup(settings, fake_llm, fast={"provider": "custom", "model": "fake/model-b"})
    run_id = _make_run(settings, drive_mode=False)
    fake_llm.script = [_plan("respond", text="안녕하세요.")]
    runner.execute_run(settings, run_id)
    models = _chat_models(fake_llm)
    assert models and models[0] == "fake/model-a"
    assert "fake/model-b" not in models


def test_fast_model_ready_flag_reported_in_voice_status(settings, fake_llm):
    _setup(settings, fake_llm, fast={"provider": "custom", "model": "fake/model-b"})
    st = voice.voice_status(settings)
    assert st["fast_model"] == {"provider": "custom", "model": "fake/model-b"}
    assert st["fast_model_ready"] is True and st["fast_model_note"] == ""


def test_fast_model_setting_validation(client, auth):
    ok = client.put("/api/settings", headers=auth, json={"drive.fast_model": {"provider": "openai", "model": " gpt-4o-mini "}})
    assert ok.status_code == 200
    assert ok.json()["settings"]["drive.fast_model"] == {"provider": "openai", "model": "gpt-4o-mini"}
    cleared = client.put("/api/settings", headers=auth, json={"drive.fast_model": None})
    assert cleared.status_code == 200 and cleared.json()["settings"]["drive.fast_model"] is None
    for bad in ({"provider": "nope", "model": "x"}, {"provider": "openai", "model": "  "}, "gpt-4o-mini", 1):
        r = client.put("/api/settings", headers=auth, json={"drive.fast_model": bad})
        assert r.status_code == 422, (bad, r.text)


def test_tool_context_carries_model_for_drive_screenshot(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], "화면 확인", max_steps=3)
        cfg = {"allowed_folders": [], "mode": "smart", "allow_local_fetch": False,
               "external_skill_dirs": [], "model_target": {"provider": "custom", "model": "fast/mini"}}
        ctx = runner._tool_context(settings, conn, run, cfg)
        assert ctx.provider == "custom" and ctx.model == "fast/mini"
    finally:
        conn.close()
