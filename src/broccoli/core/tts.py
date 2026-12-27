"""호환용 모듈 — v0.9.3부터 음성 합성(TTS)을 제거하고 작은 알람음(core/alarm.py)을 쓴다."""

from __future__ import annotations

from .alarm import (  # noqa: F401 — 예전 호출부 호환
    IS_WINDOWS, KINDS, MAX_DURATION_S, SAMPLE_RATE, alarm_enabled, pattern_duration, play,
    set_player_for_tests, speak, status, stop, tts_enabled, wav_bytes,
)
from . import alarm as _alarm

# 예전 테스트/호출부 호환 이름 — 실제로는 알람만 재생한다.
TtsWorker = object


def reset_for_tests() -> None:
    _alarm.set_player_for_tests(None)


def worker_for(settings):
    return _alarm


__all__ = ["IS_WINDOWS", "MAX_DURATION_S", "SAMPLE_RATE", "KINDS", "pattern_duration", "wav_bytes",
           "alarm_enabled", "play", "stop", "status", "speak", "tts_enabled", "worker_for",
           "set_player_for_tests", "reset_for_tests", "TtsWorker"]
