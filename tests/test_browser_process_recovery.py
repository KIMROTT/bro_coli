"""브로콜리 전용 프로필(browser/profile) 브라우저 프로세스 정리·복구 회귀 테스트.

- browser_close/앱 종료 시 전용 프로필 프로세스 트리 전체(자식 포함) 종료
- browser_open(ensure) 시 기존 프로세스가 남아 있으면:
  살아있는 유효 CDP 세션은 재사용, 응답 없는 좀비는(--user-data-dir 정확히 일치하는 것만) 종료 후 새로 기동
- 다른 프로필(사용자 평소 Chrome/Edge)은 절대 건드리지 않는다
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from broccoli.api.app import create_app
from broccoli.config import Settings
from broccoli.core import browser as B
from broccoli.db.migrate import init_db
from broccoli.tools import ToolContext, get_tool

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
EXAMPLE = "https://example.com/"


@pytest.fixture(autouse=True)
def _clean_browser_state(monkeypatch):
    B.reset_registry_for_tests()
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield
    B.reset_registry_for_tests()


def _settings(tmp_path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli", token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def _write_page(s: Settings) -> None:
    path = Path(s.data_dir) / "browser" / "fake_page.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    cfg = {
        "pages": {
            EXAMPLE: {"title": "Example Domain", "text": "Example Domain text",
                      "els": [{"ref": "e1", "tag": "a", "role": "", "type": "", "text": "More information...",
                               "placeholder": "", "href": "iana.org", "disabled": False, "sensitive": False}]},
        },
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 10, "y": 10, "w": 10, "h": 10, "hit": True},
    }
    path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


def _fake_state(s: Settings) -> dict:
    path = Path(s.data_dir) / "browser" / "fake_state.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _alive(pid: int) -> bool:
    return int(pid) in B._os_live_pids()


def _wait_dead(pid: int, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.05)
    return not _alive(pid)


def _wait_file(path: Path, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return True
        time.sleep(0.03)
    return path.is_file()


def _kill_pid(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


# ── 1. 명령줄 파싱·정확 일치 ──────────────────────────────────
def test_extract_user_data_dirs_handles_quotes_and_exact_match():
    p = r"C:\Users\Test User\Broccoli\browser\profile"
    p_plain = r"C:\Users\Test\Broccoli\browser\profile"
    for line in (
        f'msedge.exe --user-data-dir={p_plain} --headless=new',
        f'msedge.exe --user-data-dir="{p}" --headless=new',
        f'msedge.exe "--user-data-dir={p}" --headless=new',
        f'"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" --type=renderer --user-data-dir="{p}" --lang=ko',
    ):
        values = B.extract_user_data_dirs(line)
        assert values, line
        want = p_plain if p_plain in line else p
        assert any(v.casefold() == want.casefold() for v in values), line
    # 값이 비슷한 다른 프로필(접미사·상위 폴더)은 일치하지 않는다
    assert not B._command_line_matches_profile(f"chrome.exe --user-data-dir={p}-other", p)
    assert not B._command_line_matches_profile(f"chrome.exe --user-data-dir={p}2", p)
    assert not B._command_line_matches_profile(r"chrome.exe --user-data-dir=C:\Users\Test User\Chrome", p)
    assert B._command_line_matches_profile(f'msedge.exe --user-data-dir="{p}"', p)


# ── 2. 프로세스 트리 종료(전용 프로필만) ──────────────────────
def test_terminate_profile_processes_kills_tree_but_not_other_profile(tmp_path):
    profile = tmp_path / "Broccoli" / "browser" / "profile"
    profile.mkdir(parents=True, exist_ok=True)
    pidfile = tmp_path / "pids.txt"
    script = tmp_path / "spawner.py"
    script.write_text(
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "Path(sys.argv[1]).write_text(f'{child.pid}\\n', encoding='utf-8')\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    parent = subprocess.Popen([sys.executable, str(script), str(pidfile), f"--user-data-dir={profile}"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    decoy_same_prefix = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)", f"--user-data-dir={profile}-other"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert _wait_file(pidfile)
        child_pid = int(pidfile.read_text(encoding="utf-8").strip())
        assert _alive(parent.pid) and _alive(child_pid) and _alive(decoy_same_prefix.pid)
        # 자식은 --user-data-dir 인자가 없지만 부모의 자식이므로 함께 종료돼야 한다
        killed = B.terminate_profile_processes(profile, wait_s=5.0)
        assert parent.pid in killed and child_pid in killed
        assert _wait_dead(parent.pid) and _wait_dead(child_pid)
        assert _alive(decoy_same_prefix.pid)  # 접미사만 다른 다른 프로필은 살아있다
        assert B.list_profile_processes(profile) == []
    finally:
        for p in (parent, decoy_same_prefix):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except Exception:  # noqa: BLE001
                    p.kill()
        for pid in (parent.pid,):
            _kill_pid(pid)


# ── 3. 살아있는 유효 CDP 세션은 재사용 ─────────────────────────
def test_ensure_reuses_existing_live_cdp_session(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    _write_page(s)
    profile = Path(s.data_dir) / "browser" / "profile"
    profile.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    argv = [sys.executable, str(FAKE_BROWSER), f"--user-data-dir={profile}",
            "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
            "--headless=new", "about:blank"]
    ext = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    mgr = B.BrowserManager(s.data_dir)
    try:
        port_file = profile / "DevToolsActivePort"
        assert _wait_file(port_file)
        # FakeCDPServer 가 포트 파일을 쓴 직후 serve_forever 전일 수 있어 잠깐 대기
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and B.BrowserManager(s.data_dir)._connect_existing_cdp(profile) is None:
            time.sleep(0.03)
        assert B.list_profile_processes(profile)
        mgr.ensure(headless=True)
        assert mgr.running and mgr.proc is None
        assert mgr.headless is True
        assert len(_fake_state(s)["launches"]) == 1  # 새 프로세스를 띄우지 않고 기존 세션에 붙었다
        mgr.navigate(EXAMPLE)
        snap = mgr.snapshot(include_elements=False)
        assert snap["title"] == "Example Domain" and "Example Domain" in snap["text"]
    finally:
        mgr.stop()
        if ext.poll() is None:
            _kill_pid(ext.pid)
        B.terminate_profile_processes(profile, wait_s=3.0)
    assert _wait_dead(ext.pid)
    assert B.list_profile_processes(profile) == []
    assert _fake_state(s).get("closed", 0) >= 1


# ── 4. 응답 없는 좀비는 종료 후 새로 띄운다 ────────────────────
def test_ensure_kills_unresponsive_zombie_and_relaunches(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    _write_page(s)
    profile = Path(s.data_dir) / "browser" / "profile"
    profile.mkdir(parents=True, exist_ok=True)
    # CDP 가 없고(응답 없는) 좀비 프로세스 — --user-data-dir 가 이 전용 프로필과 정확히 일치
    zombie = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)",
         f"--user-data-dir={profile}", "--headless=new", "--remote-debugging-port=0"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # 남아 있던 DevToolsActivePort 가 죽은 포트를 가리키는 경우
    (profile / "DevToolsActivePort").write_text("1\n/devtools/browser/stale\n", encoding="utf-8")
    other = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)", f"--user-data-dir={profile}-other"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    mgr = B.BrowserManager(s.data_dir)
    try:
        assert _alive(zombie.pid)
        mgr.ensure(headless=True)
        assert mgr.running and mgr.headless is True
        assert _wait_dead(zombie.pid)
        assert _alive(other.pid)  # 다른 프로필은 건드리지 않았다
        launches = _fake_state(s)["launches"]
        assert len(launches) == 1 and launches[0]["headless"] is True
        mgr.navigate(EXAMPLE)
        assert mgr.snapshot(include_elements=False)["title"] == "Example Domain"
    finally:
        mgr.stop()
        if zombie.poll() is None:
            _kill_pid(zombie.pid)
        if other.poll() is None:
            _kill_pid(other.pid)
        B.terminate_profile_processes(profile, wait_s=3.0)
    assert B.list_profile_processes(profile) == []
    assert _wait_dead(other.pid)


# ── 5. browser_close 도구 — 관리자가 모르는 남은 프로세스까지 정리 ──
def test_browser_close_tool_sweeps_leftover_profile_processes(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    _write_page(s)
    profile = Path(s.data_dir) / "browser" / "profile"
    profile.mkdir(parents=True, exist_ok=True)
    # 이전 실패한 실행이 남긴 프로세스(관리자 self.proc 은 None 인 상태)
    leftover = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)", f"--user-data-dir={profile}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert _alive(leftover.pid)
        ctx = ToolContext(settings=s)
        out = get_tool("browser_close").handler({}, ctx)
        assert out["closed"] is True
        assert _wait_dead(leftover.pid)
        assert B.list_profile_processes(profile) == []
    finally:
        if leftover.poll() is None:
            _kill_pid(leftover.pid)
        B.terminate_profile_processes(profile, wait_s=3.0)


# ── 6. 앱 종료(lifespan shutdown) 시 브라우저 프로세스 정리 ─────
def test_app_lifespan_shutdown_stops_browser_processes(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    _write_page(s)
    profile = Path(s.data_dir) / "browser" / "profile"
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    with TestClient(create_app(s), base_url="http://127.0.0.1"):
        ctx = ToolContext(settings=s)
        out = get_tool("browser_open").handler({"url": EXAMPLE}, ctx)
        assert out["title"] == "Example Domain"
        assert B.manager_for(s).running
        assert B.list_profile_processes(profile)
    # with 블록을 나가면 lifespan finally → shutdown_all → 전용 프로필 프로세스 정리
    assert not B.manager_for(s).running
    assert B.list_profile_processes(profile) == []


# ── 8. P0 v0.4.0: 시작 부스트 차단 플래그 · 핸드오프(종료 코드 0) 복구 ─────────────
def test_build_launch_args_disables_startup_boost_and_uses_explicit_local_port(tmp_path):
    profile = tmp_path / "Broccoli" / "browser" / "profile"
    argv = B.build_launch_args(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                               True, profile, 43210)
    joined = " ".join(argv)
    assert f"--user-data-dir={profile}" in argv
    assert "--remote-debugging-port=43210" in argv
    assert "--remote-debugging-address=127.0.0.1" in argv
    assert "--disable-background-mode" in argv
    assert "--disable-background-networking" in argv
    assert "--disable-component-update" in argv
    assert "msEdgeStartupBoost" in joined and "msEdgeFirstRunExperience" in joined
    assert "--headless=new" in argv and argv[-1] == "about:blank"
    assert "--remote-debugging-port=0" not in argv


def test_browser_open_recovers_from_handoff_exit_code_zero(tmp_path, monkeypatch):
    """루트 프로세스가 기존 인스턴스로 위임돼 exit 0 으로 끝나도, 정리 후 재시도해 CDP 에 붙는다."""
    s = _settings(tmp_path)
    _write_page(s)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    calls = []

    def popen_handoff_first(argv, **kw):
        calls.append(list(argv))
        if len(calls) == 1:
            return subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(0)"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return subprocess.Popen(argv, **kw)

    mgr = B.BrowserManager(s.data_dir, popen=popen_handoff_first, launch_timeout_s=8.0)
    try:
        mgr.ensure(headless=True)
        assert mgr.running and mgr.headless is True
        assert len(calls) >= 2, "exit 0 핸드오프 뒤 새 프로세스로 재시도해야 한다"
        launches = _fake_state(s)["launches"]
        assert len(launches) == 1
        mgr.navigate(EXAMPLE)
        assert mgr.snapshot(include_elements=False)["title"] == "Example Domain"
    finally:
        mgr.stop()
        B.terminate_profile_processes(mgr.profile_dir, wait_s=3.0, deep=True)
    assert B.list_profile_processes(mgr.profile_dir) == []


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell CIM 폴백")
def test_profile_processes_deep_merges_powershell_fallback(tmp_path, monkeypatch):
    profile = tmp_path / "Broccoli" / "browser" / "profile"
    row = B.ProfileProcess(pid=424242, ppid=1, name="msedge.exe",
                           command_line=f'msedge.exe --user-data-dir="{profile}"')
    monkeypatch.setattr(B, "list_profile_processes", lambda _p: [])
    monkeypatch.setattr(B, "_windows_process_rows_powershell", lambda: [row])
    found = B._profile_processes_deep(profile)
    assert [r.pid for r in found] == [424242]
