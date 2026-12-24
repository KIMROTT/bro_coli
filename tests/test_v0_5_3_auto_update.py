"""v0.5.3 — 인앱 원클릭 자동 업데이트: 릴리스 자산·SHA-256 검증·도우미 스크립트·무음 설치·사용자 데이터 보존 가드."""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import sqlite3
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest

from broccoli.config import APP_VERSION
from broccoli.core import updates
from broccoli.db import repo
from broccoli.db.connection import connect

ROOT = Path(__file__).resolve().parents[1]
NOTES = "## 브로, 콜리 v9.9.9\n- 변경점"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@contextmanager
def _serve(directory: Path):
    """로컬 정적 HTTP 서버(127.0.0.1:임의포트) — loopback 은 safe_asset_url 이 허용한다."""

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, *args):  # 조용히
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _payload(tag="v9.9.9", *, assets=None, body=NOTES, html_url="https://github.com/KIMROTT/bro_coli/releases/tag/v9.9.9"):
    return {"tag_name": tag, "html_url": html_url, "name": f"브로, 콜리 {tag}", "body": body,
            "published_at": "2026-12-18T00:00:00Z", "assets": assets or []}


# ── 1. 릴리스 자산에서 설치 파일·SHA-256 찾기 ─────────────────────────
def test_resolve_asset_prefers_matching_installer_and_digest(monkeypatch):
    assets = [
        {"name": "Broccoli-Setup-9.9.8.exe", "size": 10, "digest": "sha256:" + "1" * 64,
         "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.8/Broccoli-Setup-9.9.8.exe"},
        {"name": "Broccoli-Setup-9.9.9.exe", "size": 123, "digest": "sha256:" + "a" * 64,
         "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/Broccoli-Setup-9.9.9.exe"},
        {"name": "notes.txt", "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/notes.txt"},
    ]
    asset = updates._resolve_asset(_payload(assets=assets), "9.9.9")
    assert asset == {"name": "Broccoli-Setup-9.9.9.exe", "size": 123, "sha256": "a" * 64,
                     "url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/Broccoli-Setup-9.9.9.exe"}
    # 설치 파일 자산이 없으면 None
    assert updates._resolve_asset(_payload(assets=[assets[2]]), "9.9.9") is None
    # digest 가 없으면 .sha256 자산에서 읽는다
    asset_no_digest = {"name": "Broccoli-Setup-9.9.9.exe", "size": 123,
                       "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/Broccoli-Setup-9.9.9.exe"}
    sidecar = {"name": "Broccoli-Setup-9.9.9.exe.sha256",
               "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/Broccoli-Setup-9.9.9.exe.sha256"}
    seen = []
    monkeypatch.setattr(updates, "_http_get_text", lambda url, timeout=8.0: seen.append(url) or f"{'c' * 64}  Broccoli-Setup-9.9.9.exe\n")
    asset2 = updates._resolve_asset(_payload(assets=[asset_no_digest, sidecar]), "9.9.9")
    assert asset2["sha256"] == "c" * 64 and seen and seen[0].endswith(".sha256")
    # 해시 파일도 digest 도 없으면 릴리스 노트의 64자리 hex 를 쓴다
    asset3 = updates._resolve_asset(_payload(assets=[asset_no_digest], body=f"SHA-256: {'b' * 64}\n"), "9.9.9")
    assert asset3["sha256"] == "b" * 64
    # 어디에도 해시가 없으면 빈 문자열 → 자동 업데이트 불가(수동 내려받기)
    asset4 = updates._resolve_asset(_payload(assets=[asset_no_digest], body="해시 없음"), "9.9.9")
    assert asset4["sha256"] == ""


def test_check_records_asset_and_can_self_update_only_when_installed(settings, monkeypatch):
    payload = _payload(assets=[{"name": "Broccoli-Setup-9.9.9.exe", "size": 100, "digest": "sha256:" + "a" * 64,
                                "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/Broccoli-Setup-9.9.9.exe"}])
    monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": payload)
    conn = connect(settings.db_path)
    try:
        monkeypatch.setattr(updates, "is_installed_app", lambda: False)
        st = updates.check(conn, force=True)
        assert st["has_update"] is True and st["installable"] is False and st["can_self_update"] is False
        assert st["asset"]["name"] == "Broccoli-Setup-9.9.9.exe" and st["asset"]["sha256"] == "a" * 64
        assert repo.get_setting(conn, "updates.last_check")["asset"]["sha256"] == "a" * 64   # 캐시에 자산 정보 저장
        # 설치판(EXE)이면 [지금 업데이트] 가능
        monkeypatch.setattr(updates, "is_installed_app", lambda: True)
        st2 = updates.status(conn)
        assert st2["installable"] is True and st2["can_self_update"] is True
        # 이미 최신이면 업데이트 없음
        monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": _payload(tag=f"v{APP_VERSION}"))
        st3 = updates.check(conn, force=True)
        assert st3["has_update"] is False and st3["can_self_update"] is False
        # 해시를 찾지 못하면 자동 업데이트 불가
        monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": _payload(assets=[{
            "name": "Broccoli-Setup-9.9.9.exe", "browser_download_url": "https://github.com/KIMROTT/bro_coli/releases/download/v9.9.9/Broccoli-Setup-9.9.9.exe"}]))
        st4 = updates.check(conn, force=True)
        assert st4["has_update"] is True and st4["can_self_update"] is False and st4["asset"]["sha256"] == ""
    finally:
        conn.close()


# ── 2. 내려받기 + SHA-256 검증 ─────────────────────────────────────
def test_download_installer_verifies_sha256_and_cleans_old_files(tmp_path):
    www = tmp_path / "www"
    www.mkdir()
    data = b"MZ" + os.urandom(64 * 1024)
    name = "Broccoli-Setup-9.9.9.exe"
    (www / name).write_bytes(data)
    sha = _sha(data)
    dl_dir = tmp_path / "dl"
    dl_dir.mkdir()
    (dl_dir / "Broccoli-Setup-9.9.8.exe").write_bytes(b"old")       # 예전에 받아 둔 다른 버전
    with _serve(www) as base:
        st = {"latest": "9.9.9", "asset": {"name": name, "url": f"{base}/{name}", "sha256": sha, "size": len(data)}}
        res = updates.download_installer(st, dest_dir=dl_dir)
    dest = Path(res["path"])
    assert res["ok"] is True and res["sha256"] == sha and res["size"] == len(data) and res["version"] == "9.9.9"
    assert dest == dl_dir / name and dest.read_bytes() == data
    assert not list(dl_dir.glob("*.part"))
    assert sorted(p.name for p in dl_dir.glob("Broccoli-Setup-*.exe")) == [name]   # 옛 버전 파일은 정리


def test_download_installer_rejects_mismatched_hash_and_removes_file(tmp_path):
    www = tmp_path / "www"
    www.mkdir()
    name = "Broccoli-Setup-9.9.9.exe"
    (www / name).write_bytes(b"MZ tampered installer")
    dl_dir = tmp_path / "dl"
    with _serve(www) as base:
        st = {"latest": "9.9.9", "asset": {"name": name, "url": f"{base}/{name}", "sha256": "0" * 64}}
        with pytest.raises(updates.UpdateError) as err:
            updates.download_installer(st, dest_dir=dl_dir)
    assert "SHA-256" in str(err.value)
    assert not list(dl_dir.glob("*"))               # 불일치 파일은 남기지 않는다


def test_download_installer_requires_sha_safe_url_and_valid_name(tmp_path):
    base = {"latest": "9.9.9", "asset": {"name": "Broccoli-Setup-9.9.9.exe", "url": "https://example.com/Broccoli-Setup-9.9.9.exe", "sha256": "a" * 64}}
    with pytest.raises(updates.UpdateError):
        updates.download_installer({**base, "asset": {**base["asset"], "sha256": ""}}, dest_dir=tmp_path)
    with pytest.raises(updates.UpdateError):
        updates.download_installer({**base, "asset": {**base["asset"], "url": "http://evil.example.com/x.exe"}}, dest_dir=tmp_path)
    with pytest.raises(updates.UpdateError):
        updates.download_installer({**base, "asset": {**base["asset"], "name": "evil.exe"}}, dest_dir=tmp_path)
    with pytest.raises(updates.UpdateError):
        updates.download_installer({**base, "asset": {**base["asset"], "name": "../Broccoli-Setup-9.9.9.exe"}}, dest_dir=tmp_path)
    assert updates.safe_asset_url("https://github.com/x") and updates.safe_asset_url("http://127.0.0.1:1234/x")
    assert not updates.safe_asset_url("http://github.com/x") and not updates.safe_asset_url("file:///c:/x.exe")


def test_verified_installer_accepts_only_matching_file_in_temp_dir(tmp_path, monkeypatch):
    upd = tmp_path / "upd"
    upd.mkdir()
    monkeypatch.setattr(updates, "update_dir", lambda: upd)
    name = "Broccoli-Setup-9.9.9.exe"
    data = b"MZ verified installer"
    (upd / name).write_bytes(data)
    st = {"latest": "9.9.9", "asset": {"name": name, "sha256": _sha(data), "url": "https://example.com/" + name}}
    got = updates.verified_installer(st)
    assert got and got["path"] == str(upd / name) and got["sha256"] == _sha(data)
    (upd / name).write_bytes(b"MZ swapped after download")       # 내려받은 뒤 파일이 바뀌면 거부
    assert updates.verified_installer(st) is None


# ── 3. 도우미 스크립트(종료 → 무음 설치 → 임시 파일 삭제 → 새 EXE 실행) ──
def test_helper_script_order_flags_and_quoting():
    script = updates.build_helper_script(
        installer_path=r"C:\Temp\O'Brien\Broccoli-Setup-9.9.9.exe",
        install_exe=r"C:\Users\me\AppData\Local\Programs\Broccoli\Broccoli.exe",
        app_pid=4321, log_path=r"C:\Temp\broccoli-update\broccoli-update-helper.log")
    assert "$AppPid = 4321" in script
    assert "O''Brien" in script                                   # PowerShell 작은따옴표 리터럴 이스케이프
    assert "$argsList = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS', '/FORCECLOSEAPPLICATIONS', '/DIR=\"C:\\Users\\me\\AppData\\Local\\Programs\\Broccoli\"')" in script
    # 도우미는 지금 실행 중인 EXE 가 있는 폴더에 덮어쓴다(/DIR) — 사용자 데이터 폴더가 아니다
    assert 'C:\\Temp\\O\'Brien' not in script.split("$argsList")[1].split("\n")[0]
    assert "CloseMainWindow()" in script and "Get-Process -Name 'Broccoli'" in script and ".Kill()" in script
    steps = [
        script.index("CloseMainWindow()"),                       # ① 실행 중 Broccoli 종료
        script.index("Get-Process -Name 'Broccoli'"),
        script.index("Start-Process -FilePath $Installer -ArgumentList $argsList -PassThru -Wait"),   # ② 무음 설치
        script.index("Remove-Item -LiteralPath $Installer -Force"),                                   # ③ 임시 설치 파일 삭제
        script.index("Start-Process -FilePath $InstallExe"),                                          # ④ 새 EXE 실행
        script.index("Remove-Item -LiteralPath $MyInvocation.MyCommand.Path"),                        # 도우미 자체 정리
    ]
    assert steps == sorted(steps)
    # 사용자 데이터 폴더를 지우거나 건드리는 명령이 없다
    assert "Remove-Item -Recurse" not in script and "AppData\\Roaming" not in script and "\\Broccoli\\data" not in script
    assert script.count("Remove-Item") == 2 and "Add-Content -LiteralPath $LogPath" in script


def test_install_downloaded_requires_installed_exe_and_writes_helper(tmp_path, monkeypatch):
    installer = tmp_path / "Broccoli-Setup-9.9.9.exe"
    installer.write_bytes(b"MZ" + b"\x00" * 2048)
    dl = {"ok": True, "path": str(installer), "name": installer.name, "sha256": _sha(installer.read_bytes()), "size": 2050, "version": "9.9.9"}
    # 개발 실행(설치판 아님)에서는 자동 교체를 거부한다
    monkeypatch.setattr(updates, "is_installed_app", lambda: False)
    with pytest.raises(updates.UpdateError) as err:
        updates.install_downloaded(dl, dry_run=True)
    assert "설치된 앱" in str(err.value)
    # 설치판이면 도우미 스크립트를 만들고(dry_run 이면 실행·종료 안 함)
    monkeypatch.setattr(updates, "is_installed_app", lambda: True)
    monkeypatch.setattr(updates, "app_exe_path", lambda: r"C:\Users\me\AppData\Local\Programs\Broccoli\Broccoli.exe")
    tmp = tmp_path / "helper"
    res = updates.install_downloaded(dl, app_pid=777, tmp_dir=tmp, dry_run=True)
    sp = Path(res["script"])
    assert res["ok"] is True and res["helper_pid"] == 0 and sp == tmp / updates.HELPER_SCRIPT_NAME and sp.is_file()
    text = sp.read_text(encoding="utf-8-sig")
    assert "$AppPid = 777" in text and str(installer) in text and "/VERYSILENT" in text
    assert res["install_exe"].endswith(r"Programs\Broccoli\Broccoli.exe") and res["installer"] == str(installer)
    # 실행 경로: 도우미 분리 실행 + 앱 종료 예약
    launched, exited = [], []

    def fake_launch(script_path, log_path=None):
        launched.append(str(script_path))
        return 5555

    monkeypatch.setattr(updates, "launch_helper", fake_launch)
    monkeypatch.setattr(updates, "request_exit", lambda delay=0.7: exited.append(delay))
    res2 = updates.install_downloaded(dl, app_pid=777, tmp_dir=tmp, dry_run=False)
    assert res2["helper_pid"] == 5555 and launched == [str(sp)] and exited == [0.7]


# ── 4. API: 확인 → 내려받기 → 설치 ───────────────────────────────
def test_update_api_download_then_install_flow(client, auth, monkeypatch, tmp_path):
    # 최신 버전 상태(캐시 없음)에서는 [지금 업데이트] 단계가 409
    assert client.post("/api/updates/download", headers=auth).status_code == 409
    www = tmp_path / "www"
    www.mkdir()
    name = "Broccoli-Setup-9.9.9.exe"
    data = b"MZ" + b"\x01" * 8192
    (www / name).write_bytes(data)
    sha = _sha(data)
    dl_dir = tmp_path / "upd"
    install_exe = tmp_path / "install" / "Broccoli.exe"
    with _serve(www) as base:
        payload = _payload(assets=[{"name": name, "size": len(data), "digest": "sha256:" + sha, "browser_download_url": f"{base}/{name}"}])
        monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": payload)
        monkeypatch.setattr(updates, "is_installed_app", lambda: True)
        monkeypatch.setattr(updates, "app_exe_path", lambda: str(install_exe))
        monkeypatch.setattr(updates, "update_dir", lambda: dl_dir)
        st = client.post("/api/updates/check", headers=auth).json()
        assert st["has_update"] is True and st["can_self_update"] is True and st["asset"]["sha256"] == sha
        # 내려받기 전에 설치 요청 → 409
        assert client.post("/api/updates/install", headers=auth).status_code == 409
        dl = client.post("/api/updates/download", headers=auth)
        assert dl.status_code == 200, dl.text
        body = dl.json()
        assert body["ok"] is True and body["sha256"] == sha and body["name"] == name and Path(body["path"]).parent == dl_dir
        assert Path(body["path"]).read_bytes() == data
        exited = []
        monkeypatch.setattr(updates, "launch_helper", lambda script_path, log_path=None: 4242)
        monkeypatch.setattr(updates, "request_exit", lambda delay=0.7: exited.append(delay))
        inst = client.post("/api/updates/install", headers=auth)
        assert inst.status_code == 200, inst.text
        info = inst.json()
        assert info["ok"] is True and info["helper_pid"] == 4242 and info["version"] == "9.9.9"
        script = Path(info["script"])
        assert script.is_file() and script.name == updates.HELPER_SCRIPT_NAME
        text = script.read_text(encoding="utf-8-sig")
        assert "/VERYSILENT" in text and "/SUPPRESSMSGBOXES" in text and "/NORESTART" in text
        assert str(Path(body["path"])) in text and str(install_exe) in text
        assert exited == [0.7]                    # 앱은 스스로 종료 예약
        # 설치 파일 자체는 도우미가 지우는 몫 — 여기서는 아직 존재
        assert Path(body["path"]).is_file()
    # 개발 모드(설치판 아님)는 자동 업데이트를 거부
    monkeypatch.setattr(updates, "is_installed_app", lambda: False)
    monkeypatch.setattr(updates, "update_dir", lambda: dl_dir)
    r = client.post("/api/updates/download", headers=auth)
    assert r.status_code == 409 and "설치된 앱" in r.json()["error"]["message"]


# ── 5. 사용자 데이터(%LOCALAPPDATA%\\Broccoli) 보존 ────────────────
def test_installer_script_only_writes_program_folder_and_never_user_data():
    iss = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    assert "DefaultDirName={autopf}\\Broccoli" in iss            # 프로그램 폴더(사용자 단위 Programs\Broccoli)
    assert not any(line.strip().lower() == "[uninstalldelete]" for line in iss.splitlines())   # 제거해도 데이터 보존
    files = iss[iss.index("[Files]"):iss.index("[Icons]")]
    assert 'DestDir: "{app}"' in files and files.count("DestDir:") == 1              # 설치 대상은 {app} 하나뿐
    # 업그레이드 시 이전 버전 전용 파일 정리도 프로그램 폴더({app}) 안의 PyInstaller 내부 폴더만 대상
    assert 'Type: filesandordirs; Name: "{app}\\_internal"' in iss
    assert iss.count("Type: filesandordirs") == 1 and "{userappdata}" not in iss.lower() and "data\\broccoli.db" not in iss.lower()
    assert "PrivilegesRequired=lowest" in iss
    # 도우미 스크립트도 설치 파일·자기 자신 외에는 아무것도 지우지 않는다
    script = updates.build_helper_script(installer_path=r"C:\Temp\Broccoli-Setup-9.9.9.exe",
                                         install_exe=r"C:\Programs\Broccoli\Broccoli.exe", app_pid=1, log_path=r"C:\Temp\h.log")
    assert "Remove-Item -Recurse" not in script and "vault" not in script.lower() and "broccoli.db" not in script.lower()
    # 업데이트 코드는 사용자 DB·금고·기억 폴더를 지우는 경로를 부르지 않는다
    src = Path(updates.__file__).read_text(encoding="utf-8")
    for forbidden in ("shutil", "rmtree", "data_dir", "vault", "broccoli.db", "SOUL.md", "MEMORY.md"):
        assert forbidden not in src, forbidden
    from broccoli import app as app_mod
    app_src = Path(app_mod.__file__).read_text(encoding="utf-8")
    assert "_updates.set_exit_hook(" in app_src and "window.destroy()" in app_src


def test_update_ui_exposes_install_button_and_flow(client, auth):
    js = client.get("/settings.js").text
    for needle in ("지금 업데이트", "m37-upd-install", "startAutoUpdate", "can_self_update", '"/api/updates/download"',
                   '"/api/updates/install"', "SHA-256", "설치된 앱(EXE)에서만"):
        assert needle in js, needle
    # 라우트 존재 확인(문서 엔드포인트는 닫혀 있다) — 최신 버전 상태에서도 새 라우트는 404 가 아니라 409/200 을 돌려준다
    r = client.post("/api/updates/download", headers=auth)
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_state"
    r = client.post("/api/updates/install", headers=auth)
    assert r.status_code == 409
    assert client.post("/api/system/presence", headers=auth, json={"focused": False, "view": "chat", "session_id": ""}).status_code == 200


@pytest.mark.skipif(not os.environ.get("BROCCOLI_TEST_SETUP_EXE"),
                    reason="BROCCOLI_TEST_SETUP_EXE 에 실제 Broccoli-Setup-*.exe 경로를 주면 무음 설치 덮어쓰기·데이터 보존을 실측합니다")
def test_real_installer_overwrites_program_only_and_preserves_user_data(tmp_path):
    setup = Path(os.environ["BROCCOLI_TEST_SETUP_EXE"])
    assert setup.is_file(), setup
    install_dir = tmp_path / "install" / "Broccoli"
    install_dir.mkdir(parents=True)
    (install_dir / "Broccoli.exe").write_bytes(b"old-exe-placeholder")      # 이전 EXE
    (install_dir / "_internal").mkdir()
    (install_dir / "_internal" / "old-only.txt").write_text("old version file", encoding="utf-8")
    # 사용자 데이터 폴더(대화 DB·기억·금고·성격)
    data_dir = tmp_path / "userdata" / "Broccoli"
    (data_dir / "data").mkdir(parents=True)
    (data_dir / "SOUL.md").write_text("# 정체성과 태도\n보존 확인용 성격", encoding="utf-8")
    (data_dir / "MEMORY.md").write_text("- 보존 확인용 기억", encoding="utf-8")
    (data_dir / "vault.dat").write_bytes(b"\x00\x01vault-bytes-keep\xff" * 8)
    dbp = data_dir / "data" / "broccoli.db"
    con = sqlite3.connect(dbp)
    con.execute("CREATE TABLE keep_conversation(id INTEGER PRIMARY KEY, body TEXT)")
    con.execute("INSERT INTO keep_conversation(body) VALUES ('사용자 대화 보존 확인')")
    con.commit()
    con.close()
    before = {p.relative_to(data_dir).as_posix(): _sha(p.read_bytes()) for p in data_dir.rglob("*") if p.is_file()}
    try:
        res = subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={install_dir}"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        assert res.returncode == 0
        assert (install_dir / "Broccoli.exe").stat().st_size > 1_000_000       # 새 EXE 로 덮어쓰기
        assert (install_dir / "_internal").is_dir() and not (install_dir / "_internal" / "old-only.txt").exists()
        assert (install_dir / "LICENSE").is_file() or (install_dir / "_internal" / "LICENSE").is_file()
        after = {p.relative_to(data_dir).as_posix(): _sha(p.read_bytes()) for p in data_dir.rglob("*") if p.is_file()}
        assert after == before                                                  # 데이터 폴더는 바이트 단위로 그대로
        con = sqlite3.connect(dbp)
        assert con.execute("SELECT body FROM keep_conversation").fetchone()[0] == "사용자 대화 보존 확인"
        con.close()
    finally:
        unins = install_dir / "unins000.exe"
        if unins.exists():
            subprocess.run([str(unins), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
