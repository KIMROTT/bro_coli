"""업데이트 확인 + 인앱 원클릭 자동 업데이트 API (M3-7 · v0.5.3) — GitHub Releases 최신 릴리스와 앱 버전 비교.

- `GET  /api/updates`          캐시된 확인 결과(네트워크 호출 없음). `can_self_update` 면 설정 화면에 [지금 업데이트] 표시.
- `POST /api/updates/check`    지금 확인(강제).
- `POST /api/updates/download` [지금 업데이트] 1단계 — 설치 파일을 %TEMP%\\broccoli-update 로 내려받고 SHA-256 검증.
- `POST /api/updates/install`  [지금 업데이트] 2단계 — 검증된 설치 파일로 도우미 스크립트(무음 설치·삭제·재실행) 실행 후 앱 종료.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from ..config import Settings
from ..core import updates
from ..db.connection import connect


def register(app: FastAPI, settings: Settings) -> None:
    @app.get("/api/updates")
    async def get_updates():
        """캐시된 확인 결과(없으면 안내만 — 네트워크는 부르지 않는다)."""
        conn = connect(settings.db_path)
        try:
            return updates.status(conn)
        finally:
            conn.close()

    @app.post("/api/updates/check")
    async def check_updates():
        """지금 확인(강제). 저장소가 비어 있으면 네트워크 호출 없이 안내만 돌려준다."""
        conn = connect(settings.db_path)
        try:
            return updates.check(conn, force=True)
        finally:
            conn.close()

    def _unavailable_reason(st: dict) -> str:
        if not updates.is_installed_app():
            return "자동 업데이트는 설치된 앱(EXE)에서만 동작해요. 릴리스 페이지에서 설치 파일을 내려받아 주세요."
        return ("이 릴리스에서 설치 파일이나 SHA-256 해시를 찾지 못해 자동 업데이트를 할 수 없어요. "
                "릴리스 페이지에서 직접 내려받아 주세요.")

    @app.post("/api/updates/download")
    async def download_update():
        """[지금 업데이트] 1단계 — 최신 설치 파일을 %TEMP% 로 내려받고 SHA-256 을 검증한다(실패 시 파일 삭제)."""
        conn = connect(settings.db_path)
        try:
            st = updates.check(conn, force=False)
        finally:
            conn.close()
        if not st.get("has_update"):
            raise HTTPException(409, "이미 최신 버전이에요.")
        if not st.get("can_self_update"):
            raise HTTPException(409, _unavailable_reason(st))
        try:
            return updates.download_installer(st)
        except updates.UpdateError as exc:
            raise HTTPException(502, str(exc)) from None

    @app.post("/api/updates/install")
    async def install_update():
        """[지금 업데이트] 2단계 — 내려받아 SHA-256 검증을 마친 설치 파일로 도우미 스크립트를 실행하고 앱을 종료한다."""
        conn = connect(settings.db_path)
        try:
            st = updates.check(conn, force=False)
        finally:
            conn.close()
        if not st.get("has_update"):
            raise HTTPException(409, "이미 최신 버전이에요.")
        if not st.get("can_self_update"):
            raise HTTPException(409, _unavailable_reason(st))
        verified = updates.verified_installer(st)
        if verified is None:
            raise HTTPException(409, "먼저 업데이트 파일을 내려받아 주세요.")
        try:
            return updates.install_downloaded(verified)
        except updates.UpdateError as exc:
            raise HTTPException(409, str(exc)) from None
