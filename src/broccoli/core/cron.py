"""예약 작업(cron) — 앱 프로세스 안의 가벼운 스케줄러(M3-5).

- 별도 서비스·외부 큐 없이 데몬 스레드 1개(`Scheduler`, 15초 tick)가 `cron_jobs` 를 보고 때가 되면
  기존 대화 실행기(`runner.start_run_thread`)로 run 을 만든다. 앱이 꺼져 있으면 실행되지 않는다.
- 스케줄 식은 표준 5필드 cron(분 시 일 월 요일) — 해석은 croniter, 시간대는 설정 `timezone`(M3-4, 기본 Asia/Seoul).
  DB 의 시각은 모두 UTC ISO(`YYYY-MM-DDTHH:MM:SS+00:00`) 문자열로 저장해 문자열 비교로 due 를 판정한다.
- 실행 모드(job 당): `readonly`(기본 — 쓰기·삭제·셸 도구 거부) / `autonomy`(자율. 단 승인이 필요한 도구는 카드 없이 거부,
  `ask_user` 는 즉시 failed/needs_user). 모드·시간 예산은 `runner.execute_run` 이 `for_run()` 으로 읽어 주입한다.
- 놓친 예약: `cron.missed_policy` = `once`(유예 `cron.missed_grace_hours` 안이면 job 당 최대 1회 catch_up) / `skip`.
- 안전: 월 한도 초과 시 건너뜀(cron.skip_when_over_budget) · 동시 실행 `cron.max_parallel_jobs` · 겹침(overlap) 건너뜀 ·
  연속 실패 `cron.failure_pause_after` 회면 자동 일시정지 · job 당 실행 기록 `cron.output_retention` 개 보관.
- 결과 반영: `runner._finish` → `on_run_finished(conn, run_id)` 가 cron_runs·job 통계를 닫는다.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter

from ..db import repo
from ..usage import usage_summary

TICK_SECONDS = 15
MISSED_LATE_S = 60          # 예정 시각보다 이만큼 늦게 처리되면 '놓친 예약'(앱이 꺼져 있었거나 멈췄던 것)으로 본다
DEFAULT_TZ = "Asia/Seoul"
MODES = ("readonly", "autonomy")
TRIGGERS = ("schedule", "manual", "catch_up")
SKIP_REASONS = ("missed", "overlap", "busy", "budget")
TERMINAL_CRON_STATUSES = ("completed", "failed", "canceled", "skipped")
ACTIVE_CRON_STATUSES = ("queued", "running")
SETTING_SEEN_AT = "cron.seen_at"
MAX_RESULT_CHARS = 2000
PRESET_DESCRIPTIONS = {
    "0 9 * * *": "매일 09:00",
    "0 9 * * 1": "매주 월요일 09:00",
    "0 * * * *": "매시 정각",
    "0 9 1 * *": "매월 1일 09:00",
}


class CronError(ValueError):
    """예약 입력·검증 오류(라우트에서 422)."""


class CronConflict(Exception):
    """이미 실행 중인 예약에 대한 요청(라우트에서 409)."""


# ── 시간 도우미 ───────────────────────────────────────────────
def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_utc_iso(dt: datetime) -> str:
    d = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")


def _now_utc_iso() -> str:
    return to_utc_iso(utc_now())


def parse_iso(text) -> datetime | None:
    raw = str(text or "").strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TZ)
    except (ZoneInfoNotFoundError, ValueError):
        try:
            return ZoneInfo(DEFAULT_TZ)
        except (ZoneInfoNotFoundError, ValueError):  # tzdata 가 없는 환경의 최후
            return ZoneInfo("UTC")


def app_timezone(conn) -> str:
    """스케줄 계산에 쓰는 시간대 — 설정 `timezone`(유효 IANA 이름)."""
    raw = str(repo.get_setting(conn, "timezone", DEFAULT_TZ) or DEFAULT_TZ).strip()
    try:
        ZoneInfo(raw)
        return raw
    except (ZoneInfoNotFoundError, ValueError):
        return DEFAULT_TZ


def local_text(iso_text, tz: str) -> str:
    """UTC ISO → 설정 시간대 'YYYY-MM-DD HH:MM' (표시용). 잘못된 값이면 ''."""
    dt = parse_iso(iso_text)
    if dt is None:
        return ""
    return dt.astimezone(_zone(tz)).strftime("%Y-%m-%d %H:%M")


# ── cron 식 ───────────────────────────────────────────────────
_FIELD_SPEC = ((0, 59, "분"), (0, 23, "시"), (1, 31, "일"), (1, 12, "월"), (0, 7, "요일"))


def _validate_field(field: str, lo: int, hi: int, name: str) -> None:
    for part in field.split(","):
        if not part:
            raise CronError(f"{name} 필드가 올바르지 않아요: {field}")
        base = part
        if "/" in part:
            base, _, step_s = part.partition("/")
            if not step_s.isdigit() or int(step_s) <= 0:
                raise CronError(f"{name} 필드의 간격(/N)이 올바르지 않아요: {part}")
            if "/" in step_s:
                raise CronError(f"{name} 필드가 올바르지 않아요: {part}")
        if base == "*":
            continue
        if "-" in base:
            a, _, b = base.partition("-")
            if not (a.isdigit() and b.isdigit()):
                raise CronError(f"{name} 필드의 범위가 올바르지 않아요: {part}")
            if not (lo <= int(a) <= int(b) <= hi):
                raise CronError(f"{name} 필드 범위({lo}~{hi})를 벗어났어요: {part}")
            continue
        if not base.isdigit():
            raise CronError(f"{name} 필드는 숫자여야 해요: {part}")
        if not (lo <= int(base) <= hi):
            raise CronError(f"{name} 필드 범위({lo}~{hi})를 벗어났어요: {part}")


def validate_schedule(expr: str) -> str:
    """'분 시 일 월 요일' 5필드 cron 식을 검증하고 공백을 정리해 돌려준다."""
    text = " ".join(str(expr or "").split())
    if not text:
        raise CronError("스케줄 식이 비어 있어요. 예: '0 9 * * *' (매일 09:00)")
    fields = text.split(" ")
    if len(fields) != 5:
        raise CronError("스케줄은 '분 시 일 월 요일' 5개 필드로 적어 주세요. 예: 0 9 * * * (매일 09:00)")
    for field, (lo, hi, name) in zip(fields, _FIELD_SPEC):
        _validate_field(field, lo, hi, name)
    try:
        base = utc_now()
        nxt = croniter(text, base).get_next(datetime)
    except Exception as exc:  # noqa: BLE001 — croniter 의 각종 오류를 한데 묶는다
        raise CronError(f"스케줄 식을 해석할 수 없어요: {exc}") from None
    if nxt.tzinfo is None:
        nxt = nxt.replace(tzinfo=timezone.utc)
    if nxt - base > timedelta(days=366 * 2):
        raise CronError("이 스케줄은 다음 실행 시각이 2년 넘게 없어요(예: 2월 31일). 식을 다시 확인해 주세요.")
    return text


def next_run(expr: str, *, after: datetime, tz: str) -> datetime:
    """after(어느 timezone 이든) 이후의 다음 실행 시각을 설정 시간대 기준으로 계산해 UTC 로 돌려준다."""
    tzinfo = _zone(tz)
    base = (after if after.tzinfo is not None else after.replace(tzinfo=timezone.utc)).astimezone(tzinfo)
    nxt = croniter(expr, base).get_next(datetime)
    if nxt.tzinfo is None:
        nxt = nxt.replace(tzinfo=tzinfo)
    return nxt.astimezone(timezone.utc)


def describe(expr: str) -> str:
    return PRESET_DESCRIPTIONS.get(expr, expr)


_WEEKDAY_KO = {0: "일", 1: "월", 2: "화", 3: "수", 4: "목", 5: "금", 6: "토"}


def _time_ko(hour: int, minute: int) -> str:
    period = "오전" if hour < 12 else "오후"
    h12 = hour % 12 or 12
    return f"{period} {h12:02d}:{minute:02d}"


def _weekday_list(field: str) -> list[int] | None:
    days: set[int] = set()
    for part in field.split(","):
        if not part:
            return None
        if "-" in part:
            a, _, b = part.partition("-")
            if not (a.isdigit() and b.isdigit()):
                return None
            lo, hi = int(a), int(b)
            if not (0 <= lo <= hi <= 7):
                return None
            days.update(x % 7 for x in range(lo, hi + 1))
        elif part.isdigit():
            v = int(part)
            if not 0 <= v <= 7:
                return None
            days.add(v % 7)
        else:
            return None
    return sorted(days)


def preview_text(expr: str) -> str:
    """사람이 읽는 한국어 스케줄 미리보기 — '매일 오전 09:00에 실행돼요' (예약 화면 개편)."""
    text = validate_schedule(expr)
    minute, hour, dom, month, dow = text.split(" ")
    if hour.isdigit() and minute.isdigit():
        when = _time_ko(int(hour), int(minute))
        if dom == "*" and month == "*" and dow == "*":
            return f"매일 {when}에 실행돼요"
        if dow != "*" and dom == "*" and month == "*":
            days = _weekday_list(dow)
            if days is not None:
                if len(days) == 7:
                    return f"매일 {when}에 실행돼요"
                names = "·".join(_WEEKDAY_KO[d] for d in days)
                return f"매주 {names}요일 {when}에 실행돼요"
        if dom.isdigit() and month == "*" and dow == "*":
            day = int(dom)
            if 1 <= day <= 31:
                return f"매월 {day}일 {when}에 실행돼요"
    if minute.isdigit() and hour == "*" and dom == "*" and month == "*" and dow == "*":
        mm = int(minute)
        return "매시 정각에 실행돼요" if mm == 0 else f"매시 {mm}분에 실행돼요"
    if minute.startswith("*/") and minute[2:].isdigit() and hour == "*" and dom == "*" and month == "*" and dow == "*":
        n = int(minute[2:])
        if n > 0:
            return f"{n}분마다 실행돼요"
    if minute == "*" and hour == "*" and dom == "*" and month == "*" and dow == "*":
        return "매분 실행돼요"
    label = describe(text)
    if label != text:
        return f"{label}에 실행돼요"
    return f"cron 식 '{text}' 으로 실행돼요"


# ── 설정 ──────────────────────────────────────────────────────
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


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(value)))


def settings_for(conn) -> dict:
    """예약 공통 설정(cron.*) — 기본값은 계획서 D4 와 같다."""
    policy = str(repo.get_setting(conn, "cron.missed_policy", "once") or "once").strip().lower()
    mode = str(repo.get_setting(conn, "cron.default_mode", "readonly") or "readonly").strip().lower()
    return {
        "enabled": _bool_setting(conn, "cron.enabled", True),
        "missed_policy": policy if policy in ("once", "skip") else "once",
        "missed_grace_hours": _clamp(_int_setting(conn, "cron.missed_grace_hours", 24), 1, 168),
        "max_parallel_jobs": _clamp(_int_setting(conn, "cron.max_parallel_jobs", 1), 1, 5),
        "default_mode": mode if mode in MODES else "readonly",
        "default_max_steps": _clamp(_int_setting(conn, "cron.default_max_steps", 6), 1, 20),
        "default_max_budget_seconds": _clamp(_int_setting(conn, "cron.default_max_budget_seconds", 180), 0, 3600),
        "skip_when_over_budget": _bool_setting(conn, "cron.skip_when_over_budget", True),
        "failure_pause_after": _clamp(_int_setting(conn, "cron.failure_pause_after", 3), 0, 20),
        "output_retention": _clamp(_int_setting(conn, "cron.output_retention", 50), 5, 200),
    }


# ── job CRUD ──────────────────────────────────────────────────
def _job_from_row(row) -> dict | None:
    return dict(row) if row is not None else None


def get_job(conn, job_id: str) -> dict | None:
    return _job_from_row(conn.execute("SELECT * FROM cron_jobs WHERE id = ?", (job_id,)).fetchone())


def list_jobs(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM cron_jobs ORDER BY created_at ASC, rowid ASC").fetchall()
    return [dict(r) for r in rows]


def _clean_name(name) -> str:
    text = " ".join(str(name or "").split())
    if not text:
        raise CronError("예약 이름을 적어 주세요.")
    if len(text) > 60:
        raise CronError("예약 이름은 60자 이하로 적어 주세요.")
    return text


def _clean_prompt(prompt) -> str:
    text = str(prompt or "").strip()
    if not text:
        raise CronError("예약할 일(프롬프트)을 적어 주세요.")
    if len(text) > 4000:
        raise CronError("프롬프트는 4,000자 이하로 적어 주세요.")
    return text


def _clean_mode(mode) -> str:
    text = str(mode or "readonly").strip().lower()
    if text not in MODES:
        raise CronError("실행 모드는 readonly(읽기 전용) 또는 autonomy(자율) 중 하나여야 해요.")
    return text


def _clean_steps(value) -> int:
    if isinstance(value, bool) or value is None or value == "":
        raise CronError("최대 단계는 1~20 사이의 숫자여야 해요.")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise CronError("최대 단계는 1~20 사이의 숫자여야 해요.") from None
    if not (1 <= n <= 20):
        raise CronError("최대 단계는 1~20 사이여야 해요.")
    return n


def _clean_budget(value) -> int:
    if isinstance(value, bool) or value is None or value == "":
        raise CronError("최대 실행 시간은 0~3600초 사이의 숫자여야 해요.")
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise CronError("최대 실행 시간은 0~3600초 사이의 숫자여야 해요.") from None
    if not (0 <= n <= 3600):
        raise CronError("최대 실행 시간은 0~3600초 사이여야 해요(0 = 전역 설정 따름).")
    return n


def create_job(conn, *, name, prompt, schedule, mode="readonly", max_steps=None,
               max_budget_seconds=None, enabled=True, now: datetime | None = None) -> dict:
    conf = settings_for(conn)
    clean_name = _clean_name(name)
    clean_prompt = _clean_prompt(prompt)
    expr = validate_schedule(schedule)
    clean_mode = _clean_mode(mode or conf["default_mode"])
    steps = _clean_steps(conf["default_max_steps"] if max_steps is None else max_steps)
    budget = _clean_budget(conf["default_max_budget_seconds"] if max_budget_seconds is None else max_budget_seconds)
    now_dt = (now or utc_now())
    nxt = to_utc_iso(next_run(expr, after=now_dt, tz=app_timezone(conn)))
    ts = to_utc_iso(now_dt)
    job_id = repo.new_id("cj")
    with repo.tx(conn):
        conn.execute(
            "INSERT INTO cron_jobs(id, name, prompt, schedule, mode, max_steps, max_budget_seconds, "
            "enabled, paused, created_at, updated_at, next_run_at) VALUES (?,?,?,?,?,?,?,?,0,?,?,?)",
            (job_id, clean_name, clean_prompt, expr, clean_mode, steps, budget, 1 if enabled else 0, ts, ts, nxt),
        )
    return get_job(conn, job_id)


def update_job(conn, job_id: str, fields: dict, *, now: datetime | None = None) -> dict | None:
    """부분 수정. 스케줄이 바뀌면 다음 실행 시각을 다시 계산한다."""
    job = get_job(conn, job_id)
    if job is None:
        return None
    sets: list[str] = []
    params: list = []
    now_dt = now or utc_now()
    ts = to_utc_iso(now_dt)
    if "name" in fields and fields["name"] is not None:
        sets.append("name = ?"); params.append(_clean_name(fields["name"]))
    if "prompt" in fields and fields["prompt"] is not None:
        sets.append("prompt = ?"); params.append(_clean_prompt(fields["prompt"]))
    if "schedule" in fields and fields["schedule"] is not None:
        expr = validate_schedule(fields["schedule"])
        sets.append("schedule = ?"); params.append(expr)
        sets.append("next_run_at = ?")
        params.append(to_utc_iso(next_run(expr, after=now_dt, tz=app_timezone(conn))))
    if "mode" in fields and fields["mode"] is not None:
        sets.append("mode = ?"); params.append(_clean_mode(fields["mode"]))
    if "max_steps" in fields and fields["max_steps"] is not None:
        sets.append("max_steps = ?"); params.append(_clean_steps(fields["max_steps"]))
    if "max_budget_seconds" in fields and fields["max_budget_seconds"] is not None:
        sets.append("max_budget_seconds = ?"); params.append(_clean_budget(fields["max_budget_seconds"]))
    if "enabled" in fields and fields["enabled"] is not None:
        turned_on = bool(fields["enabled"]) and not bool(job["enabled"])
        sets.append("enabled = ?"); params.append(1 if fields["enabled"] else 0)
        if fields["enabled"]:
            sets.append("paused = 0"); sets.append("pause_reason = NULL")
            sets.append("consecutive_failures = 0")
            if turned_on or not job.get("next_run_at"):
                sets.append("next_run_at = ?")
                params.append(to_utc_iso(next_run(job["schedule"], after=now_dt, tz=app_timezone(conn))))
        else:
            sets.append("paused = 1"); sets.append("pause_reason = 'user'")
    if not sets:
        return job
    sets.append("updated_at = ?"); params.append(ts)
    params.append(job_id)
    with repo.tx(conn):
        conn.execute(f"UPDATE cron_jobs SET {', '.join(sets)} WHERE id = ?", params)
    return get_job(conn, job_id)


def delete_job(conn, job_id: str) -> bool:
    cur = conn.execute("DELETE FROM cron_jobs WHERE id = ?", (job_id,))
    return cur.rowcount > 0


def recompute_next_runs(conn, *, now: datetime | None = None) -> int:
    """시간대 설정이 바뀌었을 때 모든 job 의 다음 실행 시각을 새 시간대로 다시 계산한다."""
    now_dt = now or utc_now()
    tz = app_timezone(conn)
    count = 0
    rows = conn.execute("SELECT id, schedule, enabled, paused FROM cron_jobs").fetchall()
    for row in rows:
        base = now_dt if (row["enabled"] and not row["paused"]) else (parse_iso(get_job(conn, row["id"]).get("next_run_at")) or now_dt)
        nxt = to_utc_iso(next_run(row["schedule"], after=base, tz=tz))
        with repo.tx(conn):
            conn.execute("UPDATE cron_jobs SET next_run_at = ?, updated_at = ? WHERE id = ?",
                         (nxt, to_utc_iso(now_dt), row["id"]))
        count += 1
    return count


# ── 실행 기록 도우미 ──────────────────────────────────────────
def is_running(conn, job_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM cron_runs WHERE job_id = ? AND status IN ('queued','running') LIMIT 1", (job_id,)).fetchone()
    return row is not None


def active_count(conn) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM cron_runs WHERE status IN ('queued','running')").fetchone()
    return int(row["n"] if row is not None else 0)


def month_over_budget(conn) -> bool:
    try:
        summary = usage_summary(conn, range="month")
        used = (summary.get("budget") or {}).get("used_pct")
        return used is not None and float(used) >= 100.0
    except Exception:  # noqa: BLE001 — 사용량 계산 실패로 예약이 영영 멈추면 안 된다
        return False


def _insert_cron_run(conn, *, job_id: str, run_id: str | None, scheduled_for: str, trigger: str,
                     status: str, now_iso: str, skip_reason: str | None = None) -> str:
    cron_run_id = repo.new_id("cr")
    started_at = now_iso if status in ("queued", "running") else None
    finished_at = now_iso if status in TERMINAL_CRON_STATUSES else None
    with repo.tx(conn):
        conn.execute(
            "INSERT INTO cron_runs(id, job_id, run_id, scheduled_for, trigger, status, skip_reason, "
            "started_at, finished_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (cron_run_id, job_id, run_id, scheduled_for, trigger, status, skip_reason,
             started_at, finished_at, now_iso),
        )
    return cron_run_id


def _claim_next(conn, job: dict, scheduled: str, now_dt: datetime, tz: str) -> str | None:
    """due 로 읽은 예약을 이 프로세스가 가져간다 — next_run_at 을 조건부(CAS)로 갱신한다.

    앱 인스턴스가 여러 개(또는 남아 있는 개발 인스턴스)가 같은 DB 를 볼 때 같은 예약이 두 번 실행되어
    완료 알림이 중복되는 것을 막는다. 이미 다른 곳이 가져갔으면 None.
    """
    nxt = to_utc_iso(next_run(job["schedule"], after=now_dt, tz=tz))
    with repo.tx(conn):
        cur = conn.execute(
            "UPDATE cron_jobs SET next_run_at = ?, updated_at = ? "
            "WHERE id = ? AND next_run_at = ? AND enabled = 1 AND paused = 0",
            (nxt, to_utc_iso(now_dt), job["id"], scheduled))
    return nxt if int(cur.rowcount or 0) == 1 else None


def _session_for_job(conn, job: dict, now_iso: str) -> str:
    sid = job.get("session_id")
    if sid and repo.get_session(conn, sid) is not None:
        return str(sid)
    title = f"예약 · {job['name']}"[:80] or "예약"
    sess = repo.create_session(conn, title)
    with repo.tx(conn):
        conn.execute("UPDATE cron_jobs SET session_id = ?, updated_at = ? WHERE id = ?", (sess["id"], now_iso, job["id"]))
    return str(sess["id"])


def _start_run(settings, conn, job: dict, *, trigger: str, scheduled_for: str, now_iso: str) -> dict:
    from . import runner  # 순환 import 방지(로컬)
    sid = _session_for_job(conn, job, now_iso)
    run = repo.create_run(conn, sid, job["prompt"], max_steps=int(job["max_steps"] or 6))
    cron_run_id = _insert_cron_run(conn, job_id=job["id"], run_id=run["id"], scheduled_for=scheduled_for,
                                   trigger=trigger, status="running", now_iso=now_iso)
    with repo.tx(conn):
        conn.execute("UPDATE cron_jobs SET last_run_at = ?, last_status = 'running', updated_at = ? WHERE id = ?",
                     (now_iso, now_iso, job["id"]))
    runner.start_run_thread(settings, run["id"])
    return {"cron_run_id": cron_run_id, "run_id": run["id"], "job_id": job["id"]}


def start_manual(settings, conn, job_id: str, *, now: datetime | None = None) -> dict:
    """즉시 실행(trigger=manual) — 일시정지 상태여도 실행한다. 그 job 의 활성 실행이 있으면 CronConflict."""
    job = get_job(conn, job_id)
    if job is None:
        raise CronError("예약을 찾을 수 없어요.")
    if is_running(conn, job_id):
        raise CronConflict("이 예약은 지금 실행 중이에요. 끝난 뒤에 다시 시도해 주세요.")
    ts = to_utc_iso(now or utc_now())
    return _start_run(settings, conn, job, trigger="manual", scheduled_for=ts, now_iso=ts)


# ── tick (스케줄러가 15초마다 호출) ──────────────────────────
def tick(settings, conn, *, now: datetime | None = None) -> dict:
    now_dt = (now or utc_now())
    now_dt = now_dt.astimezone(timezone.utc) if now_dt.tzinfo is not None else now_dt.replace(tzinfo=timezone.utc)
    conf = settings_for(conn)
    result = {"enabled": True, "started": [], "skipped": [], "advanced": 0}
    if not conf["enabled"]:
        result["enabled"] = False
        return result
    tz = app_timezone(conn)
    now_iso = to_utc_iso(now_dt)
    rows = conn.execute(
        "SELECT * FROM cron_jobs WHERE enabled = 1 AND paused = 0 AND next_run_at IS NOT NULL AND next_run_at <= ? "
        "ORDER BY next_run_at ASC, rowid ASC", (now_iso,)).fetchall()
    for row in rows:
        job = dict(row)
        scheduled = str(job["next_run_at"])
        sched_dt = parse_iso(scheduled) or now_dt
        late_s = (now_dt - sched_dt).total_seconds()
        trigger = "schedule"
        if late_s > MISSED_LATE_S:
            if conf["missed_policy"] == "once" and late_s <= conf["missed_grace_hours"] * 3600:
                trigger = "catch_up"           # 유예 안이면 job 당 딱 1회 보완
            else:
                if _claim_next(conn, job, scheduled, now_dt, tz) is None:
                    continue                    # 다른 인스턴스가 이미 가져간 예약
                _insert_cron_run(conn, job_id=job["id"], run_id=None, scheduled_for=scheduled, trigger="schedule",
                                 status="skipped", now_iso=now_iso, skip_reason="missed")
                with repo.tx(conn):
                    conn.execute("UPDATE cron_jobs SET last_status = 'skipped', updated_at = ? WHERE id = ?",
                                 (now_iso, job["id"]))
                result["skipped"].append({"job_id": job["id"], "reason": "missed"})
                result["advanced"] += 1
                continue
        if is_running(conn, job["id"]):
            if _claim_next(conn, job, scheduled, now_dt, tz) is None:
                continue
            _insert_cron_run(conn, job_id=job["id"], run_id=None, scheduled_for=scheduled, trigger=trigger,
                             status="skipped", now_iso=now_iso, skip_reason="overlap")
            result["skipped"].append({"job_id": job["id"], "reason": "overlap"})
            result["advanced"] += 1
            continue
        if active_count(conn) >= conf["max_parallel_jobs"]:
            if _claim_next(conn, job, scheduled, now_dt, tz) is None:
                continue
            _insert_cron_run(conn, job_id=job["id"], run_id=None, scheduled_for=scheduled, trigger=trigger,
                             status="skipped", now_iso=now_iso, skip_reason="busy")
            result["skipped"].append({"job_id": job["id"], "reason": "busy"})
            result["advanced"] += 1
            continue
        if conf["skip_when_over_budget"] and month_over_budget(conn):
            if _claim_next(conn, job, scheduled, now_dt, tz) is None:
                continue
            _insert_cron_run(conn, job_id=job["id"], run_id=None, scheduled_for=scheduled, trigger=trigger,
                             status="skipped", now_iso=now_iso, skip_reason="budget")
            result["skipped"].append({"job_id": job["id"], "reason": "budget"})
            result["advanced"] += 1
            continue
        if _claim_next(conn, job, scheduled, now_dt, tz) is None:
            continue
        started = _start_run(settings, conn, job, trigger=trigger, scheduled_for=scheduled, now_iso=now_iso)
        result["started"].append({"job_id": job["id"], **started, "trigger": trigger})
        result["advanced"] += 1
    return result


# ── runner 연동 ───────────────────────────────────────────────
def for_run(conn, run_id: str) -> dict | None:
    """이 run 이 예약 실행이면 {cron_run_id, job_id, mode, max_budget_seconds} — 아니면 None."""
    row = conn.execute(
        "SELECT cr.id AS cron_run_id, cr.job_id AS job_id, cj.mode AS mode, cj.max_budget_seconds AS max_budget_seconds "
        "FROM cron_runs cr JOIN cron_jobs cj ON cj.id = cr.job_id WHERE cr.run_id = ? LIMIT 1", (run_id,)).fetchone()
    if row is None:
        return None
    return {"cron_run_id": row["cron_run_id"], "job_id": row["job_id"], "mode": row["mode"],
            "max_budget_seconds": int(row["max_budget_seconds"] or 0)}


def _last_assistant_text(conn, session_id: str, run_id: str) -> str:
    row = conn.execute(
        "SELECT content FROM messages WHERE session_id = ? AND run_id = ? AND role = 'assistant' "
        "ORDER BY created_at DESC, rowid DESC LIMIT 1", (session_id, run_id)).fetchone()
    return str(row["content"] or "") if row is not None else ""


def _prune_runs(conn, job_id: str, keep: int) -> int:
    keep = max(1, int(keep))
    with repo.tx(conn):
        cur = conn.execute(
            "DELETE FROM cron_runs WHERE job_id = ? AND id NOT IN ("
            "  SELECT id FROM cron_runs WHERE job_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?)",
            (job_id, job_id, keep))
    return int(cur.rowcount or 0)


def on_run_finished(conn, run_id: str) -> dict | None:
    """runner._finish 에서 호출 — 연결된 cron_runs 를 닫고 job 통계를 갱신한다(예약 실행이 아니면 None).

    반환: {"closed": bool, "cron_run_id", "job_id", "job_name", "status"}
    - closed=True 는 이번 호출이 cron_runs 를 queued/running → 종료 상태로 '새로' 닫았다는 뜻이다.
      조건부 UPDATE(rowcount==1)로 한 번만 참이 되므로 _finish 가 여러 번 불려도 완료 알림은 딱 1회다.
    """
    row = conn.execute("SELECT * FROM cron_runs WHERE run_id = ? LIMIT 1", (run_id,)).fetchone()
    if row is None:
        return None
    cr = dict(row)
    if cr["status"] in TERMINAL_CRON_STATUSES:
        return {"closed": False, "cron_run_id": cr["id"], "job_id": cr["job_id"], "job_name": None,
                "status": cr["status"]}  # 이미 닫힘 — 다시 알리지 않는다
    run = repo.get_run(conn, run_id)
    if run is None:
        return None
    status = run["status"]
    if status not in ("completed", "failed", "canceled"):
        return None
    ts = _now_utc_iso()
    if status == "completed":
        result_text = _last_assistant_text(conn, run["session_id"], run_id)[:MAX_RESULT_CHARS]
    else:
        result_text = str(run.get("error") or run.get("stop_reason") or "실패")[:MAX_RESULT_CHARS]
    with repo.tx(conn):
        cur = conn.execute(
            "UPDATE cron_runs SET status = ?, finished_at = ?, result_text = ? "
            "WHERE id = ? AND status IN ('queued','running')", (status, ts, result_text, cr["id"]))
    if int(cur.rowcount or 0) != 1:
        return {"closed": False, "cron_run_id": cr["id"], "job_id": cr["job_id"], "job_name": None, "status": status}
    job = get_job(conn, cr["job_id"])
    if job is None:
        return {"closed": True, "cron_run_id": cr["id"], "job_id": cr["job_id"], "job_name": "", "status": status}
    conf = settings_for(conn)
    failures = int(job.get("consecutive_failures") or 0)
    paused = int(job.get("paused") or 0)
    pause_reason = job.get("pause_reason")
    if status == "completed":
        failures = 0
    elif status == "failed":
        failures += 1
        if conf["failure_pause_after"] > 0 and failures >= conf["failure_pause_after"]:
            paused = 1
            pause_reason = "failures"
    with repo.tx(conn):
        conn.execute(
            "UPDATE cron_jobs SET last_status = ?, consecutive_failures = ?, paused = ?, pause_reason = ?, updated_at = ? "
            "WHERE id = ?", (status, failures, paused, pause_reason, ts, job["id"]))
    _prune_runs(conn, job["id"], conf["output_retention"])
    return {"closed": True, "cron_run_id": cr["id"], "job_id": cr["job_id"], "job_name": str(job.get("name") or ""),
            "status": status}


def reconcile_startup(settings, conn, *, now: datetime | None = None) -> dict:
    """앱 시작 때 — 지난 프로세스가 남긴 queued/running cron_runs 를 닫는다(자동 재실행 없음)."""
    ts = to_utc_iso(now or utc_now())
    closed = 0
    rows = conn.execute("SELECT * FROM cron_runs WHERE status IN ('queued','running')").fetchall()
    for row in rows:
        cr = dict(row)
        run = repo.get_run(conn, cr["run_id"]) if cr["run_id"] else None
        if run is not None and run["status"] in ("completed", "failed", "canceled"):
            status, text = run["status"], str(run.get("error") or "")
            with repo.tx(conn):
                conn.execute("UPDATE cron_runs SET status = ?, finished_at = COALESCE(finished_at, ?), result_text = ? WHERE id = ?",
                             (status, ts, text[:MAX_RESULT_CHARS], cr["id"]))
        else:
            if run is not None:
                with repo.tx(conn):
                    conn.execute("UPDATE runs SET status = 'canceled', stop_reason = 'interrupted', "
                                 "error = '앱이 꺼져 실행이 중단됐어요.', updated_at = ? WHERE id = ?", (ts, run["id"]))
                repo.add_event(conn, run["id"], "done", {"status": "canceled", "stop_reason": "interrupted"})
            with repo.tx(conn):
                conn.execute(
                    "UPDATE cron_runs SET status = 'canceled', skip_reason = 'interrupted', finished_at = ?, "
                    "result_text = '앱이 꺼져 실행이 중단됐어요.' WHERE id = ?", (ts, cr["id"]))
        job = get_job(conn, cr["job_id"])
        if job is not None and job.get("last_status") == "running":
            with repo.tx(conn):
                conn.execute("UPDATE cron_jobs SET last_status = 'canceled', updated_at = ? WHERE id = ?", (ts, job["id"]))
        closed += 1
    # v0.5.3: 예약이 지워진 뒤 남은 실행 기록(테스트 잔재·비정상 종료 등)은 시작 때 정리한다 — 유령 기록이 남지 않게
    with repo.tx(conn):
        cur = conn.execute("DELETE FROM cron_runs WHERE job_id NOT IN (SELECT id FROM cron_jobs)")
    orphans = int(cur.rowcount or 0)
    return {"interrupted": closed, "orphans_removed": orphans}


# ── 조회·안 읽음 ──────────────────────────────────────────────
def job_public(conn, job: dict, *, tz: str | None = None) -> dict:
    tz_name = tz or app_timezone(conn)
    try:
        preview = preview_text(job["schedule"])
    except CronError:
        preview = ""
    return {
        **job,
        "describe": describe(job["schedule"]),
        "preview": preview,
        "next_run_local": local_text(job.get("next_run_at"), tz_name),
        "last_run_local": local_text(job.get("last_run_at"), tz_name),
        "is_running": is_running(conn, job["id"]),
    }


def list_runs(conn, job_id: str, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM cron_runs WHERE job_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (job_id, max(1, min(int(limit), 100)))).fetchall()
    return [dict(r) for r in rows]


def run_detail(conn, cron_run_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM cron_runs WHERE id = ?", (cron_run_id,)).fetchone()
    if row is None:
        return None
    out = dict(row)
    steps: list[dict] = []
    if out.get("run_id"):
        rows = conn.execute(
            "SELECT step_no, tool, status, error FROM tool_calls WHERE run_id = ? ORDER BY rowid ASC LIMIT 30",
            (out["run_id"],)).fetchall()
        steps = [{"step_no": r["step_no"], "tool": r["tool"], "status": r["status"],
                  "summary": (r["error"] or "")[:200]} for r in rows]
    out["tool_calls"] = steps
    return out


def unread_count(conn) -> int:
    seen = str(repo.get_setting(conn, SETTING_SEEN_AT, "") or "")
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM cron_runs WHERE status IN ('completed','failed','canceled') "
        "AND finished_at IS NOT NULL AND finished_at > ?", (seen,)).fetchone()
    return int(row["n"] if row is not None else 0)


def mark_seen(conn, *, now: datetime | None = None) -> None:
    repo.set_setting(conn, SETTING_SEEN_AT, to_utc_iso(now or utc_now()))


# ── 스케줄러 스레드 ───────────────────────────────────────────
class Scheduler:
    """데몬 스레드 1개 — TICK_SECONDS 마다 tick() 을 부른다. stop() 은 즉시 깨어난다."""

    def __init__(self, settings, interval: float = TICK_SECONDS):
        self.settings = settings
        self.interval = max(0.05, float(interval))
        self._stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.ticks = 0
        self.last_error: str | None = None

    def start(self) -> "Scheduler":
        if self.thread is not None and self.thread.is_alive():
            return self
        self.thread = threading.Thread(target=self._loop, name="cron-scheduler", daemon=True)
        self.thread.start()
        return self

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self.thread is not None:
            self.thread.join(timeout)

    def _loop(self) -> None:
        from ..db.connection import connect
        while not self._stop.is_set():
            conn = None
            try:
                conn = connect(self.settings.db_path)
                tick(self.settings, conn)
                self.ticks += 1
                self.last_error = None
            except Exception as exc:  # noqa: BLE001 — 스케줄러 루프는 어떤 오류로도 죽지 않는다
                self.last_error = str(exc)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:  # noqa: BLE001
                        pass
            self._stop.wait(self.interval)


_scheduler_lock = threading.Lock()
_schedulers: dict[str, Scheduler] = {}


def start_scheduler(settings, interval: float = TICK_SECONDS) -> Scheduler | None:
    """앱 시작 때 1번 — Settings.scheduler_enabled 가 꺼져 있으면 아무것도 하지 않는다(테스트 기본 꺼짐)."""
    if not getattr(settings, "scheduler_enabled", True):
        return None
    key = str(settings.db_path)
    with _scheduler_lock:
        existing = _schedulers.get(key)
        if existing is not None and existing.thread is not None and existing.thread.is_alive():
            return existing
        sched = Scheduler(settings, interval=interval).start()
        _schedulers[key] = sched
        return sched


def stop_scheduler(settings) -> None:
    key = str(settings.db_path)
    with _scheduler_lock:
        sched = _schedulers.pop(key, None)
    if sched is not None:
        sched.stop()


def get_scheduler(settings) -> Scheduler | None:
    with _scheduler_lock:
        return _schedulers.get(str(settings.db_path))


__all__ = [
    "TICK_SECONDS", "MISSED_LATE_S", "MODES", "TRIGGERS", "SKIP_REASONS", "PRESET_DESCRIPTIONS", "DEFAULT_TZ",
    "CronError", "CronConflict", "utc_now", "to_utc_iso", "parse_iso", "app_timezone", "local_text",
    "validate_schedule", "next_run", "describe", "preview_text", "settings_for",
    "get_job", "list_jobs", "create_job", "update_job", "delete_job", "recompute_next_runs",
    "is_running", "active_count", "month_over_budget", "start_manual", "tick",
    "for_run", "on_run_finished", "reconcile_startup", "job_public", "list_runs", "run_detail",
    "unread_count", "mark_seen", "Scheduler", "start_scheduler", "stop_scheduler", "get_scheduler",
]
