"""작은 알람음(로컬 생성 효과음) — 외부 패키지·네트워크 없이 0.1~0.3초 톤을 재생한다.

- 외부 음성 합성(TTS)이나 시스템 음성 엔진은 쓰지 않는다.
- 표준 라이브러리만으로 WAV(PCM 16-bit mono) 바이트를 만들고 Windows winsound 로 비동기 재생한다.
- 작업 완료(done) · 승인 필요(approval) · 오류(error) 세 가지 짧은 소리.
- 설정: voice.alarm_enabled (기본 켜짐, 예전 voice.tts_ack_enabled 값이 있으면 그 값을 존중).
"""

from __future__ import annotations

import io
import math
import os
import struct
import sys
import threading
import time
import wave

IS_WINDOWS = sys.platform == "win32"
SAMPLE_RATE = 22050
MAX_DURATION_S = 0.30
KINDS = ("done", "approval", "error")

# (주파수 Hz, 길이 초) — 전체 길이는 모두 0.30초 이하다.
_PATTERNS: dict[str, tuple[tuple[float, float], ...]] = {
    "done": ((784.0, 0.08), (0.0, 0.015), (1046.5, 0.11)),       # 0.205초: 짧게 올라가는 두 음
    "approval": ((698.5, 0.07), (0.0, 0.04), (698.5, 0.07)),    # 0.18초: 또렷한 두 번
    "error": ((392.0, 0.11), (0.0, 0.015), (293.7, 0.12)),      # 0.245초: 낮게 내려가는 두 음
}

_cache: dict[str, bytes] = {}
_cache_lock = threading.Lock()
_player = None  # 테스트 주입용: fn(kind: str, wav: bytes) -> bool


def pattern_duration(kind: str) -> float:
    return sum(length for _freq, length in _PATTERNS.get(str(kind or "done"), _PATTERNS["done"]))


def _tone_bytes(kind: str) -> bytes:
    key = str(kind or "done").strip().lower()
    if key not in _PATTERNS:
        key = "done"
    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            return cached
    pattern = _PATTERNS[key]
    frames = bytearray()
    amp = 4200.0  # 작은 소리
    for freq, duration in pattern:
        n = max(0, int(SAMPLE_RATE * float(duration)))
        for i in range(n):
            if freq <= 0:
                value = 0
            else:
                t = i / float(SAMPLE_RATE)
                # 앞뒤 4ms 페이드로 클릭 잡음 제거
                env = min(1.0, i / max(1.0, SAMPLE_RATE * 0.004),
                          (n - 1 - i) / max(1.0, SAMPLE_RATE * 0.004))
                value = int(amp * max(0.0, env) * math.sin(2.0 * math.pi * freq * t))
            frames += struct.pack("<h", max(-32768, min(32767, value)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))
    data = buf.getvalue()
    with _cache_lock:
        _cache[key] = data
    return data


def wav_bytes(kind: str = "done") -> bytes:
    """알람 종류별 WAV 바이트(0.1~0.3초)."""
    return _tone_bytes(kind)


def _default_play(kind: str, data: bytes) -> bool:
    if not IS_WINDOWS:
        return False
    if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("BROCCOLI_ALARM_REAL"):
        return False  # 자동 테스트에서 실제 스피커 소리를 내지 않는다
    try:
        import winsound
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except Exception:  # noqa: BLE001
        return False


def _play(kind: str, data: bytes) -> bool:
    fn = _player or _default_play
    try:
        return bool(fn(kind, data))
    except Exception:  # noqa: BLE001
        return False


def set_player_for_tests(fn=None) -> None:
    global _player
    _player = fn


def alarm_enabled(settings) -> bool:
    """설정 조회: voice.alarm_enabled → 없으면 예전 voice.tts_ack_enabled → 없으면 기본 켜짐."""
    try:
        from ..db import repo
        from ..db.connection import connect
        conn = connect(settings.db_path)
        try:
            value = repo.get_setting(conn, "voice.alarm_enabled", None)
            if value is None:
                value = repo.get_setting(conn, "voice.tts_ack_enabled", True)
            if isinstance(value, str):
                return value.strip().lower() not in ("0", "false", "off", "no", "")
            return bool(value)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return True


def play(settings, kind: str = "done") -> bool:
    """알람음 재생(설정이 켜져 있을 때). 재생 성공 여부를 돌려준다."""
    key = str(kind or "done").strip().lower()
    if key not in _PATTERNS:
        key = "done"
    if settings is not None and not alarm_enabled(settings):
        return False
    return _play(key, _tone_bytes(key))


def stop(_settings=None) -> None:
    """재생 중인 알람음을 즉시 멈춘다(PTT barge-in)."""
    if not IS_WINDOWS or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        import winsound
        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:  # noqa: BLE001
        pass


def status(settings, *, enabled: bool | None = None) -> dict:
    on = alarm_enabled(settings) if enabled is None else bool(enabled)
    return {"available": True, "enabled": on, "kinds": list(KINDS),
            "max_duration_s": MAX_DURATION_S, "local_generated": True}


# ── 예전 이름 호환(tts_* 호출부가 남아 있어도 음성 합성 없이 알람만 울린다) ──
def speak(settings, _text: str = "", *, kind: str = "done", rate: int = 0) -> bool:
    del rate
    return play(settings, kind)


def tts_enabled(settings) -> bool:
    return alarm_enabled(settings)


__all__ = ["IS_WINDOWS", "SAMPLE_RATE", "MAX_DURATION_S", "KINDS", "pattern_duration", "wav_bytes",
           "alarm_enabled", "play", "stop", "status", "speak", "tts_enabled",
           "set_player_for_tests"]
