"""v0.7.0 파트 A3 — browser_type 리치 에디터(contenteditable / role=textbox / aria-label) 지원."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import browser as B
from broccoli.core import policy
from broccoli.db.migrate import init_db
from broccoli.tools import ToolContext, ToolError, get_tool
from broccoli.tools import browser as TB

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
EXAMPLE = "https://example.com/"


@pytest.fixture(autouse=True)
def _clean_browser_state(monkeypatch):
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)


@pytest.fixture
def fake_browser(monkeypatch):
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    return FAKE_BROWSER


# ── 1. 고정 스크립트 계약 ────────────────────────────────────
def test_snapshot_script_collects_rich_editors_with_dedupe_and_cap():
    js = B.SNAPSHOT_SCRIPT
    assert "/*BROCCOLI_SNAPSHOT*/" in js
    assert '[contenteditable]' in js and '[role="textbox"]' in js
    assert "contenteditable" in js
    # contenteditable="" / "true" / "plaintext-only" 모두 허용하고 false 만 제외
    assert "String(ce).toLowerCase() !== 'false'" in js
    assert "role') || '').toLowerCase() === 'textbox'" in js
    # 같은 요소가 두 선택자에 걸려도 한 번만 (identity dedupe) · 상한 80 유지
    assert "vis.indexOf(el) === -1" in js
    assert "80" in js and "vis.length < 80" in js
    # v0.7.1: 입력칸(fieldSel — input·contenteditable·combobox·textbox)을 먼저, 그다음 클릭 요소(sel)를 모은다
    # (Gmail 작성창처럼 DOM 뒤쪽에 붙는 입력칸이 80개 상한에 밀리지 않게)
    assert "querySelectorAll(fieldSel)" in js and "[role=\"combobox\"]" in js
    assert js.index("querySelectorAll(fieldSel)") < js.index("querySelectorAll(sel)")
    assert "isUsableField" in js and "alias" in js and "받는사람" in js
    # 리치 에디터도 민감 힌트 검사 대상
    assert "tag === 'input' || editable" in js
    assert "password|passwd|비밀번호|카드|card|cvc|cvv|주민|계좌|인증번호|otp" in js
    # 반환 필드(기존 호환 + 리치 메타)
    for field in ("ref", "tag", "role", "type", "text", "placeholder", "href", "disabled", "sensitive",
                  "editable", "contenteditable", "label"):
        assert f"{field}:" in js
    assert "el.getAttribute('aria-label')" in js


def test_rich_scripts_markers_and_index():
    focus = B.rich_focus_script(4)
    read = B.rich_readback_script(4)
    assert "/*BROCCOLI_RICHFOCUS:4*/" in focus and "__broccoliEls[4]" in focus
    assert "/*BROCCOLI_RICHREAD:4*/" in read and "__broccoliEls[4]" in read
    assert "dispatchMouseEvent" not in focus  # 좌표 계산까지만, 실제 클릭은 CDP
    assert "el.__brocInput" in focus and "el.__brocInput" in read
    assert "password|passwd|비밀번호" in focus
    assert "rich:rich" in focus and "before:before" in focus


# ── 2. find_target 확장 매칭 ────────────────────────────────
def _el(ref, tag="div", text="", **kw):
    base = {"ref": ref, "tag": tag, "role": "", "type": "", "text": text, "placeholder": "",
            "href": "", "disabled": False, "sensitive": False, "editable": False,
            "contenteditable": "", "label": ""}
    base.update(kw)
    return base


def test_find_target_matches_placeholder_label_and_role():
    els = [
        _el("e1", "div", "", role="textbox", editable=True, contenteditable="true",
            placeholder="메시지 입력", label="메시지 본문"),
        _el("e2", "div", "받는사람", role="combobox", editable=False, label="받는사람"),
    ]
    assert TB.find_target(els, None, "메시지 입력")[0] == 0
    assert TB.find_target(els, None, "메시지 본문")[0] == 0
    assert TB.find_target(els, None, "textbox")[0] == 0
    assert TB.find_target(els, None, "받는사람")[0] == 1
    assert TB.find_target(els, "e2")[0] == 1


# ── 3. type_text 리치 분기 (CDP 호출 단위 검증) ──────────────
class _StubSession:
    def __init__(self, *, probe=None, read=None, fill=None):
        self.calls: list[tuple[str, dict]] = []
        self.evals: list[str] = []
        self.probe = probe if probe is not None else {
            "ok": True, "rich": True, "tag": "div", "role": "textbox",
            "x": 200, "y": 300, "w": 400, "h": 30, "hit": True, "before": 0,
        }
        self.read = read if read is not None else {"ok": True, "len": 0, "inputs": 5}
        self.fill = fill if fill is not None else {"ok": True, "tag": "input", "type": "text"}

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
            return json.dumps(self.fill)
        return ""

    def methods(self, name):
        return [params for method, params in self.calls if method == name]


def _manager(sess: _StubSession) -> B.BrowserManager:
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
    return m


def test_type_text_rich_clicks_types_char_by_char_and_verifies():
    sess = _StubSession(read={"ok": True, "len": 5, "inputs": 5})
    meta = _manager(sess).type_text(2, "hello", clear=True, submit=False)
    assert meta["rich"] is True and meta["verified"] is True and meta["chars"] == 5
    assert meta["tag"] == "div" and meta["role"] == "textbox"
    # 요소 중앙 실제 마우스 클릭
    mouse = [(p["type"], p["x"], p["y"]) for p in sess.methods("Input.dispatchMouseEvent")]
    assert mouse == [("mouseMoved", 200, 300), ("mousePressed", 200, 300), ("mouseReleased", 200, 300)]
    # clear=true: Ctrl+A → Backspace (실제 키 이벤트)
    keys = sess.methods("Input.dispatchKeyEvent")
    assert keys[0]["key"] == "a" and keys[0]["code"] == "KeyA" and keys[0]["modifiers"] == 2
    assert keys[0]["type"] == "keyDown" and keys[1]["type"] == "keyUp"
    assert keys[2]["key"] == "Backspace" and keys[2]["type"] == "keyDown"
    # 문자 단위 Input.insertText
    inserts = [p["text"] for p in sess.methods("Input.insertText")]
    assert inserts == ["h", "e", "l", "l", "o"]
    # fill_script 경로는 타지 않는다
    assert not any("BROCCOLI_FILL" in e for e in sess.evals)
    assert any("BROCCOLI_RICHREAD" in e for e in sess.evals)
    # Enter 는 submit=false 라 보내지 않는다
    assert not any(p["key"] == "Enter" for p in keys)


def test_type_text_rich_submit_sends_real_enter_for_chip():
    sess = _StubSession(probe={
        "ok": True, "rich": True, "tag": "div", "role": "textbox",
        "x": 50, "y": 60, "w": 100, "h": 20, "hit": True, "before": 0,
    }, read={"ok": True, "len": 7, "inputs": 7})
    meta = _manager(sess).type_text(0, "a@b.com", clear=True, submit=True)
    assert meta["rich"] is True and meta["verified"] is True
    keys = sess.methods("Input.dispatchKeyEvent")
    enters = [k for k in keys if k["key"] == "Enter"]
    assert [k["type"] for k in enters] == ["keyDown", "keyUp"]
    assert enters[0]["windowsVirtualKeyCode"] == 13 and enters[0]["text"] == "\r"
    assert keys.index(enters[0]) > keys.index(next(k for k in keys if k["key"] == "Backspace"))
    assert [p["text"] for p in sess.methods("Input.insertText")] == list("a@b.com")


def test_type_text_rich_clear_false_moves_caret_to_end_and_appends():
    sess = _StubSession(probe={
        "ok": True, "rich": True, "tag": "div", "role": "textbox",
        "x": 10, "y": 20, "w": 100, "h": 20, "hit": True, "before": 5,
    }, read={"ok": True, "len": 8, "inputs": 3})
    meta = _manager(sess).type_text(1, "abc", clear=False, submit=False)
    assert meta["rich"] is True and meta["clear"] is False and meta["verified"] is True
    keys = sess.methods("Input.dispatchKeyEvent")
    assert keys[0]["key"] == "End" and keys[0]["modifiers"] == 2
    assert not any(k["key"] == "a" and k.get("modifiers") == 2 for k in keys)
    assert not any(k["key"] == "Backspace" for k in keys)
    assert [p["text"] for p in sess.methods("Input.insertText")] == ["a", "b", "c"]


def test_type_text_rich_newline_uses_enter_key_events():
    sess = _StubSession(read={"ok": True, "len": 3, "inputs": 2})
    _manager(sess).type_text(0, "a\nb", clear=True, submit=False)
    inserts = [p["text"] for p in sess.methods("Input.insertText")]
    assert inserts == ["a", "b"]
    enters = [k for k in sess.methods("Input.dispatchKeyEvent") if k["key"] == "Enter"]
    assert [k["type"] for k in enters] == ["keyDown", "keyUp"]


def test_type_text_rich_sensitive_probe_refused_before_any_input():
    sess = _StubSession(probe={"ok": False, "err": "sensitive"})
    with pytest.raises(B.BrowserError) as err:
        _manager(sess).type_text(3, "secret", clear=True, submit=False)
    assert err.value.kind == "sensitive" and "민감한 입력칸" in err.value.message
    assert not sess.methods("Input.insertText")
    assert not sess.methods("Input.dispatchMouseEvent")
    assert not sess.methods("Input.dispatchKeyEvent")


def test_type_text_rich_verification_failure_raises_takeover_hint():
    sess = _StubSession(read={"ok": True, "len": 0, "inputs": 0})
    with pytest.raises(B.BrowserError) as err:
        _manager(sess).type_text(0, "hello", clear=False, submit=False)
    assert err.value.kind == "permanent"
    assert "browser_takeover" in err.value.message and "반영되지 않았" in err.value.message


def test_type_text_rich_hit_false_skips_mouse_click_but_still_types():
    sess = _StubSession(probe={
        "ok": True, "rich": True, "tag": "div", "role": "textbox",
        "x": 10, "y": 20, "w": 100, "h": 20, "hit": False, "before": 0,
    }, read={"ok": True, "len": 1, "inputs": 1})
    meta = _manager(sess).type_text(0, "x", clear=True, submit=False)
    assert meta["rich"] is True
    assert not sess.methods("Input.dispatchMouseEvent")
    assert [p["text"] for p in sess.methods("Input.insertText")] == ["x"]


def test_type_text_standard_input_path_unchanged():
    sess = _StubSession(probe={
        "ok": True, "rich": False, "tag": "input", "role": "", "x": 0, "y": 0,
        "w": 10, "h": 10, "hit": True, "before": 0,
    }, fill={"ok": True, "tag": "input", "type": "text"})
    meta = _manager(sess).type_text(1, "octocat", clear=True, submit=True)
    assert meta["rich"] is False and meta["verified"] is True and meta["chars"] == 7
    assert any("BROCCOLI_FILL" in e for e in sess.evals)
    assert not sess.methods("Input.insertText")
    enters = [k for k in sess.methods("Input.dispatchKeyEvent") if k["key"] == "Enter"]
    assert [k["type"] for k in enters] == ["keyDown", "keyUp"]


# ── 4. browser_type 도구: 리치 메타 반환 · 민감 거부 ─────────
def _settings(tmp_path) -> Settings:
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


def test_browser_type_returns_rich_metadata_and_hides_value(fake_browser, tmp_path, monkeypatch):
    s = _settings(tmp_path)
    els = [
        _el("e1", "div", "", role="textbox", editable=True, contenteditable="true",
            label="메시지 본문", placeholder="메시지 입력"),
        _el("e2", "div", "(민감 입력칸)", role="textbox", editable=True, contenteditable="true",
            sensitive=True, label="비밀번호"),
    ]
    _write_page(s, els)
    seen = []

    def fake_type(self, idx, value, *, clear=True, submit=False):
        seen.append((idx, value, clear, submit))
        return {"ok": True, "rich": True, "verified": True, "tag": "div", "role": "textbox",
                "chars": len(value), "clear": bool(clear)}

    monkeypatch.setattr(B.BrowserManager, "type_text", fake_type)
    ctx = ToolContext(settings=s, conn=None, run_id="", blocked_domains=())
    get_tool("browser_open").handler({"url": EXAMPLE}, ctx)
    out = get_tool("browser_type").handler({"ref": "e1", "value": "안녕하세요", "submit": True}, ctx)
    assert out["typed"]["rich"] is True and out["typed"]["verified"] is True
    assert out["typed"]["chars"] == 5 and out["typed"]["tag"] == "div"
    assert out["submitted"] is True
    assert seen == [(0, "안녕하세요", True, True)]
    assert "안녕하세요" not in json.dumps(out, ensure_ascii=False)
    # 민감 표시된 리치 에디터는 type_text 자체를 부르지 않고 거부
    with pytest.raises(ToolError) as err:
        get_tool("browser_type").handler({"ref": "e2", "value": "hunter2"}, ctx)
    assert err.value.error_class == "policy" and "민감한 입력칸" in err.value.message
    assert len(seen) == 1


def test_browser_type_description_mentions_rich_editors_and_chip_enter():
    desc = get_tool("browser_type").description
    assert "contenteditable" in desc and "textbox" in desc and "aria-label" in desc
    assert "Gmail" in desc and "받는사람" in desc and "Notion" in desc and "Slack" in desc
    assert "Enter" in desc and "확정" in desc
    assert "민감" in desc and "browser_takeover" in desc
