"""v0.7.2 회귀 테스트 — 멀티턴 첨부 맥락, Gmail 받는사람·2FA 오판, UI 문구, 저장 기본 규칙."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from broccoli.core import attachments, carryover, prompts, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import browser as TB
from m37_helpers import new_session, plan, png_bytes, post_message, setup_provider, upload, wait_run

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


# ── P0-1: 멀티턴 첨부 이미지·직전 답변 맥락 ──────────────────────────────
def test_previous_turn_note_includes_image_extraction_and_followup_rule(tmp_path, settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "영수증 멀티턴")
        run1 = repo.create_run(conn, session["id"], "지출결의서랑 품의서 만들어 줘 채워야 할 내용은 임의로 생성해")
        repo.update_run(conn, run1["id"], status="completed")
        msg = repo.add_message(conn, session["id"], "user", "지출결의서랑 품의서 만들어 줘", run_id=run1["id"])
        att = repo.add_attachment(conn, att_id="att_receipt01", kind="image", filename="D영수증샘플.jpg",
                                  mime="image/png", nbytes=1234, width=600, height=800,
                                  sha256="a" * 64, text_content="GS25 편의점 7,080원 생수 2개 컵라면 도시락",
                                  chars=23, truncated=False)
        repo.bind_attachments(conn, [att["id"]], session["id"], msg["id"])
        repo.add_message(conn, session["id"], "assistant",
                         "영수증에서 GS25 7,080원을 확인했어요. 저장 위치를 알려 주시면 바로 만들게요.",
                         run_id=run1["id"])
        run2 = repo.create_run(conn, session["id"], "다운로드에 저장해줘")
        note = carryover.previous_turn_note(conn, session["id"], run2["id"], current_goal="다운로드에 저장해줘")
        assert "D영수증샘플.jpg" in note
        assert "GS25 편의점 7,080원" in note
        assert "저장 위치를 알려 주시면" in note
        assert "후속 요청" in note and "다시 찾지 말고" in note
    finally:
        conn.close()


def test_history_lite_keeps_image_ocr_text_after_image_replay_is_skipped(tmp_path, settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "OCR 유지")
        run = repo.create_run(conn, session["id"], "저장해줘")
        msg = repo.add_message(conn, session["id"], "user", "이 영수증으로 만들어 줘", run_id=run["id"])
        att = repo.add_attachment(conn, att_id="att_receipt02", kind="image", filename="receipt.png",
                                  mime="image/png", nbytes=999, width=100, height=100,
                                  sha256="b" * 64, text_content="합계 7,080원", chars=9, truncated=False)
        repo.bind_attachments(conn, [att["id"]], session["id"], msg["id"])
        history = [m for m in repo.list_messages(conn, session["id"]) if m["role"] in ("user", "assistant")]
        lite = attachments.history_messages(conn, settings, history, replay_images=0, include_file_text=False)
        content = lite[0]["content"]
        assert isinstance(content, str)
        assert "첨부 이미지 글자 추출" in content and "합계 7,080원" in content
    finally:
        conn.close()


def test_multiturn_receipt_image_to_download_folder_end_to_end(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    downloads = work / "Downloads"
    work.mkdir()
    downloads.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    sid = new_session(client, auth)
    up = upload(client, auth, png_bytes(64, 32), "D영수증샘플.jpg", "image/png")
    assert up.status_code == 201, up.text
    att_id = up.json()["id"]
    conn = connect(settings.db_path)
    try:
        conn.execute("UPDATE attachments SET text_content = ?, chars = ? WHERE id = ?",
                     ("GS25 편의점 7,080원 생수 2개 컵라면 1개 도시락 1개", 27, att_id))
        conn.commit()
    finally:
        conn.close()

    fake_llm.script = [
        plan("respond", text="영수증에서 GS25 7,080원을 확인했어요. 저장 위치를 알려 주시면 바로 만들게요."),
    ]
    r1 = post_message(client, auth, sid, content="지출결의서랑 품의서 만들어 줘 채워야 할 내용은 임의로 생성해",
                      attachment_ids=[att_id])
    assert r1.status_code == 200, r1.text
    st1 = wait_run(client, auth, r1.json()["run_id"])
    assert st1["status"] == "completed", st1

    hwpx_path = downloads / "지출결의서_2026-12-20.hwpx"
    xlsx_path = downloads / "품의서_2026-12-20.xlsx"
    data = {"date": "2026-12-20", "department": "총무과", "requester": "홍길동", "vendor": "GS25",
            "purpose": "간식 구입", "note": "영수증 첨부",
            "items": [{"name": "생수", "qty": 2, "unit_price": 800},
                      {"name": "컵라면", "qty": 1, "unit_price": 1200},
                      {"name": "도시락", "qty": 1, "unit_price": 4280}],
            "amount": 7080}
    before = len(fake_llm.requests)
    fake_llm.script = [
        plan("tool", tool="hwpx_expense", args={"output": str(hwpx_path), "format": "hwpx", "data": data}),
        plan("tool", tool="hwpx_expense", args={"output": str(xlsx_path), "format": "xlsx", "data": data}),
        plan("respond", text=f"지출결의서와 품의서를 저장했어요.\n- {hwpx_path}\n- {xlsx_path}"),
    ]
    r2 = post_message(client, auth, sid, content="다운로드에 저장해줘")
    assert r2.status_code == 200, r2.text
    run2 = r2.json()["run_id"]
    st2 = wait_run(client, auth, run2)
    assert st2["status"] == "completed", st2

    # 2턴 첫 LLM 요청에 직전 첨부 OCR·직전 답변이 모두 들어 있고, 다시 skill_search/fs_list 를 찾지 않는다.
    reqs = [payload for _m, _p, payload in fake_llm.requests[before:] if payload]
    first = json.dumps(reqs[0]["messages"], ensure_ascii=False)
    assert "GS25 편의점 7,080원" in first
    assert "저장 위치를 알려 주시면" in first
    assert "직전 턴 이어받기" in first
    assert hwpx_path.is_file() and xlsx_path.is_file()
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run2)
        assert {c["tool"] for c in calls} == {"hwpx_expense"}
        msgs = [m for m in repo.list_messages(conn, sid) if m["role"] == "assistant"]
        assert str(downloads) in msgs[-1]["content"]
    finally:
        conn.close()


def test_default_save_folder_and_no_reask_rules_in_prompt():
    rules = prompts.FOLLOWUP_RULES
    assert "Documents\\브로콜리" in rules
    assert "다시 묻지 말고" in rules
    assert "임의로" in rules and "ask_user" in rules
    assert "직전 턴의 첨부" in rules
    assert "첨부 이미지 글자 추출" in prompts.IMAGE_GUIDE
    sysmsg = prompts.build_system_prompt(goal="저장해줘")
    assert "## 저장·후속 요청 규칙" in sysmsg and "Documents\\브로콜리" in sysmsg


# ── P0-2: Gmail 2FA 오판 제거 · 받는사람 입력 · 중복 읽기 차단 ───────────
def test_gmail_page_text_with_two_factor_words_is_not_two_factor_wait_page():
    gmail_text = ("편지쓰기 받은편지함 보낸편지함 메일 검색 새 메일 "
                  "[보안 알림] Google 계정 2단계 인증 설정이 변경되었습니다. two-factor authentication "
                  + "메일 목록 " * 120)
    url = "https://mail.google.com/mail/u/0/#inbox?compose=new"
    title = "받은편지함 (2,968) - user@gmail.com - Gmail"
    assert TB.is_two_factor_wait_page(url, title, gmail_text) is False
    # 실제 인증 화면은 계속 감지한다
    assert TB.is_two_factor_wait_page("https://accounts.google.com/v3/signin/challenge/iap",
                                      "2단계 인증", "휴대폰에서 2단계 인증을 승인해 주세요") is True
    assert TB.is_two_factor_wait_page("https://nid.naver.com/login", "로그인 : 네이버",
                                      "네이버 앱에서 로그인 승인을 눌러 주세요") is True


def test_snapshot_and_type_combobox_paths_for_gmail_recipient():
    js = (ROOT / "src" / "broccoli" / "core" / "browser.py").read_text(encoding="utf-8")
    src = (ROOT / "src" / "broccoli" / "tools" / "browser.py").read_text(encoding="utf-8")
    assert "role === 'combobox' || role === 'searchbox'" in js
    assert "pn === 'to'" in js and "alias = '받는사람'" in js
    assert 'role in ("combobox", "searchbox")' in js
    assert "_type_rich" in js and "Input.insertText" in js
    assert "_remember_page_view" in src and "_cached_page_view" in src
    assert "BROCCOLI_2FA" not in src
    assert "2단계 인증 화면" in src


def test_ui_progress_duplicate_label_and_skill_count_are_fixed():
    chat = (WEB / "chat.js").read_text(encoding="utf-8")
    assert "lowDetail.indexOf(lowTool) === 0" in chat
    assert "toolChips = chips.filter" in chat and "classList.contains(\"skill\")" in chat
    assert "SKILL_LABELS" in chat and '"expense-report": "영수증 정리"' in chat
    assert "skillLabel(data.slug, data.name)" in chat
    assert "hwpx_expense: \"지출 문서 만들기\"" in chat


def test_humanize_tool_names_removes_skill_slugs_and_fixes_path_escape():
    out = runner.humanize_tool_names("영수증 정리 스킬(expense-report)을 skill_search로 확인했어요. 예: C:\\Users\\...\\Documents\\)")
    assert "expense-report" not in out and "skill_search" not in out
    assert "영수증 정리" in out and "스킬 찾기" in out
    assert "Documents)" in out and "Documents\\)" not in out
    assert runner.humanize_tool_names("skills/hwpx-docs.md") == "skills/한글 문서.md"

def test_mit_license_brand_assets_and_community_files():
    root = ROOT
    lic = (root / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in lic and "Permission is hereby granted" in lic
    for rel in ("CONTRIBUTING.md", "SECURITY.md", ".github/PULL_REQUEST_TEMPLATE.md",
                ".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/feature_request.yml",
                ".github/ISSUE_TEMPLATE/skill_request.yml", ".github/ISSUE_TEMPLATE/config.yml",
                "licenses/hangeul-gosu/LICENSE.txt", "licenses/fonts/OFL-NemoBandeut.txt"):
        assert (root / rel).is_file() and (root / rel).stat().st_size > 100, rel
    # 브랜드 v1.1: 앱 아이콘·트레이·파비콘·클레이 히어로/OG·README 락업
    assert (root / "assets" / "broccoli.ico").stat().st_size > 100000
    for rel in ("assets/broccoli-tray-white.ico", "assets/broccoli-tray-ink.ico",
                "src/broccoli/web/favicon.ico", "src/broccoli/web/favicon.svg",
                "src/broccoli/web/apple-touch-icon.png", "src/broccoli/web/icon-512.png",
                "docs/landing/assets/broccoli-clay-tile-1024.png", "docs/landing/assets/og-image.png",
                "docs/assets/brand/broccoli-lockup-horizontal-ko.svg",
                "docs/assets/brand/broccoli-lockup-horizontal-ko-white.svg"):
        assert (root / rel).is_file() and (root / rel).stat().st_size > 500, rel
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "broccoli-lockup-horizontal-ko" in readme and "license-MIT" in readme
    landing = (root / "docs" / "landing" / "index.html").read_text(encoding="utf-8")
    assert 'class="hero-mark"' in landing and "assets/favicon.svg" in landing
    web = (root / "src" / "broccoli" / "web" / "index.html").read_text(encoding="utf-8")
    assert "/favicon.svg" in web and "/site.webmanifest" in web


def test_window_icon_sidebar_and_splash_use_brand_v11_logo():
    from broccoli import app as app_mod
    app_src = (ROOT / "src" / "broccoli" / "app.py").read_text(encoding="utf-8")
    assert "_app_icon_ico_path" in app_src and "_apply_native_icon" in app_src
    assert "native.ShowIcon = True" in app_src and "ShowIcon = False" not in app_src
    assert "_hide_caption_icon" not in app_src
    assert app_mod._app_icon_ico_path().endswith("broccoli.ico")
    assert '<img class="mark" src="/brand/broccoli-app-icon.svg"' in app_mod._SPLASH_HTML
    app_js = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'callPywebviewApi("set_window_icon", [])' in app_js
    assert 'callPywebviewApi("hide_caption_icon"' not in app_js
    index = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<img class="brand-mark" src="/brand/broccoli-app-icon.svg' in index
    assert '<img class="splash-mark" src="/brand/broccoli-app-icon.svg' in index
    style = (WEB / "style.css").read_text(encoding="utf-8")
    assert ".brand-mark {" in style and ".splash-mark {" in style
    spec = (ROOT / "packaging" / "broccoli.spec").read_text(encoding="utf-8")
    assert '(str(ROOT / "assets" / "broccoli.ico"), "assets")' in spec
    brand_svg = WEB / "brand" / "broccoli-app-icon.svg"
    assert brand_svg.is_file()
    brand_text = brand_svg.read_text(encoding="utf-8")
    assert "#22C55E" in brand_text and brand_text.count("<rect") == 6  # 타일 1 + 파형 막대 5
    srv = app_mod._SplashServer()
    try:
        import urllib.request
        svg = urllib.request.urlopen(srv.url + "brand/broccoli-app-icon.svg", timeout=3).read()
        assert b"<svg" in svg and b"#22C55E" in svg
    finally:
        srv.close()
