"""v0.8.3 핫픽스 테스트: freefall 우선 라우팅·말줄임표, PTT 선점, 탭에서 사이트 열기,
짧게/작게 문구 분리, 생각 중 스피너, 새 PTT 말풍선 초기화·배지 간격, 배지 즉시 숨김."""

from __future__ import annotations

import json
import struct

import pytest
from PIL import Image

from broccoli.core import drive, freefall, overlay, runner, voice, win_audio
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools.base import ToolContext  # noqa: F401


def pcm(seconds: float = 0.5, amp: int = 2000) -> bytes:
    n = int(16000 * seconds)
    return struct.pack("<" + "h" * n, *([amp, -amp] * (n // 2)))


class FakeRecorder:
    def __init__(self, data: bytes):
        self.data = data

    def record(self, stop_event, max_seconds: float = 30.0) -> bytes:
        stop_event.wait(0.01)
        return self.data

    def stop(self):
        pass


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, action):
        self.calls.append(action)
        return action.get("result") or "실행했습니다"


class TabBackend:
    def __init__(self, fg: str = "browser"):
        self.fg = fg
        self.events = []

    def foreground_kind(self):
        return self.fg

    def send_keys(self, tokens, repeat=1):
        self.events.append(("keys", list(tokens)))
        return 1

    def type_text(self, text):
        self.events.append(("type", text))
        return len(text)

    def mouse_move(self, x, y):
        self.events.append(("mouse_move", x, y))

    def mouse_click(self, *a, **k):
        self.events.append(("mouse_click", a, k))


# ── 1) freefall 최우선 라우팅 · 말줄임표 정리 ──────────────────────────
@pytest.mark.parametrize("text,expected_id,expected_kind", [
    ("크롬 열어줘", "open_크롬", "open"),
    ("크롬 열어줘…", "open_크롬", "open"),
    ("크롬 열어줘...", "open_크롬", "open"),
    ("크롬 열어줘!", "open_크롬", "open"),
    ("브라우저 실행", "open_브라우저", "open"),
    ("브라우저 실행…", "open_브라우저", "open"),
    ("브라우저 실행해줘", "open_브라우저", "open"),
    ("다운로드 폴더 열어줘…", "open_downloads", "open"),
    ("다운로드 폴더 열어줘...", "open_downloads", "open"),
    ("다운로드 폴더 열어줘 . . .", "open_downloads", "open"),
    ("크롬 열어줘라", "open_크롬", "open"),
    ("크롬좀 열어줘", "open_크롬", "open"),
    ("브라우저 빨리 실행해줘", "open_브라우저", "open"),
    ("크롬 창 열어줘", "open_크롬", "open"),
    ("브라우저 창 실행해줘…", "open_브라우저", "open"),
])
def test_freefall_open_commands_route_local_with_ellipsis(text, expected_id, expected_kind):
    out = freefall.dispatch(text)
    assert out["route"] == "local", (text, out)
    assert out["action"]["id"] == expected_id and out["action"]["kind"] == expected_kind


def test_normalize_strips_stt_ellipsis_and_endings():
    assert freefall.normalize("다운로드 폴더 열어줘…") == "다운로드 폴더 열어"
    assert freefall.normalize("다운로드 폴더 열어줘...") == "다운로드 폴더 열어"
    assert freefall.normalize("크롬 열어줘….") == "크롬 열어"
    assert freefall.normalize("브라우저 실행해 주세요…") == "브라우저 실행"
    assert freefall.normalize("아래로 내려줘!") == "아래로 내려"
    # 강도 키워드와 반복은 계속 보존
    assert freefall.parse("조금 내려줘…")["args"]["amount"] == 1
    assert freefall.parse("많이 내려줘...")["args"]["amount"] == 5


def test_voice_routes_open_commands_to_freefall_before_ai(settings):
    started = []
    ex = FakeExecutor()
    engine = voice.VoiceEngine(
        settings, recorder_factory=lambda: FakeRecorder(pcm(0.5)),
        transcribe_fn=lambda wav: "크롬 열어줘…", foreground_fn=lambda: "other",
        overlay_show=lambda t: None, overlay_hold=lambda t: None, overlay_hide=lambda: None,
        overlay_thinking=lambda t: None, overlay_clear_badge=lambda: None,
        executor=ex, ai_starter=lambda t: started.append(t) or "run_ai",
    )
    engine.start_recording()
    res = engine.finish_recording()
    assert res["route"] == "local" and res["action"]["id"] == "open_크롬"
    assert ex.calls and ex.calls[0]["id"] == "open_크롬"
    assert started == []


# ── 2) PTT 재발화 선점 ────────────────────────────────────────────────
def test_new_ptt_cancels_previous_drive_and_clears_bubble_badge(settings, monkeypatch):
    overlay.reset_for_tests()
    called = []
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: called.append(rid) or True)
    old_id = voice.start_ai_drive(settings, "이전 작업")
    ctl = drive.controller_for(settings)
    assert ctl.drive_running is True
    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    overlay.show_text("이전 답변")
    assert overlay.snapshot()["badge"] is True
    holds = []
    engine = voice.VoiceEngine(
        settings, recorder_factory=lambda: FakeRecorder(pcm(0.5)),
        transcribe_fn=lambda wav: "크롬 열어줘", foreground_fn=lambda: "other",
        overlay_show=lambda t: None, overlay_hold=lambda t: (holds.append(t), overlay.show_listening(t)),
        overlay_hide=lambda: None, overlay_thinking=lambda t: None,
        overlay_clear_badge=overlay.clear_badge,
        executor=FakeExecutor(), ai_starter=lambda t: "new",
    )
    assert engine.start_recording() is True
    assert called == [old_id]  # 이전 AI 작업 즉시 취소
    assert ctl.drive_running is False and ctl.badge is False
    snap = overlay.snapshot()
    assert snap["badge"] is False and snap["assistant"]["visible"] is False
    assert snap["user"]["visible"] is True  # 새 내 파란 말풍선이 먼저 보인다
    res = engine.finish_recording()
    assert res["route"] == "local" and res["action"]["id"] == "open_크롬"


def test_stale_follow_run_does_not_overwrite_new_command(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], "이전 작업", max_steps=25)
        repo.update_run(conn, run["id"], status="completed")
        repo.add_message(conn, sess["id"], "assistant", "이전 답변", run_id=run["id"])
    finally:
        conn.close()
    ctl = drive.controller_for(settings)
    ctl.start_drive_run()
    seen = []
    out = voice.follow_run(settings, run["id"], overlay_fn=seen.append, sleep_fn=lambda *_a: None,
                           is_current=lambda: False)
    assert out == "" and seen == []
    assert ctl.drive_running is True  # 새 작업의 상태를 오래된 스레드가 건드리지 않는다
    assert ctl.badge is False
    ctl.reset()


def test_dispatch_preempts_existing_drive(settings, monkeypatch):
    called = []
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: called.append(rid) or True)
    old_id = voice.start_ai_drive(settings, "이전 작업")
    ex = FakeExecutor()
    engine = voice.VoiceEngine(
        settings, transcribe_fn=lambda wav: "크롬 열어줘", foreground_fn=lambda: "other",
        overlay_show=lambda t: None, overlay_hold=lambda t: None, overlay_hide=lambda: None,
        overlay_thinking=lambda t: None, overlay_clear_badge=lambda: None,
        executor=ex, ai_starter=lambda t: "new",
    )
    res = engine.dispatch_transcript("크롬 열어줘…", foreground="other")
    assert res["route"] == "local" and called == [old_id]
    assert drive.controller_for(settings).drive_running is False
    assert ex.calls[0]["id"] == "open_크롬"


# ── 3) 크롬/열린 탭에서 사이트 열기 ─────────────────────────────────────
@pytest.mark.parametrize("text,site,url", [
    ("크롬 열린 탭에서 유튜브 실행해줘", "유튜브", "https://www.youtube.com"),
    ("크롬 열린 탭에서 유튜브 실행", "유튜브", "https://www.youtube.com"),
    ("새 탭에서 네이버 열어줘", "네이버", "https://www.naver.com"),
    ("크롬에서 유튜브 열어", "유튜브", "https://www.youtube.com"),
    ("열린 탭에서 지메일 실행", "지메일", "https://mail.google.com"),
])
def test_browser_tab_site_open_parses_local(text, site, url):
    out = freefall.dispatch(text, foreground="browser")
    assert out["route"] == "local", (text, out)
    action = out["action"]
    assert action["id"] == "open_site_" + site and action["kind"] == "open_tab"
    assert action["args"]["url"] == url


def test_open_tab_uses_ctrl_t_url_enter_when_browser_foreground(monkeypatch):
    monkeypatch.setattr(drive.time, "sleep", lambda *_a: None)
    backend = TabBackend("browser")
    opened = []
    ex = drive.LocalExecutor(backend=backend, opener=lambda k, t: opened.append((k, t)))
    action = freefall.parse("크롬 열린 탭에서 유튜브 실행")
    ex.execute(action)
    assert backend.events == [("keys", ["ctrl", "t"]), ("type", "https://www.youtube.com"), ("keys", ["enter"])]
    assert not any(ev[0].startswith("mouse") for ev in backend.events)
    assert opened == []


def test_open_tab_falls_back_to_default_browser_url(monkeypatch):
    monkeypatch.setattr(drive.time, "sleep", lambda *_a: None)
    backend = TabBackend("other")
    opened = []
    ex = drive.LocalExecutor(backend=backend, opener=lambda k, t: opened.append((k, t)))
    action = freefall.parse("새 탭에서 네이버 열어")
    ex.execute(action)
    assert opened == [("url", "https://www.naver.com")]
    assert backend.events == []


def test_command_catalog_includes_site_tab_commands():
    data = freefall.command_catalog()
    names = {c["id"] for cat in data["categories"] for c in cat["commands"]}
    assert "open_site_유튜브" in names and "open_site_네이버" in names
    for cat in data["categories"]:
        for cmd in cat["commands"]:
            for ex in cmd["examples"]:
                assert freefall.parse(ex) is not None, (cat["name"], cmd["id"], ex)


# ── 4) 짧게 누름 / 소리 작음 문구 분리 ─────────────────────────────────
def test_short_press_and_quiet_messages_are_separate(settings):
    calls = {"n": 0}

    def transcribe(wav):
        calls["n"] += 1
        return "아래로 내려"

    shown = []
    short = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.1)),
                              transcribe_fn=transcribe, overlay_show=lambda t: shown.append(t),
                              overlay_thinking=lambda t: None, overlay_clear_badge=lambda: None)
    short.start_recording()
    res = short.finish_recording()
    assert res["error"] == "too_short" and calls["n"] == 0
    assert voice.SHORT_PRESS_MESSAGE in shown
    assert not any("소리가 작아요" in s for s in shown)

    shown2 = []
    quiet = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.5, amp=0)),
                              transcribe_fn=transcribe, overlay_show=lambda t: shown2.append(t),
                              overlay_thinking=lambda t: None, overlay_clear_badge=lambda: None)
    quiet.start_recording()
    res2 = quiet.finish_recording()
    assert res2["error"] == "too_quiet" and calls["n"] == 0
    assert voice.QUIET_MESSAGE in shown2
    assert not any("길게" in s for s in shown2)


# ── 5) 생각 중 스피너 ─────────────────────────────────────────────────
def test_overlay_thinking_spinner_timeline_and_render():
    st = overlay.OverlayState()
    st.show_assistant("이전 답변", kind="quick", now=1.0)
    st.show_thinking(now=2.0)
    snap = st.snapshot(2.0)
    assert snap["thinking"]["visible"] is True
    assert snap["thinking"]["text"] == "콜리가 생각 중이에요"
    assert snap["assistant"]["visible"] is False
    assert snap["thinking"]["angle"] == 0
    snap2 = st.snapshot(2.25)
    assert snap2["thinking"]["angle"] == 90
    assert st.tick(2.3) is True  # 스피너 회전이 타이머 갱신을 만든다
    img = overlay._render_bubble_image(snap2)
    alphas = [px[3] for px in img.getdata()]
    assert img.mode == "RGBA" and max(alphas) > 200
    # 실제 답변이 오면 스피너가 사라지고 답변 말풍선으로 바뀐다
    st.show_assistant("실행 결과입니다", kind="quick", now=3.0)
    snap3 = st.snapshot(4.0)
    assert snap3["thinking"]["visible"] is False
    assert snap3["assistant"]["visible"] is True
    img2 = overlay._render_bubble_image(snap3)
    assert img2.size[0] > 20 and max(px[3] for px in img2.getdata()) > 200


def test_voice_finish_shows_thinking_then_result_and_follow_run_keeps_spinner(settings):
    thinking = []
    shown = []
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.5)),
                               transcribe_fn=lambda wav: "크롬 열어줘", foreground_fn=lambda: "other",
                               overlay_show=lambda t: shown.append(t), overlay_hold=lambda t: None,
                               overlay_hide=lambda: None, overlay_thinking=lambda t: thinking.append(t),
                               overlay_clear_badge=lambda: None, executor=FakeExecutor(),
                               ai_starter=lambda t: "run_ai")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["ok"] and res["route"] == "local"
    assert thinking and thinking[0] == voice.THINKING_MESSAGE
    assert shown and shown[-1] == "열었습니다"

    # AI 진행 중에는 단계 문구 대신 스피너를 유지하고 마지막 답변만 shown 에 들어간다
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], "테스트", max_steps=25)
        repo.update_run(conn, run["id"], status="running", step_no=1)
    finally:
        conn.close()
    step = {"n": 0}

    def fake_sleep(_):
        step["n"] += 1
        if step["n"] == 1:
            c = connect(settings.db_path)
            try:
                repo.update_run(c, run["id"], status="completed")
                repo.add_message(c, sess["id"], "assistant", "작업을 마쳤어요.", run_id=run["id"])
            finally:
                c.close()

    think_steps = []
    seen_final = []
    out = voice.follow_run(settings, run["id"], overlay_fn=seen_final.append, sleep_fn=fake_sleep,
                           thinking_fn=lambda: think_steps.append(1), is_current=lambda: True)
    assert out == "작업을 마쳤어요." and seen_final == ["작업을 마쳤어요."]
    assert think_steps  # 단계가 진행되는 동안 스피너 유지


# ── 6) 새 PTT 말풍선 초기화 · 배지 8px 간격 ────────────────────────────
def test_new_listening_clears_previous_answer_thinking_and_badge():
    st = overlay.OverlayState()
    st.show_badge_state("화면 보는 중")
    st.show_assistant("이전 답변", kind="quick", now=1.0)
    st.set_hint("멈추려면 Esc 두 번")
    assert st.snapshot(2.0)["assistant"]["visible"] is True
    st.show_listening("듣는 중…", now=3.0)
    snap = st.snapshot(3.0)
    assert snap["user"]["visible"] is True
    assert snap["assistant"]["visible"] is False and snap["assistant"]["text"] == ""
    assert snap["thinking"]["visible"] is False
    assert snap["badge"] is False and snap["hint"] == ""


def test_badge_is_separated_above_answer_bubble_by_8px():
    st = overlay.OverlayState()
    st.show_assistant("실행 결과입니다", kind="quick", now=1.0)
    st.show_badge_state("화면 보는 중")
    snap = st.snapshot(2.0)
    img = overlay._render_bubble_image(snap)
    w, h = img.size
    rows = [any(img.getpixel((x, y))[3] > 0 for x in range(w)) for y in range(h)]
    bands = []
    start = None
    for y, filled in enumerate(rows):
        if filled and start is None:
            start = y
        elif not filled and start is not None:
            bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, h - 1))
    assert len(bands) >= 2, bands
    gap = bands[1][0] - bands[0][1]  # 말풍선 경계 사이 세로 거리(px)
    assert gap >= overlay.BADGE_GAP, (bands, gap)


# ── 7) PTT 종료/취소·Drive 종료 시 배지 즉시 숨김 ─────────────────────
def test_drive_end_clear_and_reset_clear_overlay_badge():
    overlay.reset_for_tests()
    ctl = drive.DriveController()
    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    assert overlay.snapshot()["badge"] is True
    ctl.end_drive_run()
    assert ctl.badge is False and overlay.snapshot()["badge"] is False

    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    ctl.clear_badge()
    assert ctl.badge is False and overlay.snapshot()["badge"] is False

    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    ctl.reset()
    assert ctl.badge is False and overlay.snapshot()["badge"] is False


def test_cancel_active_drive_and_cancel_recording_clear_badge(settings, monkeypatch):
    overlay.reset_for_tests()
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: True)
    rid = voice.start_ai_drive(settings, "이전 작업")
    ctl = drive.controller_for(settings)
    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    assert overlay.snapshot()["badge"] is True
    assert voice.cancel_active_drive(settings) == rid
    assert overlay.snapshot()["badge"] is False and ctl.badge is False

    cleared = []
    hidden = []
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.5)),
                               overlay_show=lambda t: None, overlay_hold=lambda t: None,
                               overlay_hide=lambda: (hidden.append(1), overlay.hide()),
                               overlay_thinking=lambda t: None,
                               overlay_clear_badge=lambda: (cleared.append(1), overlay.clear_badge()))
    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    engine.start_recording()
    overlay.show_badge("화면 보는 중")
    ctl.badge = True
    engine.cancel_recording()
    assert overlay.snapshot()["badge"] is False
    assert cleared and hidden


def test_voice_config_disable_clears_badge_and_drive(client, auth, settings):
    overlay.reset_for_tests()
    ctl = drive.controller_for(settings)
    ctl.drive_running = True
    ctl.badge = True
    overlay.show_badge("화면 보는 중")
    assert overlay.snapshot()["badge"] is True
    r = client.put("/api/voice/config", json={"enabled": False}, headers=auth)
    assert r.status_code == 200
    assert ctl.drive_running is False and ctl.badge is False
    assert overlay.snapshot()["badge"] is False
    overlay.reset_for_tests()


def test_new_ptt_during_old_transcription_discards_stale_result(settings):
    """이전 전사가 끝나기 전에 새 PTT 를 누르면 옛 결과를 버리고 새 발화만 실행한다."""
    import threading
    import time
    entered = threading.Event()
    release = threading.Event()
    ex = FakeExecutor()
    thinking = []
    calls = {"n": 0}

    def transcribe(wav):
        calls["n"] += 1
        if calls["n"] == 1:
            entered.set()
            release.wait(2.0)
            return "이전 명령"
        return "크롬 열어줘"

    holder = {"rec": None}

    def factory():
        rec = FakeRecorder(pcm(0.5))
        holder["rec"] = rec
        return rec

    engine = voice.VoiceEngine(settings, recorder_factory=factory, transcribe_fn=transcribe,
                               foreground_fn=lambda: "other", overlay_show=lambda t: None,
                               overlay_hold=lambda t: None, overlay_hide=lambda: None,
                               overlay_thinking=lambda t: thinking.append(t),
                               overlay_clear_badge=lambda: None, executor=ex,
                               ai_starter=lambda t: "ai")
    engine.start_recording()
    result = {}

    def old_finish():
        result["old"] = engine.finish_recording()

    th = threading.Thread(target=old_finish)
    th.start()
    assert entered.wait(1.0)
    # 전사 중에 새 PTT 발화 시작
    old_recorder = holder["rec"]
    holder["rec"] = None
    assert engine.start_recording() is True
    release.set()
    th.join(2.0)
    assert result["old"]["error"] == "preempted"
    assert ex.calls == []  # 이전 결과는 실행되지 않는다
    res = engine.finish_recording()
    assert res["ok"] and res["action"]["id"] == "open_크롬"
    assert ex.calls and ex.calls[0]["id"] == "open_크롬"
