"""v0.9.0~0.9.3 음성 회귀 테스트 — 부분 인식 창/간격, 상시 모드 무음 0.6초 끝점, 로컬 알람음·barge-in·설정 API."""

from __future__ import annotations

import io
import json
import struct
import threading
import time

import pytest

from broccoli.core import alarm, overlay, tts, voice, win_audio
from broccoli.db import repo
from broccoli.db.connection import connect


@pytest.fixture(autouse=True)
def _clean():
    overlay.reset_for_tests()
    voice.reset_buses()
    tts.reset_for_tests()
    yield
    tts.reset_for_tests()
    overlay.reset_for_tests()
    voice.reset_buses()


def _pcm(seconds: float, amp: int = 2000) -> bytes:
    n = int(16000 * seconds)
    return struct.pack("<" + "h" * n, *([amp, -amp] * (n // 2)))


def _silence(seconds: float) -> bytes:
    return b"\x00" * int(16000 * 2 * seconds)


def _set(settings, key, value) -> None:
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, key, value)
    finally:
        conn.close()


class _Exec:
    def __init__(self):
        self.calls = []

    def execute(self, action):
        self.calls.append(action)
        return "실행"


class _Rec:
    """stop_event 를 기다렸다가 정해진 PCM 을 돌려주는 가짜 녹음기(peek 지원)."""

    def __init__(self, pcm: bytes | None = None, peek: bool = False):
        self.pcm = _pcm(1.0) if pcm is None else pcm
        self.peek = peek
        self.stopped = False

    def record(self, stop_event, max_seconds: float = 30.0) -> bytes:
        stop_event.wait(30.0)
        return self.pcm

    def peek_pcm(self) -> bytes:
        return self.pcm

    def stop(self) -> None:
        self.stopped = True


class _StreamRec:
    """시간이 지나면서 peek 결과가 자라는 가짜 상시 모드 마이크."""

    def __init__(self, frames):
        self.frames = list(frames)  # [(after_s, pcm), ...]
        self.t0 = time.monotonic()
        self.raw_all = b"".join(c for _, c in self.frames)

    def record(self, stop_event, max_seconds: float = 30.0) -> bytes:
        stop_event.wait(30.0)
        return self.raw_all

    def peek_pcm(self) -> bytes:
        elapsed = time.monotonic() - self.t0
        out = b""
        for t, chunk in self.frames:
            if elapsed >= t:
                out += chunk
        return out


def _engine(settings, *, text="아래로 내려", recorder=None, auto_timers=False, tts_speak=None, tts_stop=None,
            transcribe_tap=None):
    def transcribe(wav):
        if transcribe_tap is not None:
            transcribe_tap(wav)
        return text

    rec = recorder or _Rec()
    ex = _Exec()
    shown = []
    engine = voice.VoiceEngine(
        settings, recorder_factory=lambda: rec, transcribe_fn=transcribe,
        foreground_fn=lambda: "other", overlay_show=lambda t: shown.append(t),
        overlay_hold=lambda t: None, overlay_hide=lambda: None, executor=ex,
        ai_starter=lambda t: "r_ai", auto_timers=auto_timers,
        tts_speak=tts_speak, tts_stop=tts_stop)
    return engine, ex, shown, rec


# ── 1. 부분 인식 계획(모델·GPU에 따른 자동 조절) ────────────────────────────────────
def test_preview_plan_depends_on_backend_model_and_mode(settings):
    engine, _ex, _s, _r = _engine(settings)
    assert engine._preview_plan() == (voice.PREVIEW_INTERVAL_S, voice.PREVIEW_MAX_SECONDS)
    _set(settings, "voice.stt_backend", "local")
    _set(settings, "voice.local_model", "large")
    assert engine._preview_plan() == (voice.PREVIEW_INTERVAL_S, voice.PREVIEW_MAX_SECONDS)  # CUDA 대형: 0.5초/8초
    _set(settings, "voice.local_model", "small")
    assert engine._preview_plan() is None  # auto + CPU 소형 = 기본 꺼짐
    _set(settings, "voice.live_preview_partial", "on")
    assert engine._preview_plan() == (voice.PREVIEW_CPU_INTERVAL_S, voice.PREVIEW_CPU_MAX_SECONDS)  # 축소: 1.5초/3초
    _set(settings, "voice.live_preview_partial", "off")
    assert engine._preview_plan() is None
    _set(settings, "voice.live_preview_partial", "on")
    _set(settings, "voice.stt_backend", "openai")
    assert engine._preview_plan() == (voice.PREVIEW_INTERVAL_S, voice.PREVIEW_MAX_SECONDS)
    assert voice.PREVIEW_INTERVAL_S == 0.5 and voice.PREVIEW_MAX_SECONDS == 8.0


def test_live_preview_sends_only_last_8_seconds(settings, monkeypatch):
    monkeypatch.setattr(voice, "PREVIEW_INTERVAL_S", 0.02)
    monkeypatch.setattr(overlay, "update_listening", lambda text: None)
    seen = []
    texts = iter(["미리보기", "아래로 내려"])
    rec = _Rec(pcm=_pcm(10.0), peek=True)  # 10초를 계속 들고 있는 상황
    ex = _Exec()
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: rec,
                               transcribe_fn=lambda wav: seen.append(win_audio.wav_duration(wav)) or next(texts, "아래로 내려"),
                               foreground_fn=lambda: "other", overlay_show=lambda t: None,
                               overlay_hold=lambda t: None, overlay_hide=lambda: None, executor=ex,
                               ai_starter=lambda t: "r", auto_timers=True)
    assert engine.start_recording() is True
    deadline = time.time() + 1.5
    while time.time() < deadline and len(seen) < 1:
        time.sleep(0.01)
    assert seen and abs(seen[0] - 8.0) < 0.05  # 최근 8초만 부분 인식
    res = engine.finish_recording()
    assert res["ok"] is True and res["route"] == "local"
    assert win_audio.wav_duration(win_audio.pcm_to_wav(rec.pcm)) == pytest.approx(10.0, abs=0.01)  # 정식 전사는 전체 오디오


def test_cpu_small_auto_disables_partial_preview_but_final_still_works(settings, monkeypatch):
    _set(settings, "voice.stt_backend", "local")
    _set(settings, "voice.local_model", "small")
    monkeypatch.setattr(overlay, "update_listening", lambda text: pytest.fail("부분 인식이 돌면 안 됨"))
    rec = _Rec(pcm=_pcm(1.0), peek=True)
    ex = _Exec()
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: rec, transcribe_fn=lambda wav: "아래로 내려",
                               foreground_fn=lambda: "other", overlay_show=lambda t: None,
                               overlay_hold=lambda t: None, overlay_hide=lambda: None, executor=ex,
                               ai_starter=lambda t: "r", auto_timers=True)
    assert engine.start_recording() is True
    time.sleep(0.15)
    res = engine.finish_recording()
    assert res["ok"] is True and ex.calls and ex.calls[-1]["id"] == "scroll_down"


# ── 2. 상시 모드: 무음 0.6초 끝점 검출 ───────────────────────────────────────────
def test_always_block_ends_on_600ms_silence_and_trims(settings):
    durs = []
    engine, ex, _shown, _rec = _engine(settings, text="복사해", transcribe_tap=lambda wav: durs.append(win_audio.wav_duration(wav)))
    rec = _StreamRec([(0.0, _silence(0.3)), (0.3, _pcm(0.8)), (1.1, _silence(0.9))])
    stop_ev = threading.Event()
    t0 = time.monotonic()
    res = engine._always_block_once(rec, stop_ev)
    elapsed = time.monotonic() - t0
    assert res["ok"] is True and res["text"] == "복사해" and ex.calls and ex.calls[-1]["id"] == "copy"
    assert 0.9 <= elapsed <= 1.8, f"끝점(무음 0.6초) 뒤 빨리 잘라야 함: {elapsed:.2f}s"
    # 앞 무음 0.3초는 잘라내고(뒤쪽 남은 무음 0.3초는 전사기가 무시) 말소리 0.8초를 중심으로 전사한다
    assert durs and 0.75 <= durs[0] <= 1.15, durs


def test_always_block_ignores_pure_silence_and_handles_stop(settings):
    engine, ex, _shown, _rec = _engine(settings, text="복사해")
    rec = _StreamRec([(0.0, _silence(0.9))])
    res = engine._always_block_once(rec, threading.Event())
    assert res["ok"] is False and res.get("skipped") in ("silence", "stopped") and ex.calls == []

    # stop_ev 가 켜지면 진행 중 블록을 버리고 멈춘다
    rec2 = _StreamRec([(0.0, _silence(0.2))])
    stop_ev = threading.Event()
    threading.Timer(0.1, stop_ev.set).start()
    res2 = engine._always_block_once(rec2, stop_ev)
    assert res2["ok"] is False and res2.get("skipped") == "stopped"


def test_trim_leading_silence_and_always_endpoint_helper():
    body = _silence(0.5) + _pcm(0.5)
    trimmed = voice.VoiceEngine._trim_leading_silence(body)
    assert abs(win_audio.wav_duration(win_audio.pcm_to_wav(trimmed)) - 0.5) < 0.15

    settings = None  # process_always_audio 는 settings 를 쓰지 않는다(순수 판정)


# ── 3. 로컬 알람음(외부 TTS 없음) ────────────────────────────────────────────
def test_alarm_wav_is_local_short_and_three_kinds():
    import wave
    for kind in alarm.KINDS:
        raw = alarm.wav_bytes(kind)
        assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
        with wave.open(io.BytesIO(raw), "rb") as wf:
            assert wf.getframerate() == alarm.SAMPLE_RATE
            dur = wf.getnframes() / float(wf.getframerate())
        assert 0.1 <= dur <= alarm.MAX_DURATION_S, (kind, dur)
        assert alarm.pattern_duration(kind) == pytest.approx(sum(x[1] for x in alarm._PATTERNS[kind]))
    assert alarm.wav_bytes("error") != alarm.wav_bytes("done")


def test_alarm_plays_only_when_enabled_and_uses_local_player(settings):
    played = []
    alarm.set_player_for_tests(lambda kind, data: played.append((kind, len(data))) or True)
    _set(settings, "voice.alarm_enabled", False)
    assert alarm.play(settings, "done") is False and played == []
    _set(settings, "voice.alarm_enabled", True)
    assert alarm.play(settings, "approval") is True and played and played[-1][0] == "approval"
    st = alarm.status(settings)
    assert st["enabled"] is True and st["local_generated"] is True and st["max_duration_s"] <= 0.3


def test_tts_module_has_no_sapi_and_is_compat_alias():
    from pathlib import Path
    root = Path(alarm.__file__).resolve().parent
    for name in ("alarm.py", "tts.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert "System.Speech" not in text and "SpeechSynthesizer" not in text and "edge_tts" not in text
    assert tts.play is alarm.play and tts.wav_bytes("done") == alarm.wav_bytes("done")


# ── 4. 알람음 게이트·barge-in·API ─────────────────────────────────────────────
def test_alarm_not_played_for_every_say_only_key_moments(settings):
    alarms = []
    engine, _ex, _shown, _rec = _engine(settings, tts_speak=lambda kind: alarms.append(kind))
    engine._say("메모장을 열었어요.")
    assert alarms == []  # 말풍선 표시만으로는 알람을 울리지 않는다
    engine._alarm("done")
    assert alarms == ["done"]
    _set(settings, "voice.alarm_enabled", False)
    engine._alarm("error")
    assert alarms == ["done"]


def test_ptt_press_stops_current_alarm_barge_in(settings):
    stops = []
    engine, _ex, _shown, rec = _engine(settings, tts_stop=lambda: stops.append(1))
    assert engine.start_recording() is True
    assert stops == [1]
    engine.cancel_recording()


def test_runtime_wires_alarm_play_and_stop(settings, monkeypatch):
    calls = []
    monkeypatch.setattr(alarm, "play", lambda s, kind="done": calls.append(("play", kind)) or True)
    monkeypatch.setattr(alarm, "stop", lambda s=None: calls.append(("stop", "")))
    _set(settings, "voice.alarm_enabled", True)
    rt = voice.runtime_for(settings)
    rt.engine._alarm("approval")
    assert calls == [("play", "approval")]
    rt.engine._alarm_cut()
    assert calls[-1] == ("stop", "")


def test_alarm_api_and_status_fields(settings, client, auth):
    played = []
    alarm.set_player_for_tests(lambda kind, data: played.append(kind) or True)
    st = client.get("/api/voice/status", headers=auth).json()
    assert st["alarm_enabled"] is True and st["live_preview_partial"] == "auto" and "alarm" in st
    # 끄면 테스트 재생 거부
    assert client.put("/api/voice/config", headers=auth, json={"alarm_enabled": False}).status_code == 200
    r = client.post("/api/voice/alarm/test", headers=auth)
    assert r.json()["ok"] is False and played == []
    # 설정에서 켜기
    r2 = client.put("/api/voice/config", headers=auth, json={"alarm_enabled": True, "live_preview_partial": "on"})
    assert r2.status_code == 200
    st2 = r2.json()["status"]
    assert st2["alarm_enabled"] is True and st2["live_preview_partial"] == "on"
    r3 = client.post("/api/voice/alarm/test", headers=auth)
    assert r3.json()["ok"] is True and played == ["done"]
    g = client.get("/api/voice/alarm", headers=auth).json()
    assert g["enabled"] is True and g["local_generated"] is True
    assert client.put("/api/voice/config", headers=auth, json={"live_preview_partial": "sometimes"}).status_code == 422
