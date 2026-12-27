"""한국어 말투 도우미 — 시스템 응답을 '~했어요'체로 통일한다."""

from __future__ import annotations

import re

_SPECIAL = {
    "좋습니다": "좋아요",
    "맞습니다": "맞아요",
    "같습니다": "같아요",
    "다릅니다": "달라요",
    "아닙니다": "아니에요",
}
_SUMIDA_RE = re.compile(r"([가-힣])습니다")


def to_hae(text: str) -> str:
    """'~했습니다/습니다/됩니다/합니다/입니다'를 '~했어요/어요/돼요/해요/이에요'로 바꾼다."""
    s = str(text or "")
    if not s:
        return s
    for old, new in _SPECIAL.items():
        s = s.replace(old, new)
    s = s.replace("했습니다", "했어요")
    s = s.replace("됐습니다", "됐어요")
    s = s.replace("됩니다", "돼요")
    s = s.replace("합니다", "해요")
    s = s.replace("입니다", "이에요")
    # 남은 '…습니다'는 앞 글자에 '어요'를 붙인다: 옮겼습니다→옮겼어요, 있습니다→있어요.
    s = _SUMIDA_RE.sub(r"\1어요", s)
    return s


__all__ = ["to_hae"]
