"""v0.5.2 P0 — Edge 1순위 정상화(Chrome 자동 폴백 제거·exit 21 프로필 잠금 재시도·Crashpad 자가치유) + 로그인 세션(쿠키) 보존.

실제 Edge 검증(2026-12-17, Edge 159, 이 PC) 결과를 근거로 한다:
- 같은 프로필을 다른 Edge 가 잡으면 두 번째 인스턴스는 출력 0 · 종료 코드 21 로 즉시 끝난다(재현 확인).
- Edge 자동 업데이트(158→159) 직후 첫 실행에서 crashpad `Settings version is not 7` 가 1회 찍힌다(자가 치유).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from broccoli.core import browser as B
from broccoli.core import browser_session as S
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.secrets.vault import Vault

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"


def _mk_manager(tmp_path, **kw) -> B.BrowserManager:
    return B.BrowserManager(tmp_path, **kw)


# ── 1. Edge 1순위 — 복구 불가로 실패했을 때만 Chrome 폴백 ─────────────
def test_launch_falls_back_to_chrome_only_after_edge_recovery_fails(tmp_path, monkeypatch):
    """Edge(1순위)가 exit 21 로 복구 불가하게 실패하면 잠금 정리·재시도를 거친 뒤에만 Chrome 대체 후보로 폴백한다."""
    crash = tmp_path / "edge_exit21.py"
    crash.write_text("import sys\nsys.exit(21)\n", encoding="utf-8")
    edge_exe = tmp_path / "msedge.exe"
    edge_exe.write_bytes(b"")
    launches = []

    def launch_command(exe):
        launches.append(exe)
        if Path(exe).name.lower().startswith("msedge"):
            return [sys.executable, str(crash)]
        return [sys.executable, str(FAKE_BROWSER)]

    fallback_hits = []
    monkeypatch.setattr(B, "detect_browser", lambda preferred=None: str(edge_exe))
    monkeypatch.setattr(B, "launch_command", launch_command)
    monkeypatch.setattr(B, "_alternate_browser_path", lambda exe: (fallback_hits.append(exe), str(FAKE_BROWSER))[1])
    monkeypatch.setattr(B, "PROFILE_LOCK_RETRY_S", 0.01)
    monkeypatch.setattr(B, "PROFILE_UNLOCK_WAIT_S", 0.05)
    monkeypatch.setattr(B, "list_profile_processes", lambda profile: [])
    monkeypatch.setattr(B, "_profile_processes_deep", lambda profile: [])
    monkeypatch.setattr(B, "terminate_profile_processes", lambda profile, **kw: [])
    m = _mk_manager(tmp_path, launch_timeout_s=4.0)
    try:
        m.ensure(headless=True)
        assert m.running and m._binary == str(FAKE_BROWSER)      # Edge 복구 불가 → Chrome 폴백으로 열렸다
        assert fallback_hits == [str(edge_exe)]                   # 대체 후보는 Edge 재시도가 모두 끝난 뒤에만 물었다
        assert launches.count(str(edge_exe)) >= 3                 # Edge 잠금 정리·재시도를 먼저 여러 번 시도했다
        assert (tmp_path / "browser" / "fake_state.json").exists()  # fake(Chrome) 가 실제로 떴다
    finally:
        m.stop()


def test_launch_args_include_disable_crash_reporter(tmp_path):
    argv = B.build_launch_args("msedge.exe", True, tmp_path / "p", 9222)
    assert "--disable-crash-reporter" in argv
    assert "--headless=new" in argv and argv[-1] == "about:blank"


# ── 2. Crashpad 자가치유 ─────────────────────────────────────────
def test_crashpad_stale_detection_and_repair(tmp_path):
    profile = tmp_path / "profile"
    crash = profile / "Crashpad"
    crash.mkdir(parents=True)
    # 업데이트 직후 남은 예전 버전(매직·버전 불일치) 파일 → stale 판정 후 폴더만 제거
    (crash / "settings.dat").write_bytes(b"sdPC\x06\x00\x00\x00" + b"\x00" * 8)
    assert B.crashpad_is_stale(profile) is True
    assert B.repair_stale_crashpad(profile) is True
    assert not crash.exists() and profile.exists()
    # 정상(매직 sdPC · 버전 7) → 건드리지 않는다
    crash.mkdir()
    (crash / "settings.dat").write_bytes(b"sdPC\x07\x00\x00\x00" + b"\x00" * 8)
    assert B.crashpad_is_stale(profile) is False
    assert B.repair_stale_crashpad(profile) is False
    assert (crash / "settings.dat").is_file()
    # force=True 면 정상이어도 정리(시작 실패 재시도 경로)
    assert B.repair_stale_crashpad(profile, force=True) is True
    assert not crash.exists()
    # 파일이 없으면 판정하지 않는다
    assert B.crashpad_is_stale(profile) is False and B.repair_stale_crashpad(profile) is False


def test_profile_in_use_exit_value_is_21():
    assert B.PROFILE_IN_USE_EXIT == 21 and B.CRASHPAD_VERSION == 7


# ── 3. 로그인 세션(쿠키) 보존 ────────────────────────────────────
def _settings(tmp_path):
    from broccoli.config import Settings
    s = Settings(data_dir=tmp_path / "Broccoli", token="t-session-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def test_remember_hosts_and_domain_rules(settings):
    data_dir = settings.data_dir
    assert S.remembered_hosts(data_dir) == []
    assert S.remember_host(data_dir, "Mail.Naver.com") == ["mail.naver.com"]
    assert S.remember_host(data_dir, "example.com") == ["mail.naver.com", "example.com"]
    assert S.remember_host(data_dir, "example.com", remember=False) == ["mail.naver.com"]
    # 쿠키 도메인(.naver.com)은 동의한 호스트(mail.naver.com)의 상위 도메인이면 허용, 타 사이트는 불가
    hosts = ["mail.naver.com"]
    assert S.domain_allowed(".naver.com", hosts) is True
    assert S.domain_allowed("mail.naver.com", hosts) is True
    assert S.domain_allowed(".example.com", hosts) is False
    assert S.domain_allowed("other.naver.com", hosts) is False   # naver.com ≠ other.naver.com 의 상위가 아님
    # 정확 호스트 일치(fill_secret 도메인 검증용)
    assert S.host_exact("mail.naver.com", hosts) is True
    assert S.host_exact("nid.naver.com", hosts) is False
    assert S.host_exact("MAIL.NAVER.COM.", hosts) is True


def test_cookie_snapshot_and_restore_roundtrip_via_vault(settings, tmp_path, monkeypatch):
    data_dir = settings.data_dir
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    B.reset_registry_for_tests()
    try:
        m = _mk_manager(data_dir, idle_seconds=999)
        m.ensure(headless=True)
        # 쿠키 3종: 유지 대상(세션 쿠키 + 만료 있는 쿠키) + 동의하지 않은 사이트
        cookies = [
            {"name": "NID_AUT", "value": "SECRET-COOKIE-VALUE-1", "domain": "mail.naver.com", "path": "/",
             "secure": True, "httpOnly": True, "session": True},
            {"name": "NID_SES", "value": "SECRET-COOKIE-VALUE-2", "domain": ".naver.com", "path": "/",
             "secure": True, "httpOnly": False, "expires": 4102444800.0, "sameSite": "Lax"},
            {"name": "TRACK", "value": "SECRET-COOKIE-VALUE-3", "domain": ".other.com", "path": "/",
             "secure": False, "httpOnly": False, "session": True},
        ]
        m.call("Storage.setCookies", {"cookies": cookies}, timeout=4.0)
        # 동의한 사이트 없음 → 아무것도 저장하지 않는다
        assert m.snapshot_session() == 0
        assert S.has_saved(data_dir) is False
        # 동의: mail.naver.com
        S.remember_host(data_dir, "mail.naver.com")
        assert m.snapshot_session() == 2
        assert S.saved_count(data_dir) == 2
        # 금고 파일에는 평문 쿠키 값이 없다(DPAPI 암호문만)
        raw_vault = (data_dir / "vault.dat").read_text(encoding="utf-8")
        assert "SECRET-COOKIE-VALUE" not in raw_vault and "NID_AUT" not in raw_vault
        saved = json.loads(Vault(data_dir / "vault.dat").get(S.COOKIES_KEY))
        names = sorted(c["name"] for c in saved["cookies"])
        assert names == ["NID_AUT", "NID_SES"]          # other.com 쿠키는 제외
        # 닫기 → 재기동: 브라우저의 쿠키를 비운 뒤 다시 띄우면 금고에서 복원된다
        m.stop()
        state_path = data_dir / "browser" / "fake_state.json"
        st = json.loads(state_path.read_text(encoding="utf-8"))
        st["cookies"] = []
        st["set_cookies_calls"] = []
        state_path.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        B.reset_registry_for_tests()
        m2 = _mk_manager(data_dir, idle_seconds=999)
        m2.ensure(headless=True)
        st2 = json.loads(state_path.read_text(encoding="utf-8"))
        assert st2.get("set_cookies_calls"), "기동 직후 금고에서 쿠키 복원(setCookies)이 호출돼야 한다"
        restored = sorted(c["name"] for c in st2.get("cookies", []))
        assert restored == ["NID_AUT", "NID_SES"]
        assert any(c["name"] == "NID_AUT" and c.get("value") == "SECRET-COOKIE-VALUE-1" for c in st2["cookies"])
        m2.stop()
    finally:
        B.reset_registry_for_tests()


def test_reset_profile_also_clears_saved_cookies(settings, monkeypatch):
    data_dir = settings.data_dir
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    B.reset_registry_for_tests()
    try:
        S.remember_host(data_dir, "example.com")
        Vault(data_dir / "vault.dat").set(S.COOKIES_KEY, json.dumps({"v": 1, "cookies": [{"name": "a", "domain": "example.com"}]}))
        assert S.has_saved(data_dir) is True
        m = _mk_manager(data_dir, idle_seconds=999)
        result = m.reset_profile()
        assert result["removed"] is True and result["saved_session_cleared"] is True
        assert S.has_saved(data_dir) is False
        assert not (data_dir / "browser").exists()
    finally:
        B.reset_registry_for_tests()


def test_expired_cookies_are_not_restored(settings):
    data_dir = settings.data_dir
    S.remember_host(data_dir, "example.com")
    payload = {"v": 1, "cookies": [
        {"name": "old", "value": "x", "domain": "example.com", "path": "/", "expires": 1.0},
        {"name": "live", "value": "y", "domain": "example.com", "path": "/",
         "expires": 4102444800.0},
        {"name": "session", "value": "z", "domain": ".example.com", "path": "/"},
    ]}
    Vault(data_dir / "vault.dat").set(S.COOKIES_KEY, json.dumps(payload))
    sent = []

    class FakeMgr:
        def call(self, method, params=None, **kw):
            sent.append((method, params))
            return {}

    assert S.restore_via(FakeMgr(), data_dir) == 2
    names = sorted(c["name"] for c in sent[0][1]["cookies"])
    assert names == ["live", "session"]
