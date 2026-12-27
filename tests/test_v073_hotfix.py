"""v0.7.3 핫픽스 회귀 테스트 — Gmail iframe 오인, 지정 영수증 출처 보호·둘 다 만들기, UI 문구."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from broccoli.core import browser as B
from broccoli.core import planner, prompts, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import ToolContext, get_tool
from broccoli.tools import browser as TB
from broccoli.tools import fs as fs_tools
from m37_helpers import TERMINAL, new_session, plan, png_bytes, post_message, setup_provider, wait_run

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = "https://mail.google.com/mail/u/0/#inbox?compose=new"
HOVERCARD = "https://contacts.google.com/widget/hovercard/v2?origin=https://mail.google.com&hl=ko"


@pytest.fixture(autouse=True)
def _clean_browser_state(monkeypatch):
    B.reset_registry_for_tests()
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield
    B.reset_registry_for_tests()


# ── P0-1: 서브프레임(hovercard)이 최상위 탭 URL·요소 탐색을 덮어쓰지 않는다 ─────────
def test_subframe_navigation_does_not_overwrite_top_frame_url(tmp_path, monkeypatch):
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(ROOT / "tests" / "fakes" / "fake_browser.py"))
    m = B.BrowserManager(tmp_path / "bdata")
    try:
        m.ensure(headless=True)
        m.navigate(EXAMPLE)
        assert m.last_url == EXAMPLE

        # Gmail이 hovercard iframe을 불러올 때 오는 서브프레임 이벤트
        m._handle_event("Page.frameNavigated", {"frame": {
            "id": "F2", "parentId": "F1", "url": HOVERCARD, "name": "hovercard"}})
        assert m.last_url == EXAMPLE
        assert m.state()["url"] == EXAMPLE
        snap = m.snapshot()
        assert snap["url"] == EXAMPLE
        assert m.last_url == EXAMPLE
    finally:
        m.stop()


def test_subframe_event_before_main_frame_never_sets_current_url(tmp_path):
    m = B.BrowserManager(tmp_path / "bdata")
    m._handle_event("Page.frameNavigated", {"frame": {"id": "F9", "parentId": "F1", "url": HOVERCARD}})
    assert m.last_url == ""
    m._handle_event("Page.frameNavigated", {"frame": {"id": "F1", "url": EXAMPLE}})
    assert m.last_url == EXAMPLE


def test_snapshot_prioritizes_send_button_and_data_tooltip():
    js = B.SNAPSHOT_SCRIPT
    assert "div[data-tooltip]" in js and "data-tooltip" in js
    assert "보내기" in js and "aria-label" in js
    assert "sendSel" in js and js.index("sendSel") < js.index("querySelectorAll(sel)")
    # Gmail 보내기 버튼은 role=button + aria-label/글자 보내기 로 잡히고, data-tooltip 도 읽는다
    els = [{"ref": "e1", "tag": "div", "role": "button", "text": "보내기",
            "label": "보내기 (Ctrl+Enter)", "placeholder": "", "href": ""}]
    idx, el = TB.find_target(els, None, "보내기")
    assert idx == 0 and el["role"] == "button"


# ── P0-2: 지정 영수증 출처 보호 · 지출결의서/품의서 둘 다 만들기 ────────────────────
def test_specified_receipt_path_detection_and_guard(tmp_path):
    receipt = tmp_path / "Downloads" / "D영수증샘플.jpg"
    goal = f'"{receipt}"\n지출결의서/품의서 만든 뒤 다운로드에 저장해줘'
    assert runner.specified_receipt_path(goal) == str(receipt)
    assert runner.wants_both_expense_docs(goal) is True
    assert runner.specified_receipt_path("영수증 정리해 줘") == ""

    p_list = planner.Plan(action="tool", tool="fs_list", args={"path": str(receipt.parent)})
    obs, _ = runner._receipt_guard_observation(goal, p_list)
    assert obs and "폴더를 뒤져 다른 파일을 찾지 마세요" in obs and str(receipt) in obs

    p_json = planner.Plan(action="tool", tool="fs_read", args={"path": str(receipt.parent / "expense_data.json")})
    obs, _ = runner._receipt_guard_observation(goal, p_json)
    assert obs and "다른 파일을 읽어" in obs

    p_src = planner.Plan(action="tool", tool="fs_read", args={"path": str(receipt)})
    assert runner._receipt_guard_observation(goal, p_src)[0] is None

    p_skill = planner.Plan(action="tool", tool="fs_read", args={"path": "skills/expense-report.md"})
    assert runner._receipt_guard_observation(goal, p_skill)[0] is None

    batch = planner.Plan(action="tool_batch", calls=[
        {"tool": "fs_list", "args": {"path": str(receipt.parent)}},
        {"tool": "fs_read", "args": {"path": str(receipt)}},
    ])
    obs, new_plan = runner._receipt_guard_observation(goal, batch)
    assert obs is None and len(new_plan.calls) == 1
    assert new_plan.calls[0]["tool"] == "fs_read"


def test_fs_read_image_returns_ocr_text_and_no_binary(tmp_path, monkeypatch):
    img = tmp_path / "D영수증샘플.jpg"
    img.write_bytes(png_bytes(60, 40))
    ocr_text = "2025-09-01 가평주유소 89,000원 서당골산재 184,000원 합계 273,000원"
    monkeypatch.setattr(fs_tools.ocr, "config_from", lambda conn: {"enabled": True, "max_pages": 20})
    monkeypatch.setattr(fs_tools.ocr, "image_to_text", lambda raw, suffix=".png", **kw: ocr_text)
    ctx = ToolContext(allowed_folders=[str(tmp_path)])
    out = get_tool("fs_read").handler({"path": str(img)}, ctx)
    assert out["kind"] == "image" and out["ocr"] is True
    assert out["image_path"] == str(img)
    assert "가평주유소" in out["text"] and "184,000" in out["text"]
    assert "\x00" not in out["text"] and "JFIF" not in out["text"]
    assert "다른 .json" in out["note"]


def test_fixed_receipt_path_end_to_end_creates_both_docs(client, auth, fake_llm, settings, tmp_path, monkeypatch):
    work = tmp_path / "work"
    downloads = work / "Downloads"
    downloads.mkdir(parents=True)
    receipt = downloads / "D영수증샘플.jpg"
    receipt.write_bytes(png_bytes(80, 60))
    old_json = downloads / "expense_data.json"
    old_json.write_text(json.dumps({"date": "2021-10-31", "vendor": "GS25 포곡골드점", "amount": 7080},
                                   ensure_ascii=False), encoding="utf-8")
    (downloads / "지출결의서 및 품의서 양식 생성.md").write_text("예전 테스트 문서", encoding="utf-8")

    ocr_text = ("2025-09-01 가평주유소 89,000원\n2025-09-01 서당골산재 184,000원\n합계 273,000원")
    monkeypatch.setattr(fs_tools.ocr, "config_from", lambda conn: {"enabled": True, "max_pages": 20})
    monkeypatch.setattr(fs_tools.ocr, "image_to_text", lambda raw, suffix=".png", **kw: ocr_text)

    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    sid = new_session(client, auth)
    hwpx_path = downloads / "지출결의서_2025-09-01.hwpx"
    xlsx_path = downloads / "품의서_2025-09-01.xlsx"
    data = {
        "date": "2025-09-01", "department": "총무과", "requester": "홍길동",
        "vendor": "가평주유소", "purpose": "강릉 출장 경비", "note": "영수증 첨부",
        "items": [
            {"name": "가평주유소", "qty": 1, "unit_price": 89000, "amount": 89000},
            {"name": "서당골산재", "qty": 1, "unit_price": 184000, "amount": 184000},
        ],
        "amount": 273000,
    }
    fake_llm.script = [
        plan("tool", tool="fs_list", args={"path": str(downloads)}),                       # 가드로 차단
        plan("tool", tool="fs_read", args={"path": str(old_json)}),                         # 가드로 차단
        plan("tool", tool="fs_read", args={"path": str(receipt)}),                          # OCR + 이미지
        plan("tool", tool="hwpx_expense", args={"output": str(hwpx_path), "format": "hwpx", "data": data}),
        plan("respond", text="지출결의서를 만들었어요."),                                   # 한쪽만 → 넛지
        plan("tool", tool="hwpx_expense", args={"output": str(xlsx_path), "format": "xlsx", "data": data}),
        plan("respond", text="둘 다 만들었어요."),                                          # 경로 누락 → 보완
    ]
    goal = f'"{receipt}"\n지출결의서/품의서 만든 뒤 다운로드에 저장해줘\n\n테스트용이고 정보가 필요하면 임의로 생성해서 넣어'
    r = post_message(client, auth, sid, content=goal)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    # v0.9.2 P1-1: 영수증 파일(fs_read)을 읽은 뒤의 hwpx 쓰기는 승인 게이트를 거친다
    for _ in range(4):
        st = wait_run(client, auth, run_id, TERMINAL + ("waiting_approval",), timeout=25.0)
        if st["status"] != "waiting_approval":
            break
        conn = connect(settings.db_path)
        try:
            row = conn.execute(
                "SELECT a.id FROM approvals a JOIN tool_calls t ON t.id = a.tool_call_id "
                "WHERE t.run_id = ? AND a.decision = 'pending' ORDER BY a.rowid DESC LIMIT 1",
                (run_id,)).fetchone()
        finally:
            conn.close()
        assert row is not None, st
        resp = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                           json={"approval_id": row["id"], "decision": "approved"})
        assert resp.status_code == 200, resp.text
    assert st["status"] == "completed", st

    assert hwpx_path.is_file() and xlsx_path.is_file()
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        executed = [c for c in calls if c.get("status") == "succeeded"]
        assert [c["tool"] for c in executed] == ["fs_read", "hwpx_expense", "hwpx_expense"]
        assert executed[0]["args"]["path"] == str(receipt)
        assert not any("expense_data.json" in json.dumps(c.get("args"), ensure_ascii=False) for c in calls)
        msgs = [m for m in repo.list_messages(conn, sid) if m["role"] == "assistant"]
        final = msgs[-1]["content"]
        assert str(hwpx_path) in final and str(xlsx_path) in final
        assert "GS25" not in final and "2021-10-31" not in final
    finally:
        conn.close()

    # 첫 요청 시스템 프롬프트에 규칙이 들어가고, fs_read 이미지 결과 뒤 모델 요청에는 이미지 파트가 붙는다.
    payloads = [p for _m, _p, p in fake_llm.requests if isinstance(p, dict) and p.get("messages")]
    first_sys = payloads[0]["messages"][0]["content"]
    assert "특정 영수증 이미지 경로를 직접 지정하면" in first_sys
    assert "둘 다 만들고" in first_sys
    saw_image_part = False
    for p in payloads:
        for m in p.get("messages", []):
            content = m.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        saw_image_part = True
    assert saw_image_part
    nudges = json.dumps(payloads[-1]["messages"], ensure_ascii=False)
    assert "폴더를 뒤져 다른 파일을 찾지 마세요" in nudges or "둘 다 요청했습니다" in nudges


# ── P1: 도구 칩 문구 · README ───────────────────────────────────────────────
def test_fs_read_chip_hides_internal_skill_path_and_slug():
    spec = get_tool("fs_read")
    short = spec.summary({"path": "skills/expense-report.md"})
    full = spec.summary({"path": r"C:\Users\...\AppData\Local\Broccoli\skills\expense-report.md"})
    for text in (short, full):
        assert "skills/" not in text and "expense-report" not in text and ".md" not in text
        assert "영수증 정리" in text and text.endswith("안내 읽기")
    assert spec.summary({"path": "notes.txt"}) == "notes.txt 읽기"


def test_prompt_and_skill_rules_for_receipt_source_and_both_docs():
    assert "특정 영수증 이미지 경로를 직접 지정하면" in prompts.HARD_RULES_HWP
    assert "둘 다 만들고" in prompts.HARD_RULES_HWP
    skill = (ROOT / "src" / "broccoli" / "skills_bundled" / "expense-report.md").read_text(encoding="utf-8")
    assert "version: 4" in skill
    assert "지정한 영수증만 읽는다" in skill and "expense_data.json" in skill
    assert "둘 다 요청하면 둘 다 만든다" in skill
    assert "fs_list" in skill and "뒤지지 말고" in skill


def test_readme_v073_counts_and_no_tray_icon_claim():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "v0.7.3" in readme and "v0.7.2" in readme  # 현재 상태 v0.7.3 + 이전 이력 유지
    assert "다크/라이트 트레이 아이콘" not in readme
    assert "내장 도구 33개" not in readme and "기본 스킬 40종" not in readme
    assert "테스트 854개" not in readme
