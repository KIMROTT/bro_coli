"""M3-10: 공급자 단가 매핑 — 모델 캐시 pricing 으로 llm_usage.cost_usd 를 계산한다."""

from __future__ import annotations

import json
import time

import pytest

from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import registry
from broccoli.usage import usage_summary


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _seed_pricing(settings, provider_id: str, model: str, prompt: str, completion: str, **pricing_extra):
    conn = connect(settings.db_path)
    try:
        pricing = {"prompt": prompt, "completion": completion, **pricing_extra}
        repo.set_setting(conn, registry.cache_ref(provider_id), {
            "at": "2026-12-16T12:00:00+09:00",
            "models": [{"id": model, "extra": {"owned_by": "test", "pricing": pricing}}],
        })
    finally:
        conn.close()


def test_model_pricing_reads_provider_cache(settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "providers.opengateway.models_cache", {
            "at": "2026-12-16T13:00:00+09:00",
            "models": [{
                "id": "deepseek/deepseek-v4.1-flash-eco",
                "extra": {"owned_by": "deepseek", "pricing": {
                    "prompt": "0.00000003", "completion": "0.00000012",
                    "list": {"prompt": "0.0000003", "completion": "0.0000012"},
                }},
            }],
        })
        p = registry.model_pricing(conn, "opengateway", "deepseek/deepseek-v4.1-flash-eco")
        assert p == {"prompt": pytest.approx(3e-8), "completion": pytest.approx(1.2e-7)}
        # 대소문자 무시
        assert registry.model_pricing(conn, "opengateway", "DeepSeek/DeepSeek-V4.1-Flash-Eco") is not None
        # 캐시에 없는 모델은 None(토큰만 집계)
        assert registry.model_pricing(conn, "opengateway", "없는/모델") is None
        # 다른 공급자 캐시와 섞이지 않는다
        assert registry.model_pricing(conn, "openai", "deepseek/deepseek-v4.1-flash-eco") is None
    finally:
        conn.close()


def test_usage_cost_formula_and_edge_cases(settings):
    conn = connect(settings.db_path)
    try:
        class Local:
            local = True

        class Remote:
            local = False

        _seed_pricing(settings, "custom", "fake/model-a", "0.00000003", "0.00000012")
        # 11 * 3e-8 + 7 * 1.2e-7 = 1.17e-6 USD
        assert registry.usage_cost(conn, Remote(), "custom", "fake/model-a", 11, 7) == pytest.approx(1.17e-6, abs=1e-12)
        # 로컬은 단가와 무관하게 0.0
        assert registry.usage_cost(conn, Local(), "local", "llama3", 100, 50) == 0.0
        # 단가를 모르는 모델은 None
        assert registry.usage_cost(conn, Remote(), "custom", "fake/unknown", 100, 50) is None
        # 응답 모델명이 다르면 요청 모델명으로 폴백
        assert registry.usage_cost(conn, Remote(), "custom", "fake/model-a-2026", 11, 7,
                                   fallback_model="fake/model-a") == pytest.approx(1.17e-6, abs=1e-12)
        # 음수/불량 값은 무시
        repo.set_setting(conn, registry.cache_ref("custom"), {
            "models": [{"id": "bad/model", "extra": {"pricing": {"prompt": "-1", "completion": "abc"}}}],
        })
        assert registry.model_pricing(conn, "custom", "bad/model") is None
        # 할인 전 정가(list)만 있으면 그것을 쓴다
        repo.set_setting(conn, registry.cache_ref("custom"), {
            "models": [{"id": "list/model", "extra": {"pricing": {"list": {"prompt": "0.000001", "completion": "0.000002"}}}}],
        })
        assert registry.model_pricing(conn, "custom", "list/model") == {"prompt": 1e-6, "completion": 2e-6}
        # 무료 모델(0)은 단가를 아는 것으로 본다
        repo.set_setting(conn, registry.cache_ref("custom"), {
            "models": [{"id": "free/model", "extra": {"pricing": {"prompt": "0", "completion": "0"}}}],
        })
        assert registry.usage_cost(conn, Remote(), "custom", "free/model", 1000, 1000) == 0.0
    finally:
        conn.close()


def test_chat_run_records_priced_cost_and_usage_api_shows_it(client, settings, auth, fake_llm):
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "budget.usd_krw_rate": 1400,
        "budget.monthly_cap_krw": 10,
    })
    assert r.status_code == 200, r.text
    # 가짜 LLM 은 prompt 11 · completion 7 토큰을 돌려준다 → 0.0025 USD (₩3.5 → ₩4)
    _seed_pricing(settings, "custom", "fake/model-a", "0.0001", "0.0002")

    fake_llm.script = [_plan("respond", text="완료했어요.")]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "인사"}).json()["run_id"]
    deadline = time.time() + 8
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in ("completed", "failed", "canceled"):
            break
        time.sleep(0.04)
    assert status["status"] == "completed", status

    conn = connect(settings.db_path)
    try:
        row = conn.execute(
            "SELECT purpose, model, prompt_tokens, completion_tokens, cost_usd FROM llm_usage WHERE run_id = ?",
            (run_id,)).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row["purpose"] == "chat" and row["model"] == "fake/model-a"
    assert row["prompt_tokens"] == 11 and row["completion_tokens"] == 7
    assert row["cost_usd"] == pytest.approx(11 * 0.0001 + 7 * 0.0002, abs=1e-9)

    # 사용량 집계·API: priced_calls 가 잡히고 원화 비용·한도 사용률이 0이 아니게 된다
    conn = connect(settings.db_path)
    try:
        summary = usage_summary(conn, range="month")
    finally:
        conn.close()
    assert summary["month"]["priced_calls"] >= 1
    assert summary["month"]["cost_usd"] == pytest.approx(0.0025, abs=1e-9)
    api = client.get("/api/usage", headers=auth).json()
    assert api["month"]["priced_calls"] >= 1 and api["month"]["cost_krw"] == 4
    assert api["budget"]["used_pct"] == 40.0


def test_unpriced_provider_keeps_cost_null(client, settings, auth, fake_llm):
    """단가 정보를 주지 않는 공급자는 기존처럼 cost_usd NULL(토큰만 집계)."""
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    })
    assert r.status_code == 200, r.text
    fake_llm.script = [_plan("respond", text="완료했어요.")]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "인사"}).json()["run_id"]
    deadline = time.time() + 8
    while time.time() < deadline:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st["status"] in ("completed", "failed", "canceled"):
            break
        time.sleep(0.04)
    conn = connect(settings.db_path)
    try:
        row = conn.execute("SELECT cost_usd, prompt_tokens FROM llm_usage WHERE run_id = ?", (run_id,)).fetchone()
    finally:
        conn.close()
    assert row is not None and row["cost_usd"] is None and row["prompt_tokens"] == 11
