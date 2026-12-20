"""스킬 큐레이터 — 오래 안 쓴 스킬을 정리한다(업스트림 참고 curator.* 참고, M3-3 A1).

- 앱 시작 때(`maintenance.startup`) 한 번 확인한다:
  `curator.enabled` 이고, 마지막 정리 뒤 `curator.interval_hours`(168 = 7일)가 지났고,
  마지막 사용 흔적(대화·메시지·실행의 최신 시각) 뒤 `curator.min_idle_hours`(2시간)가 지났으면 실행한다(유휴 시).
- 판정 기준은 스킬의 마지막 활동 날짜 = frontmatter `last_used`(스킬을 실제로 읽어 쓴 날) · `updated` · `created` 중 최근.
  · `curator.stale_after_days`(14)일 넘게 안 썼으면 → **stale** 표시(계속 쓸 수 있고 목록에 '오래 안 씀' 배지)
  · `curator.archive_after_days`(30)일 넘게 안 썼으면 → **archived**: 파일을 `skills/.trash/` 로 옮기고 목록에서 숨김
  · 꺼 둔 스킬(enabled=false)은 건드리지 않는다. 날짜가 없는 스킬도 건드리지 않는다.
- 정리할 것이 있고 `curator.backup.enabled` 면 `backups/skills-backup-<시각>.zip` 으로 skills/*.md 를 백업하고
  최근 `curator.backup.keep`(2)개만 남긴다.
- `curator.archive_ttl_days` > 0 이면 archived 휴지통 파일을 그 일수 뒤 지운다(0 = 계속 보관).
- 상태는 app_settings `curator.state` JSON 에 남긴다(스키마 변경 없음).
"""

from __future__ import annotations

import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from ..db import repo
from . import skills

SETTING_STATE = "curator.state"
BACKUP_GLOB = "skills-backup-*.zip"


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


def load_state(conn) -> dict:
    raw = repo.get_setting(conn, SETTING_STATE, None)
    if not isinstance(raw, dict):
        return {"last_run_at": "", "stale": [], "archived": [], "last": {}}
    return {
        "last_run_at": str(raw.get("last_run_at") or ""),
        "stale": [str(s) for s in (raw.get("stale") or []) if str(s).strip()],
        "archived": [a for a in (raw.get("archived") or []) if isinstance(a, dict)],
        "last": raw.get("last") if isinstance(raw.get("last"), dict) else {},
    }


def save_state(conn, state: dict) -> None:
    repo.set_setting(conn, SETTING_STATE, state)


def skill_status(conn) -> dict[str, str]:
    """{슬러그: 'stale'} — 목록 배지용. 여기 없는 스킬은 active."""
    return {slug: "stale" for slug in load_state(conn)["stale"]}


def _parse_day(value) -> date | None:
    text = str(value or "").strip()[:10]
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _parse_dt(value) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=repo.KST)
    return dt


def last_activity_date(meta: dict) -> date | None:
    """스킬의 마지막 활동 날짜 — last_used · updated · created 중 가장 최근."""
    days = [d for d in (_parse_day(meta.get("last_used")), _parse_day(meta.get("updated")),
                        _parse_day(meta.get("created"))) if d is not None]
    return max(days) if days else None


def _last_user_activity(conn) -> datetime | None:
    best: datetime | None = None
    for sql in ("SELECT MAX(updated_at) AS t FROM sessions", "SELECT MAX(created_at) AS t FROM messages",
                "SELECT MAX(updated_at) AS t FROM runs"):
        try:
            row = conn.execute(sql).fetchone()
        except Exception:  # noqa: BLE001 — 표가 없거나 잠겨도 큐레이터는 계속
            row = None
        dt = _parse_dt(row["t"] if row is not None else "")
        if dt is not None and (best is None or dt > best):
            best = dt
    return best


def backup_skills(settings, keep: int = 2) -> str:
    """skills/*.md 를 backups/skills-backup-<시각>.zip 으로 백업하고 최근 keep 개만 남긴다."""
    backup_dir = Path(settings.data_dir) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(repo.KST).strftime("%Y%m%d-%H%M%S-%f")  # 마이크로초까지 — 같은 초에 여러 번 백업해도 겹치지 않는다
    target = backup_dir / f"skills-backup-{stamp}.zip"
    # Windows 시계는 갱신 간격(~15ms)이 있어 아주 빠르게 두 번 백업하면 같은 시각 문자열이 나올 수 있다 → 파일명을 비켜 간다
    seq = 1
    while target.exists():
        target = backup_dir / f"skills-backup-{stamp}-{seq}.zip"
        seq += 1
    folder = skills.skills_dir(settings)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(folder.glob("*.md")):
            zf.write(path, arcname=f"skills/{path.name}")
    keep = max(0, int(keep))
    older = sorted(p for p in backup_dir.glob(BACKUP_GLOB) if p != target)
    surplus = len(older) - keep + 1  # target 포함 keep 개만 남긴다
    for path in older[:max(0, surplus)]:
        try:
            path.unlink()
        except OSError:
            pass
    return str(target)


def maybe_run(settings, conn, *, now: datetime | None = None, force: bool = False) -> dict:
    """유휴·간격 조건을 만족하면 스킬을 정리한다(force=True 면 조건 무시)."""
    if not force and not _bool_setting(conn, "curator.enabled", True):
        return {"ran": False, "reason": "disabled"}
    now_dt = now or datetime.now(repo.KST)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=repo.KST)
    state = load_state(conn)
    interval_h = max(0, _int_setting(conn, "curator.interval_hours", 168))
    min_idle_h = max(0, _int_setting(conn, "curator.min_idle_hours", 2))
    last_run = _parse_dt(state.get("last_run_at"))
    if not force and last_run and interval_h > 0 and (now_dt - last_run).total_seconds() < interval_h * 3600:
        return {"ran": False, "reason": "interval"}
    last_act = _last_user_activity(conn)
    if not force and min_idle_h > 0 and last_act and (now_dt - last_act).total_seconds() < min_idle_h * 3600:
        return {"ran": False, "reason": "active"}

    stale_after = max(0, _int_setting(conn, "curator.stale_after_days", 14))
    archive_after = max(0, _int_setting(conn, "curator.archive_after_days", 30))
    ttl_days = max(0, _int_setting(conn, "curator.archive_ttl_days", 0))
    today = now_dt.date()
    stale: list[str] = []
    to_archive: list[dict] = []
    for meta in skills.scan_skills(settings, conn):
        if meta.get("source") == skills.BUILTIN_SOURCE:
            continue  # M4-1 D6: 기본 스킬은 큐레이터 정리(stale·archived) 대상에서 뺀다
        if not meta.get("enabled", True):
            continue
        last = last_activity_date(meta)
        if last is None:
            continue
        age = (today - last).days
        if archive_after > 0 and age >= archive_after:
            to_archive.append(meta)
        elif stale_after > 0 and age >= stale_after:
            stale.append(str(meta["slug"]))

    backup_path = ""
    if (to_archive or stale) and _bool_setting(conn, "curator.backup.enabled", True):
        try:
            backup_path = backup_skills(settings, _int_setting(conn, "curator.backup.keep", 2))
        except OSError:
            backup_path = ""

    archived = [dict(a) for a in state["archived"] if a.get("file")]
    for meta in to_archive:
        res = skills.delete_skill(settings, conn, meta["slug"])
        if res:
            archived.append({"slug": meta["slug"], "name": meta.get("name") or meta["slug"],
                             "file": res["trashed_to"], "archived_at": now_dt.isoformat(timespec="seconds")})
    archived_slugs = {a["slug"] for a in archived}

    kept: list[dict] = []
    for entry in archived:
        path = Path(str(entry.get("file") or ""))
        if not path.exists():
            continue  # 휴지통에서 사용자가 지웠다
        if ttl_days > 0:
            at = _parse_dt(entry.get("archived_at"))
            if at is not None and (now_dt - at) >= timedelta(days=ttl_days):
                try:
                    path.unlink()
                except OSError:
                    kept.append(entry)
                continue
        kept.append(entry)

    stale = [slug for slug in stale if slug not in archived_slugs]
    last = {"at": now_dt.isoformat(timespec="seconds"), "stale": stale,
            "archived": [str(m["slug"]) for m in to_archive], "backup": backup_path}
    save_state(conn, {"last_run_at": last["at"], "stale": stale, "archived": kept, "last": last})
    return {"ran": True, **last}


__all__ = ["SETTING_STATE", "BACKUP_GLOB", "load_state", "save_state", "skill_status", "last_activity_date",
           "backup_skills", "maybe_run"]
