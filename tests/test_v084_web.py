"""v0.8.4 웹 UI 계약: 음성 모델 선택/GPU 스캔/빠른 모델 · 테마 원형 전환 · 단축키 모달 UX."""

from __future__ import annotations

from pathlib import Path

import pytest

from broccoli.core import win_hooks

WEB = Path(__file__).resolve().parents[1] / "src" / "broccoli" / "web"


def _text(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


# ── 음성 모델 선택 · GPU 스캔 · 최초 설정 모달 · 빠른 모델 ──────────────
def test_voice_ui_has_model_choice_gpu_scan_and_setup_modal():
    voice = _text("voice.js")
    css = _text("style.css")
    for needle in ("Small", "Large-v3-turbo-q5_0", "CPU 전용", "GPU 전용",
                   "Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요",
                   "그래픽 카드 스캔하기", "/api/voice/stt/gpu-scan", "voice-large-gpu-box",
                   "voice-model-small", "voice-model-large", "voice-gpu-scan"):
        assert needle in voice, needle
    assert "음성 인식 준비" in voice and "voice-setup-modal" in voice
    assert "setup-model-small" in voice and "setup-model-large" in voice
    assert "setup-gpu-scan" in voice and "setup-install" in voice
    # 최초 1회만(로컬 저장소)
    assert "broccoli.voice.setupSeen" in voice and "setupSeen" in voice
    # 스캔 성공 전에는 설치 버튼 비활성
    assert "S.gpuScan && S.gpuScan.ok" in voice
    assert "Large 모델 설치" in voice and "Small 모델 설치" in voice
    # 빠른 모델 설정 UI
    for needle in ("음성·화면 조작 전용 빠른 모델", "voice-fast-provider", "voice-fast-model",
                   "drive.fast_model", "fast_model_note"):
        assert needle in voice, needle
    # 스타일
    for needle in (".voice-model-pick", ".voice-gpu-box", ".voice-fast-row"):
        assert needle in css, needle
    # 정적 가드
    assert "glass" not in voice
    assert "viewBox=" not in voice and "<img" not in voice


def test_voice_setup_modal_install_requires_scan_and_saves_model():
    voice = _text("voice.js")
    assert 'body: { model: model }' in voice
    assert "local_model: model" in voice or "local_model: chosen" in voice
    assert "graphics" not in voice


# ── 테마 전환: 빛줄기 제거 + 클릭 지점 원형 clip-path + 0.5초 ease-in-out ──
def test_theme_transition_replaces_sweep_with_circle_from_clicked_button():
    app = _text("app.js")
    css = _text("style.css")
    # 기존 빛줄기/스윕·유리 링 제거
    assert ".theme-drop" not in css and ".theme-drop" not in app
    assert "inset 0 0 90px" not in css and "inset 0 0 160px" not in css
    assert "radial-gradient(circle at var(--drop-x" not in css
    # 클릭한 버튼 중심(getBoundingClientRect) 기준 원형 clip-path
    assert "getBoundingClientRect" in app
    assert "r.left + r.width / 2" in app and "r.top + r.height / 2" in app
    assert 'circle(0px at " + x + "px " + y + "px)' in app
    assert 'pseudoElement: "::view-transition-new(root)"' in app
    # 시간·이징
    assert "THEME_TRANSITION_MS = 500" in app and 'easing: "ease-in-out"' in app
    assert "THEME_FALLBACK_FADE_MS = 260" in app
    # 잔상 정리 + 빠른 연속 클릭 가드
    assert "if (_themeSwitching) return Promise.resolve(null)" in app
    assert "_cleanupThemeLayers" in app and "theme-fade-layer" in app
    assert "620 * 0.76" not in app  # 늦게 바뀌던 타이틀바 지연 호출 제거
    # 타이틀바는 전환 시작(ready)과 같은 시점에 동기화
    ready_at = app.index("transition.ready.then")
    sync_at = app.index("syncWindowTheme();", ready_at)
    assert sync_at - ready_at < 1800  # ready 콜백 안에서 바로 호출
    # 폴백 페이드 CSS
    assert ".theme-fade-layer" in css and "position: fixed; inset: 0" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    # 포커스 테두리: focus-visible만 남기고 마우스 클릭 후 정리
    assert ".nav-item:focus { outline: none; }" in css
    assert ".nav-item:focus-visible" in css
    assert "#btn-theme-toggle:focus:not(:focus-visible)" in css
    assert "themeBtn.blur()" in app and "e.detail > 0" in app


# ── 전역 단축키 지정 모달 UX ───────────────────────────────────────────
def test_hotkey_modal_waits_for_box_click_and_ignores_left_click_error():
    voice = _text("voice.js")
    assert "박스를 클릭한 뒤 단축키를 눌러 주세요" in voice
    assert "여기를 누르고 단축키를 눌러 주세요" not in voice
    assert "지금 바로 단축키나 마우스 측면·가운데 버튼을 눌러 주세요" in voice
    assert "예: Ctrl+Space, Shift+F9, 마우스 측면 버튼" in voice
    # 열자마자 armed 되지 않는다
    assert "hotkeyArmed: false" in voice
    assert "if (!S.hotkeyArmed) armHotkeyCapture();" in voice
    # 왼쪽 클릭은 녹음 시작만 하고 검증하지 않는다(mouse:left 금지)
    assert '"mouse:left"' not in voice
    assert "if (btn === 0)" in voice
    # 측면·가운데 버튼 이름은 그대로
    for name in ("mouse:middle", "mouse:x1", "mouse:x2"):
        assert name in voice, name


@pytest.mark.parametrize("raw,expected", [
    ("ctrl+space", "ctrl+space"),
    ("Ctrl+Space", "ctrl+space"),
    ("shift+f9", "shift+f9"),
    ("Shift+F9", "shift+f9"),
    ("mouse:x1", "mouse:x1"),
    ("mouse:x2", "mouse:x2"),
    ("mouse:middle", "mouse:middle"),
])
def test_hotkey_validation_allows_each_single_modifier_and_side_buttons(raw, expected):
    res = win_hooks.validate_hotkey(raw)
    assert res["ok"] is True, (raw, res)
    assert res["hotkey"] == expected
    assert res["display"]


def test_hotkey_validation_messages_use_new_examples():
    left = win_hooks.validate_hotkey("mouse:left")
    assert left["ok"] is False
    assert "마우스 측면 버튼이나 가운데 버튼" in left["message"]
    empty = win_hooks.validate_hotkey("cntl+space")
    assert empty["ok"] is False
    assert "예: Ctrl+Space, Shift+F9, 마우스 측면 버튼" in empty["message"]
    assert "Ctrl+Shift+Space" not in empty["message"]
    assert "Ctrl+Shift+Space" not in left["message"]
