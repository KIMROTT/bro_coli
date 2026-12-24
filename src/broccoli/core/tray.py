"""Windows 트레이 아이콘(Shell_NotifyIconW, ctypes)과 창 닫기 동작 판단.

- 메뉴: 브로콜리 열기 / PTT 켜기·끄기 / 종료.
- PTT 가 켜져 있고 voice.close_to_tray 가 켜져 있으면 창 닫기는 트레이로 숨긴다.
  업데이트 도우미가 창을 닫을 때(force=True)는 바로 종료한다.
"""

from __future__ import annotations

import sys
import threading

IS_WINDOWS = sys.platform == "win32"


def close_action(*, ptt_enabled: bool, close_to_tray: bool, force: bool = False) -> str:
    """창 닫기 요청을 'hide'(트레이로 숨김) 또는 'exit'(종료)로 정한다."""
    if force:
        return "exit"
    if bool(ptt_enabled) and bool(close_to_tray):
        return "hide"
    return "exit"


class TrayIcon:
    """숨은 창 + Shell_NotifyIconW. 콜백은 Win32 메시지 스레드에서 불린다."""

    CLASS_NAME = "BroccoliTrayWindow"
    WM_TRAY = 0x8002  # WM_APP+2

    def __init__(self, *, icon_path: str = "", tooltip: str = "브로콜리",
                 menu_labels: tuple[str, str, str] = ("브로콜리 열기", "PTT 켜기", "종료"),
                 on_open=None, on_toggle_ptt=None, on_exit=None):
        self.icon_path = str(icon_path or "")
        self.tooltip = str(tooltip or "브로콜리")
        self.menu_labels = menu_labels
        self.on_open = on_open
        self.on_toggle_ptt = on_toggle_ptt
        self.on_exit = on_exit
        self.ptt_enabled = False
        self._hwnd = None
        self._thread = None
        self._ready = threading.Event()
        self._user32 = None
        self._shell32 = None
        self._icon = None
        self._proc_ref = None

    @property
    def running(self) -> bool:
        return bool(self._hwnd and self._thread and self._thread.is_alive())

    def set_ptt_enabled(self, enabled: bool) -> None:
        self.ptt_enabled = bool(enabled)

    def start(self, timeout: float = 3.0) -> bool:
        if not IS_WINDOWS:
            return False
        if self._thread is not None:
            return True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="broccoli-tray")
        self._thread.start()
        self._ready.wait(timeout)
        return bool(self._hwnd)

    def stop(self) -> None:
        if not IS_WINDOWS:
            return
        if self._hwnd and self._user32:
            try:
                self._notify_remove()
                self._user32.PostMessageW(self._hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:  # noqa: BLE001
                pass
        th = self._thread
        if th is not None and th.is_alive():
            th.join(1.5)
        self._thread = None
        self._hwnd = None

    def _notify_remove(self) -> None:
        if self._shell32 is None or self._hwnd is None:
            return
        import ctypes
        from ctypes import wintypes

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                        ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
                        ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
                        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                        ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                        ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                        ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        self._shell32.Shell_NotifyIconW(2, ctypes.byref(nid))  # NIM_DELETE

    def _run(self) -> None:
        try:
            self._build_and_loop()
        except Exception:  # noqa: BLE001
            self._hwnd = None
        finally:
            self._ready.set()

    def _build_and_loop(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32
        self._user32 = user32
        self._shell32 = shell32
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
                        ("hIconSm", wintypes.HICON)]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                        ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
                        ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
                        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                        ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                        ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                        ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.RegisterClassExW.argtypes = [ctypes.c_void_p]
        user32.RegisterClassExW.restype = wintypes.ATOM
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                      wintypes.UINT]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.CreatePopupMenu.restype = wintypes.HMENU
        user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
        user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                          ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
        user32.TrackPopupMenu.restype = ctypes.c_int
        user32.DestroyMenu.argtypes = [wintypes.HMENU]
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.TranslateMessage.argtypes = [ctypes.c_void_p]
        user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
        user32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        user32.LoadIconW.restype = wintypes.HICON
        shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.c_void_p]
        shell32.Shell_NotifyIconW.restype = wintypes.BOOL

        hinst = kernel32.GetModuleHandleW(None)
        self_ref = self

        def wndproc(hwnd, msg, w_param, l_param):
            try:
                if msg == self_ref.WM_TRAY:
                    ev = int(l_param) & 0xFFFF
                    if ev in (0x0203, 0x0205):  # WM_LBUTTONDBLCLK / WM_RBUTTONUP? 0x0205=RBUTTONUP
                        if ev == 0x0203:
                            if self_ref.on_open:
                                self_ref.on_open()
                        else:
                            self_ref._show_menu(hwnd)
                    elif ev == 0x0205 or ev == 0x007B:  # WM_RBUTTONUP or WM_CONTEXTMENU
                        self_ref._show_menu(hwnd)
                    return 0
                if msg == 0x0002:
                    user32.PostQuitMessage(0)
                    return 0
            except Exception:  # noqa: BLE001
                pass
            return user32.DefWindowProcW(hwnd, msg, w_param, l_param)

        self._proc_ref = WNDPROC(wndproc)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._proc_ref
        wc.hInstance = hinst
        wc.lpszClassName = self.CLASS_NAME
        user32.RegisterClassExW(ctypes.byref(wc))
        hwnd = user32.CreateWindowExW(0, self.CLASS_NAME, "broccoli-tray", 0, 0, 0, 0, 0,
                                      None, None, hinst, None)
        if not hwnd:
            return
        self._hwnd = int(hwnd)
        hicon = None
        if self.icon_path:
            try:
                hicon = user32.LoadImageW(None, self.icon_path, 1, 16, 16, 0x00000010)  # IMAGE_ICON, LR_LOADFROMFILE
            except Exception:  # noqa: BLE001
                hicon = None
        if not hicon:
            try:
                hicon = user32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION
            except Exception:  # noqa: BLE001
                hicon = None
        self._icon = hicon
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = 0x0001 | 0x0002 | 0x0004 | 0x0040  # NIF_MESSAGE|ICON|TIP|SHOWTIP
        nid.uCallbackMessage = self.WM_TRAY
        nid.hIcon = hicon or 0
        nid.szTip = self.tooltip[:127]
        shell32.Shell_NotifyIconW(0, ctypes.byref(nid))  # NIM_ADD
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _show_menu(self, hwnd) -> None:
        from ctypes import wintypes

        user32 = self._user32
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        open_label, ptt_off_label, ptt_on_label = self.menu_labels[0], "PTT 끄기", "PTT 켜기"
        if len(self.menu_labels) >= 3:
            ptt_label = self.menu_labels[1] if not self.ptt_enabled else ptt_off_label
            exit_label = self.menu_labels[2]
        else:  # pragma: no cover
            ptt_label, exit_label = ptt_on_label, "종료"
        user32.AppendMenuW(menu, 0, 1, open_label)
        user32.AppendMenuW(menu, 0, 2, ptt_label)
        user32.AppendMenuW(menu, 0x800, 0, None)  # MF_SEPARATOR
        user32.AppendMenuW(menu, 0, 3, exit_label)
        pt = wintypes.POINT()
        user32.GetCursorPos(self._ctypes_ptr(pt))
        user32.SetForegroundWindow(hwnd)
        cmd = int(user32.TrackPopupMenu(menu, 0x0100 | 0x0002, int(pt.x), int(pt.y), 0, hwnd, None))
        user32.PostMessageW(hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)
        if cmd == 1 and self.on_open:
            self.on_open()
        elif cmd == 2 and self.on_toggle_ptt:
            self.on_toggle_ptt(not self.ptt_enabled)
        elif cmd == 3 and self.on_exit:
            self.on_exit()

    @staticmethod
    def _ctypes_ptr(obj):
        import ctypes
        return ctypes.byref(obj)


__all__ = ["close_action", "TrayIcon"]
