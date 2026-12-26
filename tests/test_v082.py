"""v0.8.2 테스트: 업데이트 10분/ETag·종 배지 · 마이크 · STT 무음/환각 · freefall 정규화/확장 · Win 조합 · Drive 가드 · 말풍선."""

from __future__ import annotations

import io
import json
import struct
import threading
import time
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from broccoli.api import routes_settings
from broccoli.core import drive, freefall, keynames, overlay, presence, runner, stt, updates, voice, win_audio, win_hooks, win_input
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import drive as drive_tools
from broccoli.tools.base import ToolContext, ToolError


def pcm(seconds: float = 0.5, amp: int = 2000) -> bytes:
    n = int(16000 * seconds)
    return struct.pack("<" + "h" * n, *([amp, -amp] * (n // 2)))


class FakeRecorder:
    def __init__(self, data: bytes):
        self.data = data

    def record(self, stop_event, max_seconds: float = 30.0) -> bytes:
        stop_event.wait(0.01)
        return self.data

    def peek_pcm(self):
        return self.data

    def stop(self):
        pass


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, action):
        self.calls.append(action)
        return action.get("result") or "실행했습니다"


# ── 1. 업데이트: 10분 캐시 · ETag · 304 · 반복 루프 ──────────────────────
def test_updates_ttl_is_ten_minutes_and_etag_conditional(settings, monkeypatch):
    assert updates.CACHE_TTL_MINUTES == 10 and updates.CHECK_INTERVAL_S == 600
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "updates.repo", "owner/broccoli")
        seen = []

        def fake(repo_id, etag=""):
            seen.append(etag)
            if len(seen) == 1:
                return {"tag_name": "v9.9.9", "html_url": "u", "name": "n", "published_at": "",
                        "body": "b", "__etag__": 'W/"abc"'}
            return {"__not_modified__": True}

        monkeypatch.setattr(updates, "_fetch_latest", fake)
        st = updates.check(conn, force=True)
        assert st["latest"] == "9.9.9" and seen == [""]
        # 10분 안에는 캐시 재사용(네트워크 없음)
        updates.check(conn)
        assert len(seen) == 1
        # 11분 지나면 If-None-Match(etag)로 조건부 요청 → 304 면 내용 유지, checked_at 갱신
        cache = repo.get_setting(conn, updates.LAST_CHECK_KEY)
        cache["checked_at"] = (datetime.now(repo.KST) - timedelta(minutes=11)).isoformat(timespec="seconds")
        cache["etag"] = cache.get("etag") or 'W/"abc"'
        repo.set_setting(conn, updates.LAST_CHECK_KEY, cache)
        st2 = updates.check(conn)
        assert len(seen) == 2 and seen[1] == 'W/"abc"'
        assert st2["latest"] == "9.9.9" and st2["has_update"] is True and st2["checked_at"]
        cache2 = repo.get_setting(conn, updates.LAST_CHECK_KEY)
        assert cache2["etag"] == 'W/"abc"' and cache2["error"] == ""
    finally:
        conn.close()


def test_fetch_latest_sends_if_none_match_and_handles_304(monkeypatch):
    captured = {}

    class Resp:
        headers = {"ETag": 'W/"v1"'}

        def read(self):
            return b'{"tag_name": "v1.2.3"}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout=0):
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        return Resp()

    monkeypatch.setattr(updates.urllib.request, "urlopen", fake_open)
    payload = updates._fetch_latest("a/b", etag='W/"old"')
    assert captured["headers"].get("if-none-match") == 'W/"old"'
    assert payload["tag_name"] == "v1.2.3" and payload["__etag__"] == 'W/"v1"'

    def fake_304(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 304, "Not Modified", {}, io.BytesIO(b""))

    monkeypatch.setattr(updates.urllib.request, "urlopen", fake_304)
    assert updates._fetch_latest("a/b", etag='W/"old"') == {"__not_modified__": True}


def test_start_check_async_repeats_and_stops(settings, monkeypatch):
    calls = []
    monkeypatch.setattr(updates, "check", lambda conn: calls.append(time.time()))
    ev = threading.Event()
    th = updates.start_check_async(settings, interval=1.0, stop_event=ev)
    deadline = time.time() + 4.0
    while time.time() < deadline and len(calls) < 2:
        time.sleep(0.05)
    ev.set()
    th.join(3)
    assert len(calls) >= 2 and not th.is_alive()


# ── 2) UI 정적 검증: 구분선 · 종 · 마이크 · 모델 복귀 · 테마 · 첫 카드 ──
def test_v082_static_ui_contract():
    root = Path(__file__).resolve().parents[1]
    web = root / "src" / "broccoli" / "web"
    index = (web / "index.html").read_text(encoding="utf-8")
    app = (web / "app.js").read_text(encoding="utf-8")
    chat = (web / "chat.js").read_text(encoding="utf-8")
    css = (web / "style.css").read_text(encoding="utf-8")
    voicejs = (web / "voice.js").read_text(encoding="utf-8")
    bell = (web / "bell.js").read_text(encoding="utf-8")

    # 2) 사이드바 구분선
    assert 'class="side-sep"' in index and ".side-sep" in css
    nav_start = index.index('class="side-nav"')
    assert index.index('class="side-sep"') < nav_start

    # 1) 종 아이콘 + 배지 + 10분 주기
    topbar = index[index.index('class="topbar"'):index.index("</header>")]
    assert 'id="btn-update-bell"' in topbar and 'id="update-bell-dot"' in topbar
    assert "setUpdateBadge" in bell and "update-bell-dot" in bell
    assert "600000" in app and "loadUpdateBadge" in app
    assert "broccoli_update_notified_v1_" in app and "openUpdateModal" in app
    assert "If-None-Match" in (root / "src/broccoli/core/updates.py").read_text(encoding="utf-8")

    # 3) 입력창 마이크 버튼 + 활성 애니메이션 + 모션 축소
    form = index[index.index('id="composer"'):index.index("</form>")]
    assert 'id="btn-mic"' in form and 'id="btn-send"' in form
    assert form.index('id="composer-input"') < form.index('id="btn-mic"') < form.index('id="btn-send"')
    for needle in (".mic-btn", ".mic-btn.is-active", "mic-spin", ".mic-btn.is-highlight", "mic-gloss",
                   "prefers-reduced-motion"):
        assert needle in css, needle
    assert "toggleFromMic" in voicejs and "highlightMic" in voicejs and "openEnableModal" in voicejs

    # 4) 마이크 선택·테스트·명령어 예제
    for needle in ("voice-mic-device", "voice-mic-test-btn", "voice-mic-record-btn", "/api/voice/mic/devices",
                   "/api/voice/mic/level", "/api/voice/mic/record", "조금만 더 크게 말씀해 주세요"):
        assert needle in voicejs, needle
    assert "voice-cmd-open" in voicejs and "/api/voice/commands" in voicejs and "voice-cmd-search" in voicejs

    # 5) 모델 선택·생각 깊이 우측 상단 복귀(설정 고급 dock 에서 제외)
    dock = index[index.index('id="advanced-dock"'):]
    for needle in ('id="composer-model"', 'id="model-picker"', 'id="composer-reasoning"', 'id="btn-reasoning"'):
        assert needle in topbar, needle
        assert needle not in dock, needle
    assert "composer-model" in app and 'name !== "chat"' in app

    # 6) 테마 물방울 전환 (v0.8.4: 빛줄기/스윕 오버레이 제거, 클릭 지점 원형 clip-path, 0.5초 ease-in-out)
    assert "startViewTransition" in app and "clipPath" in app
    assert ".theme-drop" not in css and ".theme-drop" not in app
    assert "box-shadow: inset 0 0 0 3px" not in css and "backdrop-filter" not in css.split("/* v0.8.4: 테마 원형")[1][:600]
    assert "THEME_TRANSITION_MS = 500" in app and "ease-in-out" in app
    assert "theme-fade-layer" in css and "THEME_FALLBACK_FADE_MS = 260" in app
    assert "view-transition-new(root)" in css and "prefers-reduced-motion: reduce" in css
    assert "syncWindowTheme" in app and "getBoundingClientRect" in app
    assert "_themeSwitching" in app

    # 8) 첫 카드 교체 + 마이크 하이라이트
    assert "음성으로 내 PC 조작하기" in chat and 'data-voice-guide="1"' in chat
    assert "영수증으로 지출결의서 만들어 줘" not in chat
    # v0.8.6: 빈 홈에서는 입력창 대신 [새 대화 시작하기], 음성 카드는 설정 안내 + 설정 바로가기
    assert "empty-new-session" in chat and "새 대화 시작하기" in chat
    assert "설정 › 음성 · PTT 열기" in chat and "openVoiceSettings" in chat

    # 12) 음성 설정 설명 문구
    settings_js = (web / "settings.js").read_text(encoding="utf-8")
    assert "모델·생각 깊이" not in settings_js.split("var SETTINGS_CATEGORIES")[1][:1000]


# ── 11) freefall 확장 · normalize 구어체 정규화 · 단독 외마디 가드 ──────
@pytest.mark.parametrize("text,expected", [
    ("크롬 켜", "open_크롬"), ("크롬 켜줘", "open_크롬"), ("크롬 실행해줘", "open_크롬"),
    ("메모장 띄워줘", "open_메모장"), ("유튜브 틀어줘", "open_유튜브"), ("네이버 열어봐", "open_네이버"),
    ("사진 폴더 열어줘", "open_사진 폴더"), ("동영상 폴더 열어", "open_동영상 폴더"),
    ("음악 폴더 열어줘", "open_음악 폴더"), ("카톡 켜줘", "open_카톡"), ("카카오톡 실행해", "open_카톡"),
    ("vs코드 열어", "open_vs코드"), ("PPT 열어", "open_파워포인트"), ("한컴 실행", "open_한글"),
    ("터미널 열어", "open_터미널"), ("cmd 열어", "open_터미널"),
    ("유튜브 열어", "open_유튜브"), ("깃허브 열어줘", "open_깃허브"), ("지메일 열어", "open_지메일"),
    ("넷플릭스 틀어줘", "open_넷플릭스"), ("브라우저 열어", "open_브라우저"), ("인터넷 켜줘", "open_브라우저"),
    ("좀 내려", "scroll_down"), ("쭉 내려", "scroll_down"), ("좀 올려", "scroll_up"), ("쭉 올려", "scroll_up"),
])
def test_freefall_v082_commands(text, expected):
    out = freefall.parse(text)
    assert out is not None and out["id"] == expected, (text, out)


def test_freefall_normalize_colloquial_and_guard_single_words():
    assert freefall.normalize("  아래로   내려줘!! ") == "아래로 내려"
    assert freefall.normalize("좀 빨리 복사해 주세요.") == "복사"
    assert freefall.normalize("잠깐 살짝 한 번 더!") == "한 번 더"
    assert freefall.normalize("바로 한페이지 열어봐") == "한페이지 열어"
    # 스크롤 강도 키워드 보존
    assert "조금" in freefall.normalize("조금 내려줘") and freefall.parse("조금 내려줘")["args"]["amount"] == 1
    assert "많이" in freefall.normalize("많이 내려줘") and freefall.parse("많이 내려줘")["args"]["amount"] == 5
    assert freefall.parse("한 번 더")["id"] == "repeat"
    assert freefall.parse("다시 해줘")["id"] == "repeat"
    # 외마디 단독 오인식 위험은 실행하지 않는다(AI 로 넘김)
    for word in ("켜", "해", "닫아", "닫아줘", "열어"):
        out = freefall.dispatch(word)
        assert out["route"] == "ai", word
    # 창 닫기는 여전히 위험 확인 대상
    out = freefall.dispatch("창 닫아줘")
    assert out["route"] == "local" and out["confirm"] is True and out["action"]["id"] == "win_close"


def test_freefall_command_catalog_api(client, auth):
    data = freefall.command_catalog()
    assert data["total"] >= 80
    names = [c["name"] for c in data["categories"]]
    for need in ("스크롤", "탭·브라우저", "앱·폴더·사이트 열기", "소리·미디어", "화면·시스템"):
        assert need in names
    for cat in data["categories"]:
        for cmd in cat["commands"]:
            assert cmd["label"]
            for ex in cmd["examples"]:
                assert freefall.parse(ex) is not None, (cat["name"], cmd["id"], ex)
    r = client.get("/api/voice/commands", headers=auth)
    assert r.status_code == 200 and r.json()["total"] == data["total"]


def test_keynames_hangul_keycodes():
    assert keynames.vk_for("hanja") == 0x15 and keynames.vk_for("hangul") == 0x15
    assert keynames.vk_for("r") == 0x52


def test_win_input_sends_modifiers_sequentially(monkeypatch):
    calls = []

    def fake_send(items):
        calls.append([(int(getattr(x.u.ki, "wVk", 0)), int(x.u.ki.dwFlags)) for x in items])
        return len(items)

    monkeypatch.setattr(win_input, "_send", fake_send)
    monkeypatch.setattr(win_input.time, "sleep", lambda *_a: None)
    win_input.send_keys(["win", "r"])
    flat = [c[0] for c in calls]
    assert flat == [(0x5B, 0), (0x52, 0), (0x52, 2), (0x5B, 2)]
    assert all(len(c) == 1 for c in calls)  # 한 번의 SendInput 에 몰아넣지 않는다


# ── 11) Drive: Win+R 허용/Win+L 차단 · takeover 차단 · 스크린샷 중복 ────
class FakeBackend:
    def __init__(self):
        self.keys = []
        self.calls = []

    def send_keys(self, tokens, repeat=1):
        self.keys.append((list(tokens), repeat))
        return 1

    def mouse_move(self, x, y):
        self.calls.append(("move", x, y))

    def mouse_click(self, *a, **k):
        self.calls.append(("click", a, k))

    def mouse_wheel(self, n):
        self.calls.append(("wheel", n))

    def type_text(self, s):
        self.calls.append(("type", s))

    def screen_rect(self):
        return (0, 0, 800, 600)


def test_drive_keys_win_combos_blocked_and_dedupe():
    clock = {"t": 10.0}
    backend = FakeBackend()
    cap = {"n": 0}

    def capture(target):
        cap["n"] += 1
        img = Image.new("RGB", (64, 36), (10, 10, 10))
        if cap["n"] >= 3:
            img = Image.new("RGB", (64, 36), (200, 200, 200))
        return img

    ctl = drive.DriveController(backend=backend, capture=capture, now_fn=lambda: clock["t"])
    ctl.start_drive_run()
    ctl.take_screenshot("screen")
    # v0.8.6 보안 H-1: Drive 는 모든 Win 조합(win+r 실행 창 포함)을 누를 수 없다.
    with pytest.raises(drive.DriveGuardError):
        ctl.press_keys("win+r")
    with pytest.raises(drive.DriveGuardError):
        ctl.press_keys("win+l")
    assert not backend.keys
    ctl.take_screenshot("screen")  # 실패한 키 입력은 캡처를 소모하지 않지만, 테스트 화면이 바뀐 뒤라 다시 캡처
    assert ctl.press_keys("ctrl+l") == "눌렀습니다"
    assert backend.keys[-1][0] == ["ctrl", "l"]
    # 조작 없는 같은 화면 재캡처 → unchanged(새 캡처 없음)
    ctl2 = drive.DriveController(backend=FakeBackend(), capture=lambda t: Image.new("RGB", (64, 36), (5, 5, 5)),
                                 now_fn=lambda: clock["t"])
    ctl2.start_drive_run()
    first = ctl2.take_screenshot("screen")
    second = ctl2.take_screenshot("screen")
    assert not first.get("unchanged") and second.get("unchanged") is True
    # 화면이 바뀌면 새로 캡처한다
    tone = {"v": 10}
    ctl3 = drive.DriveController(backend=FakeBackend(),
                                 capture=lambda t: Image.new("RGB", (64, 36), (tone["v"],) * 3),
                                 now_fn=lambda: clock["t"])
    ctl3.start_drive_run()
    ctl3.take_screenshot("screen")
    clock["t"] = 10.1
    tone["v"] = 220
    changed = ctl3.take_screenshot("screen")
    assert not changed.get("unchanged")


def test_drive_screenshot_tool_skips_duplicate_image(monkeypatch, tmp_path):
    backend = FakeBackend()
    ctl = drive.DriveController(backend=backend, capture=lambda t: Image.new("RGB", (64, 36), (20, 20, 20)),
                                now_fn=lambda: 10.0)
    ctl.start_drive_run()
    monkeypatch.setattr(drive, "controller_for", lambda settings: ctl)
    ctx = ToolContext(settings=SimpleNamespace(data_dir=str(tmp_path)), conn=None)
    out1 = drive_tools._drive_screenshot({"max_width": 480}, ctx)
    assert out1["kind"] == "image" and out1.get("att_id") is None
    out2 = drive_tools._drive_screenshot({"max_width": 480}, ctx)
    assert out2.get("unchanged") is True and "image_path" not in out2 and "kind" not in out2


def test_drive_tools_exclude_takeover_in_drive_mode():
    names = [t.name for t in runner.available_tools({"browser_enabled": True, "drive_mode": True})]
    assert "browser_takeover" not in names and "browser_login_request" not in names
    assert sum(1 for n in names if n.startswith("drive_")) == 7
    plain = [t.name for t in runner.available_tools({"browser_enabled": True, "drive_mode": False})]
    assert "browser_takeover" in plain and not any(n.startswith("drive_") for n in plain)
    assert "browser_takeover" in runner.DRIVE_MODE_NOTE and "win+r" not in runner.DRIVE_MODE_NOTE
    assert "drive_verify" in runner.DRIVE_MODE_NOTE and "drive_find" in runner.DRIVE_MODE_NOTE


def test_mouse_move_does_not_pause_but_click_wheel_key_does():
    assert win_hooks.mouse_msg_is_user_input(0x0200) is False  # WM_MOUSEMOVE
    for msg in (0x0201, 0x0202, 0x0204, 0x0207, 0x020B):  # 클릭(좌/우/중/측면)
        assert win_hooks.mouse_msg_is_user_input(msg) is True
    assert win_hooks.mouse_msg_is_user_input(0x020A) is False  # 휠은 일시정지 대상이 아니다
    ctl = drive.DriveController(backend=FakeBackend())
    ctl.start_drive_run()
    assert ctl.note_user_input() is True and ctl.paused is True


# ── 9) STT 무음/환각 · VAD 모델 고정 ──────────────────────────────────
def test_stt_vad_assets_and_hallucination_filter(monkeypatch):
    assert stt.VAD_MODEL_NAME == "ggml-silero-v6.2.0.bin"
    assert stt.VAD_MODEL_URL == "https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v6.2.0.bin"
    assert stt.VAD_MODEL_SHA256 == "2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987"
    assert stt.VAD_MODEL_SIZE == 885_098
    for bad in ("MBC 뉴스", "KBS 뉴스입니다", "시청해 주셔서 감사합니다", "구독과 좋아요",
                "자막 제공", "다음 영상에서 뵙겠습니다"):
        assert stt.drop_hallucination(bad) == "", bad
    assert stt.drop_hallucination("아래로 내려") == "아래로 내려"


def test_local_whisper_uses_no_speech_and_vad_args(settings, monkeypatch):
    captured = {}

    class Proc:
        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=0):
            return 0

        def kill(self):
            pass

    def fake_popen(args):
        captured["args"] = list(args)
        return Proc()

    monkeypatch.setattr(stt, "whisper_installed", lambda s: True)
    monkeypatch.setattr(stt, "vad_model_ready", lambda s: True)
    monkeypatch.setattr(stt, "LOCAL_START_TIMEOUT_S", 0.02)
    monkeypatch.setattr(stt.socket, "create_connection",
                        lambda *a, **k: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(stt.time, "sleep", lambda *a: None)
    srv = stt.LocalWhisperServer(settings, popen=fake_popen, port_picker=lambda: 19998)
    with pytest.raises(stt.SttError):
        srv.start()
    args = captured["args"]
    assert "--no-speech-thold" in args and "0.6" in args and "--suppress-nst" in args
    assert "--vad" in args and "-vm" in args

    # 전사 요청에도 no_speech_thold·vad 필드가 실리고, no_speech_prob 가 높으면 빈 문자열
    sent = {}
    def fake_request(port, path, body, ctype):
        sent["body"] = body
        return 200, json.dumps({"text": "MBC 뉴스"})
    srv2 = stt.LocalWhisperServer(settings, popen=fake_popen, request=fake_request, port_picker=lambda: 19997)
    srv2.proc = Proc()
    srv2.port = 19997
    assert srv2.transcribe(b"RIFF....WAVE") == ""  # 환각 문구 폐기
    assert b"no_speech_thold" in sent["body"] and b"vad" in sent["body"]
    assert stt._no_speech_prob_too_high({"no_speech_prob": 0.85, "text": "아무 말"}) is True
    assert stt._no_speech_prob_too_high({"no_speech_prob": 0.1, "text": "아래로 내려"}) is False
    assert stt._no_speech_prob_too_high({"segments": [{"no_speech_prob": 0.9}, {"no_speech_prob": 0.7}]}) is True


def test_voice_skips_stt_on_quiet_and_short_and_filters_hallucination(settings):
    shown = []
    calls = {"n": 0}

    def transcribe(wav):
        calls["n"] += 1
        return "MBC 뉴스"

    engine = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.5, amp=0)),
                               transcribe_fn=transcribe, overlay_show=lambda t: shown.append(t))
    engine.start_recording()
    res = engine.finish_recording()
    assert res["ok"] is False and res["error"] == "too_quiet" and calls["n"] == 0
    assert any("소리가 작아요" in s and "조금만 더 크게" in s for s in shown)

    engine2 = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.1)),
                                transcribe_fn=transcribe, overlay_show=lambda t: shown.append(t))
    engine2.start_recording()
    assert engine2.finish_recording()["error"] == "too_short" and calls["n"] == 0

    # 환각 문구는 전사했어도 폐기되어 AI/명령으로 넘어가지 않는다
    shown2 = []
    engine3 = voice.VoiceEngine(settings, recorder_factory=lambda: FakeRecorder(pcm(0.5)),
                                transcribe_fn=transcribe, overlay_show=lambda t: shown2.append(t),
                                ai_starter=lambda t: "should_not_start")
    engine3.start_recording()
    res3 = engine3.finish_recording()
    assert res3["ok"] is False and res3.get("error_kind") == "empty" and calls["n"] == 1
    assert "인식이 안 됐어요" in res3["error"]


def test_voice_uses_current_open_chat_session(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        cur = repo.create_session(conn, "현재 대화")
        old_voice = repo.create_session(conn, voice.VOICE_SESSION_TITLE)
        presence.update(focused=True, view="chat", session_id=cur["id"], now=time.time())
        called = []
        monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: called.append(rid))
        rid = voice.start_ai_drive(settings, "메모장 켜줘")
        run = repo.get_run(conn, rid)
        assert run["session_id"] == cur["id"]
        st = voice.voice_status(settings)
        assert st["active_drive"] == {"run_id": rid, "session_id": cur["id"]}
        monkeypatch.setattr(runner, "request_cancel", lambda rid: True)
        voice.cancel_active_drive(settings)
        assert voice.voice_status(settings)["active_drive"] is None
        # 열린 대화가 없고 현재 대화가 없으면 기존 '음성 명령' 세션을 재사용
        presence.reset()
        rid2 = voice.start_ai_drive(settings, "복사해")
        assert repo.get_run(conn, rid2)["session_id"] == old_voice["id"]
    finally:
        conn.close()


# ── 4) 마이크 장치/테스트 API ─────────────────────────────────────────
def test_win_audio_device_list_and_resolve(monkeypatch):
    monkeypatch.setattr(win_audio, "_enumerate_wavein_devices", lambda: [{"index": 0, "name": "내장 마이크"}, {"index": 1, "name": "USB 마이크"}])
    assert win_audio.list_input_devices()[1]["name"] == "USB 마이크"
    assert win_audio.resolve_device_id("") == win_audio.WAVE_MAPPER
    assert win_audio.resolve_device_id("1") == 1
    assert win_audio.resolve_device_id("bad") == win_audio.WAVE_MAPPER


def test_voice_mic_api_and_input_device_setting(client, auth, settings, monkeypatch):
    monkeypatch.setattr(win_audio, "_enumerate_wavein_devices", lambda: [{"index": 0, "name": "내장 마이크"}])
    monkeypatch.setattr(win_audio, "WinRecorder", lambda device_id=None: FakeRecorder(pcm(0.3, amp=4000)))
    r = client.get("/api/voice/mic/devices", headers=auth)
    assert r.status_code == 200 and r.json()["devices"][0]["name"] == "내장 마이크"
    r2 = client.post("/api/voice/mic/level", json={"ms": 200}, headers=auth)
    assert r2.status_code == 200 and r2.json()["ok"] is True and r2.json()["too_quiet"] is False
    r3 = client.post("/api/voice/mic/record", json={"seconds": 1}, headers=auth)
    body = r3.json()
    assert r3.status_code == 200 and body["ok"] is True and body["wav_base64"]
    import base64
    assert base64.b64decode(body["wav_base64"])[:4] == b"RIFF"
    r4 = client.put("/api/voice/config", json={"input_device": "0"}, headers=auth)
    assert r4.status_code == 200
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["voice.input_device"] == "0"
    assert client.put("/api/voice/config", json={"input_device": "abc"}, headers=auth).status_code == 422


# ── 12) 말풍선 타임라인 + 레이아웃 ─────────────────────────────────────
def test_overlay_two_bubble_timeline_and_typewriter():
    st = overlay.OverlayState()
    st.show_listening("듣는 중…", now=100.0)
    assert st.snapshot(100.0)["user"]["visible"] is True
    st.update_listening("아래로 내려", now=101.0)
    snap1 = st.snapshot(101.02)
    assert snap1["user"]["text"] == "아래로 내려"
    # 새로 늘어난 글자는 타자기처럼 조금씩 늘어난다
    assert snap1["user"]["revealed"] < len("아래로 내려")
    snap2 = st.snapshot(102.0)
    assert snap2["user"]["revealed"] == len("아래로 내려")
    # 브로콜리 답변이 나오면 사용자 말풍선은 사라진다
    st.show_assistant("스크롤 내렸습니다", kind="quick", now=103.0)
    st.tick(103.0)  # 타이머 첫 기준선
    assert st.tick(103.05) is True  # 타자기 변화 감지(타이머 갱신)
    assert st.tick(103.05) is False
    assert st.snapshot(103.01)["user"]["visible"] is False
    snap3 = st.snapshot(103.0 + 1.0)
    assert snap3["assistant"]["revealed"] == len("스크롤 내렸습니다")
    # 타자기 완료 뒤 TTL(2.0~2.5초) 후 사라진다
    ttl = st.assistant_ttl
    assert 2.0 <= ttl <= 2.5
    reveal = len("스크롤 내렸습니다") * overlay.CHAR_REVEAL_S
    end = 103.0 + reveal + ttl
    assert st.snapshot(end + 0.1)["assistant"]["visible"] is True  # 페이드 중
    assert st.snapshot(end + overlay.FADE_S + 0.05)["assistant"]["visible"] is False
    # 긴 AI 답변은 4~7초 유지
    st.show_assistant("가" * 120, kind="ai", now=200.0)
    assert 4.0 <= st.assistant_ttl <= 7.0
    st.set_hint("멈추려면 Esc 두 번")
    assert st.snapshot(201.0)["hint"] == "멈추려면 Esc 두 번"


def test_overlay_render_image_and_top_margin():
    assert overlay.TOP_MARGIN == 46 and "Esc" in overlay.ESC_HINT
    snap = {"visible": True, "badge": True, "badge_text": "화면 보는 중", "hint": "멈추려면 Esc 두 번",
            "user": {"visible": True, "text": "듣는 중…", "revealed": 5},
            "assistant": {"visible": True, "text": "실행했습니다", "revealed": 6, "alpha": 1.0}}
    img = overlay._render_bubble_image(snap, scale=0.5)
    assert img.mode == "RGBA" and img.size[0] > 10 and img.size[1] > 10
    # 둥근 모서리(바깥 모서리는 투명)
    assert img.getpixel((0, 0))[3] == 0
    # 안쪽 픽셀은 불투명/반투명
    alphas = [px[3] for px in img.getdata()]
    assert max(alphas) > 200 and any(0 < a < 255 for a in alphas)
    # 레이어드 창용 premultiplied BGRA 변환
    raw = overlay._to_premultiplied_bgra(img)
    assert len(raw) == img.size[0] * img.size[1] * 4


def test_settings_snapshot_has_input_device(client, auth):
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["voice.input_device"] == ""
    assert "voice.input_device" in routes_settings.USER_SETTING_KEYS


def test_skill_today_uses_kst(monkeypatch):
    """CI(UTC)가 자정을 넘겨도 스킬 날짜는 한국 날짜(KST) 기준으로 일관된다."""
    from datetime import datetime as _dt
    from broccoli.core import skills as skills_mod
    fixed = _dt(2026, 12, 24, 19, 7, tzinfo=__import__("datetime").timezone.utc)
    class FixedDateTime(_dt):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed
    monkeypatch.setattr(skills_mod, "datetime", FixedDateTime)
    assert skills_mod._today() == "2026-12-25"
