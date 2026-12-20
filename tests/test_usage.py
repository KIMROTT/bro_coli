"""사용량 집계(usage.py)와 GET /api/usage 계약 확인 — 네트워크 없이 DB만으로 돈다."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from conftest import TEST_TOKEN

from broccoli.db.connection import connect
from broccoli.usage import (
    DEFAULT_MONTHLY_CAP_KRW,
    KST,
    SETTING_MONTHLY_CAP_KRW,
    SETTING_PRIMARY_MODEL,
    SETTING_USD_KRW_RATE,
    usage_summary,
)

NOW = datetime(2026, 12, 15, 10, 0, 0, tzinfo=KST)


def _insert_usage(conn, *, id_, model, provider="opengateway", prompt=0, completion=0, cost=0.0,
                  at=NOW, purpose="chat"):
    conn.execute(
        "INSERT INTO llm_usage(id, run_id, purpose, provider, model, prompt_tokens, completion_tokens,"
        " cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (id_, None, purpose, provider, model, prompt, completion, cost, at.isoformat(timespec="seconds")),
    )


def _set_setting(conn, key, value):
    conn.execute(
        "INSERT INTO app_settings(key, value_json, updated_at) VALUES (?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
        (key, json.dumps(value), NOW.isoformat(timespec="seconds")),
    )


def test_empty_db_returns_zero_summary(settings):
    conn = connect(settings.db_path)
    try:
        out = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()
    assert out["range"] == "month"
    assert out["today"]["date"] == "2026-12-15"
    assert out["month"]["month"] == "2026-12"
    assert out["today"]["calls"] == 0 and out["today"]["cost_krw"] == 0
    assert out["month"]["calls"] == 0
    assert out["by_model"] == []
    assert out["budget"]["monthly_cap_krw"] == DEFAULT_MONTHLY_CAP_KRW
    assert out["budget"]["used_pct"] == 0.0
    assert out["model"]["primary"] is None


def test_today_month_and_by_model_are_separated(settings):
    conn = connect(settings.db_path)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            # 오늘: 모델 A 2회, B 1회
            _insert_usage(conn, id_="u1", model="anthropic/claude-haiku-5-5", prompt=1000, completion=500, cost=0.010)
            _insert_usage(conn, id_="u2", model="anthropic/claude-haiku-5-5", prompt=300, completion=100, cost=0.002)
            _insert_usage(conn, id_="u3", model="openai/gpt-5-mini", prompt=800, completion=200, cost=0.020)
            # 이번 달이지만 어제 → '오늘'에는 빠지고 '이번 달'에는 들어간다
            _insert_usage(conn, id_="u4", model="openai/gpt-5-mini", prompt=500, completion=100, cost=0.010,
                          at=NOW - timedelta(days=1))
            # 지난달 → 둘 다 빠진다
            _insert_usage(conn, id_="u5", model="anthropic/claude-haiku-5-5", prompt=9999, completion=9999, cost=9.0,
                          at=datetime(2026, 11, 30, 23, 59, tzinfo=KST))
            conn.execute("COMMIT")
        out = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()

    today, month = out["today"], out["month"]
    assert today["calls"] == 3
    assert today["prompt_tokens"] == 2100 and today["completion_tokens"] == 800
    assert today["cost_usd"] == 0.032
    assert today["cost_krw"] == round(0.032 * 1400)  # 44.8 → 45
    assert today["priced_calls"] == 3

    assert month["calls"] == 4
    assert month["prompt_tokens"] == 2600 and month["completion_tokens"] == 900
    assert month["cost_usd"] == 0.042
    assert month["cost_krw"] == round(0.042 * 1400)  # 58.8 → 59

    by_model = {row["model"]: row for row in out["by_model"]}
    assert set(by_model) == {"anthropic/claude-haiku-5-5", "openai/gpt-5-mini"}
    haiku = by_model["anthropic/claude-haiku-5-5"]
    assert haiku["calls"] == 2 and haiku["prompt_tokens"] == 1300 and haiku["completion_tokens"] == 600
    assert haiku["today_calls"] == 2 and haiku["today_cost_krw"] == round(0.012 * 1400)
    mini = by_model["openai/gpt-5-mini"]
    assert mini["calls"] == 2 and mini["today_calls"] == 1 and mini["cost_krw"] == round(0.03 * 1400)
    # 비용 내림차순 정렬
    assert [r["model"] for r in out["by_model"]] == ["openai/gpt-5-mini", "anthropic/claude-haiku-5-5"]


def test_range_today_limits_by_model_rows(settings):
    conn = connect(settings.db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        _insert_usage(conn, id_="u1", model="m-today", prompt=1, completion=1, cost=0.001)
        _insert_usage(conn, id_="u2", model="m-earlier", prompt=1, completion=1, cost=0.001, at=NOW - timedelta(days=2))
        conn.execute("COMMIT")
        today_view = usage_summary(conn, range="today", now=NOW)
        month_view = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()
    assert [r["model"] for r in today_view["by_model"]] == ["m-today"]
    assert today_view["today"]["calls"] == 1
    assert today_view["month"]["calls"] == 2
    assert len(month_view["by_model"]) == 2


def test_null_cost_counts_tokens_but_not_money(settings):
    conn = connect(settings.db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        _insert_usage(conn, id_="u1", model="local/llama", provider="ollama", prompt=100, completion=50, cost=None)
        _insert_usage(conn, id_="u2", model="local/llama", provider="ollama", prompt=10, completion=5, cost=None)
        conn.execute("COMMIT")
        out = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()
    assert out["today"]["calls"] == 2
    assert out["today"]["prompt_tokens"] == 110 and out["today"]["completion_tokens"] == 55
    assert out["today"]["cost_usd"] == 0.0 and out["today"]["cost_krw"] == 0
    assert out["today"]["priced_calls"] == 0
    assert out["by_model"][0]["cost_krw"] == 0


def test_settings_control_model_cap_rate_and_usage_pct(settings):
    conn = connect(settings.db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        _insert_usage(conn, id_="u1", model="m", prompt=1, completion=1, cost=1.0)  # $1
        _set_setting(conn, SETTING_PRIMARY_MODEL, {"provider": "opengateway", "model": "anthropic/claude-haiku-5-5"})
        _set_setting(conn, SETTING_MONTHLY_CAP_KRW, 4000)
        _set_setting(conn, SETTING_USD_KRW_RATE, 1350)
        conn.execute("COMMIT")
        out = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()
    assert out["model"]["primary"] == "anthropic/claude-haiku-5-5"
    assert out["today"]["cost_krw"] == 1350
    assert out["budget"]["monthly_cap_krw"] == 4000
    assert out["budget"]["usd_krw_rate"] == 1350.0
    assert out["budget"]["used_pct"] == 33.8  # 1350 / 4000 = 33.75 → 33.8
    assert out["budget"]["monthly_cap_krw"] == 4000
    assert out["budget"]["used_pct"] >= 0


def test_cap_zero_means_no_cap(settings):
    conn = connect(settings.db_path)
    try:
        _set_setting(conn, SETTING_MONTHLY_CAP_KRW, 0)
        out = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()
    assert out["budget"]["monthly_cap_krw"] == 0
    assert out["budget"]["used_pct"] is None


def test_primary_model_accepts_plain_string(settings):
    conn = connect(settings.db_path)
    try:
        _set_setting(conn, SETTING_PRIMARY_MODEL, "openai/gpt-5-mini")
        out = usage_summary(conn, range="month", now=NOW)
    finally:
        conn.close()
    assert out["model"]["primary"] == "openai/gpt-5-mini"


def test_api_usage_requires_token(client, auth):
    r = client.get("/api/usage")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"
    assert client.get("/api/usage?range=month", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_api_usage_ok_and_range_validation(client, auth, settings):
    r = client.get("/api/usage?range=month", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["range"] == "month"
    assert set(body) >= {"range", "generated_at", "today", "month", "by_model", "budget", "model"}
    assert body["today"]["calls"] == 0
    assert body["budget"]["monthly_cap_krw"] > 0

    r_today = client.get("/api/usage?range=today", headers=auth)
    assert r_today.status_code == 200 and r_today.json()["range"] == "today"

    # 기본값은 month
    r_default = client.get("/api/usage", headers=auth)
    assert r_default.status_code == 200 and r_default.json()["range"] == "month"

    bad = client.get("/api/usage?range=year", headers=auth)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "validation_error"


def test_api_usage_reflects_inserted_rows(client, auth, settings):
    conn = connect(settings.db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        now = datetime.now(timezone(timedelta(hours=9)))
        conn.execute(
            "INSERT INTO llm_usage(id, purpose, provider, model, prompt_tokens, completion_tokens, cost_usd, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            ("u1", "chat", "opengateway", "anthropic/claude-haiku-5-5", 1000, 200, 0.005,
             now.isoformat(timespec="seconds")),
        )
        conn.execute("COMMIT")
    finally:
        conn.close()
    body = client.get("/api/usage?range=today", headers=auth).json()
    assert body["today"]["calls"] == 1
    assert body["today"]["prompt_tokens"] == 1000
    assert body["by_model"][0]["model"] == "anthropic/claude-haiku-5-5"
    assert "Bearer " not in str(body)
    assert TEST_TOKEN not in json.dumps(body)
