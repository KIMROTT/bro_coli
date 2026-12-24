"""브로콜리 진입점: 설정 → 데이터 폴더·DB 준비 → 로컬 서버 시작 → 화면 주소 출력.

- 소스 실행(개발): `python -m broccoli` → 기본은 브라우저로 열기(기존과 같이).
- 배포판(PyInstaller 로 묶인 실행 파일): 기본이 앱 창(pywebview · Edge WebView2) 모드.
- `--window` 로 강제 창 모드, `--no-window` 로 창 모드 끄기, `--restore <zip>` 로 백업 복원.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from .api.app import create_app
from .config import APP_NAME, Settings, default_data_dir, env_flag, env_get, env_port, new_token, pick_port
from .db.migrate import init_db


class _TokenQueryFilter(logging.Filter):
    """uvicorn 액세스 로그의 쿼리스트링 ?token=... 값을 [REDACTED] 로 가린다."""
    _rx = re.compile(r"([?&]token=)[^&\s\"']+")

    def _clean(self, value):
        if isinstance(value, str):
            return self._rx.sub(r"\1[REDACTED]", value)
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._clean(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(self._clean(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: self._clean(v) for k, v in record.args.items()}
        return True


def _install_access_log_filter() -> None:
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _TokenQueryFilter) for f in logger.filters):
        logger.addFilter(_TokenQueryFilter())


__all__ = ["build_settings", "main"]
WINDOW_TITLE = "브로, 콜리"


def _say(text: str = "") -> None:
    """콘솔에 출력 — 창 모드(콘솔 없는 exe)에서는 stdout 이 None 이라 조용히 넘어간다."""
    try:
        if sys.stdout is not None:
            print(text, flush=True)
    except Exception:  # noqa: BLE001
        pass


def _is_frozen() -> bool:
    """PyInstaller 등으로 묶인 실행 파일인지."""
    return bool(getattr(sys, "frozen", False))


def _serve_in_thread(app, host: str, port: int) -> uvicorn.Server:
    """로컬 서버를 백그라운드 스레드에서 띄우고, 시작될 때까지 잠깐 기다린다(창 모드용)."""
    # 창 모드(콘솔 없는 exe)에서는 stderr 가 None 일 수 있어 로깅 설정을 건너뛴다
    debug = bool(env_get("BROCCOLI_WINDOW_DEBUG").strip())
    _install_access_log_filter()
    config = uvicorn.Config(app, host=host, port=port, log_level="info" if debug else "warning", log_config=None)
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True, name="broccoli-server").start()
    deadline = time.time() + 10.0
    while time.time() < deadline and not server.started:
        time.sleep(0.05)
    return server


def _colorref_from_hex(value: str) -> int | None:
    """'#RRGGBB' / '#RGB' → Windows COLORREF(0x00BBGGRR). 잘못된 값은 None."""
    s = str(value or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return None
    try:
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return None
    return (b << 16) | (g << 8) | r


def apply_dwm_theme(hwnd: int, effective: str, bg_hex: str) -> bool:
    """DWM 타이틀바·테두리 색을 앱 배경과 맞추고 캡션 글자색을 배경과 같게 해 숨긴다(아이콘 없이 창 버튼만)."""
    if os.name != "nt":
        return False
    colorref = _colorref_from_hex(bg_hex)
    if not hwnd or colorref is None:
        return False
    try:
        import ctypes

        dwmapi = ctypes.windll.dwmapi
        dark = 1 if str(effective).lower() == "dark" else 0
        size = ctypes.sizeof(ctypes.c_int)
        ok = False
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (구 Windows 10 은 19)
        for attr in (20, 19):
            try:
                hr = dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), ctypes.c_uint(attr),
                                                  ctypes.byref(ctypes.c_int(dark)), size)
                if hr == 0:
                    ok = True
                    break
            except Exception:  # noqa: BLE001
                pass
        # DWMWA_BORDER_COLOR = 34, DWMWA_CAPTION_COLOR = 35, DWMWA_TEXT_COLOR = 36
        for attr in (34, 35, 36):
            try:
                dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), ctypes.c_uint(attr),
                                             ctypes.byref(ctypes.c_uint(colorref)), ctypes.sizeof(ctypes.c_uint))
                ok = True
            except Exception:  # noqa: BLE001
                pass
        return ok
    except Exception:  # noqa: BLE001
        return False


def _find_window_hwnd(title: str = WINDOW_TITLE) -> int:
    if os.name != "nt":
        return 0
    try:
        import ctypes
        hwnd = ctypes.windll.user32.FindWindowW(None, title)
        return int(hwnd or 0)
    except Exception:  # noqa: BLE001
        return 0


_ICON_HANDLES: list = []


def _app_icon_ico_path() -> str:
    """브랜드 v1.1 앱 아이콘(.ico) 경로 — 동결 배포본과 소스 실행 모두에서 찾는다."""
    try:
        candidates: list[Path] = []
        if getattr(sys, "frozen", False):
            exe_dir = Path(sys.executable).resolve().parent
            candidates += [exe_dir / "_internal" / "assets" / "broccoli.ico", exe_dir / "assets" / "broccoli.ico"]
            meipass = getattr(sys, "_MEIPASS", "")
            if meipass:
                candidates.append(Path(meipass) / "assets" / "broccoli.ico")
        candidates.append(Path(__file__).resolve().parents[2] / "assets" / "broccoli.ico")
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    except Exception:  # noqa: BLE001
        pass
    return ""


def _apply_native_icon(native) -> None:
    """WinForms(창·작업표시줄) 아이콘을 새 브랜드 .ico 로 설정한다(UI 스레드에서 호출)."""
    try:
        ico = _app_icon_ico_path()
        if not ico:
            return
        from System.Drawing import Icon

        native.Icon = Icon(ico)
        native.ShowIcon = True
    except Exception:  # noqa: BLE001
        pass


def _set_window_icon(hwnd: int) -> None:
    """Win32 폴백: WM_SETICON 으로 캡션·작업표시줄 아이콘을 새 브랜드 .ico 로 바꾼다."""
    if os.name != "nt" or not hwnd:
        return
    try:
        import ctypes
        from ctypes import wintypes

        ico = _app_icon_ico_path()
        if not ico:
            return
        user32 = ctypes.windll.user32
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                      ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.SendMessageW.restype = wintypes.LRESULT
        WM_SETICON = 0x0080
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        for size, kind in ((32, 0), (16, 0), (32, 1), (48, 1), (256, 1)):
            try:
                hicon = user32.LoadImageW(None, ico, IMAGE_ICON, size, size, LR_LOADFROMFILE)
                if hicon:
                    user32.SendMessageW(hwnd, WM_SETICON, kind, hicon)
                    _ICON_HANDLES.append(hicon)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


_OVERLAY_REFS: list = []


def _web_font_path(filename: str) -> str | None:
    try:
        from pathlib import Path as _P
        cand = _P(__file__).resolve().parent / "web" / "fonts" / filename
        return str(cand) if cand.is_file() else None
    except Exception:  # noqa: BLE001
        return None


def _drop_inherited_compat_layer() -> None:
    """v0.5.4: 부모가 물려준 __COMPAT_LAYER(예: DetectorsAppHealth)는 자식에게도 전파돼 Edge/Chrome 이
    exit 0 으로 바로 끝나 버린다(실측). 우리 프로세스 환경에서 그 토큰을 빼 자식들이 물려받지 않게 한다."""
    try:
        raw = os.environ.get("__COMPAT_LAYER", "")
        if not raw:
            return
        tokens = [t for t in raw.split() if t.lower() != "detectorsapphealth"]
        if tokens:
            os.environ["__COMPAT_LAYER"] = " ".join(tokens)
        else:
            os.environ.pop("__COMPAT_LAYER", None)
    except Exception:  # noqa: BLE001
        pass


def _invoke_ui(native, fn) -> None:
    """WinForms UI 스레드에 비동기로 실행 예약(BeginInvoke) — 호출 스레드가 UI를 기다리며 교착되지 않는다."""
    action = None
    try:
        from System import Action
        action = Action(fn)
        native.BeginInvoke(action)
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        if action is not None and getattr(native, "InvokeRequired", False):
            native.Invoke(action)
            return
    except Exception:  # noqa: BLE001
        pass
    try:
        if not getattr(native, "InvokeRequired", False):
            fn()
    except Exception:  # noqa: BLE001
        pass


def _remove_native_splash(window) -> None:
    """별도 네이티브 스플래시 창(Form)을 닫는다 — 메인 폼/WebView2 컨트롤 트리와 분리되어 안전."""
    try:
        native = getattr(window, "native", None)
        if native is None:
            return

        def remove() -> None:
            try:
                native._bc_splash_done = True
                form = getattr(native, "_bc_splash_form", None)
                timer = getattr(native, "_bc_splash_timer", None)
                if timer is not None:
                    try:
                        timer.Stop()
                        timer.Dispose()
                    except Exception:  # noqa: BLE001
                        pass
                if form is not None:
                    try:
                        form.Close()
                        form.Dispose()
                    except Exception:  # noqa: BLE001
                        pass
                native._bc_splash_form = None
                native._bc_splash_timer = None
                native._bc_splash_label = None
            except Exception:  # noqa: BLE001
                pass

        _invoke_ui(native, remove)
    except Exception:  # noqa: BLE001
        pass


def _install_native_splash(window, effective: str, bg_hex: str) -> None:
    """WebView2 첫 페인트 전에도 보이는 네이티브 스플래시 '별도 폼'(타이핑↔언타이핑).

    메인 BrowserForm 의 Controls 에 패널을 얹으면 WebView2(별도 HWND) 초기화·접근성 트리와
    충돌해 '응답 없음'이 생기므로, 소유(Owner) 관계의 프레임리스 Form 을 메인 창 위에 덮는다.
    """
    try:
        native = getattr(window, "native", None)
        if native is None:
            return

        def build() -> None:
            try:
                if getattr(native, "_bc_splash_done", False):
                    return
                if getattr(native, "_bc_splash_form", None) is not None:
                    return
                import clr  # noqa: F401
                import System.Windows.Forms as WinForms
                from System.Drawing import ColorTranslator, ContentAlignment, Font, FontStyle, Rectangle

                form = WinForms.Form()
                form.FormBorderStyle = getattr(WinForms.FormBorderStyle, "None")
                form.ShowInTaskbar = False
                form.StartPosition = WinForms.FormStartPosition.Manual
                form.BackColor = ColorTranslator.FromHtml(bg_hex)
                try:
                    bounds = native.Bounds
                    form.Bounds = Rectangle(bounds.X, bounds.Y, bounds.Width, bounds.Height)
                except Exception:  # noqa: BLE001
                    form.Width, form.Height = 1280, 860
                # form.Owner 는 설정하지 않는다(소유 폼이 WebView2 초기화와 얽혀 멈출 수 있음)
                label = WinForms.Label()
                label.Dock = WinForms.DockStyle.Fill
                label.TextAlign = ContentAlignment.MiddleCenter
                label.BackColor = ColorTranslator.FromHtml(bg_hex)
                label.ForeColor = ColorTranslator.FromHtml("#ffffff" if effective == "dark" else "#111111")
                used_font = None
                try:
                    fp = _web_font_path("NemoBandeut-Regular.ttf")
                    if fp:
                        from System.Drawing.Text import PrivateFontCollection
                        pfc = PrivateFontCollection()
                        pfc.AddFontFile(fp)
                        if pfc.Families.Length > 0:
                            used_font = Font(pfc.Families[0], 34, FontStyle.Bold)
                            form.Tag = pfc
                            label.Tag = pfc
                except Exception:  # noqa: BLE001
                    used_font = None
                if used_font is None:
                    used_font = Font("Malgun Gothic", 30, FontStyle.Bold)
                label.Font = used_font
                form.Controls.Add(label)

                text = "브로, 콜리"
                st = {"i": 0, "phase": "type", "pause": 0}

                timer = WinForms.Timer()
                timer.Interval = 110

                def paint() -> None:
                    try:
                        cur = text[:max(0, st["i"])]
                        label.Text = cur + ("" if st["pause"] > 0 else "▏")
                    except Exception:  # noqa: BLE001
                        pass

                def tick(_sender, _args) -> None:
                    try:
                        if st["pause"] > 0:
                            st["pause"] -= 1
                            if st["pause"] == 0:
                                if st["phase"] == "type":
                                    st["phase"] = "untype"
                                    st["i"] = len(text)
                                else:
                                    st["phase"] = "type"
                                    st["i"] = 0
                        elif st["phase"] == "type":
                            st["i"] += 1
                            if st["i"] >= len(text):
                                st["i"] = len(text)
                                st["pause"] = 7
                        else:
                            st["i"] -= 1
                            if st["i"] <= 0:
                                st["i"] = 0
                                st["pause"] = 5
                        paint()
                    except Exception:  # noqa: BLE001
                        pass

                timer.Tick += tick
                timer.Start()
                paint()
                form.Show()
                form.BringToFront()
                native._bc_splash_form = form
                native._bc_splash_timer = timer
                native._bc_splash_label = label
                _OVERLAY_REFS.append((form, label, timer, used_font))
                threading.Timer(20.0, lambda: _remove_native_splash(window)).start()
            except Exception:  # noqa: BLE001
                pass

        _invoke_ui(native, build)
    except Exception:  # noqa: BLE001
        pass


def _hwnd_of_window(window) -> int:
    """창 핸들은 백그라운드 스레드에서 WinForms 속성(Handle)을 건드리지 않고 Win32 로 찾는다.

    (WinForms 속성을 UI 스레드 밖에서 읽거나 쓰면 WebView2/JS 브리지 호출과 엮여 창이 '응답 없음'이 된다.)
    """
    return _find_window_hwnd(WINDOW_TITLE)


def _initial_effective_theme(settings) -> str:
    """저장된 테마 설정 + Windows 시스템 테마로 초기 유효 테마(light|dark)를 정한다."""
    theme = "system"
    try:
        from .db.connection import connect as _connect
        from .db import repo as _repo
        conn = _connect(settings.db_path)
        try:
            theme = str(_repo.get_setting(conn, "theme", "system") or "system").strip().lower()
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        theme = "system"
    if theme in ("light", "dark"):
        return theme
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return "light" if int(val) else "dark"
    except Exception:  # noqa: BLE001
        return "light"


# ── v0.5.0 Gemini 1분 시작 마법사 — 브리지 도우미 ────────────────
# v0.5.8: 표준 키(AIza + 35자) + 신형 인증 키(AQ. + 42~120자). 목록에 줄여 보인 문자열은 걸러진다.
_GEMINI_KEY_RE = re.compile(r"^(?:AIza[0-9A-Za-z_\-]{35}|AQ\.[0-9A-Za-z_\-]{42,120})$")
_URL_OPEN_ALLOWLIST = ("https://aistudio.google.com/",)
_CLIPBOARD_TTL_S = 10.0


def _url_allowed_for_open(url: str) -> bool:
    u = str(url or "").strip()
    if not u or any(ch in u for ch in " \t\r\n"):
        return False
    return any(u.startswith(prefix) for prefix in _URL_OPEN_ALLOWLIST)


def extract_gemini_key(text: str) -> str:
    """클립보드 문자열이 AIza... 또는 AQ.... 키 하나로만 이뤄졌을 때 그 키를 돌려준다(아니면 빈 문자열)."""
    t = str(text or "").strip()
    return t if _GEMINI_KEY_RE.match(t) else ""


def _looks_truncated_gemini_key(text: str) -> bool:
    """AI Studio 목록에 줄여 보인 키(…)나 길이가 모자란 AIza/AQ. 문자열인지(v0.5.8)."""
    t = str(text or "").strip()
    if not t or _GEMINI_KEY_RE.match(t):
        return False
    if t.startswith("AQ.") or t.startswith("AIza"):
        return True
    return ("…" in t or "..." in t) and ("AQ." in t or "AIza" in t)


def _read_windows_clipboard() -> str:
    """Windows 클립보드의 유니코드 텍스트를 읽는다. 실패하면 빈 문자열. 읽은 내용은 저장·로깅하지 않는다."""
    if os.name != "nt":
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.GetClipboardData.restype = ctypes.c_void_p
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        if not user32.OpenClipboard(None):
            return ""
        try:
            handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return ""
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()
    except Exception:  # noqa: BLE001
        return ""


def _dialog_dispatch(window, fn, timeout: float = 900.0):
    """v0.5.4: WinForms 파일·폴더 대화상자를 UI 스레드에서 띄운다(js_api 핸들러는 HTTP 스레드에서 돈다).

    반환: (실행됨, 결과). native 가 없는 환경(테스트·브라우저 모드)에서는 호출 스레드에서 그대로 실행한다.
    """
    native = getattr(window, "native", None)
    if native is None:
        try:
            return True, fn()
        except Exception:  # noqa: BLE001
            return False, None
    try:
        if not getattr(native, "InvokeRequired", False):
            return True, fn()
    except Exception:  # noqa: BLE001
        pass
    done = threading.Event()
    box: dict = {}

    def _run() -> None:
        try:
            box["value"] = fn()
        except Exception:  # noqa: BLE001
            box["error"] = True
        finally:
            done.set()

    try:
        from System import Action

        native.BeginInvoke(Action(_run))
    except Exception:  # noqa: BLE001
        return False, None
    if not done.wait(timeout):
        return False, None
    if box.get("error"):
        return False, None
    return True, box.get("value")


def _first_dialog_path(result) -> str:
    """create_file_dialog 반환값(경로 튜플 또는 문자열 또는 None)에서 첫 경로만 꺼낸다."""
    if not result:
        return ""
    if isinstance(result, str):
        return result
    try:
        for item in result:
            if item:
                return str(item)
    except TypeError:
        return ""
    return ""


def _safe_dialog_filename(filename: str, fallback: str = "대화.md") -> str:
    """저장 대화상자 기본 파일 이름 — 경로 구분자·제어문자를 지우고 .md 확장자를 붙인다."""
    raw = os.path.basename(str(filename or "").replace("\\", "/")).strip()
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")[:80].strip(" .")
    if not cleaned:
        cleaned = fallback
    if not cleaned.lower().endswith(".md"):
        cleaned += ".md"
    return cleaned


class _WindowApi:
    """pywebview JS 브리지 — 테마 동기화(DWM)·Windows 토스트 알림·v0.5.0 외부 열기/클립보드 감지·v0.5.4 파일/폴더 대화상자."""

    def __init__(self) -> None:
        # '_' 로 시작해야 pywebview inject_pywebview 가 js_api 속성을 재귀 탐색하지 않는다(Window 그래프 폭주 방지)
        self._window = None
        self._clip_lock = threading.Lock()
        self._clip_session = ""
        self._clip_until = 0.0

    def open_url(self, url: str = "") -> dict:
        """허용 목록의 주소만 시스템 기본 브라우저로 연다(마법사의 [Google AI Studio 열기])."""
        try:
            target = str(url or "").strip()
            if not _url_allowed_for_open(target):
                return {"ok": False}
            threading.Thread(target=webbrowser.open, args=(target,), daemon=True).start()
            return {"ok": True}
        except Exception:  # noqa: BLE001
            return {"ok": False}

    def clipboard_watch_start(self, session: str = "") -> dict:
        """마법사가 열린 동안만 클립보드 감지를 허용한다(세션은 마지막 호출 후 10초면 자동 만료)."""
        sid = str(session or "")[:64]
        if not sid:
            return {"ok": False}
        with self._clip_lock:
            self._clip_session = sid
            self._clip_until = time.monotonic() + _CLIPBOARD_TTL_S
        return {"ok": True}

    def clipboard_probe(self, session: str = "") -> dict:
        """활성 세션일 때만 클립보드에서 AIza... 또는 AQ.... 키 하나를 찾는다. 일치하지 않으면 내용을 돌려주지 않는다."""
        sid = str(session or "")[:64]
        with self._clip_lock:
            active = bool(sid) and sid == self._clip_session and time.monotonic() < self._clip_until
            if active:
                self._clip_until = time.monotonic() + _CLIPBOARD_TTL_S
        if not active:
            return {"found": False, "active": False}
        clip = _read_windows_clipboard()
        key = extract_gemini_key(clip)
        if not key:
            if _looks_truncated_gemini_key(clip):
                # v0.5.8: 목록의 줄임 표시(…)를 복사한 경우 — 원문은 돌려주지 않고 안내 표시만
                return {"found": False, "active": True, "truncated": True}
            return {"found": False, "active": True}
        return {"found": True, "active": True, "key": key}

    def clipboard_watch_stop(self, session: str = "") -> dict:
        sid = str(session or "")[:64]
        with self._clip_lock:
            if not sid or sid == self._clip_session:
                self._clip_session = ""
                self._clip_until = 0.0
        return {"ok": True}

    def set_window_theme(self, effective: str = "light", bg_hex: str = "#f2f2f7") -> dict:
        """JS 브리지 스레드에서 호출된다 — WinForms/UI 스레드 객체를 절대 만지지 않고 DWM API만 호출한다."""
        try:
            ok = apply_dwm_theme(_find_window_hwnd(WINDOW_TITLE), effective, bg_hex)
            return {"ok": bool(ok)}
        except Exception:  # noqa: BLE001
            return {"ok": False}

    def notify(self, kind: str = "done", detail: str = "", nav=None, title: str = "", name: str = "") -> dict:
        """v0.5.3: 프론트(대화 화면)가 보내는 상황별 윈도우 알림 — kind 에 맞는 제목·본문은 toast.compose 가 만든다.
        detail 은 한 줄 요약(작업 요약·승인 요약·질문·오류 사유), name 은 예약 이름."""
        try:
            from .core import toast

            return toast.notify(kind, title or None, None, nav=nav if isinstance(nav, dict) else None,
                                detail=str(detail or ""), name=str(name or ""))
        except Exception:  # noqa: BLE001
            return {"ok": False}

    def app_ready(self) -> dict:
        """프론트 부팅 완료 → 네이티브 스플래시 오버레이 제거(HTML 스플래시도 프론트가 같은 타이밍에 걷는다)."""
        try:
            if self._window is not None:
                _remove_native_splash(self._window)
            return {"ok": True}
        except Exception:  # noqa: BLE001
            return {"ok": False}

    def set_window_icon(self) -> dict:
        try:
            if self._window is not None:
                native = getattr(self._window, "native", None)
                if native is not None:
                    def _ui_icon() -> None:
                        _apply_native_icon(native)
                    _invoke_ui(native, _ui_icon)
                else:
                    _set_window_icon(_find_window_hwnd(WINDOW_TITLE))
            return {"ok": True}
        except Exception:  # noqa: BLE001
            return {"ok": False}

    def hide_caption_icon(self) -> dict:
        """이전 프론트(캐시된 app.js) 호환: 숨기지 않고 새 앱 아이콘을 적용한다."""
        return self.set_window_icon()


    def pick_folder(self, start: str = "") -> dict:
        """v0.5.4: 윈도우 폴더 선택 창(pywebview FOLDER_DIALOG) — 고른 폴더 경로를 돌려준다."""
        window = self._window
        if window is None:
            return {"ok": False, "unavailable": True}
        try:
            import webview

            fd = getattr(webview, "FileDialog", None)
            kind = fd.FOLDER if fd is not None else webview.FOLDER_DIALOG
            directory = _existing_dir(start)
            if directory:
                def _show():
                    return window.create_file_dialog(kind, directory=directory)
            else:
                def _show():
                    return window.create_file_dialog(kind)
            ran, result = _dialog_dispatch(window, _show)
            if not ran:
                return {"ok": False, "unavailable": True}
            path = _first_dialog_path(result)
            if not path:
                return {"ok": False, "cancelled": True}
            return {"ok": True, "path": path}
        except Exception:  # noqa: BLE001
            return {"ok": False, "unavailable": True}

    def save_markdown_file(self, filename: str = "", content: str = "") -> dict:
        """v0.5.4: [다른 이름으로 저장] 창(pywebview SAVE_DIALOG) → 사용자가 고른 위치에 .md 로 저장."""
        window = self._window
        if window is None:
            return {"ok": False, "unavailable": True}
        suggested = _safe_dialog_filename(filename)
        try:
            import webview

            fd = getattr(webview, "FileDialog", None)
            kind = fd.SAVE if fd is not None else webview.SAVE_DIALOG
            directory = _existing_dir(str(Path.home() / "Documents")) or _existing_dir(str(Path.home()))

            def _show():
                return window.create_file_dialog(kind, directory=directory, save_filename=suggested,
                                                 file_types=("Markdown (*.md)", "모든 파일 (*.*)"))

            ran, result = _dialog_dispatch(window, _show)
            if not ran:
                return {"ok": False, "unavailable": True}
            raw_path = _first_dialog_path(result)
            if not raw_path:
                return {"ok": False, "cancelled": True}
            target = Path(raw_path).expanduser()
            if not target.suffix:
                target = target.with_name(target.name + ".md")
            if target.parent and not target.parent.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as fh:  # 줄바꿈 변환 없이 그대로 저장
                fh.write(str(content or ""))
            return {"ok": True, "path": str(target), "name": target.name, "bytes": target.stat().st_size}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}


def _existing_dir(raw: str) -> str:
    """대화상자 시작 폴더 — 실제로 있는 폴더일 때만 돌려준다(없으면 빈 문자열)."""
    text = str(raw or "").strip().strip('"')
    if not text:
        return ""
    try:
        candidate = Path(text).expanduser()
        if candidate.is_file():
            candidate = candidate.parent
        return str(candidate) if candidate.is_dir() else ""
    except (OSError, ValueError):
        return ""


_SPLASH_HTML = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>브로, 콜리</title>
<style>
  html,body{margin:0;height:100%;overflow:hidden;background:#f2f2f7;font-family:"Segoe UI","Malgun Gothic",sans-serif;}
  body.dark{background:#1c1c1e;}
  .wrap{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:20px;}
  .mark{width:84px;height:84px;border-radius:20px;display:block;}
  .title{position:relative;font-size:54px;font-weight:700;line-height:1.3;color:#111;white-space:nowrap;letter-spacing:0;}
  body.dark .title{color:#fff;}
  .ghost{visibility:hidden;}
  .line{position:absolute;inset:0;display:inline-flex;align-items:center;}
  .caret{display:inline-block;flex:0 0 auto;width:2px;height:.92em;margin-left:.08em;background:currentColor;border-radius:1px;animation:blink 1s steps(1,end) infinite;}
  .typed.istyped .caret{animation:blink .8s steps(1,end) infinite;}
  .msg{position:fixed;left:0;right:0;bottom:38px;text-align:center;font-size:13px;color:#777;padding:0 24px;}
  @keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}
  @media (prefers-reduced-motion: reduce){.caret{animation:none}}
</style></head>
<body>
  <div class="wrap"><img class="mark" src="/brand/broccoli-app-icon.svg" alt="" aria-hidden="true"><div class="title" id="t"><span class="ghost">브로, 콜리</span><span class="line"><span id="typed"></span><i class="caret"></i></span></div></div>
  <div class="msg" id="msg">준비 중…</div>
  <script>
  (function(){
    var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    try { if (dark) document.body.classList.add("dark"); } catch(e){}
    var text = "브로, 콜리", el = document.getElementById("typed"), box = document.getElementById("t");
    var timers = [], stopped = false;
    function later(fn, ms){ timers.push(setTimeout(function(){ if(!stopped) fn(); }, ms)); }
    function typeCycle(){
      if(stopped) return; box.classList.remove("istyped"); var i = 0;
      function step(){ i++; el.textContent = text.slice(0, i); if(i < text.length){ later(step, 115); return; }
        box.classList.add("istyped"); later(untypeCycle, 700); }
      later(step, 140);
    }
    function untypeCycle(){
      if(stopped) return; box.classList.remove("istyped"); var j = text.length;
      function step(){ j--; el.textContent = text.slice(0, Math.max(0, j)); if(j > 0){ later(step, 75); return; }
        later(typeCycle, 420); }
      later(step, 60);
    }
    typeCycle();
    window.__splashError = function(m){ stopped = true; document.getElementById("msg").textContent = String(m || "시작하지 못했어요"); };
  })();
  </script>
</body></html>"""


def _early_splash_html() -> str:
    """0초 네이티브 창이 곧바로 띄우는 로컬 스플래시 페이지.

    브로, 콜리 타이핑↔언타이핑을 반복하고, 준비가 끝나면(로컬 서버 준비 완료)
    JS `location.replace` 로 본 화면으로 자연스럽게 이동한다. (pywebview의 html= 초기 로드 후
    load_url 이 동작하지 않는 Windows WebView2 이슈를 피한다)
    """
    html = _SPLASH_HTML
    html = html.replace(
        "<style>",
        "<style>@font-face{font-family:'NemoBandeut';src:url('/font/NemoBandeut-Regular.ttf') format('truetype');font-weight:400 900;font-style:normal;} ",
        1,
    )
    html = html.replace('font-family:"Segoe UI","Malgun Gothic",sans-serif;',
                        'font-family:"NemoBandeut","Segoe UI","Malgun Gothic",sans-serif;', 1)
    poll = (
        "    function pollStatus(){ if(stopped) return;\n"
        "      fetch('/__status',{cache:'no-store'}).then(function(r){ return r.json(); }).then(function(st){\n"
        "        if(st && st.ready && st.url){ stopped = true; window.location.replace(st.url); return; }\n"
        "        setTimeout(pollStatus, 120);\n"
        "      }).catch(function(){ setTimeout(pollStatus, 250); });\n"
        "    }\n"
        "    var __pollStarted = false;\n"
        "    function __beginPoll(){ if(__pollStarted) return; __pollStarted = true; pollStatus(); }\n"
        "    if (window.pywebview && window.pywebview.api) __beginPoll();\n"
        "    else window.addEventListener('pywebviewready', __beginPoll, { once: true });\n"
        "    setTimeout(__beginPoll, 2500);\n"
    )
    marker2 = "    window.__splashError = function(m){ stopped = true; document.getElementById(\"msg\").textContent = String(m || \"시작하지 못했어요\"); };\n"
    assert marker2 in html
    html = html.replace(marker2, marker2 + poll, 1)
    return html


class _SplashServer:
    """초기 스플래시 페이지만 서빙하는 초경량 로컬 HTTP 서버(127.0.0.1, 임시 포트)."""

    def __init__(self) -> None:
        import http.server
        import json
        import threading

        self._lock = threading.Lock()
        self._main_url = ""
        self._page = _early_splash_html().encode("utf-8")
        font_path = _web_font_path("NemoBandeut-Regular.ttf")
        try:
            self._font = open(font_path, "rb").read() if font_path else b""
        except Exception:  # noqa: BLE001
            self._font = b""
        outer = self

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path in ("/", "/index.html"):
                    self._send(200, "text/html; charset=utf-8", outer._page)
                elif path == "/__status":
                    with outer._lock:
                        ready = bool(outer._main_url)
                        url = outer._main_url
                    body = json.dumps({"ready": ready, "url": url}).encode("utf-8")
                    self._send(200, "application/json; charset=utf-8", body)
                elif path.startswith("/font/") and outer._font:
                    self._send(200, "font/ttf", outer._font)
                elif path.startswith("/brand/"):
                    name = path[len("/brand/"):]
                    if name in ("broccoli-app-icon.svg", "broccoli-symbol.svg"):
                        try:
                            body = (Path(__file__).resolve().parent / "web" / "brand" / name).read_bytes()
                            self._send(200, "image/svg+xml; charset=utf-8", body)
                        except OSError:
                            self._send(404, "text/plain; charset=utf-8", b"not found")
                    else:
                        self._send(404, "text/plain; charset=utf-8", b"not found")
                else:
                    self._send(404, "text/plain; charset=utf-8", b"not found")

            def _send(self, code: int, ctype: str, body: bytes) -> None:
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except Exception:  # noqa: BLE001
                    pass

            def log_message(self, *_args):  # noqa: D401
                return

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._httpd.daemon_threads = True
        self.port = int(self._httpd.server_address[1])
        self.url = f"http://127.0.0.1:{self.port}/"
        threading.Thread(target=self._httpd.serve_forever, name="broccoli-splash-http", daemon=True).start()

    def set_main_url(self, url: str) -> None:
        with self._lock:
            self._main_url = url

    def close(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:  # noqa: BLE001
            pass


def _system_theme_quick() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return "light" if int(val) else "dark"
    except Exception:  # noqa: BLE001
        return "light"


def _attach_window_theme(window, init_eff: str, init_bg: str) -> None:
    """타이머/이벤트에서 Win32(DWM·WM_SETICON)만 사용해 타이틀바를 적용한다(WinForms 속성 접근 금지)."""
    def apply(*_args) -> None:
        try:
            hwnd = _find_window_hwnd(WINDOW_TITLE)
            if hwnd:
                apply_dwm_theme(hwnd, init_eff, init_bg)
        except Exception:  # noqa: BLE001
            pass
        try:
            native = getattr(window, "native", None)
            if native is not None:
                def _ui_icon() -> None:
                    _apply_native_icon(native)
                _invoke_ui(native, _ui_icon)
            else:
                hwnd2 = _find_window_hwnd(WINDOW_TITLE)
                if hwnd2:
                    _set_window_icon(hwnd2)
        except Exception:  # noqa: BLE001
            pass

    try:
        events = getattr(window, "events", None)
        if events is not None:
            for ev_name in ("shown", "loaded"):
                ev = getattr(events, ev_name, None)
                if ev is not None:
                    try:
                        ev += apply
                    except Exception:  # noqa: BLE001
                        pass
        for delay in (0.25, 1.0, 3.0, 8.0):
            threading.Timer(delay, apply).start()
    except Exception:  # noqa: BLE001
        pass


def _ensure_webview_uses_direct_local_connection() -> None:
    """WebView2 가 127.0.0.1 로컬 서버에 바로 붙게 한다.

    Windows 자동 프록시 감지(WPAD)·프록시 설정이 켜져 있으면 WebView2(Chromium) 가
    첫 http 요청에서 프록시 탐색을 기다리며 수십 초 멈추거나 '응답 없음' 이 된다.
    브로콜리의 화면은 항상 127.0.0.1 로컬 서버이므로 프록시를 아예 쓰지 않는다.
    """
    try:
        cur = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
        if "--no-proxy-server" not in cur:
            os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (cur + " --no-proxy-server").strip()
    except Exception:  # noqa: BLE001
        pass


def _run_window_early(args):
    """v0.3.1: 창(로컬 스플래시 HTML)을 먼저 0초에 띄우고, 서버 기동·DB·앱 생성은 배경 스레드에서 준비한다.

    pywebview 가 없으면 None 을 돌려 브라우저 모드로 이어 간다.
    """
    _ensure_webview_uses_direct_local_connection()
    try:
        import webview
    except Exception as exc:  # noqa: BLE001
        _say(f"창 모드를 쓸 수 없어 브라우저로 엽니다: {exc}")
        return None
    init_eff = _system_theme_quick()
    init_bg = "#1c1c1e" if init_eff == "dark" else "#f2f2f7"
    api = _WindowApi()
    try:
        splash_srv = _SplashServer()
    except Exception:  # noqa: BLE001
        splash_srv = None
    splash_url = splash_srv.url if splash_srv is not None else None
    if not splash_url:
        return None
    try:
        window = webview.create_window(WINDOW_TITLE, url=splash_url, width=1280, height=860,
                                       min_size=(980, 640), js_api=api, background_color=init_bg)
    except Exception:  # noqa: BLE001 — 실패 시 기존 경로로 폴백
        try:
            splash_srv.close()
        except Exception:  # noqa: BLE001
            pass
        return None
    api._window = window
    _attach_window_theme(window, init_eff, init_bg)

    def _native_drop_paths(event) -> None:
        """WebView2 DOM drop → 파일·폴더의 실제 로컬 경로를 JS 첨부 칩으로 넘긴다."""
        try:
            files = ((event or {}).get("dataTransfer") or {}).get("files") or []
            paths = []
            for item in files:
                full = str((item or {}).get("pywebviewFullPath") or (item or {}).get("path") or "")
                if not full:
                    continue
                try:
                    is_dir = os.path.isdir(full)
                except OSError:
                    is_dir = False
                paths.append({"path": full, "is_dir": is_dir})
            if paths:
                import json as _json
                js_paths = _json.dumps(paths, ensure_ascii=False)
                window.evaluate_js("window.broccoliOnNativeDrop && window.broccoliOnNativeDrop(" + js_paths + ")")
        except Exception:  # noqa: BLE001
            pass

    def _bind_native_drop() -> None:
        try:
            window.dom.document.on("drop", _native_drop_paths)
        except Exception:  # noqa: BLE001
            pass

    try:
        ev_loaded = getattr(getattr(window, "events", None), "loaded", None)
        if ev_loaded is not None:
            ev_loaded += _bind_native_drop
    except Exception:  # noqa: BLE001
        pass

    def _splash_on_ui(*_args) -> None:
        try:
            _install_native_splash(window, init_eff, init_bg)
        except Exception:  # noqa: BLE001
            pass

    try:
        ev_shown = getattr(getattr(window, "events", None), "shown", None)
        if ev_shown is not None:
            ev_shown += _splash_on_ui
    except Exception:  # noqa: BLE001
        pass
    for _delay in (0.3, 1.0):
        threading.Timer(_delay, _splash_on_ui).start()
    state: dict = {"server": None, "settings": None}

    def _show_error(message: str) -> None:
        try:
            window.evaluate_js("window.__splashError(" + repr(str(message)) + ")")
        except Exception:  # noqa: BLE001
            pass

    def prepare_and_load() -> None:
        import traceback
        settings = None
        try:
            from .core import toast as _toast
            try:
                _toast.register_protocol()
            except Exception:  # noqa: BLE001
                pass
            settings = build_settings(args.port)
            state["settings"] = settings
            settings.data_dir.mkdir(parents=True, exist_ok=True)
            settings.logs_dir.mkdir(parents=True, exist_ok=True)
            init_db(settings.db_path)
            app = create_app(settings)
            server = _serve_in_thread(app, settings.host, settings.port)
            state["server"] = server
            if not server.started:
                raise RuntimeError("로컬 서버가 시작되지 않았어요.")
            try:
                from .core import updates as _updates
                _updates.start_check_async(settings)
            except Exception:  # noqa: BLE001
                pass
            url = f"http://{settings.host}:{settings.port}/?token={settings.token}"
            _say(f"\n{APP_NAME} — 준비 완료\n  데이터 폴더 : {settings.data_dir}\n  화면 주소    : {url}\n")
            # 스플래시 페이지가 /__status 를 폴링하다가 준비되면 스스로 본 화면으로 이동한다.
            splash_srv.set_main_url(url)
        except Exception as exc:  # noqa: BLE001
            tb = traceback.format_exc()
            try:
                if settings is not None:
                    settings.logs_dir.mkdir(parents=True, exist_ok=True)
                    with open(settings.logs_dir / "startup.log", "a", encoding="utf-8") as fh:
                        fh.write(tb + "\n")
            except Exception:  # noqa: BLE001
                pass
            _say(f"시작 오류: {exc}\n{tb}")
            _show_error(f"시작하지 못했어요: {exc}")

    threading.Thread(target=prepare_and_load, name="broccoli-prepare", daemon=True).start()
    try:
        webview.start()
    finally:
        try:
            splash_srv.close()
        except Exception:  # noqa: BLE001
            pass
        server = state.get("server")
        if server is not None:
            try:
                server.should_exit = True
            except Exception:  # noqa: BLE001
                pass
        try:
            from .core import browser as _browser
            _browser.shutdown_all()
        except Exception:  # noqa: BLE001
            pass
        try:
            from .core import hwpx_engine as _hwpx_engine
            _hwpx_engine.shutdown()
        except Exception:  # noqa: BLE001
            pass
    return 0


def _run_window(app, settings, url: str) -> int:
    """pywebview(Edge WebView2) 창으로 화면을 연다. 창을 닫으면 서버도 멈춘다."""
    debug = bool(env_get("BROCCOLI_WINDOW_DEBUG").strip())
    if debug:  # 창 모드 진단: logs/window.log 에 pywebview·uvicorn 로그를 남긴다(logging.* 크기 넘으면 회전)
        from logging.handlers import RotatingFileHandler
        from pathlib import Path as _Path

        from .core import maintenance
        from .db.connection import connect as _connect

        max_bytes, backup_count = 5 * 1024 * 1024, 3
        try:
            conn = _connect(settings.db_path)
            try:
                logs = maintenance.log_config(conn)
                max_bytes = int(logs["max_bytes"]) or 0
                backup_count = int(logs["backup_count"])
            finally:
                conn.close()
        except Exception:  # noqa: BLE001 — 진단 로그 설정을 못 읽으면 기본값으로
            pass
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)
        handler = RotatingFileHandler(_Path(settings.logs_dir) / "window.log", maxBytes=max_bytes,
                                      backupCount=backup_count, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root_logger.addHandler(handler)
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "webview"):
            logging.getLogger(name).setLevel(logging.DEBUG)
            logging.getLogger(name).propagate = True
        _install_access_log_filter()
    try:
        import webview
    except Exception as exc:  # noqa: BLE001 — pywebview 가 없으면 브라우저로 떨어진다
        _say(f"창 모드를 쓸 수 없어 브라우저로 엽니다: {exc}")
        if not (env_flag("BROCCOLI_NO_BROWSER")):
            threading.Timer(0.8, lambda: webbrowser.open(url)).start()
        uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
        return 0
    server = _serve_in_thread(app, settings.host, settings.port)
    if not server.started:
        _say("로컬 서버가 시작되지 않아 창을 열지 못했어요.")
        server.should_exit = True
        return 1
    api = _WindowApi()
    try:
        from .core import toast as _toast
        _toast.register_protocol()
    except Exception:  # noqa: BLE001
        pass
    init_eff = _initial_effective_theme(settings)
    init_bg = "#1c1c1e" if init_eff == "dark" else "#f2f2f7"
    window = webview.create_window(WINDOW_TITLE, url, width=1280, height=860, min_size=(980, 640),
                                   js_api=api, background_color=init_bg)
    api._window = window
    win_state = {"force_exit": False, "hidden": False}
    try:
        # v0.5.3: 인앱 자동 업데이트 — 도우미가 EXE 를 바꿀 수 있게 앱이 스스로 창을 닫는다(정상 종료 경로)
        from .core import updates as _updates

        def _close_window_for_update() -> None:
            win_state["force_exit"] = True  # v0.8.1: 트레이 숨김을 건너뛰고 바로 종료
            try:
                window.destroy()
            except Exception:  # noqa: BLE001 — 창을 못 닫으면 즉시 종료(도우미가 곧 정리한다)
                os._exit(0)

        _updates.set_exit_hook(_close_window_for_update)
    except Exception:  # noqa: BLE001
        pass

    # v0.8.1: 트레이 아이콘 + PTT 켜짐 상태에서 창 닫으면 트레이로 숨김
    tray = None
    try:
        from .core import tray as _tray, voice as _voice
        from .db import repo as _repo
        from .db.connection import connect as _connect

        def _read_setting(key: str, default):
            try:
                c = _connect(settings.db_path)
                try:
                    return _repo.get_setting(c, key, default)
                finally:
                    c.close()
            except Exception:  # noqa: BLE001
                return default

        def _set_setting(key: str, value) -> None:
            try:
                c = _connect(settings.db_path)
                try:
                    _repo.set_setting(c, key, value)
                finally:
                    c.close()
            except Exception:  # noqa: BLE001
                pass

        def _show_window() -> None:
            try:
                window.show()
                try:
                    window.restore()
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
            win_state["hidden"] = False

        def _toggle_ptt(enable: bool) -> None:
            if enable:
                from .core import win_hooks as _win_hooks
                hk = _read_setting("voice.hotkey", "")
                if not hk or not _win_hooks.validate_hotkey(str(hk)).get("ok"):
                    _show_window()  # 단축키가 없으면 설정 화면을 열어 준다
                    return
            _set_setting("voice.ptt_enabled", bool(enable))
            if settings.voice_enabled:
                try:
                    _voice.runtime_for(settings).reload()
                except Exception:  # noqa: BLE001
                    pass

        def _exit_app() -> None:
            win_state["force_exit"] = True
            try:
                window.destroy()
            except Exception:  # noqa: BLE001
                os._exit(0)

        tray = _tray.TrayIcon(icon_path=_app_icon_ico_path(), tooltip="브로콜리",
                              on_open=_show_window, on_toggle_ptt=_toggle_ptt, on_exit=_exit_app)
        tray.set_ptt_enabled(bool(_read_setting("voice.ptt_enabled", False)))
        if tray.start():
            _voice.add_state_listener(lambda on: tray and tray.set_ptt_enabled(bool(on)))

        def _on_closing(*_args):
            if win_state.get("force_exit"):
                return True
            action = _tray.close_action(
                ptt_enabled=bool(_read_setting("voice.ptt_enabled", False)),
                close_to_tray=bool(_read_setting("voice.close_to_tray", True)), force=False)
            if action == "hide":
                try:
                    window.hide()
                    win_state["hidden"] = True
                    return False
                except Exception:  # noqa: BLE001
                    return True
            return True

        events = getattr(window, "events", None)
        if events is not None:
            closing_ev = getattr(events, "closing", None)
            if closing_ev is not None:
                try:
                    closing_ev += _on_closing
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        tray = None

    def _apply_dwm_only(*_args) -> None:
        """DWM API 만 호출하는 안전 경로(타이머·이벤트 스레드 공용) — WinForms 속성 접근 없음."""
        try:
            hwnd = _find_window_hwnd(WINDOW_TITLE)
            if hwnd:
                _set_window_icon(hwnd)
                apply_dwm_theme(hwnd, init_eff, init_bg)
        except Exception:  # noqa: BLE001
            pass

    def _apply_initial_window_theme_ui(*_args) -> None:
        """pywebview 이벤트는 별도 스레드에서 실행될 수 있으므로 Win32 호출만 사용한다."""
        try:
            hwnd = _find_window_hwnd(WINDOW_TITLE)
            if hwnd:
                _set_window_icon(hwnd)
                apply_dwm_theme(hwnd, init_eff, init_bg)
        except Exception:  # noqa: BLE001
            pass

    try:
        events = getattr(window, "events", None)
        if events is not None:
            for ev_name in ("shown", "loaded"):
                ev = getattr(events, ev_name, None)
                if ev is not None:
                    try:
                        ev += _apply_initial_window_theme_ui
                    except Exception:  # noqa: BLE001
                        pass
        for delay in (0.25, 1.0, 3.0):
            threading.Timer(delay, _apply_dwm_only).start()
    except Exception:  # noqa: BLE001
        pass
    try:
        webview.start()
    finally:
        server.should_exit = True
        if tray is not None:
            try:
                tray.stop()
            except Exception:  # noqa: BLE001
                pass
        try:  # 창을 닫으면 브로콜리 전용 프로필 브라우저 프로세스 트리도 함께 정리한다
            from .core import browser as _browser
            _browser.shutdown_all()
        except Exception:  # noqa: BLE001
            pass
    return 0


def build_settings(port: int | None = None, host: str = "127.0.0.1") -> Settings:
    """실행에 필요한 설정을 만든다(빈 포트 고르기 + 새 토큰 발급)."""
    chosen = pick_port(host, port or env_port())
    # BROCCOLI_TOKEN 은 개발·검증용 고정 토큰(없으면 실행마다 새 토큰). 브라우저 탭이 재시작 뒤에도 유지된다.
    token = env_get("BROCCOLI_TOKEN").strip() or new_token()
    return Settings(data_dir=default_data_dir(), host=host, port=chosen, token=token,
                    local_runtime_enabled=True, background_cleanup_enabled=True, voice_enabled=True)


def _run_restore(zip_path: str) -> int:
    """앱을 끈 상태에서 백업 zip 으로 복원한다(CLI: python -m broccoli --restore <zip>)."""
    from pathlib import Path as _Path
    from .core.backup import BackupError, restore_backup

    data_dir = default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings(data_dir=data_dir, token="")
    try:
        result = restore_backup(settings, _Path(zip_path))
    except BackupError as exc:
        _say(f"복원하지 못했어요: {exc}")
        return 1
    _say(f"\n{APP_NAME} — 복원 완료")
    _say(f"  복원한 파일 : {len(result['restored'])}개")
    _say(f"  복원 전 자동 백업 : {result['pre_backup'] or '(없음)'}")
    _say("  이제 앱을 다시 실행해 주세요.\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    _drop_inherited_compat_layer()  # v0.5.4: 상속된 __COMPAT_LAYER 가 자식(Edge 등)을 깨뜨리지 않게
    parser = argparse.ArgumentParser(prog="broccoli", description=f"{APP_NAME} 로컬 서버")
    parser.add_argument("--port", type=int, default=None, help="포트(기본 8765, 사용 중이면 다음 빈 포트)")
    parser.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않는다")
    parser.add_argument("--window", action="store_true", help="브라우저 대신 앱 창(pywebview)으로 연다(배포판 기본)")
    parser.add_argument("--no-window", action="store_true", help="창 모드를 끄고 브라우저로 연다")
    parser.add_argument("--restore", metavar="ZIP", default=None,
                        help="앱을 끈 상태에서 백업 zip 으로 복원한 뒤 종료한다")
    parser.add_argument("--focus", action="store_true", help="(토스트 알림 클릭용) 이미 실행 중인 창을 앞으로 올리고 종료")
    parser.add_argument("focus_uri", nargs="?", default=None, help="(토스트 클릭) broccoli://focus?view=...&session=... URI")
    args, _unknown = parser.parse_known_args(argv)

    if args.focus:
        from .core import toast as _toast
        try:
            _toast.focus_from_uri(args.focus_uri or (_unknown[0] if _unknown else None), data_dir=default_data_dir())
        except Exception:  # noqa: BLE001
            _toast.focus_existing_window()
        return 0

    if args.restore:
        return _run_restore(args.restore)

    use_window = (args.window or _is_frozen()) and not args.no_window
    if use_window:
        rc = _run_window_early(args)
        if rc is not None:
            return rc

    settings = build_settings(args.port)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    schema_version = init_db(settings.db_path)

    app = create_app(settings)
    # M3-7: 하루 1회 백그라운드 업데이트 확인(기본 저장소 KIMROTT/bro_coli 의 최신 Release). 테스트(TestClient)는 부르지 않는다.
    from .core import updates as _updates
    _updates.start_check_async(settings)
    url = f"http://{settings.host}:{settings.port}/?token={settings.token}"

    _say(f"\n{APP_NAME} — 준비 완료")
    _say(f"  데이터 폴더 : {settings.data_dir}")
    _say(f"  DB           : {settings.db_path} (스키마 v{schema_version})")
    _say(f"  화면 주소    : {url}")
    _say("  (종료: Ctrl+C)\n")

    try:
        if use_window:
            return _run_window(app, settings, url)

        if not (args.no_browser or env_flag("BROCCOLI_NO_BROWSER")):
            threading.Timer(0.8, lambda: webbrowser.open(url)).start()

        if sys.stderr is None:  # 콘솔 없는 exe 에서 --no-window 로 띄운 경우
            server = _serve_in_thread(app, settings.host, settings.port)
            try:
                while not server.should_exit:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                server.should_exit = True
            return 0
        _install_access_log_filter()
        uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")
        return 0
    finally:
        # 브로콜리 앱 종료 시 전용 프로필 브라우저 프로세스 트리 전체 정리(atexit 백업도 있음)
        try:
            from .core import browser as _browser
            _browser.shutdown_all()
        except Exception:  # noqa: BLE001
            pass
