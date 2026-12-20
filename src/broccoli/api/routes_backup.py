"""대화 내보내기 · 전체 백업 · 복원 API (M2-5B).

- GET  /api/sessions/{id}/export → zip(Markdown + manifest.json) 내려받기
- GET  /api/sessions/{id}/export?format=md → Markdown(.md) 한 파일로 내려받기 (v0.5.4 — 앱 창은 [다른 이름으로 저장] 창으로 저장)
- POST /api/backup               → 전체 백업 zip 내려받기(DB 스냅샷·SOUL·MEMORY·skills·vault·manifest)
- POST /api/backup/restore       → 백업 zip 을 복원(본문이 zip 바이트이거나 JSON {"path": "..."}).
                                   복원 전 자동 백업(pre-restore-*.zip) 후 교체. 화면에 "다시 시작해 주세요" 안내.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response

from ..config import Settings
from ..core import backup
from ..db.connection import connect

MAX_RESTORE_BODY_BYTES = 512 * 1024 * 1024


def _err(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": "validation_error", "message": message}})


def register(app: FastAPI, settings: Settings) -> None:
    @app.get("/api/sessions/{session_id}/export")
    def export_session(session_id: str, format_: str = Query("zip", alias="format")):
        want_md = str(format_ or "").strip().lower() in ("md", "markdown")
        conn = connect(settings.db_path)
        try:
            if want_md:
                try:
                    data = backup.export_session_markdown(conn, settings, session_id)
                except backup.BackupError:
                    raise HTTPException(404, "대화방을 찾을 수 없습니다.") from None
                md_name = backup.markdown_filename(data["session"])
                return Response(content=data["markdown"], media_type="text/markdown; charset=utf-8", headers={
                    "Content-Disposition": (
                        f'attachment; filename="broccoli-chat-{session_id}.md"; '
                        f"filename*=UTF-8''{quote(md_name)}"
                    ),
                    "X-Export-Filename": quote(md_name),
                    "Cache-Control": "no-store",
                })
            try:
                payload, _md_name = backup.export_session_zip(conn, settings, session_id)
            except backup.BackupError:
                raise HTTPException(404, "대화방을 찾을 수 없습니다.") from None
        finally:
            conn.close()
        return Response(content=payload, media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="broccoli-chat-{session_id}.zip"'})

    @app.post("/api/backup")
    def create_backup():
        try:
            payload, manifest = backup.build_backup_bytes(settings)
        except backup.BackupError as exc:
            return _err(422, str(exc))
        stamp = str(manifest["created_at"]).replace("-", "").replace(":", "")[:13]
        return Response(content=payload, media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="broccoli-backup-{stamp}.zip"',
            "X-Backup-Files": str(len(manifest.get("files") or []))})

    @app.post("/api/backup/restore")
    async def restore_backup(request: Request):
        content_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
        if content_type == "application/json":
            try:
                body = await request.json()
            except ValueError:
                body = {}
            raw_path = str((body or {}).get("path") or "").strip() if isinstance(body, dict) else ""
            if not raw_path:
                return _err(422, "복원할 백업 파일 경로가 필요합니다.")
            source = Path(raw_path).expanduser()
            try:
                resolved = source.resolve()
                data_root = Path(settings.data_dir).resolve()
                resolved.relative_to(data_root)
            except (OSError, ValueError):
                return _err(422, "복원할 백업 파일은 브로콜리 데이터 폴더(또는 그 안의 backups 폴더)에 있어야 해요.")
            source = resolved
            if not source.is_file():
                return _err(422, "백업 파일을 찾을 수 없어요.")
        else:
            declared = request.headers.get("content-length")
            if declared:
                try:
                    if int(declared) > MAX_RESTORE_BODY_BYTES:
                        return _err(422, "복원할 백업 파일이 너무 커요(최대 512MB).")
                except ValueError:
                    return _err(422, "Content-Length 값이 올바르지 않아요.")
            raw = await request.body()
            if len(raw) > MAX_RESTORE_BODY_BYTES:
                return _err(422, "복원할 백업 파일이 너무 커요(최대 512MB).")
            if not raw:
                return _err(422, "복원할 백업 파일이 비어 있어요.")
            source = raw
        try:
            return backup.restore_backup(settings, source)
        except backup.BackupError as exc:
            return _err(422, str(exc))
