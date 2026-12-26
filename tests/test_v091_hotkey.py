"""v0.9.1 전역 단축키 핫픽스 테스트.

- 실제 훅 경로(now 를 넘기지 않는 kb_proc/ms_proc 호출)에서 `time` import 누락(NameError)이
  except pass 에 삼켜져 모든 단축키가 조용히 죽던 회귀를 막는다.
- 등록 실패·잘못된 단축키·콜백 예외·훅 사후 종료가 상태와 파일 로그(logs/voice.log)에 남는지 확인한다.
- 단축키 변경(재등록)이 실제 리스너에 반영되는지 가짜 HookThread 로 검증한다.
- 실제 Windows 훅 + OS 입력 주입 검증은 BROCCOLI_LIVE_HOOK=1 일 때만 돈다(단독 실행용).
"""

from __future__ import annotations

import os
import threading
import time
from types import SimpleNamespace

import pytest

from broccoli.core import voice, win_hooks, win_input
from broccoli.db import repo
from broccoli.db.connection import connect


def _set(settings, **kv):
    conn = connect(settings.db_path)
    try:
        for k, v in kv.items():
            repo.set_setting(conn, k, v)
    finally:
        conn.close()


def _wait(pred, timeout=2.0, step=0.02):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(step)
    return bool(pred())


# ── 1. 실제 훅 경로(now 없이 호출) ─────────────────────────────────────────
@pytest.mark.parametrize("hotkey,vk,mods", [
    ("shift+q", 0x51, {"shift"}),
    ("shift+w", 0x57, {"shift"}),
    ("shift+f9", 0x78, {"shift"}),
    ("ctrl+space", 0x20, {"ctrl"}),
])
def test_real_key_path_without_fake_time_starts_and_ends(hotkey, vk, mods):
    ev: list[str] = []
    h = win_hooks.HookThread(hotkey, on_down=lambda: ev.append("down"), on_up=lambda: ev.append("up"))
    # now 를 넘기지 않는다 = kb_proc 이 부르는 실제 경로(time.monotonic 사용)
    h._on_key(vk, False, mods=mods)
    assert ev == ["down"], hotkey
    # 수식키를 먼저 뗀 상태에서 주 키만 뗌 → 종료 (v0.8.6 회귀 방지 유지)
    h._on_key(vk, True, mods=set())
    assert ev == ["down", "up"], hotkey
    assert h.down_count == 1 and h.up_count == 1


def test_real_mouse_path_without_fake_time_starts_and_ends():
    ev: list[str] = []
    h = win_hooks.HookThread("mouse:x1", on_down=lambda: ev.append("down"), on_up=lambda: ev.append("up"))
    h._on_mouse(0x020B, button="x1")
    assert ev == ["down"]
    h._on_mouse(0x020C, button="x1")
    assert ev == ["down", "up"]
    assert h.down_count == 1 and h.up_count == 1


def test_injected_input_ignored_by_default_and_allowed_in_harness():
    ev: list[str] = []
    h = win_hooks.HookThread("shift+q", on_down=lambda: ev.append("down"))
    h._on_key(0x51, False, injected=True, mods={"shift"})
    assert ev == [], "기본은 주입 입력(SendInput 등)을 무시해야 한다"
    h2 = win_hooks.HookThread("shift+q", on_down=lambda: ev.append("harness"), accept_injected=True)
    # accept_injected 는 kb_proc 안에서만 적용된다(여기서는 _on_key 인자로 동작 확인)
    assert h2.accept_injected is True
    h2._on_key(0x51, False, injected=False, mods={"shift"})
    assert ev == ["harness"]


# ── 2. 예외를 조용히 삼키지 않는다 ─────────────────────────────────────────
def test_callback_exception_is_recorded_and_notified():
    errs: list[str] = []

    def boom():
        raise RuntimeError("bad callback")

    h = win_hooks.HookThread("shift+q", on_down=boom, on_error=errs.append)
    h._on_key(0x51, False, mods={"shift"})  # 예외가 밖으로 나오면 실패
    assert h.callback_errors == 1
    assert "boom" in h.last_callback_error and "bad callback" in h.last_callback_error
    assert errs and "bad callback" in errs[0]
    h._on_key(0x51, True, mods=set())  # 예외가 나도 누름 상태는 풀린다
    assert h._down is False


def test_callback_error_notification_is_rate_limited():
    errs: list[str] = []

    def boom():
        raise ValueError("x")

    h = win_hooks.HookThread("shift+q", on_down=boom, on_error=errs.append)
    h._on_key(0x51, False, mods={"shift"})
    h._on_key(0x51, True, mods=set())
    h._on_key(0x51, False, mods={"shift"})
    assert h.callback_errors == 2
    assert len(errs) == 1, "같은 오류 폭주는 5초에 한 번만 알린다"


def test_start_rejects_invalid_hotkey_with_reason():
    for bad in ("", "q", "ctrl+c", "alt+space", "mouse:left"):
        h = win_hooks.HookThread(bad, on_down=lambda: None)
        assert h.start() is False
        assert h.running is False
        assert "단축키" in h.error, (bad, h.error)


# ── 3. 재등록·상태·파일 로그 ────────────────────────────────────────────────
class FakeHook:
    """win_hooks.HookThread 대역. 생성된 순서와 hotkey 를 기록한다."""

    made: list["FakeHook"] = []
    fail_hotkeys: set[str] = set()
    fail_error = "전역 단축키 훅을 설치하지 못했어요: 키보드 훅 설치 실패(코드 5, 액세스 거부). 관리자 권한 앱·보안 프로그램이 막고 있거나 화면이 잠긴 상태일 수 있어요."

    def __init__(self, hotkey, *, on_down=None, on_up=None, on_user_input=None, on_escape=None,
                 on_error=None, on_exit=None):
        self.hotkey = hotkey
        self.matcher = SimpleNamespace(raw=str(hotkey or "").strip().lower())
        self.on_error = on_error
        self.on_exit = on_exit
        self.error = ""
        self.warning = ""
        self.last_callback_error = ""
        self.down_count = 0
        self.callback_errors = 0
        self.started = False
        self.stopped = False
        self._running = False
        FakeHook.made.append(self)

    @property
    def running(self):
        return self._running

    def start(self, timeout=3.0):
        if self.hotkey in FakeHook.fail_hotkeys:
            self.error = FakeHook.fail_error
            return False
        self.started = True
        self._running = True
        return True

    def stop(self):
        self.stopped = True
        self._running = False
        return True


def test_reload_registers_changed_hotkey_and_surfaces_failure_in_status_and_log(settings, monkeypatch):
    FakeHook.made = []
    FakeHook.fail_hotkeys = set()
    monkeypatch.setattr(win_hooks, "HookThread", FakeHook)
    monkeypatch.setattr(voice.VoiceRuntime, "_warm_local_large", lambda self: None)
    _set(settings, **{"voice.ptt_enabled": True, "voice.mode": "ptt", "voice.hotkey": "shift+q",
                      "voice.stt_backend": "local", "voice.local_model": "small"})

    voice.reset_runtimes()
    rt = voice.runtime_for(settings)
    try:
        st = rt.reload()
        assert [h.hotkey for h in FakeHook.made] == ["shift+q"]
        assert st["hook_running"] is True and st["hook_error"] == ""
        assert st["hook_hotkey"] == "shift+q" and st["hook_warning"] == ""
        log_path = voice.voice_log_path(settings)
        assert log_path.exists()
        assert "hotkey=shift+q 등록 완료" in log_path.read_text(encoding="utf-8")

        # 단축키를 바꾸면 이전 훅을 내리고 새 조합으로 다시 등록한다
        _set(settings, **{"voice.hotkey": "ctrl+space"})
        st = rt.reload()
        assert [h.hotkey for h in FakeHook.made] == ["shift+q", "ctrl+space"]
        assert FakeHook.made[0].stopped is True
        assert st["hook_running"] is True and st["hook_hotkey"] == "ctrl+space"
        assert "hotkey=ctrl+space 등록 완료" in log_path.read_text(encoding="utf-8")

        # 등록 실패: 조용히 죽지 않고 상태(hook_error)와 파일 로그에 남는다
        FakeHook.fail_hotkeys = {"shift+w"}
        _set(settings, **{"voice.hotkey": "shift+w"})
        st = rt.reload()
        assert st["hook_running"] is False
        assert "액세스 거부" in st["hook_error"] and "설치하지 못했어요" in st["hook_error"]
        assert st["hook_hotkey"] == ""
        text = log_path.read_text(encoding="utf-8")
        assert "hotkey=shift+w 등록 실패" in text and "액세스 거부" in text

        # 다시 정상 조합으로 바꾸면 오류가 지워진다
        _set(settings, **{"voice.hotkey": "shift+q"})
        st = rt.reload()
        assert st["hook_running"] is True and st["hook_error"] == "" and st["hook_hotkey"] == "shift+q"
    finally:
        rt.stop()
        voice.reset_runtimes()


def test_hook_callback_error_and_unexpected_exit_are_surfaced(settings, monkeypatch):
    FakeHook.made = []
    FakeHook.fail_hotkeys = set()
    monkeypatch.setattr(win_hooks, "HookThread", FakeHook)
    monkeypatch.setattr(voice.VoiceRuntime, "_warm_local_large", lambda self: None)
    _set(settings, **{"voice.ptt_enabled": True, "voice.mode": "ptt", "voice.hotkey": "shift+q"})
    voice.reset_runtimes()
    rt = voice.runtime_for(settings)
    try:
        rt.reload()
        hook = rt.hook
        hook.on_error("kb_proc: NameError: name 'time' is not defined")
        st = rt.status()
        assert "단축키 처리 오류" in st["hook_error"] and "NameError" in st["hook_error"]
        assert "hotkey 콜백 오류" in voice.voice_log_path(settings).read_text(encoding="utf-8")

        # 훅 스레드가 시작 뒤 예기치 않게 죽으면 running=False, hook_error 가 자동으로 채워진다
        hook.on_exit("전역 단축키 훅이 예기치 않게 멈췄어요. 앱을 다시 시작해 주세요.")
        hook._running = False
        st = rt.status()
        assert st["hook_running"] is False and "예기치 않게 멈췄" in st["hook_error"]
    finally:
        rt.stop()
        voice.reset_runtimes()


def test_put_voice_config_reload_error_is_logged_and_shown(settings, auth, monkeypatch):
    """설정 저장(DB)은 되는데 리스너 재등록이 예외로 실패해도 조용히 넘기지 않고 상태·파일 로그에 남긴다."""
    import dataclasses

    from fastapi.testclient import TestClient

    from broccoli.api.app import create_app

    s2 = dataclasses.replace(settings, voice_enabled=True)  # 실제 앱처럼 설정 변경 시 reload 를 부른다
    rt = voice.runtime_for(s2)
    monkeypatch.setattr(rt, "reload", lambda: (_ for _ in ()).throw(RuntimeError("훅 재등록 폭발")))
    c = TestClient(create_app(s2), base_url="http://127.0.0.1")  # with 없이 → lifespan(오버레이) 안 띄움
    try:
        r = c.put("/api/voice/config", headers=auth, json={"hotkey": "ctrl+space", "enabled": True})
        assert r.status_code == 200, r.text
        st = r.json()["status"]
        assert "적용하지 못했어요" in st["hook_error"] and "훅 재등록 폭발" in st["hook_error"]
        assert st["hook_running"] is False
        text = voice.voice_log_path(s2).read_text(encoding="utf-8")
        assert "설정 적용 오류" in text and "RuntimeError" in text
        # DB 에는 저장돼 있다(다음 reload 에서 다시 적용된다)
        conn = connect(s2.db_path)
        try:
            assert repo.get_setting(conn, "voice.hotkey", "") == "ctrl+space"
        finally:
            conn.close()
    finally:
        voice.reset_runtimes()


def test_voice_status_reads_hook_fields_safely_when_hook_missing(settings, monkeypatch):
    FakeHook.made = []
    FakeHook.fail_hotkeys = set()
    monkeypatch.setattr(win_hooks, "HookThread", FakeHook)
    monkeypatch.setattr(voice.VoiceRuntime, "_warm_local_large", lambda self: None)
    _set(settings, **{"voice.ptt_enabled": True, "voice.mode": "ptt", "voice.hotkey": "shift+q"})
    voice.reset_runtimes()
    rt = voice.runtime_for(settings)
    try:
        rt.reload()
        hook = rt.hook
        # 훅이 running=False 로 바뀌었는데 rt.hook_error 가 비어 있으면 hook.error 로 채운다
        hook.error = "훅 내부 오류"
        hook._running = False
        st = rt.status()
        assert st["hook_error"] == "훅 내부 오류"
        # 상태 필드 계약
        for k in ("hook_running", "hook_error", "hook_warning", "hook_hotkey", "hook_events", "hook_callback_errors"):
            assert k in st
    finally:
        rt.stop()
        voice.reset_runtimes()


# ── 4. 실제 Windows 훅 + OS 입력 주입(옵트인) ─────────────────────────────
LIVE = os.environ.get("BROCCOLI_LIVE_HOOK") == "1"


@pytest.mark.skipif(not (win_hooks.IS_WINDOWS and LIVE), reason="실제 Windows 훅 검증(BROCCOLI_LIVE_HOOK=1)")
def test_live_windows_hook_fires_and_re_registers_with_other_combo():
    def press(mod_vk: int, main_vk: int, hold_s: float = 0.25, mod_first_release: bool = True):
        win_input._send([win_input._key_input(mod_vk)])
        time.sleep(0.05)
        win_input._send([win_input._key_input(main_vk)])
        time.sleep(hold_s)
        if mod_first_release:
            win_input._send([win_input._key_input(mod_vk, up=True)])
            time.sleep(0.02)
            win_input._send([win_input._key_input(main_vk, up=True)])
        else:
            win_input._send([win_input._key_input(main_vk, up=True)])
            time.sleep(0.02)
            win_input._send([win_input._key_input(mod_vk, up=True)])

    for hotkey, mod_vk, main_vk in (("shift+q", 0x10, 0x51), ("shift+w", 0x10, 0x57)):
        ev: list[str] = []
        h = win_hooks.HookThread(hotkey, on_down=lambda: ev.append("down"), on_up=lambda: ev.append("up"),
                                 accept_injected=True)
        ok = h.start()
        assert ok is True and h.error == "", h.error
        try:
            for i in range(1, 4):
                press(mod_vk, main_vk, hold_s=0.15)
                assert _wait(lambda k=i: ev.count("down") >= k and ev.count("up") >= k, timeout=1.5), ev
            assert ev.count("down") == 3 and ev.count("up") == 3, ev
            assert h.down_count == 3 and h.up_count == 3 and h.callback_errors == 0
        finally:
            assert h.stop() is True
            assert h.running is False
