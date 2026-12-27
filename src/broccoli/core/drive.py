"""화면 조작(Drive)과 즉시 명령 실행기.

- LocalExecutor: freefall 동작을 실제 키보드·마우스로 실행한다.
- DriveController: AI 화면 조작용 안전 상태(스크린샷 직후에만 1회 조작, 사용자 입력 일시정지,
  Esc 2회 정지, 화면 전송 배지)를 들고 있다.
- 테스트는 backend·capture·overlay 를 가짜로 바꿔 넣는다.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import threading
import time

from . import keynames, win_input
from .korean import to_hae
from .leases import LeaseBusyError as _LeaseBusyError, LeaseManager as _LeaseManager

SHOT_MAX_AGE_S = 20.0
SHOT_DIFF_LIMIT = 18.0   # 0~255 평균 차이. 이보다 크면 화면이 바뀐 것으로 본다
SHOT_DEDUPE_S = 2.5      # 조작 없는 같은 화면 재캡처를 새 이미지 없이 안내하는 시간
FP_SIZE = (32, 18)
WEBP_QUALITY = 80
WEBP_METHOD = 6
FULL_PNG_FAILURE_STREAK = 2   # v0.8.4: 조작 뒤 화면이 이만큼 연속 그대로면 원본 PNG 로 재시도
SHOT_ACTION_CHAIN_LIMIT = 3   # v0.9.3: 캡처 1장으로 키·문자 입력을 연속 3동작까지 허용
IMAGE_FORMATS = ("auto", "webp", "png")
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

# v0.8.6 보안 H-1: 키·텍스트 입력을 막아야 하는 앞 창 프로세스(실행 창·터미널·스크립트 호스트).
FORBIDDEN_INPUT_PROCS = frozenset({
    "cmd.exe", "powershell.exe", "pwsh.exe", "powershell_ise.exe", "wt.exe", "windowsterminal.exe",
    "conhost.exe", "wscript.exe", "cscript.exe", "mshta.exe", "regedit.exe", "reg.exe", "wmic.exe",
})
# explorer.exe 는 파일 탐색기 조작에 필요하므로'실행' 창일 때만 막는다.
RUN_DIALOG_TITLES = ("실행", "run")
VERIFY_FAIL_LIMIT = 2  # v0.8.6: 연속 2회 대상 불일치면 멈춘다
GRID_DIVISIONS = 10
# v0.9.0: 제목만으로 확인할 수 없는 경우(matched=None)를 구분하기 위한 목록.
_BROWSER_SUFFIX_RE = re.compile(
    r"\s+[-–—|]\s+(?:google\s+chrome|chrome|microsoft\s*[\u200b]?\s*edge|microsoft\s+edge|naver\s+whale|whale|"
    r"firefox|brave|opera(?:\s+gx)?|vivaldi|arc)\s*$", re.I)
_GENERIC_TITLES = frozenset({
    "youtube", "google", "google 검색", "gmail", "지메일", "naver", "네이버", "새 탭", "new tab",
    "bing", "다음", "daum", "chatgpt", "github", "깃허브", "chromium", "시작 페이지", "start page",
})

_overlay_sink = None


def set_overlay_sink(fn) -> None:
    """말풍선 오버레이 콜백 설정(voice/overlay 가 연결). None 이면 표시만 안 한다."""
    global _overlay_sink
    _overlay_sink = fn


def _overlay(text: str, *, badge: bool = False) -> None:
    fn = _overlay_sink
    if fn is None:
        return
    try:
        fn(text, badge=badge)
    except Exception:  # noqa: BLE001 — 오버레이 실패가 조작을 막지 않는다
        pass


class DriveGuardError(RuntimeError):
    """안전 가드에 걸렸을 때. kind: shot | changed | paused | stopped | args | foreground | busy."""

    def __init__(self, message: str, kind: str = "shot"):
        super().__init__(message)
        self.message = message
        self.kind = kind


class DriveBusyError(RuntimeError):
    """다른 대화/세션이 PC(마이크·화면)를 점유 중일 때."""

    def __init__(self, message: str, owner: dict | None = None):
        super().__init__(message)
        self.message = message
        self.owner = dict(owner or {})


# ── v0.9.0: PC 전역 단일 락 → leases.LeaseManager (만료·연장 포함) ───────────
_pc_leases = _LeaseManager()


def acquire_pc_lock(owner: str, *, session_id: str = "", kind: str = "drive", force: bool = False,
                    scope: str | None = None, ttl: float | None = None) -> dict:
    """PC 점유권을 잡는다. 다른 작업이 잡고 있으면 force=True 일 때만 빼앗는다."""
    token = str(owner or "").strip()
    if not token:
        raise ValueError("owner is required")
    sc = str(scope or ("audio" if str(kind or "") == "mic" else "desktop"))
    try:
        return _pc_leases.acquire(token, session_id=session_id, kind=kind, scope=sc, force=force, ttl=ttl)
    except _LeaseBusyError as exc:
        raise DriveBusyError(exc.message, exc.owner) from None


def release_pc_lock(owner: str | None = None) -> None:
    """점유권을 푼다. owner 를 주면 그 작업이 소유중일 때만 푼다."""
    _pc_leases.release(owner)


def pc_lock_owner() -> dict:
    return _pc_leases.owner()


def pc_lock_held_by(owner: str) -> bool:
    return _pc_leases.held_by(owner)


def renew_pc_lock(owner: str, ttl: float | None = None) -> bool:
    """작업이 살아 있음을 알려 만료를 연장한다(도구 실행·단계마다 호출)."""
    return _pc_leases.renew(owner, ttl=ttl)


def sweep_pc_lock() -> dict | None:
    """만료된 점유권을 회수한다. 회수된 리스(딕셔너리)를 돌려주거나 None."""
    return _pc_leases.sweep()


# ── v0.8.6: 글자 매칭(한글 오인식 1글자 허용) ─────────────────────────────────
def normalize_match_text(text) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "", str(text or "").casefold())


def _one_edit_apart(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = diff = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        diff += 1
        if diff > 1:
            return False
        if len(a) == len(b):
            i += 1
        j += 1
    return True


def fuzzy_text_match(want: str, cand: str) -> bool:
    """요청 문구가 실제 화면/제목에 있는지 — 부분 일치 + 길이 3 이상은 1글자 오인식(근황↔근왕) 허용."""
    w = normalize_match_text(want)
    c = normalize_match_text(cand)
    if not w or not c:
        return False
    if w in c or c in w:
        return True
    # 짧은 말(근황↔근왕)도 1글자 오인식은 같은 대상으로 본다.
    if len(w) >= 2 and abs(len(w) - len(c)) <= 1 and _one_edit_apart(w, c):
        return True
    # 공백으로 나눈 실제 단어 단위로도 확인(제목이 길 때 '세계는 요지경 40:17' 같은 요청)
    tokens = [t for t in (normalize_match_text(x) for x in re.split(r"\s+", str(want or "").strip()))
              if len(t) >= 2 and not re.fullmatch(r"\d+", t)]
    if not tokens:
        return False
    for tok in tokens:
        if len(tok) >= 2 and len(c) >= len(tok):
            windows = {c[i:i + len(tok)] for i in range(0, len(c) - len(tok) + 1)}
            if any(_one_edit_apart(tok, win) for win in windows):
                continue
        if tok not in c:
            return False
    return True


def foreground_info_fn() -> dict:
    try:
        return win_input.foreground_info()
    except Exception:  # noqa: BLE001
        return {"process": "", "title": ""}


def forbidden_input_foreground(info: dict | None = None) -> str:
    """앞 창이 실행 창·터미널·스크립트 호스트면 그 이름을, 아니면 빈 문자열."""
    info = info if isinstance(info, dict) else foreground_info_fn()
    proc = str(info.get("process") or "").strip().lower()
    title = str(info.get("title") or "").strip().lower()
    if proc in FORBIDDEN_INPUT_PROCS:
        return proc
    if proc == "explorer.exe" and (title in RUN_DIALOG_TITLES or title.startswith(("실행 ", "run "))):
        return "실행 창"
    if "관리자:" in title and proc in ("cmd.exe", "powershell.exe", "pwsh.exe", "wt.exe"):
        return proc
    return ""


def _default_capture(target: str = "screen"):
    from PIL import ImageGrab

    if target == "window":
        rect = win_input.foreground_rect()
        if rect:
            try:
                return ImageGrab.grab(bbox=rect)
            except Exception:  # noqa: BLE001
                pass
    return ImageGrab.grab()


def _fingerprint(img) -> list[float]:
    small = img.convert("L").resize(FP_SIZE)
    return [float(v) for v in small.getdata()]


def _fp_diff(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 255.0
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def _open_target(kind: str, target: str) -> None:
    kind = str(kind or "app").lower()
    target = str(target or "").strip()
    if not target:
        raise DriveGuardError("열 대상이 비어 있어요.", "args")
    if kind == "url":
        if not target.lower().startswith(("http://", "https://")):
            raise DriveGuardError("http 또는 https 주소만 열 수 있어요.", "args")
        import webbrowser
        webbrowser.open(target)
        return
    if kind == "folder":
        base = os.path.expanduser("~")
        paths = {"downloads": os.path.join(base, "Downloads"), "desktop": os.path.join(base, "Desktop"),
                 "documents": os.path.join(base, "Documents"), "pictures": os.path.join(base, "Pictures"),
                 "videos": os.path.join(base, "Videos"), "music": os.path.join(base, "Music")}
        dest = paths.get(target)
        if not dest:
            raise DriveGuardError("모르는 폴더예요.", "args")
        os.startfile(dest)  # noqa: S606 — Windows 전용
        return
    if kind == "shell":
        if target not in ("ms-settings:", "explorer.exe"):
            raise DriveGuardError("허용되지 않은 셸 대상이에요.", "args")
        os.startfile(target)  # noqa: S606
        return
    # app: 실행 파일 이름만 허용(경로·인자 금지)
    allowed = {"notepad.exe", "calc.exe", "mspaint.exe", "chrome.exe", "msedge.exe", "firefox.exe",
               "winword.exe", "excel.exe", "explorer.exe", "osk.exe", "magnify.exe",
               "kakaotalk.exe", "discord.exe", "slack.exe", "notion.exe", "spotify.exe", "code.exe",
               "powerpnt.exe", "hwp.exe", "cmd.exe"}
    if target.lower() not in allowed:
        raise DriveGuardError("허용 목록에 없는 앱이에요.", "args")
    try:
        subprocess.Popen([target], shell=False, creationflags=CREATE_NO_WINDOW)
    except OSError:
        try:
            os.startfile(target)  # noqa: S606 — PATH/레지스트리 연결로 열기
        except OSError:
            raise DriveGuardError(f"{target} 앱을 찾지 못했어요. 설치되어 있는지 확인해 주세요.", "args") from None


def _run_shell(cmd_id: str) -> None:
    cmd_id = str(cmd_id or "")
    if cmd_id == "magnifier_close":
        subprocess.Popen(["taskkill", "/IM", "magnify.exe", "/F"], shell=False, creationflags=CREATE_NO_WINDOW)
        return
    if cmd_id in ("brightness_up", "brightness_down"):
        delta = 10 if cmd_id == "brightness_up" else -10
        ps = (
            "$b=(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness;"
            f"$t=[Math]::Max(0,[Math]::Min(100,$b+({delta})));"
            "Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods |"
            "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=1;Brightness=$t}"
        )
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         shell=False, creationflags=CREATE_NO_WINDOW)
        return
    raise DriveGuardError("허용되지 않은 시스템 동작이에요.", "args")


class LocalExecutor:
    """freefall 동작 하나를 실제 입력으로 실행한다."""

    def __init__(self, backend=None, opener=None, shell_runner=None):
        self.backend = backend or win_input
        self.opener = opener or _open_target
        self.shell_runner = shell_runner or _run_shell
        self.history: list[dict] = []

    def execute(self, action: dict) -> str:
        kind = str(action.get("kind") or "")
        args = action.get("args") or {}
        if kind == "keys":
            self.backend.send_keys(list(args.get("tokens") or []), repeat=int(args.get("repeat") or 1))
        elif kind == "vk":
            self.backend.send_vk(int(args.get("vk") or 0), repeat=int(args.get("repeat") or 1))
        elif kind == "scroll":
            direction = args.get("direction", "down")
            mode = args.get("mode", "notches")
            amount = int(args.get("amount") or 1)
            sign = -1 if direction == "down" else 1
            if mode == "page":
                self.backend.send_keys(["pagedown" if direction == "down" else "pageup"], repeat=max(1, amount))
            elif mode == "half":
                self.backend.mouse_wheel(sign * 5)
            elif mode == "lines":
                self.backend.mouse_wheel(sign * max(1, (amount + 2) // 3))
            else:
                self.backend.mouse_wheel(sign * max(1, amount))
        elif kind == "click":
            self.backend.mouse_click(button=args.get("button", "left"), double=bool(args.get("double")))
        elif kind == "type":
            self.backend.type_text(str(args.get("text") or ""))
        elif kind == "open":
            self.opener(str(args.get("kind") or "app"), str(args.get("target") or ""))
        elif kind == "open_tab":
            # v0.8.3: 브라우저 탭에서 사이트 열기 — 주소창 마우스 탐색 대신 Ctrl+T → URL → Enter,
            # 브라우저가 앞에 없으면 기본 브라우저 URL 열기로 바로 연다.
            url = str(args.get("url") or "").strip()
            if not url.lower().startswith(("http://", "https://")):
                raise DriveGuardError("http 또는 https 주소만 열 수 있어요.", "args")
            fg_fn = getattr(self.backend, "foreground_kind", None)
            try:
                fg = str(fg_fn() or "other") if callable(fg_fn) else "other"
            except Exception:  # noqa: BLE001
                fg = "other"
            if fg == "browser":
                self.backend.send_keys(["ctrl", "t"])
                if hasattr(time, "sleep"):
                    time.sleep(0.25)
                self.backend.type_text(url)
                if hasattr(time, "sleep"):
                    time.sleep(0.1)
                self.backend.send_keys(["enter"])
            else:
                self.opener("url", url)
        elif kind == "address_input":
            # v0.8.4: 브라우저 포커스를 확인한 뒤 Ctrl+L → 텍스트 입력 → Enter (좌표 클릭 없음).
            text = str(args.get("text") or "").strip()
            if not text:
                raise DriveGuardError("주소창에 입력할 내용이 없어요.", "args")
            fg_fn = getattr(self.backend, "foreground_kind", None)
            try:
                fg = str(fg_fn() or "other") if callable(fg_fn) else "other"
            except Exception:  # noqa: BLE001
                fg = "other"
            if fg != "browser":
                raise DriveGuardError("브라우저 창이 앞에 있을 때만 주소창에 입력할 수 있어요.", "guard")
            self.backend.send_keys(["ctrl", "l"])
            if hasattr(time, "sleep"):
                time.sleep(0.15)
            self.backend.type_text(text)
            if hasattr(time, "sleep"):
                time.sleep(0.05)
            self.backend.send_keys(["enter"])
        elif kind == "shell":
            self.shell_runner(str(args.get("cmd") or ""))
        else:
            raise DriveGuardError("실행할 수 없는 동작이에요.", "args")
        self.history.append({"id": action.get("id"), "kind": kind})
        return to_hae(str(action.get("result") or "실행했습니다"))


def _draw_grid_overlay(img):
    """v0.8.6: 1000×1000 정규화 좌표를 읽기 쉽게 10칸 격자와 눈금(0~1000)을 그린다."""
    from PIL import ImageDraw

    base = img.convert("RGB")
    draw = ImageDraw.Draw(base, "RGBA")
    w, h = base.size
    line = (255, 60, 60, 110)
    for i in range(GRID_DIVISIONS + 1):
        frac = i / GRID_DIVISIONS
        x = int(round(frac * w))
        y = int(round(frac * h))
        draw.line([(x, 0), (x, h)], fill=line, width=1)
        draw.line([(0, y), (w, y)], fill=line, width=1)
    for i in range(GRID_DIVISIONS + 1):
        frac = i / GRID_DIVISIONS
        label = str(int(round(frac * 1000)))
        x = min(max(0, int(round(frac * w)) - 12), max(0, w - 30))
        y = min(max(0, int(round(frac * h)) - 12), max(0, h - 14))
        for tx, ty in ((x, 2), (2, y)):
            draw.rectangle([tx - 2, ty - 1, tx + 26, ty + 13], fill=(0, 0, 0, 160))
            draw.text((tx, ty), label, fill=(255, 255, 255))
    return base


def _strip_browser_suffix(title: str) -> str:
    """'제목 - Google Chrome' 같은 브라우저 꼬리를 떼어 실제 문서 제목만 남긴다."""
    text = str(title or "").strip()
    return _BROWSER_SUFFIX_RE.sub("", text).strip()


def _is_generic_title(core: str) -> bool:
    """사이트 이름만 있는 제목('YouTube', '새 탭')은 화면 대상 판단 근거가 약하다."""
    c = str(core or "").strip().casefold()
    return (not c) or c in _GENERIC_TITLES or len(c) < 2


def _is_browser_process(proc: str) -> bool:
    p = str(proc or "").strip().lower()
    return p in win_input.BROWSER_EXES


def _short(text, n: int = 80) -> str:
    return str(text or "").strip()[:n]


class DriveController:
    """AI 화면 조작 상태 + 화면 캡처 가드."""

    def __init__(self, *, backend=None, capture=None, now_fn=time.monotonic,
                 screen_size_fn=None):
        self.backend = backend or win_input
        self.capture = capture or _default_capture
        self.now = now_fn or time.monotonic
        self.screen_size_fn = screen_size_fn or getattr(self.backend, "screen_rect", None)
        self.drive_running = False
        self.paused = False
        self.stopped = False
        self.badge = False
        self.last_shot: dict | None = None
        self.action_since_shot = False
        self.action_chain_kind = ""
        self.action_chain_count = 0
        self.failure_streak = 0
        self.verify_streak = 0
        self.last_verify: dict | None = None
        self.foreground_fn = None  # None 이면 실제 입력(win_input 백엔드)일 때만 앞 창을 읽는다(테스트 가짜 백엔드는 가드 생략)
        self.uia_elements_fn = None  # 테스트에서 주입. None 이면 win_uia.list_elements
        self.owner_run_id = ""
        self.log: list[str] = []
        self._esc_times: list[float] = []
        self._lock = threading.Lock()

    # ── 실행 경계 ──
    def start_drive_run(self) -> None:
        try:
            from . import overlay as _ov
            _ov.set_hint(_ov.ESC_HINT)
        except Exception:  # noqa: BLE001
            pass
        with self._lock:
            self.drive_running = True
            self.paused = False
            self.stopped = False
            self.last_shot = None
            self.action_since_shot = True
            self.action_chain_kind = ""
            self.action_chain_count = 0
            self.failure_streak = 0
            self.verify_streak = 0
            self.last_verify = None
            self._esc_times = []

    def end_drive_run(self) -> None:
        try:
            from . import overlay as _ov
            _ov.set_hint("")
        except Exception:  # noqa: BLE001
            pass
        with self._lock:
            self.drive_running = False
            self.paused = False
            self.action_since_shot = True
            self.action_chain_kind = ""
            self.action_chain_count = 0
        self.clear_badge()

    def reset(self) -> None:
        try:
            from . import overlay as _ov
            _ov.set_hint("")
        except Exception:  # noqa: BLE001
            pass
        with self._lock:
            self.drive_running = False
            self.paused = False
            self.stopped = False
            self.last_shot = None
            self.action_since_shot = True
            self.action_chain_kind = ""
            self.action_chain_count = 0
            self.failure_streak = 0
            self.verify_streak = 0
            self.last_verify = None
            self._esc_times = []
            self.badge = False
        try:
            from . import overlay as _ov
            _ov.clear_badge()
        except Exception:  # noqa: BLE001
            pass

    # ── 안전장치 ──
    def note_user_input(self) -> bool:
        """실제 사용자 입력(주입 아님)이 들어오면 진행 중인 조작을 멈춘다."""
        # v0.9.3: 방금 보낸 자체 입력(SendInput)의 저수준 훅 콜백이 늦게 도착해도 일시정지하지 않는다.
        try:
            if self.backend is win_input and win_input.recent_self_input(0.5):
                return False
        except Exception:  # noqa: BLE001
            pass
        with self._lock:
            if not self.drive_running or self.stopped:
                return False
            if self.paused:
                return True
            self.paused = True
        self.log.append("user_pause")
        _overlay("사용자 입력을 감지해 멈췄어요")
        return True

    def note_escape(self, now: float | None = None) -> bool:
        """Esc 2회(1초 이내) → 긴급 정지."""
        t = self.now() if now is None else float(now)
        with self._lock:
            self._esc_times = [x for x in self._esc_times if t - x <= 1.0]
            self._esc_times.append(t)
            if len(self._esc_times) >= 2:
                self.stopped = True
                self.paused = True
                self._esc_times = []
                hit = True
            else:
                hit = False
        if hit:
            self.log.append("emergency_stop")
            _overlay("긴급 정지했어요")
        return hit

    def _check_alive(self) -> None:
        if self.stopped:
            raise DriveGuardError("긴급 정지 상태예요. 다음 음성 명령으로 다시 시작해 주세요.", "stopped")
        if self.paused:
            raise DriveGuardError("사용자 입력을 감지해 멈췄어요. 다음 음성 명령으로 다시 시작해 주세요.", "paused")

    # ── 화면 캡처 ──
    def _grab(self, target: str):
        return self.capture(target)

    def _grab_fp(self, target: str) -> list[float]:
        return _fingerprint(self._grab(target))

    def _capture_origin(self, target: str, orig_w: int, orig_h: int) -> tuple[int, int]:
        """캡처 이미지의 왼쪽 위가 화면 어디인지 구한다(창 캡처는 앞 창 사각형 원점)."""
        if target == "window":
            try:
                wr = win_input.foreground_rect()
                if wr and int(wr[2]) == int(orig_w) and int(wr[3]) == int(orig_h):
                    return int(wr[0]), int(wr[1])
            except Exception:  # noqa: BLE001
                pass
        rect = None
        if self.screen_size_fn is not None:
            try:
                rect = self.screen_size_fn()
            except Exception:  # noqa: BLE001
                rect = None
        if rect and len(rect) == 4 and int(rect[2]) == int(orig_w) and int(rect[3]) == int(orig_h):
            return int(rect[0]), int(rect[1])
        return 0, 0

    def take_screenshot(self, target: str = "screen", max_width: int = 1600, *,
                        fmt: str = "auto", allow_webp: bool = True, grid: bool = False) -> dict:
        """화면을 캡처해 WebP(또는 PNG) 바이트와 지문을 돌려준다. 이 직후 한 번만 조작할 수 있다.

        v0.8.4: 기본은 WebP(축소) 전송. 모델이 WebP 미지원이면 PNG 로 폴백하고,
        format="png" 또는 조작 뒤 화면이 연속 그대로면 원본 해상도 PNG 로 다시 보낸다.
        """
        target = "window" if target == "window" else "screen"
        fmt = str(fmt or "auto").strip().lower()
        if fmt not in IMAGE_FORMATS:
            fmt = "auto"
        img = self._grab(target)
        fp = _fingerprint(img)
        now = self.now()
        with self._lock:
            prev = dict(self.last_shot) if self.last_shot else None
            prev_used = self.action_since_shot
            prev_image = (prev or {}).get("image") or (prev or {}).get("png")
            if (prev and not prev_used and prev.get("target") == target
                    and now - float(prev.get("time") or 0.0) <= SHOT_DEDUPE_S
                    and _fp_diff(prev.get("fingerprint") or [], fp) <= SHOT_DIFF_LIMIT
                    and prev_image and not (fmt == "png" and prev.get("format") != "png")
                    and not (grid and not prev.get("grid"))):
                # 방금 본 화면과 같으면 새 이미지·첨부 없이 기존 캡처를 유지한다.
                return {"png": prev_image, "image": prev_image,
                        "format": prev.get("format") or "png", "mime": prev.get("mime") or "image/png",
                        "width": int(prev.get("width") or img.size[0]),
                        "height": int(prev.get("height") or img.size[1]),
                        "original_width": int(prev.get("original_width") or img.size[0]),
                        "original_height": int(prev.get("original_height") or img.size[1]),
                        "coord": prev.get("coord"), "target": target,
                        "fingerprint": prev.get("fingerprint") or fp, "unchanged": True,
                        "grid": bool(grid), "foreground": self._foreground()}
            if prev:
                # 화면이 바뀌면 누적 초기화, 조작 뒤 화면이 그대로면 실패 누적(연속 실패 시 원본 PNG 재시도).
                if _fp_diff(prev.get("fingerprint") or [], fp) > SHOT_DIFF_LIMIT:
                    self.failure_streak = 0
                    self.verify_streak = 0  # v0.9.0: 화면이 바뀌면 이전 대상 불일치 기록도 초기화
                elif prev_used:
                    self.failure_streak = int(self.failure_streak or 0) + 1
            force_full_png = fmt == "png" or (fmt == "auto" and self.failure_streak >= FULL_PNG_FAILURE_STREAK)
            use_webp = (not force_full_png) and bool(allow_webp) and fmt != "png"
            self.last_shot = {"time": now, "fingerprint": fp, "target": target}
            self.action_since_shot = False
            self.action_chain_kind = ""
            self.action_chain_count = 0
            self.badge = True
        width, height = img.size
        out_img = img
        if not force_full_png and width > int(max_width or 1600) > 0:
            ratio = int(max_width) / float(width)
            out_img = img.resize((int(max_width), max(1, int(height * ratio))))
        if grid:
            out_img = _draw_grid_overlay(out_img)
        buf = io.BytesIO()
        if use_webp:
            out_img.convert("RGB").save(buf, format="WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
            out_format, mime = "webp", "image/webp"
        else:
            out_img.convert("RGB").save(buf, format="PNG")
            out_format, mime = "png", "image/png"
        _overlay("화면 보는 중", badge=True)
        fg = self._foreground()
        data = buf.getvalue()
        out_w, out_h = int(out_img.size[0]), int(out_img.size[1])
        origin_x, origin_y = self._capture_origin(target, int(width), int(height))
        coord = {"orig_w": int(width), "orig_h": int(height), "out_w": out_w, "out_h": out_h,
                 "origin_x": origin_x, "origin_y": origin_y}
        with self._lock:
            streak = int(self.failure_streak or 0)
            if self.last_shot is not None:
                self.last_shot.update({"png": data, "image": data, "format": out_format, "mime": mime,
                                       "width": out_w, "height": out_h,
                                       "original_width": int(width), "original_height": int(height),
                                       "coord": coord, "failure_streak": streak})
        return {"png": data, "image": data, "format": out_format, "mime": mime,
                "width": out_w, "height": out_h,
                "original_width": int(width), "original_height": int(height),
                "coord": coord, "full_resolution": bool(force_full_png),
                "failure_streak": streak, "target": target, "fingerprint": fp,
                "grid": bool(grid), "foreground": fg}

    def clear_badge(self) -> None:
        with self._lock:
            was = self.badge
            self.badge = False
        if was:
            self.log.append("badge_off")
        # v0.8.3: 컨트롤러 상태만 지우고 끝내면 오버레이의 '화면 보는 중' 배지가 남는다.
        try:
            from . import overlay as _ov
            _ov.clear_badge()
        except Exception:  # noqa: BLE001
            pass

    def require_fresh_shot(self, *, allow_chain: str = "") -> None:
        """가장 최근 스크린샷 직후의 조작인지 확인한다(오래됐거나 바뀐 화면 방지).

        v0.9.3: 클릭은 여전히 캡처 직후 1회만 허용하지만, Ctrl+L→입력→Enter처럼
        키·문자 입력은 같은 캡처로 연속 3동작까지 허용해 불필요한 재캡처 LLM 왕복을 줄인다.
        """
        self._check_alive()
        with self._lock:
            shot = dict(self.last_shot) if self.last_shot else None
            used = self.action_since_shot
            chain_ok = bool(
                allow_chain in ("keys", "type") and used
                and self.action_chain_kind in ("keys", "type")
                and int(self.action_chain_count or 0) < SHOT_ACTION_CHAIN_LIMIT
            )
        # v0.8.6: 다른 대화가 PC 를 점유 중이면 이 실행은 조작할 수 없다.
        owner = pc_lock_owner()
        if owner and self.owner_run_id and owner.get("owner") != self.owner_run_id:
            raise DriveGuardError(
                "다른 대화에서 음성/화면 조작 중이에요. 그 작업을 멈추거나 끝낸 뒤에 다시 시도해 주세요.", "busy")
        if not shot:
            raise DriveGuardError("먼저 drive_screenshot 으로 화면을 캡처한 뒤 조작해 주세요.", "shot")
        if used and not chain_ok:
            raise DriveGuardError("마지막 화면 캡처 뒤에 이미 조작했어요. 화면을 다시 캡처한 뒤 진행해 주세요.", "shot")
        if self.now() - float(shot.get("time") or 0.0) > SHOT_MAX_AGE_S:
            raise DriveGuardError("화면을 캡처한 지 오래됐어요. 화면을 다시 캡처한 뒤 진행해 주세요.", "shot")
        try:
            cur_fp = self._grab_fp(str(shot.get("target") or "screen"))
            diff = _fp_diff(shot.get("fingerprint") or [], cur_fp)
        except Exception:  # noqa: BLE001 — 다시 캡처를 못 하면 순서·나이 검사만으로 진행
            diff = 0.0
        if diff > SHOT_DIFF_LIMIT:
            raise DriveGuardError("화면이 캡처 이후에 바뀌었어요. 화면을 다시 캡처한 뒤 진행해 주세요.", "changed")

    def _mark_action(self, kind: str = "") -> None:
        with self._lock:
            seq_kind = "keys" if kind == "keys" else ("type" if kind == "type" else "")
            if seq_kind and self.action_since_shot and self.action_chain_kind in ("keys", "type"):
                self.action_chain_kind = "keys"
                self.action_chain_count = int(self.action_chain_count or 0) + 1
            else:
                self.action_chain_kind = seq_kind
                self.action_chain_count = 1 if seq_kind else 0
            self.action_since_shot = True

    def _foreground(self) -> dict:
        """앞 창 정보. 가짜 백엔드 테스트에서는 foreground_fn 을 주입한 경우에만 읽는다."""
        fn = self.foreground_fn
        if fn is None:
            if self.backend is not win_input:
                return {"process": "", "title": ""}
            fn = foreground_info_fn
        try:
            info = fn() if callable(fn) else {}
        except Exception:  # noqa: BLE001
            info = {}
        if not isinstance(info, dict):
            info = {}
        out = {"process": str(info.get("process") or ""), "title": str(info.get("title") or "")}
        # v0.9.0: 브라우저 도구·테스트가 주소/탭 정보를 함께 주면 검증 근거로 쓴다.
        if info.get("url"):
            out["url"] = str(info.get("url") or "")
        return out

    def _guard_input_foreground(self) -> None:
        """H-1: 실행 창·터미널·스크립트 호스트가 앞 창이면 키·텍스트 입력을 막는다."""
        who = forbidden_input_foreground(self._foreground())
        if who:
            raise DriveGuardError(
                f"앞 창이 {who} 이라 키·텍스트를 입력하지 않았어요. 터미널·실행 창에는 AI가 입력할 수 없어요.",
                "foreground")

    def _uia_elements(self, text: str, exact: bool = False, timeout: float = 5.0) -> list[dict]:
        fn = self.uia_elements_fn
        if fn is None:
            from . import win_uia
            fn = win_uia.list_elements
        try:
            try:
                items = list(fn(timeout))
            except TypeError:
                items = list(fn())
        except Exception:  # noqa: BLE001
            items = []
        want = str(text or "").strip()
        out: list[dict] = []
        for el in items if isinstance(items, list) else []:
            if not isinstance(el, dict):
                continue
            name = str(el.get("name") or "").strip()
            value = str(el.get("value") or "").strip()
            if not name and not value:
                continue
            # v0.8.6: 창·패널·문서 같은 컨테이너는 글자만 같을 뿐 눌러도 아무 일이 없다.
            # 브라우저 창 제목과 우연히 겹치는 이름(예: 'YouTube - 검색: 빅헤드')을 클릭 대상으로 고르지 않는다.
            ctype = str(el.get("control_type") or "").lower()
            # v0.9.0: 구형 Win32/WinForms 버튼은 UIA 에서 Pane(이름=버튼 글자)으로 보인다.
            # 상주 호스트가 작은 이름 있는 Pane 만 골라 보내므로 그 경우만 허용한다.
            legacy_pane = ctype.endswith("pane") and str(el.get("_via") or "") == "uia_host"
            if any(ctype.endswith(t) for t in NON_INTERACTIVE_UIA) and not legacy_pane:
                continue
            if int(el.get("w") or 0) <= 0 or int(el.get("h") or 0) <= 0:
                continue
            if exact:
                ok = normalize_match_text(name) == normalize_match_text(want) or (
                    bool(value) and normalize_match_text(value) == normalize_match_text(want))
            else:
                ok = fuzzy_text_match(want, name) or (bool(value) and fuzzy_text_match(want, value))
            if ok:
                out.append(el)
        return out

    def find_text(self, text: str, *, click: bool = False, exact: bool = False) -> dict:
        """1순위 텍스트 매칭: UIA 요소를 찾고 click=True 면 그 가운데를 누른다."""
        self._check_alive()
        want = str(text or "").strip()
        if not want:
            raise DriveGuardError("찾을 글자가 비어 있어요.", "args")
        hits = self._uia_elements(want, exact=exact)
        if not hits:
            return {"found": False, "query": want, "count": 0, "candidates": [],
                    "hint": "화면 글자로 찾지 못했어요. 단축키(drive_keys)나 1000 기준 좌표(drive_mouse nx, ny)로 시도하세요."}
        top = sorted(hits, key=lambda e: (abs(int(e.get("w") or 0)) * abs(int(e.get("h") or 0))))[0]
        cx = int(top.get("x") or 0) + int(top.get("w") or 0) // 2
        cy = int(top.get("y") or 0) + int(top.get("h") or 0) // 2
        pats = [str(p) for p in (top.get("patterns") or []) if str(p)]
        out = {"found": True, "query": want, "count": len(hits),
               "matched": str(top.get("name") or top.get("value") or ""),
               "control_type": str(top.get("control_type") or ""), "x": cx, "y": cy,
               "patterns": pats, "via": str(top.get("_via") or "list"),
               "candidates": [{"name": str(e.get("name") or ""), "x": int(e.get("x") or 0) + int(e.get("w") or 0) // 2,
                               "y": int(e.get("y") or 0) + int(e.get("h") or 0) // 2} for e in hits[:5]]}
        if not click:
            return out
        self.require_fresh_shot()
        self._guard_input_foreground()
        # v0.9.0: 상주 UIA 호스트 요소에 동작 패턴(Invoke/Toggle/Select/Expand)이 있으면 좌표 클릭 없이 실행한다.
        action = next((a for a in ("invoke", "toggle", "select", "expand") if a in pats), "")
        if action and str(top.get("_via") or "") == "uia_host" and top.get("_token") is not None:
            try:
                from . import win_uia
                res = win_uia.host_invoke(str(top.get("_token") or ""), int(top.get("_index") or 0), action=action)
            except Exception:  # noqa: BLE001
                res = {"ok": False}
            if isinstance(res, dict) and res.get("ok"):
                self._mark_action("click")
                out.update({"clicked": True, "method": "uia_" + action,
                            "result": to_hae(f"「{out['matched']}」를 실행했습니다")})
                return out
        xi, yi = self._check_point(cx, cy)
        self.backend.mouse_click(button="left", double=False, x=xi, y=yi)
        self._mark_action("click")
        out.update({"clicked": True, "method": "click", "result": to_hae(f"「{out['matched']}」를 눌렀습니다")})
        return out

    def _verify_evidence_texts(self) -> list[str]:
        """확인 근거로 쓸 화면 글자 목록(UI Automation). 실제 백엔드이거나 테스트가 주입했을 때만 읽는다."""
        fn = getattr(self, "verify_evidence_fn", None)
        if fn is None:
            if self.uia_elements_fn is not None:
                fn = self.uia_elements_fn
            elif self.backend is win_input:
                from . import win_uia
                fn = win_uia.list_elements
            else:
                return []
        try:
            try:
                items = list(fn(1.2))
            except TypeError:
                items = list(fn())
        except Exception:  # noqa: BLE001 — 근거 수집 실패는 '확인 불가'로 처리
            return []
        out: list[str] = []
        for el in items if isinstance(items, list) else []:
            if not isinstance(el, dict):
                continue
            for key in ("name", "value"):
                val = str(el.get(key) or "").strip()
                if val:
                    out.append(val[:200])
            if len(out) >= 160:
                break
        return out

    def verify_target(self, expect: str, *, kind: str = "window") -> dict:
        """클릭·입력 뒤 실제 화면이 요청 대상과 맞는지 여러 근거로 확인한다.

        v0.9.0: 제목 하나만 보지 않는다. 창 제목·주소(fg 에 있으면)·UI Automation 글자를 함께 보고
        matched 를 true(맞음) / false(다른 화면임이 분명) / null(제목만으로는 판단 불가)로 돌려준다.
        'YouTube - Chrome' 처럼 사이트 이름만 있는 제목은 판단 근거가 약하므로 null 로 두어
        성공을 거짓 보고하지도, 실패로 단정해 헛클릭을 반복하지도 않게 한다.
        false 가 연속 2회일 때만 멈춘다.
        """
        want = str(expect or "").strip()
        if not want:
            raise DriveGuardError("확인할 대상(expect)이 비어 있어요.", "args")
        fg = self._foreground()
        actual = str(fg.get("title") or "")
        proc = str(fg.get("process") or "")
        url = str(fg.get("url") or "").strip()

        matched_title = bool(actual) and fuzzy_text_match(want, actual)
        search_page = False
        # v0.8.6: 검색 결과 페이지 제목('YouTube - 검색: 빅헤드')은 영상이 열린 것이 아니다.
        if matched_title and "검색" not in want:
            low = actual.casefold()
            if " - 검색" in low or "검색:" in low or "검색 결과" in low:
                matched_title = False
                search_page = True
        matched_url = bool(url) and fuzzy_text_match(want, url)
        matched_text = False
        texts: list[str] = []
        if not matched_title and not matched_url:
            texts = self._verify_evidence_texts()
            matched_text = any(fuzzy_text_match(want, t) for t in texts)

        via = "title" if matched_title else ("url" if matched_url else ("text" if matched_text else ""))
        matched: bool | None = bool(via)
        core = _strip_browser_suffix(actual)
        browser = _is_browser_process(proc)
        if matched is False:
            if search_page:
                matched = False
                verdict_note = "검색 결과 페이지"
            elif actual and (not browser or not _is_generic_title(core)):
                # 제목에 구체적인 문서/영상 이름이 있는데 요청 대상이 아니다
                matched = False
                verdict_note = "다른 화면"
            else:
                # 사이트 이름만 있는 제목이거나 제목 없음 → 제목만으로는 판단할 수 없다
                matched = None
                verdict_note = "제목만으로 확인 불가"

        with self._lock:
            if matched is True:
                self.verify_streak = 0
            elif matched is False:
                self.verify_streak = int(self.verify_streak or 0) + 1
            streak = self.verify_streak
            stopped = False
            if matched is False and streak >= VERIFY_FAIL_LIMIT:
                self.stopped = True
                stopped = True
            self.last_verify = {"expect": want, "actual": actual, "process": proc, "url": url,
                                "matched": matched, "via": via, "streak": streak, "stopped": stopped,
                                "time": self.now()}

        if matched is True:
            msg = f"요청한 화면이 맞아요: 「{_short(actual)}」"
            hint = ""
            verdict_note = {"title": "제목 일치", "url": "주소 일치", "text": "화면 글자 일치"}.get(via, "일치")
        elif matched is None:
            msg = (f"제목만으로는 요청한 화면({want})인지 확인할 수 없어요. 지금 앞 창은 「{_short(actual) or '제목 없음'}」이에요. "
                   "성공이라고 단정하지 말고, 화면 내용(영상 제목·주소·보이는 글자)을 확인하거나 지금 화면을 사용자에게 그대로 알려 주세요.")
            hint = "제목 불일치는 실패가 아닐 수 있어요. 화면을 확인하고 성공을 거짓 보고하지 마세요."
        elif stopped:
            msg = (f"두 번 연속 요청한 화면({want})이 열리지 않아 멈췄어요. 지금 앞 창은 「{_short(actual) or '제목 없음'}」이에요. "
                   "더 이상 클릭하지 말고 사용자에게 이 화면 제목과 함께 실패를 알려 주세요.")
            hint = "여기서 멈추고 다른 시도 없이 결과를 보고하세요."
            _overlay("요청한 화면과 달라 두 번 연속 실패해 멈췄어요")
        else:
            msg = (f"아직 요청한 화면({want})이 아니에요. 지금 앞 창은 「{_short(actual) or '제목 없음'}」이에요. "
                   "화면을 다시 확인해 한 번만 더 시도하고, 또 틀리면 멈춥니다.")
            hint = "한 번 더 확인하세요. 성공을 거짓으로 보고하지 마세요."
        return {"ok": True, "matched": matched, "expect": want, "actual": actual,
                "process": proc, "url": url, "via": via, "verdict": verdict_note,
                "evidence": {"title": actual, "url": url, "text_matches": [t for t in texts if fuzzy_text_match(want, t)][:5]},
                "attempt": streak, "stopped": stopped, "kind": kind, "message": msg, "hint": hint}

    def _check_point(self, x, y) -> tuple[int, int]:
        try:
            xi, yi = int(round(float(x))), int(round(float(y)))
        except (TypeError, ValueError):
            raise DriveGuardError("좌표가 숫자가 아니에요.", "args") from None
        rect = None
        if self.screen_size_fn is not None:
            try:
                rect = self.screen_size_fn()
            except Exception:  # noqa: BLE001
                rect = None
        if rect:
            left, top, width, height = rect
            if xi < left or yi < top or xi >= left + width or yi >= top + height:
                raise DriveGuardError("화면 밖 좌표는 누를 수 없어요.", "args")
        return xi, yi

    def _shot_coord(self) -> dict:
        with self._lock:
            shot = dict(self.last_shot or {})
        coord = shot.get("coord")
        return dict(coord) if isinstance(coord, dict) else {}

    def _map_shot_point(self, x, y) -> tuple[int, int]:
        """스크린샷 픽셀 좌표를 원본 화면 좌표로 되돌린다(축소·창 캡처 원점 보정)."""
        try:
            fx, fy = float(x), float(y)
        except (TypeError, ValueError):
            raise DriveGuardError("좌표가 숫자가 아니에요.", "args") from None
        coord = self._shot_coord()
        if coord:
            try:
                out_w = float(coord.get("out_w") or 0)
                out_h = float(coord.get("out_h") or 0)
                orig_w = float(coord.get("orig_w") or out_w)
                orig_h = float(coord.get("orig_h") or out_h)
                if out_w > 0 and out_h > 0:
                    if fx < 0 or fy < 0 or fx >= out_w or fy >= out_h:
                        raise DriveGuardError(
                            "스크린샷 범위 밖 좌표예요. drive_screenshot(format='png')로 다시 캡처한 뒤 눌러 주세요.",
                            "args")
                    fx = float(coord.get("origin_x") or 0) + fx * (orig_w / out_w)
                    fy = float(coord.get("origin_y") or 0) + fy * (orig_h / out_h)
            except DriveGuardError:
                raise
            except (TypeError, ValueError, ZeroDivisionError):
                pass
        return self._check_point(fx, fy)

    def _norm_to_shot(self, nx, ny) -> tuple[float, float]:
        """1000×1000 정규화 좌표를 스크린샷 픽셀 좌표로 바꾼다."""
        try:
            fx, fy = float(nx), float(ny)
        except (TypeError, ValueError):
            raise DriveGuardError("정규화 좌표(nx, ny)가 숫자가 아니에요.", "args") from None
        if not (0.0 <= fx <= 1000.0 and 0.0 <= fy <= 1000.0):
            raise DriveGuardError("정규화 좌표 nx, ny 는 0~1000 범위여야 해요.", "args")
        coord = self._shot_coord()
        shot = self.last_shot or {}
        out_w = float(coord.get("out_w") or 0) or float(shot.get("width") or 0)
        out_h = float(coord.get("out_h") or 0) or float(shot.get("height") or 0)
        if out_w <= 0 or out_h <= 0:
            raise DriveGuardError("먼저 drive_screenshot 으로 화면을 캡처해 주세요.", "shot")
        return fx * out_w / 1000.0, fy * out_h / 1000.0

    # ── 조작 ──
    def mouse_action(self, action: str, *, x=None, y=None, to_x=None, to_y=None,
                     button: str = "left", amount: int | None = None,
                     nx=None, ny=None) -> str:
        action = str(action or "click").lower()
        if action == "move":
            self._check_alive()
            xi, yi = self._check_point(x, y)
            self.backend.mouse_move(xi, yi)
            return to_hae("마우스를 옮겼습니다")
        self.require_fresh_shot()
        if action in ("click", "double", "right"):
            if nx is not None or ny is not None:
                x, y = self._norm_to_shot(nx, ny)
            xi, yi = self._map_shot_point(x, y)
            btn = "right" if action == "right" else (button or "left")
            self.backend.mouse_click(button=btn, double=(action == "double"), x=xi, y=yi)
            self._mark_action("click")
            return to_hae({"click": "클릭했습니다", "double": "더블 클릭했습니다", "right": "우클릭했습니다"}[action])
        if action == "scroll":
            try:
                amt = int(amount if amount is not None else -3)
            except (TypeError, ValueError):
                raise DriveGuardError("스크롤 양이 숫자가 아니에요.", "args") from None
            self.backend.mouse_wheel(max(-30, min(30, amt)))
            self._mark_action("scroll")
            return to_hae("스크롤했습니다")
        if action == "drag":
            x1, y1 = self._map_shot_point(x, y)
            x2, y2 = self._map_shot_point(to_x, to_y)
            self.backend.mouse_drag(x1, y1, x2, y2, button=button or "left")
            self._mark_action("drag")
            return to_hae("끌었습니다")
        raise DriveGuardError("모르는 마우스 동작이에요.", "args")

    def press_keys(self, keys: str, repeat: int = 1) -> str:
        self.require_fresh_shot(allow_chain="keys")
        self._guard_input_foreground()
        combo = keynames.parse_combo(keys)
        if not combo:
            raise DriveGuardError("키 조합을 알아볼 수 없어요. 예: ctrl+s, enter", "args")
        if "win" in combo:
            # v0.8.6 보안 H-1: Win 조합(Win+R 실행 창·Win+X 메뉴 등)은 AI 화면 조작으로 누를 수 없다.
            raise DriveGuardError("Win 키 조합은 AI가 화면 조작으로 누를 수 없어요. 앱은 바탕화면·시작 메뉴에서 직접 여세요.", "args")
        try:
            rep = max(1, min(int(repeat or 1), 10))
        except (TypeError, ValueError):
            rep = 1
        self.backend.send_keys(combo, repeat=rep)
        self._mark_action("keys")
        return to_hae("눌렀습니다")

    def type_text(self, text: str) -> str:
        self.require_fresh_shot(allow_chain="type")
        self._guard_input_foreground()
        value = str(text or "")
        if len(value) > 2000:
            raise DriveGuardError("한 번에 2000자까지만 입력할 수 있어요.", "args")
        self.backend.type_text(value)
        self._mark_action("type")
        return to_hae(f"{len(value)}자를 입력했습니다")

    def wait(self, ms: int) -> str:
        self._check_alive()
        try:
            delay = max(0, min(int(ms or 0), 5000))
        except (TypeError, ValueError):
            delay = 0
        time.sleep(delay / 1000.0)
        return to_hae(f"{delay}ms 기다렸습니다")


# ── 설정별 컨트롤러 (러너 도구와 음성 파이프라인이 같은 상태를 본다) ──
_controllers: dict[str, DriveController] = {}
_controllers_lock = threading.Lock()


def controller_for(settings) -> DriveController:
    key = str(getattr(settings, "data_dir", "") or "default")
    with _controllers_lock:
        ctl = _controllers.get(key)
        if ctl is None:
            ctl = DriveController()
            _controllers[key] = ctl
        return ctl


def reset_controllers() -> None:
    with _controllers_lock:
        _controllers.clear()


# v0.8.6: UIA 에서 클릭 대상으로 삼으면 안 되는 컨테이너 계열(control_type 끝말 소문자)
NON_INTERACTIVE_UIA = (
    "pane", "window", "titlebar", "menubar", "toolbar", "document", "group",
    "scrollbar", "application", "statusbar", "header", "headeritem", "separator",
)
__all__ = [
    "SHOT_MAX_AGE_S", "SHOT_DIFF_LIMIT", "SHOT_DEDUPE_S", "DriveGuardError", "DriveBusyError", "LocalExecutor", "DriveController",
    "controller_for", "reset_controllers", "set_overlay_sink",
    "acquire_pc_lock", "release_pc_lock", "pc_lock_owner", "pc_lock_held_by", "renew_pc_lock", "sweep_pc_lock",
    "fuzzy_text_match", "normalize_match_text", "foreground_info_fn", "forbidden_input_foreground",
    "FORBIDDEN_INPUT_PROCS", "VERIFY_FAIL_LIMIT", "GRID_DIVISIONS",
]
