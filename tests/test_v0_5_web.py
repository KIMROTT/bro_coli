"""v0.5.0 — 첫 화면 '바로 시켜보기' 추천 카드 4종 · 소개 페이지 모바일 접속 안내."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANDING = ROOT / "docs" / "landing"

STARTER_LABELS = [
    "음성으로 내 PC 조작하기",
    "다운로드 폴더 정리해 줘",
    "메일 초안 쓰고 보내 줘",
    "브라우저로 로그인해서 처리해 줘",
]


def test_chat_empty_has_four_starter_cards_without_emoji(client):
    chat = client.get("/chat.js").text
    # 기존 예시 질문 리스트(<li data-example>)는 사라지고 카드 4종이 남는다
    assert "data-example=" not in chat
    assert "class=\"starter-cards\"" in chat
    assert "바로 시켜보기" in chat
    assert chat.count('class="starter-card"') == 4
    for label in STARTER_LABELS:
        assert f">{label}</button>" in chat, label
    assert "물어봐 줘" not in chat  # v0.8.0: 시작 카드에서 '물어봐 줘' 제거
    assert ">다운로드 폴더 정리해 줘.</button>" not in chat  # 라벨과 프롬프트 분리
    assert 'data-voice-highlight="1"' in chat and "음성으로 내 PC 조작하기" in chat
    assert 'data-prompt="다운로드 폴더 정리해 줘."' in chat
    assert 'data-prompt="메일 초안 쓰고 보내 줘."' in chat
    assert 'data-prompt="브라우저로 로그인해서 처리해 줘."' in chat
    # v0.8.6: 카드 클릭 → 새 대화를 만든 뒤 그 문장을 바로 실행한다(빈 홈 세션 유실 방지)
    click_block = chat[chat.index('root.querySelectorAll("[data-prompt]")'):chat.index('resetRun();', chat.index('root.querySelectorAll("[data-prompt]")'))]
    assert 'startNewSessionWithPrompt(card.getAttribute("data-prompt") || "")' in click_block
    assert "pendingAutoSend = value" in chat and "onSubmit();" in chat
    # 빈 홈(세션 0개)에는 하단 입력창 대신 [새 대화 시작하기] 상자를 보여 준다
    assert "empty-new-session" in chat and "새 대화 시작하기" in chat
    assert 'data-open-voice-settings' in chat and "설정 › 음성 · PTT 열기" in chat
    # 카드 라벨 4개에는 이모지·이모티콘이 없다(글자·괄호·점만)
    for label in STARTER_LABELS:
        assert re.fullmatch(r"[가-힣A-Za-z0-9().\s]+", label), label


def test_starter_card_styles_exist(client):
    css = client.get("/style.css").text
    for sel in (".starter-cards", ".starter-head", ".starter-grid", ".starter-card"):
        assert sel in css, sel


# ── 소개 페이지 모바일 접속 안내 ─────────────────────────────────────────
def test_landing_mobile_notice_markup_and_copy_buttons():
    html = (LANDING / "index.html").read_text(encoding="utf-8")
    assert 'id="mobile-notice"' in html and 'class="mobile-notice"' in html
    assert "Windows 10/11 PC에서 열어 주세요" in html
    assert "소개 페이지 링크 복사" in html
    assert html.count("data-copy-link") >= 3          # 배너 + 히어로 + 다운로드 카드
    assert 'data-notice-close' in html
    assert 'class="btn primary mobile-cta"' in html
    assert 'class="mobile-only mobile-dl-alt"' in html
    # 기존 데스크톱 다운로드 버튼 3곳은 그대로 남는다(모바일에서 CSS 로 숨김)
    # v0.9.1: 앱 핫픽스가 소개 페이지 개편보다 먼저 나가는 동안 페이지 링크가 한 버전 뒤처질 수 있다.
    # 3곳이 모두 같은 설치 파일 버전을 가리키고, 앱보다 앞선(아직 없는) 버전만 아니면 된다.
    import re

    from broccoli import __version__

    found = re.findall(
        r'href="https://github\.com/KIMROTT/bro_coli/releases/latest/download/Broccoli-Setup-(\d+\.\d+\.\d+)\.exe"', html)
    assert len(found) == 3 and len(set(found)) == 1, f"다운로드 버튼 3곳 주소: {found}"
    ver = lambda t: tuple(int(x) for x in t.split("."))  # noqa: E731
    assert ver(found[0]) <= ver(__version__), f"소개 페이지가 앱({__version__})보다 앞선 버전({found[0]})을 가리킵니다"


def test_landing_mobile_detection_and_copy_js():
    js = (LANDING / "assets" / "landing.js").read_text(encoding="utf-8")
    for needle in [
        "function isMobileDevice()", "Android|iPhone|iPad|iPod|Mobile", "navigator.maxTouchPoints > 1",
        "is-mobile", "mobile-notice", "data-copy-link", "data-notice-close",
        "PC 브라우저에서 붙여넣어 열어 주세요",
        "navigator.clipboard.writeText", "execCommand(\"copy\")", "mn-url",
    ]:
        assert needle in js, needle
    # 모바일 감지 시에만 배너를 연다(hidden 해제)
    assert "if (mobileNotice) mobileNotice.hidden = false;" in js
    # UA 를 저장·전송하지 않는다
    assert "localStorage.setItem" not in js and "sessionStorage.setItem" not in js and "fetch(" not in js


def test_landing_mobile_css_hides_download_buttons_only_on_mobile():
    css = (LANDING / "assets" / "landing.css").read_text(encoding="utf-8")
    for needle in [
        ".mobile-only { display: none; }",
        ".mobile-notice {", ".mobile-notice[hidden] { display: none; }",
        "body.is-mobile .mobile-only { display: block; }",
        "body.is-mobile .hero-cta,",
        "body.is-mobile .hero-actions .hero-download,",
        "body.is-mobile .dl-card > a.btn.solid { display: none !important; }",
        "body.is-mobile .hero-actions .mobile-cta { display: inline-flex; }",
    ]:
        assert needle in css, needle
