"""v0.8.1 PTT · 전역 단축키 · STT(OpenAI/로컬 whisper.cpp) · 음성 API 테스트."""

from __future__ import annotations

import hashlib
import http.server
import io
import json
import socket
import struct
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from broccoli.core import drive, freefall, overlay, stt, voice, win_audio, win_hooks
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import registry
from broccoli.secrets.vault import Vault


def make_pcm(seconds: float = 0.5, amp: int = 2000) -> bytes:
    n = int(16000 * seconds)
    return struct.pack("<" + "h" * n, *([amp, -amp] * (n // 2)))


class FakeRecorder:
    def __init__(self, pcm: bytes, error: Exception | None = None, delay: float = 0.03, peek: bool = False):
        self.pcm = pcm
        self.error = error
        self.delay = delay
        self.stopped = False
        self._peek = peek
        self._partial = pcm

    def record(self, stop_event, max_seconds: float = 30.0) -> bytes:
        if self._peek:
            end = time.time() + 0.2
            while time.time() < end and not stop_event.is_set():
                time.sleep(0.01)
        else:
            stop_event.wait(self.delay)
        if self.error is not None:
            raise self.error
        return self.pcm

    def peek_pcm(self):
        return self._partial

    def stop(self):
        self.stopped = True


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, action):
        self.calls.append(action)
        return action.get("result") or "실행했습니다"


def make_engine(settings, *, text="아래로 내려", pcm=None, executor=None, shown=None, holds=None,
                foreground=None, ai_starter=None, auto_timers=False, peek=False, error=None):
    shown = shown if shown is not None else []
    holds = holds if holds is not None else []
    ex = executor or FakeExecutor()
    rec_holder = {}

    def factory():
        rec = FakeRecorder(pcm if pcm is not None else make_pcm(), error=error, peek=peek)
        rec_holder["rec"] = rec
        return rec

    engine = voice.VoiceEngine(
        settings,
        recorder_factory=factory,
        transcribe_fn=lambda wav: text,
        input_kind_fn=(lambda: foreground or "other"),
        foreground_fn=(lambda: foreground or "other"),
        overlay_show=lambda t: shown.append(t),
        overlay_hold=lambda t: holds.append(t),
        overlay_hide=lambda: holds.append("<hide>"),
        executor=ex,
        ai_starter=ai_starter or (lambda t: "run_fake"),
        auto_timers=auto_timers,
    )
    return engine, ex, shown, holds, rec_holder


# ── 단축키 규칙 ────────────────────────────────────────────────
@pytest.mark.parametrize("raw,expected", [
    ("ctrl+shift+space", "ctrl+shift+space"),
    ("Ctrl + Shift + K", "ctrl+shift+k"),
    ("shift+f9", "shift+f9"),
    ("컨트롤 시프트 에스", "ctrl+shift+s"),
    ("mouse:x1", "mouse:x1"),
    ("mouse:x2", "mouse:x2"),
    ("mouse:middle", "mouse:middle"),
])
def test_hotkey_valid_combinations(raw, expected):
    res = win_hooks.validate_hotkey(raw)
    if raw == "컨트롤 시프트 에스":
        # Ctrl+Shift+S 는 Windows 충돌 목록(다른 이름으로 저장)에 있다
        assert res["ok"] is False and "Windows" in res["message"]
        return
    assert res["ok"] is True, res
    assert res["hotkey"] == expected
    assert res["display"]


@pytest.mark.parametrize("raw", [
    "ctrl+c", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+y", "ctrl+s", "ctrl+a", "ctrl+f", "ctrl+p",
    "ctrl+n", "ctrl+o", "ctrl+t", "ctrl+w", "ctrl+l", "ctrl+r",
    "ctrl+shift+esc", "shift+delete", "a", "f5", "alt+x", "ctrl+alt+x", "win+x",
    "mouse:left", "mouse:right", "", "ctrl", "ctrl+shift", "ctrl+x+y",
])
def test_hotkey_blocked_combinations(raw):
    res = win_hooks.validate_hotkey(raw)
    assert res["ok"] is False, (raw, res)
    assert res["message"]


def test_hotkey_matcher_key_and_mouse():
    m = win_hooks.HotkeyMatcher("ctrl+shift+space")
    assert m.valid and m.vk == 0x20
    assert m.matches_key(0x20, {"ctrl", "shift"}) is True
    assert m.matches_key(0x20, {"ctrl"}) is False
    assert m.matches_key(0x20, {"ctrl", "shift", "alt"}) is False
    assert m.matches_key(0x41, {"ctrl", "shift"}) is False
    mm = win_hooks.HotkeyMatcher("mouse:x1")
    assert mm.valid and mm.matches_mouse("x1") is True and mm.matches_mouse("x2") is False
    bad = win_hooks.HotkeyMatcher("ctrl+c")
    assert bad.valid is False and bad.matches_key(0x43, {"ctrl"}) is False


# ── 금고 스캔 ──────────────────────────────────────────────────
def test_scan_stt_key_absent_and_present(settings):
    info = stt.scan_stt(settings)
    assert info["openai_key"] is False and info["local_installed"] is False
    assert info["options"] == ["openai_input", "local_install"]
    assert info["highlight"] == ""

    raw_key = "sk-test-secret-key-9876"
    Vault(Path(settings.data_dir) / "vault.dat").set(registry.key_ref("openai"), raw_key)
    info2 = stt.scan_stt(settings)
    assert info2["openai_key"] is True and info2["openai_last4"] == "9876"
    assert info2["highlight"] == "openai" and info2["recommended"] == "openai"
    assert "openai_existing" in info2["options"] and "local_install" in info2["options"]
    assert raw_key not in json.dumps(info2, ensure_ascii=False)


def fake_whisper_installed(settings, monkeypatch):
    base = stt.whisper_dir(settings)
    stt.whisper_bin_dir(settings).mkdir(parents=True, exist_ok=True)
    stt.whisper_model_dir(settings).mkdir(parents=True, exist_ok=True)
    stt.whisper_server_exe(settings).write_bytes(b"exe")
    stt.whisper_model_path(settings).write_bytes(b"m")
    monkeypatch.setattr(stt, "MODEL_SHA256", "model-hash")
    monkeypatch.setattr(stt, "WHISPER_ZIP_SHA256", "zip-hash")
    monkeypatch.setattr(stt, "MODEL_SIZE", 1)
    stt.whisper_manifest_path(settings).write_text(json.dumps({
        "model_sha256": "model-hash", "zip_sha256": "zip-hash", "model_size": 1, "model": "x"}), encoding="utf-8")
    return base


def test_scan_stt_both_available(settings, monkeypatch):
    fake_whisper_installed(settings, monkeypatch)
    assert stt.whisper_installed(settings) is True
    Vault(Path(settings.data_dir) / "vault.dat").set(registry.key_ref("openai"), "test-key-12345678")
    info = stt.scan_stt(settings)
    assert info["openai_key"] and info["local_installed"]
    assert info["highlight"] == "both" and info["recommended"] == "both"
    assert info["options"] == ["openai_existing", "local"]


# ── OpenAI STT ────────────────────────────────────────────────
def test_openai_stt_retries_whisper1_and_hides_key():
    calls = []

    def post(url, headers, body, ctype):
        calls.append({"url": url, "headers": headers, "body": body, "ctype": ctype})
        if len(calls) == 1:
            return 400, '{"error": {"message": "model not found"}}'
        return 200, '{"text": " 아래로 내려 "}'

    out = stt.transcribe_openai(win_audio.pcm_to_wav(make_pcm()), "sk-secret-key-0001", post_json=post)
    assert out == "아래로 내려"
    assert len(calls) == 2
    assert calls[0]["url"].endswith("/audio/transcriptions")
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-secret-key-0001"
    assert b"gpt-4o-mini-transcribe" in calls[0]["body"]
    assert b"whisper-1" in calls[1]["body"]
    assert b"language" in calls[0]["body"] and b"ko" in calls[0]["body"]


@pytest.mark.parametrize("status,needle", [(401, "키"), (429, "잦"), (302, "다른 곳"), (500, "다시")])
def test_openai_stt_errors_never_leak_key(status, needle):
    secret = "sk-never-leak-this-key"

    def post(url, headers, body, ctype):
        return status, "error"

    with pytest.raises(stt.SttError) as e:
        stt.transcribe_openai(win_audio.pcm_to_wav(make_pcm()), secret, post_json=post)
    assert needle in e.value.message
    assert secret not in e.value.message


def test_openai_stt_real_httpx_to_loopback_fake_server():
    received = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            received["path"] = self.path
            received["auth"] = self.headers.get("Authorization")
            received["ctype"] = self.headers.get("Content-Type")
            received["body"] = self.rfile.read(n)
            body = json.dumps({"text": "위로 올려"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        out = stt.transcribe_openai(win_audio.pcm_to_wav(make_pcm()), "sk-real-hdr-1111", base_url=f"http://127.0.0.1:{port}/v1")
    finally:
        server.shutdown()
        server.server_close()
    assert out == "위로 올려"
    assert received["path"] == "/v1/audio/transcriptions"
    assert received["auth"] == "Bearer sk-real-hdr-1111"
    assert "multipart/form-data" in (received["ctype"] or "")
    assert b"audio.wav" in received["body"] and b"RIFF" in received["body"]


# ── 로컬 whisper.cpp 루프백 ─────────────────────────────────────
def test_loopback_request_only_local_and_rejects_redirect():
    responses = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            responses.append(self.path)
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "http://192.0.2.1/evil")
                self.end_headers()
                return
            body = json.dumps({"text": "안녕하세요"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, body = stt.loopback_request(port, "/inference", b"x", "multipart/form-data; boundary=b")
        assert status == 200 and "안녕하세요" in json.loads(body)["text"]
        with pytest.raises(stt.SttError) as e:
            stt.loopback_request(port, "/redirect", b"x", "multipart/form-data; boundary=b")
        assert "거부" in e.value.message
        assert responses.count("/redirect") == 1  # 리다이렉트를 따라가지 않는다
    finally:
        server.shutdown()
        server.server_close()
    for bad_port in (0, 70000, "abc"):
        with pytest.raises(stt.SttError):
            stt.loopback_request(bad_port, "/inference", b"x", "text/plain")
    with pytest.raises(stt.SttError):
        stt.loopback_request(port, "inference", b"x", "text/plain")
    assert stt.is_loopback_host("127.0.0.1") and not stt.is_loopback_host("192.168.0.5")


def test_local_whisper_server_start_transcribe_stop(settings, monkeypatch):
    fake_whisper_installed(settings, monkeypatch)
    srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv_sock.bind(("127.0.0.1", 0))
    srv_sock.listen(1)
    port = srv_sock.getsockname()[1]

    class FakeProc:
        def __init__(self, args):
            self.args = args
            self.terminated = False
            self.killed = False

        def poll(self):
            return 0 if self.terminated else None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            return 0

        def kill(self):
            self.killed = True

    procs = []

    def popen(args):
        p = FakeProc(args)
        procs.append(p)
        return p

    seen = {}

    def request(port_, path, body, ctype):
        seen.update({"port": port_, "path": path, "ctype": ctype})
        return 200, '{"text": "인식된 문장"}'

    srv = stt.LocalWhisperServer(settings, popen=popen, request=request, port_picker=lambda: port)
    out = srv.transcribe(make_pcm())
    assert out == "인식된 문장"
    assert seen["port"] == port and seen["path"] == "/inference"
    assert procs[0].args[0].endswith("whisper-server.exe")
    assert "--host" in procs[0].args and "127.0.0.1" in procs[0].args
    assert "-m" in procs[0].args
    srv.stop()
    assert procs[0].terminated is True
    srv_sock.close()


def test_local_whisper_server_not_installed_raises(settings):
    srv = stt.LocalWhisperServer(settings, popen=lambda a: None, request=lambda *a: (200, "{}"))
    with pytest.raises(stt.SttError) as e:
        srv.start()
    assert "설치" in e.value.message


# ── 설치(다운로드·해시 검증) ───────────────────────────────────
def test_whisper_install_verifies_hash_and_extracts(settings, monkeypatch):
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("Release/whisper-server.exe", b"server-exe")
        zf.writestr("Release/whisper-cli.exe", b"cli-exe")
        zf.writestr("Release/ggml.dll", b"dll")
        zf.writestr("Other/readme.txt", b"skip")
    zip_bytes = zbuf.getvalue()
    model_bytes = b"MODEL-BYTES"
    monkeypatch.setattr(stt, "WHISPER_ZIP_SHA256", hashlib.sha256(zip_bytes).hexdigest())
    monkeypatch.setattr(stt, "WHISPER_ZIP_SIZE", len(zip_bytes))
    monkeypatch.setattr(stt, "MODEL_SHA256", hashlib.sha256(model_bytes).hexdigest())
    monkeypatch.setattr(stt, "MODEL_SIZE", len(model_bytes))
    vad_bytes = b"VAD-BYTES"
    monkeypatch.setattr(stt, "VAD_MODEL_SHA256", hashlib.sha256(vad_bytes).hexdigest())
    monkeypatch.setattr(stt, "VAD_MODEL_SIZE", len(vad_bytes))
    seen_urls = []

    def fetch(url, dest, known_size, progress_cb):
        seen_urls.append(url)
        if url == stt.WHISPER_ZIP_URL:
            dest.write_bytes(zip_bytes)
        elif url == stt.VAD_MODEL_URL:
            dest.write_bytes(vad_bytes)
        else:
            dest.write_bytes(model_bytes)
        progress_cb(100.0)

    monkeypatch.setattr(stt, "_fetch_to_file", fetch)
    state = stt.start_install(settings, background=False)
    assert state["status"] == "done", state
    assert stt.whisper_installed(settings) is True
    assert (stt.whisper_bin_dir(settings) / "whisper-server.exe").read_bytes() == b"server-exe"
    assert (stt.whisper_bin_dir(settings) / "ggml.dll").read_bytes() == b"dll"
    assert not (stt.whisper_bin_dir(settings) / "readme.txt").exists()
    assert stt.whisper_model_path(settings).read_bytes() == model_bytes
    assert seen_urls == [stt.WHISPER_ZIP_URL, stt.MODEL_URL, stt.VAD_MODEL_URL]
    assert stt.whisper_vad_model_path(settings).read_bytes() == vad_bytes
    assert stt.install_status(settings)["status"] == "done"


def test_whisper_install_hash_mismatch_stops(settings, monkeypatch):
    monkeypatch.setattr(stt, "WHISPER_ZIP_SHA256", "0" * 64)
    monkeypatch.setattr(stt, "WHISPER_ZIP_SIZE", 10)
    monkeypatch.setattr(stt, "MODEL_SHA256", "1" * 64)
    monkeypatch.setattr(stt, "MODEL_SIZE", 10)

    def fetch(url, dest, known_size, progress_cb):
        dest.write_bytes(b"wrong")

    monkeypatch.setattr(stt, "_fetch_to_file", fetch)
    state = stt.start_install(settings, background=False)
    assert state["status"] == "error" and "예상과 달라" in state["message"]
    assert stt.whisper_installed(settings) is False
    assert not stt.whisper_server_exe(settings).exists()


def test_default_fetch_rejects_unknown_host(tmp_path):
    with pytest.raises(stt.SttError):
        stt._default_fetch("http://evil.example/x.zip", tmp_path / "x.zip", 10, lambda p: None)
    with pytest.raises(stt.SttError):
        stt._default_fetch("https://evil.example/x.zip", tmp_path / "x.zip", 10, lambda p: None)


# ── PTT 상태 기계 ─────────────────────────────────────────────
def test_ptt_records_transcribes_and_executes_local(settings):
    engine, ex, shown, holds, _ = make_engine(settings, text="아래로 내려")
    assert engine.start_recording() is True
    res = engine.finish_recording()
    assert res["ok"] and res["route"] == "local" and res["result"] == "스크롤 내렸습니다"
    assert ex.calls and ex.calls[0]["id"] == "scroll_down"
    assert any("듣는 중" in h for h in holds)
    assert "스크롤 내렸습니다" in shown  # v0.8.3: 인식문 대신 스피너 뒤 결과가 표시된다


def test_ptt_guard_sends_to_ai_when_not_browser(settings):
    engine, ex, shown, _h, _ = make_engine(settings, text="찾기", foreground="other")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["route"] == "ai" and res["reason"] == "guard" and res["started"] is True
    assert res["run_id"] == "run_fake"
    assert ex.calls == []


def test_ptt_browser_foreground_runs_locally(settings):
    engine, ex, _s, _h, _ = make_engine(settings, text="찾기", foreground="browser")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["route"] == "local" and ex.calls[0]["args"]["tokens"] == ["ctrl", "f"]


def test_ptt_composite_goes_to_ai(settings):
    engine, ex, _s, _h, _ = make_engine(settings, text="크롬 열고 다크모드 켜줘")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["route"] == "ai" and res["reason"] == "composite" and res["started"]
    assert ex.calls == []


def test_ptt_ai_fallback_off_does_not_start(settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "voice.ai_fallback", False)
    finally:
        conn.close()
    called = []
    engine, ex, shown, _h, _ = make_engine(settings, text="오늘 날씨 알려줘", ai_starter=lambda t: called.append(t) or "r")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["route"] == "ai" and res["started"] is False
    assert called == [] and ex.calls == []
    assert any("목록에 없는" in s for s in shown)


def test_ptt_danger_command_needs_confirm_and_can_cancel(settings):
    engine, ex, shown, _h, _ = make_engine(settings, text="창 닫아")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["route"] == "local" and res["confirm"] is True and ex.calls == []
    assert engine.pending_confirm is not None
    assert any("1초" in s for s in shown)
    assert engine.confirm_pending(force=False).get("ok") is False
    out = engine.confirm_pending(force=True)
    assert out["ok"] and out["result"] == "닫았습니다" and ex.calls[0]["id"] == "win_close"

    engine2, ex2, _s2, _h2, _ = make_engine(settings, text="화면 잠궈")
    engine2.start_recording()
    engine2.finish_recording()
    assert engine2.cancel_pending() is True
    assert engine2.cancel_pending() is False
    assert ex2.calls == []


def test_ptt_danger_command_auto_timer_executes(settings, monkeypatch):
    monkeypatch.setattr(voice, "CONFIRM_SECONDS", 0.03)
    engine, ex, _s, _h, _ = make_engine(settings, text="창 닫아", auto_timers=True)
    engine.start_recording()
    engine.finish_recording()
    deadline = time.time() + 1.0
    while time.time() < deadline and not ex.calls:
        time.sleep(0.01)
    assert ex.calls and ex.calls[0]["id"] == "win_close"


def test_ptt_repeat_within_15s_and_after(settings):
    engine, ex, shown, _h, _ = make_engine(settings, text="아래로 내려")
    assert engine.dispatch_transcript("아래로 내려", foreground="other", now=100.0)["route"] == "local"
    assert engine.dispatch_transcript("다시", foreground="other", now=110.0)["route"] == "local"
    assert ex.calls[-1]["id"] == "scroll_down"
    assert engine.dispatch_transcript("다시", foreground="other", now=140.0)["route"] == "ai"


def test_ptt_short_audio_and_stt_error(settings):
    engine, _ex, shown, _h, _ = make_engine(settings, pcm=b"", text="아래로 내려")
    engine.start_recording()
    res = engine.finish_recording()
    assert res["ok"] is False and res["error"] == "too_short"
    assert any("길게" in s for s in shown)  # v0.8.3: 짧게 눌렀다 뗀 경우 문구

    engine2, _ex2, shown2, _h2, _ = make_engine(settings, error=win_audio.RecorderError("마이크를 찾지 못했어요."))
    engine2.start_recording()
    res2 = engine2.finish_recording()
    assert res2["ok"] is False and "마이크" in res2["error"]


def test_always_mode_chunk_skips_silence(settings):
    engine, ex, _s, _h, _ = make_engine(settings, text="복사해")
    silent = struct.pack("<" + "h" * 3200, *([0] * 3200))
    assert engine.process_always_chunk(silent)["skipped"] == "silence"
    loud = engine.process_always_chunk(make_pcm(0.3, amp=3000))
    assert loud["ok"] and loud["text"] == "복사해" and ex.calls[0]["id"] == "copy"


def test_live_preview_updates_bubble_while_recording(settings, monkeypatch):
    previews = []
    monkeypatch.setattr(voice, "PREVIEW_INTERVAL_S", 0.02)
    monkeypatch.setattr(overlay, "update_listening", lambda text: previews.append(text))
    calls = {"n": 0}

    def transcribe(wav):
        calls["n"] += 1
        return "미리보기" if calls["n"] == 1 else "아래로 내려"

    ex = FakeExecutor()
    rec = FakeRecorder(make_pcm(), peek=True)
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: rec, transcribe_fn=transcribe,
                               input_kind_fn=lambda: "other", overlay_show=lambda t: None,
                               overlay_hold=lambda t: None, overlay_hide=lambda: None,
                               executor=ex, ai_starter=lambda t: "r", auto_timers=True)
    assert engine.start_recording() is True
    deadline = time.time() + 1.0
    while time.time() < deadline and not previews:
        time.sleep(0.02)
    assert previews and "미리보기" in previews[0]
    res = engine.finish_recording()
    assert res["ok"] and res["route"] == "local"
    assert any(c["id"] == "scroll_down" for c in ex.calls)


# ── API 라우트 ────────────────────────────────────────────────
def _seed_key(settings, value="sk-route-key-4321"):
    Vault(Path(settings.data_dir) / "vault.dat").set(registry.key_ref("openai"), value)


def test_voice_api_requires_auth(client):
    assert client.get("/api/voice/status").status_code == 401
    assert client.post("/api/voice/dispatch", json={"text": "아래로 내려"}).status_code == 401


def test_voice_status_defaults(client, auth):
    r = client.get("/api/voice/status", headers=auth)
    assert r.status_code == 200
    st = r.json()
    assert st["enabled"] is False and st["mode"] == "ptt" and st["hotkey_valid"] is False
    assert st["openai_ready"] is False and st["local_installed"] is False
    assert st["drive_enabled"] is True and st["confirm_danger"] is True
    for k in ("hook_running", "recording", "drive_running", "badge", "install"):
        assert k in st


def test_voice_config_validation_and_save(client, auth):
    r = client.put("/api/voice/config", headers=auth, json={"mode": "weird"})
    assert r.status_code == 422
    r = client.put("/api/voice/config", headers=auth, json={"hotkey": "ctrl+c"})
    assert r.status_code == 422 and "Windows" in r.json()["error"]["message"]
    r = client.put("/api/voice/config", headers=auth, json={"enabled": True})
    assert r.status_code == 422 and "단축키" in r.json()["error"]["message"]
    r = client.put("/api/voice/config", headers=auth, json={"stt_backend": "local"})
    assert r.status_code == 422 and "설치" in r.json()["error"]["message"]
    r = client.put("/api/voice/config", headers=auth, json={"stt_backend": "openai"})
    assert r.status_code == 422 and "API 키" in r.json()["error"]["message"]

    r = client.put("/api/voice/config", headers=auth, json={"hotkey": "ctrl+shift+space", "enabled": True, "mode": "ptt"})
    assert r.status_code == 200, r.text
    st = r.json()["status"]
    assert st["enabled"] is True and st["hotkey_valid"] is True
    assert st["hotkey_display"] == "Ctrl+Shift+Space"

    r = client.put("/api/voice/config", headers=auth, json={"enabled": False})
    assert r.status_code == 200 and r.json()["status"]["enabled"] is False


def test_voice_config_saves_stt_when_available(client, auth, settings, monkeypatch):
    _seed_key(settings, "sk-route-secret-7788")
    r = client.put("/api/voice/config", headers=auth, json={"stt_backend": "openai"})
    assert r.status_code == 200 and r.json()["status"]["stt_backend"] == "openai"
    assert "sk-route-secret-7788" not in r.text
    fake_whisper_installed(settings, monkeypatch)
    r = client.put("/api/voice/config", headers=auth, json={"stt_backend": "local"})
    assert r.status_code == 200 and r.json()["status"]["stt_backend"] == "local"


def test_voice_hotkey_validate_and_stt_test_endpoints(client, auth, settings):
    r = client.post("/api/voice/hotkey/validate", headers=auth, json={"hotkey": "shift+f9"})
    assert r.status_code == 200 and r.json()["ok"] is True
    r = client.post("/api/voice/hotkey/validate", headers=auth, json={"hotkey": "a"})
    assert r.status_code == 200 and r.json()["ok"] is False and r.json()["message"]

    r = client.post("/api/voice/stt/test", headers=auth, json={})
    data = r.json()
    assert data["ok"] and data["openai_key"] is False and data["highlight"] == ""
    assert "둘 다" in data["message"] or "없어요" in data["message"]

    secret = "sk-test-test-5566"
    _seed_key(settings, secret)
    data = client.post("/api/voice/stt/test", headers=auth, json={}).json()
    assert data["openai_key"] is True and data["highlight"] == "openai"
    assert secret not in json.dumps(data, ensure_ascii=False)


def test_voice_dispatch_dry_run_and_confirm_endpoint(client, auth):
    r = client.post("/api/voice/dispatch", headers=auth, json={"text": "아래로 내려", "dry_run": True, "foreground": "other"})
    data = r.json()
    assert data["ok"] and data["dry_run"] and data["route"] == "local"
    assert data["result"] == "스크롤 내렸습니다"
    r = client.post("/api/voice/dispatch", headers=auth, json={"text": "찾기", "dry_run": True, "foreground": "other"})
    assert r.json()["route"] == "ai" and r.json()["reason"] == "guard"
    r = client.post("/api/voice/dispatch", headers=auth, json={"text": "크롬 열고 다크모드 켜줘", "dry_run": True})
    assert r.json()["route"] == "ai" and r.json()["reason"] == "composite"
    r = client.post("/api/voice/dispatch", headers=auth, json={"text": "창 닫아", "dry_run": True})
    assert r.json()["confirm"] is True
    r = client.post("/api/voice/dispatch", headers=auth, json={"text": ""})
    assert r.status_code == 422
    r = client.post("/api/voice/confirm", headers=auth, json={"cancel": True})
    assert r.status_code == 200 and r.json()["ok"] is True


def test_voice_ptt_endpoint_with_fake_engine(client, auth, settings, monkeypatch):
    engine, ex, shown, _h, _ = make_engine(settings, text="복사해")
    fake_rt = SimpleNamespace(engine=engine)
    monkeypatch.setattr(voice, "runtime_for", lambda s: fake_rt)
    r = client.post("/api/voice/ptt", headers=auth, json={"action": "down"})
    assert r.status_code == 200 and r.json()["recording"] is True
    r = client.post("/api/voice/ptt", headers=auth, json={"action": "up"})
    assert r.status_code == 200 and r.json()["route"] == "local"
    assert ex.calls and ex.calls[0]["id"] == "copy"
    assert client.post("/api/voice/ptt", headers=auth, json={"action": "bad"}).status_code == 422


def test_settings_sidebar_shortcuts_validation(client, auth):
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["ui.sidebar_shortcuts"] == ["usage", "soul"]
    r = client.put("/api/settings", headers=auth, json={"ui.sidebar_shortcuts": ["usage", "soul", "kb", "skills"]})
    assert r.status_code == 200 and r.json()["settings"]["ui.sidebar_shortcuts"] == ["usage", "soul", "kb", "skills"]
    r = client.put("/api/settings", headers=auth, json={"ui.sidebar_shortcuts": ["usage", "soul", "kb", "skills", "cron"]})
    assert r.status_code == 422 and "최대 4개" in r.json()["error"]["message"]
    r = client.put("/api/settings", headers=auth, json={"ui.sidebar_shortcuts": ["usage", "settings"]})
    assert r.status_code == 422
    r = client.put("/api/settings", headers=auth, json={"ui.sidebar_shortcuts": ["usage", "usage", "soul"]})
    assert r.status_code == 200 and r.json()["settings"]["ui.sidebar_shortcuts"] == ["usage", "soul"]
    r = client.put("/api/settings", headers=auth, json={"ui.sidebar_shortcuts": []})
    assert r.status_code == 200 and r.json()["settings"]["ui.sidebar_shortcuts"] == []


def test_settings_voice_keys_validation(client, auth):
    r = client.put("/api/settings", headers=auth, json={"voice.hotkey": "ctrl+v"})
    assert r.status_code == 422 and "Windows" in r.json()["error"]["message"]
    r = client.put("/api/settings", headers=auth, json={"voice.ptt_enabled": True})
    assert r.status_code == 422
    r = client.put("/api/settings", headers=auth, json={"voice.hotkey": "shift+f10", "voice.ptt_enabled": True})
    assert r.status_code == 200 and r.json()["settings"]["voice.hotkey"] == "shift+f10"
    r = client.put("/api/settings", headers=auth, json={"voice.mode": "x"})
    assert r.status_code == 422
    r = client.put("/api/settings", headers=auth, json={"voice.stt_backend": "x"})
    assert r.status_code == 422
    r = client.put("/api/settings", headers=auth, json={"voice.ptt_enabled": "yes"})
    assert r.status_code == 422
