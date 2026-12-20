"""v0.6.1 — 키 금고 타이밍 · Hold 2초 안내 · 모델 배지/공급자 탭 · 유료 전용 모델 즉시 중단."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fakes.fake_llm import VALID_KEY
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import registry
from broccoli.llm.base import ProviderError

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"
TERMINAL = ("completed", "failed", "canceled")
EXACT_PAID = (
    "이 모델은 유료 결제 연결이 필요하거나 무료 등급 한도를 초과했어요. "
    "무료 키에서는 gemini-3.5-flash-lite 등을 선택해 주세요."
)


def _js(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _wait(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in TERMINAL:
            return status
        time.sleep(0.03)
    return status


def _events(client, auth, run_id):
    out = []
    with client.stream("GET", f"/api/runs/{run_id}/events", headers=auth) as resp:
        etype = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                etype = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                out.append((etype, json.loads(line.split(":", 1)[1].strip())))
    return out


def _calls(fake_llm):
    return [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


# ── 1. 키 금고 타이밍 · Hold 2초 ─────────────────────────────────────────
def test_vault_timings_and_hold_hint(client):
    v = _js("vault_ux.js")
    assert "SCRAMBLE_MS = 1000" in v
    assert "LOCK_HOLD_MS = 2000" in v
    assert "HOLD_MS = 2000" in v
    assert 'HOLD_HINT = "2초 동안 길게 눌러 주세요"' in v
    assert "var wait = opts.holdMs == null ? LOCK_HOLD_MS" in v
    assert "elapsed < ms" in v and "showHint();" in v
    assert "pointerup" in v and "keyup" in v
    # 세 화면 모두 잠금 Promise(스크램블 1초 + 유지 2초)를 기다린 뒤 전환/닫기
    wiz = _js("gemini_wizard.js")
    onb = _js("onboarding.js")
    settings = _js("settings.js")
    assert "Vault().scrambleLock(input, { length: wiz.keyLen, messageHost: statusHost })).then" in wiz
    assert "return lockKey(keyInput, keyLen);" in onb
    assert "Vault().scrambleLock(keyInput, { length: keyLen, messageHost: statusEl })).then" in settings
    # 홀드 버튼 안내 문구는 2초 기준
    assert "2초 길게 누르기" in settings
    assert "1초 길게" not in settings


# ── 2. 모델 배지 전부 채움 · 공급자 탭 정리 ──────────────────────────────
def test_model_tags_cover_every_chat_model(client):
    v = _js("vault_ux.js")
    assert 'STANDARD = "(표준)"' in v
    assert "gemini-4-hydrogen" in v and "gemini-4-helium" in v
    assert "return STANDARD;" in v
    assert "gemini-3.1-pro-preview" in v and "gemini-pro-latest" in v
    # 라벨이 비면 배지를 붙이지 않는 예전 동작(빈 태그)이 사라졌다
    assert "return STANDARD;" in v
    app = _js("app.js")
    assert "modelTagHtml(m.id)" in app
    # 상단 탭: 키 저장 또는 URL 저장으로 활성화한 공급자만
    assert "function providerActivated" in app
    assert "p.needs_key === true) return p.has_key === true" in app
    assert "p.needs_key === false) return p.base_url_set === true" in app
    assert "p.id === activeId" not in app[app.index("function providerActivated"):app.index("function providersForPicker")]
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert ".model-tag.standard" in css or ".model-tag {" in css


def test_providers_public_exposes_base_url_set(client, auth, settings):
    snap = client.get("/api/settings", headers=auth).json()
    by_id = {p["id"]: p for p in snap["providers"]}
    assert by_id["gemini"]["has_key"] is False and by_id["gemini"]["base_url_set"] is False
    assert by_id["custom"]["needs_key"] is False and by_id["custom"]["base_url_set"] is False
    assert by_id["local"]["needs_key"] is False and by_id["local"]["base_url_set"] is False

    r = client.put("/api/settings", headers=auth, json={"providers.custom.base_url": "http://127.0.0.1:9999/v1"})
    assert r.status_code == 200
    by_id = {p["id"]: p for p in r.json()["providers"]}
    assert by_id["custom"]["base_url_set"] is True
    assert by_id["local"]["base_url_set"] is False


# ── 3. 모델 필터: -omni-·argon 제외 ─────────────────────────────────────
def test_gemini_filter_excludes_omni_and_argon():
    for bad in ("gemini-omni-flash", "gemini-omni-2.5-pro", "models/gemini-omni-3.5-flash",
                "gemini-4-argon", "gemini-4-argon-lite"):
        assert not registry.is_chat_model("gemini", bad), bad
    for ok in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-carbon",
               "gemini-4-hydrogen", "gemini-4-helium"):
        assert registry.is_chat_model("gemini", ok), ok


# ── 4. 유료 전용 모델 판정과 고정 문구 ───────────────────────────────────
def test_paid_only_model_classification_and_exact_message():
    for pid in ("gemini-4-carbon", "gemini-4-neon", "gemini-4-pro", "gemini-4-ultra",
                "gemini-3.1-pro", "gemini-3.1-pro-preview", "gemini-3.8-pro",
                "gemini-pro-latest", "models/gemini-4-carbon"):
        assert registry.is_paid_only_model(pid), pid
    for free in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-2.5-flash",
                 "gemini-2.5-pro", "gpt-5"):
        assert not registry.is_paid_only_model(free), free
    assert registry.PAID_MODEL_HINT == EXACT_PAID
    assert registry.friendly_provider_message(ProviderError("Forbidden", "auth", 403)) == EXACT_PAID


def _setup_gemini_paid(client, auth, fake_llm, model="gemini-4-carbon", **extra):
    fake_llm.models = [model, "gemini-3.5-flash-lite"]
    client.post("/api/providers/gemini/key", headers=auth, json={"api_key": VALID_KEY})
    payload = {
        "llm.provider": "gemini",
        "providers.gemini.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "gemini", "model": model},
        "agent.api_max_retries": 2,
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text
    m = client.get("/api/providers/gemini/models?refresh=true", headers=auth)
    assert m.status_code == 200 and model in [x["id"] for x in m.json()["models"]], m.text


def test_paid_only_model_429_stops_without_fallback_or_retry(client, auth, fake_llm):
    _setup_gemini_paid(client, auth, fake_llm, "gemini-4-carbon")
    fake_llm.model_errors = {"gemini-4-carbon": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')}
    fake_llm.script = [_plan("respond", text="폴백이 답하면 안 돼요")]
    _sid, run_id = _start(client, auth, "유료 모델 429")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "rate_limit", status
    assert status["error"] == EXACT_PAID
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-4-carbon"]
    events = _events(client, auth, run_id)
    assert not [d for t, d in events if t == "retry"]
    assert not [d for t, d in events if t == "message"]


def test_paid_only_model_403_stops_without_fallback(client, auth, fake_llm):
    _setup_gemini_paid(client, auth, fake_llm, "gemini-4-neon")
    fake_llm.model_errors = {
        "gemini-4-neon": (403, '{"error":{"message":"permission denied for this model"}}')}
    fake_llm.script = [_plan("respond", text="폴백이 답하면 안 돼요")]
    _sid, run_id = _start(client, auth, "유료 모델 403")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "auth", status
    assert status["error"] == EXACT_PAID
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-4-neon"]
    assert not [d for t, d in _events(client, auth, run_id) if t == "retry"]


def test_free_model_429_still_falls_back(client, auth, fake_llm):
    """무료 모델 한도는 기존처럼 같은 키의 가벼운 모델로 이어 답한다(회귀 방지)."""
    fake_llm.models = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    client.post("/api/providers/gemini/key", headers=auth, json={"api_key": VALID_KEY})
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "gemini",
        "providers.gemini.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "gemini", "model": "gemini-3.8-flash"},
        "agent.api_max_retries": 0,
    })
    assert r.status_code == 200, r.text
    assert client.get("/api/providers/gemini/models?refresh=true", headers=auth).status_code == 200
    fake_llm.model_errors = {"gemini-3.8-flash": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')}
    fake_llm.script = [_plan("respond", text="flash-lite가 답했어요.")]
    _sid, run_id = _start(client, auth, "무료 모델 429")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
