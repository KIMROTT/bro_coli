"""첨부 업로드·조회 API (M3-7).

- ``POST /api/attachments?filename=<이름>`` — 본문은 파일 원시 바이트(Content-Type 은 힌트로만). → 첨부 메타(201)
- ``GET /api/attachments/{att_id}`` — 저장된 원본(이미지 inline / 파일은 download). 인증 필수(`/api/*` 미들웨어).
"""

from __future__ import annotations

import urllib.parse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from ..config import Settings
from ..core import attachments
from ..db import repo
from ..db.connection import connect

MAX_BODY_BYTES = 100 * 1024 * 1024 + 1024  # 설정 최대(100MB) + 여유 — 이보다 크면 본문을 읽지 않고 거절한다
TOO_LARGE_MESSAGE = "파일이 너무 커요 — 최대 100MB 까지 올릴 수 있어요."


def register(app: FastAPI, settings: Settings) -> None:
    @app.post("/api/attachments")
    async def upload_attachment(request: Request, filename: str = ""):
        declared = request.headers.get("content-length")
        if declared:
            try:
                if int(declared) > MAX_BODY_BYTES:
                    raise HTTPException(413, TOO_LARGE_MESSAGE)
            except ValueError:
                pass
        raw = await request.body()
        if len(raw) > MAX_BODY_BYTES:
            raise HTTPException(413, TOO_LARGE_MESSAGE)
        conn = connect(settings.db_path)
        try:
            try:
                meta = attachments.save_upload(settings, conn, raw, filename or "첨부파일")
            except attachments.AttachmentError as exc:
                raise HTTPException(exc.status, exc.message) from None
            return JSONResponse(status_code=201, content=meta)
        finally:
            conn.close()

    @app.get("/api/attachments/{att_id}")
    async def get_attachment(att_id: str, download: int = 0):
        conn = connect(settings.db_path)
        try:
            att = repo.get_attachment(conn, att_id)
        finally:
            conn.close()
        if att is None:
            raise HTTPException(404, "첨부를 찾을 수 없어요.")
        path = attachments.file_path(settings, att)
        if path is None:
            raise HTTPException(404, "첨부 파일이 없어요.")
        headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400"}
        if download or att.get("kind") == "file":
            quoted = urllib.parse.quote(str(att.get("filename") or path.name))
            headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quoted}"
        else:
            headers["Content-Disposition"] = "inline"
        return FileResponse(path, media_type=str(att.get("mime") or "application/octet-stream"), headers=headers)
