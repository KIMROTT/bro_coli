"""키 이름 해석 (순수 테이블, Windows 호출 없음).

- 저수준 훅 핫키 검증, "ctrl shift s 눌러" 즉시 명령, Drive 모드 key 조합이 함께 쓴다.
- 반환하는 키는 소문자 토큰이다: "ctrl", "shift", "alt", "win", "a", "f4", "space", ...
"""

from __future__ import annotations

MODIFIER_ALIASES = {
    "ctrl": "ctrl", "control": "ctrl", "컨트롤": "ctrl", "컨트롤키": "ctrl", "콘트롤": "ctrl",
    "shift": "shift", "쉬프트": "shift", "시프트": "shift",
    "alt": "alt", "알트": "alt", "에이엘티": "alt",
    "win": "win", "windows": "win", "윈도우": "win", "윈": "win", "윈도": "win", "meta": "win", "super": "win",
}
MODIFIERS = ("ctrl", "shift", "alt", "win")

# 이름 -> Windows 가상 키 코드(VK)
VK_NAMES: dict[str, int] = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "del": 0x2E,
    "printscreen": 0x2C, "prtsc": 0x2C, "pause": 0x13, "capslock": 0x14,
    "numlock": 0x90, "scrolllock": 0x91,
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
    "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
_KOREAN_LETTERS = {
    "에이": "a", "비": "b", "시": "c", "디": "d", "이": "e", "에프": "f", "지": "g", "에이치": "h",
    "아이": "i", "제이": "j", "케이": "k", "엘": "l", "엠": "m", "엔": "n", "오": "o", "피": "p",
    "큐": "q", "알": "r", "에스": "s", "티": "t", "유": "u", "브이": "v", "더블유": "w", "엑스": "x",
    "와이": "y", "제트": "z",
    "영": "0", "일": "1", "삼": "3", "사": "4", "육": "6", "칠": "7", "팔": "8", "구": "9",
}
_KOREAN_KEYS = {
    "엔터": "enter", "엔터키": "enter", "리턴": "return", "스페이스": "space", "스페이스바": "space",
    "백스페이스": "backspace", "이스케이프": "esc", "탭": "tab", "삭제": "delete", "델": "delete",
    "인서트": "insert", "홈": "home", "엔드": "end", "페이지업": "pageup", "페이지다운": "pagedown",
    "위": "up", "아래": "down", "왼쪽": "left", "오른쪽": "right",
    "방향위": "up", "방향아래": "down", "방향왼쪽": "left", "방향오른쪽": "right",
    "프린트스크린": "printscreen", "캡스락": "capslock", "한영": "hanja",
}
for _i in range(1, 13):
    VK_NAMES[f"f{_i}"] = 0x6F + _i
VK_NAMES["hanja"] = 0x15  # 한/영 전환 (VK_HANGUL = 0x15)
VK_NAMES["hangul"] = 0x15


def normalize_token(raw: str) -> str | None:
    """토큰 하나를 정규 이름으로. 모르면 None."""
    t = str(raw or "").strip().lower()
    if not t:
        return None
    if t in MODIFIER_ALIASES:
        return MODIFIER_ALIASES[t]
    if t in _KOREAN_LETTERS:
        return _KOREAN_LETTERS[t]
    if t in _KOREAN_KEYS:
        return _KOREAN_KEYS[t]
    if t in VK_NAMES:
        return t
    if len(t) == 1 and ("a" <= t <= "z" or "0" <= t <= "9"):
        return t
    return None


def parse_combo(text: str) -> list[str] | None:
    """'ctrl+shift+s', 'ctrl shift s', '컨트롤 시프트 스페이스' → ['ctrl','shift','s'].

    같은 수식키 중복, 마지막이 수식키뿐인 조합, 모르는 키가 있으면 None.
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    raw = raw.replace("+", " ").replace("/", " ")
    tokens = [t for t in raw.split() if t]
    if not tokens:
        return None
    out: list[str] = []
    for tok in tokens:
        name = normalize_token(tok)
        if name is None:
            return None
        if name not in out:
            out.append(name)
    if len(out) == 1 and out[0] in MODIFIERS:
        return None
    # 수식키는 앞으로 모아 정렬한다
    mods = [m for m in MODIFIERS if m in out]
    keys = [t for t in out if t not in MODIFIERS]
    if not keys:
        return None
    return mods + keys


def vk_for(name: str) -> int | None:
    """정규 키 이름 → VK. 모르면 None."""
    n = str(name or "").strip().lower()
    if n in ("hanja", "hangul"):
        return 0x15  # VK_HANGUL
    if n in MODIFIERS:
        return {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}[n]
    if len(n) == 1:
        if "a" <= n <= "z":
            return ord(n.upper())
        if "0" <= n <= "9":
            return ord(n)
    return VK_NAMES.get(n)


_VK_TO_NAME: dict[int, str] = {}
for _n in sorted(VK_NAMES, key=lambda k: (len(k), k)):
    _VK_TO_NAME.setdefault(VK_NAMES[_n], _n)
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    _VK_TO_NAME[ord(_c.upper())] = _c


def name_for_vk(vk: int) -> str | None:
    """VK → 정규 키 이름. 모르면 None."""
    try:
        return _VK_TO_NAME.get(int(vk))
    except (TypeError, ValueError):
        return None


def display_combo(tokens: list[str]) -> str:
    """['ctrl','shift','s'] → 'Ctrl+Shift+S' (설정 화면 표시용)."""
    pretty = {"ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "win": "Win"}
    out = []
    for t in tokens:
        if t in pretty:
            out.append(pretty[t])
        elif len(t) == 1:
            out.append(t.upper())
        elif t.startswith("f") and t[1:].isdigit():
            out.append(t.upper())
        else:
            out.append({"pageup": "PageUp", "pagedown": "PageDown", "space": "Space",
                        "enter": "Enter", "esc": "Esc", "tab": "Tab", "backspace": "Backspace",
                        "delete": "Delete", "down": "↓", "up": "↑", "left": "←", "right": "→"}.get(t, t.capitalize()))
    return "+".join(out)


__all__ = ["MODIFIERS", "MODIFIER_ALIASES", "VK_NAMES", "normalize_token", "parse_combo", "vk_for",
           "name_for_vk", "display_combo"]
