"""v0.5.6 — 휴대폰 2단계 인증 대기(세션 유지) · 조작 요청 카드 replay 방지 · browser_open 브라우저 명시."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import browser as B, policy, prompts, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.tools import ToolContext, ToolError, browser as TB, get_tool, validate_args

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
TERMINAL = ("completed", "failed", "canceled")
EXAMPLE = "https://example.com/"
TWOFA = "https://nid.naver.com/login"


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


def _settings(tmp_path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli", token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def _browser_dir(s: Settings) -> Path:
    return Path(s.data_dir) / "browser"


def _pages() -> dict:
    return {
        "pages": {
            EXAMPLE: {"title": "Example Domain", "text": "Example Domain", "els": []},
            TWOFA: {
                "title": "로그인 : 네이버",
                "text": ("네이버 2단계 인증\n휴대폰(다른 기기)에서 2단계 인증 알림을 승인해 주세요.\n"
                         "네이버 앱에서 로그인 승인을 눌러 주세요."),
                "els": [],
            },
        },
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 0, "y": 0, "w": 80, "h": 24, "hit": True},
    }


def _write_page(s: Settings) -> None:
    path = _browser_dir(s) / "fake_page.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_pages(), ensure_ascii=False), encoding="utf-8")


def _fake_state(s: Settings) -> dict:
    try:
        return json.loads((_browser_dir(s) / "fake_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ctx(s: Settings, *, conn=None, run_id: str = "") -> ToolContext:
    return ToolContext(settings=s, conn=conn, run_id=run_id, blocked_domains=())


def _call(name: str, args: dict, ctx: ToolContext):
    return get_tool(name).handler(args, ctx)


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup_provider(client, auth, fake_llm, **extra):
    payload = {"llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
               "llm.primary_model": {"provider": "custom", "model": "fake/model-a"}}
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _start(client, auth) -> str:
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "네이버 로그인해 줘"})
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=15.0):
    deadline = time.time() + timeout
    st = None
    while time.time() < deadline:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st.get("status") in statuses:
            return st
        time.sleep(0.04)
    return st


def _events(settings, run_id, etype):
    conn = connect(settings.db_path)
    try:
        rows = conn.execute("SELECT id, payload_json FROM run_events WHERE run_id = ? AND type = ? ORDER BY id",
                            (run_id, etype)).fetchall()
        return [(int(r["id"]), json.loads(r["payload_json"] or "{}")) for r in rows]
    finally:
        conn.close()


def test_two_factor_detection_patterns():
    assert TB.is_two_factor_wait_page(TWOFA, "로그인 : 네이버",
                                      "네이버 앱에서 로그인 승인을 눌러 주세요")
    assert TB.is_two_factor_wait_page("https://accounts.example/verify", "", "2단계 인증을 완료해 주세요")
    assert TB.is_two_factor_wait_page("", "", "휴대폰 알림을 승인해 주세요")
    assert not TB.is_two_factor_wait_page("https://github.com/login", "Sign in to GitHub",
                                          "Username or email address Password Sign in")


def test_takeover_on_2fa_keeps_background_session(fake_browser, tmp_path):
    s = _settings(tmp_path)
    _write_page(s)
    conn = connect(s.db_path)
    try:
        sess = repo.create_session(conn, "2fa")
        run = repo.create_run(conn, sess["id"], "네이버 로그인")
        ctx = _ctx(s, conn=conn, run_id=run["id"])
        _call("browser_open", {"url": TWOFA}, ctx)
        m = B.manager_for(s)
        assert m is not None and m.running and m.headless is True
        launches_before = len(_fake_state(s)["launches"])
        navs_before = len(_fake_state(s)["navigations"])
        out = _call("browser_takeover", {"reason": "2단계 인증이 필요해요", "expect": "인증해 주세요"}, ctx)
        assert out["waiting"] is True and out["kind"] == "browser_takeover_2fa" and out["two_factor"] is True
        assert "휴대폰(다른 기기)에서 2단계 인증 알림을 승인한 뒤" in out["expect"]
        # 브라우저를 닫거나 새 창(헤드풀)을 띄우거나 페이지를 새로고침하지 않는다
        state = _fake_state(s)
        assert m.running and m.headless is True and m.keep_headful is False
        assert len(state["launches"]) == launches_before
        assert len(state["navigations"]) == navs_before
        # 2단계 인증 대기 중 같은 사이트 재오픈/새로고침은 차단하고 대기 카드로 안내
        with pytest.raises(ToolError) as err:
            _call("browser_open", {"url": TWOFA}, ctx)
        assert err.value.error_class == "policy" and "2단계 인증 대기 중" in err.value.message
        # 같은 세션에서 이어 읽기 가능
        again = _call("browser_read", {}, ctx)
        assert again["url"] == TWOFA
        assert len(_fake_state(s)["launches"]) == launches_before
    finally:
        conn.close()
        if B.manager_for(s) is not None:
            B.manager_for(s).stop()


def test_simple_auth_page_uses_headful_takeover_and_no_same_host_block(fake_browser, tmp_path):
    """v0.6.2(B1): 간편인증 입력 팝업은 2FA 대기 카드가 아니라 실제 PC 브라우저 창(browser_takeover)으로 안내."""
    s = _settings(tmp_path)
    wetax = "https://www.wetax.go.kr/login"
    pages = _pages()
    pages["pages"][wetax] = {
        "title": "위택스 로그인",
        "text": "로그인 수단 선택\n간편인증\n휴대폰 인증\n간편인증으로 로그인",
        "els": [],
    }
    path = _browser_dir(s) / "fake_page.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    conn = connect(s.db_path)
    try:
        sess = repo.create_session(conn, "wetax")
        run = repo.create_run(conn, sess["id"], "위택스 로그인")
        ctx = _ctx(s, conn=conn, run_id=run["id"])
        _call("browser_open", {"url": wetax}, ctx)
        m = B.manager_for(s)
        assert m is not None and m.running and m.headless is True
        assert TB.is_two_factor_wait_page(wetax, "위택스 로그인", pages["pages"][wetax]["text"]) is False
        out = _call("browser_takeover", {"reason": "간편인증을 골라 주세요", "expect": "간편인증을 누르고 인증을 마쳐 주세요"}, ctx)
        assert out["waiting"] is True
        assert out.get("two_factor") is not True and out.get("kind") != "browser_takeover_2fa"
        assert out["reason"] == "간편인증을 골라 주세요"
        assert out["expect"] == "간편인증을 누르고 인증을 마쳐 주세요"
        # 실제 PC 브라우저 창(헤드풀)을 연다
        assert m.running and m.headless is False
        assert any(x["headless"] is False for x in _fake_state(s)["launches"])
        # 같은 사이트를 다시 열어도 2단계 인증 대기 차단에 걸리지 않는다
        again = _call("browser_open", {"url": wetax}, ctx)
        assert again["url"] == wetax
    finally:
        conn.close()
        if B.manager_for(s) is not None:
            B.manager_for(s).stop()


def test_runner_2fa_wait_card_and_resume_same_session(client, auth, fake_llm, settings, fake_browser):
    _write_page(settings)
    _setup_provider(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="browser_open", args={"url": TWOFA}, thought="열기"),
        _plan("tool", tool="browser_takeover", args={"reason": "휴대폰 2단계 인증이 필요해요",
                                                     "expect": "휴대폰에서 승인"}, thought="2FA 대기"),
        _plan("tool", tool="browser_read", args={}, thought="인증 후 읽기"),
        _plan("respond", text="2단계 인증 뒤 페이지를 확인했어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, ("waiting_input",) + TERMINAL)
    assert st["status"] == "waiting_input"
    assert "2단계 인증 알림을 승인한 뒤" in st["pending_question"]
    events = _events(settings, run_id, "browser_takeover")
    assert len(events) == 1
    ev_id, ev = events[0]
    assert ev["kind"] == "browser_takeover_2fa" and ev["two_factor"] is True
    assert "인증 완료 · 계속 진행" in ev["expect"]
    # 카드 replay 필터 메타: 현재 대기 중 입력 카드 이벤트 ID 가 내려온다
    assert st["pending_input_kind"] == "browser_takeover"
    assert st["pending_input_event_id"] == ev_id and st["last_event_id"] >= ev_id
    # 헤드리스 세션 하나만 떴고 헤드풀 창은 뜨지 않았다
    assert [x["headless"] for x in _fake_state(settings)["launches"]] == [True]
    r = client.post(f"/api/runs/{run_id}/input", headers=auth,
                    json={"answer": "휴대폰에서 2단계 인증을 승인했어요. 계속 진행해 주세요."})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id)
    assert done["status"] == "completed"
    assert [x["headless"] for x in _fake_state(settings)["launches"]] == [True]  # 세션 그대로 유지
    assert done["pending_input_event_id"] == 0
    # 이어서 진행 관찰 문구가 모델에 전달됐다
    conn = connect(settings.db_path)
    try:
        rows = conn.execute("SELECT observation FROM run_steps WHERE run_id = ?", (run_id,)).fetchall()
        assert any("2단계 인증 알림을 승인했다고 확인" in (r["observation"] or "") for r in rows)
    finally:
        conn.close()
    steps = _events(settings, run_id, "step")
    assert any(d.get("tool") == "browser_read" and d.get("ok") for _, d in steps)


def test_browser_open_explicit_chrome_overrides_default_and_running_edge(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "browser.default_browser", "edge")
    finally:
        conn.close()
    monkeypatch.delenv("BROCCOLI_BROWSER_PATH", raising=False)
    monkeypatch.setattr(B, "_windows_process_rows_powershell", lambda: [])
    bin_dir = Path(settings.data_dir) / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    edge = bin_dir / "msedge.exe"
    chrome = bin_dir / "chrome.exe"
    edge.write_bytes(b"")
    chrome.write_bytes(b"")
    monkeypatch.setattr(B, "_browser_candidates", lambda: [str(edge), str(chrome)])
    launched: list[str] = []

    def fake_launch_command(exe: str):
        launched.append(str(exe))
        return [sys.executable, str(FAKE_BROWSER)]

    monkeypatch.setattr(B, "launch_command", fake_launch_command)
    m = B.BrowserManager(settings.data_dir, launch_timeout_s=8.0)
    try:
        m.ensure(headless=True)
        assert m.running and m._binary == str(edge) and launched[-1] == str(edge)
        # Edge 가 떠 있는 상태에서 Chrome 을 명시하면 Edge 세션을 닫고 Chrome 으로 연다
        m.ensure(headless=True, browser="chrome")
        assert m.running and m.headless is True
        assert m._binary == str(chrome) and launched[-1] == str(chrome)
        assert len(launched) >= 2
        # Chrome 이 떠 있는 상태에서 chrome 재요청은 새로 띄우지 않는다
        n = len(launched)
        m.ensure(headless=True, browser="chrome")
        assert len(launched) == n
    finally:
        m.stop()
        B.reset_registry_for_tests()


def test_browser_open_tool_schema_and_prompt_guards():
    spec = get_tool("browser_open")
    props = spec.input_schema["properties"]
    assert props["browser"]["enum"] == ["auto", "edge", "chrome"]
    assert validate_args(spec, {"url": EXAMPLE, "browser": "chrome"}) == []
    assert validate_args(spec, {"url": EXAMPLE, "browser": "firefox"})  # enum 위반
    for needle in (
        "사용자가 크롬·엣지 등 특정 브라우저를 명시하면 browser_open의 browser 인자",
        "휴대폰(다른 기기) 앱 승인형 2단계 인증 화면",
        "휴대폰(다른 기기)에서 2단계 인증 알림을 승인한 뒤 [인증 완료 · 계속 진행]을 눌러 주세요",
    ):
        assert needle in prompts.HARD_RULES, needle
    tool_text = (ROOT / "src/broccoli/tools/browser.py").read_text(encoding="utf-8")
    assert "m.ensure(headless=True, browser=wanted or None)" in tool_text
    assert "browser_takeover_2fa" in tool_text and "TWO_FACTOR_WAIT_TEXT" in tool_text


def test_frontend_2fa_card_and_stale_takeover_guards(client):
    chat = client.get("/chat.js").text.replace("\r\n", "\n")
    assert "휴대폰(다른 기기)에서 2단계 인증 알림을 승인한 뒤 [인증 완료 · 계속 진행]을 눌러 주세요" in chat
    assert "인증 완료 · 계속 진행" in chat and "휴대폰에서 2단계 인증을 승인해 주세요" in chat
    assert "TAKEOVER_2FA_ANSWER" in chat and "takeover-2fa" in chat
    # 지난 조작 요청 카드 replay 차단
    assert "var handledInputCards = {};" in chat
    assert "function isReplayedInputCard(eventId)" in chat
    assert "run.replayCutoff = Number(st.last_event_id || 0);" in chat
    assert 'st.status === "waiting_input" ? Number(st.pending_input_event_id || 0) : 0' in chat
    assert 'if (isReplayedInputCard(eventId)) return;' in chat
    assert "function showTakeoverCard(data, runId, eventId)" in chat
    assert 'card.setAttribute("data-takeover-event", String(eventId));' in chat
    assert "markInputCardHandled(eventId);" in chat
