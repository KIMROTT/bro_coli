"""Windows 입력 주입과 앞 창 프로세스 확인 (ctypes, 새 의존성 없음).

즉시 명령 실행과 Drive 모드가 함께 쓴다. 테스트에서는 이 모듈 대신 가짜 백엔드를 주입한다.
"""

from __future__ import annotations

import os
import sys
import time

IS_WINDOWS = sys.platform == "win32"
BROWSER_EXES = frozenset({
    "chrome.exe", "msedge.exe", "whale.exe", "naverwhale.exe", "firefox.exe",
    "brave.exe", "opera.exe", "opera_gx.exe", "vivaldi.exe", "arc.exe",
})

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                     ctypes.POINTER(wintypes.DWORD)]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

INPUT_KEYBOARD = 1
INPUT_MOUSE = 0
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79


def _mod_vk(name: str) -> int:
    from .keynames import vk_for
    return int(vk_for(name) or 0)


_last_self_input = 0.0


def note_self_input(now: float | None = None) -> None:
    """v0.9.3: 앱이 직접 보낸 입력 시각을 기록한다(저수준 훅 지연 콜백 오인 방지)."""
    global _last_self_input
    _last_self_input = float(time.monotonic() if now is None else now)


def recent_self_input(window: float = 0.5, now: float | None = None) -> bool:
    """방금 이 앱이 SendInput 으로 보낸 입력이 있는지."""
    t = float(time.monotonic() if now is None else now)
    return _last_self_input > 0.0 and 0.0 <= (t - _last_self_input) <= float(window)


def _send(inputs: list) -> int:
    if not IS_WINDOWS or not inputs:
        return 0
    note_self_input()
    arr = (INPUT * len(inputs))(*inputs)
    return int(user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT)))


def foreground_process_name() -> str:
    """앞 창의 실행 파일 이름(소문자). 못 구하면 빈 문자열."""
    if not IS_WINDOWS:
        return ""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return ""
            return os.path.basename(buf.value).lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001
        return ""


def foreground_window_title() -> str:
    """앞 창의 제목(탭 제목 포함). 못 구하면 빈 문자열."""
    if not IS_WINDOWS:
        return ""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        n = int(user32.GetWindowTextLengthW(hwnd) or 0)
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 2)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        return str(buf.value or "").strip()[:300]
    except Exception:  # noqa: BLE001
        return ""


def foreground_info() -> dict:
    """앞 창 정보 — {process, title}. Drive 가 실제 열린 화면을 검증할 때 쓴다."""
    return {"process": foreground_process_name(), "title": foreground_window_title()}


def foreground_kind(process_name: str | None = None) -> str:
    """"browser" | "explorer" | "other"."""
    name = (foreground_process_name() if process_name is None else process_name).strip().lower()
    if name in BROWSER_EXES:
        return "browser"
    if name == "explorer.exe":
        return "explorer"
    return "other"


KEY_DELAY_S = 0.012  # 수식키와 본키 사이 짧은 간격. Win+R 같은 Windows 셸 단축키는 한 번의 SendInput 으로는 먹지 않는다.


def _key_input(vk: int, *, up: bool = False):
    flags = KEYEVENTF_KEYUP if up else 0
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(int(vk), 0, flags, 0, 0)))


def send_keys(tokens: list[str], *, repeat: int = 1) -> int:
    """키 조합을 실제 키보드 입력으로 보낸다. 예: ['ctrl','shift','s'].

    v0.8.2: Win+R·Win+D·Win+Shift+Right 같은 Windows 셸 단축키가 동작하도록
    수식키 keydown → (짧은 대기) → 본키 down/up → 수식키 keyup 을 개별 SendInput 으로 보낸다.
    """
    from .keynames import vk_for
    vks = [vk_for(t) for t in (tokens or [])]
    if not vks or any(v is None for v in vks):
        raise ValueError("알 수 없는 키가 들어 있어요.")
    mods = [v for t, v in zip(tokens, vks) if t in ("ctrl", "shift", "alt", "win")]
    main = [v for t, v in zip(tokens, vks) if t not in ("ctrl", "shift", "alt", "win")]
    sent = 0
    for _ in range(max(1, min(int(repeat or 1), 20))):
        for v in mods:
            sent += _send([_key_input(v)])
            time.sleep(KEY_DELAY_S)
        for v in main:
            sent += _send([_key_input(v)])
            time.sleep(KEY_DELAY_S)
            sent += _send([_key_input(v, up=True)])
        for v in reversed(mods):
            sent += _send([_key_input(v, up=True)])
            time.sleep(KEY_DELAY_S * 0.5)
    return sent


def send_vk(vk: int, *, repeat: int = 1) -> int:
    if not vk:
        return 0
    sent = 0
    for _ in range(max(1, min(int(repeat or 1), 20))):
        down = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(int(vk), 0, 0, 0, 0)))
        up = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(int(vk), 0, KEYEVENTF_KEYUP, 0, 0)))
        sent += _send([down, up])
    return sent


def type_text(text: str) -> int:
    """유니코드 문자를 그대로 입력한다(한글 포함)."""
    sent = 0
    for ch in str(text or ""):
        data = ch.encode("utf-16-le")
        for i in range(0, len(data), 2):
            unit = int.from_bytes(data[i:i + 2], "little")
            down = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0)))
            up = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)))
            sent += _send([down, up])
    return sent


def screen_rect() -> tuple[int, int, int, int]:
    """가상 화면 (left, top, width, height)."""
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)
    return (int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN)), int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN)),
            int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)), int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)))


def cursor_pos() -> tuple[int, int]:
    if not IS_WINDOWS:
        return (0, 0)
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return (int(pt.x), int(pt.y))


def foreground_rect() -> tuple[int, int, int, int] | None:
    """앞 창의 화면 좌표 (left, top, right, bottom). 못 구하면 None."""
    if not IS_WINDOWS:
        return None
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        if rect.right <= rect.left or rect.bottom <= rect.top:
            return None
        return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    except Exception:  # noqa: BLE001
        return None


def mouse_move(x: int, y: int) -> int:
    if not IS_WINDOWS:
        return 0
    left, top, width, height = screen_rect()
    if width <= 1 or height <= 1:
        return 0
    nx = int(round((int(x) - left) * 65535 / (width - 1)))
    ny = int(round((int(y) - top) * 65535 / (height - 1)))
    nx = max(0, min(65535, nx))
    ny = max(0, min(65535, ny))
    item = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(nx, ny, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 0, 0)))
    return _send([item])


def mouse_click(button: str = "left", double: bool = False, x: int | None = None, y: int | None = None) -> int:
    if not IS_WINDOWS:
        return 0
    if x is not None and y is not None:
        mouse_move(int(x), int(y))
    btn = str(button or "left").lower()
    down_flag, up_flag = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
        "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
    }.get(btn, (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP))
    sent = 0
    for _ in range(2 if double else 1):
        down = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(0, 0, 0, down_flag, 0, 0)))
        up = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(0, 0, 0, up_flag, 0, 0)))
        sent += _send([down, up])
    return sent


def mouse_wheel(notches: int) -> int:
    """양수 = 위로, 음수 = 아래로. 한 칸=120."""
    if not IS_WINDOWS:
        return 0
    delta = int(notches) * 120
    if delta == 0:
        return 0
    item = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(0, 0, ctypes.c_uint32(delta & 0xFFFFFFFF).value,
                                                               MOUSEEVENTF_WHEEL, 0, 0)))
    return _send([item])


def mouse_drag(x1: int, y1: int, x2: int, y2: int, button: str = "left", steps: int = 12) -> int:
    """누른 채 끌기. 화면에 보이도록 여러 단계로 움직인다."""
    import time as _time
    if not IS_WINDOWS:
        return 0
    btn = str(button or "left").lower()
    down_flag, up_flag = {
        "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
        "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    }.get(btn, (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP))
    mouse_move(int(x1), int(y1))
    _time.sleep(0.03)
    sent = _send([INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(0, 0, 0, down_flag, 0, 0)))])
    try:
        n = max(2, min(int(steps or 12), 40))
        for i in range(1, n + 1):
            mouse_move(int(round(x1 + (x2 - x1) * i / n)), int(round(y1 + (y2 - y1) * i / n)))
            _time.sleep(0.012)
    finally:
        sent += _send([INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(0, 0, 0, up_flag, 0, 0)))])
    return sent


__all__ = [
    "IS_WINDOWS", "BROWSER_EXES", "KEY_DELAY_S", "foreground_process_name", "foreground_window_title",
    "foreground_info", "foreground_kind",
    "send_keys", "send_vk", "type_text", "screen_rect", "cursor_pos", "foreground_rect",
    "mouse_move", "mouse_click", "mouse_wheel", "mouse_drag",
]
