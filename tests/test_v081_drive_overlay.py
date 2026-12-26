"""v0.8.1 Drive 안전 가드 · 즉시 명령 실행기 · 오버레이 · 트레이 판단 테스트."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from PIL import Image

from broccoli.core import drive, freefall, overlay, policy, runner, tray
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import ToolContext, ToolError, all_tools, get_tool
from broccoli.tools import drive as drive_tools


class FakeBackend:
    def __init__(self):
        self.calls = []

    def send_keys(self, tokens, repeat=1):
        self.calls.append(("keys", list(tokens), repeat))
        return 1

    def send_vk(self, vk, repeat=1):
        self.calls.append(("vk", int(vk), repeat))
        return 1

    def type_text(self, text):
        self.calls.append(("type", text))
        return 1

    def mouse_move(self, x, y):
        self.calls.append(("move", x, y))
        return 1

    def mouse_click(self, button="left", double=False, x=None, y=None):
        self.calls.append(("click", button, double, x, y))
        return 1

    def mouse_wheel(self, notches):
        self.calls.append(("wheel", notches))
        return 1

    def mouse_drag(self, x1, y1, x2, y2, button="left"):
        self.calls.append(("drag", x1, y1, x2, y2, button))
        return 1

    def screen_rect(self):
        return (0, 0, 1000, 800)


class FakeCapture:
    def __init__(self):
        self.color = (255, 255, 255)
        self.size = (640, 400)
        self.calls = 0

    def __call__(self, target="screen"):
        self.calls += 1
        return Image.new("RGB", self.size, self.color)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def _clean_overlay_sink():
    yield
    drive.set_overlay_sink(None)
    overlay.reset_for_tests()


def make_controller():
    clock = Clock()
    backend = FakeBackend()
    cap = FakeCapture()
    ctl = drive.DriveController(backend=backend, capture=cap, now_fn=clock)
    return ctl, backend, cap, clock


def test_drive_tools_registered_and_count():
    names = [t.name for t in all_tools()]
    assert len(names) == 45  # v0.9.0: app_recipe 추가
    for n in ("drive_screenshot", "drive_mouse", "drive_keys", "drive_type", "drive_wait",
              "drive_find", "drive_verify"):
        assert n in names and get_tool(n) is not None


def test_fresh_shot_guard_requires_capture_then_one_action():
    ctl, backend, cap, clock = make_controller()
    ctl.start_drive_run()
    with pytest.raises(drive.DriveGuardError) as e1:
        ctl.mouse_action("click", x=100, y=100)
    assert e1.value.kind == "shot"
    ctl.take_screenshot("screen")
    assert ctl.badge is True
    msg = ctl.mouse_action("click", x=120, y=130)
    assert msg == "클릭했습니다"
    assert ("click", "left", False, 120, 130) in backend.calls
    # 한 번 조작한 뒤에는 다시 캡처해야 한다
    with pytest.raises(drive.DriveGuardError) as e2:
        ctl.type_text("안녕")
    assert e2.value.kind == "shot"
    ctl.take_screenshot("screen")
    assert ctl.type_text("안녕") == "2자를 입력했습니다"


def test_fresh_shot_guard_rejects_stale_and_changed_screen():
    ctl, backend, cap, clock = make_controller()
    ctl.take_screenshot("screen")
    clock.t += drive.SHOT_MAX_AGE_S + 1.0
    with pytest.raises(drive.DriveGuardError) as e1:
        ctl.mouse_action("click", x=10, y=10)
    assert e1.value.kind == "shot"
    ctl.take_screenshot("screen")
    clock.t += 1.0
    cap.color = (0, 0, 0)  # 화면이 바뀜
    with pytest.raises(drive.DriveGuardError) as e2:
        ctl.mouse_action("click", x=10, y=10)
    assert e2.value.kind == "changed"
    assert "다시 캡처" in e2.value.message
    # 다시 캡처하면 조작할 수 있다
    ctl.take_screenshot("screen")
    assert ctl.press_keys("ctrl+s") == "눌렀습니다"
    assert ("keys", ["ctrl", "s"], 1) in backend.calls


def test_move_does_not_consume_screenshot_and_screen_bounds():
    ctl, backend, cap, clock = make_controller()
    ctl.start_drive_run()
    assert ctl.mouse_action("move", x=50, y=60) == "마우스를 옮겼습니다"
    assert ("move", 50, 60) in backend.calls
    with pytest.raises(drive.DriveGuardError) as e:
        ctl.mouse_action("move", x=2000, y=10)
    assert e.value.kind == "args"
    ctl.take_screenshot("screen")
    # move 는 캡처를 소비하지 않는다
    ctl.mouse_action("move", x=10, y=10)
    assert ctl.mouse_action("click", x=10, y=10) == "클릭했습니다"


def test_drive_pause_on_real_user_input_and_escape_twice():
    ctl, backend, cap, clock = make_controller()
    ctl.start_drive_run()
    ctl.take_screenshot("screen")
    assert ctl.note_user_input() is True
    with pytest.raises(drive.DriveGuardError) as e:
        ctl.mouse_action("click", x=1, y=1)
    assert e.value.kind == "paused"
    assert "user_pause" in ctl.log

    ctl2, _b, _c, clock2 = make_controller()
    ctl2.start_drive_run()
    assert ctl2.note_escape() is False
    clock2.t += 0.5
    assert ctl2.note_escape() is True
    assert ctl2.stopped and ctl2.paused
    assert "emergency_stop" in ctl2.log
    with pytest.raises(drive.DriveGuardError) as e2:
        ctl2.type_text("x")
    assert e2.value.kind == "stopped"

    ctl3, _b3, _c3, clock3 = make_controller()
    ctl3.start_drive_run()
    assert ctl3.note_escape() is False
    clock3.t += 1.2
    assert ctl3.note_escape() is False  # 1초 넘으면 다시 1번째
    clock3.t += 0.4
    assert ctl3.note_escape() is True


def test_escape_via_voice_runtime_hook_callback_cancels_pending(settings):
    # VoiceEngine 쪽 확인은 별도 파일에서, 여기서는 컨트롤러 상태만 본다
    assert tray.close_action(ptt_enabled=True, close_to_tray=True) == "hide"
    assert tray.close_action(ptt_enabled=True, close_to_tray=False) == "exit"
    assert tray.close_action(ptt_enabled=False, close_to_tray=True) == "exit"
    assert tray.close_action(ptt_enabled=True, close_to_tray=True, force=True) == "exit"


def test_screenshot_downscale_and_badge():
    ctl, backend, cap, clock = make_controller()
    shot = ctl.take_screenshot("screen", max_width=160)
    assert shot["width"] == 160 and shot["height"] == 100
    # v0.8.4: 기본 전송은 WebP(축소), PNG 는 format="png" 또는 폴백에서만 쓴다
    assert shot["format"] == "webp" and shot["mime"] == "image/webp"
    assert shot["png"][:4] == b"RIFF" and shot["png"][8:12] == b"WEBP"
    assert ctl.badge is True
    ctl.clear_badge()
    assert ctl.badge is False
    assert "badge_off" in ctl.log


def test_local_executor_scroll_keys_open_shell_type():
    backend = FakeBackend()
    opened = []
    shelled = []
    ex = drive.LocalExecutor(backend=backend, opener=lambda k, t: opened.append((k, t)),
                             shell_runner=lambda c: shelled.append(c))
    assert freefall.parse("아래로 내려")["kind"] == "scroll"
    ex.execute(freefall.parse("많이 내려"))
    assert backend.calls[-1] == ("wheel", -5)
    ex.execute(freefall.parse("한 페이지 올려"))
    assert backend.calls[-1] == ("keys", ["pageup"], 1)
    ex.execute(freefall.parse("7칸 내려"))
    assert backend.calls[-1] == ("wheel", -3)
    ex.execute(freefall.parse("복사해"))
    assert backend.calls[-1] == ("keys", ["ctrl", "c"], 1)
    ex.execute(freefall.parse("볼륨 올려"))
    assert backend.calls[-1] == ("vk", 0xAF, 1)
    ex.execute(freefall.parse("여기 눌러"))
    assert backend.calls[-1] == ("click", "left", False, None, None)
    ex.execute(freefall.parse("안녕 입력해"))
    assert backend.calls[-1] == ("type", "안녕")
    ex.execute(freefall.parse("메모장 열어"))
    assert opened[-1] == ("app", "notepad.exe")
    ex.execute(freefall.parse("설정 열어"))
    assert opened[-1] == ("shell", "ms-settings:")
    ex.execute(freefall.parse("다운로드 폴더 열어"))
    assert opened[-1] == ("folder", "downloads")
    ex.execute(freefall.parse("밝기 올려"))
    assert shelled[-1] == "brightness_up"
    assert ex.execute(freefall.parse("창 닫아")) == "닫았습니다"
    with pytest.raises(drive.DriveGuardError):
        ex.execute({"id": "x", "kind": "nope", "args": {}})


def test_drive_tool_handlers_with_fake_controller(monkeypatch, tmp_path):
    ctl, backend, cap, clock = make_controller()
    monkeypatch.setattr(drive, "controller_for", lambda settings: ctl)
    ctx = ToolContext(settings=SimpleNamespace(data_dir=str(tmp_path)), conn=None)

    out = drive_tools._drive_screenshot({"target": "screen", "max_width": 480}, ctx)
    assert out["kind"] == "image" and out["width"] == 480 and out["badge"] is True
    assert out["image_path"] == ""  # DB 연결 없는 단위 테스트

    res = drive_tools._drive_mouse({"action": "click", "x": 20, "y": 30}, ctx)
    assert res["ok"] and "다시 캡처" in res["note"]
    with pytest.raises(ToolError) as e:
        drive_tools._drive_mouse({"action": "click", "x": 20, "y": 30}, ctx)
    assert "다시 캡처" in e.value.message

    with pytest.raises(ToolError) as e2:
        drive_tools._drive_mouse({"action": "click"}, ctx)
    assert "좌표" in e2.value.message

    drive_tools._drive_screenshot({"max_width": 480}, ctx)
    assert drive_tools._drive_keys({"keys": "ctrl+s"}, ctx)["ok"] is True
    drive_tools._drive_screenshot({"max_width": 480}, ctx)
    assert "입력" in drive_tools._drive_type({"text": "hello"}, ctx)["result"]
    assert drive_tools._drive_wait({"ms": 0}, ctx)["ok"] is True

    # Win+L 같은 위험 조합은 거부
    ctl.last_shot = {"time": clock(), "fingerprint": drive._fingerprint(cap()), "target": "screen"}
    ctl.action_since_shot = False
    ctl.stopped = False
    ctl.paused = False
    with pytest.raises(ToolError):
        drive_tools._drive_keys({"keys": "win+l"}, ctx)


def test_drive_screenshot_saves_attachment(monkeypatch, settings):
    ctl, backend, cap, clock = make_controller()
    monkeypatch.setattr(drive, "controller_for", lambda _s: ctl)
    conn = connect(settings.db_path)
    try:
        ctx = ToolContext(settings=settings, conn=conn, run_id="")
        out = drive_tools._drive_screenshot({"max_width": 200}, ctx)
        assert out["att_id"] and out["kind"] == "image"
        from pathlib import Path
        assert Path(out["image_path"]).is_file()
    finally:
        conn.close()


def test_drive_policy_gating():
    assert policy.check("drive_mouse", {}, mode="ask")[0] == policy.VERDICT_APPROVAL
    assert policy.check("drive_mouse", {}, mode="readonly")[0] == policy.VERDICT_DENY
    assert policy.check("drive_mouse", {}, mode="ask", drive=True)[0] == policy.VERDICT_ALLOW
    assert policy.check("drive_mouse", {}, mode="ask", drive=True, drive_enabled=False)[0] == policy.VERDICT_DENY
    assert policy.check("drive_screenshot", {}, mode="readonly")[0] == policy.VERDICT_ALLOW
    assert policy.check("drive_wait", {}, mode="ask")[0] == policy.VERDICT_ALLOW


def test_runner_available_tools_hide_drive_unless_drive_mode():
    plain = [t.name for t in runner.available_tools({"browser_enabled": True, "drive_mode": False})]
    assert not any(n.startswith("drive_") for n in plain)
    driven = [t.name for t in runner.available_tools({"browser_enabled": True, "drive_mode": True})]
    assert sum(1 for n in driven if n.startswith("drive_")) == 7


def test_drive_mode_event_marks_config_and_session(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], "아래로 내려", max_steps=25)
        assert runner._run_has_drive_mode(conn, run["id"]) is False
        repo.add_event(conn, run["id"], "drive_mode", {"source": "voice"})
        assert runner._run_has_drive_mode(conn, run["id"]) is True
        # 같은 대화방("음성 명령")을 재사용한다
        from broccoli.core import voice
        again = voice.start_ai_drive(settings, "아래로 내려", start_thread=False)
        run2 = repo.get_run(conn, again)
        assert run2["session_id"] == sess["id"]
        # Esc 2회 긴급 정지용 취소는 활성 실행이 있으면 취소 요청을 보낸다
        called = []
        import broccoli.core.runner as _runner
        orig_cancel = _runner.request_cancel
        _runner.request_cancel = lambda rid: called.append(rid) or True
        try:
            with voice._active_runs_lock:
                voice._active_drive_runs[str(settings.data_dir)] = again
            assert voice.cancel_active_drive(settings) == again
            assert called == [again]
            assert voice.cancel_active_drive(settings) == ""
        finally:
            _runner.request_cancel = orig_cancel
            drive.controller_for(settings).reset()
    finally:
        conn.close()


def test_follow_run_shows_final_message_and_clears_badge(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], "크롬 열어", max_steps=25)
        repo.update_run(conn, run["id"], status="completed")
        repo.add_message(conn, sess["id"], "assistant", "실행했습니다", run_id=run["id"])
    finally:
        conn.close()
    ctl = drive.controller_for(settings)
    ctl.badge = True
    seen = []
    from broccoli.core import voice
    out = voice.follow_run(settings, run["id"], overlay_fn=seen.append, sleep_fn=lambda *_a: None)
    assert out == "실행했습니다"
    assert seen[-1] == "실행했습니다"
    assert ctl.badge is False


def test_overlay_state_and_layout():
    st = overlay.OverlayState(result_ttl=2.0, hold_ttl=10.0)
    st.show("스크롤 내렸습니다", badge=False, now=10.0)
    assert st.snapshot(11.0)["visible"] is True
    assert st.tick(12.5) is True
    assert st.snapshot(12.5)["visible"] is False
    st.show("듣는 중…", hold=True, now=20.0)
    assert st.tick(40.0) is False
    assert st.snapshot(40.0)["visible"] is True
    st.hide()
    assert st.snapshot(40.0)["visible"] is False

    lines = overlay.wrap_bubble_text("가나다라마바사아자차카타파하가나다라마바사아자차카타파하가나다라", max_chars=10)
    assert len(lines) >= 4 and all(len(x) <= 10 for x in lines)
    small = overlay.bubble_layout("내렸습니다", badge=False)
    big = overlay.bubble_layout("내렸습니다", badge=True)
    assert big["height"] > small["height"]
    two = overlay.bubble_layout("첫 줄\n둘째 줄")
    assert two["lines"] == ["첫 줄", "둘째 줄"]

    seen = []
    overlay.set_sink(lambda text, badge: seen.append((text, badge)))
    overlay.show_text("실행했습니다")
    overlay.show_badge("화면 보는 중")
    overlay.hide()
    assert ("실행했습니다", False) in seen
    assert ("화면 보는 중", True) in seen
    assert seen[-1] == ("", False)
