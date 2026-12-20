"""Windows 기본 토스트 알림(아이콘 없이 텍스트만) — 외부 패키지 없이 PowerShell WinRT 사용.

- `show(kind, title, body)`: Windows 10/11 토스트 알림을 띄운다. 별도 앱 아이콘/assets 불필요.
- 알림을 클릭하면 `broccoli://focus` 프로토콜이 등록되어 `Broccoli.exe --focus`(개발 모드 python)를
  실행하고, 그 프로세스가 기존 '브로, 콜리' 창을 맨 앞으로 올린 뒤 종료한다.
- 모든 실패는 조용히 무시(알림 때문에 앱이 멈추지 않아야 한다). 테스트에서는 `subprocess.Popen` 을 모킹한다.
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from xml.sax.saxutils import escape as _xml_escape

APP_ID = "Broccoli.Desktop"
APP_TITLE = "브로, 콜리"
PROTOCOL = "broccoli"

# v0.5.3: 상황별 알림 — 일률적인 제목 대신 상황에 맞는 제목 한 줄 + 한 줄 요약 본문(아이콘 없이 텍스트만).
TITLES = {
    "done": "작업 완료",
    "cron": "예약 작업 완료",
    "cron_failed": "예약 작업 확인 필요",
    "cron_canceled": "예약 작업 중단",
    "approval": "승인이 필요해요!",
    "input": "정보를 입력해 주세요!",
    "error": "작업에 문제가 생겼어요",
    "canceled": "작업이 중단됐어요",
}
DEFAULT_BODIES = {
    "done": "작업이 끝났어요.",
    "cron": "예약 작업이 끝났어요.",
    "cron_failed": "예약 작업이 실패했어요. 예약 화면에서 확인해 주세요.",
    "cron_canceled": "예약 작업이 중단됐어요. 예약 화면에서 확인해 주세요.",
    "approval": "승인 카드가 열려 있어요. 브로콜리 창에서 확인해 주세요.",
    "input": "입력 카드가 열려 있어요. 브로콜리 창에서 확인해 주세요.",
    "error": "실패한 작업을 확인해 주세요.",
    "canceled": "중단된 작업을 확인해 주세요.",
}
MAX_BODY_CHARS = 160


def _one_line(text, limit: int = MAX_BODY_CHARS) -> str:
    """알림 본문용 한 줄 정리 — 줄바꿈·연속 공백을 하나로 접고 limit 자를 넘기면 잘라 '…' 를 붙인다."""
    t = " ".join(str(text or "").split())
    if limit <= 1 or len(t) <= limit:
        return t
    return t[: limit - 1].rstrip() + "…"


def compose(kind: str, detail: str | None = None, *, title: str | None = None, name: str | None = None) -> tuple[str, str]:
    """알림 kind 에 맞는 (제목, 본문) 을 만든다.

    - detail: 상황별 한 줄 요약(작업 요약·승인 요약·질문·오류 사유·예약 결과 등). 없으면 kind 기본 문구.
    - name  : 예약 이름(예약 알림 전용) — "'아침 요약' 예약 작업이 끝났어요." 처럼 이름을 앞에 붙인다.
    - title : 명시하면 그 제목을 쓰되, 비우면 TITLES[kind].
    """
    key = str(kind or "done")
    if key not in TITLES:
        key = "done"
    t = _one_line(title, 60) if str(title or "").strip() else TITLES[key]
    d = _one_line(detail, MAX_BODY_CHARS)
    n = _one_line(name, 40)
    if key == "cron":
        body = (f"‘{n}’ 예약 작업이 끝났어요." if n else DEFAULT_BODIES["cron"]) + (f" — {d}" if d else "")
    elif key == "cron_failed":
        body = (f"‘{n}’ 예약 작업이 실패했어요." if n else DEFAULT_BODIES["cron_failed"]) + (f" — {d}" if d else "")
    elif key == "cron_canceled":
        body = (f"‘{n}’ 예약 작업이 중단됐어요." if n else DEFAULT_BODIES["cron_canceled"]) + (f" — {d}" if d else "")
    elif key == "approval":
        body = f"승인 요청: {d}" if d else DEFAULT_BODIES["approval"]
    elif key == "input":
        body = d or DEFAULT_BODIES["input"]
    else:
        body = d or DEFAULT_BODIES[key]
    return t, _one_line(body, MAX_BODY_CHARS)


def build_launch_url(nav: dict | None = None) -> str:
    """토스트 클릭 시 실행할 프로토콜 URL. nav 가 있으면 대화/예약 화면으로 바로 이동한다."""
    base = f"{PROTOCOL}://focus"
    if not isinstance(nav, dict):
        return base
    params: dict[str, str] = {}
    for key, out_key in (("view", "view"), ("session_id", "session"), ("run_id", "run"),
                         ("job_id", "job"), ("approval_id", "approval"), ("kind", "kind")):
        val = str(nav.get(key) or "").strip()
        if val:
            params[out_key] = val[:200]
    if params.get("view") not in ("chat", "cron"):
        params["view"] = "cron" if params.get("job") else "chat"
    return base + "?" + urllib.parse.urlencode(params)


def parse_focus_uri(uri: str | None) -> dict:
    """broccoli://focus?view=...&session=... → {view, session_id, run_id, job_id, approval_id, kind}."""
    text = str(uri or "").strip().strip('"')
    if not text:
        return {}
    try:
        parsed = urllib.parse.urlparse(text)
        if parsed.scheme.lower() != PROTOCOL or parsed.netloc.lower() not in ("focus", ""):
            return {}
        q = urllib.parse.parse_qs(parsed.query or "", keep_blank_values=False)
    except Exception:  # noqa: BLE001
        return {}
    def _one(name: str) -> str:
        return str((q.get(name) or [""])[0] or "").strip()[:200]
    nav = {"view": _one("view"), "session_id": _one("session"), "run_id": _one("run"),
           "job_id": _one("job"), "approval_id": _one("approval"), "kind": _one("kind")}
    nav = {k: v for k, v in nav.items() if v}
    if nav.get("view") not in ("chat", "cron"):
        if nav.get("job"):
            nav["view"] = "cron"
        elif nav.get("session_id") or nav.get("run_id"):
            nav["view"] = "chat"
        else:
            nav.pop("view", None)
    return nav


def _is_windows() -> bool:
    return os.name == "nt"


def build_toast_xml(title: str, body: str, *, app_id: str = APP_ID, launch: str = "broccoli://focus") -> str:
    """토스트 XML(ToastGeneric) — 아이콘 없이 제목·본문 텍스트만, 알림음은 앱 벨이 담당하므로 무음."""
    t = _xml_escape(str(title or APP_TITLE))
    b = _xml_escape(str(body or ""))
    return (
        '<toast launch="' + _xml_escape(launch, {'"': "&quot;"}) + '" activationType="protocol">'
        '<visual><binding template="ToastGeneric">'
        f"<text>{t}</text><text>{b}</text>"
        "</binding></visual>"
        '<audio silent="true"/>'
        "</toast>"
    )


def _focus_command() -> str:
    """프로토콜 클릭 시 실행할 명령(기존 창 포커스)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --focus "%1"'
    # 개발 모드: 현재 소스 패키지를 실행하는 파이썬
    exe = sys.executable
    return f'"{exe}" -m broccoli --focus "%1"'


def register_protocol() -> bool:
    """HKCU 에 AppUserModelId(표시 이름)와 broccoli:// 프로토콜을 등록한다(관리자 불필요)."""
    if not _is_windows():
        return False
    try:
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APP_ID}") as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_TITLE)
            # 아이콘 지정 없음(아이콘 없는 텍스트 알림)
        base = rf"Software\Classes\{PROTOCOL}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f"URL:{APP_TITLE} 포커스")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, _focus_command())
        return True
    except Exception:  # noqa: BLE001 — 레지스트리 실패해도 알림 표시는 시도한다
        return False


def _ps_script(xml: str, app_id: str) -> str:
    # XML·앱 ID 는 작은따옴표 리터럴로 넘긴다(작은따옴표는 두 번으로 이스케이프)
    x = xml.replace("'", "''")
    a = str(app_id).replace("'", "''")
    return (
        "$ErrorActionPreference = 'Stop';"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
        "[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] > $null;"
        f"$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; $xml.LoadXml('{x}');"
        f"$toast = New-Object Windows.UI.Notifications.ToastNotification $xml;"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{a}').Show($toast);"
    )


def _run_powershell(script: str, timeout: float = 12.0) -> int:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-EncodedCommand", encoded],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    try:
        return proc.wait(timeout=timeout)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass
        return -1


def show(kind: str, title: str = APP_TITLE, body: str | None = None, *, app_id: str = APP_ID,
         launch: str = "broccoli://focus") -> bool:
    """토스트 알림을 비동기로 띄운다. 반환값은 '요청을 걸었는지'(실제 표시 성공 여부는 OS 몫)."""
    if not _is_windows():
        return False
    body_text = str(body if body is not None else DEFAULT_BODIES.get(kind, "브로콜리 알림")).strip()
    xml = build_toast_xml(title or APP_TITLE, body_text, app_id=app_id, launch=launch)
    script = _ps_script(xml, app_id)

    def _worker() -> None:
        try:
            _run_powershell(script)
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_worker, name="broccoli-toast", daemon=True).start()
    return True


def notify(kind: str, title: str | None = None, body: str | None = None, nav: dict | None = None, *,
           detail: str | None = None, name: str | None = None) -> dict:
    """pywebview JS 브리지·runner 용 — dict 반환(JSON 직렬화 가능).

    kind 에 맞는 제목·본문을 compose 로 만들고, nav 로 토스트 클릭 시 이동할 화면(대화방)을 정한다.
    title/body 를 직접 주면 그 값을 우선한다(예전 호출 호환). detail 은 body 가 없을 때의 한 줄 요약."""
    kind = str(kind or "done")
    d = detail if detail is not None else (body or "")
    t, b = compose(kind, d, title=(title if str(title or "").strip() and title != APP_TITLE else None), name=name)
    launch = build_launch_url(nav if isinstance(nav, dict) else None)
    ok = show(kind, t, b, launch=launch)
    return {"ok": bool(ok), "kind": kind, "title": t, "body": b, "launch": launch}


# ── 클릭 시 기존 창 앞으로 ───────────────────────────────────
def focus_existing_window(title: str = APP_TITLE) -> bool:
    """'브로, 콜리' 제목의 보이는 창을 찾아 맨 앞으로 올린다. (토스트 클릭 → --focus 프로세스)"""
    if not _is_windows():
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                n = user32.GetWindowTextLengthW(hwnd)
                if n <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value == title:
                    found.append(int(hwnd))
            except Exception:  # noqa: BLE001
                pass
            return True

        user32.EnumWindows(_enum, 0)
        if not found:
            return False
        hwnd = found[0]
        try:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        except Exception:  # noqa: BLE001
            pass
        try:
            user32.SetForegroundWindow(hwnd)
        except Exception:  # noqa: BLE001
            pass
        try:
            # 포커스 가로채기 제한 우회(Windows 정책)
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception:  # noqa: BLE001
        return False


def write_pending_nav(nav: dict, data_dir) -> bool:
    """--focus 프로세스가 실행 중인 앱에 '이 화면으로 이동' 요청을 파일로 남긴다."""
    if not nav:
        return False
    try:
        from pathlib import Path as _Path
        d = _Path(data_dir)
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / "pending_nav.json.tmp"
        target = d / "pending_nav.json"
        import json as _json
        payload = {k: v for k, v in nav.items() if k in ("view", "session_id", "run_id", "job_id", "approval_id", "kind")}
        payload["ts"] = time.time()
        tmp.write_text(_json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(target)
        return True
    except Exception:  # noqa: BLE001
        return False


def focus_from_uri(uri: str | None, data_dir=None) -> bool:
    """토스트 클릭(--focus URI) 처리: 이동 요청을 남기고 기존 창을 앞으로 올린다."""
    nav = parse_focus_uri(uri)
    if nav and data_dir is not None:
        write_pending_nav(nav, data_dir)
    return focus_existing_window()


__all__ = ["APP_ID", "APP_TITLE", "TITLES", "DEFAULT_BODIES", "MAX_BODY_CHARS", "compose", "build_toast_xml",
           "build_launch_url", "parse_focus_uri", "write_pending_nav", "focus_from_uri", "register_protocol",
           "show", "notify", "focus_existing_window"]
