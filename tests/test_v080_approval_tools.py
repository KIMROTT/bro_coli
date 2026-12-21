"""v0.8.0 P0 승인 버그·사전 검증·정책·도구 묶음 회귀 테스트.

- 1-1 smart 모드 세션/영구 허용 (test_session_allow.py 에도 회귀 추가)
- 1-2/1-4/1-5/1-6/1-7 위험 브라우저 범주·preview·payload
- 1-3 precheck 훅(브라우저 대상 확인·지출 내역 선검사)
- 1-8 tool_batch 쓰기 도구 허용
- 2-1 스마트 모드 새 한글 문서 생성 자동 허용
- 2-2 hwpx_expense_batch (미리보기 표 1장·최대 20건·precheck)
- 4-3/4-4 그룹 키워드·카탈로그 설명
"""

from __future__ import annotations

import json
import time

import pytest

from broccoli.config import Settings
from broccoli.core import browser as B, policy, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.tools import ToolContext, ToolError, get_tool
from broccoli.tools import browser as bt
from broccoli.tools import hwpx as hwpx_tools

from m37_helpers import new_session, plan, post_message, setup_provider, wait_run

ROOT_TERMINAL = ("completed", "failed", "canceled")

EXPENSE_DATA = {
    "date": "2026-12-19", "department": "총무과", "requester": "홍길동", "vendor": "GS25",
    "purpose": "간식 구입", "note": "영수증 첨부",
    "items": [
        {"name": "생수", "qty": 2, "unit_price": 800},
        {"name": "컵라면", "qty": 1, "unit_price": 1200},
        {"name": "도시락", "qty": 1, "unit_price": 4280},
    ],
    "amount": 7080,
}


# ── 공용 도우미 ─────────────────────────────────────────────
def _settings(tmp_path, name: str = "Broccoli-v080") -> Settings:
    s = Settings(data_dir=tmp_path / name, host="127.0.0.1", port=8765,
                 token="test-launch-token-1234567890", reflection_enabled=False,
                 scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def _ctx(s: Settings, work, *, conn=None, run_id: str = "") -> ToolContext:
    return ToolContext(settings=s, conn=conn, run_id=run_id, allowed_folders=[str(work)],
                       skills_dir=str(s.data_dir / "skills"))


def _el(ref, tag="button", text="", **kw) -> dict:
    base = {"ref": ref, "tag": tag, "role": "", "type": "", "text": text, "placeholder": "",
            "href": "", "disabled": False, "sensitive": False}
    base.update(kw)
    return base


def _write_page(s: Settings, cfg: dict) -> None:
    path = s.data_dir / "browser" / "fake_page.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


def _events(settings, run_id, etype=None):
    conn = connect(settings.db_path)
    try:
        if etype:
            rows = conn.execute("SELECT payload_json FROM run_events WHERE run_id = ? AND type = ? ORDER BY id",
                                (run_id, etype)).fetchall()
            return [json.loads(r["payload_json"]) for r in rows]
        rows = conn.execute("SELECT type, payload_json FROM run_events WHERE run_id = ? ORDER BY id",
                            (run_id,)).fetchall()
        return [(r["type"], json.loads(r["payload_json"])) for r in rows]
    finally:
        conn.close()


def _wait(client, auth, run_id, statuses=ROOT_TERMINAL, timeout=15.0):
    deadline = time.time() + timeout
    st = None
    while time.time() < deadline:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st.get("status") in statuses:
            return st
        time.sleep(0.04)
    return st


def _wait_event(settings, run_id, etype, timeout=3.0):
    deadline = time.time() + timeout
    rows = []
    while time.time() < deadline:
        rows = _events(settings, run_id, etype)
        if rows:
            return rows
        time.sleep(0.03)
    return rows


def _start(client, auth, text="요청"):
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content=text)
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)


@pytest.fixture
def fake_browser(monkeypatch):
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(__import__("pathlib").Path(__file__).resolve().parent / "fakes" / "fake_browser.py"))


# ── 1-5/1-7/1-4 정책 단위 ───────────────────────────────────
def test_v080_risk_category_and_category_session_policy():
    assert policy.risk_category("보내기") == "send"
    assert policy.risk_category("Send now") == "send"
    assert policy.risk_category("결제하기") == "pay"
    assert policy.risk_category("Delete account") == "delete"
    assert policy.risk_category("제출") == "submit"
    assert policy.risk_category("검색") is None
    info = {"host": "shop.example.com", "risky": True, "sensitive": False, "unknown": False,
            "target": "결제하기", "risk_category": "pay"}
    assert policy.check("browser_click", {"ref": "e1"}, mode="ask", browser=info,
                        session_allow={"browser:risky::pay"})[0] == policy.VERDICT_ALLOW
    # 다른 위험 범주는 여전히 승인
    info_del = dict(info, target="삭제하기", risk_category="delete")
    assert policy.check("browser_click", {"ref": "e2"}, mode="ask", browser=info_del,
                        session_allow={"browser:risky::pay"})[0] == policy.VERDICT_APPROVAL
    # submit=true 라도 submit_risky=False(받는사람·참조·검색 combobox Enter)면 사이트 세션 허용으로 통과
    mail_info = {"host": "mail.google.com", "risky": False, "sensitive": False, "unknown": False,
                 "target": "받는사람 (수신자)", "submit_risky": False, "risk_category": None}
    assert policy.check("browser_type", {"ref": "e1", "value": "a@b.com", "submit": True},
                        mode="ask", browser=mail_info, session_allow={"browser:site:mail.google.com"})[0] == policy.VERDICT_ALLOW
    # 위험 페이지에서는 submit=true 가 위험(submit_risky=True) → 세션 허용과 무관하게 승인
    risky_info = dict(mail_info, host="shop.example.com", risky=True, submit_risky=True,
                      target="카드번호", risk_category="pay")
    assert policy.check("browser_type", {"ref": "e1", "value": "x", "submit": True},
                        mode="ask", browser=risky_info, session_allow={"browser:site:shop.example.com"})[0] == policy.VERDICT_APPROVAL


def test_v080_browser_policy_context_resolvable_submit_risky_and_send_preview(fake_browser, tmp_path):
    s = _settings(tmp_path)
    s.__dict__  # noqa: B018
    page_amb = "https://example.com/menu"
    page_mail = "https://mail.google.com/mail/u/0/"
    cfg = {
        "pages": {
            "https://example.com/empty": {"title": "빈 화면", "text": "", "els": []},
            page_amb: {"title": "메뉴", "text": "저장",
                       "els": [_el("e1", "button", "저장"), _el("e2", "button", "저장")]},
            page_mail: {
                "title": "받은편지함 - Gmail", "text": "받은편지함",
                "els": [
                    _el("e1", "input", "hong@example.com", label="받는사람 (수신자)", placeholder="수신자"),
                    _el("e2", "input", "주간 보고", label="제목", placeholder="제목"),
                    _el("e3", "div", "이번 주 진행 상황을 보고드립니다.", label="메시지 본문", role="textbox"),
                    _el("e4", "button", "보내기", type="button"),
                ],
            },
        },
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 120, "y": 240, "w": 80, "h": 24, "hit": True},
    }
    _write_page(s, cfg)
    ctx = _ctx(s, s.data_dir)
    # 스냅샷 없음 → missing (unknown)
    info0 = bt.policy_context({"ref": "e1"}, s)
    assert info0["resolvable"] == "missing" and info0["unknown"] is True
    get_tool("browser_open").handler({"url": page_amb}, ctx)
    amb = bt.policy_context({"text": "저장"}, s)
    assert amb["resolvable"] == "ambiguous" and "2개" in amb["resolution_error"]
    assert "e1" in amb["candidates"] and "e2" in amb["candidates"]
    with pytest.raises(ToolError) as err:
        get_tool("browser_click").precheck({"text": "저장"}, ctx)
    assert "2개" in err.value.message and "e1" in err.value.message
    missing = bt.policy_context({"text": "없는버튼"}, s)
    assert missing["resolvable"] == "missing"
    with pytest.raises(ToolError):
        get_tool("browser_click").precheck({"text": "없는버튼"}, ctx)
    # Gmail-ish 페이지: 받는사람 칸 Enter 는 비위험(submit_risky False)
    get_tool("browser_open").handler({"url": page_mail}, ctx)
    mail = bt.policy_context({"ref": "e1"}, s)
    assert mail["risky"] is False and mail["submit_risky"] is False
    # 보내기 위험 클릭 미리보기 + 받는사람·제목·본문 요약
    send_info = bt.policy_context({"ref": "e4"}, s)
    assert send_info["risky"] is True and send_info["risk_category"] == "send"
    prev = get_tool("browser_click").preview({"ref": "e4"}, ctx)
    assert "⚠ 되돌리기 어려운 조작" in prev and "보내기" in prev
    assert "받는사람" in prev and "hong@example.com" in prev
    assert "제목" in prev and "주간 보고" in prev
    assert "본문" in prev and "이번 주 진행 상황" in prev
    assert "매번 확인" not in prev


# ── 1-3 precheck: 브라우저·지출 문서 ─────────────────────────
def test_v080_runner_precheck_browser_ambiguous_no_card(client, auth, fake_llm, settings, fake_browser, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    page = "https://example.com/menu"
    _write_page(settings, {
        "pages": {page: {"title": "메뉴", "text": "저장", "els": [_el("e1", "button", "저장"), _el("e2", "button", "저장")]}},
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 120, "y": 240, "w": 80, "h": 24, "hit": True},
    })
    setup_provider(client, auth, fake_llm, approval_mode="smart", allowed_folders=[str(work)])
    fake_llm.script = [
        plan("tool", tool="browser_open", args={"url": page}),
        plan("tool", tool="browser_click", args={"text": "저장"}),
        plan("respond", text="후보를 골라야 해요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id)
    assert st["status"] == "completed"
    assert _events(settings, run_id, "approval") == []  # 카드 없음
    calls = []
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        rows = conn.execute("SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,)).fetchall()
    finally:
        conn.close()
    click_call = [c for c in calls if c["tool"] == "browser_click"][-1]
    assert click_call["status"] == "failed"
    obs = rows[1]["observation"] or ""
    assert "도구 실행 실패" in obs and "2개" in obs and "e1" in obs


def test_v080_hwpx_expense_precheck_items_vendor_total_and_ocr(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"; work.mkdir()
    conn = connect(s.db_path)
    try:
        sess = repo.create_session(conn, "영수증")
        run = repo.create_run(conn, sess["id"], "지출결의서")
        call = repo.add_tool_call(conn, run["id"], 0, "fs_read", {"path": "receipt.jpg"}, "h1", status="succeeded")
        repo.update_tool_call(conn, call["id"], status="succeeded", output_json=json.dumps({
            "kind": "image", "ocr": True, "text": "가평주유소 2025-09-01 89,000원"}, ensure_ascii=False))
        ctx = _ctx(s, work, conn=conn, run_id=run["id"])
        pre = get_tool("hwpx_expense").precheck
        # 품목 이름 누락
        bad_name = {"vendor": "가평주유소", "amount": 1000, "items": [{"qty": 1, "unit_price": 1000}]}
        with pytest.raises(ToolError) as e1:
            pre({"output": str(work / "a.hwpx"), "data": bad_name}, ctx)
        assert "품목 이름" in e1.value.message
        # 거래처 누락
        bad_vendor = {"amount": 1000, "items": [{"name": "주유", "qty": 1, "unit_price": 1000}]}
        with pytest.raises(ToolError) as e2:
            pre({"output": str(work / "b.hwpx"), "data": bad_vendor}, ctx)
        assert "거래처" in e2.value.message
        # 합계 != 항목 합
        bad_total = {"vendor": "가평주유소", "amount": 9999, "items": [{"name": "주유", "qty": 1, "unit_price": 1000}]}
        with pytest.raises(ToolError) as e3:
            pre({"output": str(work / "c.hwpx"), "data": bad_total}, ctx)
        assert "합계" in e3.value.message and "항목 합" in e3.value.message
        # OCR 원문과 다른 거래처/날짜 → 경고를 예외로 선검사
        mismatch = {"vendor": "다른가게", "date": "2025-09-01", "amount": 89000,
                    "items": [{"name": "주유", "qty": 1, "unit_price": 89000}]}
        with pytest.raises(ToolError) as e4:
            pre({"output": str(work / "d.hwpx"), "data": mismatch}, ctx)
        assert "OCR 원문에서 확인되지 않음" in e4.value.message
        # OCR 과 일치하면 통과
        good = {"vendor": "가평주유소", "date": "2025-09-01", "amount": 89000,
                "items": [{"name": "주유", "qty": 1, "unit_price": 89000}]}
        pre({"output": str(work / "ok.hwpx"), "data": good}, ctx)
        # hwpx_create/fill precheck 기본 검사
        with pytest.raises(ToolError):
            get_tool("hwpx_create").precheck({"output": str(work / "x.hwpx"), "template": "gongmun", "markdown": "# x"}, ctx)
        with pytest.raises(ToolError):
            get_tool("hwpx_fill").precheck({"path": str(work / "없음.hwpx"), "output": str(work / "y.hwpx")}, ctx)
    finally:
        conn.close()


def test_v080_runner_hwpx_precheck_failure_no_card(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="ask", allowed_folders=[str(work)])
    bad = {"vendor": "GS25", "amount": 5000, "items": [{"name": "생수", "qty": 1, "unit_price": 1000}]}
    fake_llm.script = [
        plan("tool", tool="hwpx_expense", args={"output": str(work / "bad.hwpx"), "data": bad}),
        plan("respond", text="합계가 맞지 않아 만들지 못했어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id)
    assert st["status"] == "completed"
    assert _events(settings, run_id, "approval") == []
    assert not (work / "bad.hwpx").exists()
    conn = connect(settings.db_path)
    try:
        call = [c for c in repo.list_tool_calls(conn, run_id) if c["tool"] == "hwpx_expense"][-1]
        obs = conn.execute("SELECT observation FROM run_steps WHERE run_id = ? AND step_no = 0", (run_id,)).fetchone()["observation"]
    finally:
        conn.close()
    assert call["status"] == "failed"
    assert "도구 실행 실패" in obs and "합계" in obs


# ── 1-4 재시도 재승인 금지 ───────────────────────────────────
def test_v080_runner_hwpx_reuses_approval_for_same_output(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="ask", allowed_folders=[str(work)])
    out = work / "지출결의서.hwpx"
    fake_llm.script = [
        plan("tool", tool="hwpx_expense", args={"output": str(out), "format": "hwpx", "data": EXPENSE_DATA}),
        plan("tool", tool="hwpx_expense", args={"output": str(out), "format": "hwpx", "data": EXPENSE_DATA}),
        plan("respond", text="만들었어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, ("waiting_approval",) + ROOT_TERMINAL)
    assert st["status"] == "waiting_approval"
    first = _wait_event(settings, run_id, "approval")[0]
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": first["approval_id"], "decision": "approved"})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id)
    assert done["status"] == "completed", done
    assert len(_events(settings, run_id, "approval")) == 1  # 두 번째 같은 output 은 카드 재사용
    reused = _events(settings, run_id, "approval_reused")
    assert len(reused) == 1 and reused[0]["tool"] == "hwpx_expense"
    assert out.exists()


# ── 1-8 tool_batch 쓰기 도구 허용 ────────────────────────────
def test_v080_runner_tool_batch_allows_allowed_write_tools(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    a, b = work / "a.txt", work / "b.txt"
    fake_llm.script = [
        plan("tool_batch", calls=[
            {"tool": "fs_write", "args": {"path": str(a), "content": "하나"}},
            {"tool": "fs_write", "args": {"path": str(b), "content": "둘"}},
        ]),
        plan("respond", text="둘 다 썼어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id)
    assert st["status"] == "completed"
    assert a.read_text(encoding="utf-8") == "하나" and b.read_text(encoding="utf-8") == "둘"
    assert _events(settings, run_id, "approval") == []


def test_v080_runner_tool_batch_single_expense_batch_in_autonomy(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    out1, out2 = work / "1.hwpx", work / "2.xlsx"
    docs = [{"output": str(out1), "format": "hwpx", "data": EXPENSE_DATA},
            {"output": str(out2), "format": "xlsx", "data": dict(EXPENSE_DATA, vendor="한글문구")}]
    fake_llm.script = [
        plan("tool_batch", calls=[{"tool": "hwpx_expense_batch", "args": {"docs": docs}}]),
        plan("respond", text="두 건 만들었어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, timeout=25.0)
    assert st["status"] == "completed", st
    assert out1.exists() and out2.exists()
    assert _events(settings, run_id, "approval") == []


# ── 2-1 스마트 모드 새 한글 문서 자동 허용 ────────────────────
def test_v080_smart_mode_allows_new_hwpx_files_but_not_overwrite_or_protected(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"; work.mkdir()
    existing = work / "기존.hwpx"; existing.write_text("x", encoding="utf-8")
    outside = tmp_path / "outside"; outside.mkdir()
    folders = [str(work)]
    new_out = work / "새문서.hwpx"
    assert policy.check("hwpx_create", {"output": str(new_out), "markdown": "# 제목"},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_ALLOW
    assert policy.check("hwpx_expense", {"output": str(work / "새지출.hwpx"), "data": EXPENSE_DATA},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_ALLOW
    # 기존 파일 덮어쓰기·허용 폴더 밖·원본 수정(fill)·다른 모드 유지
    assert policy.check("hwpx_create", {"output": str(existing), "markdown": "# 제목"},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_APPROVAL
    assert policy.check("hwpx_expense", {"output": str(existing), "data": EXPENSE_DATA},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_APPROVAL
    assert policy.check("hwpx_create", {"output": str(outside / "밖.hwpx"), "markdown": "# 제목"},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_APPROVAL
    assert policy.check("hwpx_fill", {"path": str(existing), "output": str(work / "채움.hwpx")},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_APPROVAL
    assert policy.check("hwpx_expense_batch", {"docs": [{"output": str(work / "묶음.hwpx"), "data": EXPENSE_DATA}]},
                        mode="smart", allowed_folders=folders)[0] == policy.VERDICT_APPROVAL  # 미리보기 카드 1장
    assert policy.check("hwpx_create", {"output": str(new_out), "markdown": "# 제목"},
                        mode="ask", allowed_folders=folders)[0] == policy.VERDICT_APPROVAL
    assert policy.check("hwpx_create", {"output": str(new_out), "markdown": "# 제목"},
                        mode="readonly", allowed_folders=folders)[0] == policy.VERDICT_DENY
    prot = policy.protected_spec(s)
    assert policy.check("hwpx_create", {"output": str(s.data_dir / "SOUL.md")},
                        mode="smart", allowed_folders=[str(s.data_dir)], protected=prot)[0] == policy.VERDICT_DENY


def test_v080_runner_smart_creates_new_hwpx_without_card(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="smart", allowed_folders=[str(work)])
    out = work / "새문서.hwpx"
    fake_llm.script = [
        plan("tool", tool="hwpx_create", args={"output": str(out), "markdown": "# 제목\n\n## 배경\n- 항목"}),
        plan("respond", text="새 문서를 만들었어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, timeout=25.0)
    assert st["status"] == "completed", st
    assert out.exists()
    assert _events(settings, run_id, "approval") == []


# ── 2-2 hwpx_expense_batch ───────────────────────────────────
def test_v080_hwpx_expense_batch_contract_preview_precheck_and_max(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"; work.mkdir()
    ctx = _ctx(s, work)
    spec = get_tool("hwpx_expense_batch")
    assert spec.side_effect == "write" and spec.precheck is not None
    for name in ("WRITE_TOOLS", "HWPX_WRITE_TOOLS", "PATH_WRITE_TOOLS"):
        assert "hwpx_expense_batch" in getattr(policy, name)
    assert policy.check("hwpx_expense_batch", {"docs": [{"output": str(work / "a.hwpx"), "data": EXPENSE_DATA}]},
                        mode="approve")[0] == policy.VERDICT_APPROVAL
    docs = [
        {"output": str(work / "1.hwpx"), "format": "hwpx", "data": EXPENSE_DATA},
        {"output": str(work / "2.xlsx"), "format": "xlsx", "data": dict(EXPENSE_DATA, vendor="한글문구")},
    ]
    prev = spec.preview({"docs": docs}, ctx)
    for needle in ("지출 문서 2건", "1.hwpx", "2.xlsx", "GS25", "한글문구", "7,080원", "총 2건", "전체 합계",
                   "영수증 여러 장은 이 카드 한 장으로 한 번에 확인받아요"):
        assert needle in prev, needle
    # 최대 20건
    too_many = [{"output": str(work / f"{i}.xlsx"), "format": "xlsx", "data": EXPENSE_DATA} for i in range(21)]
    with pytest.raises(ToolError, match="최대 20건"):
        spec.precheck({"docs": too_many}, ctx)
    # 각 doc 에 1-3 precheck 적용(두 번째 문서 합계 불일치)
    bad = dict(EXPENSE_DATA, amount=9999)
    with pytest.raises(ToolError) as err:
        spec.precheck({"docs": [docs[0], {"output": str(work / "bad.xlsx"), "data": bad}]}, ctx)
    assert "2번째 문서" in err.value.message and "합계" in err.value.message
    # 실제 생성(2건)
    res = spec.handler({"docs": docs}, ctx)
    assert res["count"] == 2 and len(res["outputs"]) == 2 and res["total"] == 14160
    for d in docs:
        assert (work / __import__("pathlib").Path(d["output"]).name).exists()
    with pytest.raises(ToolError):
        spec.handler({"docs": []}, ctx)


def test_v080_runner_expense_batch_one_card_preview_and_files(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="ask", allowed_folders=[str(work)])
    out1, out2 = work / "1.hwpx", work / "2.hwpx"
    docs = [{"output": str(out1), "format": "hwpx", "data": EXPENSE_DATA},
            {"output": str(out2), "format": "hwpx", "data": dict(EXPENSE_DATA, vendor="한글문구", amount=7080)}]
    fake_llm.script = [
        plan("tool", tool="hwpx_expense_batch", args={"docs": docs}),
        plan("respond", text="두 건 만들었어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, ("waiting_approval",) + ROOT_TERMINAL, timeout=25.0)
    assert st["status"] == "waiting_approval"
    payload = _wait_event(settings, run_id, "approval")[0]
    assert payload["tool"] == "hwpx_expense_batch"
    for needle in ("1.hwpx", "2.hwpx", "GS25", "한글문구", "총 2건"):
        assert needle in payload["preview"], needle
    assert payload["allow_for_session"] is False and payload["allow_for_always"] is False
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved"})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id, timeout=25.0)
    assert done["status"] == "completed", done
    assert out1.exists() and out2.exists()
    assert len(_events(settings, run_id, "approval")) == 1


# ── 4-4 설명 정리·별칭 ───────────────────────────────────────
def test_v080_catalog_descriptions_and_tool_load_aliases():
    fs_move = get_tool("fs_move").description
    assert "1개 전용" in fs_move and "fs_batch_move" in fs_move
    assert "(실험적" in get_tool("hwpx_convert").description
    close_desc = get_tool("browser_close").description
    assert "작업 끝나면" in close_desc and "\n" not in close_desc
    handler = get_tool("tool_load").handler
    ctx = ToolContext()
    assert handler({"group": "메일"}, ctx)["loaded_groups"] == ["browser"]
    assert handler({"group": "홈택스"}, ctx)["loaded_groups"] == ["browser"]
    assert "browser" in handler({"query": "홈택스"}, ctx)["loaded_groups"]
    # 삭제하지 않고 유지
    for name in ("fs_batch_delete", "fs_move", "browser_close", "hwpx_convert"):
        assert get_tool(name) is not None


# ── v0.8.0 감사 보완: 경로·라벨·실행 직전 재확인 ─────────────
def test_v080_traps_batch_protected_paths_and_risky_scope_label():
    paths = policy.protected_candidate_paths(
        "hwpx_expense_batch", {"docs": [{"output": "a.hwpx"}, {"output": "b.xlsx"}, {"output": " "}]})
    assert paths == ["a.hwpx", "b.xlsx"]
    assert policy.session_scope_label("browser:risky::pay") == "이 사이트에서 결제는 이 대화 동안 다시 묻지 않기"
    assert policy.session_scope_label("browser:risky::send") == "이 사이트에서 보내기는 이 대화 동안 다시 묻지 않기"


def test_v080_smart_new_hwpx_race_recheck_asks_before_writing(client, auth, fake_llm, settings, tmp_path, monkeypatch):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="smart", allowed_folders=[str(work)])
    out = work / "새문서.hwpx"
    fake_llm.script = [
        plan("tool", tool="hwpx_create", args={"output": str(out), "markdown": "# 제목\n\n본문"}),
        plan("respond", text="확인을 기다릴게요."),
    ]
    real = policy._hwpx_new_output_ok
    seen = {"n": 0}

    def racy(tool, args, folders):
        seen["n"] += 1
        if seen["n"] == 1:
            return True  # 정책 검사 시점에는 아직 없었다
        return False     # 실행 직전에 같은 이름 파일이 생긴 상황

    monkeypatch.setattr(policy, "_hwpx_new_output_ok", racy)
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, ("waiting_approval",) + ROOT_TERMINAL, timeout=25.0)
    assert st["status"] == "waiting_approval", st
    assert not out.exists()
    payload = _wait_event(settings, run_id, "approval")[0]
    assert payload["tool"] == "hwpx_create"
    assert seen["n"] >= 2
    monkeypatch.setattr(policy, "_hwpx_new_output_ok", real)
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "rejected"})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id, timeout=25.0)
    assert done["status"] in ("completed", "canceled", "failed"), done
    assert not out.exists()
