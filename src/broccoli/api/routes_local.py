"""로컬 LLM 자동 감지 API (M3-7) — 설정 '내 PC (로컬 LLM)' 카드가 쓴다."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from ..config import Settings
from ..core import local_runtime
from ..db.connection import connect


def register(app: FastAPI, settings: Settings) -> None:
    @app.get("/api/local/probe")
    async def get_local_probe():
        """캐시된 감지 결과(없으면 지금 감지). enabled=false 면 빈 목록."""
        conn = connect(settings.db_path)
        try:
            return local_runtime.status(conn, run_if_missing=True)
        finally:
            conn.close()

    @app.post("/api/local/probe")
    async def run_local_probe():
        """지금 다시 감지(0.6초 타임아웃 × 포트 수, 동시 시도)."""
        conn = connect(settings.db_path)
        try:
            return local_runtime.probe(conn)
        finally:
            conn.close()

    @app.post("/api/local/use")
    async def use_local_server(payload: dict | None = None):
        """[이 서버 사용] — 로컬 공급자 주소·모델 캐시를 채우고 공급자를 local 로 고른다(루프백만 허용)."""
        data = payload or {}
        base_url = str(data.get("base_url") or "").strip()
        models = data.get("models") or []
        if not base_url:
            raise HTTPException(422, "로컬 서버 주소가 비어 있어요.")
        if not isinstance(models, list):
            raise HTTPException(422, "모델 목록은 배열이어야 합니다.")
        conn = connect(settings.db_path)
        try:
            try:
                return local_runtime.apply_server(conn, base_url, models)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
