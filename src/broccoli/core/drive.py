"""화면 조작(Drive)과 즉시 명령 실행기.

- LocalExecutor: freefall 동작을 실제 키보드·마우스로 실행한다.
- DriveController: AI 화면 조작용 안전 상태(스크린샷 직후에만 1회 조작, 사용자 입력 일시정지,
  Esc 2회 정지, 화면 전송 배지)를 들고 있다.
- 테스트는 backend·capture·overlay 를 가짜로 바꿔 넣는다.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import threading
import time

from . import keynames, win_input

SHOT_MAX_AGE_S = 20.0
SHOT_DIFF_LIMIT = 18.0   # 0~255 평균 차이. 이보다 크면 화면이 바뀐 것으로 본다
SHOT_DEDUPE_S = 2.5      # 조작 없는 같은 화면 재캡처를 새 이미지 없이 안내하는 시간
FP_SIZE = (32, 18)
WEBP_QUALITY = 80
WEBP_METHOD = 6
FULL_PNG_FAILURE_STREAK = 2   # v0.8.4: 조작 뒤 화면이 이만큼 연속 그대로면 원본 PNG 로 재시도
IMAGE_FORMATS = ("auto", "webp", "png")
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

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
    """안전 가드에 걸렸을 때. kind: shot | changed | paused | stopped | args."""

    def __init__(self, message: str, kind: str = "shot"):
        super().__init__(message)
        self.message = message
        self.kind = kind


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
        return str(action.get("result") or "실행했습니다")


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
        self.failure_streak = 0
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
            self.failure_streak = 0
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
            self.failure_streak = 0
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
        with self._lock:
            if not self.drive_running or self.stopped:
                return False
            if self.paused:
                return True
            self.paused = True
        self.log.append("user_pause")
        _overlay("사용자 입력을 감지해 멈췄습니다")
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
            _overlay("긴급 정지했습니다")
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
                        fmt: str = "auto", allow_webp: bool = True) -> dict:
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
                    and prev_image and not (fmt == "png" and prev.get("format") != "png")):
                # 방금 본 화면과 같으면 새 이미지·첨부 없이 기존 캡처를 유지한다.
                return {"png": prev_image, "image": prev_image,
                        "format": prev.get("format") or "png", "mime": prev.get("mime") or "image/png",
                        "width": int(prev.get("width") or img.size[0]),
                        "height": int(prev.get("height") or img.size[1]),
                        "original_width": int(prev.get("original_width") or img.size[0]),
                        "original_height": int(prev.get("original_height") or img.size[1]),
                        "coord": prev.get("coord"), "target": target,
                        "fingerprint": prev.get("fingerprint") or fp, "unchanged": True}
            if prev:
                # 화면이 바뀌면 누적 초기화, 조작 뒤 화면이 그대로면 실패 누적(연속 실패 시 원본 PNG 재시도).
                if _fp_diff(prev.get("fingerprint") or [], fp) > SHOT_DIFF_LIMIT:
                    self.failure_streak = 0
                elif prev_used:
                    self.failure_streak = int(self.failure_streak or 0) + 1
            force_full_png = fmt == "png" or (fmt == "auto" and self.failure_streak >= FULL_PNG_FAILURE_STREAK)
            use_webp = (not force_full_png) and bool(allow_webp) and fmt != "png"
            self.last_shot = {"time": now, "fingerprint": fp, "target": target}
            self.action_since_shot = False
            self.badge = True
        width, height = img.size
        out_img = img
        if not force_full_png and width > int(max_width or 1600) > 0:
            ratio = int(max_width) / float(width)
            out_img = img.resize((int(max_width), max(1, int(height * ratio))))
        buf = io.BytesIO()
        if use_webp:
            out_img.convert("RGB").save(buf, format="WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
            out_format, mime = "webp", "image/webp"
        else:
            out_img.convert("RGB").save(buf, format="PNG")
            out_format, mime = "png", "image/png"
        _overlay("화면 보는 중", badge=True)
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
                "failure_streak": streak, "target": target, "fingerprint": fp}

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

    def require_fresh_shot(self) -> None:
        """가장 최근 스크린샷 직후의 첫 조작인지 확인한다(오래됐거나 바뀐 화면 방지)."""
        self._check_alive()
        with self._lock:
            shot = dict(self.last_shot) if self.last_shot else None
            used = self.action_since_shot
        if not shot:
            raise DriveGuardError("먼저 drive_screenshot 으로 화면을 캡처한 뒤 조작해 주세요.", "shot")
        if used:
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

    def _mark_action(self) -> None:
        with self._lock:
            self.action_since_shot = True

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

    # ── 조작 ──
    def mouse_action(self, action: str, *, x=None, y=None, to_x=None, to_y=None,
                     button: str = "left", amount: int | None = None) -> str:
        action = str(action or "click").lower()
        if action == "move":
            self._check_alive()
            xi, yi = self._check_point(x, y)
            self.backend.mouse_move(xi, yi)
            return "마우스를 옮겼습니다"
        self.require_fresh_shot()
        if action in ("click", "double", "right"):
            xi, yi = self._map_shot_point(x, y)
            btn = "right" if action == "right" else (button or "left")
            self.backend.mouse_click(button=btn, double=(action == "double"), x=xi, y=yi)
            self._mark_action()
            return {"click": "클릭했습니다", "double": "더블 클릭했습니다", "right": "우클릭했습니다"}[action]
        if action == "scroll":
            try:
                amt = int(amount if amount is not None else -3)
            except (TypeError, ValueError):
                raise DriveGuardError("스크롤 양이 숫자가 아니에요.", "args") from None
            self.backend.mouse_wheel(max(-30, min(30, amt)))
            self._mark_action()
            return "스크롤했습니다"
        if action == "drag":
            x1, y1 = self._map_shot_point(x, y)
            x2, y2 = self._map_shot_point(to_x, to_y)
            self.backend.mouse_drag(x1, y1, x2, y2, button=button or "left")
            self._mark_action()
            return "끌었습니다"
        raise DriveGuardError("모르는 마우스 동작이에요.", "args")

    def press_keys(self, keys: str, repeat: int = 1) -> str:
        self.require_fresh_shot()
        combo = keynames.parse_combo(keys)
        if not combo:
            raise DriveGuardError("키 조합을 알아볼 수 없어요. 예: ctrl+s, enter", "args")
        if "win" in combo and "l" in combo:
            # Win+L(화면 잠금)은 화면이 잠겨 조작이 끊기므로 AI 가 바로 누르지 않는다.
            # Win+R(실행 창)은 앱 실행의 보조 수단으로 허용한다(직접 실행 수단이 없을 때만 사용).
            raise DriveGuardError("Win+L(화면 잠금)은 AI가 바로 누를 수 없어요.", "args")
        try:
            rep = max(1, min(int(repeat or 1), 10))
        except (TypeError, ValueError):
            rep = 1
        self.backend.send_keys(combo, repeat=rep)
        self._mark_action()
        return "눌렀습니다"

    def type_text(self, text: str) -> str:
        self.require_fresh_shot()
        value = str(text or "")
        if len(value) > 2000:
            raise DriveGuardError("한 번에 2000자까지만 입력할 수 있어요.", "args")
        self.backend.type_text(value)
        self._mark_action()
        return f"{len(value)}자를 입력했습니다"

    def wait(self, ms: int) -> str:
        self._check_alive()
        try:
            delay = max(0, min(int(ms or 0), 5000))
        except (TypeError, ValueError):
            delay = 0
        time.sleep(delay / 1000.0)
        return f"{delay}ms 기다렸습니다"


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


__all__ = [
    "SHOT_MAX_AGE_S", "SHOT_DIFF_LIMIT", "SHOT_DEDUPE_S", "DriveGuardError", "LocalExecutor", "DriveController",
    "controller_for", "reset_controllers", "set_overlay_sink",
]
