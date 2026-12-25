"""v0.8.4 Large(GPU) Whisper 백그라운드 워밍업 테스트."""

from __future__ import annotations

import io
import logging
import threading
import time
import wave

import pytest

from broccoli.core import stt, voice, win_hooks
from broccoli.db import repo
from broccoli.db.connection import connect


class _Proc:
    def __init__(self):
        self.terminated = False

    def poll(self):
        return 0 if self.terminated else None

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class _OpenSocket:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _fields(body: bytes) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for part in body.split(b"--"):
        if b'name="' not in part:
            continue
        name = part.split(b'name="', 1)[1].split(b'"', 1)[0].decode("utf-8")
        value = part.split(b"\r\n\r\n", 1)[1] if b"\r\n\r\n" in part else b""
        out[name] = value.rstrip(b"\r\n")
    return out


def _make_server(settings, monkeypatch, *, model="large", request=None):
    if model == "large":
        monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m: True)
    else:
        monkeypatch.setattr(stt, "whisper_installed", lambda s: True)
    monkeypatch.setattr(stt, "vad_model_ready", lambda s: False)
    monkeypatch.setattr(stt.socket, "create_connection", lambda *a, **k: _OpenSocket())
    procs: list[_Proc] = []

    def popen(args):
        p = _Proc()
        procs.append(p)
        return p

    srv = stt.LocalWhisperServer(settings, popen=popen, request=request,
                                 port_picker=lambda: 19977, model=model)
    return srv, procs


def _wait_warmup(srv, timeout=3.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = srv.warmup_status()
        if st["finished"]:
            return st
        time.sleep(0.01)
    return srv.warmup_status()


def test_warmup_silence_wav_is_half_second_16k_mono():
    raw = stt._warmup_silence_wav()
    with wave.open(io.BytesIO(raw), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        assert wf.getnframes() == 8000
        pcm = wf.readframes(wf.getnframes())
    assert len(pcm) == 16000
    assert set(pcm) == {0}
    assert stt.WARMUP_SILENCE_SECONDS == 0.5


def test_large_warmup_uses_silence_vad_off_once_and_never_returns_text(settings, monkeypatch, caplog):
    calls: list[bytes] = []

    def request(port, path, body, ctype):
        calls.append(body)
        if b'name="warmup.wav"' in body:
            return 200, '{"text": "MBC 뉴스"}'
        return 200, '{"text": "크롬 열어줘"}'

    srv, procs = _make_server(settings, monkeypatch, request=request)
    with caplog.at_level(logging.INFO, logger="broccoli.stt"):
        assert srv.warm_up_async() is True
        assert srv.warm_up_async() is False  # 서버당 1회만
        st = _wait_warmup(srv)
    assert st["done"] is True and st["error"] == ""
    assert st["seconds"] is not None and st["seconds"] >= 0
    assert len(calls) == 1 and len(procs) == 1
    fields = _fields(calls[0])
    assert fields.get("vad") == b"false"
    assert fields.get("no_speech_thold") == b"0.6"
    assert b"RIFF" in calls[0]  # 0.5초 무음 WAV
    # 워밍업 결과 텍스트(환각 문구)는 어디에도 반환·노출되지 않는다
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "워밍업 완료" in logs and "MBC 뉴스" not in logs
    out = srv.transcribe(b"RIFF....WAVE")
    assert out == "크롬 열어줘"
    assert len(calls) == 2  # 실제 요청 뒤 추가 워밍업 없음
    assert not hasattr(srv, "warmup_text")
    srv.stop()


def test_concurrent_speech_waits_for_warmup_without_failure(settings, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    calls: list[str] = []

    def request(port, path, body, ctype):
        if b'name="warmup.wav"' in body:
            calls.append("warmup")
            entered.set()
            assert release.wait(3.0)
            return 200, '{"text": "워밍업 응답"}'
        calls.append("speech")
        return 200, '{"text": "크롬 열어줘"}'

    srv, _ = _make_server(settings, monkeypatch, request=request)
    assert srv.warm_up_async() is True
    assert entered.wait(2.0)
    out: dict = {}
    th = threading.Thread(target=lambda: out.setdefault("text", srv.transcribe(b"RIFF....WAVE")))
    th.start()
    time.sleep(0.15)
    assert th.is_alive()
    assert calls == ["warmup"]  # 워밍업 락을 기다리며 동시에 요청하지 않는다
    release.set()
    th.join(3.0)
    assert not th.is_alive()
    assert out["text"] == "크롬 열어줘"
    assert calls == ["warmup", "speech"]
    srv.stop()


def test_warmup_failure_logs_only_and_next_request_works(settings, monkeypatch, caplog):
    calls: list[str] = []

    def request(port, path, body, ctype):
        if b'name="warmup.wav"' in body:
            calls.append("warmup")
            raise stt.SttError("예열용 요청 실패", "transient")
        calls.append("speech")
        return 200, '{"text": "크롬 열어줘"}'

    srv, _ = _make_server(settings, monkeypatch, request=request)
    with caplog.at_level(logging.WARNING, logger="broccoli.stt"):
        assert srv.warm_up_async() is True
        st = _wait_warmup(srv)
    assert st["done"] is False and "예열용 요청 실패" in st["error"]
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "워밍업 실패" in logs
    # 실패해도 다음 실제 요청은 정상 동작한다
    assert srv.transcribe(b"RIFF....WAVE") == "크롬 열어줘"
    assert calls == ["warmup", "speech"]
    srv.stop()


def test_warmup_server_start_failure_logs_only_and_marks_finished(settings, monkeypatch, caplog):
    class DeadProc:
        def poll(self):
            return 1

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m: True)
    monkeypatch.setattr(stt, "vad_model_ready", lambda s: False)
    srv = stt.LocalWhisperServer(settings, popen=lambda a: DeadProc(),
                                 request=lambda *a: (200, "{}"), port_picker=lambda: 19976,
                                 model="large")
    with caplog.at_level(logging.WARNING, logger="broccoli.stt"):
        assert srv.warm_up_async() is True
        st = _wait_warmup(srv)
    assert st["finished"] is True and st["done"] is False
    assert "워밍업 실패" in " ".join(r.getMessage() for r in caplog.records)
    assert "NVIDIA" in st["error"]


def test_small_model_does_not_schedule_warmup(settings, monkeypatch):
    srv, _ = _make_server(settings, monkeypatch, model="small",
                          request=lambda *a: (200, '{"text": "안녕"}'))
    assert srv.warm_up_async() is False
    srv.start()
    assert srv.warmup_status()["started"] is False
    assert srv.warmup_status()["seconds"] is None
    srv.stop()


def test_warm_up_local_server_only_for_installed_large(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "voice.local_model", "large")
    finally:
        conn.close()
    fake = type("Srv", (), {"warm_up_async": lambda self: True})()
    calls: list[str] = []
    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m: m == "large")
    monkeypatch.setattr(stt, "local_server_for", lambda s: (calls.append("get") or fake))
    assert stt.warm_up_local_server(settings) is True
    assert calls == ["get"]
    # 미설치면 예약하지 않는다
    calls.clear()
    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m: False)
    assert stt.warm_up_local_server(settings) is False
    assert calls == []
    # small 선택이면 예약하지 않는다
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "voice.local_model", "small")
    finally:
        conn.close()
    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m: True)
    assert stt.warm_up_local_server(settings) is False
    assert calls == []


def test_voice_runtime_reload_triggers_large_local_warmup(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "voice.ptt_enabled", True)
        repo.set_setting(conn, "voice.hotkey", "ctrl+space")
        repo.set_setting(conn, "voice.stt_backend", "local")
        repo.set_setting(conn, "voice.local_model", "large")
    finally:
        conn.close()
    calls: list[str] = []

    class FakeHook:
        def __init__(self, *a, **k):
            self.error = ""

        def start(self):
            return True

        def stop(self):
            pass

    monkeypatch.setattr(win_hooks, "HookThread", FakeHook)
    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m: True)
    monkeypatch.setattr(stt, "warm_up_local_server", lambda s: (calls.append("warm") or True))
    rt = voice.VoiceRuntime(settings)
    try:
        rt.reload()
        assert calls == ["warm"]
        # 일반 대화(OpenAI STT) 모드에서는 로컬 Large 워밍업을 하지 않는다
        conn = connect(settings.db_path)
        try:
            repo.set_setting(conn, "voice.stt_backend", "openai")
        finally:
            conn.close()
        rt.reload()
        assert calls == ["warm"]
    finally:
        rt.stop()
