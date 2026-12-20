"""v0.5.2 P1 — AI 비노출 보안 로그인 카드 · DPAPI 금고 입력(browser_fill_secret) · 가드레일 3종."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import browser as B
from broccoli.core import browser_login, browser_session, policy
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.secrets.vault import Vault
from broccoli.tools import ToolContext, ToolError, get_tool

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
TERMINAL = ("completed", "failed", "canceled")
NAVER = "https://mail.naver.com/"
OTHER = "https://example.com/"
SECRET_PW = "S3cr3t-Pass-0529!"
SECRET_ID = "user0529@naver.example"


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    B.reset_registry_for_tests()
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield
    B.reset_registry_for_tests()


@pytest.fixture
def fake_browser(monkeypatch):
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    return FAKE_BROWSER


def _el(ref, tag="button", text="", **kw) -> dict:
    base = {"ref": ref, "tag": tag, "role": "", "type": "", "text": text, "placeholder": "", "href": "",
            "disabled": False, "sensitive": False}
    base.update(kw)
    return base


def _write_page(s: Settings, **over) -> None:
    cfg = {
        "pages": {
            NAVER: {"title": "네이버 메일", "text": "네이버 메일\n아이디\n비밀번호\n로그인",
                    "els": [_el("e1", "input", "아이디", type="text", placeholder="아이디"),
                            _el("e2", "input", "(민감 입력칸)", type="password", sensitive=True),
                            _el("e3", "button", "로그인", type="submit")]},
            OTHER: {"title": "Example Domain", "text": "Example Domain", "els": []},
        },
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 10, "y": 10, "w": 10, "h": 10, "hit": True},
    }
    cfg.update(over)
    d = Path(s.data_dir) / "browser"
    d.mkdir(parents=True, exist_ok=True)
    (d / "fake_page.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


def _state(s: Settings) -> dict:
    try:
        return json.loads((Path(s.data_dir) / "browser" / "fake_state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ctx(s: Settings, conn=None, run_id: str = "") -> ToolContext:
    return ToolContext(settings=s, conn=conn, run_id=run_id)


def _call(name: str, args: dict, ctx: ToolContext):
    return get_tool(name).handler(args, ctx)


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _events(s: Settings, run_id: str, etype: str) -> list[dict]:
    conn = connect(s.db_path)
    try:
        return [json.loads(r["payload_json"]) for r in conn.execute(
            "SELECT payload_json FROM run_events WHERE run_id=? AND type=? ORDER BY id", (run_id, etype)).fetchall()]
    finally:
        conn.close()


def _wait_event(s: Settings, run_id: str, etype: str, timeout: float = 4.0) -> list[dict]:
    end = time.time() + timeout
    while time.time() < end:
        ev = _events(s, run_id, etype)
        if ev:
            return ev
        time.sleep(0.04)
    return []


def _wait(client, auth, run_id, statuses=TERMINAL, timeout: float = 15.0):
    end = time.time() + timeout
    st = None
    while time.time() < end:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st.get("status") in statuses:
            return st
        time.sleep(0.04)
    return st


def _setup_provider(client, auth, fake_llm, **extra):
    payload = {"llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
               "llm.primary_model": {"provider": "custom", "model": "fake/model-a"}}
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _start(client, auth, text="네이버 메일 로그인해 줘") -> str:
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text})
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def _db_text(settings: Settings) -> str:
    """DB 모든 테이블에서 평문 비밀번호·아이디가 보이는지 검사용(문자열 덤프)."""
    conn = connect(settings.db_path)
    try:
        tables = [r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        chunks = []
        for t in tables:
            if t.startswith("sqlite_"):
                continue
            for row in conn.execute(f"SELECT * FROM {t}").fetchall():
                chunks.append(json.dumps([row[k] for k in row.keys()], ensure_ascii=False, default=str))
        return "\n".join(chunks)
    finally:
        conn.close()


# ── 1. 금고 저장(DPAPI) ─────────────────────────────────────────
def test_browser_login_store_is_dpapi_encrypted_and_never_plaintext(settings):
    data_dir = settings.data_dir
    assert browser_login.normalize_host("https://Mail.Naver.com:443/mail?x=1#hp") == "mail.naver.com"
    assert browser_login.normalize_host("mail.naver.com") == "mail.naver.com"
    assert browser_login.normalize_host("MAIL.NAVER.COM.") == "mail.naver.com"
    for bad in ("", "file:///c:/x", "ftp://a.com/", "javascript:alert(1)", "https://", "bad host!"):
        with pytest.raises(browser_login.LoginError):
            browser_login.normalize_host(bad)
    res = browser_login.save_login(data_dir, "mail.naver.com", SECRET_ID, SECRET_PW)
    assert res == {"host": "mail.naver.com", "has_username": True, "has_password": True}
    raw = (data_dir / "vault.dat").read_text(encoding="utf-8")
    assert SECRET_PW not in raw and SECRET_ID not in raw        # DPAPI 암호문만 저장
    assert "browser.login.mail.naver.com" in Vault(data_dir / "vault.dat").names()
    creds = browser_login.get_login(data_dir, "mail.naver.com")
    assert creds == {"username": SECRET_ID, "password": SECRET_PW}
    assert browser_login.has_login(data_dir, "mail.naver.com") is True
    assert browser_login.saved_hosts(data_dir) == ["mail.naver.com"]
    assert browser_login.get_login(data_dir, "other.com") is None
    assert browser_login.delete_login(data_dir, "mail.naver.com") is True
    assert browser_login.has_login(data_dir, "mail.naver.com") is False
    browser_login.save_login(data_dir, "a.example.com", "u", "p")
    browser_login.save_login(data_dir, "b.example.com", "u", "p")
    assert browser_login.clear_all(data_dir) == 2 and browser_login.saved_hosts(data_dir) == []
    with pytest.raises(browser_login.LoginError):
        browser_login.save_login(data_dir, "mail.naver.com", "", "")


# ── 2. API — 값 비노출·앱 엔드포인트 ───────────────────────────────
def test_login_api_stores_secret_only_in_vault_and_never_echoes(settings, client, auth):
    r = client.post("/api/browser/login", headers=auth,
                    json={"site": "mail.naver.com", "username": SECRET_ID, "password": SECRET_PW})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body == {"ok": True, "host": "mail.naver.com", "has_username": True, "has_password": True}
    assert SECRET_PW not in r.text and SECRET_ID not in r.text         # 응답에 값 없음
    assert browser_login.get_login(settings.data_dir, "mail.naver.com")["password"] == SECRET_PW
    raw = (settings.data_dir / "vault.dat").read_text(encoding="utf-8")
    assert SECRET_PW not in raw and SECRET_ID not in raw
    assert SECRET_PW not in _db_text(settings)                           # 대화·이벤트·도구 기록 어디에도 없음
    m = B.manager_for(settings)
    assert m is not None and m.has_login_consent("mail.naver.com") is True   # 같은 턴 fill_secret 자동 허용 근거
    st = client.get("/api/browser/login/status", headers=auth, params={"site": "mail.naver.com"}).json()
    assert st == {"site": "mail.naver.com", "saved": True, "has_username": True, "has_password": True}
    status = client.get("/api/browser/status", headers=auth).json()
    assert status["saved_login_hosts"] == ["mail.naver.com"]
    assert SECRET_PW not in json.dumps(status, ensure_ascii=False)
    # 검증 오류
    assert client.post("/api/browser/login", headers=auth, json={"site": "mail.naver.com", "password": ""}).status_code == 422
    assert client.post("/api/browser/login", headers=auth, json={"site": "ftp://x/", "password": "a"}).status_code == 422
    assert client.get("/api/browser/login/status", headers=auth, params={"site": "bad host"}).status_code == 422
    # 기억하기 / 이번만
    r = client.post("/api/browser/remember", headers=auth, json={"host": "mail.naver.com", "remember": True})
    assert r.status_code == 200 and r.json()["remembered_hosts"] == ["mail.naver.com"]
    r = client.post("/api/browser/forget", headers=auth, json={"host": "mail.naver.com"})
    assert r.status_code == 200 and r.json()["login_deleted"] is True and r.json()["remembered_hosts"] == []
    assert browser_login.has_login(settings.data_dir, "mail.naver.com") is False
    assert "mail.naver.com" in browser_session.skipped_hosts(settings.data_dir)


def test_remember_api_snapshots_session_and_reset_clears_everything(settings, client, auth, fake_browser, monkeypatch):
    _write_page(settings)
    browser_login.save_login(settings.data_dir, "mail.naver.com", SECRET_ID, SECRET_PW)
    browser_session.remember_host(settings.data_dir, "mail.naver.com")
    Vault(settings.data_dir / "vault.dat").set(browser_session.COOKIES_KEY, json.dumps(
        {"v": 1, "cookies": [{"name": "NID_AUT", "value": "v", "domain": ".naver.com", "path": "/"}]}))
    r = client.post("/api/browser/reset", headers=auth)
    assert r.status_code == 200 and r.json()["logins_cleared"] == 1
    assert browser_login.saved_hosts(settings.data_dir) == []
    assert browser_session.has_saved(settings.data_dir) is False
    assert browser_session.remembered_hosts(settings.data_dir) == []
    assert not (settings.data_dir / "browser").exists()


# ── 3. browser_fill_secret — 도메인 정확 일치·직접 입력·비노출 ────────
def test_fill_secret_blocks_domain_mismatch_then_fills_on_exact_host(fake_browser, tmp_path):
    s = Settings(data_dir=tmp_path / "Broccoli", token="t-login-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    _write_page(s)
    browser_login.save_login(s.data_dir, "mail.naver.com", SECRET_ID, SECRET_PW)
    conn = connect(s.db_path)
    try:
        sess = repo.create_session(conn, "로그인")
        run = repo.create_run(conn, sess["id"], "로그인해 줘")
        ctx = _ctx(s, conn=conn, run_id=run["id"])
        _call("browser_open", {"url": OTHER}, ctx)
        # 1) 도메인 불일치 → 즉시 차단(입력 없음)
        with pytest.raises(ToolError) as err:
            _call("browser_fill_secret", {"site": "mail.naver.com", "field": "password"}, ctx)
        assert err.value.error_class == "policy" and "정확히 일치하지 않아" in err.value.message
        assert "secret_inputs" not in _state(s)
        # 서브도메인도 불일치(nid.naver.com ≠ mail.naver.com)
        with pytest.raises(ToolError):
            _call("browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, ctx)
        # 2) 정확 일치 페이지에서 아이디·비밀번호 입력
        _call("browser_open", {"url": NAVER}, ctx)
        out_u = _call("browser_fill_secret", {"site": "mail.naver.com", "field": "username"}, ctx)
        assert out_u == {"ok": True, "site": "mail.naver.com", "field": "username", "filled": True}
        out_p = _call("browser_fill_secret", {"site": "https://mail.naver.com/login", "field": "password"}, ctx)
        assert out_p["ok"] is True and out_p["field"] == "password"
        assert SECRET_PW not in json.dumps(out_p, ensure_ascii=False)
        st = _state(s)
        assert st["secret_focus"] == ["username", "password"]
        inputs = st["secret_inputs"]
        assert [x["kind"] for x in inputs] == ["username", "password"]
        assert inputs[1]["sha"] == hashlib.sha256(SECRET_PW.encode("utf-8")).hexdigest()[:16]
        state_raw = (Path(s.data_dir) / "browser" / "fake_state.json").read_text(encoding="utf-8")
        assert SECRET_PW not in state_raw and SECRET_ID not in state_raw     # 브라우저 상태 파일에도 평문 없음
        # 3) browser_read 스냅숏·결과에 비밀번호 없음(민감 칸은 마스킹)
        snap = _call("browser_read", {}, ctx)
        assert SECRET_PW not in json.dumps(snap, ensure_ascii=False)
        pw_el = [e for e in snap["elements"] if e.get("type") == "password"][0]
        assert pw_el["sensitive"] is True and pw_el["text"] == "(민감 입력칸)"
        # 4) 비밀번호가 입력된 화면은 스크린샷 차단
        with pytest.raises(ToolError) as errs:
            _call("browser_screenshot", {}, ctx)
        assert errs.value.error_class == "policy" and "캡처할 수 없어요" in errs.value.message
        # 5) 다른 페이지로 이동하면(값이 비워지면) 다시 캡처 가능
        _call("browser_open", {"url": OTHER}, ctx)
        shot = _call("browser_screenshot", {"caption": "이동 후"}, ctx)
        assert shot.get("att_id") or shot.get("shown") is not None
        # 6) 입력칸을 못 찾으면 값 없이 실패
        _call("browser_open", {"url": NAVER}, ctx)
        _write_page(s, secret_focus_result={"ok": False, "err": "no_field"})
        before = len(_state(s).get("secret_inputs") or [])
        with pytest.raises(ToolError) as errf:
            _call("browser_fill_secret", {"site": "mail.naver.com", "field": "password"}, ctx)
        assert errf.value.error_class == "permanent" and "찾지 못했어요" in errf.value.message
        assert len(_state(s).get("secret_inputs") or []) == before
        # 7) 저장된 로그인이 없거나 field 가 잘못되면 거부
        with pytest.raises(ToolError):
            _call("browser_fill_secret", {"site": "other.example.com", "field": "password"}, ctx)
        with pytest.raises(ToolError):
            _call("browser_fill_secret", {"site": "mail.naver.com", "field": "pin"}, ctx)
        # 이벤트 기록에는 host·field 만(값 없음)
        filled = _events(s, run["id"], "browser_login_filled")
        assert filled and all(set(e) == {"host", "field"} for e in filled)
        assert SECRET_PW not in json.dumps(filled, ensure_ascii=False)
    finally:
        conn.close()


def test_browser_login_request_returns_card_payload(fake_browser, tmp_path):
    s = Settings(data_dir=tmp_path / "Broccoli", token="t-login-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    _write_page(s)
    ctx = _ctx(s)
    _call("browser_open", {"url": NAVER}, ctx)
    out = _call("browser_login_request", {"reason": "메일 확인에 로그인이 필요해요"}, ctx)   # site 생략 → 현재 페이지 호스트
    assert out["waiting"] is True and out["kind"] == "browser_login" and out["site"] == "mail.naver.com"
    assert out["has_saved_login"] is False and "password" not in json.dumps(out).lower()
    browser_login.save_login(s.data_dir, "mail.naver.com", SECRET_ID, SECRET_PW)
    out2 = _call("browser_login_request", {"site": "https://mail.naver.com/"}, ctx)
    assert out2["site"] == "mail.naver.com" and out2["has_saved_login"] is True
    with pytest.raises(ToolError):
        _call("browser_login_request", {"site": "not a host"}, ctx)


# ── 4. 가드레일 — 정책(금고 shell/fs 차단·fill 정책) ─────────────────
def test_policy_blocks_shell_and_fs_access_to_vault_and_dpapi(settings):
    spec = policy.protected_spec(settings)
    vault_path = str(settings.data_dir / "vault.dat")
    bad_cmds = [
        f'type "{vault_path}"',
        "copy vault.dat C:\\temp\\x",
        'python -c "import win32crypt; win32crypt.CryptUnprotectData(b)"',
        "powershell -c [System.Security.Cryptography.ProtectedData]::Unprotect($b,$null,'CurrentUser')",
        "echo browser.login.mail.naver.com",
    ]
    for cmd in bad_cmds:
        for mode in ("yolo", "ask", "smart"):
            verdict, reason = policy.check("shell_exec", {"command": cmd}, mode=mode, protected=spec)
            assert verdict == policy.VERDICT_DENY, (cmd, mode, verdict)
            assert "금고" in reason
    assert policy.vault_access_reason("dir") is None
    # fs_read / fs_search 로 vault.dat 읽기·검색 차단
    for tool, args in (("fs_read", {"path": vault_path}), ("fs_read", {"path": "vault.dat"}),
                       ("fs_search", {"pattern": "browser", "path": str(settings.data_dir)}),
                       ("fs_search", {"pattern": "x", "path": vault_path})):
        verdict, reason = policy.check(tool, args, mode="yolo", protected=spec)
        assert verdict == policy.VERDICT_DENY, (tool, args, verdict)
        assert "금고" in reason
    other_dir = str(settings.data_dir / "notes")
    assert policy.check("fs_search", {"pattern": "x", "path": other_dir}, mode="yolo", protected=spec)[1] == "읽기 도구"


def test_fill_secret_policy_requires_consent_or_approval_and_enforces_host():
    ok_consent = {"host": "mail.naver.com", "site_host": "mail.naver.com", "login_consent": True}
    v, r = policy.check("browser_fill_secret", {"site": "mail.naver.com", "field": "password"}, mode="ask", browser=ok_consent)
    assert v == policy.VERDICT_ALLOW and "보안 로그인 카드" in r
    need = {"host": "mail.naver.com", "site_host": "mail.naver.com", "login_consent": False}
    v2, r2 = policy.check("browser_fill_secret", {"site": "mail.naver.com", "field": "password"}, mode="smart", browser=need)
    assert v2 == policy.VERDICT_APPROVAL and "승인" in r2
    assert policy.smart_judge_eligible("browser_fill_secret", {"site": "mail.naver.com"}, v2, r2) is False   # smart 보조 판정 우회 불가
    mismatch = {"host": "example.com", "site_host": "mail.naver.com", "login_consent": True}
    v3, r3 = policy.check("browser_fill_secret", {"site": "mail.naver.com", "field": "password"}, mode="yolo", browser=mismatch)
    assert v3 == policy.VERDICT_DENY and "정확히 일치하지 않아" in r3
    assert policy.check("browser_fill_secret", {"site": "mail.naver.com", "field": "password"}, mode="readonly",
                        browser=ok_consent)[0] == policy.VERDICT_DENY
    # 로그인 요청 카드는 항상 허용(사용자 개입 요청), 브라우저 꺼짐이면 거부
    assert policy.check("browser_login_request", {"site": "mail.naver.com"}, mode="approve")[0] == policy.VERDICT_ALLOW
    assert policy.check("browser_login_request", {"site": "mail.naver.com"}, mode="approve", browser_enabled=False)[0] == policy.VERDICT_DENY


# ── 5. 실행기 통합 — 카드 → 금고 저장 → 재개 → fill → 동의 카드 ────────
def test_runner_secure_login_card_fill_consent_flow(client, auth, fake_llm, settings, fake_browser):
    _write_page(settings)
    _setup_provider(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="browser_open", args={"url": NAVER}, thought="열기"),
        _plan("tool", tool="browser_login_request",
              args={"site": "mail.naver.com", "reason": "네이버 메일 로그인이 필요해요"}, thought="보안 로그인 카드"),
        _plan("tool", tool="browser_fill_secret", args={"site": "mail.naver.com", "field": "username"}, thought="아이디"),
        _plan("tool", tool="browser_fill_secret", args={"site": "mail.naver.com", "field": "password"}, thought="비밀번호"),
        _plan("respond", text="입력한 로그인 정보로 로그인을 진행했어요."),
    ]
    run_id = _start(client, auth)
    st = _wait(client, auth, run_id, ("waiting_input",) + TERMINAL)
    assert st["status"] == "waiting_input", st
    evs = _wait_event(settings, run_id, "browser_login")
    assert len(evs) == 1
    ev = evs[0]
    assert ev["site"] == "mail.naver.com" and ev["url"] == NAVER and ev["title"] == "네이버 메일"
    assert ev["reason"] == "네이버 메일 로그인이 필요해요"
    # 카드 제출과 같은 순서: 별도 엔드포인트로 저장 → /input 으로 재개
    r = client.post("/api/browser/login", headers=auth,
                    json={"site": "mail.naver.com", "username": SECRET_ID, "password": SECRET_PW})
    assert r.status_code == 200 and SECRET_PW not in r.text
    r = client.post(f"/api/runs/{run_id}/input", headers=auth, json={"answer": "로그인 정보를 입력했어요. 계속 진행해 주세요."})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id)
    assert done["status"] == "completed", done
    # fill 은 카드 동의 덕분에 추가 승인 없이 실행됐다
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        fills = [c for c in calls if c["tool"] == "browser_fill_secret"]
        assert len(fills) == 2 and all(c["status"] == "succeeded" for c in fills)
        for c in fills:
            assert "field" in (c.get("args") or {}) and SECRET_PW not in json.dumps(c, ensure_ascii=False)
        assert SECRET_PW not in json.dumps(calls, ensure_ascii=False, default=str)
        steps = conn.execute("SELECT plan_json, observation FROM run_steps WHERE run_id=? ORDER BY step_no", (run_id,)).fetchall()
        obs_all = "\n".join(str(s["observation"] or "") for s in steps)
        assert "DPAPI 금고" in obs_all and "browser_fill_secret" in obs_all      # 재개 관찰에 다음 행동 안내
        assert SECRET_PW not in obs_all and SECRET_ID not in obs_all
    finally:
        conn.close()
    assert SECRET_PW not in _db_text(settings)       # DB 어디에도 평문 비밀번호 없음
    stt = _state(settings)
    assert [x["kind"] for x in stt["secret_inputs"]] == ["username", "password"]
    assert SECRET_PW not in (Path(settings.data_dir) / "browser" / "fake_state.json").read_text(encoding="utf-8")
    # 완료 후 '이 사이트 로그인을 기억할까요?' 동의 이벤트 1회
    consents = _events(settings, run_id, "browser_login_consent")
    assert consents == [{"host": "mail.naver.com"}]
    # 기억하기 → 이후 실행에서는 다시 묻지 않는다
    r = client.post("/api/browser/remember", headers=auth, json={"host": "mail.naver.com", "remember": True})
    assert r.status_code == 200 and "mail.naver.com" in r.json()["remembered_hosts"]
    fake_llm.script = [_plan("respond", text="또 로그인했어요.")]
    run2 = _start(client, auth, "다시 로그인해 줘")
    assert _wait(client, auth, run2)["status"] == "completed"
    assert _events(settings, run2, "browser_login_consent") == []


def test_ui_static_guards_for_login_card_and_session_reset(client):
    chat = client.get("/chat.js").text
    for needle in ("showLoginCard", "showLoginConsentCard", "login-card", "login-guard",
                   "입력한 비밀번호는 AI가 볼 수 없으며 내 PC에만 암호화 저장됩니다",
                   "이 사이트 로그인을 기억할까요?", "/api/browser/login", "/api/browser/remember",
                   "/api/browser/forget", 'type="password"', "passEl.value = \"\"",
                   "browser_login_request", "browser_fill_secret", "data-consent-host", "login-consent-card"):
        assert needle in chat, needle
    settings_js = client.get("/settings.js").text
    for needle in ("브라우저 세션 초기화", "btn-browser-reset", "저장한 사이트 로그인 정보"):
        assert needle in settings_js, needle
    style = client.get("/style.css").text
    for needle in (".login-card", ".login-guard", ".login-consent-card", ".login-form"):
        assert needle in style, needle
    from broccoli.core import prompts
    assert "browser_login_request" in prompts.HARD_RULES and "browser_fill_secret" in prompts.HARD_RULES
