"""우측 상단 말풍선 오버레이 (v0.8.2 리디자인).

- OverlayState: 사용자(오른쪽 파란 말풍선)와 브로콜리(왼쪽 말풍선)의 글자·타자기 공개 수·TTL 을
  순수 타임라인으로 계산한다(시간 주입, 테스트 가능).
- WinBubble: Win32 레이어드 최상위 창(클릭 통과·포커스 안 뺏김·항상 위). Pillow 로 둥근 반투명
  말풍선을 그려 UpdateLayeredWindow(픽셀 알파)로 표시한다. 글꼴은 앱 번들 Paperlogy.
- 테스트/헤드리스에서는 WinBubble 을 만들지 않고 가짜 표시 함수를 set_sink 로 꽂는다.
"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes as _ct

    class BLENDFUNCTION(_ct.Structure):
        _fields_ = [("BlendOp", _ct.c_ubyte), ("BlendFlags", _ct.c_ubyte),
                    ("SourceConstantAlpha", _ct.c_ubyte), ("AlphaFormat", _ct.c_ubyte)]

RESULT_TTL_S = 2.2          # 짧은 즉시 명령 말풍선 유지(2.0~2.5초)
HOLD_TTL_S = 20.0
USER_BUBBLE_TTL_S = 45.0       # v0.8.6: 듣는 중 파란 말풍선이 실패 경로로 굳지 않게 자동 닫힘
THINKING_BUBBLE_TTL_S = 30.0   # v0.9.0: 단계 말풍선 안전 상한(단계마다 show_stage(ttl=...) 로 갱신·연장)
MAX_BUBBLE_WIDTH = 420
PADDING = 14
LINE_HEIGHT = 23
CHAR_PX = 17
TOP_MARGIN = 46             # 창 닫기(— □ X) 줄을 가리지 않도록 작업 영역 위에서 46px 아래
BUBBLE_RADIUS = 18
BUBBLE_GAP = 8
CHAR_REVEAL_S = 0.028       # 타자기 속도(글자당)
USER_PARTIAL_REVEAL_S = 0.03
FADE_S = 0.35               # 타자기 완료 후 마지막 페이드아웃
ESC_HINT = "멈추려면 Esc 두 번"
THINKING_TEXT = "콜리가 생각 중이에요"
THINKING_SPINNER_S = 1.0
BADGE_GAP = 8              # v0.8.3: 녹색 배지를 답변 말풍선 위 바깥으로 8px 띄운다


def _font_path(bold: bool = False) -> Path:
    base = Path(__file__).resolve().parent.parent / "web" / "fonts"
    name = "Paperlogy-6SemiBold.ttf" if bold else "Paperlogy-5Medium.ttf"
    path = base / name
    if path.is_file():
        return path
    return base / "Paperlogy-4Regular.ttf"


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


def _common_prefix_len(a: str, b: str) -> int:
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def _ai_ttl(text: str) -> float:
    """긴 AI 답변 유지 시간(4~7초, 글자 수 비례)."""
    n = len(str(text or ""))
    return max(4.0, min(7.0, 4.0 + n / 60.0))


class OverlayState:
    """말풍선 상태(순수). 시간은 주입한다."""

    def __init__(self, result_ttl: float = RESULT_TTL_S, hold_ttl: float = HOLD_TTL_S):
        self.result_ttl = float(result_ttl)
        self.hold_ttl = float(hold_ttl)
        # 옛 호환 필드
        self.text = ""
        self.badge = False
        self.visible = False
        self.hold = False
        self.expires = 0.0
        self.version = 0
        self._lock = threading.Lock()
        # 두 말풍선 타임라인
        self.badge_text = ""
        self.hint = ""
        self.user_text = ""
        self.user_full = ""
        self.user_visible = False
        self.user_reveal_start = 0.0
        self.user_reveal_from = 0
        self.user_reveal_to = 0
        self.user_start: float | None = None
        self.assistant_text = ""
        self.assistant_full = ""
        self.assistant_visible = False
        self.assistant_start = 0.0
        self.assistant_kind = "quick"
        self.assistant_ttl = self.result_ttl
        self.assistant_expires = 0.0
        self.assistant_hold = False
        self.thinking_visible = False
        self.thinking_text = ""
        self.thinking_start: float | None = None
        self.thinking_ttl = float(THINKING_BUBBLE_TTL_S)
        self._fade_done = False
        self._last_sig = None

    def _now(self, now) -> float:
        return float(time.monotonic() if now is None else now)

    def _thinking_angle(self, t: float) -> int:
        if not self.thinking_visible or self.thinking_start is None:
            return 0
        frac = ((t - self.thinking_start) % THINKING_SPINNER_S) / THINKING_SPINNER_S
        return int(frac * 360.0) % 360

    def _thinking_elapsed(self, t: float) -> int:
        if not self.thinking_visible or self.thinking_start is None:
            return 0
        return int(max(0.0, t - self.thinking_start))

    def _reveal(self, full: str, start: float, t: float, speed: float = CHAR_REVEAL_S) -> int:
        if not full:
            return 0
        if t <= start:
            return 0
        return min(len(full), int((t - start) / max(0.001, speed)) + 1)

    def _user_revealed(self, t: float) -> int:
        if not self.user_visible:
            return 0
        if self.user_reveal_start <= 0:
            return len(self.user_text)
        sliced = self.user_text[self.user_reveal_from:]
        delta = min(len(sliced), max(0, self._reveal(sliced, self.user_reveal_start, t, USER_PARTIAL_REVEAL_S)))
        return min(len(self.user_text), self.user_reveal_from + delta)

    def _assistant_revealed(self, t: float) -> int:
        if not self.assistant_visible:
            return 0
        return self._reveal(self.assistant_full, self.assistant_start, t)

    def _assistant_alpha(self, t: float) -> float:
        if not self.assistant_visible:
            return 0.0
        if self.assistant_hold:
            return 1.0
        if t >= self.assistant_expires:
            return 0.0
        left = self.assistant_expires - t
        if left < FADE_S:
            return max(0.0, left / FADE_S)
        return 1.0

    def _deadline(self, t: float) -> bool:
        """만료된 말풍선을 숨긴다. 바뀌었으면 True."""
        changed = False
        if (self.assistant_visible and not self.assistant_hold and t >= self.assistant_expires + FADE_S):
            self.assistant_visible = False
            self.assistant_text = ""
            self.assistant_full = ""
            changed = True
        # v0.8.6: 듣는 중/생각 중 말풍선에도 최대 시간을 둔다(오류 경로에서 굳는 것 방지).
        if self.user_visible and self.user_start is not None and t - self.user_start >= USER_BUBBLE_TTL_S:
            self.user_visible = False
            self.user_text = ""
            self.user_full = ""
            self.user_start = None
            if not (self.assistant_visible or self.thinking_visible or self.hint or self.badge):
                self.hold = False
                self.text = ""
            changed = True
        if (self.thinking_visible and self.thinking_start is not None
                and t - self.thinking_start >= float(self.thinking_ttl or THINKING_BUBBLE_TTL_S)):
            self.thinking_visible = False
            self.thinking_text = ""
            self.thinking_start = None
            if not (self.assistant_visible or self.user_visible or self.hint or self.badge):
                self.text = ""
            changed = True
        if self.legacy_expires_check(t):
            changed = True
        self._refresh_legacy(t)
        return changed

    def legacy_expires_check(self, t: float) -> bool:
        if self.visible and not self.hold and self.expires and t >= self.expires:
            self.visible = False
            self.version += 1
            return True
        return False

    def _refresh_legacy(self, t: float) -> None:
        any_new = (self.user_visible or self.assistant_visible or self.thinking_visible or bool(self.hint)
                   or bool(self.badge) or (self.hold and bool(self.text)))
        self.visible = bool(any_new)
        if self.assistant_visible and not self.assistant_hold:
            self.expires = self.assistant_expires + FADE_S
        elif self.user_visible or self.hint or self.badge:
            self.hold = True
            self.expires = 0.0
        if self.assistant_visible:
            self.text = self.assistant_text
        elif self.user_visible:
            self.text = self.user_text
        elif self.thinking_visible:
            self.text = self.thinking_text
        elif self.badge and self.badge_text:
            self.text = self.badge_text
        elif self.hint:
            self.text = self.hint
        elif self.hold and self.text:
            pass  # 옛 hold 상태 유지
        else:
            self.text = ""

    # ── 기존 API 호환 ────────────────────────────────────────
    def show(self, text: str, *, badge: bool | None = None, hold: bool = False,
             now: float | None = None, ttl: float | None = None) -> None:
        t = self._now(now)
        with self._lock:
            self.badge = bool(badge) if badge is not None else False
            self.thinking_visible = False
            self.thinking_text = ""
            if hold:
                # 듣는 중 같은 유지 상태(옛 동작: 즉시 전체 표시, tick 은 만료 전 False)
                self.user_visible = False
                self.assistant_visible = False
                self.text = str(text or "")
                self.visible = bool(self.text or self.badge)
                self.hold = True
                self.expires = 0.0
                self.hint = ""
                self.badge_text = self.text if self.badge else ""
            else:
                self.assistant_text = str(text or "")
                self.assistant_full = self.assistant_text
                self.assistant_visible = bool(self.assistant_text)
                self.assistant_start = t - 99.0  # 옛 show 는 타자기 없이 즉시 표시
                self.assistant_kind = "quick"
                self.assistant_hold = False
                self.assistant_ttl = float(ttl if ttl is not None else (self.hold_ttl if hold else self.result_ttl))
                self.assistant_expires = t + self.assistant_ttl
                self.user_visible = False
                self.hold = False
                self.visible = bool(self.assistant_text)
                self.expires = t + self.assistant_ttl
                self.text = self.assistant_text
            self._last_sig = self._sig(t)
            self.version += 1

    def hide(self) -> None:
        with self._lock:
            self.visible = False
            self.hold = False
            self.user_visible = False
            self.user_text = ""
            self.user_full = ""
            self.user_start = None
            self.thinking_visible = False
            self.thinking_text = ""
            self.assistant_visible = False
            self.assistant_text = ""
            self.assistant_full = ""
            self.badge = False
            self.badge_text = ""
            self.hint = ""
            self.text = ""
            self.expires = 0.0
            self._fade_done = True
            self._last_sig = None
            self.version += 1

    def tick(self, now: float | None = None) -> bool:
        """자동 숨김·타자기·페이드 변화가 있으면 True(지난 tick 이후 화면이 바뀌었는지)."""
        t = self._now(now)
        with self._lock:
            changed = self._deadline(t)
            cur = self._sig(t)
            if self._last_sig is None:
                self._last_sig = cur
            elif cur != self._last_sig:
                self._last_sig = cur
                changed = True
            if changed:
                self.version += 1
            return changed

    def _sig(self, t: float) -> tuple:
        return (self.visible, self.user_visible, self.assistant_visible, self.thinking_visible,
                self._user_revealed(t) if self.user_visible else 0,
                self._assistant_revealed(t) if self.assistant_visible else 0,
                round(self._assistant_alpha(t), 2), self.badge, bool(self.hint), self.text,
                self._thinking_angle(t) if self.thinking_visible else 0,
                self._thinking_elapsed(t) if self.thinking_visible else 0)

    def snapshot(self, now: float | None = None) -> dict:
        t = self._now(now)
        with self._lock:
            self._deadline(t)
            u_vis = bool(self.user_visible)
            a_vis = bool(self.assistant_visible)
            a_alpha = self._assistant_alpha(t) if a_vis else 0.0
            if a_vis and a_alpha <= 0.0 and not self.assistant_hold and t >= self.assistant_expires + FADE_S:
                a_vis = False
            th_vis = bool(self.thinking_visible)
            alive = bool(u_vis or a_vis or th_vis or self.hint or self.badge or (self.visible and self.hold))
            return {
                "text": self.text, "badge": bool(self.badge), "visible": alive, "version": self.version,
                "badge_text": self.badge_text, "hint": self.hint,
                "user": {"visible": u_vis, "text": self.user_text,
                         "revealed": self._user_revealed(t) if u_vis else 0},
                "assistant": {"visible": a_vis, "text": self.assistant_text,
                              "revealed": self._assistant_revealed(t) if a_vis else 0,
                              "kind": self.assistant_kind, "alpha": a_alpha},
                "thinking": {"visible": th_vis, "text": self.thinking_text if th_vis else "",
                             "angle": self._thinking_angle(t) if th_vis else 0,
                             "elapsed_s": self._thinking_elapsed(t) if th_vis else 0},
            }

    # ── v0.8.2 두 말풍선 API ────────────────────────────────
    def show_listening(self, text: str = "듣는 중…", now: float | None = None) -> None:
        t = self._now(now)
        with self._lock:
            self.user_text = str(text or "듣는 중…")
            self.user_full = self.user_text
            self.user_visible = True
            self.user_start = t
            self.user_reveal_start = 0.0
            self.assistant_visible = False
            self.assistant_text = ""
            self.assistant_full = ""
            self.assistant_hold = False
            self.thinking_visible = False
            self.thinking_text = ""
            self.hold = True
            self.visible = True
            self.badge = False
            self.badge_text = ""
            self.hint = ""
            self.text = self.user_text
            self._last_sig = self._sig(t)
            self.version += 1

    def update_listening(self, text: str, now: float | None = None) -> None:
        t = self._now(now)
        new = str(text or "듣는 중…")
        with self._lock:
            old = self.user_text
            if not self.user_visible:
                self.user_visible = True
                self.user_start = t
                old = ""
            # 새로 늘어난 글자만 타자기로 보여 준다(기존 글자는 그대로).
            prefix = _common_prefix_len(old, new)
            self.user_reveal_from = prefix
            self.user_reveal_to = len(new)
            self.user_reveal_start = t
            self.user_text = new
            self.user_full = new
            self.visible = True
            self.hold = True
            self.text = new
            self._last_sig = self._sig(t)
            self.version += 1

    def show_assistant(self, text: str, *, kind: str = "quick", now: float | None = None,
                       ttl: float | None = None) -> None:
        t = self._now(now)
        value = str(text or "")
        with self._lock:
            self.user_visible = False
            self.user_text = ""
            self.assistant_text = value
            self.assistant_full = value
            self.assistant_visible = bool(value)
            self.assistant_start = t
            self.thinking_visible = False
            self.thinking_text = ""
            self.assistant_kind = "ai" if kind == "ai" else "quick"
            self.assistant_ttl = float(ttl) if ttl is not None else (
                _ai_ttl(value) if self.assistant_kind == "ai" else self.result_ttl)
            reveal_s = len(value) * CHAR_REVEAL_S  # 타자기 출력이 끝난 시점부터 TTL 카운트다운
            self.assistant_expires = t + reveal_s + self.assistant_ttl
            self.assistant_hold = False
            self.text = value
            self.visible = bool(value) or bool(self.hint) or bool(self.badge)
            self.hold = False
            self._last_sig = self._sig(t)
            self.version += 1

    def show_thinking(self, text: str = THINKING_TEXT, now: float | None = None,
                      ttl: float | None = None) -> None:
        """작업 중 좌측 말풍선에 단계 문구 + 스피너(v0.8.3). ttl 을 주면 그 시간 뒤 자동으로 닫힌다."""
        t = self._now(now)
        with self._lock:
            self.user_visible = False
            self.user_text = ""
            self.assistant_visible = False
            self.assistant_text = ""
            self.assistant_full = ""
            self.thinking_visible = True
            self.thinking_text = str(text or THINKING_TEXT)
            self.thinking_start = t
            self.thinking_ttl = float(ttl) if ttl is not None else float(THINKING_BUBBLE_TTL_S)
            self.text = self.thinking_text
            self.visible = True
            self.hold = False
            self.expires = 0.0
            self._last_sig = self._sig(t)
            self.version += 1

    def update_thinking(self, text: str, now: float | None = None) -> None:
        """보이는 단계 말풍선의 글자만 바꾼다(스피너 시작 시각은 유지)."""
        t = self._now(now)
        value = str(text or "")
        with self._lock:
            if not self.thinking_visible or self.thinking_text == value:
                return
            self.thinking_text = value
            self.text = value
            self._last_sig = self._sig(t)
            self.version += 1

    def show_badge_state(self, text: str = "화면 보는 중") -> None:
        with self._lock:
            self.badge = True
            self.badge_text = str(text or "화면 보는 중")
            self.visible = True
            self.text = self.badge_text if not self.assistant_visible else self.text
            self._last_sig = self._sig(self._now(None))
            self.version += 1

    def set_hint(self, text: str) -> None:
        with self._lock:
            self.hint = str(text or "").strip()
            self._refresh_legacy(0.0)
            self._last_sig = self._sig(self._now(None))
            self.version += 1

    def clear_badge(self) -> None:
        with self._lock:
            self.badge = False
            self.badge_text = ""
            self._refresh_legacy(0.0)
            self._last_sig = self._sig(self._now(None))
            self.version += 1


_state = OverlayState()
_sink = None
_native = None
_native_lock = threading.Lock()


def set_sink(fn) -> None:
    """테스트·헤드리스용 표시 함수(text, badge) 설정."""
    global _sink
    _sink = fn


def _to_sink() -> None:
    if _sink is None:
        return
    try:
        snap = _state.snapshot()
        txt = snap.get("badge_text") if (snap.get("badge") and snap.get("badge_text")) else snap["text"]
        _sink(txt, snap["badge"])
    except Exception:  # noqa: BLE001
        pass


def _dispatch(text: str, *, badge: bool | None = None, hold: bool = False, ttl: float | None = None) -> None:
    global _native
    _state.show(text, badge=badge, hold=hold, ttl=ttl)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_text(text: str, *, ttl: float | None = None) -> None:
    """짧은 결과 문구(왼쪽 말풍선, 타자기 후 2~2.5초 유지)."""
    _state.show_assistant(str(text or ""), kind="quick", ttl=ttl)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_ai_text(text: str) -> None:
    """긴 AI 답변(왼쪽 말풍선, 타자기 후 글자 수에 맞춰 4~7초 유지)."""
    _state.show_assistant(str(text or ""), kind="ai")
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_thinking(text: str = THINKING_TEXT, ttl: float | None = None) -> None:
    """작업 중 단계 말풍선(+스피너). ttl 초 뒤 자동으로 닫힌다."""
    _state.show_thinking(text, ttl=ttl)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_stage(text: str, ttl: float | None = None) -> None:
    """v0.9.0: 진행 단계 말풍선(인식 중 / 화면 확인 중 / 실행 중 …)."""
    show_thinking(text, ttl=ttl)


def update_thinking(text: str) -> None:
    """보이는 단계 말풍선의 글자만 바꾼다."""
    _state.update_thinking(text)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_badge(text: str = "화면 보는 중") -> None:
    """화면 전송 배지를 든다(직접 hide 하거나 Drive 가 끝날 때까지 유지)."""
    _state.show_badge_state(text)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def show_listening(text: str = "듣는 중…") -> None:
    """녹음 중 사용자 말풍선(오른쪽 파란색)."""
    _state.show_listening(text)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def update_listening(text: str) -> None:
    """녹음 중 임시 인식 글자 갱신(늘어난 글자는 타자기 효과)."""
    _state.update_listening(text or "듣는 중…")
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def set_hint(text: str) -> None:
    """말풍선 아래 작은 안내(Drive 실행 중 '멈추려면 Esc 두 번')."""
    _state.set_hint(text)
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


def clear_badge() -> None:
    _state.clear_badge()
    _to_sink()
    with _native_lock:
        if _native is not None:
            _native.notify()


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
    _sink = None


# ── Win32 레이어드 창 + Pillow 말풍선 ─────────────────────────────
def _measure_text(draw, text: str, font, max_width: int) -> list[str]:
    """픽셀 폭에 맞춰 줄을 나눈다(줄바꿈 유지)."""
    raw = str(text or "").strip()
    if not raw:
        return []
    out: list[str] = []
    for part in raw.splitlines() or [""]:
        part = part.strip()
        if not part:
            continue
        line = ""
        for ch in part:
            cand = line + ch
            try:
                w = draw.textlength(cand, font=font)
            except Exception:  # noqa: BLE001
                w = len(cand) * CHAR_PX
            if line and w > max_width:
                # 가까운 공백에서 줄바꿈
                sp = line.rfind(" ")
                if sp > len(line) // 2:
                    out.append(line[:sp])
                    line = line[sp + 1:] + ch
                else:
                    out.append(line)
                    line = ch
            else:
                line = cand
        if line:
            out.append(line)
    return out


def _render_bubble_image(snap: dict, max_width: int = 360, scale: float = 1.0):
    """현재 스냅샷을 RGBA Pillow 이미지로 그린다(순수, 테스트 가능)."""
    from PIL import Image, ImageDraw, ImageFont

    user = snap.get("user") or {}
    assistant = snap.get("assistant") or {}
    thinking = snap.get("thinking") or {}
    u_text = str(user.get("text") or "")[:user.get("revealed", 0)] if user.get("visible") else ""
    a_text = str(assistant.get("text") or "")[:assistant.get("revealed", 0)] if assistant.get("visible") else ""
    alpha_a = float(assistant.get("alpha", 1.0)) if assistant.get("visible") else 0.0
    th_text = str(thinking.get("text") or "") if thinking.get("visible") else ""
    th_angle = int(thinking.get("angle") or 0)
    th_elapsed = int(thinking.get("elapsed_s") or 0)
    if th_text and th_elapsed >= 1:
        th_text = f"{th_text} · {th_elapsed}초"
    badge_text = str(snap.get("badge_text") or "") if snap.get("badge") else ""
    hint_text = str(snap.get("hint") or "")

    try:
        font = ImageFont.truetype(str(_font_path(False)), 16)
        font_bold = ImageFont.truetype(str(_font_path(True)), 16)
        font_small = ImageFont.truetype(str(_font_path(False)), 12)
    except Exception:  # noqa: BLE001
        font = font_bold = font_small = ImageFont.load_default()

    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    text_limit = max_width - PADDING * 2
    u_lines = _measure_text(dummy, u_text, font, text_limit) if u_text else []
    a_lines = _measure_text(dummy, a_text, font, text_limit) if a_text else []
    th_lines = _measure_text(dummy, th_text, font, max(40, text_limit - 28)) if th_text else []
    b_lines = _measure_text(dummy, badge_text, font_small, text_limit) if badge_text else []
    h_lines = _measure_text(dummy, hint_text, font_small, text_limit) if hint_text else []

    def text_width(lines, f):
        best = 0
        for ln in lines:
            try:
                best = max(best, int(dummy.textlength(ln, font=f)))
            except Exception:  # noqa: BLE001
                best = max(best, len(ln) * 14)
        return best

    def box_width(lines, f, pad_x=PADDING, extra=0):
        best = max(60, text_width(lines, f) + pad_x * 2 + extra)
        return min(max_width, best)

    u_w = box_width(u_lines, font) if u_lines else 0
    a_w = box_width(a_lines, font) if a_lines else 0
    th_w = box_width(th_lines, font, extra=28) if th_lines else 0
    b_w = box_width(b_lines, font_small) if b_lines else 0
    h_w = box_width(h_lines, font_small) if h_lines else 0
    total_w = max([u_w, a_w, th_w, b_w, h_w, 60]) + 4

    line_h = 22
    pad_y = 10
    items = []
    y = 0
    if b_lines:
        h = pad_y * 2 + len(b_lines) * 16
        items.append({"kind": "badge", "lines": b_lines, "w": b_w, "top": y, "h": h})
        y += h + BADGE_GAP  # v0.8.3: 배지는 다음 말풍선 위 바깥으로 8px 띄운다
    if u_lines:
        h = pad_y * 2 + len(u_lines) * line_h
        items.append({"kind": "user", "lines": u_lines, "w": u_w, "top": y, "h": h})
        y += h + BUBBLE_GAP
    if th_lines:
        h = max(42, pad_y * 2 + len(th_lines) * line_h)
        items.append({"kind": "thinking", "lines": th_lines, "w": th_w, "top": y, "h": h, "angle": th_angle})
        y += h + BUBBLE_GAP
    elif a_lines:
        h = pad_y * 2 + len(a_lines) * line_h
        items.append({"kind": "assistant", "lines": a_lines, "w": a_w, "top": y, "h": h})
        y += h + BUBBLE_GAP
    if h_lines:
        h = pad_y * 2 + len(h_lines) * 16
        items.append({"kind": "hint", "lines": h_lines, "w": h_w, "top": y, "h": h})
        y += h + BUBBLE_GAP
    total_h = max(1, y - BUBBLE_GAP)

    img = Image.new("RGBA", (int(total_w), int(total_h)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    for item in items:
        kind, lines, w, top, h = item["kind"], item["lines"], item["w"], item["top"], item["h"]
        if kind == "user":
            x0 = total_w - w
            fill, text_fill, f = (47, 123, 246, 238), (255, 255, 255, 255), font
            radius = BUBBLE_RADIUS
        elif kind == "assistant":
            x0 = 0
            fill, text_fill, f = (30, 30, 38, 236), (244, 245, 249, 255), font
            radius = BUBBLE_RADIUS
        elif kind == "thinking":
            x0 = 0
            fill, text_fill, f = (30, 30, 38, 236), (244, 245, 249, 255), font
            radius = BUBBLE_RADIUS
        elif kind == "badge":
            x0 = total_w - w
            fill, text_fill, f = (22, 120, 70, 232), (240, 255, 244, 255), font_small
            radius = 10
        else:
            x0 = total_w - w
            fill, text_fill, f = (28, 28, 36, 232), (235, 236, 242, 255), font_small
            radius = 10
        draw.rounded_rectangle([x0, top, x0 + w, top + h], radius=radius, fill=fill)
        ty = top + pad_y
        for ln in lines:
            draw.text((x0 + PADDING, ty), ln, font=f, fill=text_fill)
            ty += (16 if f is font_small else line_h)
        if kind == "thinking":
            # 회전 로딩 원: 글자 오른쪽에 밝은 호를 각도에 맞춰 그린다.
            d = 16
            sx = int(min(total_w - PADDING - d - 2, x0 + PADDING + text_width(lines, font) + 10))
            sy = int(top + (h - d) / 2)
            draw.ellipse([sx, sy, sx + d, sy + d], outline=(255, 255, 255, 70), width=2)
            a = int(item.get("angle") or 0)
            draw.arc([sx, sy, sx + d, sy + d], start=a, end=a + 115, fill=(255, 255, 255, 255), width=3)
    if alpha_a < 1.0 and assistant.get("visible"):
        # 답변 말풍선 페이드아웃: 전체가 아니라 답변 영역만 투명도를 낮춘다.
        try:
            px = img.load()
            a_item = next((it for it in items if it["kind"] == "assistant"), None)
            if a_item is not None:
                a_top, a_h = int(a_item["top"]), int(a_item["h"])
                a_w_px = int(a_item["w"])
                for yy in range(a_top, min(int(total_h), a_top + a_h)):
                    for xx in range(0, min(int(total_w), a_w_px)):
                        r, g, b, al = px[xx, yy]
                        px[xx, yy] = (r, g, b, int(al * max(0.0, min(1.0, alpha_a))))
        except Exception:  # noqa: BLE001
            pass
    if scale != 1.0:
        img = img.resize((max(1, int(total_w * scale)), max(1, int(total_h * scale))))
    return img


def _to_premultiplied_bgra(img) -> bytes:
    """Pillow RGBA → UpdateLayeredWindow 용 premultiplied BGRA(위→아래)."""
    rgba = img.convert("RGBA")
    data = bytearray(rgba.tobytes("raw", "RGBA"))
    out = bytearray(len(data))
    for i in range(0, len(data), 4):
        r, g, b, a = data[i], data[i + 1], data[i + 2], data[i + 3]
        out[i] = (b * a + 127) // 255
        out[i + 1] = (g * a + 127) // 255
        out[i + 2] = (r * a + 127) // 255
        out[i + 3] = a
    return bytes(out)


class WinBubble:
    """ctypes 레이어드 말풍선 창. start() 후 show/hide 는 전역 함수가 알려 준다."""

    CLASS_NAME = "BroccoliOverlayBubble"

    def __init__(self):
        self._hwnd = None
        self._thread = None
        self._ready = threading.Event()
        self._wndproc_ref = None
        self._user32 = None
        self._gdi32 = None
        self._ctypes = None
        self._last_update_ok = None
        self._last_update_err = 0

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

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.RegisterClassExW.argtypes = [ctypes.c_void_p]
        user32.RegisterClassExW.restype = wintypes.ATOM
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
        user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.TranslateMessage.argtypes = [ctypes.c_void_p]
        user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
        user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
        user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
        user32.SystemParametersInfoW.restype = wintypes.BOOL
        user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                               ctypes.POINTER(wintypes.SIZE), wintypes.HDC,
                                               ctypes.POINTER(wintypes.POINT), wintypes.DWORD,
                                               ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
        user32.UpdateLayeredWindow.restype = wintypes.BOOL
        user32.PostQuitMessage.argtypes = [ctypes.c_int]
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                           ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
        gdi32.CreateDIBSection.restype = wintypes.HBITMAP
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]

        hinst = ctypes.windll.kernel32.GetModuleHandleW(None)

        def wndproc(hwnd, msg, wparam, lparam):
            try:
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

        # WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        ex = 0x00080000 | 0x00000020 | 0x08000000 | 0x00000080 | 0x00000008
        hwnd = user32.CreateWindowExW(ex, self.CLASS_NAME, "", 0x80000000,  # WS_POPUP
                                      0, 0, 10, 10, None, None, hinst, None)
        if not hwnd:
            return
        self._hwnd = int(hwnd)
        # v0.8.2: UpdateLayeredWindow 로 그리므로 SetLayeredWindowAttributes 는 쓰지 않는다.
        user32.SetTimer(hwnd, 1, 45, None)
        self._apply_state(hwnd)
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _apply_state(self, hwnd) -> None:
        from ctypes import wintypes
        user32 = self._user32
        gdi32 = self._gdi32
        ct = self._ctypes
        snap = _state.snapshot()
        if not snap["visible"]:
            user32.ShowWindow(hwnd, 0)  # SW_HIDE
            return
        try:
            img = _render_bubble_image(snap)
            width, height = img.size
            premul = _to_premultiplied_bgra(img)
        except Exception:  # noqa: BLE001
            return
        rect = self._work_area()
        x = rect[0] + rect[2] - width - 18
        y = rect[1] + min(max(0, rect[3] - height - 10), TOP_MARGIN)
        memdc = gdi32.CreateCompatibleDC(None)
        bmi = (ct.c_byte * 40)()
        ct.memset(bmi, 0, 40)
        hdr = ct.cast(bmi, ct.POINTER(ct.c_int32))
        hdr[0] = 40                    # biSize
        hdr[1] = int(width)            # biWidth
        hdr[2] = -int(height)          # biHeight (top-down)
        hdr[3] = (32 << 16) + 1        # low WORD planes=1, high WORD bitcount=32
        bits = ct.c_void_p()
        hbmp = gdi32.CreateDIBSection(memdc, bmi, 0, ct.byref(bits), None, 0)
        old = None
        try:
            if not hbmp or not bits.value:
                return
            ct.memmove(bits.value, premul, len(premul))
            old = gdi32.SelectObject(memdc, hbmp)
            dst = wintypes.POINT(int(x), int(y))
            size = wintypes.SIZE(int(width), int(height))
            src = wintypes.POINT(0, 0)
            blend = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, AC_SRC_ALPHA
            ok = user32.UpdateLayeredWindow(hwnd, None, ct.byref(dst), ct.byref(size), memdc,
                                            ct.byref(src), 0, ct.byref(blend), 2)  # ULW_ALPHA
            self._last_update_ok = bool(ok)
            self._last_update_err = int(ct.get_last_error())
            user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
        finally:
            try:
                if old:
                    gdi32.SelectObject(memdc, old)
                if hbmp:
                    gdi32.DeleteObject(hbmp)
                gdi32.DeleteDC(memdc)
            except Exception:  # noqa: BLE001
                pass

    def _work_area(self) -> tuple[int, int, int, int]:
        from ctypes import wintypes
        r = wintypes.RECT()
        if self._user32.SystemParametersInfoW(0x0030, 0, self._ctypes.byref(r), 0):
            return (int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top))
        return (0, 0, 1920, 1080)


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
    "RESULT_TTL_S", "HOLD_TTL_S", "USER_BUBBLE_TTL_S", "THINKING_BUBBLE_TTL_S",
    "TOP_MARGIN", "CHAR_REVEAL_S", "FADE_S", "ESC_HINT",
    "THINKING_TEXT", "THINKING_SPINNER_S", "BADGE_GAP",
    "OverlayState", "WinBubble", "wrap_bubble_text", "bubble_layout", "_render_bubble_image",
    "set_sink", "show_text", "show_ai_text", "show_thinking", "show_stage", "update_thinking", "show_badge", "show_listening",
    "update_listening", "set_hint", "clear_badge", "hide", "snapshot", "reset_for_tests",
    "ensure_native", "shutdown_native",
]
