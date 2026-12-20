"""추론 강도(reasoning) — 6단계 레벨을 공급자별 파라미터로 매핑한다 (M3-7).

- 레벨: ``auto`` | ``low`` | ``medium`` | ``high`` | ``ultra`` | ``max``
- Anthropic: ``thinking: {"type": "enabled", "budget_tokens": N}`` + ``max_tokens`` 를 ``budget + 4096`` 이상으로 올린다.
- OpenAI 호환: ``reasoning_effort`` (low / medium / high / xhigh / max).
- ``auto`` 는 아무 파라미터도 넣지 않는다(공급자 기본값).
- 모델/공급자가 파라미터를 거부(HTTP 400)하면 한 단계 낮춰 1회 재시도하고, 그래도 거부면 생략한다(어댑터가 수행).
"""

from __future__ import annotations

import re

LEVELS = ("auto", "low", "medium", "high", "ultra", "max")
LABELS = {"auto": "자동", "low": "낮음", "medium": "보통", "high": "높음", "ultra": "울트라", "max": "맥스"}

OPENAI_EFFORT = {"low": "low", "medium": "medium", "high": "high", "ultra": "xhigh", "max": "max"}
# 400 이 나면 이 사다리로 한 단계만 낮춰 본다(그래도 400 이면 생략). 값은 반드시 LEVELS 안의 레벨이어야 한다.
# (max → ultra: OpenAI effort 로는 max→xhigh, Anthropic 예산으로는 16384→8192 로 한 단계 내려간다)
DOWNGRADE = {"max": "ultra", "ultra": "high", "high": "medium", "medium": "low", "low": None}

ANTHROPIC_BUDGETS = {"low": 1024, "medium": 2048, "high": 4096, "ultra": 8192, "max": 16384}
ANTHROPIC_MAX_TOKENS_PAD = 4096

# 공급자 원문이 이 말들을 담고 있으면 '추론 파라미터 때문에 거부됐다' 로 본다.
PARAM_ERROR_HINTS = (
    "reasoning", "effort", "thinking", "budget_tokens", "budget tokens", "unknown field", "unrecognized",
    "extra_forbidden", "extra inputs", "not permitted", "does not support", "unsupported parameter",
)


def normalize(level) -> str:
    return level if isinstance(level, str) and level in LEVELS else "auto"


def label(level) -> str:
    return LABELS.get(normalize(level), LABELS["auto"])


def ladder(level) -> list[str]:
    """시도 순서 — [요청 레벨, 한 단계 낮춘 레벨](auto 면 빈 목록). 어댑터가 마지막에 '파라미터 없음'을 붙인다."""
    first = normalize(level)
    if first == "auto":
        return []
    out = [first]
    lower = DOWNGRADE.get(first)
    if lower and lower not in out:
        out.append(lower)
    return out


def is_param_error(status, text: str) -> bool:
    """HTTP 400 이면서 원문이 추론 파라미터를 가리키는가."""
    if status != 400:
        return False
    low = (text or "").lower()
    return any(hint in low for hint in PARAM_ERROR_HINTS)


def apply_openai(body: dict, level) -> str | None:
    """OpenAI 호환 body 에 reasoning_effort 를 넣는다. 넣은 값(없으면 None)."""
    lv = normalize(level)
    if lv == "auto":
        return None
    value = OPENAI_EFFORT[lv]
    body["reasoning_effort"] = value
    return value


def apply_anthropic(body: dict, level, max_tokens: int | None = None) -> int | None:
    """Anthropic body 에 thinking 을 넣고 max_tokens 를 budget+여유 이상으로 올린다. 넣은 budget(없으면 None)."""
    lv = normalize(level)
    if lv == "auto":
        return None
    budget = ANTHROPIC_BUDGETS[lv]
    body["thinking"] = {"type": "enabled", "budget_tokens": budget}
    current = int(max_tokens or body.get("max_tokens") or 0)
    body["max_tokens"] = max(current, budget + ANTHROPIC_MAX_TOKENS_PAD)
    return budget


_CLAUDE_OLD = re.compile(r"claude-(2|3-0|3-5|3-opus|3-sonnet|3-haiku)")
_CLAUDE_ANY = re.compile(r"claude")


def supports_hint(provider_id: str, model: str) -> bool | None:
    """모델 이름만으로 추정한 추론 강도 지원 여부. True 지원 / False 미지원 / None 알 수 없음."""
    m = (model or "").lower()
    if provider_id == "anthropic" or "claude" in m:
        if _CLAUDE_OLD.search(m):
            return False
        return True if _CLAUDE_ANY.search(m) else None
    if re.search(r"(^|/)o[134]([-.]|$)|gpt-5", m):
        return True
    if "gpt-4" in m:
        return False
    if "reasoner" in m or re.search(r"-r1\b", m) or "thinking" in m:
        return True
    if re.search(r"gemini-(2\.5|[3-9])", m):
        return True
    if re.search(r"gemini-(1|2\.0)", m):
        return False
    return None


__all__ = [
    "LEVELS", "LABELS", "OPENAI_EFFORT", "DOWNGRADE", "ANTHROPIC_BUDGETS", "ANTHROPIC_MAX_TOKENS_PAD",
    "normalize", "label", "ladder", "is_param_error", "apply_openai", "apply_anthropic", "supports_hint",
]
