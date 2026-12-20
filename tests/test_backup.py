"""대화 내보내기 · 전체 백업 · 복원 (M2-5B)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from broccoli.config import SCHEMA_VERSION, Settings
from broccoli.core import backup, kb, memory, skills
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db


def _seed_session(settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "예산 정리 회의")
        repo.add_message(conn, session["id"], "user", "예산 회의 자료를 준비해줘")
        run = repo.create_run(conn, session["id"], "예산 회의 자료를 준비해줘")
        call = repo.add_tool_call(conn, run["id"], 0, "fs_write",
                                  {"path": "C:/Users/.../memo.md", "content": "x"}, "h" * 64)
        approval = repo.create_approval(conn, call["id"], repo.now_iso())
        repo.decide_approval(conn, approval["id"], "approved")
        repo.update_tool_call(conn, call["id"], status="succeeded",
                              output_json=json.dumps({"path": "C:/Users/.../memo.md", "bytes": 1}, ensure_ascii=False))
        repo.add_message(conn, session["id"], "assistant", "예산 정리 메모를 저장했어요.", run_id=run["id"])
        return session, run, call
    finally:
        conn.close()


# ── 내보내기 ─────────────────────────────────────────────────
def test_export_session_zip_has_markdown_and_tool_summary(client, auth, settings):
    session, _run, _call = _seed_session(settings)
    r = client.get(f"/api/sessions/{session['id']}/export", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    disp = r.headers.get("content-disposition", "")
    assert "attachment" in disp and session["id"] in disp

    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "manifest.json" in names
    md_names = [n for n in names if n.endswith(".md")]
    assert len(md_names) == 1 and "예산 정리 회의" in md_names[0]
    md = zf.read(md_names[0]).decode("utf-8")
    assert "# 예산 정리 회의" in md
    assert "### 나 ·" in md and "### 콜리 ·" in md
    assert "예산 회의 자료를 준비해줘" in md and "예산 정리 메모를 저장했어요." in md
    assert "## 도구 실행 요약" in md and "fs_write" in md and "승인" in md and "성공" in md
    assert "결과: C:/Users/.../memo.md" in md

    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["kind"] == backup.EXPORT_KIND and manifest["session_id"] == session["id"]
    assert manifest["message_count"] == 2 and manifest["tool_count"] == 1

    assert client.get(f"/api/sessions/{session['id']}/export").status_code == 401
    assert client.get("/api/sessions/s_nope/export", headers=auth).status_code == 404


def test_export_includes_failed_tool_error(settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "실패 기록")
        run = repo.create_run(conn, session["id"], "읽어줘")
        call = repo.add_tool_call(conn, run["id"], 0, "fs_read", {"path": "C:/Users/.../missing.txt"}, "f" * 64)
        repo.update_tool_call(conn, call["id"], status="failed", error="경로를 찾을 수 없어요: missing.txt")
        out = backup.export_session_markdown(conn, settings, session["id"])
        assert "- [0] fs_read(path=C:/Users/.../missing.txt) — 실패 — 결과: 오류: 경로를 찾을 수 없어요: missing.txt" in out["markdown"]
        with pytest.raises(backup.BackupError):
            backup.export_session_markdown(conn, settings, "s_nope")
    finally:
        conn.close()


# ── 전체 백업 ────────────────────────────────────────────────
def test_backup_zip_includes_data_and_excludes_kb_index_checkpoints_trash(client, auth, settings, tmp_path):
    _seed_session(settings)
    (settings.data_dir / "SOUL.md").write_text("# 성격\n콜리", encoding="utf-8")
    memory.write_memory_md(settings, "# 장기 기억\n- 커피를 좋아한다")
    src_folder = tmp_path / "my_docs"
    src_folder.mkdir()
    (src_folder / "a.md").write_text("# 제목\n\n브로콜리 지식 본문입니다.", encoding="utf-8")
    conn = connect(settings.db_path)
    try:
        skills.create_skill(settings, conn, name="메모 정리", description="메모를 정리할 때 쓴다", body="## 절차\n1. 저장")
        source = kb.add_source(settings, conn, str(src_folder))
        kb.index_source(settings, source["id"], conn=conn)
        assert conn.execute("SELECT COUNT(*) FROM knowledge_chunks").fetchone()[0] >= 1
    finally:
        conn.close()
    (settings.data_dir / "checkpoints").mkdir(exist_ok=True)
    (settings.data_dir / "checkpoints" / "x.bin").write_bytes(b"ck")
    (settings.data_dir / "trash").mkdir(exist_ok=True)
    (settings.data_dir / "trash" / "y.txt").write_text("t", encoding="utf-8")
    (settings.data_dir / "logs").mkdir(exist_ok=True)
    (settings.data_dir / "logs" / "app.log").write_text("l", encoding="utf-8")
    (settings.data_dir / "skills" / ".trash").mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "skills" / ".trash" / "old.md").write_text("old", encoding="utf-8")
    (settings.data_dir / "vault.dat").write_text('{"version":1,"keys":{}}', encoding="utf-8")

    r = client.post("/api/backup", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    disp = r.headers.get("content-disposition", "")
    assert "attachment" in disp and "broccoli-backup-" in disp
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(zf.namelist())
    assert {"data/broccoli.db", "data/SOUL.md", "data/MEMORY.md", "data/vault.dat", "manifest.json",
            "data/skills/메모-정리.md"} <= names
    assert not any(("checkpoints" in n) or ("/trash/" in n) or (".trash" in n) or ("logs/" in n) for n in names)

    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["kind"] == backup.MANIFEST_KIND and manifest["schema_version"] == SCHEMA_VERSION
    assert manifest["includes_vault"] is True
    assert "지식 베이스 색인" in " ".join(manifest["excludes"])

    # 백업 DB: 대화·스킬·기억은 있고 지식 베이스 색인(문서·청크)은 빠지고 등록 폴더만 남는다
    tmp_db = settings.data_dir / "check-extract.db"
    tmp_db.write_bytes(zf.read("data/broccoli.db"))
    c2 = connect(tmp_db)
    try:
        assert c2.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 2
        assert c2.execute("SELECT COUNT(*) FROM skill_versions").fetchone()[0] >= 1
        assert c2.execute("SELECT COUNT(*) FROM knowledge_docs").fetchone()[0] == 0
        assert c2.execute("SELECT COUNT(*) FROM knowledge_chunks").fetchone()[0] == 0
        row = c2.execute("SELECT status, last_indexed_at FROM knowledge_sources").fetchone()
        assert row["status"] == "idle" and row["last_indexed_at"] is None
        assert c2.execute("SELECT COUNT(*) FROM knowledge_sources").fetchone()[0] == 1
    finally:
        c2.close()
    assert client.post("/api/backup").status_code == 401


# ── 복원 ─────────────────────────────────────────────────────
def test_restore_roundtrip_replaces_data_and_keeps_pre_backup(tmp_path: Path):
    a_dir = tmp_path / "A"
    a = Settings(data_dir=a_dir, token="", reflection_enabled=False)
    a.data_dir.mkdir(parents=True)
    init_db(a.db_path)
    (a.data_dir / "SOUL.md").write_text("# 성격\n원본 성격", encoding="utf-8")
    memory.write_memory_md(a, "# 장기 기억\n- 원본 기억")
    (a.data_dir / "vault.dat").write_text('{"v":1,"keys":{"x":"cipher"}}', encoding="utf-8")
    conn = connect(a.db_path)
    try:
        skills.create_skill(a, conn, name="원본 스킬", description="원본 스킬 설명", body="## 절차\n1. 원본")
        s = repo.create_session(conn, "원본 대화")
        repo.add_message(conn, s["id"], "user", "원본 메시지")
    finally:
        conn.close()
    payload, manifest = backup.build_backup_bytes(a)

    b_dir = tmp_path / "B"
    b = Settings(data_dir=b_dir, token="", reflection_enabled=False)
    b.data_dir.mkdir(parents=True)
    init_db(b.db_path)
    (b.data_dir / "SOUL.md").write_text("# 성격\n바뀐 성격", encoding="utf-8")
    memory.write_memory_md(b, "# 장기 기억\n- 바뀐 기억")
    conn = connect(b.db_path)
    try:
        skills.create_skill(b, conn, name="바뀐 스킬", description="바뀐 설명", body="## 절차\n1. 바뀐")
        s2 = repo.create_session(conn, "바뀐 대화")
        repo.add_message(conn, s2["id"], "user", "바뀐 메시지")
    finally:
        conn.close()

    res = backup.restore_backup(b, payload)
    assert res["ok"] is True and res["restart_required"] is True and "다시 시작" in res["message"]
    assert res["pre_backup"] and Path(res["pre_backup"]).is_file()
    assert "data/broccoli.db" in res["restored"] and "data/skills/원본-스킬.md" in res["restored"]
    assert (b.data_dir / "SOUL.md").read_text(encoding="utf-8").endswith("원본 성격")
    assert "원본 기억" in memory.read_memory_md(b)
    assert skills.read_skill(b, "원본-스킬") is not None
    assert skills.read_skill(b, "바뀐-스킬") is None
    assert (b.data_dir / "skills" / "원본-스킬.md").is_file()
    assert not (b.data_dir / "skills" / "바뀐-스킬.md").exists()
    assert (b.data_dir / "vault.dat").read_text(encoding="utf-8") == '{"v":1,"keys":{"x":"cipher"}}'
    conn = connect(b.db_path)
    try:
        assert [x["title"] for x in repo.list_sessions(conn)] == ["원본 대화"]
        assert repo.list_messages(conn, s["id"])[0]["content"] == "원본 메시지"
    finally:
        conn.close()

    # 복원 전 자동 백업에는 '바뀐' 내용이 들어 있다(되돌리기 용)
    with zipfile.ZipFile(res["pre_backup"]) as pre:
        assert any(n.startswith("data/skills/바뀐") for n in pre.namelist())


def test_restore_rejects_bad_zips_and_keeps_current_data(tmp_path: Path):
    b_dir = tmp_path / "B"
    b = Settings(data_dir=b_dir, token="", reflection_enabled=False)
    b.data_dir.mkdir(parents=True)
    init_db(b.db_path)
    (b.data_dir / "SOUL.md").write_text("지금 성격", encoding="utf-8")
    payload, manifest = backup.build_backup_bytes(b)

    with pytest.raises(backup.BackupError, match="zip"):
        backup.restore_backup(b, b"not a zip")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(backup.BackupError, match="브로콜리"):
        backup.restore_backup(b, buf.getvalue())

    # 더 새 스키마에서 만든 백업은 거부
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as z:
        z.writestr("manifest.json", json.dumps({**manifest, "schema_version": SCHEMA_VERSION + 1}))
        z.writestr("data/broccoli.db", b"x")
    with pytest.raises(backup.BackupError, match="업데이트"):
        backup.restore_backup(b, buf2.getvalue())

    # zip 안 경로 탈출(../) 시도 거부
    buf3 = io.BytesIO()
    with zipfile.ZipFile(buf3, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        z.writestr("data/broccoli.db", b"x")
        z.writestr("data/../../evil.txt", "evil")
    with pytest.raises(backup.BackupError, match="안전하지 않은"):
        backup.restore_backup(b, buf3.getvalue())

    # 실패한 복원은 현재 데이터를 건드리지 않았다
    assert (b.data_dir / "SOUL.md").read_text(encoding="utf-8") == "지금 성격"
    assert payload


def test_backup_restore_api_json_path_raw_body_and_errors(client, auth, settings, tmp_path: Path):
    _seed_session(settings)
    raw = client.post("/api/backup", headers=auth).content
    bdir = settings.data_dir / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    zpath = bdir / "my-backup.zip"
    zpath.write_bytes(raw)

    r = client.post("/api/backup/restore", headers=auth, json={"path": str(zpath)})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True and data["restart_required"] is True and "다시 시작" in data["message"]
    assert Path(data["pre_backup"]).is_file()

    r2 = client.post("/api/backup/restore", headers={**auth, "Content-Type": "application/zip"}, content=raw)
    assert r2.status_code == 200 and r2.json()["ok"] is True
    # 복원 뒤에도 데이터가 그대로 살아 있다
    assert client.get("/api/sessions", headers=auth).json()[0]["title"] == "예산 정리 회의"

    bad = client.post("/api/backup/restore", headers={**auth, "Content-Type": "application/zip"}, content=b"not a zip")
    assert bad.status_code == 422 and "zip" in bad.json()["error"]["message"]
    empty = client.post("/api/backup/restore", headers={**auth, "Content-Type": "application/zip"}, content=b"")
    assert empty.status_code == 422
    assert client.post("/api/backup/restore", headers=auth, json={"path": str(tmp_path / "nope.zip")}).status_code == 422
    # 데이터 폴더 밖 경로는 거부한다(감사 M4)
    outside = tmp_path / "outside.zip"
    outside.write_bytes(raw)
    r_out = client.post("/api/backup/restore", headers=auth, json={"path": str(outside)})
    assert r_out.status_code == 422 and "데이터 폴더" in r_out.json()["error"]["message"]
    assert client.post("/api/backup/restore", headers=auth, json={}).status_code == 422
    assert client.post("/api/backup/restore", content=raw).status_code == 401


def test_cli_restore_command(tmp_path: Path, monkeypatch, capsys):
    from broccoli.app import main

    a = Settings(data_dir=tmp_path / "src", token="", reflection_enabled=False)
    a.data_dir.mkdir(parents=True)
    init_db(a.db_path)
    (a.data_dir / "SOUL.md").write_text("원본 성격", encoding="utf-8")
    payload, _manifest = backup.build_backup_bytes(a)
    zpath = tmp_path / "backup.zip"
    zpath.write_bytes(payload)

    b = Settings(data_dir=tmp_path / "dst", token="", reflection_enabled=False)
    b.data_dir.mkdir(parents=True)
    init_db(b.db_path)
    (b.data_dir / "SOUL.md").write_text("지금 성격", encoding="utf-8")
    monkeypatch.setenv("BROCCOLI_DATA_DIR", str(b.data_dir))

    assert main(["--restore", str(zpath)]) == 0
    out = capsys.readouterr().out
    assert "복원 완료" in out and "다시" in out
    assert (b.data_dir / "SOUL.md").read_text(encoding="utf-8") == "원본 성격"

    assert main(["--restore", str(tmp_path / "missing.zip")]) == 1
    assert "복원하지 못했어요" in capsys.readouterr().out
