"""전역 단축키 검증과 Windows 저수준 훅(키보드·마우스).

- 허용: 마우스 측면/가운데 버튼, Ctrl 또는 Shift + 키 하나.
- 차단: 단독 알파벳/키, Alt·Win 조합, Windows 기본 단축키(Ctrl+C/V/X/Z/Y/S/A/F/P/N/O/T/W/L/R,
  Ctrl+Shift+Esc 등).
- 훅은 창이 숨김/최소화/트레이여도 동작한다(관리자 권한 앱 위에서는 Windows 정책상 전달 안 됨).
- 훅 콜백에서는 가벼운 콜백만 부르고 무거운 일은 호출한 쪽이 스레드로 넘긴다.
"""

from __future__ import annotations

import sys
import threading

from . import keynames

IS_WINDOWS = sys.platform == "win32"
MOUSE_HOTKEYS = {
    "mouse:x1": "마우스 뒤로 버튼",
    "mouse:x2": "마우스 앞으로 버튼",
    "mouse:middle": "마우스 가운데 버튼",
}
_BLOCKED = {
    *(f"ctrl+{c}" for c in "cvxzy safpnotwlr".replace(" ", "")),
    "ctrl+shift+esc", "ctrl+shift+t", "ctrl+shift+n", "ctrl+shift+w", "ctrl+shift+s",
    "ctrl+shift+q", "ctrl+shift+e", "ctrl+shift+o", "ctrl+shift+c", "ctrl+shift+i", "ctrl+shift+j",
    "shift+delete", "ctrl+shift+delete", "ctrl+shift+tab",
}


def validate_hotkey(raw: str) -> dict:
    """단축키 문자열을 검사·정규화한다. {'ok', 'hotkey', 'display', 'tokens'} 또는 {'ok': False, 'message'}."""
    text = str(raw or "").strip().lower()
    if not text:
        return {"ok": False, "message": "단축키를 먼저 정해 주세요."}
    if text in MOUSE_HOTKEYS:
        return {"ok": True, "hotkey": text, "display": MOUSE_HOTKEYS[text], "tokens": []}
    if text.startswith("mouse:"):
        return {"ok": False, "message": "마우스 왼쪽·오른쪽 버튼은 일상 동작과 겹쳐서 쓸 수 없어요. 마우스 측면 버튼이나 가운데 버튼을 눌러 주세요."}
    tokens = keynames.parse_combo(text)
    if not tokens:
        return {"ok": False, "message": "Ctrl 또는 Shift와 키 하나를 함께 눌러 주세요. 예: Ctrl+Space, Shift+F9, 마우스 측면 버튼"}
    if "alt" in tokens or "win" in tokens:
        return {"ok": False, "message": "Ctrl 또는 Shift 조합만 쓸 수 있어요. 예: Ctrl+Space, Shift+F9"}
    mods = [t for t in tokens if t in ("ctrl", "shift")]
    main = [t for t in tokens if t not in ("ctrl", "shift", "alt", "win")]
    if not (("ctrl" in mods) or ("shift" in mods)) or not main:
        return {"ok": False, "message": "알파벳 단독 같은 키는 일상에서 잘 눌려서 쓸 수 없어요. Ctrl이나 Shift를 함께 눌러 주세요. 예: Ctrl+Space, Shift+F9"}
    if len(main) != 1:
        return {"ok": False, "message": "키 하나와 Ctrl/Shift 조합만 정할 수 있어요."}
    main_key = main[0]
    if main_key in ("ctrl", "shift", "alt", "win"):
        return {"ok": False, "message": "Ctrl 또는 Shift와 키 하나를 함께 눌러 주세요."}
    normalized = "+".join(mods + main)
    if normalized in _BLOCKED:
        return {"ok": False, "message": "Windows 기본 단축키와 겹쳐서 쓸 수 없어요. 다른 조합을 눌러 주세요."}
    return {"ok": True, "hotkey": normalized, "display": keynames.display_combo(mods + main), "tokens": mods + main}


class HotkeyMatcher:
    """저장된 단축키 문자열을 키 이벤트/마우스 버튼과 비교한다(순수)."""

    def __init__(self, hotkey: str):
        self.raw = str(hotkey or "").strip().lower()
        res = validate_hotkey(self.raw) if self.raw else {"ok": False}
        self.valid = bool(res.get("ok"))
        self.tokens = list(res.get("tokens") or [])
        self.display = str(res.get("display") or "")
        self.mouse = self.raw if self.raw in MOUSE_HOTKEYS else ""
        self.mods = frozenset(t for t in self.tokens if t in ("ctrl", "shift"))
        main = [t for t in self.tokens if t not in ("ctrl", "shift")]
        self.vk = keynames.vk_for(main[0]) if main else None

    def matches_key(self, vk: int, mods: set[str] | frozenset[str]) -> bool:
        if not self.valid or self.mouse or self.vk is None:
            return False
        have = set(mods)
        if "alt" in have or "win" in have:
            return False
        return int(vk) == int(self.vk) and frozenset(have & {"ctrl", "shift"}) == self.mods

    def matches_mouse(self, button: str) -> bool:
        return bool(self.valid and self.mouse == "mouse:" + str(button or "").lower())


MOUSE_INPUT_MESSAGES = frozenset({0x0201, 0x0202, 0x0204, 0x0205, 0x0207, 0x0208, 0x020B, 0x020C})
# v0.9.0: 누름 상태가 이보다 오래가면 키를 뗀 이벤트를 놓친 것으로 보고 자동 해제한다(녹음 상한 30초 + 여유).
DOWN_MAX_S = 32.0
WM_KEYUP, WM_SYSKEYUP = 0x0101, 0x0105
VK_ESCAPE = 0x1B
# v0.9.0: 수식키 단독 누름/뗌은 사용자 개입(일시정지)으로 보지 않는다. PTT 조합(Shift+Q 등)을 누를 때
# Shift 를 먼저 누르는 것만으로 진행 중인 화면 조작이 멈추던 문제를 막는다.
MODIFIER_VKS = frozenset({0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5})
MOUSE_DOWN_MSGS = frozenset({0x0201, 0x0204, 0x0207, 0x020B})  # 좌/우/가운데/측면 누름
MOUSE_UP_MSGS = frozenset({0x0202, 0x0205, 0x0208, 0x020C})    # 좌/우/가운데/측면 뗌


def mouse_msg_is_user_input(msg: int) -> bool:
    """마우스 메시지가 사용자 개입(일시정지)인지. 단순 이동(0x0200)과 휠(0x020A)은 제외하고 버튼만 본다."""
    return int(msg) in MOUSE_INPUT_MESSAGES


class HookThread:
    """WH_KEYBOARD_LL + WH_MOUSE_LL 를 돌리는 메시지 루프 스레드."""

    def __init__(self, hotkey: str, *, on_down=None, on_up=None, on_user_input=None, on_escape=None):
        self.matcher = HotkeyMatcher(hotkey)
        self.on_down = on_down
        self.on_up = on_up
        self.on_user_input = on_user_input
        self.on_escape = on_escape
        self._thread = None
        self._thread_id = None
        self._ready = threading.Event()
        self._hooks = []
        self._procs = []
        self._down = False
        self._down_at = 0.0
        self.error = ""

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, timeout: float = 3.0) -> bool:
        if not IS_WINDOWS or not self.matcher.valid:
            return False
        if self.running:
            return True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="broccoli-input-hooks")
        self._thread.start()
        self._ready.wait(timeout)
        return self.running and not self.error

    def stop(self) -> None:
        if not IS_WINDOWS or self._thread is None:
            return
        try:
            if self._thread_id:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(int(self._thread_id), 0x0012, 0, 0)  # WM_QUIT
        except Exception:  # noqa: BLE001
            pass
        th = self._thread
        if th.is_alive():
            th.join(1.5)
        self._thread = None
        self._thread_id = None
        self._hooks = []
        self._procs = []

    @staticmethod
    def _mods_down() -> set[str]:
        import ctypes
        user32 = ctypes.windll.user32
        out = set()
        for name, vks in (("ctrl", (0x11,)), ("shift", (0x10,)), ("alt", (0x12,)), ("win", (0x5B, 0x5C))):
            if any(int(user32.GetAsyncKeyState(vk)) & 0x8000 for vk in vks):
                out.add(name)
        return out

    def _safe(self, fn, *args) -> None:
        if fn is None:
            return
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 — 훅 콜백 예외는 Windows 가 훅을 빼지 않게 조용히 넘긴다
            pass

    # ── v0.9.0: 훅 판정 로직을 순수 메서드로 분리(Windows 없이 테스트 가능) ──
    def _reset_stale(self, now: float) -> bool:
        """누름 상태가 너무 오래 남아 있으면(키 뗌 이벤트 유실) 해제한다."""
        if self._down and (now - float(self._down_at or 0.0)) > DOWN_MAX_S:
            self._down = False
            self._down_at = 0.0
            return True
        return False

    def _emit_down(self, now: float) -> None:
        self._down = True
        self._down_at = float(now)
        self._safe(self.on_down)

    def _emit_up(self) -> None:
        was = self._down
        self._down = False
        self._down_at = 0.0
        if was:
            self._safe(self.on_up)

    def _on_key(self, vk: int, is_up: bool, *, injected: bool = False, mods=None, now: float | None = None) -> None:
        """키 이벤트 하나 처리.

        - 누름: 핫키 조합(주 키 + 수식키)이 맞을 때만 PTT 시작.
        - 뗌: 누적 상태(_down)가 있으면 **수식키 상태와 무관하게 주 키 뗌만으로** PTT 종료.
          (Shift 를 먼저 떼는 흔한 습관에서 종료 이벤트가 사라지던 v0.8.6 버그 수정)
        - 핫키로 쓰인 키 이벤트는 사용자 개입(일시정지)으로 보내지 않는다.
        """
        if injected:
            return
        t = float(time.monotonic() if now is None else now)
        vk = int(vk)
        main_vk = int(self.matcher.vk) if self.matcher.vk is not None else None
        if is_up:
            # 뗌은 먼저 처리한다: 32초 넘게 누르고 있다가 뗀 경우에도 종료가 사라지지 않게.
            if self._down and main_vk is not None and vk == main_vk:
                self._emit_up()
                return
            self._reset_stale(t)
            if vk not in MODIFIER_VKS:
                self._safe(self.on_user_input)
            return
        self._reset_stale(t)
        mods_set = set(self._mods_down() if mods is None else mods)
        if self.matcher.matches_key(vk, mods_set):
            if not self._down:
                self._emit_down(t)
            return
        if vk not in MODIFIER_VKS:
            self._safe(self.on_user_input)
        if vk == VK_ESCAPE:
            self._safe(self.on_escape)

    def _on_mouse(self, msg: int, *, injected: bool = False, button: str = "", now: float | None = None) -> None:
        """마우스 버튼 이벤트 하나 처리. 핫키 버튼의 누름/뗌은 수식 상태 없이도 항상 짝이 맞는다."""
        if injected:
            return
        msg_i = int(msg)
        if msg_i not in MOUSE_INPUT_MESSAGES:
            return
        t = float(time.monotonic() if now is None else now)
        btn = str(button or "")
        if btn and self.matcher.matches_mouse(btn):
            if msg_i in MOUSE_DOWN_MSGS:
                self._reset_stale(t)
                if not self._down:
                    self._emit_down(t)
            else:
                self._emit_up()
            return
        self._reset_stale(t)
        self._safe(self.on_user_input)

    def _run(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            LRESULT = ctypes.c_ssize_t
            HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

            class KBDLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                            ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

            class MSLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                            ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

            user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
            user32.CallNextHookEx.restype = LRESULT
            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
            user32.SetWindowsHookExW.restype = wintypes.HHOOK
            user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
            user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

            kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE
            kernel32.GetCurrentThreadId.restype = wintypes.DWORD
            user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
            user32.GetAsyncKeyState.restype = ctypes.c_short
            user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.TranslateMessage.argtypes = [ctypes.c_void_p]
            user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
            hmod = kernel32.GetModuleHandleW(None)

            def kb_proc(n_code, w_param, l_param):
                if n_code >= 0:
                    try:
                        kbd = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                        injected = bool(kbd.flags & 0x10)
                        is_up = int(w_param) in (WM_KEYUP, WM_SYSKEYUP)
                        self._on_key(int(kbd.vkCode), is_up, injected=injected)
                    except Exception:  # noqa: BLE001
                        pass
                return user32.CallNextHookEx(None, n_code, w_param, l_param)

            def ms_proc(n_code, w_param, l_param):
                if n_code >= 0:
                    try:
                        ms = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                        injected = bool(ms.flags & 0x01)
                        msg = int(w_param)
                        button = ""
                        if msg in (0x020B, 0x020C):  # XBUTTONDOWN / UP
                            xbtn = (int(ms.mouseData) >> 16) & 0xFFFF
                            button = "x1" if xbtn == 1 else ("x2" if xbtn == 2 else "")
                        elif msg in (0x0207, 0x0208):  # MBUTTONDOWN / UP
                            button = "middle"
                        self._on_mouse(msg, injected=injected, button=button)
                    except Exception:  # noqa: BLE001
                        pass
                return user32.CallNextHookEx(None, n_code, w_param, l_param)

            kb_ref = HOOKPROC(kb_proc)
            ms_ref = HOOKPROC(ms_proc)
            self._procs = [kb_ref, ms_ref]
            h_kb = user32.SetWindowsHookExW(13, kb_ref, hmod, 0)  # WH_KEYBOARD_LL
            h_ms = user32.SetWindowsHookExW(14, ms_ref, hmod, 0)  # WH_MOUSE_LL
            self._hooks = [h for h in (h_kb, h_ms) if h]
            if not self._hooks:
                self.error = "전역 단축키 훅을 설치하지 못했어요."
                self._ready.set()
                return
            self._thread_id = int(kernel32.GetCurrentThreadId())
            msg = wintypes.MSG()
            self._ready.set()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:  # noqa: BLE001
            self.error = f"전역 단축키 훅 오류: {exc}"
        finally:
            try:
                import ctypes
                for h in self._hooks:
                    ctypes.windll.user32.UnhookWindowsHookEx(h)
            except Exception:  # noqa: BLE001
                pass
            self._ready.set()


__all__ = ["MOUSE_HOTKEYS", "MOUSE_INPUT_MESSAGES", "mouse_msg_is_user_input", "validate_hotkey", "HotkeyMatcher",
           "HookThread", "DOWN_MAX_S", "MODIFIER_VKS"]
