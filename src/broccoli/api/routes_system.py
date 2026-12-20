"""시스템 편의 API — 결과 파일 열기·폴더 열기, 알림 클릭 이동(pending nav)."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException

from ..config import Settings
from ..core import presence
from ..db import repo
from ..db.connection import connect

NAV_TTL_S = 90.0

# v0.5.7 보안: os.startfile 은 확장자에 따라 '열기'가 아니라 '실행'을 한다 — 실행·스크립트·바로가기는 열지 않는다.
BLOCKED_OPEN_EXTS = frozenset({
    ".exe", ".com", ".scr", ".pif", ".msi", ".msp", ".cpl", ".dll", ".sys", ".drv",
    ".bat", ".cmd", ".ps1", ".psm1", ".psd1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".ws",
    ".hta", ".lnk", ".url", ".reg", ".inf", ".py", ".pyw", ".pyc", ".jar", ".msc",
})


def _nav_file(settings: Settings) -> Path:
    return Path(settings.data_dir) / "pending_nav.json"


def _allowed_roots(settings: Settings) -> list[Path]:
    conn = connect(settings.db_path)
    try:
        raw = repo.get_setting(conn, "allowed_folders", []) or []
    finally:
        conn.close()
    roots: list[Path] = []
    for item in raw:
        try:
            roots.append(Path(os.path.expandvars(str(item))).expanduser().resolve())
        except OSError:
            continue
    if not roots:
        try:
            roots.append(Path.home().resolve())
        except OSError:
            pass
    return roots


def register(app: FastAPI, settings: Settings) -> None:
    @app.post("/api/system/open")
    async def open_path(payload: dict | None = None):
        data = payload or {}
        raw = str(data.get("path") or "").strip()
        reveal = bool(data.get("reveal"))
        if not raw:
            raise HTTPException(422, "열 경로가 비어 있어요.")
        try:
            path = Path(os.path.expandvars(raw)).expanduser().resolve()
        except OSError as exc:
            raise HTTPException(422, f"경로를 확인할 수 없어요: {exc}") from None
        roots = _allowed_roots(settings)
        if not any(path == r or r in path.parents for r in roots):
            raise HTTPException(403, "허용 폴더 밖의 경로는 열 수 없어요.")
        if not path.exists():
            raise HTTPException(404, "파일이나 폴더를 찾을 수 없어요. 삭제되었을 수 있어요.")
        if path.is_file() and path.suffix.lower() in BLOCKED_OPEN_EXTS:
            raise HTTPException(403, "실행 파일·스크립트·바로가기는 여기서 열 수 없어요. 탐색기에서 직접 열어 주세요.")
        target = path if reveal else path
        if reveal and path.is_file():
            target = path.parent
        try:
            if os.name == "nt":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                opener = "open" if os.uname().sysname == "Darwin" else "xdg-open"  # type: ignore[attr-defined]
                subprocess.Popen([opener, str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise HTTPException(422, f"열지 못했어요: {exc}") from None
        return {"ok": True, "path": str(path), "opened": str(target), "reveal": reveal}

    @app.post("/api/system/presence")
    async def set_presence(payload: dict | None = None):
        """v0.5.3: 창 포커스·현재 화면·대화방 보고 — 프론트가 포커스/화면/대화방 전환과 10초 하트비트로 보낸다.
        백그라운드 알림이 '이미 보고 있는 대화방'이면 윈도우 토스트를 건너뛰는 데 쓴다(메모리, 프로세스 로컬)."""
        data = payload or {}
        st = presence.update(
            focused=bool(data.get("focused")),
            view=str(data.get("view") or ""),
            session_id=str(data.get("session_id") or ""),
        )
        return {"ok": True, "focused": st["focused"], "view": st["view"], "session_id": st["session_id"]}

    @app.get("/api/system/pending-nav")
    async def pending_nav():
        """토스트 클릭(--focus) 프로세스가 남긴 이동 요청을 한 번만 돌려준다."""
        nav_path = _nav_file(settings)
        try:
            if not nav_path.exists():
                return {"nav": None}
            raw = json.loads(nav_path.read_text(encoding="utf-8") or "{}")
            nav_path.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001 — 깨진 파일은 무시하고 지운다
            try:
                nav_path.unlink(missing_ok=True)
            except OSError:
                pass
            return {"nav": None}
        ts = float(raw.get("ts") or 0)
        if ts and time.time() - ts > NAV_TTL_S:
            return {"nav": None}
        raw.pop("ts", None)
        return {"nav": raw}
