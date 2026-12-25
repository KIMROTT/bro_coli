"""v0.8.4 한·영 혼합 initial_prompt(prompt) 적용과 무음 환각·freefall 구어체 회귀 테스트."""

from __future__ import annotations

import json

import pytest

from broccoli.core import freefall, stt


def _fields_from_multipart(body: bytes) -> dict[str, bytes]:
    """멀티파트 본문에서 name="..." 필드 값을 꺼낸다(테스트용 단순 파서)."""
    out: dict[str, bytes] = {}
    parts = body.split(b"--")
    for part in parts:
        if b'name="' not in part:
            continue
        name = part.split(b'name="', 1)[1].split(b'"', 1)[0].decode("utf-8")
        value = part.split(b"\r\n\r\n", 1)[1] if b"\r\n\r\n" in part else b""
        out[name] = value.rstrip(b"\r\n")
    return out


def test_korean_initial_prompt_has_commands_and_english_terms():
    p = stt.KOREAN_INITIAL_PROMPT
    for ko in ("크롬 열어줘", "아래로 스크롤", "화면 캡처", "클릭해줘"):
        assert ko in p, ko
    for en in ("Chrome", "Edge", "YouTube", "Ctrl+C", "Alt+Tab", "Drive", "screenshot", "click", "scroll", "type", "open tab"):
        assert en in p, en


def test_local_whisper_transcribe_uses_prompt_without_language_and_keeps_vad(settings, monkeypatch):
    sent = {}

    class Proc:
        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=0):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(stt, "whisper_installed", lambda s: True)
    monkeypatch.setattr(stt, "vad_model_ready", lambda s: True)

    def fake_request(port, path, body, ctype):
        sent["body"] = body
        return 200, json.dumps({"text": "크롬 열어줘, open tab"})

    srv = stt.LocalWhisperServer(settings, popen=lambda a: Proc(), request=fake_request, port_picker=lambda: 19996)
    srv.proc = Proc()
    srv.port = 19996
    out = srv.transcribe(b"RIFF....WAVE")
    assert out == "크롬 열어줘, open tab"
    fields = _fields_from_multipart(sent["body"])
    assert "prompt" in fields and "initial_prompt" not in fields  # b5907 서버 필드 이름은 prompt
    assert stt.KOREAN_INITIAL_PROMPT.encode("utf-8") in fields["prompt"]
    assert "language" not in fields  # language=ko 고정을 넣지 않는다
    assert fields["no_speech_thold"] == b"0.6"
    assert fields["suppress_non_speech"] == b"true"
    assert fields["vad"] == b"true"


@pytest.mark.parametrize("bad", ["MBC 뉴스", "KBS 뉴스입니다", "시청해 주셔서 감사합니다",
                                 "구독과 좋아요", "자막 제공", "다음 영상에서 뵙겠습니다"])
def test_hallucination_filter_still_drops_noise_phrases(bad):
    assert stt.drop_hallucination(bad) == ""


@pytest.mark.parametrize("text,expected", [
    ("크롬 열어줘…", "크롬 열어"),
    ("다운로드 폴더 열어줘...", "다운로드 폴더 열어"),
    ("브라우저 실행해 주세요…", "브라우저 실행"),
    ("아래로 내려줘!", "아래로 내려"),
    ("크롬 좀 열어줘", "크롬 열어"),
])
def test_freefall_normalize_regression_with_prompt_outputs(text, expected):
    assert freefall.normalize(text) == expected


def test_freefall_parse_still_routes_after_prompt():
    assert freefall.parse("크롬 열어줘")["id"] == "open_크롬"
    assert freefall.parse("아래로 내려")["args"]["direction"] == "down"
    out = freefall.dispatch("조금 내려줘…")
    assert out["route"] == "local" and out["action"]["args"]["amount"] == 1


def test_local_server_transcribe_drops_prompt_echo_hallucination_once(settings, monkeypatch):
    monkeypatch.setattr(stt, "whisper_installed", lambda s: True)
    monkeypatch.setattr(stt, "vad_model_ready", lambda s: False)

    class Proc:
        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=0):
            return 0

        def kill(self):
            pass

    srv = stt.LocalWhisperServer(settings, popen=lambda a: Proc(),
                                 request=lambda *a: (200, json.dumps({"text": "MBC 뉴스"})),
                                 port_picker=lambda: 19995)
    srv.proc = Proc()
    srv.port = 19995
    assert srv.transcribe(b"RIFF....WAVE") == ""
