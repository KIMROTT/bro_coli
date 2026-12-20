"""사용량 집계 — llm_usage 테이블을 오늘/이번 달로 묶어 화면에 준다(§9.2, §12).

- `created_at` 은 KST 오프셋이 붙은 ISO-8601 문자열(§9.0)이다. 앞 10글자(YYYY-MM-DD)로 오늘을,
  앞 7글자(YYYY-MM)로 이번 달을 센다.
- 비용: `cost_usd` 가 NULL 인 행은 토큰만 세고 금액에는 넣지 않는다(`priced_calls` 로 구분).
  원화 = 달러 합 × 환율(설정 `budget.usd_krw_rate`, 기본 1400원/달러)을 반올림.
- 한도: `budget.monthly_cap_krw`(기본 10,000원). 0 이면 한도 없음(`used_pct` 는 null).
- 현재 모델: `llm.primary_model`(문자열 "provider/model" 또는 `{"provider","model"}`).
- 로컬 LLM 은 공급자가 단가를 0으로 넣으므로 항상 0원으로 계산된다.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

DEFAULT_MONTHLY_CAP_KRW = 10_000
DEFAULT_USD_KRW_RATE = 1400.0

SETTING_PRIMARY_MODEL = "llm.primary_model"
SETTING_MONTHLY_CAP_KRW = "budget.monthly_cap_krw"
SETTING_USD_KRW_RATE = "budget.usd_krw_rate"

RANGES = ("today", "month")

_DAY_FILTER = "substr(created_at, 1, 10) = ?"
_MONTH_FILTER = "substr(created_at, 1, 7) = ?"

_BY_MODEL_SQL = """
SELECT model,
       MAX(provider) AS provider,
       COUNT(*) AS calls,
       COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
       COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
       COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens,
       COALESCE(SUM(cache_write_tokens), 0) AS cache_write_tokens,
       COALESCE(SUM(cost_usd), 0.0) AS cost_usd,
       COALESCE(SUM(CASE WHEN cost_usd IS NOT NULL THEN 1 ELSE 0 END), 0) AS priced_calls
FROM llm_usage
WHERE {where}
GROUP BY model
ORDER BY cost_usd DESC, calls DESC, model ASC
"""


def kst_now() -> datetime:
    """지금 시각(KST, UTC+09:00). 테스트에서는 고정 시각을 넘겨도 된다."""
    return datetime.now(KST)


def _setting(conn: sqlite3.Connection, key: str):
    """app_settings 의 JSON 값을 읽는다. 없거나 깨졌으면 None."""
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    raw = row["value_json"] if isinstance(row, sqlite3.Row) else row[0]
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _number(value, default: float) -> float:
    """0 이상의 숫자만 받는다. 그 밖이면 default."""
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number or number < 0:  # NaN / 음수
        return default
    return number


def _primary_model(conn: sqlite3.Connection) -> str | None:
    value = _setting(conn, SETTING_PRIMARY_MODEL)
    if isinstance(value, dict):
        value = value.get("model")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _norm_model_label(model) -> str:
    """v0.6.3: 모델 표기 통일 — 선행 `models/` 접두사만 떼고 `회사/모델` 은 그대로 둔다."""
    text = str(model or "").strip()
    if text.startswith("models/"):
        return text[len("models/"):].strip()
    return text


def _by_model(conn: sqlite3.Connection, where: str, value: str, rate: float) -> list[dict]:
    rows = conn.execute(_BY_MODEL_SQL.format(where=where), (value,)).fetchall()
    result: list[dict] = []
    seen: dict[str, dict] = {}
    for row in rows:
        cost_usd = round(float(row["cost_usd"] or 0.0), 6)
        label = _norm_model_label(row["model"]) or str(row["model"] or "")
        item = seen.get(label)
        if item is None:
            item = {
                "model": label,
                "provider": row["provider"],
                "calls": int(row["calls"]),
                "prompt_tokens": int(row["prompt_tokens"]),
                "completion_tokens": int(row["completion_tokens"]),
                "cache_read_tokens": int(row["cache_read_tokens"] or 0),
                "cache_write_tokens": int(row["cache_write_tokens"] or 0),
                "cost_usd": cost_usd,
                "cost_krw": int(round(cost_usd * rate)),
                "priced_calls": int(row["priced_calls"]),
            }
            seen[label] = item
            result.append(item)
            continue
        # `models/x` 와 `x` 처럼 같은 모델이 두 표기로 쌓인 경우 한 줄로 합친다.
        item["calls"] += int(row["calls"])
        item["prompt_tokens"] += int(row["prompt_tokens"])
        item["completion_tokens"] += int(row["completion_tokens"])
        item["cache_read_tokens"] += int(row["cache_read_tokens"] or 0)
        item["cache_write_tokens"] += int(row["cache_write_tokens"] or 0)
        item["priced_calls"] += int(row["priced_calls"])
        item["cost_usd"] = round(item["cost_usd"] + cost_usd, 6)
        item["cost_krw"] = int(round(item["cost_usd"] * rate))
    return result


def _totals(rows: list[dict]) -> dict:
    prompt = sum(r["prompt_tokens"] for r in rows)
    completion = sum(r["completion_tokens"] for r in rows)
    cache_read = sum(r.get("cache_read_tokens", 0) for r in rows)
    cache_write = sum(r.get("cache_write_tokens", 0) for r in rows)
    calls = sum(r["calls"] for r in rows)
    priced = sum(r["priced_calls"] for r in rows)
    cost_usd = round(sum(r["cost_usd"] for r in rows), 6)
    return {
        "calls": calls,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cache_read_tokens": cache_read,
        "cache_write_tokens": cache_write,
        "cost_usd": cost_usd,
        "cost_krw": 0,  # 호출자가 환율로 채운다
        "priced_calls": priced,
    }


def usage_summary(conn: sqlite3.Connection, *, range: str = "month", now: datetime | None = None) -> dict:
    """화면용 사용량 요약.

    반환(JSON 그대로):
      {range, generated_at,
       today: {date, calls, prompt_tokens, completion_tokens, cost_usd, cost_krw, priced_calls},
       month: {month, ...같은 필드},
       by_model: [{model, provider, calls, prompt_tokens, completion_tokens, cost_usd, cost_krw,
                   priced_calls, today_calls, today_cost_krw}]  ← range 에 해당하는 기간 기준
       budget: {monthly_cap_krw, usd_krw_rate, used_pct},
       model: {primary}}
    """
    if range not in RANGES:
        raise ValueError(f"range 는 {RANGES} 중 하나여야 합니다: {range!r}")

    now = now or kst_now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=KST)
    now = now.astimezone(KST)
    today = now.strftime("%Y-%m-%d")
    month = now.strftime("%Y-%m")

    rate = _number(_setting(conn, SETTING_USD_KRW_RATE), DEFAULT_USD_KRW_RATE)
    if rate <= 0:
        rate = DEFAULT_USD_KRW_RATE

    cap_raw = _setting(conn, SETTING_MONTHLY_CAP_KRW)
    cap = DEFAULT_MONTHLY_CAP_KRW if cap_raw is None else _number(cap_raw, DEFAULT_MONTHLY_CAP_KRW)

    today_rows = _by_model(conn, _DAY_FILTER, today, rate)
    month_rows = _by_model(conn, _MONTH_FILTER, month, rate)

    today_totals = _totals(today_rows)
    today_totals["cost_krw"] = int(round(today_totals["cost_usd"] * rate))
    month_totals = _totals(month_rows)
    month_totals["cost_krw"] = int(round(month_totals["cost_usd"] * rate))

    today_by_model = {row["model"]: row for row in today_rows}
    chosen = today_rows if range == "today" else month_rows
    by_model = []
    for row in chosen:
        today_row = today_by_model.get(row["model"], {})
        by_model.append(
            {
                **row,
                "today_calls": int(today_row.get("calls", 0)),
                "today_cost_krw": int(today_row.get("cost_krw", 0)),
            }
        )

    used_pct = round(month_totals["cost_krw"] / cap * 100.0, 1) if cap > 0 else None

    return {
        "range": range,
        "generated_at": now.isoformat(timespec="seconds"),
        "today": {"date": today, **today_totals},
        "month": {"month": month, **month_totals},
        "by_model": by_model,
        "budget": {"monthly_cap_krw": cap, "usd_krw_rate": rate, "used_pct": used_pct},
        "model": {"primary": _primary_model(conn)},
    }


__all__ = [
    "KST",
    "RANGES",
    "usage_summary",
    "kst_now",
    "DEFAULT_MONTHLY_CAP_KRW",
    "DEFAULT_USD_KRW_RATE",
    "SETTING_PRIMARY_MODEL",
    "SETTING_MONTHLY_CAP_KRW",
    "SETTING_USD_KRW_RATE",
]
