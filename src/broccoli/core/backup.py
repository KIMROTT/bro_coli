"""대화 내보내기 · 전체 백업 · 복원 (M2-5B).

- 내보내기: 대화 1개 → Markdown 1장(제목·날짜·도구 실행 요약·메시지) + manifest.json 을 담은 zip.
- 백업: SQLite DB(일관 스냅샷, sqlite3 backup API) + SOUL.md·MEMORY.md·skills/(휴지통 제외) + vault.dat(DPAPI 암호문) + manifest.json.
  지식 베이스 **색인**(knowledge_docs·knowledge_chunks)은 빼고 등록 폴더만 남긴다 → 복원 후 [다시 색인] 하면 된다.
  checkpoints/·trash/·logs/ 폴더는 zip 에 넣지 않는다.
- 복원: zip 검증(manifest·경로 안전·DB 읽기) → 현재 데이터를 pre-restore-*.zip 으로 자동 백업 → 교체 → 옛 스키마면 init_db 로 마이그레이션.
  앱을 끈 상태에서 `python -m broccoli --restore <zip>` 로 하는 것을 권장(실행 중이면 파일 교체가 막힐 수 있음).
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from ..config import APP_NAME, APP_VERSION, DB_FILENAME, LEGACY_DB_FILENAME, SCHEMA_VERSION, Settings
from ..db import repo
from ..db.connection import connect
from ..db.migrate import current_version, init_db

MANIFEST_KIND = "broccoli-backup"
EXPORT_KIND = "broccoli-session-export"
MANIFEST_NAME = "manifest.json"
# zip 복원 안전 상한(압축 해제 전 선언 크기 기준) — zip bomb·과도한 파일 수 차단
MAX_ZIP_MEMBERS = 2000
MAX_MEMBER_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
DB_MEMBER = "data/" + DB_FILENAME
LEGACY_DB_MEMBER = "data/" + LEGACY_DB_FILENAME
VAULT_MEMBER = "data/vault.dat"
PLAIN_FILES = ("SOUL.md", "MEMORY.md", "vault.dat")
ROLE_LABELS = {"user": "나", "assistant": "콜리", "system": "시스템", "tool": "도구"}
STATUS_LABELS = {"succeeded": "성공", "failed": "실패", "denied": "거부됨", "canceled": "취소됨",
                 "waiting_approval": "승인 대기", "running": "실행 중"}
DECISION_LABELS = {"approved": "승인", "rejected": "거부", "expired": "만료", "pending": "대기"}


class BackupError(Exception):
    """내보내기·백업·복원이 실패했을 때(사용자에게 그대로 보여 줄 한국어 메시지)."""


# ── 대화 내보내기 ────────────────────────────────────────────
def _result_first_line(row) -> str:
    """도구 결과(또는 오류)의 첫 줄을 짧게."""
    if row["status"] == "failed" and row["error"]:
        return "오류: " + " ".join(str(row["error"]).split())[:120]
    raw = row["output_json"]
    if not raw:
        return ""
    try:
        out = json.loads(raw)
    except (TypeError, ValueError):
        return " ".join(str(raw).split())[:120]
    if isinstance(out, dict):
        for key in ("text", "message", "path", "error", "summary"):
            value = out.get(key)
            if value not in (None, "", [], {}):
                return " ".join(str(value).split())[:120]
    return " ".join(json.dumps(out, ensure_ascii=False).split())[:120]


def _tool_summary_lines(conn: sqlite3.Connection, session_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT tc.step_no, tc.tool, tc.args_json, tc.status, tc.output_json, tc.error, "
        "  (SELECT a.decision FROM approvals a WHERE a.tool_call_id = tc.id ORDER BY a.created_at DESC LIMIT 1) AS decision "
        "FROM tool_calls tc JOIN runs r ON r.id = tc.run_id WHERE r.session_id = ? "
        "ORDER BY r.created_at ASC, r.rowid ASC, tc.step_no ASC",
        (session_id,),
    ).fetchall()
    lines: list[str] = []
    for row in rows:
        try:
            args = json.loads(row["args_json"] or "{}")
            brief = ", ".join(f"{k}={str(v)[:60]}" for k, v in list(args.items())[:3]) if isinstance(args, dict) else ""
        except ValueError:
            brief = ""
        status = STATUS_LABELS.get(row["status"], row["status"])
        if row["decision"]:
            status += " · " + DECISION_LABELS.get(row["decision"], row["decision"])
        result = _result_first_line(row)
        line = f"- [{row['step_no']}] {row['tool']}({brief}) — {status}"
        if result:
            line += f" — 결과: {result}"
        lines.append(line)
    return lines


def export_session_markdown(conn: sqlite3.Connection, settings: Settings, session_id: str) -> dict:
    session = repo.get_session(conn, session_id)
    if session is None:
        raise BackupError("대화방을 찾을 수 없어요.")
    messages = repo.list_messages(conn, session_id, limit=500)
    atts_map = repo.attachments_for_messages(conn, [m["id"] for m in messages])  # M3-7
    attachment_count = sum(len(v) for v in atts_map.values())
    tool_lines = _tool_summary_lines(conn, session_id)
    lines = [
        f"# {session['title'] or '새 대화'}", "",
        f"- 대화 ID: {session['id']}",
        f"- 시작: {session['created_at']}",
        f"- 마지막: {session['updated_at']}",
        f"- 내보낸 때: {repo.now_iso()}", "",
    ]
    if tool_lines:
        lines += ["## 도구 실행 요약", ""] + tool_lines + [""]
    lines += ["## 대화", ""]
    for msg in messages:
        who = ROLE_LABELS.get(msg["role"], msg["role"])
        lines.append(f"### {who} · {msg['created_at']}")
        lines.append("")
        content = str(msg["content"] or "").strip()
        if content:
            lines.append(content)
        for att in atts_map.get(msg["id"], []):
            from ..core import attachments as _att
            target = f"attachments/{_att.stored_name(att)}"
            label = str(att.get("filename") or target).replace("]", " ")
            if att.get("kind") == "image":
                lines.append(f"![{label}]({target})")
            else:
                lines.append(f"[첨부: {label}]({target})")
        lines.append("")
    if len(messages) >= 500:
        lines.append("_메시지가 500개를 넘어 최근 500개만 담았어요._")
    return {"session": session, "markdown": "\n".join(lines).rstrip() + "\n",
            "message_count": len(messages), "tool_count": len(tool_lines),
            "attachment_count": attachment_count}


def _safe_filename(title: str, fallback: str = "chat") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")[:40].strip(" .")
    return cleaned or fallback


def markdown_filename(session: dict) -> str:
    """대화 1개를 Markdown 으로 내보낼 때의 파일 이름(제목 기반, 안전 문자만)."""
    return _safe_filename(session["title"], session["id"]) + ".md"


def export_session_zip(conn: sqlite3.Connection, settings: Settings, session_id: str) -> tuple[bytes, str]:
    """대화 1개를 zip(Markdown + manifest.json) 으로 만든다. 반환: (zip 바이트, 안쪽 md 파일 이름)."""
    data = export_session_markdown(conn, settings, session_id)
    session = data["session"]
    md_name = markdown_filename(session)
    manifest = {
        "kind": EXPORT_KIND, "app": APP_NAME, "app_version": APP_VERSION,
        "schema_version": SCHEMA_VERSION, "created_at": repo.now_iso(),
        "session_id": session["id"], "title": session["title"],
        "message_count": data["message_count"], "tool_count": data["tool_count"],
        "attachment_count": data.get("attachment_count", 0),  # M3-7
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(md_name, data["markdown"].encode("utf-8"))
        zf.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
        from ..core import attachments as _att
        for att in repo.list_attachments(conn, session_id):  # M3-7: 첨부 파일 동봉(attachments/<id>.<ext>)
            path = _att.file_path(settings, att)
            if path is not None:
                zf.write(path, arcname=f"attachments/{_att.stored_name(att)}")
    return buf.getvalue(), md_name


# ── 전체 백업 ────────────────────────────────────────────────
def _snapshot_db(db_path: Path, dest: Path) -> None:
    """sqlite3 backup API 로 일관 스냅샷을 만든다(WAL 에 있는 내용도 포함)."""
    src = connect(db_path)
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _strip_kb_index(snapshot: Path) -> None:
    """백업 스냅샷에서 지식 베이스 '색인'만 뺀다(등록 폴더 목록은 남김 → 복원 후 [다시 색인])."""
    conn = sqlite3.connect(str(snapshot))
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "knowledge_chunks" in tables:
            conn.execute("DELETE FROM knowledge_chunks")
        if "knowledge_docs" in tables:
            conn.execute("DELETE FROM knowledge_docs")
        if "knowledge_sources" in tables:
            conn.execute("UPDATE knowledge_sources SET status = 'idle', error = NULL, last_indexed_at = NULL")
        conn.commit()
    finally:
        conn.close()


def _extra_files(settings: Settings) -> list[tuple[str, Path]]:
    """DB 밖 데이터 파일 — SOUL.md·MEMORY.md·vault.dat·skills/**(.trash 제외)."""
    data_dir = Path(settings.data_dir)
    files: list[tuple[str, Path]] = []
    for name in PLAIN_FILES:
        path = data_dir / name
        if path.is_file():
            files.append((f"data/{name}", path))
    skills_root = data_dir / "skills"
    if skills_root.is_dir():
        for path in sorted(skills_root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(skills_root).as_posix()
            parts = rel.split("/")
            if any(part.startswith(".") for part in parts):  # .trash 등 숨김 폴더 제외
                continue
            files.append((f"data/skills/{rel}", path))
    return files


def build_backup_bytes(settings: Settings) -> tuple[bytes, dict]:
    """전체 백업 zip 바이트와 manifest 를 만든다."""
    data_dir = Path(settings.data_dir)
    if not Path(settings.db_path).is_file():
        raise BackupError("백업할 데이터베이스가 없어요.")
    data_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="broccoli-backup-") as tmp:
        snapshot = Path(tmp) / "broccoli.db"
        _snapshot_db(settings.db_path, snapshot)
        _strip_kb_index(snapshot)
        files = [(DB_MEMBER, snapshot)] + _extra_files(settings)
        names = [name for name, _ in files]
        manifest = {
            "kind": MANIFEST_KIND, "app": APP_NAME, "app_version": APP_VERSION,
            "schema_version": SCHEMA_VERSION, "created_at": repo.now_iso(),
            "files": names + [MANIFEST_NAME],
            "includes_vault": VAULT_MEMBER in names,
            "excludes": ["지식 베이스 색인(등록 폴더만 유지 · 복원 후 다시 색인)",
                         "checkpoints/", "trash/", "logs/", "browser/(브라우저 프로필·로그인 세션)"],
            "note": "vault.dat 은 이 PC·이 Windows 사용자만 복호화할 수 있는 DPAPI 암호문입니다. 다른 PC 에서는 API 키를 다시 입력하세요.",
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, path in files:
                zf.write(path, name)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    return buf.getvalue(), manifest


def copy_data_to(settings: Settings, dest: Path) -> dict:
    """지금 데이터 폴더를 다른 폴더로 복사한다(마법사의 데이터 폴더 위치 바꾸기용).

    DB 는 sqlite3 backup 스냅샷으로 복사하고, logs/trash/backups 폴더는 뺀다.
    """
    src = Path(settings.data_dir)
    dest = Path(dest)
    if src.resolve() == dest.resolve():
        return {"dest": str(dest), "entries": 0}
    dest.mkdir(parents=True, exist_ok=True)
    skip_dirs = {"logs", "trash", "backups", "browser"}  # M5-2: 브라우저 프로필은 복사하지 않는다
    db_ignore = shutil.ignore_patterns("broccoli.db", "broccoli.db-wal", "broccoli.db-shm", "*.log", "*.tmp")
    count = 0
    for item in src.iterdir():
        if item.name in skip_dirs or item.name.endswith(".log"):
            continue
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True, ignore=db_ignore)
        else:
            shutil.copy2(item, target)
        count += 1
    db_dest = dest / "data" / DB_FILENAME
    db_dest.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_db(Path(settings.db_path), db_dest)
    return {"dest": str(dest), "entries": count}


# ── 복원 ─────────────────────────────────────────────────────
def _open_zip(source: Path | bytes) -> zipfile.ZipFile:
    try:
        if isinstance(source, (bytes, bytearray)):
            return zipfile.ZipFile(io.BytesIO(bytes(source)))
        path = Path(source)
        if not path.is_file():
            raise BackupError("백업 파일을 찾을 수 없어요.")
        return zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise BackupError("백업 파일(zip)이 올바르지 않아요.") from None


def _safe_members(zf: zipfile.ZipFile) -> list[str]:
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_MEMBERS:
        raise BackupError(f"백업 파일 안의 항목이 너무 많아요(최대 {MAX_ZIP_MEMBERS}개).")
    names: list[str] = []
    seen: set[str] = set()
    total = 0
    for info in infos:
        name = info.filename
        norm = name.replace("\\", "/")
        if "\x00" in norm or ":" in norm:
            raise BackupError("백업 파일 안에 안전하지 않은 경로가 있어요(콜론·제어문자).")
        segments = norm.split("/")
        if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or ".." in segments or "." in segments or "//" in norm:
            raise BackupError("백업 파일 안에 안전하지 않은 경로가 있어요.")
        key = norm.lower()
        if key in seen:
            raise BackupError("백업 파일 안에 같은 이름의 항목이 겹쳐 있어요.")
        seen.add(key)
        if info.flag_bits & 0x1:
            raise BackupError("암호가 걸린 백업 zip 은 복원할 수 없어요.")
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise BackupError("백업 파일 안에 심볼릭 링크가 있어 복원할 수 없어요.")
        if info.file_size > MAX_MEMBER_UNCOMPRESSED_BYTES:
            raise BackupError("백업 파일 안의 항목 하나가 너무 커요(압축 해제 기준 최대 512MB).")
        total += max(0, int(info.file_size or 0))
        if total > MAX_TOTAL_UNCOMPRESSED_BYTES:
            raise BackupError("백업 파일을 압축 해제하면 너무 커져요(최대 1GB).")
        names.append(name)
    return names


def validate_backup(source: Path | bytes) -> tuple[dict, list[str]]:
    """백업 zip 검증 — manifest·스키마 버전·DB 존재·경로 안전. 반환: (manifest, 이름 목록)."""
    zf = _open_zip(source)
    with zf:
        names = _safe_members(zf)
        if MANIFEST_NAME not in names:
            raise BackupError("브로콜리 백업 파일이 아니에요(manifest.json 없음).")
        if zf.getinfo(MANIFEST_NAME).file_size > MAX_MANIFEST_BYTES:
            raise BackupError("백업 설명(manifest.json)이 너무 커요.")
        try:
            manifest = json.loads(zf.read(MANIFEST_NAME).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise BackupError("백업 설명(manifest.json)을 읽을 수 없어요.") from None
        if not isinstance(manifest, dict) or manifest.get("kind") != MANIFEST_KIND:
            raise BackupError("브로콜리 전체 백업 파일이 아니에요.")
        try:
            schema = int(manifest.get("schema_version") or 0)
        except (TypeError, ValueError):
            schema = 0
        if schema > SCHEMA_VERSION:
            raise BackupError("더 새 버전의 브로콜리에서 만든 백업이에요. 앱을 업데이트한 뒤 복원해 주세요.")
        db_member = DB_MEMBER if DB_MEMBER in names else (LEGACY_DB_MEMBER if LEGACY_DB_MEMBER in names else None)
        if db_member is None:
            raise BackupError(f"백업에 데이터베이스({DB_MEMBER})가 없어요.")
        with tempfile.TemporaryDirectory(prefix="broccoli-check-") as tmp:
            zf.extract(db_member, tmp)
            db_file = Path(tmp) / db_member
            try:
                conn = sqlite3.connect(str(db_file))
                try:
                    if current_version(conn) <= 0:
                        raise BackupError("백업 데이터베이스를 읽을 수 없어요.")
                    ok = conn.execute("PRAGMA quick_check").fetchone()[0]
                    if str(ok).lower() != "ok":
                        raise BackupError("백업 데이터베이스가 손상됐어요.")
                finally:
                    conn.close()
            except sqlite3.DatabaseError:
                raise BackupError("백업 데이터베이스를 읽을 수 없어요.") from None
    return manifest, names


def _atomic_copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.name}.restore-tmp-{os.getpid()}")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dest)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _replace_skills(skills_dest: Path, source_dir: Path | None) -> None:
    skills_dest.mkdir(parents=True, exist_ok=True)
    for item in skills_dest.iterdir():
        if item.name == ".trash":
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
    if source_dir and source_dir.is_dir():
        for path in sorted(source_dir.rglob("*")):
            if path.is_file():
                rel = path.relative_to(source_dir)
                target = skills_dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)


def _prepare_rollback(settings: Settings, rollback: Path) -> None:
    """복원 도중 실패하면 되돌릴 수 있도록 현재 상태를 임시 폴더에 스냅샷한다."""
    data_dir = Path(settings.data_dir)
    rb_data = rollback / "data"
    rb_data.mkdir(parents=True, exist_ok=True)
    db_path = Path(settings.db_path)
    if db_path.exists():
        try:
            _snapshot_db(db_path, rb_data / DB_FILENAME)
        except Exception as exc:  # noqa: BLE001
            raise BackupError(f"복원 전 현재 데이터를 안전하게 백업하지 못해 복원을 중단했어요: {exc}") from None
    for name in PLAIN_FILES:
        src = data_dir / name
        if src.is_file():
            shutil.copy2(src, rb_data / name)
    skills_dir = data_dir / "skills"
    if skills_dir.is_dir():
        rb_skills = rollback / "skills"
        for item in skills_dir.iterdir():
            if item.name == ".trash":
                continue
            target = rb_skills / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True)
            else:
                rb_skills.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)


def _apply_rollback(settings: Settings, rollback: Path) -> None:
    data_dir = Path(settings.data_dir)
    rb_data = rollback / "data"
    db_path = Path(settings.db_path)
    rb_db = rb_data / DB_FILENAME
    try:
        if rb_db.is_file():
            for suffix in ("-wal", "-shm"):
                side = Path(str(db_path) + suffix)
                if side.exists():
                    side.unlink()
            _atomic_copy(rb_db, db_path)
        elif db_path.exists():
            db_path.unlink()
        for name in PLAIN_FILES:
            src = rb_data / name
            target = data_dir / name
            if src.is_file():
                _atomic_copy(src, target)
            elif target.exists():
                target.unlink()
        _replace_skills(data_dir / "skills", rollback / "skills")
    except OSError:
        # 롤백조차 실패하면 pre-restore 백업 안내로 넘긴다(원래 예외 메시지에 함께 적음)
        raise


def restore_backup(settings: Settings, source: Path | bytes) -> dict:
    """백업 zip 을 현재 데이터 폴더에 복원한다(자동 백업 → 스테이징 → 원자적 교체·실패 시 자동 롤백 → 스키마 마이그레이션)."""
    manifest, names = validate_backup(source)
    data_dir = Path(settings.data_dir)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    # 1) 복원 전 현재 상태를 자동 백업
    backup_dir = data_dir / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    pre_path = backup_dir / f"pre-restore-{stamp}.zip"
    try:
        pre_bytes, _ = build_backup_bytes(settings)
        pre_path.write_bytes(pre_bytes)
    except BackupError:
        # DB 가 아직 없는 완전 첫 설치 상태면 자동 백업 없이 진행
        pre_path = None

    with tempfile.TemporaryDirectory(prefix="broccoli-restore-") as tmp:
        stage = Path(tmp) / "stage"
        rollback = Path(tmp) / "rollback"
        stage.mkdir()
        with _open_zip(source) as zf:
            _safe_members(zf)
            for name in names:
                if name == MANIFEST_NAME or name.endswith("/"):
                    continue
                if name in (DB_MEMBER, LEGACY_DB_MEMBER) or name in (f"data/{n}" for n in PLAIN_FILES) or name.startswith("data/skills/"):
                    zf.extract(name, stage)

        # 옛 백업(zip 안 data/hermes.db)도 그대로 복원할 수 있게 새 이름으로 받아들인다
        staged_db = stage / DB_MEMBER
        if not staged_db.is_file():
            legacy_staged = stage / LEGACY_DB_MEMBER
            if legacy_staged.is_file():
                staged_db = legacy_staged
            else:
                raise BackupError(f"백업에 데이터베이스({DB_MEMBER})가 없어요.")

        # 2) 되돌릴 현재 상태 스냅샷
        _prepare_rollback(settings, rollback)

        db_path = Path(settings.db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        restored: list[str] = [DB_MEMBER]
        vault_kept = not (stage / VAULT_MEMBER).is_file()
        try:
            # DB 는 임시 파일에 복사한 뒤 원자적 replace — 실패 전까지 현재 DB 는 그대로다.
            for suffix in ("-wal", "-shm"):
                side = Path(str(db_path) + suffix)
                if side.exists():
                    side.unlink()
            _atomic_copy(staged_db, db_path)

            for name in ("SOUL.md", "MEMORY.md"):
                staged = stage / "data" / name
                if staged.is_file():
                    _atomic_copy(staged, data_dir / name)
                    restored.append(f"data/{name}")
            # vault.dat 은 백업에 있을 때만 바꾼다(없으면 지금 금고 유지)
            vault_staged = stage / VAULT_MEMBER
            if vault_staged.is_file():
                _atomic_copy(vault_staged, data_dir / "vault.dat")
                restored.append(VAULT_MEMBER)
            # skills/ 교체(.trash 는 남김)
            staged_skills = stage / "data" / "skills"
            _replace_skills(data_dir / "skills", staged_skills if staged_skills.is_dir() else None)
            if staged_skills.is_dir():
                for path in sorted(staged_skills.rglob("*")):
                    if path.is_file():
                        rel = path.relative_to(staged_skills)
                        restored.append("data/skills/" + rel.as_posix())

            # 3) 옛 스키마 백업이면 지금 스키마로 올린다(실패하면 전체 롤백)
            try:
                init_db(settings.db_path)
            except Exception as exc:  # noqa: BLE001
                raise BackupError(f"복원한 데이터베이스를 열지 못했어요: {exc}") from None
        except Exception as exc:
            try:
                _apply_rollback(settings, rollback)
                rollback_note = "이전 상태로 되돌렸어요."
            except OSError:
                rollback_note = "자동 되돌리기에도 실패했어요. pre-restore 백업이나 `python -m broccoli --restore <백업.zip>` 로 다시 시도해 주세요."
            if isinstance(exc, BackupError):
                raise BackupError(f"{exc} {rollback_note}") from None
            raise BackupError(f"복원하는 동안 파일을 바꾸지 못했어요. {rollback_note} ({exc})") from None

    return {
        "ok": True, "restored": restored, "vault_kept": vault_kept,
        "pre_backup": str(pre_path) if pre_path else None,
        "manifest": manifest, "restart_required": True,
        "message": "복원했어요. 앱을 다시 시작해 주세요."
                   + ("" if vault_kept else " (다른 PC 라면 API 키는 다시 입력해야 해요)"),
    }
