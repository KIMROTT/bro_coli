"""주기 정리 — 오래된 대화 자동 삭제(sessions.auto_prune) · 로그 회전(logging.*) · 시작 시 설정 반영.

- `startup(settings, conn)` 은 앱 시작(`create_app`) 때 한 번 불린다.
  · `security.redact_phone_numbers` 설정을 redact 모듈에 반영
  · `sessions.auto_prune` 이 켜져 있고 `sessions.min_interval_hours` 가 지났으면 `sessions.retention_days`(기본 90일)
    보다 오래된 대화를 지운다(진행 중인 실행이 있는 대화는 남긴다). 마지막 정리 결과는
    `sessions.last_prune` 설정에 남고 `GET /api/health` 의 `last_prune` 으로 보인다.
  · `logs/` 아래 *.log 가 `logging.max_size_mb`(기본 5MB)를 넘으면 `.1 ~ .N`(`logging.backup_count`, 기본 3)으로 회전
- v0.5.4 `cleanup_old_files(settings)` 는 7일 지난 임시 파일·오래된 로그를 정리한다(앱 시작 직후
  `start_cleanup_async` 로 백그라운드 실행 — 시작 시간을 늘리지 않는다).
- 타이머 스레드는 없다. 시작할 때만 본다(하루 1번이면 충분).
"""

from __future__ import annotations

import shutil
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

from ..db import repo
from ..secrets import redact
from . import attachments, curator

SETTING_LAST_PRUNE = "sessions.last_prune"
ACTIVE_RUN_STATUSES = ("created", "queued", "running", "waiting_approval", "waiting_input")
CLEANUP_DAYS = 7
CLEANUP_TEMP_PREFIXES = ("broccoli-update", "broccoli-backup-", "broccoli-check-", "broccoli-restore-",
                         "broccoli-hwp-", "brococr-")


def _int_setting(conn, key: str, default: int) -> int:
    value = repo.get_setting(conn, key, default)
    if isinstance(value, bool) or value is None or value == "":
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _bool_setting(conn, key: str, default: bool) -> bool:
    value = repo.get_setting(conn, key, default)
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(default if value is None else value)


def prune_sessions(conn, *, force: bool = False) -> dict:
    """오래된 대화 정리 — auto_prune 이 꺼져 있으면(그리고 force=False) 아무것도 하지 않는다."""
    if not force and not _bool_setting(conn, "sessions.auto_prune", False):
        return {"enabled": False, "deleted": 0}
    days = max(1, _int_setting(conn, "sessions.retention_days", 90))
    interval_h = max(0, _int_setting(conn, "sessions.min_interval_hours", 24))
    now = datetime.now(repo.KST)
    last = repo.get_setting(conn, SETTING_LAST_PRUNE, None)
    if not force and interval_h > 0 and isinstance(last, dict) and last.get("at"):
        try:
            at = datetime.fromisoformat(str(last["at"]))
            if 0 <= (now - at).total_seconds() < interval_h * 3600:
                return {"enabled": True, "deleted": 0, "skipped": True, "last": last}
        except ValueError:
            pass
    cutoff = (now - timedelta(days=days)).isoformat(timespec="seconds")
    placeholders = ",".join("?" for _ in ACTIVE_RUN_STATUSES)
    rows = conn.execute(
        "SELECT id FROM sessions WHERE archived = 0 AND updated_at <= ? AND id NOT IN ("
        f" SELECT session_id FROM runs WHERE status IN ({placeholders}))",
        (cutoff, *ACTIVE_RUN_STATUSES),
    ).fetchall()
    deleted = 0
    for row in rows:
        if repo.delete_session(conn, row["id"]):
            deleted += 1
    result = {"at": now.isoformat(timespec="seconds"), "deleted": deleted}
    repo.set_setting(conn, SETTING_LAST_PRUNE, result)
    return {"enabled": True, "deleted": deleted, **result}


def rotate_logs(logs_dir, *, max_bytes: int, backup_count: int) -> list[str]:
    """logs_dir 의 *.log 가 max_bytes 를 넘으면 .1 ~ .{backup_count} 로 회전한다(오래된 것부터 삭제)."""
    rotated: list[str] = []
    root = Path(logs_dir)
    if max_bytes <= 0 or backup_count < 0 or not root.is_dir():
        return rotated
    for log in sorted(root.glob("*.log")):
        try:
            if log.stat().st_size < max_bytes:
                continue
        except OSError:
            continue
        if backup_count == 0:
            log.unlink(missing_ok=True)
            rotated.append(log.name)
            continue
        oldest = root / f"{log.name}.{backup_count}"
        if oldest.exists():
            oldest.unlink()
        for index in range(backup_count - 1, 0, -1):
            src = root / f"{log.name}.{index}"
            if src.exists():
                src.replace(root / f"{log.name}.{index + 1}")
        log.replace(root / f"{log.name}.1")
        rotated.append(log.name)
    return rotated


def log_config(conn) -> dict:
    """logging.* 설정 — {"level", "max_bytes", "backup_count"} (0 = 회전 안 함)."""
    level = str(repo.get_setting(conn, "logging.level", "info") or "info").lower()
    max_mb = max(0, _int_setting(conn, "logging.max_size_mb", 5))
    return {
        "level": level if level in ("debug", "info", "warning", "error") else "info",
        "max_bytes": max_mb * 1024 * 1024,
        "backup_count": max(0, _int_setting(conn, "logging.backup_count", 3)),
    }


def _is_older_than(path: Path, cutoff_ts: float) -> bool:
    try:
        return path.stat().st_mtime < cutoff_ts
    except OSError:
        return False


def _remove_path(path: Path) -> tuple[bool, int]:
    """파일·폴더 하나를 지운다 → (지웠는지, 지운 바이트). 사용 중이라 못 지우면 (False, 0)."""
    try:
        if path.is_dir() and not path.is_symlink():
            size = 0
            for item in path.rglob("*"):
                try:
                    if item.is_file() and not item.is_symlink():
                        size += item.stat().st_size
                except OSError:
                    pass
            shutil.rmtree(path)
            return True, size
        size = path.stat().st_size
        path.unlink()
        return True, size
    except OSError:
        return False, 0


def cleanup_old_files(settings, *, days: int = CLEANUP_DAYS, now: datetime | None = None,
                      temp_root=None) -> dict:
    """v0.5.4: `days`(기본 7)일 이상 지난 임시 파일·오래된 로그를 가볍게 정리한다.

    대상(데이터 폴더 안): logs/*.log·*.log.N · cache/web/* · trash/* · attachments/*.uploading·*.tmp
    대상(시스템 임시 폴더): broccoli-update · broccoli-backup-* · broccoli-check-* ·
                            broccoli-restore-* · broccoli-hwp-* · brococr-*
    대화 DB·첨부 원본·백업 zip·스킬·브라우저 프로필은 건드리지 않는다. 지우지 못한 항목은 조용히 넘어간다.
    """
    span = max(1, int(days))
    cutoff_ts = (now or datetime.now()).timestamp() - span * 86400
    data_dir = Path(settings.data_dir)
    report = {"days": span, "logs": 0, "cache": 0, "trash": 0, "temp": 0, "files": 0, "bytes": 0}

    def drop(path: Path, bucket: str) -> None:
        if not _is_older_than(path, cutoff_ts):
            return
        ok, size = _remove_path(path)
        if ok:
            report[bucket] += 1
            report["files"] += 1
            report["bytes"] += size

    logs_dir = Path(getattr(settings, "logs_dir", data_dir / "logs"))
    if logs_dir.is_dir():
        for item in logs_dir.iterdir():
            if item.is_file() and ".log" in item.name:
                drop(item, "logs")

    for sub, bucket, only_temp in (("cache/web", "cache", False), ("trash", "trash", False),
                                   ("attachments", "temp", True)):
        folder = data_dir / sub
        if not folder.is_dir():
            continue
        for item in folder.iterdir():
            if only_temp and not (item.is_file() and (item.name.endswith(".uploading") or item.name.endswith(".tmp"))):
                continue
            drop(item, bucket)

    # v0.5.4: 핸드오프 재시도로 만든 브라우저 임시 프로필(profile-fresh-*)이 정리되지 못하고 남은 것
    browser_dir = data_dir / "browser"
    if browser_dir.is_dir():
        for item in browser_dir.iterdir():
            if item.is_dir() and item.name.startswith("profile-fresh-"):
                drop(item, "temp")

    tmp = Path(temp_root) if temp_root is not None else Path(tempfile.gettempdir())
    if tmp.is_dir():
        for item in tmp.iterdir():
            if item.name.startswith(CLEANUP_TEMP_PREFIXES):
                drop(item, "temp")
    return report


def start_cleanup_async(settings, *, days: int = CLEANUP_DAYS) -> threading.Thread:
    """앱 시작 직후 백그라운드 스레드로 cleanup_old_files 를 돌린다 — 시작 시간·UI 를 막지 않는다."""
    def _run() -> None:
        try:
            cleanup_old_files(settings, days=days)
        except Exception:  # noqa: BLE001 — 정리가 실패해도 앱 시작에는 영향이 없다
            pass

    thread = threading.Thread(target=_run, name="broccoli-cleanup", daemon=True)
    thread.start()
    return thread


def startup(settings, conn) -> dict:
    """앱 시작 때 한 번 — 전화번호 마스킹 설정 반영 · 세션 자동 정리 · 로그 회전 · 스킬 큐레이터(M3-3) · 폴백 이관(M3-4)."""
    redact.set_phone_masking(_bool_setting(conn, "security.redact_phone_numbers", True))
    logs = log_config(conn)
    from ..llm import registry  # 순환 import 방지(로컬)

    summary = {
        "prune": prune_sessions(conn),
        "rotated_logs": rotate_logs(settings.logs_dir, max_bytes=logs["max_bytes"], backup_count=logs["backup_count"]),
        "curator": curator.maybe_run(settings, conn),  # 유휴·7일 간격일 때만 오래 안 쓴 스킬을 정리
        "fallbacks_migrated": registry.migrate_fallbacks(conn),  # 옛 llm.fallback_model → llm.fallback_models 목록
        "attachments": attachments.cleanup(settings, conn),  # M3-7: 24시간 지난 미전송 업로드·고아 파일 정리
    }
    return summary


__all__ = ["SETTING_LAST_PRUNE", "CLEANUP_DAYS", "prune_sessions", "rotate_logs", "log_config", "cleanup_old_files",
           "start_cleanup_async", "startup"]
