"""FastAPI 의존성 도우미: 설정 조회, 실행 토큰 추출·비교."""

from __future__ import annotations

import secrets

from fastapi import Request

from ..config import Settings


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def _is_sse_events_path(path: str) -> bool:
    """SSE 이벤트 스트림 경로(/api/runs/<id>/events, /api/voice/events)만 쿼리 토큰을 허용한다."""
    parts = [p for p in str(path or "").split("/") if p]
    if parts == ["api", "voice", "events"]:
        return True
    return len(parts) == 4 and parts[0] == "api" and parts[1] == "runs" and parts[3] == "events"


def extract_token(request: Request) -> str:
    """Authorization 헤더 토큰을 우선 읽고, EventSource 는 헤더를 못 넣으므로 SSE /events 경로에서만 query token 을 허용한다."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    if _is_sse_events_path(request.url.path):
        return request.query_params.get("token", "")
    return ""


def token_matches(expected: str, supplied: str) -> bool:
    if not expected or not supplied:
        return False
    return secrets.compare_digest(expected, supplied)
