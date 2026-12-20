"""PC 브라우저 상태·보안 로그인·세션 초기화 API (M5-2 · v0.5.2 P1).

- ``GET  /api/browser/status`` — 켜짐·브라우저 경로·실행 상태·프로필·저장된 로그인/세션 유무(호스트 목록만, 값 없음).
- ``POST /api/browser/login`` — 보안 로그인 카드 제출: 아이디·비밀번호를 DPAPI 금고에만 저장(응답·로그에 값 없음).
- ``GET  /api/browser/login/status?site=`` — 해당 사이트에 저장된 로그인이 있는지(값 없음).
- ``POST /api/browser/remember`` — '이 사이트 로그인을 기억할까요?' 동의 {host, remember}.
- ``POST /api/browser/forget`` — '이번만' 선택: 저장 로그인·기억 해제·백업 쿠키 정리.
- ``POST /api/browser/reset`` — [브라우저 세션 초기화]: 프로필(쿠키·캐시)+백업 쿠키+저장 로그인 전부 삭제.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from ..config import Settings
from ..core import browser as browser_core
from ..core import browser_login, browser_session
from ..db import repo
from ..db.connection import connect


def _resolve_host(payload: dict) -> str:
    data = payload or {}
    try:
        return browser_login.normalize_host(str(data.get("site") or data.get("host") or ""))
    except browser_login.LoginError as exc:
        raise HTTPException(422, str(exc)) from None


def register(app: FastAPI, settings: Settings) -> None:
    @app.get("/api/browser/status")
    async def browser_status():
        conn = connect(settings.db_path)
        try:
            enabled = bool(repo.get_setting(conn, "browser.enabled", True))
        finally:
            conn.close()
        m = browser_core.manager_for(settings)
        state = m.state() if m is not None else {
            "running": False, "mode": None, "url": "", "title": "",
            "installed": browser_core.detect_browser(),
            "profile_dir": str(settings.data_dir / "browser" / "profile"),
        }
        data_dir = settings.data_dir
        return {"enabled": enabled, **state,
                "remembered_hosts": browser_session.remembered_hosts(data_dir),
                "saved_login_hosts": browser_login.saved_hosts(data_dir),
                "has_saved_session": browser_session.has_saved(data_dir),
                "saved_cookie_count": browser_session.saved_count(data_dir)}

    @app.post("/api/browser/login")
    async def browser_login_save(payload: dict):
        """보안 로그인 카드 제출 — 값은 이 응답·로그·DB에 남지 않는다(DPAPI 금고에만)."""
        data = payload or {}
        host = _resolve_host(data)
        username = str(data.get("username") or "")
        password = str(data.get("password") or "")
        if not password:
            raise HTTPException(422, "비밀번호를 입력해 주세요.")
        try:
            saved = browser_login.save_login(settings.data_dir, host, username, password)
        except browser_login.LoginError as exc:
            raise HTTPException(422, str(exc)) from None
        m = browser_core.manager_for(settings)
        if m is not None:
            try:
                m.note_login_consent(host)   # 같은 턴의 browser_fill_secret 은 추가 승인 없이 허용
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, **saved}     # {host, has_username, has_password} — 값 없음

    @app.get("/api/browser/login/status")
    async def browser_login_status(site: str = ""):
        try:
            host = browser_login.normalize_host(site)
        except browser_login.LoginError as exc:
            raise HTTPException(422, str(exc)) from None
        creds = browser_login.get_login(settings.data_dir, host) or {}
        return {"site": host, "saved": browser_login.has_login(settings.data_dir, host),
                "has_username": bool(creds.get("username")), "has_password": bool(creds.get("password"))}

    @app.post("/api/browser/remember")
    async def browser_remember(payload: dict):
        host = _resolve_host(payload)
        remember = bool((payload or {}).get("remember", True))
        hosts = browser_session.remember_host(settings.data_dir, host, remember=remember)
        if remember:
            skipped = [h for h in browser_session.skipped_hosts(settings.data_dir) if h != host]
            browser_session.set_list_setting(settings.data_dir, browser_session.SKIPPED_SETTING, skipped)
            m = browser_core.manager_for(settings)
            if m is not None:
                try:
                    m.snapshot_session()   # 지금 로그인 세션을 바로 금고에 백업
                except Exception:  # noqa: BLE001
                    pass
        return {"ok": True, "host": host, "remembered_hosts": hosts}

    @app.post("/api/browser/forget")
    async def browser_forget(payload: dict):
        host = _resolve_host(payload)
        deleted = browser_login.delete_login(settings.data_dir, host)
        hosts = browser_session.remember_host(settings.data_dir, host, remember=False)
        remaining = browser_session.prune_host(settings.data_dir, host)
        browser_session.skip_host(settings.data_dir, host)
        return {"ok": True, "host": host, "login_deleted": deleted,
                "remembered_hosts": hosts, "remaining_cookies": remaining}

    @app.post("/api/browser/reset")
    async def browser_reset():
        m = browser_core.manager_for(settings)
        if m is None:
            raise HTTPException(500, "브라우저 관리자를 만들 수 없어요.")
        result = m.reset_profile()
        cleared = 0
        try:
            cleared = browser_login.clear_all(settings.data_dir)
        except Exception:  # noqa: BLE001
            cleared = 0
        try:
            browser_session.set_remembered_hosts(settings.data_dir, [])
            browser_session.set_list_setting(settings.data_dir, browser_session.SKIPPED_SETTING, [])
        except Exception:  # noqa: BLE001
            pass
        return {"ok": bool(result.get("removed")), **result, "logins_cleared": cleared}
