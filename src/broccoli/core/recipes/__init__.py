"""단골 앱 레시피 묶음(v0.9.0 Phase 3).

- `match(text, foreground=...)`: 음성 문장을 레시피 동작으로 바꾼다(규칙 기반, LLM 없음).
- `execute(call, ctx)`: 등록된 동작을 실행한다(안전 등급 확인 포함).
- `catalog()`: 어떤 동작이 있는지 목록.

안전 등급: read(읽기·이동) / ui_write(화면 조작·열기) / irreversible(전송·삭제·결제, 사람 확인 필수).
"""

from __future__ import annotations

from .base import (  # noqa: F401 — 공개 이름 재수출
    SAFETY_IRREVERSIBLE, SAFETY_ORDER, SAFETY_READ, SAFETY_UI_WRITE, RecipeCall, RecipeContext,
    RecipeResult, action_meta, catalog, execute, registered, safety_of,
)
from . import base as _base  # noqa: F401
from . import files, gmail, hwpx, websearch, youtube  # noqa: F401 — 동작 등록
from . import intents


def match(text: str, *, foreground: str = "other") -> RecipeCall | None:
    return intents.match(text, foreground=foreground)


def reset_for_tests() -> None:
    """레지스트리는 모듈이 로드될 때 한 번 채워지므로 테스트에서는 아무것도 지우지 않는다."""
    return None


__all__ = [
    "match", "execute", "catalog", "registered", "safety_of", "action_meta", "reset_for_tests",
    "RecipeCall", "RecipeContext", "RecipeResult",
    "SAFETY_READ", "SAFETY_UI_WRITE", "SAFETY_IRREVERSIBLE", "SAFETY_ORDER",
]
