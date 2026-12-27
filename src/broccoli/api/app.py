"""로컬 API(FastAPI) + 정적 화면 서빙.

- 127.0.0.1 에만 바인딩한다(외부 네트워크 노출 금지).
- `/api/*` 는 실행 토큰(`Authorization: Bearer <토큰>`, SSE는 `?token=`)이 있어야 한다.
  예외: `GET /api/health` (인증 불필요).
- 오류 응답 형식은 하나다: ``{"error": {"code": "...", "message": "한국어 설명"}}``.
"""

from __future__ import annotations

import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from ..config import APP_NAME, Settings
from ..db import repo
from ..db.connection import connect
from ..db.migrate import migrate_legacy_db
from ..usage import usage_summary
from . import (routes_attachments, routes_backup, routes_browser, routes_chat, routes_cron, routes_kb, routes_local, routes_mcp,
               routes_memory, routes_quick, routes_settings, routes_system, routes_updates, routes_voice)
from ..core import browser as browser_core, cron, local_runtime, maintenance, mcp, memory, skills, soul
from .deps import extract_token, token_matches

PUBLIC_API_PATHS = frozenset({"/api/health"})

ERROR_MESSAGES = {
    "unauthorized": "인증 토큰이 없거나 올바르지 않습니다. 앱을 다시 실행해 주세요.",
    "not_found": "요청한 경로를 찾을 수 없습니다.",
    "invalid_state": "지금 상태에서는 할 수 없는 요청입니다.",
    "validation_error": "요청 형식이 올바르지 않습니다.",
    "internal": "앱 내부에서 문제가 생겼습니다.",
}


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message}})


def _code_for_status(status_code: int) -> str:
    if status_code == 401:
        return "unauthorized"
    if status_code == 404:
        return "not_found"
    if status_code in (405, 409):
        return "invalid_state"
    if status_code == 422:
        return "validation_error"
    return "internal" if status_code >= 500 else "invalid_state"


def create_app(settings: Settings) -> FastAPI:
    """FastAPI 앱을 만든다(테스트에서는 TestClient로, 실제 실행은 uvicorn으로)."""
    # v0.8.6: Windows 레지스트리의 .js Content-Type 이 text/plain 이어도 브라우저가 JS 를 실행하도록 고정한다.
    mimetypes.add_type("text/javascript", ".js", strict=True)
    mimetypes.add_type("text/javascript", ".mjs", strict=True)
    migrate_legacy_db(settings.db_path)   # 옛 DB 이름이 남아 있으면 첫 요청 전에 안전하게 옮긴다
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # M3-5: 예약 스케줄러 데몬 스레드 — Settings.scheduler_enabled 가 꺼져 있으면(테스트 기본) 시작하지 않는다
        cron.start_scheduler(settings)
        if settings.voice_enabled:
            try:
                from ..core import overlay as _overlay, voice as _voice
                _overlay.ensure_native()
                _voice.runtime_for(settings).reload()
            except Exception:  # noqa: BLE001 — 음성 장치·훅이 없어도 앱은 뜬다
                pass
        try:
            yield
        finally:
            cron.stop_scheduler(settings)
            try:
                from ..core import overlay as _overlay, stt as _stt, voice as _voice
                _voice.reset_runtimes()
                _stt.stop_local_servers()
                _overlay.shutdown_native()
            except Exception:  # noqa: BLE001
                pass
            # 앱/서버 종료 시 브로콜리 전용 프로필 브라우저 프로세스 트리까지 확실히 정리한다
            browser_core.shutdown_all()

    app = FastAPI(title=APP_NAME, version=__version__, docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)
    app.state.settings = settings

    allowed_origin = f"http://{settings.host}:{settings.port}"
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[allowed_origin],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and path not in PUBLIC_API_PATHS:
            if not token_matches(settings.token, extract_token(request)):
                return error_response(401, "unauthorized", ERROR_MESSAGES["unauthorized"])
        return await call_next(request)

    # v0.5.7 보안: Host 헤더 검증 + 보안 응답 헤더. (나중에 추가한 미들웨어가 바깥쪽에서 먼저 실행된다)
    local_hostnames = frozenset({"127.0.0.1", "localhost", "::1"})

    def _host_name(header: str) -> str:
        host = str(header or "").strip().lower()
        if host.startswith("["):  # [::1]:8765
            return host[1:].split("]", 1)[0]
        return host.rsplit(":", 1)[0] if host.count(":") == 1 else host

    @app.middleware("http")
    async def require_local_host(request: Request, call_next):
        """DNS 리바인딩 방어 — Host 가 로컬 주소가 아니면 API·정적 파일 모두 거부한다."""
        if _host_name(request.headers.get("host", "")) not in local_hostnames:
            return JSONResponse(status_code=403, content={"error": {
                "code": "forbidden", "message": "로컬 주소(127.0.0.1·localhost)로만 접속할 수 있어요."}})
        return await call_next(request)

    security_headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Content-Security-Policy": (
            "default-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'; "
            "img-src 'self' data: blob:; media-src 'self' data: blob:; font-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'"),
    }

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        for key, value in security_headers.items():
            if key not in response.headers:
                response.headers[key] = value
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        code = _code_for_status(exc.status_code)
        detail = getattr(exc, "detail", None)
        # 라우트가 한국어 detail 을 준 HTTPException 은 그 문구를 그대로 보여 준다(기본 영어 문구는 일반 메시지로).
        if isinstance(detail, str) and any(ord(ch) > 127 for ch in detail):
            message = detail
        else:
            message = ERROR_MESSAGES.get(code, "요청을 처리할 수 없습니다.")
        return error_response(exc.status_code, code, message)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return error_response(422, "validation_error", ERROR_MESSAGES["validation_error"])

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        return error_response(500, "internal", ERROR_MESSAGES["internal"])

    @app.get("/api/health")
    async def health():
        """살아있음 확인(인증 불필요). last_prune = 마지막 세션 자동 정리 결과(sessions.last_prune)."""
        last_prune = None
        format_stats = None
        try:
            conn = connect(settings.db_path)
            try:
                last_prune = repo.get_setting(conn, maintenance.SETTING_LAST_PRUNE, None)
                # v0.9.2 P1-3: 모델 응답 형식 오류율·유형을 상태 응답에서도 볼 수 있게 한다
                format_stats = repo.get_setting(conn, "llm.format_stats", None)
            finally:
                conn.close()
        except Exception:  # noqa: BLE001 — 상태 확인이 실패해도 health 는 응답한다
            last_prune = None
            format_stats = None
        return {"ok": True, "name": APP_NAME, "version": __version__, "port": settings.port,
                "last_prune": last_prune, "format_stats": format_stats or {}}

    @app.get("/api/usage")
    async def usage(range_: str = Query("month", alias="range", pattern="^(today|month)$")):
        """토큰·비용 요약(오늘·이번 달, 모델별) — 사이드바 사용량 위젯과 설정 '사용량 상세'가 쓴다(§9.2)."""
        conn = connect(settings.db_path)
        try:
            return usage_summary(conn, range=range_)
        finally:
            conn.close()

    routes_settings.register(app, settings)
    routes_chat.register(app, settings)
    routes_memory.register(app, settings)
    routes_kb.register(app, settings)
    routes_backup.register(app, settings)
    routes_mcp.register(app, settings)
    routes_cron.register(app, settings)
    routes_attachments.register(app, settings)  # M3-7: 업로드·조회
    routes_local.register(app, settings)        # M3-7: 로컬 LLM 감지
    routes_updates.register(app, settings)      # M3-7: 업데이트 확인
    routes_quick.register(app, settings)        # M4-2: 자주 쓰는 프롬프트 단축어
    routes_browser.register(app, settings)      # M5-2: PC 브라우저 상태·데이터 지우기
    routes_system.register(app, settings)       # v0.4.0: 결과 파일 열기·알림 이동
    routes_voice.register(app, settings)        # v0.8.1: PTT 음성 제어·STT·즉시 명령

    # 시작 준비: SOUL.md·MEMORY.md 기본 파일, skills/ 폴더 스캔(DB 목록 동기화), 켜진 MCP 도구 등록
    soul.ensure_soul(settings)
    memory.ensure_memory_md(settings)
    boot_conn = connect(settings.db_path)
    try:
        skills.bootstrap(settings, boot_conn)
        mcp.sync_tool_registry(settings, boot_conn)
        maintenance.startup(settings, boot_conn)  # 전화번호 마스킹 설정 반영 · 세션 자동 정리 · 로그 회전
        cron.reconcile_startup(settings, boot_conn)  # M3-5: 지난 프로세스가 남긴 예약 실행 기록 정리(자동 재실행 없음)
    finally:
        boot_conn.close()

    # M3-7: 앱 시작 뒤 백그라운드 — 로컬 LLM 서버 감지(루프백). 업데이트 확인(start_check_async)은 실제 실행 진입(main)에서 띄운다
    # (create_app 은 테스트도 부르므로 여기서 네트워크를 부르지 않는다).
    local_runtime.start_probe_async(settings)
    # v0.5.4: 시작 직후 백그라운드로 7일 지난 임시 파일·오래된 로그 정리(시작 시간을 늘리지 않는다)
    if getattr(settings, "background_cleanup_enabled", False):
        maintenance.start_cleanup_async(settings)

    # 정적 화면: "/" → index.html. /api 경로는 위 라우트·미들웨어가 먼저 처리한다.
    app.mount("/", StaticFiles(directory=str(settings.web_dir), html=True), name="web")
    return app
