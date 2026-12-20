"""파일 체크포인트 — 쓰기·삭제 직전 백업과 '이번 작업 되돌리기' (M2) + 이동 되돌리기(undo_moves, M5-1).

- `fs_write`·`fs_delete`(파일)가 실제로 바꾸기 직전에 원본 내용을 `데이터 폴더/checkpoints/<run_id>/` 에 복사한다.
- run 이 끝난 뒤 사용자가 "이번 작업 되돌리기"를 누르면 그 run 에서 처음 건드린 상태로 되돌린다:
  원래 있던 파일은 백업 내용으로 복원, 이번에 새로 만든 파일은 삭제.
- 폴더 삭제·5MB 초과 파일은 백업하지 않는다(되돌리기 불가로 표시).
"""

from __future__ import annotations

import shutil
import sqlite3
import uuid
from pathlib import Path

from ..db import repo
from ..db.connection import tx

MAX_BACKUP_BYTES = 5_000_000


def checkpoints_dir(settings) -> Path:
    path = Path(settings.data_dir) / "checkpoints"
    path.mkdir(parents=True, exist_ok=True)
    return path


def record(settings, conn: sqlite3.Connection | None, *, run_id: str, tool: str, path: Path,
           tool_call_id: str | None = None) -> dict | None:
    """파일을 바꾸기 직전 상태를 기록한다. 성공하면 행 dict, 건너뛰면 None."""
    if settings is None or conn is None or not run_id:
        return None
    path = Path(path)
    if path.is_dir():
        return None  # 폴더는 백업하지 않는다(되돌리기 불가)
    existed = path.exists() and path.is_file()
    backup_rel: str | None = None
    backup_bytes = 0
    if existed:
        try:
            data = path.read_bytes()
        except OSError:
            data = None
        if data is not None and len(data) <= MAX_BACKUP_BYTES:
            folder = checkpoints_dir(settings) / str(run_id)
            folder.mkdir(parents=True, exist_ok=True)
            name = f"{uuid.uuid4().hex[:12]}.bak"
            try:
                (folder / name).write_bytes(data)
                backup_rel = f"{run_id}/{name}"
                backup_bytes = len(data)
            except OSError:
                backup_rel = None
    created_at = repo.now_iso()
    with tx(conn):
        cur = conn.execute(
            "INSERT INTO file_checkpoints(run_id, tool_call_id, tool, path, existed, backup_rel, backup_bytes, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (run_id, tool_call_id, tool, str(path), 1 if existed else 0, backup_rel, backup_bytes, created_at))
        row_id = cur.lastrowid
    return {"id": row_id, "run_id": run_id, "tool": tool, "path": str(path), "existed": existed,
            "backup_rel": backup_rel, "created_at": created_at}


def list_for_run(conn: sqlite3.Connection, run_id: str, *, only_pending: bool = True) -> list[dict]:
    sql = "SELECT * FROM file_checkpoints WHERE run_id = ?"
    if only_pending:
        sql += " AND restored_at IS NULL"
    sql += " ORDER BY id ASC"
    return [dict(r) for r in conn.execute(sql, (run_id,)).fetchall()]


def restorable_count(conn: sqlite3.Connection, run_id: str) -> int:
    try:
        row = conn.execute(
            "SELECT COUNT(DISTINCT path) AS n FROM file_checkpoints WHERE run_id = ? AND restored_at IS NULL",
            (run_id,)).fetchone()
        return int(row["n"] or 0)
    except sqlite3.OperationalError:
        return 0


def restore_run(settings, conn: sqlite3.Connection, run_id: str) -> dict:
    """run 이 건드린 파일을 작업 전 상태로 되돌린다. {restored:[복원한 경로], removed:[지운 경로], failed:[{path,error}]}"""
    rows = list_for_run(conn, run_id)
    if not rows:
        return {"restored": [], "removed": [], "failed": []}
    first_by_path: dict[str, dict] = {}
    for row in rows:
        first_by_path.setdefault(row["path"], row)  # 같은 파일을 여러 번 바꿨으면 '처음' 상태로
    restored: list[str] = []
    removed: list[str] = []
    failed: list[dict] = []
    for path_str, first in first_by_path.items():
        target = Path(path_str)
        try:
            if first["existed"]:
                if not first["backup_rel"]:
                    failed.append({"path": path_str, "error": "백업이 없어 되돌리지 못했어요(너무 큰 파일이거나 폴더였어요)."})
                    continue
                backup_path = checkpoints_dir(settings) / first["backup_rel"]
                if not backup_path.exists():
                    failed.append({"path": path_str, "error": "백업 파일을 찾지 못했어요."})
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup_path, target)
                restored.append(path_str)
            else:
                if target.exists():
                    if target.is_dir():
                        failed.append({"path": path_str, "error": "폴더는 되돌리지 못해요."})
                        continue
                    target.unlink()
                removed.append(path_str)
        except OSError as exc:
            failed.append({"path": path_str, "error": str(exc)})
    now = repo.now_iso()
    with tx(conn):
        conn.executemany("UPDATE file_checkpoints SET restored_at = ? WHERE id = ?",
                         [(now, row["id"]) for row in rows])
    return {"restored": restored, "removed": removed, "failed": failed}




def undo_moves(settings, conn: sqlite3.Connection, run_id: str) -> dict:
    """M5-1: run 이 옮긴 파일을 역순으로 원래 자리로 되돌린다(파일 복사 없음 — 경로 기록만 사용).

    - 원래 자리(src)에 같은 이름이 새로 생겼으면 절대 덮어쓰지 않고 failed 로 보고한다.
    - 옮긴 파일(dst)이 사라졌으면 failed.
    - state='pending'(앱이 이동 직후 꺼진 경우)은 디스크를 보고 판별한다: dst 있고 src 없으면 이동한 것으로 보고 되돌린다.
    - 성공한 항목만 restored_at 을 남기며, 남은 항목이 없으면 batch.undone_at 을 기록한다.
    반환: {"restored": [{"from": dst, "to": src}], "failed": [{"path", "error"}], "skipped": [경로]}
    """
    restored: list[dict] = []
    failed: list[dict] = []
    skipped: list[str] = []
    for batch in repo.list_move_batches_for_run(conn, run_id):
        ops = repo.list_move_ops(conn, batch["id"])
        for op in sorted(ops, key=lambda o: (int(o["seq"]), int(o["id"])), reverse=True):
            if op.get("restored_at") or op.get("state") not in ("moved", "pending"):
                continue
            src = Path(op["src"])
            dst = Path(op["dst"])
            if not dst.exists():
                if op.get("state") == "pending" and src.exists():
                    # 이동이 일어나기 전에 중단된 항목 — 되돌릴 것이 없다
                    repo.update_move_op(conn, op["id"], state="skipped", error="이동 전에 중단됨")
                    skipped.append(str(src))
                    continue
                failed.append({"path": str(dst), "error": "옮긴 파일을 찾을 수 없어요(그 사이 다른 곳으로 옮겨졌을 수 있어요)."})
                continue
            if src.exists():
                failed.append({"path": str(src), "error": f"원래 자리에 같은 이름이 새로 생겨 덮어쓰지 않았어요: {src}"})
                continue
            try:
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(src))
            except OSError as exc:
                failed.append({"path": str(dst), "error": str(exc)})
                continue
            repo.update_move_op(conn, op["id"], restored_at=repo.now_iso())
            restored.append({"from": str(dst), "to": str(src)})
        remaining = [o for o in repo.list_move_ops(conn, batch["id"])
                     if o.get("state") in ("moved", "pending") and not o.get("restored_at")]
        if not remaining:
            repo.mark_move_batch_undone(conn, batch["id"])
    return {"restored": restored, "failed": failed, "skipped": skipped}


__all__ = ["MAX_BACKUP_BYTES", "checkpoints_dir", "record", "list_for_run", "restorable_count", "restore_run", "undo_moves"]
