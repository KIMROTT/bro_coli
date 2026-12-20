"""v0.7.1 핫픽스 회귀 테스트 — 6개 수정 사항을 고정한다.

1) 지출결의서(.hwpx)·엑셀 품의서(.xlsx): 내장 도구(hwpx_expense) + 동결 EXE 내장 파이썬 실행기
2) 턴 사이 맥락 이어받기 + 같은 대화에서 이미 읽은 스킬·불러온 도구 그룹 재호출 가드
3) Gmail 받는사람(combobox) 입력 + browser_read 같은 화면 반복 가드
4) hangeul-gosu 제목 번호 중복 정리
5) 진행률 바: 계획이 없으면 '실행 중 · N단계' (max_steps 를 분모로 쓰지 않음)
6) 단순 텍스트 정리 요청의 파일 탐색 생략 + 답변 본문의 내부 도구 이름 순화
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import browser as B
from broccoli.core import carryover, embedded_python, hwpx_engine, planner, policy, prompts, runner
from broccoli.core import skills as S
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.tools import ToolContext, ToolError, all_tools, get_tool, infer_tool_groups
from broccoli.tools import browser as TB
from broccoli.tools.shell import _shell_exec
from m37_helpers import new_session, plan, post_message, setup_provider, wait_run

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
EXAMPLE = "https://example.com/"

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


def _seeded(tmp_path, name: str = "Broccoli-v071") -> Settings:
    s = Settings(data_dir=tmp_path / name, token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=True)
    init_db(s.db_path)
    conn = connect(s.db_path)
    try:
        S.bootstrap(s, conn)
    finally:
        conn.close()
    return s


def _ctx(s: Settings, work: Path, *, conn=None, run_id: str = "") -> ToolContext:
    return ToolContext(settings=s, conn=conn, run_id=run_id, allowed_folders=[str(work)],
                       skills_dir=str(S.skills_dir(s)))


# ══════════════════════════════════════════════════════════════
# 1) 지출결의서(.hwpx)·엑셀 품의서(.xlsx) — 내장 도구 + 내장 파이썬 실행기
# ══════════════════════════════════════════════════════════════
def test_embedded_python_parses_only_bundled_skill_python_commands(tmp_path):
    s = _seeded(tmp_path)
    data_dir = s.data_dir
    call = embedded_python.parse_command(
        'python "skills/expense-report/scripts/make_expense_report.py" "temp/expense.json" "지출결의서.hwpx"',
        data_dir=data_dir, cwd=str(tmp_path))
    assert call is not None
    assert call.script.is_file() and call.script.name == "make_expense_report.py"
    assert call.args == ["temp/expense.json", "지출결의서.hwpx"]
    # py -3 런처·리다이렉트도 처리한다
    call2 = embedded_python.parse_command(
        'py -3 "skills/hwpx-docs/gosu/tools/fill_form.py" "a.hwpx" --map --json > "out/map.json"',
        data_dir=data_dir, cwd=str(tmp_path))
    assert call2 is not None and call2.redirect is not None and call2.append is False
    assert call2.args == ["a.hwpx", "--map", "--json"]
    # 셸 기능(-c·파이프·체인)이나 번들 스킬 밖 스크립트는 다루지 않는다(평소 셸로 넘김)
    assert embedded_python.parse_command('python -c "print(1)"', data_dir=data_dir, cwd=str(tmp_path)) is None
    assert embedded_python.parse_command('python "skills/x.py" | more', data_dir=data_dir, cwd=str(tmp_path)) is None
    outside = tmp_path / "outside.py"
    outside.write_text("print(1)", encoding="utf-8")
    assert embedded_python.parse_command(f'python "{outside}"', data_dir=data_dir, cwd=str(tmp_path)) is None
    assert embedded_python.parse_command('dir', data_dir=data_dir, cwd=str(tmp_path)) is None


def test_embedded_python_runs_expense_scripts_in_process(tmp_path):
    """동결 EXE 처럼 외부 python 없이 같은 프로세스에서 스킬 스크립트를 실행한다."""
    s = _seeded(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    data_file = work / "expense.json"
    data_file.write_text(json.dumps(EXPENSE_DATA, ensure_ascii=False), encoding="utf-8")
    hwpx_out = work / "지출결의서_2026-12-19.hwpx"
    res = embedded_python.maybe_run(
        f'python "skills/expense-report/scripts/make_expense_report.py" "{data_file}" "{hwpx_out}"',
        data_dir=s.data_dir, cwd=str(work), timeout=120)
    assert res is not None and res["embedded"] is True and res["exit_code"] == 0, res
    assert hwpx_out.is_file() and hwpx_out.stat().st_size > 1000
    assert json.loads(res["stdout"].strip().splitlines()[-1])["total"] == 7080
    xlsx_out = work / "품의서_2026-12-19.xlsx"
    res2 = embedded_python.maybe_run(
        f'python "skills/expense-report/scripts/make_expense_xlsx.py" "{data_file}" "{xlsx_out}"',
        data_dir=s.data_dir, cwd=str(work), timeout=120)
    assert res2 is not None and res2["exit_code"] == 0, res2
    assert xlsx_out.is_file() and xlsx_out.stat().st_size > 1000


def test_shell_exec_uses_embedded_runner_when_frozen(tmp_path, monkeypatch):
    s = _seeded(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    data_file = work / "expense.json"
    data_file.write_text(json.dumps(EXPENSE_DATA, ensure_ascii=False), encoding="utf-8")
    out = work / "지출결의서.hwpx"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    ctx = _ctx(s, work)
    res = _shell_exec({"command": f'python "skills/expense-report/scripts/make_expense_report.py" "{data_file}" "{out}"'},
                      ctx)
    assert res.get("embedded") is True and res["exit_code"] == 0, res
    assert out.is_file() and "7080" in res["stdout"]


def test_hwpx_expense_tool_creates_hwpx_and_xlsx_with_checks(tmp_path):
    s = _seeded(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    out_h = work / "지출결의서_2026-12-19.hwpx"
    res = get_tool("hwpx_expense").handler({"output": str(out_h), "format": "hwpx", "data": EXPENSE_DATA}, ctx)
    assert res["ok"] is True and res["format"] == "hwpx" and res["total"] == 7080 and res["items"] == 3
    assert res["vendor"] == "GS25" and out_h.is_file()
    assert res["engine"] == "hangeul-gosu" and res["check"]["fix"] == 0 and res["check"]["ok"] is True
    # 사용자 폴더에 .check.txt 같은 곁파일을 남기지 않는다
    assert not (work / "지출결의서_2026-12-19.hwpx.check.txt").exists()
    data = hwpx_engine.extract(out_h)
    all_text = "\n".join([t for t in data["paragraphs"] if t] + [c for rows in data["tables"] for row in rows for c in row if c])
    assert "GS25" in all_text and "7,080" in all_text and "도시락" in all_text and "컵라면" in all_text
    out_x = work / "품의서_2026-12-19.xlsx"
    res2 = get_tool("hwpx_expense").handler({"output": str(out_x), "format": "xlsx", "data": EXPENSE_DATA}, ctx)
    assert res2["ok"] is True and out_x.is_file() and res2["check"]["ok"] is True and res2["check"]["total"] == 7080
    # 합계 불일치는 만들지 않고 한국어로 알린다
    bad = dict(EXPENSE_DATA, amount=9999)
    with pytest.raises(ToolError, match="합계 금액"):
        get_tool("hwpx_expense").handler({"output": str(work / "bad.hwpx"), "data": bad}, ctx)
    assert not (work / "bad.hwpx").exists()
    with pytest.raises(ToolError):
        get_tool("hwpx_expense").handler({"output": str(work / "x.hwpx")}, ctx)
    # 승인 카드 미리보기·정책(쓰기 1장)
    prev = get_tool("hwpx_expense").preview({"output": str(out_h), "format": "hwpx", "data": EXPENSE_DATA}, ctx)
    assert "GS25" in prev and "7,080원" in prev and "pip" in prev
    for name in ("WRITE_TOOLS", "HWPX_WRITE_TOOLS", "PATH_WRITE_TOOLS"):
        assert "hwpx_expense" in getattr(policy, name)
    assert policy.check("hwpx_expense", {"output": str(out_h)}, mode="approve")[0] == policy.VERDICT_APPROVAL


def test_expense_skill_uses_builtin_tool_and_forbids_pip_install():
    text = (ROOT / "src" / "broccoli" / "skills_bundled" / "expense-report.md").read_text(encoding="utf-8")
    assert "hwpx_expense" in text
    assert "pip install" in text and "절대 요구하지 않는다" in text
    # 생성 절차에서 외부 파이썬으로 스크립트를 직접 실행하라고 하지 않는다
    assert 'shell_exec: python "skills/expense-report/scripts/make_expense_report.py"' not in text
    assert 'shell_exec: python "skills/expense-report/scripts/make_expense_xlsx.py"' not in text


def test_frozen_run_gosu_check_runs_check_all_in_process(tmp_path, monkeypatch):
    """동결 EXE 에서도 gosu check_all 이 같은 프로세스에서 돌아 '고칠 것 0'을 돌려준다."""
    s = _seeded(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    out = work / "지출결의서.hwpx"
    get_tool("hwpx_expense").handler({"output": str(out), "format": "hwpx", "data": EXPENSE_DATA}, ctx)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    chk = hwpx_engine.run_gosu_check(out)
    assert chk["ok"] is True and chk["fix"] == 0 and chk["look"] == 0, chk


# ══════════════════════════════════════════════════════════════
# 2) 맥락 이어받기 · 스킬/도구 그룹 재호출 가드
# ══════════════════════════════════════════════════════════════
def test_short_affirmative_and_plain_text_detection():
    for word in ("네", "네!", "ㅇㅇ", "응", "어", "좋아요", "그래", "해줘", "진행해", "OK", "ㅇㅋ"):
        assert carryover.short_affirmative(word) is True, word
    for word in ("출결의서", "출결의서 만들어줘", "네가 해줘", "아니", "잠깐만", ""):
        assert carryover.short_affirmative(word) is False, word
    assert runner.is_plain_text_request("010-1234-5678, 990101-1234567 메모 정리해 줘") is True
    assert runner.is_plain_text_request("회의 메모 요약해 줘") is True
    assert runner.is_plain_text_request("메모장 파일 찾아서 정리해 줘") is False
    assert runner.is_plain_text_request(r"C:\Users\...\note.txt 정리해 줘") is False
    assert runner.is_plain_text_request("메모 정리해 줘", has_attachments=True) is False
    assert runner.is_plain_text_request("바탕화면을 정리해서 메모로 남겨줘") is False
    assert runner.is_plain_text_request("다운로드 폴더 정리해 줘") is False


def test_humanize_tool_names_replaces_internal_names():
    out = runner.humanize_tool_names("CLI는 shell_exec 같은 도구고, fs_read로 읽은 뒤 hwpx_expense로 만들어요.")
    for internal in ("shell_exec", "fs_read", "hwpx_expense"):
        assert internal not in out
    assert "터미널 명령 실행" in out and "파일 읽기" in out and "지출 문서 만들기" in out
    # 도구 이름이 아닌 말은 건드리지 않는다
    assert runner.humanize_tool_names("오늘 날씨가 좋아요") == "오늘 날씨가 좋아요"
    # 프롬프트 규칙에도 순화·텍스트 전용 지침이 들어간다
    assert "내부 도구 이름을 쓰지 말고" in prompts.HARD_RULES_CORE
    assert "텍스트만 정리·요약·다듬어 달라는 요청" in prompts.HARD_RULES_CORE
    assert "browser_read 를 연속으로 다시 부르지 말고" in prompts.HARD_RULES_BROWSER


def test_carryover_previous_turn_note_and_session_cache(tmp_path):
    s = _seeded(tmp_path)
    conn = connect(s.db_path)
    try:
        session = repo.create_session(conn, "영수증 정리")
        run1 = repo.create_run(conn, session["id"], "GS25 영수증으로 지출결의서 만들어 줘", max_steps=60)
        repo.update_run(conn, run1["id"], status="completed")
        repo.add_message(conn, session["id"], "user", "GS25 영수증으로 지출결의서 만들어 줘", run_id=run1["id"])
        repo.upsert_run_step(conn, run1["id"], 0, json.dumps(
            {"action": "tool", "tool": "fs_read", "args": {"path": "skills/expense-report.md"}},
            ensure_ascii=False), "영수증 절차 안내 …")
        repo.upsert_run_step(conn, run1["id"], 1, json.dumps(
            {"action": "tool", "tool": "fs_read", "args": {"path": "영수증.jpg"}},
            ensure_ascii=False), '{"text": "GS25 편의점 3품목 7,080원 생수 2개 컵라면 도시락"}')
        repo.upsert_run_step(conn, run1["id"], 2, json.dumps(
            {"action": "tool", "tool": "tool_load", "args": {"group": "hwpx"}},
            ensure_ascii=False), "도구 그룹 카탈로그 …")
        repo.add_message(conn, session["id"], "assistant",
                         "영수증에서 GS25 7,080원(3품목)을 확인했어요. 지출결의서로 만들까요?", run_id=run1["id"])
        # tool_calls 기록(세션 캐시용): tool_load hwpx + 스킬 검색/열람
        c1 = repo.add_tool_call(conn, run1["id"], 2, "tool_load", {"group": "hwpx"}, "h1", status="running")
        repo.update_tool_call(conn, c1["id"], status="succeeded",
                              output_json=json.dumps({"loaded_groups": ["hwpx"], "groups": ["hwpx"]}))
        c2 = repo.add_tool_call(conn, run1["id"], 0, "skill_search", {"query": "영수증"}, "h2", status="running")
        repo.update_tool_call(conn, c2["id"], status="succeeded",
                              output_json=json.dumps({"slugs": ["expense-report"], "catalog": "…"}))
        c3 = repo.add_tool_call(conn, run1["id"], 1, "fs_read", {"path": "skills/expense-report.md"}, "h3",
                                status="running")
        repo.update_tool_call(conn, c3["id"], status="succeeded", output_json=json.dumps({"text": "## 준비물"}))

        run2 = repo.create_run(conn, session["id"], "네", max_steps=60)
        note = carryover.previous_turn_note(conn, session["id"], run2["id"], current_goal="네")
        assert "## 직전 턴 이어받기" in note
        assert "GS25" in note and "7,080" in note and "지출결의서로 만들까요" in note
        assert "fs_read(영수증.jpg)" in note and "fs_read(skills/expense-report.md)" in note
        assert "짧은 긍정 응답" in note and "이어받아" in note

        caches = carryover.session_caches(conn, session["id"], exclude_run_id=run2["id"])
        assert "hwpx" in caches["groups"]
        assert "expense-report" in caches["skills"]
        assert "영수증" in caches["queries"]
        cache_note = carryover.session_cache_note(conn, caches)
        assert "이미 확인한 것" in cache_note and "hwpx" in cache_note and "expense-report" in cache_note
        assert "tool_load로 다시 부르지 말고" in cache_note

        # 같은 세션에서 이미 불러온 그룹·검색한 질문은 1줄 캐시 안내로 막는다
        blocked = runner._session_cache_observation(conn, session["id"], run2["id"], "tool_load", {"group": "hwpx"})
        assert blocked and "이미 불러온 도구 그룹" in blocked and "hwpx" in blocked
        assert runner._session_cache_observation(conn, session["id"], run2["id"], "tool_load", {"group": "web"}) is None
        blocked2 = runner._session_cache_observation(conn, session["id"], run2["id"], "skill_search", {"query": "영수증"})
        assert blocked2 and "이미 검색한 스킬 질문" in blocked2 and "expense-report" in blocked2
        assert runner._session_cache_observation(conn, session["id"], run2["id"], "skill_search",
                                                 {"query": "다른 질문"}) is None
        # 같은 실행 안에서도 tool_load·skill_search 반복을 중복 차단한다
        assert "tool_load" in runner.DEDUPE_TOOLS and "skill_search" in runner.DEDUPE_TOOLS
        assert runner._dedupe_key(s, conn, run2, "tool_load", {"group": "fs"}, {}) == "tool_load|group|fs"
        assert runner._dedupe_key(s, conn, run2, "skill_search", {"query": "  영수증 "}, {}) == "skill_search|영수증"
        dup = runner._duplicate_observation("skill_search", {"query": "영수증"})
        assert "이미 검색한 스킬 질문" in dup
    finally:
        conn.close()


def test_system_prompt_carries_previous_turn_and_session_cache():
    sysmsg = prompts.build_system_prompt(
        soul="성격", memory_summary="", now="2026-12-19 10:00", hostname="PC", model="m",
        allowed_roots="C:/work", approval_mode="smart", goal="네",
        previous_turn="## 직전 턴 이어받기\n- 직전 요청: GS25 영수증",
        session_cache="## 이 대화에서 이미 확인한 것\n- 이미 찾은 스킬: expense-report",
    )
    assert "## 직전 턴 이어받기" in sysmsg and "GS25" in sysmsg
    assert "## 이 대화에서 이미 확인한 것" in sysmsg and "expense-report" in sysmsg


# ══════════════════════════════════════════════════════════════
# 3) Gmail 받는사람(combobox) 입력 + browser_read 반복 가드
# ══════════════════════════════════════════════════════════════
def test_snapshot_script_collects_fields_first_combobox_and_aliases():
    js = B.SNAPSHOT_SCRIPT
    assert "[role=\"combobox\"]" in js and "[role=\"searchbox\"]" in js
    assert js.index("querySelectorAll(fieldSel)") < js.index("querySelectorAll(sel)")
    assert "isUsableField" in js and "if (!isField(fields[f])" in js
    # Gmail 받는사람 칸: input aria-label='수신자' + 바깥 div[name=to] → label '수신자 (받는사람)'
    assert "pn === 'to'" in js and "alias = '받는사람'" in js and "alias = '참조'" in js
    assert "label = (label + ' (' + alias + ')')" in js
    # 좁은 입력칸(폭 1px)도 라벨이 있으면 포함
    assert "if (r.width >= 2) return true;" in js and "return !!hint.trim();" in js


def _el(ref, tag="div", text="", **kw):
    base = {"ref": ref, "tag": tag, "role": "", "type": "", "text": text, "placeholder": "",
            "href": "", "disabled": False, "sensitive": False, "editable": False,
            "contenteditable": "", "label": ""}
    base.update(kw)
    return base


def test_find_target_prefers_single_input_field_when_label_text_also_matches():
    els = [
        _el("e1", "div", "받는사람", role="button"),
        _el("e2", "span", "받는사람", role="link", label="받는사람 - 연락처 선택"),
        _el("e3", "input", "수신자", role="combobox", type="text", label="수신자 (받는사람)"),
    ]
    idx, el = TB.find_target(els, None, "받는사람")
    assert idx == 2 and el["tag"] == "input" and el["role"] == "combobox"
    # 입력칸이 2개면 여전히 ref 를 고르라고 한다
    els2 = els + [_el("e4", "input", "수신자", role="combobox", type="text", label="수신자 (받는사람)")]
    with pytest.raises(ToolError, match="ref 로 골라"):
        TB.find_target(els2, None, "받는사람")


class _StubSession:
    def __init__(self, *, probe, read):
        self.calls: list[tuple[str, dict]] = []
        self.evals: list[str] = []
        self.probe, self.read = probe, read

    def call(self, method, params=None, *, session_id=None, timeout=15.0):
        self.calls.append((method, dict(params or {})))
        return {}

    def evaluate(self, expression, *, timeout=15.0):
        self.evals.append(expression)
        if "BROCCOLI_RICHFOCUS" in expression:
            return json.dumps(self.probe)
        if "BROCCOLI_RICHREAD" in expression:
            return json.dumps(self.read)
        if "BROCCOLI_FILL" in expression:
            return json.dumps({"ok": True, "tag": "input", "type": "text"})
        return ""

    def methods(self, name):
        return [params for method, params in self.calls if method == name]


def _manager(sess):
    m = object.__new__(B.BrowserManager)
    m._lock = threading.RLock()
    m.cdp = object()
    m.proc = None
    m.session_id = "S1"
    m._last_activity = 0.0
    m._clock = lambda: 1.0
    m._wait = lambda total, min_wait: None
    m.call = sess.call
    m.evaluate = sess.evaluate
    m._screen_seq = 0
    m._read_cache = {}
    return m


def test_type_text_combobox_input_uses_real_click_typing_and_enter():
    sess = _StubSession(
        probe={"ok": True, "rich": False, "tag": "input", "role": "combobox",
               "x": 467, "y": 124, "w": 271, "h": 36, "hit": True, "before": 0},
        read={"ok": True, "len": 22, "inputs": 22})
    meta = _manager(sess).type_text(0, "someone@example.com", clear=False, submit=True)
    assert meta["keyboard"] is True and meta["rich"] is False and meta["verified"] is True
    assert meta["role"] == "combobox"
    # JS 값 대입(fill_script)이 아니라 실제 클릭·글자 입력·Enter 로 보낸다
    assert not any("BROCCOLI_FILL" in e for e in sess.evals)
    assert sess.methods("Input.dispatchMouseEvent")
    assert [p["text"] for p in sess.methods("Input.insertText")] == list("someone@example.com")
    enters = [k for k in sess.methods("Input.dispatchKeyEvent") if k["key"] == "Enter"]
    assert [k["type"] for k in enters] == ["keyDown", "keyUp"]


def _settings(tmp_path):
    s = Settings(data_dir=tmp_path / "Broccoli", token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def _write_page(s: Settings, els: list[dict]) -> None:
    path = Path(s.data_dir) / "browser" / "fake_page.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    cfg = {
        "pages": {EXAMPLE: {"title": "메일 작성", "text": "메일 작성\n받는사람\n본문", "els": els}},
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 120, "y": 240, "w": 80, "h": 24, "hit": True},
    }
    path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def fake_browser(monkeypatch):
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield FAKE_BROWSER
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)


def test_browser_read_skips_repeat_on_same_screen_and_resets_after_action(fake_browser, tmp_path):
    s = _settings(tmp_path)
    _write_page(s, [_el("e1", "input", "받는사람", role="combobox", type="text", label="수신자 (받는사람)"),
                    _el("e2", "button", "편지쓰기")])
    ctx = ToolContext(settings=s, conn=None, run_id="run-A", blocked_domains=())
    out = get_tool("browser_open").handler({"url": EXAMPLE}, ctx)
    assert out["elements"]
    first = get_tool("browser_read").handler({"max_chars": 4000}, ctx)
    # v0.7.2: browser_open 결과도 캐시되므로 그 직후 읽기는 캐시를 돌려준다(중복 화면 읽기 차단)
    assert first["repeated"] is True and first["elements"]
    second = get_tool("browser_read").handler({"max_chars": 4000}, ctx)
    assert second["repeated"] is True and "같은 화면" in second["hint"]
    assert second["elements"] == first["elements"]
    # 다른 실행(턴)에서는 다시 읽는다
    ctx_b = ToolContext(settings=s, conn=None, run_id="run-B", blocked_domains=())
    other = get_tool("browser_read").handler({"max_chars": 4000}, ctx_b)
    assert other["repeated"] is False
    # 클릭 같은 조작 뒤에는 화면 변경 순번이 올라가 새로 읽는다.
    # v0.7.2: 클릭 결과에 이미 최신 화면이 들어 있으므로 그 직후 browser_read 는 캐시를 돌려준다(repeated=true).
    get_tool("browser_click").handler({"text": "편지쓰기"}, ctx_b)
    after_click = get_tool("browser_read").handler({"max_chars": 4000}, ctx_b)
    assert after_click["repeated"] is True and after_click["elements"]
    # 화면이 바뀌는 실제 이동 뒤에는 다시 읽는다
    get_tool("browser_open").handler({"url": EXAMPLE}, ctx_b)
    after_open = get_tool("browser_read").handler({"max_chars": 4000}, ctx_b)
    assert after_open["repeated"] is True  # open 결과를 캐시로 재사용
    # 클릭 뒤 다른 max_chars 로 읽어도 캐시에서 잘라 돌려준다(중복 화면 읽기 차단)
    get_tool("browser_click").handler({"text": "편지쓰기"}, ctx_b)
    cached_short = get_tool("browser_read").handler({"max_chars": 500}, ctx_b)
    assert cached_short["repeated"] is True and len(cached_short["text"]) <= 500
    # 도구 설명에도 반복 금지 안내가 있다
    assert "연속으로 다시 부르지 않는다" in get_tool("browser_read").description


# ══════════════════════════════════════════════════════════════
# 4) hangeul-gosu 제목 번호 중복 정리
# ══════════════════════════════════════════════════════════════
def test_gosu_strip_heading_number():
    engine_dir = str(ROOT / "src" / "broccoli" / "skills_bundled" / "hwpx-docs" / "gosu" / "engine")
    if engine_dir not in sys.path:
        sys.path.insert(0, engine_dir)
    import gosu  # noqa: E402

    assert gosu.strip_heading_number("I. 계약 당사자") == "계약 당사자"
    assert gosu.strip_heading_number("II. 계약 목적") == "계약 목적"
    assert gosu.strip_heading_number("Ⅰ. 추진 배경") == "추진 배경"
    assert gosu.strip_heading_number("1. 추진 배경") == "추진 배경"
    assert gosu.strip_heading_number("2) 일정") == "일정"
    assert gosu.strip_heading_number("① 개요") == "개요"
    assert gosu.strip_heading_number("가. 세부 조항") == "세부 조항"
    # 번호가 아닌 것·숫자로 시작하는 값은 그대로 둔다
    assert gosu.strip_heading_number("1.5% 금리 인상") == "1.5% 금리 인상"
    assert gosu.strip_heading_number("계약 당사자") == "계약 당사자"
    assert gosu.strip_heading_number("I.") == "I."


def test_gosu_markdown_section_deduplicates_number_badge(tmp_path):
    out = tmp_path / "계약서.hwpx"
    md = "# 서비스 계약서\n\n## I. 계약 당사자\n본문입니다.\n\n## II. 계약 목적\n본문입니다.\n\n## 3. 계약 기간\n본문입니다.\n"
    res = hwpx_engine.create_from_markdown(md, out, style="plain")
    assert res["check"]["fix"] == 0
    paras = [t for t in hwpx_engine.extract(out)["paragraphs"] if t]
    joined = "\n".join(paras)
    assert "1. 계약 당사자" in paras and "2. 계약 목적" in paras and "3. 계약 기간" in paras
    assert "I. 계약 당사자" not in joined and "II. 계약 목적" not in joined
    assert "1. I." not in joined


# ══════════════════════════════════════════════════════════════
# 5) 진행률 바 문구 순화 — 백엔드 plan_total + 프론트 문구
# ══════════════════════════════════════════════════════════════
def test_progress_plan_total_backend_and_frontend_text():
    web = ROOT / "src" / "broccoli" / "web"
    js = (web / "chat.js").read_text(encoding="utf-8")
    css = (web / "style.css").read_text(encoding="utf-8")
    # max_steps 를 진행률 분모로 쓰지 않는다 — 계획(plan_total)이 있을 때만 k/N · P%
    assert "progressState.total" not in js and "totalKnown" not in js
    assert "done + \"/\" + plan + \" · \" + pct + \"%\"" in js
    assert "(\"실행 중 · \" + Math.max(1, done) + \"단계\")" in js
    assert "resetProgress(last.run_id, st.plan_total)" in js
    assert "setProgressRun(res.run_id, res && res.plan_total)" in js
    assert 'progressOnStepStart(runId, data)' in js and "setProgressRun(runId, data && data.plan_total)" in js
    assert ".progress-fill.indeterminate" in css and "progress-flow" in css
    # 백엔드: step_start·실행 정보에 plan_total 을 싣는다(자율 목표일 때만 0보다 큼)
    r = (ROOT / "src" / "broccoli" / "core" / "runner.py").read_text(encoding="utf-8")
    assert 'plan_total = max_steps if cfg.get("goal_mode") else 0' in r
    assert '"plan_total": plan_total' in r
    api = (ROOT / "src" / "broccoli" / "api" / "routes_chat.py").read_text(encoding="utf-8")
    assert '"plan_total": (int(run["max_steps"] or 0) if bool(run.get("goal_mode")) else 0)' in api


def test_run_info_and_step_events_include_plan_total(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    _setup = setup_provider(client, auth, fake_llm, allowed_folders=[str(work)])
    sid = new_session(client, auth)
    fake_llm.script = [plan("respond", text="안녕하세요!")]
    r = post_message(client, auth, sid, content="안녕")
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed"
    # 일반 대화는 명시적 단계 계획이 없다 → plan_total 0 (화면은 '실행 중 · N단계')
    assert st["plan_total"] == 0


# ══════════════════════════════════════════════════════════════
# 6) 단순 텍스트 메모: 파일 탐색 생략 + 내부 도구 이름 순화 (가짜 LLM 통합)
# ══════════════════════════════════════════════════════════════
def test_plain_text_memo_skips_file_exploration_and_hides_tool_names(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    setup_provider(client, auth, fake_llm, allowed_folders=[str(work)])
    sid = new_session(client, auth)
    fake_llm.script = [
        plan("tool", tool="fs_list", args={"path": str(work)}),
        plan("respond", text="메모를 정리했어요. shell_exec 로 저장하지 않고 fs_read 없이 답했어요."),
    ]
    r = post_message(client, auth, sid, content="010-1234-5678, 990101-1234567 메모 정리해 줘")
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        assert not any(c["tool"] == "fs_list" for c in calls)  # 파일 탐색은 실행되지 않았다
        steps = repo.list_run_steps(conn, run_id)
        assert any("단순 텍스트 정리 요청" in (s.get("observation") or "") for s in steps)
        msgs = [m for m in repo.list_messages(conn, sid) if m["role"] == "assistant"]
        assert msgs and "shell_exec" not in msgs[-1]["content"] and "fs_read" not in msgs[-1]["content"]
        assert "터미널 명령 실행" in msgs[-1]["content"]
    finally:
        conn.close()


def test_second_turn_gets_previous_turn_digest_and_cache_guard(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "영수증.txt").write_text("GS25 7,080원 (생수 2개, 컵라면 1개, 도시락 1개)", encoding="utf-8")
    setup_provider(client, auth, fake_llm, allowed_folders=[str(work)])
    sid = new_session(client, auth)
    fake_llm.script = [
        plan("tool", tool="fs_read", args={"path": str(work / "영수증.txt")}),
        plan("respond", text="영수증에서 GS25 7,080원(3품목)을 확인했어요. 지출결의서로 만들까요?"),
        # 2턴: 이미 불러온 그룹(fs는 1턴의 fs_read 로 로드됨)을 다시 tool_load 해도 실행하지 않고 캐시 안내
        plan("tool", tool="tool_load", args={"group": "fs"}),
        plan("respond", text="좋아요. 확인한 영수증 내용으로 바로 이어서 만들게요."),
    ]
    r1 = post_message(client, auth, sid, content="영수증 읽고 정리해 줘")
    assert r1.status_code == 200, r1.text
    st1 = wait_run(client, auth, r1.json()["run_id"])
    assert st1["status"] == "completed", st1

    calls_before = len(fake_llm.requests)
    r2 = post_message(client, auth, sid, content="네")
    assert r2.status_code == 200, r2.text
    run2 = r2.json()["run_id"]
    st2 = wait_run(client, auth, run2)
    assert st2["status"] == "completed", st2
    # 2턴 첫 LLM 요청의 시스템 프롬프트에 직전 턴 요약·캐시·긍정 응답 해석이 들어 있다
    reqs = fake_llm.requests[calls_before:]
    sys_texts = [json.dumps(payload, ensure_ascii=False) for _m, _p, payload in reqs if payload]
    joined = "\n".join(sys_texts)
    assert "직전 턴 이어받기" in joined and "GS25 7,080" in joined
    assert "이 대화에서 이미 확인한 것" in joined and "fs" in joined
    assert "짧은 긍정 응답" in joined
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run2)
        assert not any(c["tool"] == "tool_load" for c in calls)  # 세션 캐시 가드가 실행을 막았다
        steps = repo.list_run_steps(conn, run2)
        assert any("이미 불러온 도구 그룹" in (s.get("observation") or "") for s in steps)
    finally:
        conn.close()
