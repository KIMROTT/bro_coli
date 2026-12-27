"""v0.9.3 속도·알람음·UX 패치 회귀 테스트."""

from __future__ import annotations

import json
import struct
import time

import pytest
from PIL import Image

from broccoli.core import alarm, carryover, drive, freefall, runner, tts, voice, win_input
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm.openai_compat import OpenAICompatProvider


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


# ── 1. 단순 스크롤·연속 동작 freefall ──────────────────────────────────────
def test_scroll_commands_are_local_immediate_without_llm():
    out = freefall.dispatch("스크롤 좀 많이 내려줘")
    assert out["route"] == "local" and out["action"]["kind"] == "scroll"
    assert out["action"]["args"]["amount"] == 5
    assert out["result"] == "스크롤 내렸어요"
    assert freefall.dispatch("위로 올려줘")["action"]["args"]["direction"] == "up"


def test_scroll_context_follows_previous_scroll():
    last = {"action": freefall.parse("스크롤 내려"), "at": time.time()}
    more = freefall.dispatch("좀만 더", last=last)
    assert more["route"] == "local" and more["action"]["kind"] == "scroll"
    assert more["action"]["args"]["direction"] == "down" and more["action"].get("repeated") is True
    down = freefall.dispatch("더 내려줘", last=last)
    assert down["route"] == "local" and down["action"]["args"]["direction"] == "down"
    up = freefall.dispatch("좀만 더 내려줘", last={"action": freefall.parse("위로 올려"), "at": time.time()})
    assert up["route"] == "local" and up["action"]["kind"] == "scroll"
    assert up["action"]["args"]["direction"] == "down"


# ── 2. 단순 사이트 열기 즉시 실행 + 요청 외 클릭 금지 ────────────────────
def test_simple_open_with_repeated_colloquial_tail_is_local_url():
    for text in ("네이버 열어줘", "네이버 열어줘, 네이버.", "네이버 열어줘, 네이버"):
        out = freefall.dispatch(text)
        assert out["route"] == "local", text
        assert out["action"]["id"] == "open_네이버"
        assert out["action"]["args"]["target"] == "https://www.naver.com"


class _FakeDriveCapture:
    def __call__(self, target="screen"):
        return Image.new("RGB", (320, 240), (20, 20, 20))


def test_drive_input_suppression_ignores_late_self_input_callback(monkeypatch):
    ctl = drive.DriveController(backend=win_input, capture=_FakeDriveCapture())
    ctl.start_drive_run()
    monkeypatch.setattr(win_input, "recent_self_input", lambda *a, **k: True)
    assert ctl.note_user_input() is False
    assert ctl.paused is False
    monkeypatch.setattr(win_input, "recent_self_input", lambda *a, **k: False)
    assert ctl.note_user_input() is True and ctl.paused is True
    ctl.end_drive_run()


def test_recent_self_input_window_uses_monotonic():
    try:
        win_input.note_self_input(100.0)
        assert win_input.recent_self_input(0.5, now=100.3) is True
        assert win_input.recent_self_input(0.5, now=101.0) is False
    finally:
        win_input.note_self_input(0.0)


def test_keyboard_typing_chain_uses_one_screenshot_but_click_still_needs_new_shot():
    class Backend:
        def __init__(self):
            self.keys = []

        def foreground_kind(self):
            return "browser"

        def send_keys(self, combo, repeat=1):
            self.keys.append(combo)

        def type_text(self, text):
            return len(text)

        def mouse_click(self, **kw):
            pass

    be = Backend()
    ctl = drive.DriveController(backend=be, capture=_FakeDriveCapture())
    ctl.start_drive_run()
    ctl.take_screenshot("screen")
    assert ctl.press_keys("ctrl+l") == "눌렀어요"
    assert ctl.type_text("naver.com") == "9자를 입력했어요"
    assert ctl.press_keys("enter") == "눌렀어요"
    with pytest.raises(drive.DriveGuardError) as e:
        ctl.press_keys("enter")
    assert e.value.kind == "shot"
    with pytest.raises(drive.DriveGuardError):
        ctl.mouse_action("click", x=10, y=10)
    ctl.take_screenshot("screen")
    assert ctl.mouse_action("click", x=10, y=10) == "클릭했어요"
    ctl.end_drive_run()


def _setup_llm(settings, fake_llm):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.provider", "custom")
        repo.set_setting(conn, "providers.custom.base_url", fake_llm.openai_base)
        repo.set_setting(conn, "llm.primary_model", {"provider": "custom", "model": "fake/model-a"})
        repo.set_setting(conn, "approval_mode", "autonomy")
        repo.set_setting(conn, "title.auto", False)
    finally:
        conn.close()


def _make_drive_run(settings, goal: str):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], goal, max_steps=10)
        repo.add_event(conn, run["id"], "drive_mode", {"source": "voice"})
        return run["id"], sess["id"]
    finally:
        conn.close()


def _chat_bodies(fake_llm):
    return [b for (_m, path, b) in fake_llm.requests
            if path == "/v1/chat/completions" and isinstance(b, dict)]


def test_drive_simple_open_stops_immediately_after_browser_open(settings, fake_llm, monkeypatch):
    _setup_llm(settings, fake_llm)
    run_id, _sid = _make_drive_run(settings, "네이버 열어줘, 네이버.")
    executed = []

    def fake_exec(_settings, conn, _run, call, _cfg):
        executed.append(call["tool"])
        if call["tool"] != "browser_open":
            raise AssertionError("요청 외 도구가 실행됐어요: " + str(call["tool"]))
        out = {"ok": True, "url": "https://www.naver.com", "title": "NAVER"}
        repo.update_tool_call(conn, call["id"], status="succeeded", output_json=json.dumps(out, ensure_ascii=False), finished_at=repo.now_iso())
        return json.dumps(out, ensure_ascii=False), True

    monkeypatch.setattr(runner, "_execute_call", fake_exec)
    fake_llm.script = [
        _plan("tool", tool="browser_open", args={"url": "https://www.naver.com"}),
        _plan("tool", tool="browser_click", args={"text": "메일"}),
    ]
    runner.execute_run(settings, run_id)
    conn = connect(settings.db_path)
    try:
        run = repo.get_run(conn, run_id)
        msgs = repo.list_messages(conn, run["session_id"])
    finally:
        conn.close()
    assert run["status"] == "completed"
    assert executed == ["browser_open"]
    assert len(_chat_bodies(fake_llm)) == 1
    assert msgs[-1]["role"] == "assistant" and msgs[-1]["content"] == "네이버 열었어요."


def test_drive_simple_open_blocks_unrequested_click(settings, fake_llm, monkeypatch):
    _setup_llm(settings, fake_llm)
    run_id, sid = _make_drive_run(settings, "네이버 열어줘, 네이버.")
    executed = []

    def fake_exec(_settings, conn, _run, call, _cfg):
        executed.append(call["tool"])
        return json.dumps({"ok": True}), True

    monkeypatch.setattr(runner, "_execute_call", fake_exec)
    fake_llm.script = [
        _plan("tool", tool="browser_click", args={"text": "메일"}),
        _plan("respond", text="네이버를 열지 못했어요."),
    ]
    runner.execute_run(settings, run_id)
    assert executed == []
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        msgs = repo.list_messages(conn, sid)
    finally:
        conn.close()
    assert any(c["tool"] == "browser_click" and c["status"] == "denied" for c in calls)
    assert any("추가로 클릭하지 말고" in str(c.get("error") or "") for c in calls)
    assert msgs


# ── 3. 두 번째 요청부터 느려지는 원인 개선 ────────────────────────────────
def test_previous_turn_note_skips_drive_observations(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        r1 = repo.create_run(conn, sess["id"], "이전 작업", max_steps=5)
        repo.update_run(conn, r1["id"], status="completed", step_no=2)
        repo.upsert_run_step(conn, r1["id"], 0,
                             json.dumps({"action": "tool", "tool": "drive_screenshot", "args": {}}),
                             "화면 캡처 결과 아주 긴 내용 " * 30)
        repo.upsert_run_step(conn, r1["id"], 1,
                             json.dumps({"action": "tool", "tool": "drive_click", "args": {}}),
                             "클릭 결과")
        repo.upsert_run_step(conn, r1["id"], 2,
                             json.dumps({"action": "tool", "tool": "fs_read", "args": {"path": "a.txt"}}),
                             "파일 내용 요약")
        r2 = repo.create_run(conn, sess["id"], "다음 작업", max_steps=5)
        note = carryover.previous_turn_note(conn, sess["id"], r2["id"], current_goal="다음 작업")
    finally:
        conn.close()
    assert "화면 캡처 결과" not in note and "클릭 결과" not in note
    assert "파일 내용 요약" in note


def test_drive_prompt_allows_key_typing_chain_and_forbids_unrequested_clicks():
    note = runner.DRIVE_MODE_NOTE
    assert "캡처 1장으로 연속" in note
    assert "요청한 대상만 조작" in note and "요청하지 않은 메일" in note
    assert "목표 화면이 이미 열렸으면" in note
    assert "한 번에 한 동작씩" not in note


# ── 4. 세션 0개 PTT: 조용히 로컬 실행, 세션 자동 생성 안 함 ────────────────
def test_ptt_local_command_with_zero_sessions_does_not_create_session(settings):
    class Rec:
        def record(self, stop_event, max_seconds=30.0):
            stop_event.wait(0.01)
            n = int(16000 * 0.5)
            return struct.pack("<" + "h" * n, *([2000, -2000] * (n // 2)))

        def stop(self):
            pass

    shown = []
    calls = []

    class Exec:
        def execute(self, action):
            calls.append(action["id"])
            return action.get("result") or "했어요"

    conn = connect(settings.db_path)
    try:
        before = len(repo.list_sessions(conn))
    finally:
        conn.close()
    assert before == 0
    engine = voice.VoiceEngine(
        settings, recorder_factory=lambda: Rec(), transcribe_fn=lambda _wav: "스크롤 내려줘",
        foreground_fn=lambda: "other", overlay_show=lambda t: shown.append(t),
        overlay_hold=lambda t: None, overlay_hide=lambda: None, executor=Exec(),
        ai_starter=lambda t: pytest.fail("로컬 명령이 AI 로 넘어감"))
    engine.start_recording()
    res = engine.finish_recording()
    assert res["ok"] and res["route"] == "local"
    assert calls == ["scroll_down"] and shown and shown[-1] == "스크롤 내렸어요"
    conn = connect(settings.db_path)
    try:
        assert len(repo.list_sessions(conn)) == 0
    finally:
        conn.close()


def test_chat_js_does_not_auto_open_background_voice_session():
    from pathlib import Path
    js = (Path(voice.__file__).resolve().parents[1] / "web" / "chat.js").read_text(encoding="utf-8")
    assert "openSession(ad.session_id)" not in js
    assert "몰래 바꾸지 않는다" in js


# ── 5. TTS 제거 + 로컬 알람음 ───────────────────────────────────────────────
def test_alarm_has_no_network_or_external_tts_dependency():
    from pathlib import Path
    root = Path(alarm.__file__).resolve().parent
    src = (root / "alarm.py").read_text(encoding="utf-8")
    for bad in ("edge_tts", "edge-tts", "System.Speech", "SpeechSynthesizer", "powershell"):
        assert bad not in src
    assert "winsound" in src
    assert tts.play is alarm.play


def test_runner_rings_alarm_on_completion_and_approval(settings, fake_llm, monkeypatch):
    played = []
    monkeypatch.setattr(alarm, "play", lambda _s, kind="done": played.append(kind) or True)
    _setup_llm(settings, fake_llm)
    run_id, _sid = _make_drive_run(settings, "화면 확인")
    fake_llm.script = [_plan("respond", text="확인했어요.")]
    runner.execute_run(settings, run_id)
    assert played == ["done"]


# ── 6. 말풍선 너비·어투 ────────────────────────────────────────────────────
def test_bubble_css_gives_short_reply_full_single_line_width():
    from pathlib import Path
    css = (Path(voice.__file__).resolve().parents[1] / "web" / "style.css").read_text(encoding="utf-8")
    assert ".msg.assistant > div { min-width: 0; max-width: min(86%, 720px); width: fit-content; }" in css
    assert ".msg.assistant .bubble { max-width: 100%; width: fit-content;" in css


def test_freefall_results_use_hae_style_not_seupnida():
    for text in ("스크롤 내려줘", "위로 올려줘", "볼륨 올려", "복사해", "새 탭"):
        out = freefall.dispatch(text)
        if out.get("route") != "local":
            continue
        result = str(out.get("result") or out.get("action", {}).get("result") or "")
        assert "습니다" not in result and "합니다" not in result, (text, result)
