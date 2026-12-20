"""자율 목표 모드 한도·월 예산 확인 (M3-7).

- `goals.max_turns`(기본 20, 3~50) · `goals.max_minutes`(기본 30, 1~120)
- 월 한도: `usage.usage_summary().budget.used_pct` 가 100 이상이면 자율 목표 모드를 시작/계속할 수 없다.
"""

from __future__ import annotations

from ..usage import usage_summary

DEFAULT_MAX_TURNS = 20
DEFAULT_MAX_MINUTES = 30
MAX_TURNS_RANGE = (3, 50)
MAX_MINUTES_RANGE = (1, 120)


def _int(get, key: str, default: int, lo: int, hi: int) -> int:
    value = get(key, default)
    if isinstance(value, bool) or value is None or value == "":
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))


def config_from(get) -> dict:
    """get(key, default) 로 설정을 읽어 {max_turns, max_minutes} 를 돌려준다."""
    return {
        "max_turns": _int(get, "goals.max_turns", DEFAULT_MAX_TURNS, *MAX_TURNS_RANGE),
        "max_minutes": _int(get, "goals.max_minutes", DEFAULT_MAX_MINUTES, *MAX_MINUTES_RANGE),
    }


def budget_state(conn) -> dict:
    """이번 달 사용량 — {used_pct, used_krw, cap_krw}."""
    try:
        summary = usage_summary(conn, range="month")
    except Exception:  # noqa: BLE001 — 사용량 조회 실패가 실행을 막지 않는다
        return {"used_pct": None, "used_krw": 0, "cap_krw": 0}
    budget = summary.get("budget") or {}
    month = summary.get("month") or {}
    return {"used_pct": budget.get("used_pct"), "used_krw": int(month.get("cost_krw") or 0),
            "cap_krw": int(budget.get("monthly_cap_krw") or 0)}


def over_budget(state: dict) -> bool:
    pct = (state or {}).get("used_pct")
    try:
        return pct is not None and float(pct) >= 100.0
    except (TypeError, ValueError):
        return False


def start_block_message(state: dict) -> str:
    cap = int((state or {}).get("cap_krw") or 0)
    return (f"이번 달 사용 한도(₩{cap:,})에 도달해 자율 목표 모드를 시작할 수 없어요 — "
            "설정에서 한도를 늘리거나 다음 달에 다시 시도해 주세요.")


def stop_message(state: dict) -> str:
    cap = int((state or {}).get("cap_krw") or 0)
    return (f"이번 달 사용 한도(₩{cap:,})를 넘어 자율 목표 모드를 멈췄어요 — "
            "설정에서 한도를 늘리거나 다음 달에 다시 시도해 주세요.")


__all__ = ["DEFAULT_MAX_TURNS", "DEFAULT_MAX_MINUTES", "MAX_TURNS_RANGE", "MAX_MINUTES_RANGE",
           "config_from", "budget_state", "over_budget", "start_block_message", "stop_message"]
