"""M4-12: broccoli 이름 일원화 — DB/패키지/환경변수/JS 전역/.broccoli.md + 옛 데이터 안전 자동 마이그레이션."""

from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from broccoli import config
from broccoli.api.app import create_app
from broccoli.config import DB_FILENAME, LEGACY_DB_FILENAME, Settings
from broccoli.core import backup
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db, migrate_legacy_db

TEST_TOKEN = "test-launch-token-1234567890"
AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}


def test_db_filename_is_broccoli_and_legacy_env_still_read(tmp_path: Path, monkeypatch):
    s = Settings(data_dir=tmp_path, token="t")
    assert s.db_path == tmp_path / "data" / DB_FILENAME == tmp_path / "data" / "broccoli.db"
    monkeypatch.setenv("BROCCOLI_DATA_DIR", str(tmp_path / "new"))
    assert config.default_data_dir() == (tmp_path / "new").resolve()
    # 새 환경변수가 없을 때만 옛 이름을 호환으로 읽는다
    monkeypatch.delenv("BROCCOLI_DATA_DIR")
    monkeypatch.setenv("HERMES_KR_DATA_DIR", str(tmp_path / "old"))
    assert config.default_data_dir() == (tmp_path / "old").resolve()
    monkeypatch.setenv("BROCCOLI_DATA_DIR", str(tmp_path / "new2"))
    assert config.default_data_dir() == (tmp_path / "new2").resolve()


def test_existing_legacy_db_migrates_on_init_db_and_keeps_data(tmp_path: Path):
    data_dir = tmp_path / "Broccoli"
    db_dir = data_dir / "data"
    db_dir.mkdir(parents=True)
    legacy = db_dir / LEGACY_DB_FILENAME
    init_db(legacy)   # 옛 이름 DB 를 실제 스키마로 만든다(이름이 달라 자동 마이그레이션 대상 아님)
    conn = connect(legacy)
    try:
        session = repo.create_session(conn, "옛 대화")
        repo.add_message(conn, session["id"], "user", "잃어버리면 안 되는 메시지")
        repo.set_setting(conn, "onboarding_done", True)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()

    target = db_dir / DB_FILENAME
    assert init_db(target) == config.SCHEMA_VERSION
    assert target.is_file() and not legacy.exists()
    backups = list(db_dir.glob("legacy-db-backup-*.db"))
    assert len(backups) == 1 and backups[0].stat().st_size > 0
    conn = connect(target)
    try:
        rows = repo.list_sessions(conn)
        assert [r["title"] for r in rows] == ["옛 대화"]
        assert repo.list_messages(conn, rows[0]["id"])[0]["content"] == "잃어버리면 안 되는 메시지"
        assert repo.get_setting(conn, "onboarding_done", False) is True
    finally:
        conn.close()
    # 두 번째 실행은 아무것도 바꾸지 않는다(멱등)
    assert init_db(target) == config.SCHEMA_VERSION
    assert len(list(db_dir.glob("legacy-db-backup-*.db"))) == 1


def test_create_app_migrates_before_first_request(tmp_path: Path):
    s = Settings(data_dir=tmp_path / "app", token=TEST_TOKEN, reflection_enabled=False, scheduler_enabled=False)
    db_dir = s.data_dir / "data"
    db_dir.mkdir(parents=True)
    legacy = db_dir / LEGACY_DB_FILENAME
    init_db(legacy)
    with TestClient(create_app(s), base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").json()["ok"] is True
        listed = client.get("/api/sessions", headers=AUTH)
        assert listed.status_code == 200
    assert s.db_path.is_file() and not legacy.exists()


def test_both_dbs_existing_new_one_wins_without_touching_legacy(tmp_path: Path):
    db_dir = tmp_path / "both" / "data"
    db_dir.mkdir(parents=True)
    legacy = db_dir / LEGACY_DB_FILENAME
    new = db_dir / DB_FILENAME
    init_db(new)
    legacy.write_bytes(b"old")
    assert migrate_legacy_db(new) is None
    assert legacy.read_bytes() == b"old"
    conn = connect(new)
    try:
        assert conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 1
    finally:
        conn.close()


def test_legacy_backup_zip_with_old_db_member_restores(tmp_path: Path):
    a = Settings(data_dir=tmp_path / "a", token="", reflection_enabled=False)
    a.data_dir.mkdir(parents=True)
    init_db(a.db_path)
    conn = connect(a.db_path)
    try:
        session = repo.create_session(conn, "백업 대화")
        repo.add_message(conn, session["id"], "user", "옛 백업에서도 살아남는다")
    finally:
        conn.close()
    payload, manifest = backup.build_backup_bytes(a)
    assert "data/broccoli.db" in manifest["files"]
    # 옛 zip 처럼 data/hermes.db 멤버로 바꿔서 복원해 본다
    src_zip = tmp_path / "old.zip"
    with zipfile.ZipFile(src_zip, "w") as zf:
        with zipfile.ZipFile(__import__("io").BytesIO(payload)) as zin:
            for name in zin.namelist():
                data = zin.read(name)
                if name == "data/broccoli.db":
                    name = "data/hermes.db"
                zf.writestr(name, data)
    b = Settings(data_dir=tmp_path / "b", token="", reflection_enabled=False)
    b.data_dir.mkdir(parents=True)
    init_db(b.db_path)
    res = backup.restore_backup(b, src_zip)
    assert "data/broccoli.db" in res["restored"]
    conn = connect(b.db_path)
    try:
        rows = repo.list_sessions(conn)
        assert rows[0]["title"] == "백업 대화"
        assert repo.list_messages(conn, rows[0]["id"])[0]["content"] == "옛 백업에서도 살아남는다"
    finally:
        conn.close()


def test_has_existing_db_accepts_new_and_legacy_names(tmp_path: Path):
    d = tmp_path / "dir"
    (d / "data").mkdir(parents=True)
    assert config.has_existing_db(d) is False
    (d / "data" / LEGACY_DB_FILENAME).write_bytes(b"x")
    assert config.has_existing_db(d) is True
    (d / "data" / DB_FILENAME).write_bytes(b"x")
    assert config.has_existing_db(d) is True


def test_no_hermes_traces_in_shipped_code_and_bundle(client):
    """옛 이름은 마이그레이션 호환 파일(config·db.migrate·backup·policy)에만 최소한으로 남는다."""
    root = Path(__file__).resolve().parents[1]
    src = root / "src" / "broccoli"
    allow = {"config.py", "db/migrate.py", "core/backup.py", "core/policy.py"}
    for p in src.rglob("*"):
        if not p.is_file() or p.suffix not in (".py", ".js", ".css", ".html", ".sql", ".md", ".json"):
            continue
        rel = p.relative_to(src).as_posix()
        if rel.startswith("skills_bundled/"):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        assert "hermes_kr" not in text, rel
        assert "window.Hermes" not in text and "HermesChat" not in text and "HermesViews" not in text, rel
        assert "HERMES_KR_" not in text or rel in ("config.py",), rel
        assert ".hermes.md" not in text, rel
        if rel not in allow:
            assert "hermes.db" not in text.lower(), rel
        if rel not in ("config.py", "db/migrate.py", "core/backup.py", "core/policy.py"):
            assert "hermes" not in text.lower() and "헤르메스" not in text, rel
    # 번들 스킬·매니페스트에도 옛 이름/외부 옛 경로가 없다(출처 고지는 THIRD_PARTY_NOTICES 에만)
    for p in (src / "skills_bundled").rglob("*"):
        if p.is_file() and p.suffix in (".md", ".json", ".py", ".sh", ".html", ".txt"):
            text = p.read_text(encoding="utf-8", errors="ignore")
            assert "hermes" not in text.lower() and "헤르메스" not in text, p.relative_to(src)
            for bad in ("AppData\\Local\\hermes", "AppData/Local/hermes", "~/.hermes", "HERMES_HOME"):
                assert bad not in text, (p.name, bad)
    assert not (src / "skills_bundled" / "hermes-agent.md").exists()
    assert "hermes-agent" not in [e["slug"] for e in __import__("json").loads((src / "skills_bundled" / "bundled_manifest.json").read_text(encoding="utf-8"))["skills"]]
    # README/고지: 현재 문서에는 옛 제품/저장 경로가 없고, 출처 고지에만 원본 표기가 남는다
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "hermes" not in readme.lower() and "HERMES_KR_" not in readme
    notices = (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "Hermes Agent" in notices and "MIT" in notices
    assert (root / "scripts" / "import_hermes_skills.py").exists() is False
    assert "/skills.js" in client.get("/").text and "window.Broccoli" in client.get("/app.js").text
    assert "broccoli_token" in client.get("/app.js").text and "hermes_token" not in client.get("/app.js").text
    onb = client.get("/onboarding.js").text
    assert "HERMES_DATA_DIR" not in onb and "/api/onboarding/data-dir" not in onb  # 데이터 폴더는 설정에 위임
    config_py = (root / "src" / "broccoli" / "config.py").read_text(encoding="utf-8")
    assert "BROCCOLI_DATA_DIR" in config_py


def test_legacy_backup_names_renamed_and_obsolete_hermes_agent_skill_removed(tmp_path: Path):
    from broccoli.core import skills
    db_dir = tmp_path / "data"
    db_dir.mkdir(parents=True)
    (db_dir / "hermes.db.bak-20260101-000000").write_bytes(b"backup")
    init_db(db_dir / DB_FILENAME)
    assert not (db_dir / "hermes.db.bak-20260101-000000").exists()
    assert (db_dir / "broccoli.db.bak-20260101-000000").read_bytes() == b"backup"

    s = Settings(data_dir=tmp_path / "skills", token=TEST_TOKEN, reflection_enabled=False,
                 scheduler_enabled=False, seed_builtin_skills=True)
    init_db(s.db_path)
    sd = skills.skills_dir(s)
    sd.mkdir(parents=True, exist_ok=True)
    old_text = "---\nname: hermes-agent\nsource: builtin\n---\n옛 기본 스킬"
    (sd / "hermes-agent.md").write_text(old_text, encoding="utf-8")
    state_path = sd / skills.BUNDLED_STATE_FILE
    state_path.write_text(json.dumps({"bundle_version": 3, "installed": {
        "hermes-agent": {"main": __import__("hashlib").sha256(old_text.encode()).hexdigest(), "files": {}},
        "maps": {"main": "x", "files": {}},
    }}), encoding="utf-8")
    res = skills.seed_bundled(s)
    assert res["removed"] == 1
    assert not (sd / "hermes-agent.md").exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert "hermes-agent" not in state["installed"] and "maps" in state["installed"]
