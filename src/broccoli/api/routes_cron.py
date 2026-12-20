"""예약 작업(cron) API — 등록·수정·일시정지·삭제·즉시 실행·최근 실행 기록·안 읽음 표시 (M3-5)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from ..config import Settings
from ..core import cron
from ..db.connection import connect


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _bad(message: str) -> JSONResponse:
    return _err(422, "validation_error", message)


def _run_public(conn, row: dict, tz: str, *, full: bool = False) -> dict:
    out = dict(row)
    out["scheduled_local"] = cron.local_text(row.get("scheduled_for"), tz)
    out["started_local"] = cron.local_text(row.get("started_at"), tz)
    out["finished_local"] = cron.local_text(row.get("finished_at"), tz)
    if not full:
        out["result_text"] = (out.get("result_text") or "")[:200]
    return out


def register(app: FastAPI, settings: Settings) -> None:
    def _job_out(conn, job: dict) -> dict:
        return {"job": cron.job_public(conn, job)}

    @app.get("/api/cron")
    async def list_cron():
        conn = connect(settings.db_path)
        try:
            tz = cron.app_timezone(conn)
            jobs = [cron.job_public(conn, j, tz=tz) for j in cron.list_jobs(conn)]
            sched = cron.get_scheduler(settings)
            return {
                "jobs": jobs,
                "settings": cron.settings_for(conn),
                "timezone": tz,
                "unread": cron.unread_count(conn),
                "scheduler": {
                    "enabled": bool(getattr(settings, "scheduler_enabled", True)),
                    "running": bool(sched is not None and sched.thread is not None and sched.thread.is_alive()),
                    "ticks": int(sched.ticks) if sched is not None else 0,
                },
            }
        finally:
            conn.close()

    @app.post("/api/cron/preview")
    async def preview_cron(payload: dict):
        """저장 전 스케줄 미리보기 — 한국어 문장 + 다음 실행 시각(설정 시간대)."""
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                expr = cron.validate_schedule(body.get("schedule"))
            except cron.CronError as exc:
                return _bad(str(exc))
            tz = cron.app_timezone(conn)
            nxt = cron.to_utc_iso(cron.next_run(expr, after=cron.utc_now(), tz=tz))
            return {
                "ok": True,
                "schedule": expr,
                "preview": cron.preview_text(expr),
                "describe": cron.describe(expr),
                "next_run_local": cron.local_text(nxt, tz),
            }
        finally:
            conn.close()

    @app.post("/api/cron")
    async def create_cron(payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                job = cron.create_job(
                    conn,
                    name=body.get("name"),
                    prompt=body.get("prompt"),
                    schedule=body.get("schedule"),
                    mode=body.get("mode") or cron.settings_for(conn)["default_mode"],
                    max_steps=body.get("max_steps"),
                    max_budget_seconds=body.get("max_budget_seconds"),
                    enabled=bool(body.get("enabled", True)),
                )
            except cron.CronError as exc:
                return _bad(str(exc))
            return JSONResponse(status_code=201, content={"ok": True, **_job_out(conn, job)})
        finally:
            conn.close()

    @app.put("/api/cron/{job_id}")
    async def put_cron(job_id: str, payload: dict):
        body = payload or {}
        fields: dict = {}
        for key in ("name", "prompt", "schedule", "mode", "max_steps", "max_budget_seconds"):
            if key in body:
                fields[key] = body[key]
        if "enabled" in body:
            if not isinstance(body["enabled"], bool):
                return _bad("enabled 는 true/false 여야 해요.")
            fields["enabled"] = body["enabled"]
        conn = connect(settings.db_path)
        try:
            try:
                job = cron.update_job(conn, job_id, fields)
            except cron.CronError as exc:
                return _bad(str(exc))
            if job is None:
                return _err(404, "not_found", "예약을 찾을 수 없어요.")
            return {"ok": True, **_job_out(conn, job)}
        finally:
            conn.close()

    @app.patch("/api/cron/{job_id}")
    async def patch_cron(job_id: str, payload: dict):
        """일시정지/재개(enabled) — PUT 과 같은 처리지만 enabled 만 받는 용도로도 쓴다."""
        body = payload or {}
        if "enabled" in body and not isinstance(body["enabled"], bool):
            return _bad("enabled 는 true/false 여야 해요.")
        fields = {k: body[k] for k in ("enabled", "mode", "max_steps", "max_budget_seconds") if k in body}
        conn = connect(settings.db_path)
        try:
            try:
                job = cron.update_job(conn, job_id, fields)
            except cron.CronError as exc:
                return _bad(str(exc))
            if job is None:
                return _err(404, "not_found", "예약을 찾을 수 없어요.")
            return {"ok": True, **_job_out(conn, job)}
        finally:
            conn.close()

    @app.delete("/api/cron/{job_id}")
    async def delete_cron(job_id: str):
        conn = connect(settings.db_path)
        try:
            if not cron.delete_job(conn, job_id):
                return _err(404, "not_found", "예약을 찾을 수 없어요.")
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/api/cron/{job_id}/run")
    async def run_cron_now(job_id: str):
        conn = connect(settings.db_path)
        try:
            if cron.get_job(conn, job_id) is None:
                return _err(404, "not_found", "예약을 찾을 수 없어요.")
            try:
                result = cron.start_manual(settings, conn, job_id)
            except cron.CronConflict as exc:
                return _err(409, "invalid_state", str(exc))
            except cron.CronError as exc:
                return _bad(str(exc))
            return {"ok": True, **result}
        finally:
            conn.close()

    @app.get("/api/cron/{job_id}/runs")
    async def cron_runs_of_job(job_id: str, limit: int = 20):
        conn = connect(settings.db_path)
        try:
            if cron.get_job(conn, job_id) is None:
                return _err(404, "not_found", "예약을 찾을 수 없어요.")
            tz = cron.app_timezone(conn)
            runs = [_run_public(conn, r, tz) for r in cron.list_runs(conn, job_id, limit=limit)]
            return {"runs": runs, "count": len(runs)}
        finally:
            conn.close()

    @app.get("/api/cron/runs/{cron_run_id}")
    async def cron_run_detail(cron_run_id: str):
        conn = connect(settings.db_path)
        try:
            detail = cron.run_detail(conn, cron_run_id)
            if detail is None:
                return _err(404, "not_found", "실행 기록을 찾을 수 없어요.")
            tz = cron.app_timezone(conn)
            out = _run_public(conn, detail, tz, full=True)
            return out
        finally:
            conn.close()

    @app.post("/api/cron/seen")
    async def cron_seen():
        conn = connect(settings.db_path)
        try:
            cron.mark_seen(conn)
            return {"ok": True, "unread": cron.unread_count(conn)}
        finally:
            conn.close()
