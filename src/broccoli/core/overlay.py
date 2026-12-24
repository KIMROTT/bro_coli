"""우측 상단 말풍선 오버레이.

- OverlayState: 표시 문구·배지·자동 숨김 시간을 다루는 순수 상태(테스트 대상).
- WinBubble: Win32 레이어드 최상위 창(ctypes, GDI). 클릭 통과·포커스 안 뺏김·항상 위.
  메인 앱 창이 숨김/최소화/트레이여도 따로 떠 있다.
- 테스트/헤드리스에서는 WinBubble 을 만들지 않고 가짜 표시 함수를 set_sink 로 꽂는다.
"""

from __future__ import annotations

import sys
import threading
import time

IS_WINDOWS = sys.platform == "win32"

RESULT_TTL_S = 2.8
HOLD_TTL_S = 20.0
MAX_BUBBLE_WIDTH = 420
PADDING = 14
LINE_HEIGHT = 23
CHAR_PX = 17


def wrap_bubble_text(text: str, max_chars: int = 24) -> list[str]:
    """말풍선 글자를 줄로 나눈다(줄바꿈 문자 유지, 긴 줄은 글자 단위로 접는다)."""
    raw = str(text or "").strip()
    if not raw:
        return []
    lines: list[str] = []
    for part in raw.splitlines() or [""]:
        part = part.strip()
        if not part:
            lines.append("")
            continue
        while len(part) > max_chars:
            cut = part[:max_chars]
            # 가까운 공백에서 자른다
            sp = cut.rfind(" ")
            if sp >= max_chars // 2:
                lines.append(cut[:sp].rstrip())
                part = part[sp + 1:].lstrip()
            else:
                lines.append(cut)
                part = part[max_chars:]
        if part:
            lines.append(part)
    return lines


def bubble_layout(text: str, badge: bool = False) -> dict:
    lines = wrap_bubble_text(text)
    width = min(MAX_BUBBLE_WIDTH, max([80] + [len(ln) * CHAR_PX + PADDING * 2 for ln in lines]))
    height = PADDING * 2 + max(1, len(lines)) * LINE_HEIGHT + (28 if badge else 0)
    return {"lines": lines, "width": int(width), "height": int(height)}


class OverlayState:
    """말풍선 상태(순수). 시간은 주입한다."""

    def __init__(self, result_ttl: float = RESULT_TTL_S, hold_ttl: float = HOLD_TTL_S):
        self.result_ttl = float(result_ttl)
        self.hold_ttl = float(hold_ttl)
        self.text = ""
        self.badge = False
        self.visible = False
        self.hold = False
        self.expires = 0.0
        self.version = 0
        self._lock = threading.Lock()

    def show(self, text: str, *, badge: bool | None = None, hold: bool = False,
             now: float | None = None, ttl: float | None = None) -> None:
        t = float(time.monotonic() if now is None else now)
        with self._lock:
            self.text = str(text or "")
            if badge is not None:
                self.badge = bool(badge)
            self.hold = bool(hold)
            self.visible = bool(self.text or self.badge)
            life = float(ttl) if ttl is not None else (self.hold_ttl if hold else self.result_ttl)
            self.expires = t + life
            self.version += 1

    def hide(self) -> None:
        with self._lock:
            self.visible = False
            self.hold = False
            self.version += 1

    def tick(self, now: float | None = None) -> bool:
        """자동 숨김 시간이 지났으면 숨긴다. 바뀌었으면 True."""
        t = float(time.monotonic() if now is None else now)
        with self._lock:
            if self.visible and not self.hold and t >= self.expires:
                self.visible = False
                self.version += 1
                return True
            return False

    def snapshot(self, now: float | None = None) -> dict:
        t = float(time.monotonic() if now is None else now)
        with self._lock:
            alive = self.visible and (self.hold or t < self.expires)
            return {"text": self.text, "badge": self.badge, "visible": alive, "version": self.version}


_state = OverlayState()
_sink = None
_native = None
_native_lock = threading.Lock()


def set_sink(fn) -> None:
    """테스트·헤드리스용 표시 함수(text, badge) 설정."""
    global _sink
    _sink = fn


def _dispatch(text: str, *, badge: bool | None = None, hold: bool = False, ttl: float | None = None) -> None:
    global _native
    _state.show(text, badge=badge, hold=hold, ttl=ttl)
    if _sink is not None:
        try:
            snap = _state.snapshot()
            _sink(snap["text"], snap["badge"])
        except Exception:  # noqa: BLE001
            pass
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_text(text: str, *, ttl: float | None = None) -> None:
    """결과 문구를 잠깐 보여 준다(자동 숨김, 배지 해제)."""
    _dispatch(text, badge=False, ttl=ttl)


def show_badge(text: str = "화면 보는 중") -> None:
    """화면 전송 배지를 든다(직접 hide 할 때까지 유지)."""
    _dispatch(text, badge=True, hold=True)


def show_listening(text: str = "듣는 중…") -> None:
    """녹음 중 표시(직접 숨길 때까지 유지)."""
    _dispatch(text, badge=False, hold=True)


def update_listening(text: str) -> None:
    """녹음 중 실시간 인식 글자 갱신(유지 상태 계속)."""
    _dispatch(text or "듣는 중…", badge=False, hold=True)


def hide() -> None:
    _state.hide()
    if _sink is not None:
        try:
            _sink("", False)
        except Exception:  # noqa: BLE001
            pass
    with _native_lock:
        if _native is not None:
            _native.notify()


def snapshot(now: float | None = None) -> dict:
    return _state.snapshot(now)


def reset_for_tests() -> None:
    global _sink
    _state.hide()
    _state.badge = False
    _state.text = ""
    _sink = None


# ── Win32 레이어드 창 ─────────────────────────────────────────────
class WinBubble:
    """ctypes GDI 말풍선 창. start() 후 show/hide 는 전역 함수가 알려 준다."""

    CLASS_NAME = "BroccoliOverlayBubble"

    def __init__(self):
        self._hwnd = None
        self._thread = None
        self._ready = threading.Event()
        self._wndproc_ref = None
        self._user32 = None
        self._gdi32 = None
        self._ctypes = None

    def start(self, timeout: float = 3.0) -> bool:
        if not IS_WINDOWS:
            return False
        if self._thread is not None:
            return True
        self._thread = threading.Thread(target=self._run, daemon=True, name="broccoli-overlay")
        self._thread.start()
        self._ready.wait(timeout)
        return bool(self._hwnd)

    def notify(self) -> None:
        hwnd = self._hwnd
        if hwnd and self._user32:
            try:
                self._user32.PostMessageW(hwnd, 0x8001, 0, 0)  # WM_APP+1
            except Exception:  # noqa: BLE001
                pass

    def stop(self) -> None:
        hwnd = self._hwnd
        if hwnd and self._user32:
            try:
                self._user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:  # noqa: BLE001
                pass
        th = self._thread
        if th is not None and th.is_alive():
            th.join(1.5)
        self._thread = None
        self._hwnd = None

    def _run(self) -> None:
        try:
            self._build_and_loop()
        except Exception:  # noqa: BLE001 — 오버레이 실패가 앱을 죽이지 않는다
            self._hwnd = None
        finally:
            self._ready.set()

    def _build_and_loop(self) -> None:
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        self._user32 = user32
        self._gdi32 = gdi32

        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
                        ("hIconSm", wintypes.HICON)]

        class PAINTSTRUCT(ctypes.Structure):
            _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                        ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL), ("rgbReserved", ctypes.c_byte * 32)]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.RegisterClassExW.argtypes = [ctypes.c_void_p]
        user32.RegisterClassExW.restype = wintypes.ATOM
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
        user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.TranslateMessage.argtypes = [ctypes.c_void_p]
        user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
        user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
        user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
        user32.SystemParametersInfoW.restype = wintypes.BOOL
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int
        gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
        gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
        gdi32.SetBkMode.restype = ctypes.c_int
        gdi32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
        gdi32.SetTextColor.restype = wintypes.COLORREF
        gdi32.TextOutW.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
        gdi32.TextOutW.restype = wintypes.BOOL
        user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
        user32.BeginPaint.restype = wintypes.HDC
        user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
        user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
        user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
        user32.PostQuitMessage.argtypes = [ctypes.c_int]

        hinst = ctypes.windll.kernel32.GetModuleHandleW(None)

        def wndproc(hwnd, msg, wparam, lparam):
            try:
                if msg == 0x000F:  # WM_PAINT
                    ps = PAINTSTRUCT()
                    hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                    try:
                        self._paint(hdc)
                    finally:
                        user32.EndPaint(hwnd, ctypes.byref(ps))
                    return 0
                if msg == 0x8001:  # WM_APP+1 — 상태 갱신
                    self._apply_state(hwnd)
                    return 0
                if msg == 0x0113:  # WM_TIMER
                    if _state.tick():
                        self._apply_state(hwnd)
                    return 0
                if msg == 0x0002:  # WM_DESTROY
                    user32.PostQuitMessage(0)
                    return 0
                if msg == 0x0014:  # WM_ERASEBKGND
                    return 1
                if msg == 0x0084:  # WM_NCHITTEST — 클릭 통과
                    return 0xFFFFFFFE  # HTTRANSPARENT
            except Exception:  # noqa: BLE001
                pass
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._wndproc_ref = WNDPROC(wndproc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = self.CLASS_NAME
        user32.RegisterClassExW(ctypes.byref(wc))

        ex = 0x00000080 | 0x00000020 | 0x08000000 | 0x00080000  # LAYERED|TRANSPARENT|NOACTIVATE|TOOLWINDOW
        hwnd = user32.CreateWindowExW(ex, self.CLASS_NAME, "", 0x80000000 | 0x10000000,  # WS_POPUP|WS_VISIBLE? no: popup
                                      0, 0, 10, 10, None, None, hinst, None)
        if not hwnd:
            return
        self._hwnd = int(hwnd)
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # TOPMOST, NOSIZE, NOACTIVATE
        user32.SetLayeredWindowAttributes(hwnd, 0, 232, 0x00000002)  # LWA_ALPHA
        user32.SetTimer(hwnd, 1, 250, None)
        self._apply_state(hwnd)
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _apply_state(self, hwnd) -> None:
        from ctypes import wintypes
        user32 = self._user32
        snap = _state.snapshot()
        if not snap["visible"]:
            user32.ShowWindow(hwnd, 0)  # SW_HIDE
            return
        lay = bubble_layout(snap["text"], snap["badge"])
        width, height = max(80, lay["width"]), max(44, lay["height"])
        rect = self._work_area()
        x = rect[0] + rect[2] - width - 18
        y = rect[1] + 18
        user32.SetWindowPos(hwnd, -1, int(x), int(y), int(width), int(height), 0x0010)  # TOPMOST + NOSIZE? use no flag besides NOACTIVATE
        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        user32.InvalidateRect(hwnd, None, True)

    def _work_area(self) -> tuple[int, int, int, int]:
        from ctypes import wintypes
        r = wintypes.RECT()
        # SPI_GETWORKAREA=0x0030
        if self._user32.SystemParametersInfoW(0x0030, 0, self._ctypes.byref(r), 0):
            return (int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top))
        return (0, 0, 1920, 1080)

    def _paint(self, hdc) -> None:
        from ctypes import wintypes
        ct = self._ctypes
        gdi = self._gdi32
        snap = _state.snapshot()
        lay = bubble_layout(snap["text"], snap["badge"])
        # 배경(짙은 회색) + 둥근 모서리 대신 단순 사각형(둥근 영역은 별도)
        bg = gdi.CreateSolidBrush(0x00261C1C)  # BGR: #1c1c26
        rect = wintypes.RECT(0, 0, max(80, lay["width"]), max(44, lay["height"]))
        self._user32.FillRect(hdc, ct.byref(rect), bg)
        gdi.DeleteObject(bg)
        gdi.SetBkMode(hdc, 1)  # TRANSPARENT
        y = PADDING
        if snap["badge"]:
            badge_brush = gdi.CreateSolidBrush(0x0040A040)  # 초록 계열(BGR)
            brect = wintypes.RECT(PADDING, y - 2, max(80, lay["width"]) - PADDING, y + 22)
            self._user32.FillRect(hdc, ct.byref(brect), badge_brush)
            gdi.DeleteObject(badge_brush)
            gdi.SetTextColor(hdc, 0x00FFFFFF)
            text = "● 화면 보는 중"
            gdi.TextOutW(hdc, PADDING + 8, y, text, len(text))
            y += 28
        gdi.SetTextColor(hdc, 0x00FFFFFF)
        for line in lay["lines"]:
            gdi.TextOutW(hdc, PADDING, y, line, len(line))
            y += LINE_HEIGHT


def ensure_native() -> WinBubble | None:
    """앱 창 모드에서 오버레이 창을 시작한다(테스트 기본은 부르지 않음)."""
    global _native
    with _native_lock:
        if _native is not None:
            return _native
        bubble = WinBubble()
        if bubble.start():
            _native = bubble
            return _native
        return None


def shutdown_native() -> None:
    global _native
    with _native_lock:
        bubble = _native
        _native = None
    if bubble is not None:
        try:
            bubble.stop()
        except Exception:  # noqa: BLE001
            pass


__all__ = [
    "RESULT_TTL_S", "HOLD_TTL_S", "OverlayState", "WinBubble", "wrap_bubble_text", "bubble_layout",
    "set_sink", "show_text", "show_badge", "show_listening", "update_listening", "hide",
    "snapshot", "reset_for_tests", "ensure_native", "shutdown_native",
]
