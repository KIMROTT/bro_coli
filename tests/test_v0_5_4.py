"""v0.5.4 — 대화 내보내기 [다른 이름으로 저장] · 폴더 찾기 대화상자 · 내 자료 정리 · 시작 시 가벼운 정리."""

from __future__ import annotations

import os
import threading
import time
import urllib.parse
from pathlib import Path

from broccoli import app as app_mod
from broccoli.api.app import create_app
from broccoli.config import Settings
from broccoli.core import maintenance
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db

WEB = app_mod.Path(__file__).resolve().parents[1] / "src" / "broccoli" / "web"


def _seed_session(settings, title="예산 정리 회의"):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, title)
        repo.add_message(conn, session["id"], "user", "예산 회의 자료를 준비해줘")
        repo.add_message(conn, session["id"], "assistant", "예산 정리 메모를 준비했어요.")
        return session
    finally:
        conn.close()


# ── 1. 대화 내보내기 (.md) + [다른 이름으로 저장] ──────────────────────────
def test_export_markdown_format_returns_md_and_suggested_filename(client, auth, settings):
    session = _seed_session(settings)
    r = client.get(f"/api/sessions/{session['id']}/export?format=md", headers=auth)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text.startswith("# 예산 정리 회의")
    assert "예산 회의 자료를 준비해줘" in r.text and "예산 정리 메모를 준비했어요." in r.text
    assert not r.content.startswith(b"PK")  # zip 이 아니라 Markdown 한 파일
    suggested = urllib.parse.unquote(r.headers["x-export-filename"])
    assert suggested == "예산 정리 회의.md"
    disp = r.headers["content-disposition"]
    assert "attachment" in disp and "filename*=UTF-8''" in disp
    assert r.headers.get("cache-control") == "no-store"

    # 기본(형식 없음)은 기존처럼 zip
    z = client.get(f"/api/sessions/{session['id']}/export", headers=auth)
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    # 인증·없는 대화 가드
    assert client.get(f"/api/sessions/{session['id']}/export?format=md").status_code == 401
    assert client.get("/api/sessions/s_nope/export?format=md", headers=auth).status_code == 404


class _FakeDialogWindow:
    """create_file_dialog 만 흉내 내는 창 — 호출 인자를 기록하고 정해 둔 값을 돌려준다."""

    def __init__(self, result):
        self.result = result
        self.calls: list[dict] = []

    def create_file_dialog(self, dialog_type=10, directory="", allow_multiple=False, save_filename="", file_types=()):
        self.calls.append({"dialog_type": dialog_type, "directory": directory,
                           "save_filename": save_filename, "file_types": tuple(file_types)})
        return self.result


def test_pick_folder_bridge_uses_folder_dialog_and_returns_path(tmp_path):
    import webview

    folder = tmp_path / "자료 폴더"
    folder.mkdir()
    fake = _FakeDialogWindow((str(folder),))
    api = app_mod._WindowApi()
    api._window = fake
    res = api.pick_folder(str(folder))
    assert res == {"ok": True, "path": str(folder)}
    assert fake.calls and fake.calls[0]["dialog_type"] == int(webview.FileDialog.FOLDER)
    assert fake.calls[0]["directory"] == str(folder)

    # 파일 경로를 넘기면 그 파일의 부모 폴더에서 시작한다
    a_file = folder / "a.txt"
    a_file.write_text("x", encoding="utf-8")
    api.pick_folder(str(a_file))
    assert fake.calls[-1]["directory"] == str(folder)

    # 취소(None) → cancelled, 창이 없으면 unavailable
    fake.result = None
    assert api.pick_folder() == {"ok": False, "cancelled": True}
    assert app_mod._WindowApi().pick_folder() == {"ok": False, "unavailable": True}


def test_save_markdown_bridge_opens_save_dialog_and_writes_file(tmp_path):
    import webview

    target = tmp_path / "저장 위치" / "내 대화"  # 확장자를 빼고 골라도 .md 가 붙는다
    target.parent.mkdir()
    fake = _FakeDialogWindow((str(target),))
    api = app_mod._WindowApi()
    api._window = fake
    content = "# 제목\n\n- 내용 한 줄\n"
    res = api.save_markdown_file("예산 정리 회의.md", content)
    written = target.with_name("내 대화.md")
    assert res["ok"] is True and res["path"] == str(written) and res["name"] == "내 대화.md"
    assert written.read_text(encoding="utf-8") == content
    assert res["bytes"] == len(content.encode("utf-8"))
    call = fake.calls[0]
    assert call["dialog_type"] == int(webview.FileDialog.SAVE)
    assert call["save_filename"] == "예산 정리 회의.md"
    assert any("*.md" in f for f in call["file_types"])

    # 사용자가 저장 창을 닫으면 파일을 만들지 않는다
    fake.result = None
    assert api.save_markdown_file("x.md", "no") == {"ok": False, "cancelled": True}
    assert not (tmp_path / "저장 위치" / "x.md").exists()
    assert app_mod._WindowApi().save_markdown_file("x.md", "no") == {"ok": False, "unavailable": True}


def test_safe_dialog_filename_strips_paths_and_forces_md():
    assert app_mod._safe_dialog_filename("../../etc/passwd") == "passwd.md"
    assert app_mod._safe_dialog_filename(r"C:\Users\x\보고서.md") == "보고서.md"
    assert app_mod._safe_dialog_filename('제목: A/B? "인용"') == "B 인용.md"   # 경로 구분자 뒤 마지막 조각만 남긴다
    assert app_mod._safe_dialog_filename('제목: 회의? "인용"') == "제목 회의 인용.md"
    assert app_mod._safe_dialog_filename("") == "대화.md"
    assert app_mod._safe_dialog_filename("이미.md") == "이미.md"


def test_dialog_dispatch_runs_directly_without_ui_thread():
    calls = []

    class _NoNative:
        pass

    class _UiThreadNative:
        InvokeRequired = False

    class _Win:
        native = _NoNative()

    win = _Win()
    ran, value = app_mod._dialog_dispatch(win, lambda: calls.append(1) or "v")
    assert ran is True and value == "v" and calls == [1]
    win.native = _UiThreadNative()
    ran, value = app_mod._dialog_dispatch(win, lambda: "ui")
    assert ran is True and value == "ui"


# ── 2. 정적 UI 가드 — 폴더 찾기 버튼 · 임베딩 옵션 이동 ────────────────────
def test_export_and_folder_picker_wired_in_web(client):
    index = client.get("/").text
    assert "이 대화 내보내기 (글 파일로 저장)" in index and "Markdown .md" not in index and "Markdown zip" not in index
    app_js = client.get("/app.js").text
    for needle in ["/export?format=md", "save_markdown_file", "X-Export-Filename", "downloadBlob",
                   "function chooseFolder", "pick_folder", "chooseFolder: chooseFolder"]:
        assert needle in app_js, needle

    kb = client.get("/kb.js").text
    for needle in ['id="kb-browse"', "폴더 찾기", "H.chooseFolder", "개발자 모드"]:
        assert needle in kb, needle
    # 의미 검색(임베딩) 옵션은 내 자료 화면에서 빠졌다
    assert "kb-embed" not in kb and "kb.embedding" not in kb
    assert "의미 검색(임베딩) 켜기" not in kb

    settings_js = client.get("/settings.js").text
    for needle in ['id="set-folder-browse"', "H.chooseFolder", 'data-mode="dev"><span class="field-label">내 자료 뜻으로 찾기',
                   'id="set-kb-embed"', 'id="set-kb-embed-model"', 'id="set-kb-embed-save"',
                   '"kb.embedding_enabled"', '"kb.embedding_model"']:
        assert needle in settings_js, needle
    # 개발자 모드 전용 필드로 들어갔는지(앞선 래퍼 확인)
    at = settings_js.index("내 자료 뜻으로 찾기")
    wrapper = settings_js.rfind('data-mode="dev"', 0, at)
    assert wrapper > 0 and at - wrapper < 200


# ── 3. 시작 시 가벼운 정리 (7일 지난 임시 파일·오래된 로그) ────────────────
def _age(path, days):
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))


def test_cleanup_old_files_removes_only_old_temp_and_logs(settings, tmp_path):
    data = settings.data_dir
    (data / "logs").mkdir(parents=True, exist_ok=True)
    (data / "cache" / "web").mkdir(parents=True, exist_ok=True)
    (data / "trash").mkdir(parents=True, exist_ok=True)
    (data / "attachments").mkdir(parents=True, exist_ok=True)

    old_log = data / "logs" / "old.log"
    old_log.write_text("a" * 50, encoding="utf-8")
    old_rot = data / "logs" / "app.log.2"
    old_rot.write_text("b" * 30, encoding="utf-8")
    new_log = data / "logs" / "new.log"
    new_log.write_text("c" * 10, encoding="utf-8")
    other_txt = data / "logs" / "keep.txt"
    other_txt.write_text("d", encoding="utf-8")
    for p in (old_log, old_rot, other_txt):
        _age(p, 8)
    _age(new_log, 1)

    old_cache = data / "cache" / "web" / "old.json"
    old_cache.write_text("{}", encoding="utf-8")
    new_cache = data / "cache" / "web" / "new.json"
    new_cache.write_text("{}", encoding="utf-8")
    _age(old_cache, 9)
    _age(new_cache, 2)

    old_trash = data / "trash" / "20260101-000000_old.txt"
    old_trash.write_text("t", encoding="utf-8")
    new_trash = data / "trash" / "20261217-000000_new.txt"
    new_trash.write_text("t", encoding="utf-8")
    _age(old_trash, 10)
    _age(new_trash, 2)

    old_uploading = data / "attachments" / "att_x.png.uploading"
    old_uploading.write_bytes(b"x" * 7)
    real_attachment = data / "attachments" / "att_old.png"
    real_attachment.write_bytes(b"y" * 5)
    new_uploading = data / "attachments" / "att_y.png.uploading"
    new_uploading.write_bytes(b"z")
    _age(old_uploading, 8)
    _age(real_attachment, 30)   # 오래된 진짜 첨부는 건드리지 않는다
    _age(new_uploading, 1)

    sys_tmp = tmp_path / "systmp"
    sys_tmp.mkdir()
    upd = sys_tmp / "broccoli-update"
    upd.mkdir()
    (upd / "Broccoli-Setup-0.5.3.exe").write_bytes(b"u" * 100)
    _age(upd / "Broccoli-Setup-0.5.3.exe", 9)
    _age(upd, 9)
    old_backup = sys_tmp / "broccoli-backup-old"
    old_backup.mkdir()
    (old_backup / "x.db").write_bytes(b"b")
    _age(old_backup, 9)
    fresh_hwp = sys_tmp / "broccoli-hwp-fresh"
    fresh_hwp.mkdir()
    _age(fresh_hwp, 1)
    old_ocr = sys_tmp / "brococr-old"
    old_ocr.mkdir()
    (old_ocr / "input.pdf").write_bytes(b"o" * 3)
    _age(old_ocr, 9)
    unrelated = sys_tmp / "my-notes"
    unrelated.mkdir()
    _age(unrelated, 30)

    # v0.5.4: 브라우저 핸드오프 재시도용 임시 프로필이 남은 것도 7일 지나면 정리한다
    browser_dir = data / "browser"
    browser_dir.mkdir(parents=True, exist_ok=True)
    old_fresh_profile = browser_dir / "profile-fresh-msedge-old"
    old_fresh_profile.mkdir()
    (old_fresh_profile / "Preferences").write_text("{}", encoding="utf-8")
    _age(old_fresh_profile, 8)
    new_fresh_profile = browser_dir / "profile-fresh-msedge-new"
    new_fresh_profile.mkdir()
    _age(new_fresh_profile, 1)

    report = maintenance.cleanup_old_files(settings, temp_root=sys_tmp)

    for gone in (old_log, old_rot, old_cache, old_trash, old_uploading, upd, old_backup, old_ocr, old_fresh_profile):
        assert not gone.exists(), gone
    for kept in (new_log, other_txt, new_cache, new_trash, real_attachment, new_uploading, fresh_hwp, unrelated,
                 new_fresh_profile):
        assert kept.exists(), kept
    assert report["days"] == 7
    assert report["logs"] == 2 and report["cache"] == 1 and report["trash"] == 1 and report["temp"] == 5
    assert report["files"] == 9
    assert report["bytes"] >= (50 + 30 + 2 + 1 + 7 + 100 + 1 + 3 + 2)


def test_cleanup_days_threshold_is_respected(settings, tmp_path):
    data = settings.data_dir
    (data / "logs").mkdir(parents=True, exist_ok=True)
    log = data / "logs" / "three-days.log"
    log.write_text("x", encoding="utf-8")
    _age(log, 3)
    sys_tmp = tmp_path / "systmp2"
    sys_tmp.mkdir()
    report = maintenance.cleanup_old_files(settings, days=7, temp_root=sys_tmp)
    assert log.exists() and report["logs"] == 0
    report = maintenance.cleanup_old_files(settings, days=2, temp_root=sys_tmp)
    assert not log.exists() and report["logs"] == 1


def test_start_cleanup_async_runs_in_background_thread(settings, monkeypatch):
    seen = {}
    done = threading.Event()

    def fake_cleanup(s, days=maintenance.CLEANUP_DAYS):
        seen["days"] = days
        seen["data_dir"] = s.data_dir
        done.set()
        return {}

    monkeypatch.setattr(maintenance, "cleanup_old_files", fake_cleanup)
    thread = maintenance.start_cleanup_async(settings)
    assert done.wait(3), "백그라운드 정리 스레드가 돌지 않았다"
    thread.join(3)
    assert seen["days"] == 7 and seen["data_dir"] == settings.data_dir
    assert thread.name == "broccoli-cleanup" and thread.daemon is True


def test_create_app_starts_cleanup_only_when_enabled(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(maintenance, "start_cleanup_async", lambda s: calls.append(s) or None)
    base = dict(token="t", reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    s_off = Settings(data_dir=tmp_path / "B-off", **base)
    init_db(s_off.db_path)
    create_app(s_off)
    assert calls == []
    s_on = Settings(data_dir=tmp_path / "B-on", background_cleanup_enabled=True, **base)
    init_db(s_on.db_path)
    create_app(s_on)
    assert calls == [s_on]
    # 실제 실행 진입(build_settings)은 정리를 켠다
    assert Settings(data_dir=tmp_path / "x").background_cleanup_enabled is False


# ── 4. browser_open 백엔드 자가 정리 (v0.5.4 재발 수정) ──────────────────
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402

from broccoli.core import browser as B  # noqa: E402
from broccoli.core import prompts  # noqa: E402
from broccoli.core import reflection  # noqa: E402
from broccoli.core import skills as SK  # noqa: E402

FAKE_BROWSER = Path(__file__).resolve().parents[1] / "tests" / "fakes" / "fake_browser.py"


def test_clear_profile_locks_only_removes_chromium_singleton_files(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    for name in ("SingletonLock", "SingletonSocket", "SingletonCookie", "lockfile"):
        (profile / name).write_text("stale", encoding="utf-8")
    for keep in ("Preferences", "Cookies", "Local State"):
        (profile / keep).write_text("user-data", encoding="utf-8")
    removed = B.clear_profile_locks(profile)
    assert sorted(removed) == ["SingletonCookie", "SingletonLock", "SingletonSocket", "lockfile"]
    for name in ("SingletonLock", "SingletonSocket", "SingletonCookie", "lockfile"):
        assert not (profile / name).exists()
    for keep in ("Preferences", "Cookies", "Local State"):
        assert (profile / keep).read_text(encoding="utf-8") == "user-data"
    assert B.clear_profile_locks(profile) == []      # 이미 깨끗하면 아무것도 하지 않는다
    assert set(B.PROFILE_LOCK_FILES) == {"SingletonLock", "SingletonSocket", "SingletonCookie", "lockfile"}


def _fast_browser_env(monkeypatch):
    monkeypatch.setattr(B, "PROFILE_LOCK_RETRY_S", 0.01)
    monkeypatch.setattr(B, "PROFILE_UNLOCK_WAIT_S", 0.05)
    monkeypatch.setattr(B, "list_profile_processes", lambda profile: [])
    monkeypatch.setattr(B, "_profile_processes_deep", lambda profile: [])
    monkeypatch.setattr(B, "terminate_profile_processes", lambda profile, **kw: [])
    monkeypatch.setattr(B.BrowserManager, "_wait_external_cdp",
                        lambda self, profile, headless, exe, wait_s=1.2: False)


def _seed_locks(profile: Path) -> None:
    profile.mkdir(parents=True, exist_ok=True)
    for name in B.PROFILE_LOCK_FILES:
        (profile / name).write_text("stale-lock", encoding="utf-8")


def test_handoff_exit_zero_retries_edge_with_fresh_profile_then_succeeds(tmp_path, monkeypatch):
    """Edge 가 exit 0 으로 넘겨져 실패하면 잔존 잠금을 치우고 새 임시 프로필(profile-fresh-*)로 Edge 재시도 1회 → 성공."""
    from broccoli.config import Settings
    s = Settings(data_dir=tmp_path / "Broccoli", token="t-handoff", reflection_enabled=False,
                 scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    edge_exe = tmp_path / "msedge.exe"
    edge_exe.write_bytes(b"")
    calls = []
    _fast_browser_env(monkeypatch)
    monkeypatch.setattr(B, "detect_browser", lambda preferred=None: str(edge_exe))
    monkeypatch.setattr(B, "launch_command", lambda exe: [sys.executable, "-c", "import sys; sys.exit(0)"])
    fallback_hits = []
    monkeypatch.setattr(B, "_alternate_browser_path", lambda exe: fallback_hits.append(exe) or str(tmp_path / "chrome.exe"))

    def popen(argv, **kw):
        joined = " ".join(argv)
        if "profile-fresh-" in joined:
            calls.append("fresh")
            return subprocess.Popen([sys.executable, str(FAKE_BROWSER)] + argv[2:], **kw)
        calls.append("handoff")
        return subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(0)"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    m = B.BrowserManager(s.data_dir, popen=popen, launch_timeout_s=8.0)
    _seed_locks(m.profile_dir)
    try:
        m.ensure(headless=True)
        assert m.running and m.headless is True
        assert m._binary == str(edge_exe)                       # Edge 유지 (Chrome 폴백 불필요)
        assert fallback_hits == []
        assert calls.count("fresh") == 1                        # 새 임시 프로필 재시도는 1회
        assert m.active_profile != m.profile_dir
        assert m.active_profile.name.startswith(B.FRESH_PROFILE_PREFIX)
        assert "profile-fresh-" in " ".join(m._fresh_profiles[0].parts)
        # 잔존 잠금 파일은 실행 전에 백엔드가 치웠다
        for name in B.PROFILE_LOCK_FILES:
            assert not (m.profile_dir / name).exists()
        assert len(json.loads((s.data_dir / "browser" / "fake_state.json").read_text(encoding="utf-8"))["launches"]) == 1
    finally:
        fresh = m.active_profile
        m.stop()
    assert not fresh.exists()                                    # 세션이 끝나면 임시 프로필은 정리된다
    assert m._fresh_profiles == []
    assert not list((s.data_dir / "browser").glob("profile-fresh-*"))


def test_handoff_exit_zero_falls_back_to_chrome_when_edge_keeps_failing(tmp_path, monkeypatch):
    """새 임시 프로필로 Edge 재시도도 실패하면 Chrome(chrome.exe)으로 자동 폴백해 반드시 연다."""
    from broccoli.config import Settings
    s = Settings(data_dir=tmp_path / "Broccoli", token="t-fallback", reflection_enabled=False,
                 scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    edge_exe = tmp_path / "msedge.exe"
    edge_exe.write_bytes(b"")
    chrome_exe = tmp_path / "chrome.exe"
    chrome_exe.write_bytes(b"")
    calls = []
    _fast_browser_env(monkeypatch)
    monkeypatch.setattr(B, "detect_browser", lambda preferred=None: str(edge_exe))
    monkeypatch.setattr(B, "_alternate_browser_path", lambda exe: str(chrome_exe))

    def fake_launch_command(exe):
        if Path(exe).name.lower().startswith("msedge"):
            return [sys.executable, "-c", "import sys; sys.exit(0)"]
        return [sys.executable, str(FAKE_BROWSER)]

    monkeypatch.setattr(B, "launch_command", fake_launch_command)

    def popen(argv, **kw):
        joined = " ".join(argv)
        if str(FAKE_BROWSER) in joined:
            calls.append("chrome")
        elif "profile-fresh-" in joined:
            calls.append("edge-fresh")
        else:
            calls.append("edge-handoff")
        return subprocess.Popen(argv, **kw)

    m = B.BrowserManager(s.data_dir, popen=popen, launch_timeout_s=8.0)
    _seed_locks(m.profile_dir)
    try:
        m.ensure(headless=True)
        assert m.running and m._binary == str(chrome_exe)        # Chrome 폴백으로 열렸다
        assert "edge-fresh" in calls and calls[-1] == "chrome"
        assert calls.count("edge-fresh") == 1                    # 임시 프로필 Edge 재시도는 1회
        assert m.active_profile == m.profile_dir                 # Chrome 은 정상 프로필에서 열렸다
        for name in B.PROFILE_LOCK_FILES:
            assert not (m.profile_dir / name).exists()
        assert len(json.loads((s.data_dir / "browser" / "fake_state.json").read_text(encoding="utf-8"))["launches"]) == 1
    finally:
        m.stop()
        B.reset_registry_for_tests()
    assert not list((s.data_dir / "browser").glob("profile-fresh-*"))


def test_browser_prompt_and_skill_cleanup_guards():
    # AI 가 browser_open 실패 때 shell_exec 진단을 반복하지 않도록 규칙·스킬 생성 기준을 막는다
    assert "browser_open 등 브라우저 도구가 실패하면 shell_exec" in prompts.HARD_RULES
    assert "Chrome 폴백은 백엔드가 스스로 한다" in prompts.HARD_RULES
    assert "browser_open 실패 같은 도구 오류를 shell_exec" in reflection.SKILL_PROMPT
    assert "browser_open-실패-원인-진단" in SK.LEGACY_AUTO_SKILLS


def _write_skill(settings, slug, source):
    folder = SK.skills_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    text = (
        "---\n"
        "name: browser_open 실패 원인 진단\n"
        "description: browser_open 실패를 진단할 때 쓴다\n"
        "triggers: [\"browser_open\", \"종료 코드 0\"]\n"
        "version: 2\n"
        "enabled: true\n"
        f"source: {source}\n"
        "---\n\n## 언제 쓰나\n\n구버전 자동 진단 스킬.\n"
    )
    (folder / f"{slug}.md").write_text(text, encoding="utf-8")


def test_bootstrap_retires_legacy_auto_diagnostic_skill(settings):
    slug = "browser_open-실패-원인-진단"
    _write_skill(settings, slug, "auto")
    conn = connect(settings.db_path)
    try:
        SK.bootstrap(settings, conn)
        assert not (SK.skills_dir(settings) / f"{slug}.md").exists()
        trashed = list(SK.trash_dir(settings).glob(f"*_{slug}.md"))
        assert len(trashed) == 1                       # 되돌릴 수 있게 보관함으로 옮긴다
        row = conn.execute("SELECT slug FROM skills WHERE slug = ?", (slug,)).fetchone()
        assert row is None
        # 사용자가 직접 만든 스킬(source: user)은 건드리지 않는다
        _write_skill(settings, slug, "user")
        assert SK.retire_legacy_auto_skills(settings, conn) == []
        assert (SK.skills_dir(settings) / f"{slug}.md").is_file()
    finally:
        conn.close()


# ── 5. v0.5.4 근본 원인(실측) — 상속된 __COMPAT_LAYER 제거 + 기본 브라우저 설정 ──────────
def test_browser_child_env_strips_compat_layer_and_chromium_pipes():
    base = {"__COMPAT_LAYER": "DetectorsAppHealth", "Path": "C:\\x", "CHROME_CRASHPAD_PIPE_NAME": "\\\\.\\pipe\\crashpad_1",
            "chrome_headless": "1", "TEMP": "T", "KEEP_ME": "1"}
    env = B.browser_child_env(base)
    assert "__COMPAT_LAYER" not in env and "CHROME_CRASHPAD_PIPE_NAME" not in env and "chrome_headless" not in env
    assert env["KEEP_ME"] == "1" and env["TEMP"] == "T" and env["Path"] == "C:\\x"
    assert "__COMPAT_LAYER" in base            # 원본 dict 는 그대로 둔다
    # 실제 환경에서도 __COMPAT_LAYER 를 물려주지 않는다(실측: 있으면 msedge 가 exit 0 으로 끝난다)
    old = os.environ.get("__COMPAT_LAYER")
    os.environ["__COMPAT_LAYER"] = "DetectorsAppHealth"
    try:
        assert "__COMPAT_LAYER" not in B.browser_child_env()
    finally:
        if old is None:
            os.environ.pop("__COMPAT_LAYER", None)
        else:
            os.environ["__COMPAT_LAYER"] = old


def test_launch_passes_sanitized_env_to_browser_process(tmp_path, monkeypatch):
    """부모가 __COMPAT_LAYER=DetectorsAppHealth 를 물려받았어도 브라우저 자식에게는 넘기지 않는다."""
    from broccoli.config import Settings
    s = Settings(data_dir=tmp_path / "Broccoli", token="t-env", reflection_enabled=False,
                 scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    _fast_browser_env(monkeypatch)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    monkeypatch.setenv("__COMPAT_LAYER", "DetectorsAppHealth")
    monkeypatch.setattr(B, "_windows_process_rows_powershell", lambda: [])
    seen = []

    def popen(argv, **kw):
        seen.append(kw.get("env"))
        return subprocess.Popen(argv, **kw)

    m = B.BrowserManager(s.data_dir, popen=popen, launch_timeout_s=8.0)
    try:
        m.ensure(headless=True)
        assert m.running
        assert seen and isinstance(seen[-1], dict)
        assert "__COMPAT_LAYER" not in {str(k).upper() for k in seen[-1]}
    finally:
        m.stop()
        B.reset_registry_for_tests()


def test_app_drops_inherited_detectors_compat_layer(monkeypatch):
    monkeypatch.setenv("__COMPAT_LAYER", "DetectorsAppHealth")
    app_mod._drop_inherited_compat_layer()
    assert "__COMPAT_LAYER" not in os.environ
    monkeypatch.setenv("__COMPAT_LAYER", "DetectorsAppHealth RUNASADMIN")
    app_mod._drop_inherited_compat_layer()
    assert os.environ["__COMPAT_LAYER"] == "RUNASADMIN"     # 다른 호환성 계층은 보존
    monkeypatch.delenv("__COMPAT_LAYER", raising=False)
    app_mod._drop_inherited_compat_layer()                  # 없어도 조용히 넘어간다
    assert "__COMPAT_LAYER" not in os.environ


def test_detect_browser_respects_preferred_browser(monkeypatch, tmp_path):
    monkeypatch.delenv("BROCCOLI_BROWSER_PATH", raising=False)
    edge = tmp_path / "msedge.exe"
    chrome = tmp_path / "chrome.exe"
    edge.write_bytes(b"")
    chrome.write_bytes(b"")
    monkeypatch.setattr(B, "_browser_candidates", lambda: [str(edge), str(chrome)])
    assert B.browser_kind(str(edge)) == "edge" and B.browser_kind(str(chrome)) == "chrome"
    assert B.browser_kind("C:/x/firefox.exe") == ""
    assert B.detect_browser() == str(edge)                   # 기본값은 Edge
    assert B.detect_browser("edge") == str(edge)
    assert B.detect_browser("chrome") == str(chrome)         # 설정에서 Chrome 을 고르면 Chrome 먼저
    chrome.unlink()
    assert B.detect_browser("chrome") == str(edge)           # Chrome 미설치 → Edge 로 폴백
    edge.unlink()
    assert B.detect_browser("chrome") is None
    monkeypatch.setattr(B, "_browser_candidates", lambda: [])
    assert B._alternate_browser_path(str(edge)) is None


def test_default_browser_setting_api_and_db(settings, tmp_path, monkeypatch):
    # 기본 브라우저 설정 저장·기본값·검증·BrowserManager 가 DB 설정을 읽는지
    from fastapi.testclient import TestClient
    s = Settings(data_dir=tmp_path / "Broccoli-setting", host="127.0.0.1", port=8765, token="t-setting",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    with TestClient(create_app(s), base_url="http://127.0.0.1") as client:
        auth = {"Authorization": "Bearer t-setting"}
        snap = client.get("/api/settings", headers=auth).json()
        assert snap["settings"]["browser.default_browser"] == "edge"     # 기본값 Edge
        r = client.put("/api/settings", headers=auth, json={"browser.default_browser": "chrome"})
        assert r.status_code == 200 and r.json()["settings"]["browser.default_browser"] == "chrome"
        r = client.put("/api/settings", headers=auth, json={"browser.default_browser": "Chrome"})
        assert r.status_code == 200 and r.json()["settings"]["browser.default_browser"] == "chrome"
        for bad in ("firefox", "", None, 1, True):
            r = client.put("/api/settings", headers=auth, json={"browser.default_browser": bad})
            assert r.status_code == 422, (bad, r.text)
        assert client.get("/api/settings", headers=auth).json()["settings"]["browser.default_browser"] == "chrome"

    m = B.BrowserManager(s.data_dir)
    assert m._preferred_browser() == "chrome"
    conn = connect(s.db_path)
    try:
        repo.set_setting(conn, "browser.default_browser", "firefox")   # 이상한 값이면 기본 Edge 로 해석
    finally:
        conn.close()
    assert m._preferred_browser() == "edge"
    assert B.BrowserManager(tmp_path / "no-db")._preferred_browser() == "edge"


def test_launch_uses_default_browser_setting(settings, monkeypatch):
    """설정에서 고른 기본 브라우저(Chrome)로 먼저 띄우고, 실패할 때만 나머지(Edge)로 폴백한다."""
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "browser.default_browser", "chrome")
    finally:
        conn.close()
    _fast_browser_env(monkeypatch)
    monkeypatch.setattr(B, "_windows_process_rows_powershell", lambda: [])
    monkeypatch.delenv("BROCCOLI_BROWSER_PATH", raising=False)
    bin_dir = Path(settings.data_dir) / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    edge = bin_dir / "msedge.exe"
    chrome = bin_dir / "chrome.exe"
    edge.write_bytes(b"")
    chrome.write_bytes(b"")
    monkeypatch.setattr(B, "_browser_candidates", lambda: [str(edge), str(chrome)])
    monkeypatch.setattr(B, "launch_command", lambda exe: [sys.executable, str(FAKE_BROWSER)])
    m = B.BrowserManager(settings.data_dir, launch_timeout_s=8.0)
    try:
        m.ensure(headless=True)
        assert m.running and m._binary == str(chrome)       # Chrome 우선
    finally:
        m.stop()
        B.reset_registry_for_tests()


def test_settings_ui_has_default_browser_picker(client):
    js = client.get("/settings.js").text
    for needle in ['id="set-default-browser"', 'data-default-browser="edge"', 'data-default-browser="chrome"',
                   '"browser.default_browser": kind', "기본 브라우저를 Chrome으로 바꿨어요", "기본 브라우저"]:
        assert needle in js, needle
