"""v0.8.1 화면 정적 검증: API 키 문구 통일 · z-index · 사이드바 · 음성 설정 UI."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


def _text(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def test_no_old_ai_key_wording_anywhere_in_web():
    for p in sorted(WEB.glob("*")):
        if p.suffix in (".js", ".html", ".css"):
            text = p.read_text(encoding="utf-8")
            assert "AI 열쇠" not in text, p.name


def test_api_key_wording_replaced_exact_phrases():
    settings = _text("settings.js")
    api_help = _text("api_help.js")
    onboarding = _text("onboarding.js")
    assert "AI 서비스·API 키·모델 선택" in settings
    assert "AI 회사에서 받은 API 키로 연결해요" in settings
    assert "? API 키 도움말" in settings
    assert 'aria-label="API 키 도움말"' in settings
    assert "API 키가 뭔가요?" in api_help
    assert "이미 다른 API 키가 있어요" in onboarding
    assert "API 키 발급 가이드" in onboarding
    # "AI 서비스·AI API 키" 같은 어색한 중복이 남지 않는다
    for blob in (settings, api_help, onboarding):
        assert "AI 서비스·AI API 키" not in blob


def test_goal_modal_and_api_help_above_settings_modal():
    css = _text("style.css")

    def z(selector: str) -> int:
        m = re.search(re.escape(selector) + r"[^{}]*\{[^{}]*z-index:\s*(\d+)", css)
        assert m, selector
        return int(m.group(1))

    settings_z = z(".settings-modal-root")
    goal_z = z(".goal-modal")
    help_z = z(".api-help-root")
    voice_z = z(".voice-modal")
    assert settings_z == 70
    assert goal_z > settings_z, (goal_z, settings_z)
    assert help_z > settings_z, (help_z, settings_z)
    assert voice_z > help_z
    assert z(".shortcut-modal") > 5


def test_sidebar_theme_toggle_above_settings_and_shortcuts_area():
    html = _text("index.html")
    js = _text("app.js")
    assert 'id="side-shortcuts"' in html
    nav_start = html.index('class="side-nav"')
    shortcuts_pos = html.index('id="side-shortcuts"')
    assert shortcuts_pos < nav_start
    nav = html[nav_start:html.index("</nav>", nav_start)]
    theme_pos = nav.index('id="btn-theme-toggle"')
    settings_pos = nav.index('data-view="settings"')
    assert theme_pos < settings_pos
    assert "다크/라이트 테마 전환" in nav
    assert "ph-moon" in nav and 'id="theme-toggle-label"' in nav
    # 설정·테마 전환은 커스텀 바로가기 목록에 넣을 수 없다
    for needle in ('SHORTCUT_DEFS', 'id: "usage"', 'id: "soul"', 'id: "kb"', 'id: "skills"', 'id: "cron"',
                   'var SHORTCUT_MAX = 4', 'var SHORTCUT_DEFAULT = ["usage", "soul"]',
                   'data-shortcut', 'btn-shortcut-add', 'shortcut-modal', 'shortcut-list',
                   'renderShortcuts', 'renderThemeToggle', 'bindSidebarShortcuts',
                   'ui.sidebar_shortcuts'):
        assert needle in js, needle
    assert 'id="shortcut-modal"' in html and 'id="shortcut-list"' in html
    assert "바로가기 추가" in js
    # + 버튼은 커스텀 바로가기 목록 맨 위에 온다
    render_snip = js[js.index("function renderShortcuts"):js.index("function effectiveTheme")]
    assert render_snip.index("btn-shortcut-add") < render_snip.index("shortcut-item")
    assert "최대 4개까지 넣을 수 있어요" in js
    css = _text("style.css")
    for needle in (".side-shortcuts", ".shortcut-add", ".shortcut-modal", ".shortcut-row"):
        assert needle in css, needle


def test_theme_toggle_saves_light_or_dark_and_default_shortcuts_render():
    js = _text("app.js")
    assert 'var next = effectiveTheme() === "dark" ? "light" : "dark";' in js
    assert 'setTheme(next)' in js
    assert 'if (id === "usage") { openUsageDetail(); return; }' in js
    assert 'if (id === "soul") { showView("memory", "soul"); return; }' in js
    # 기존 .nav-item 일괄 바인딩이 테마 버튼을 data-view 없는 화면 전환으로 오인하지 않는다
    assert 'document.querySelectorAll(".nav-item[data-view]")' in js


def test_voice_ui_static_contract():
    voice = _text("voice.js")
    html = _text("index.html")
    settings = _text("settings.js")
    css = _text("style.css")
    assert "/voice.js?v=20261224-v082" in html
    # 설정 카테고리
    assert '{ id: "voice", mode: "simple", title: "음성 · PTT"' in settings
    assert 'id="voice-section"' in settings
    assert "window.BroccoliVoice.render(root, H)" in settings
    # 토글·모드 모달(요금 경고)
    for needle in ("voice-ptt-toggle", "어떻게 동작할까요?",
                   "PTT (누르고 말할 때만 작동)", "실시간 상시 작동", "기본 추천",
                   "API 요금이 많이 나갈 수 있어요", "voice-mode-cancel", "voice-mode-opt"):
        assert needle in voice, needle
    # 단축키 지정 모달
    for needle in ("전역 단축키 지정 (최초 1회)", "voice-hotkey-capture", "voice-hotkey-save",
                   "mouse:x1", "mouse:x2", "mouse:middle", "comboFromEvent",
                   "/api/voice/hotkey/validate"):
        assert needle in voice, needle
    # STT 박스·테스트 버튼·강조
    for needle in ("voice-box-openai", "voice-box-local", "기존 OpenAI 키 자동 사용", "OpenAI 키 입력",
                   "로컬 whisper.cpp", "voice-stt-test", "is-highlight", "voice-local-install",
                   "/api/voice/stt/test", "/api/voice/stt/install", "voice-install-progress",
                   "voice-openai-key", "/api/providers/openai/key", "onOpenAiKeySave"):
        assert needle in voice, needle
    # 세부 토글 6개
    for field in ("live_preview", "confirm_danger", "overlay_enabled", "ai_fallback", "drive_enabled", "close_to_tray"):
        assert f'"{field}"' in voice, field
    assert "관리자 권한으로 연 앱 위에서는 Windows 정책상 단축키가 전달되지 않아요" in voice
    # CSS 강조·모달
    for needle in (".voice-panel", ".voice-stt-box.is-highlight", ".voice-modal", ".voice-cost-warn",
                   ".voice-hotkey-capture", "@keyframes voice-pulse"):
        assert needle in css, needle
    # 정적 가드(다른 화면 JS 와 같은 규칙)
    assert "glass" not in voice
    assert "viewBox=" not in voice
    assert "<img" not in voice


def test_settings_category_count_and_voice_card(client):
    js = client.get("/settings.js").text
    general = re.findall(r'\{ id: "([a-z0-9-]+)", mode: "simple"', js)
    assert general == ["usage", "ai", "soul", "voice", "behavior", "browser", "quick", "safety", "backup", "advanced"]
    nodes = re.findall(r"nodes: \[([^\]]+)\]", js)
    assert len(nodes) == 16
    assert 'id="voice-section"' in js


def test_voice_js_served_locally(client):
    r = client.get("/voice.js")
    assert r.status_code == 200
    assert "BroccoliVoice" in r.text
    assert "AI 열쇠" not in r.text
