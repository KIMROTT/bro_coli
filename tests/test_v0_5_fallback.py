"""v0.5.0 — 동일 키 내 모델 자동 폴백 체인 (fallback.py · runner · 설정 API·개발자 UI)."""

from __future__ import annotations

import json
import time

from fakes.fake_llm import VALID_KEY
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import fallback, registry
from broccoli.secrets.vault import Vault

TERMINAL = ("completed", "failed", "canceled")
GEMINI_MODELS = ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite", "text-embedding-004"]
HINT = "무료 호출 한도에 잠시 도달했어요. 약 1분 뒤 다시 시도하거나 설정에서 다른 키를 연결할 수 있어요."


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


def _calls(fake_llm, model=None):
    out = [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    return [b for b in out if b.get("model") == model] if model else out


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _setup_gemini(client, auth, fake_llm, models=None, **extra):
    """Gemini 키 등록 · 가짜 서버 주소 · 모델 캐시 · 1순위 모델(Pro) 설정."""
    fake_llm.models = list(models or GEMINI_MODELS)
    client.post("/api/providers/gemini/key", headers=auth, json={"api_key": VALID_KEY})
    payload = {
        "llm.provider": "gemini",
        "providers.gemini.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "gemini", "model": "gemini-2.5-pro"},
        "agent.api_max_retries": 0,
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text
    m = client.get("/api/providers/gemini/models?refresh=true", headers=auth)
    expected = [x for x in fake_llm.models if "embedding" not in x.lower()]
    assert m.status_code == 200 and len(m.json()["models"]) == len(expected), m.text


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


# ── 1. 순수 규칙: 등급 · 자동 사다리 ─────────────────────────────────────
def test_model_tier_and_auto_ladder_rules(settings):
    assert fallback.model_tier("gemini-2.5-pro") == 3
    assert fallback.model_tier("gemini-2.5-flash") == 1
    assert fallback.model_tier("gemini-2.5-flash-lite") == 0
    assert fallback.model_tier("claude-opus-4-1") == 3
    assert fallback.model_tier("claude-sonnet-4-5") == 2
    assert fallback.model_tier("claude-haiku-4-5") == 0
    assert fallback.model_tier("gpt-4o-mini") == 0

    # Pro → 가까운 등급(Flash) 먼저, 다음 Flash-Lite · 퇴역·비채팅·다른 계열 제외
    models = [
        {"id": "gemini-2.5-pro"},
        {"id": "gemini-2.5-flash"},
        {"id": "gemini-2.5-flash-lite"},
        {"id": "gemini-2.5-flash-preview-05-20"},
        {"id": "gemma-3-27b"},
    ]
    ids = [m["id"] for m in models]
    assert fallback.auto_ladder(None, "gemini", "gemini-2.5-pro", models=ids) == [
        "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    # Flash → Flash-Lite 하나, Flash-Lite → 없음
    assert fallback.auto_ladder(None, "gemini", "gemini-2.5-flash", models=ids) == ["gemini-2.5-flash-lite"]
    assert fallback.auto_ladder(None, "gemini", "gemini-2.5-flash-lite", models=ids) == []
    # 계열이 다르면 내려가지 않는다(다른 공급자 모델이 섞인 목록이어도 안전)
    mixed = ["claude-opus-4-1", "claude-sonnet-4-5", "claude-haiku-4-5", "gemini-2.5-flash"]
    assert fallback.auto_ladder(None, "anthropic", "claude-opus-4-1", models=mixed) == [
        "claude-sonnet-4-5", "claude-haiku-4-5"]
    # 캐시 경로: 퇴역(retired) 모델은 후보에서 빠진다
    cache_models = models + [{"id": "gemini-2.0-flash", "extra": {"status": "retired"}}]
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "providers.gemini.models_cache", {"models": cache_models})
        assert fallback.auto_ladder(conn, "gemini", "gemini-2.5-pro") == [
            "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    finally:
        conn.close()


def test_is_fallback_kind_only_rate_limit_and_transient():
    assert fallback.is_fallback_kind("rate_limit") and fallback.is_fallback_kind("transient")
    for kind in ("auth", "permanent", "policy", "canceled", None, ""):
        assert not fallback.is_fallback_kind(kind)


# ── 2. resolve_chain: 키가 등록된 공급자만 ───────────────────────────────
def test_resolve_chain_same_key_only_and_never_unregistered_provider(settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.primary_model", {"provider": "gemini", "model": "gemini-2.5-pro"})
        repo.set_setting(conn, "providers.gemini.models_cache", {
            "models": [{"id": m, "extra": {}} for m in GEMINI_MODELS]})
        # 키가 없으면 자동 후보가 없다
        vault = Vault(settings.data_dir / "vault.dat")
        assert fallback.resolve_chain(conn, vault) == [
            {"provider": "gemini", "model": "gemini-2.5-pro", "source": "primary"}]

        vault.set("provider.gemini.api_key", VALID_KEY)
        chain = fallback.resolve_chain(conn, vault)
        assert chain == [
            {"provider": "gemini", "model": "gemini-2.5-pro", "source": "primary"},
            {"provider": "gemini", "model": "gemini-2.5-flash", "source": "auto"},
            {"provider": "gemini", "model": "gemini-2.5-flash-lite", "source": "auto"},
        ]

        # 명시 폴백: 키가 등록된 다른 공급자는 통과, 키 없는 공급자는 조용히 제외
        vault.set("provider.anthropic.api_key", VALID_KEY)
        repo.set_setting(conn, "llm.fallback_models", [
            {"provider": "anthropic", "model": "claude-haiku-4-5"},
            {"provider": "openai", "model": "gpt-4o-mini"},          # 키 없음 → 제외
        ])
        chain = fallback.resolve_chain(conn, vault)
        assert [t["source"] for t in chain] == ["primary", "explicit", "auto", "auto"]  # 확정 D2: 명시 → 자동
        assert chain[1] == {"provider": "anthropic", "model": "claude-haiku-4-5", "source": "explicit"}
        assert all("openai" not in t["provider"] for t in chain)

        # 자동 폴백 끄기 → 명시만 남는다
        chain_off = fallback.resolve_chain(conn, vault, auto_enabled=False)
        assert [t["model"] for t in chain_off] == ["gemini-2.5-pro", "claude-haiku-4-5"]

        # 개발자 모드 순서 지정이 자동 규칙을 대체한다
        repo.set_setting(conn, "llm.auto_fallback_order", {"gemini": ["gemini-2.5-flash-lite"]})
        chain_custom = fallback.resolve_chain(conn, vault)
        assert [t["model"] for t in chain_custom] == [
            "gemini-2.5-pro", "claude-haiku-4-5", "gemini-2.5-flash-lite"]

        # 폴백 합계 상한 3개
        repo.set_setting(conn, "llm.fallback_models", [
            {"provider": "gemini", "model": "gemini-2.0-pro"},
            {"provider": "anthropic", "model": "claude-sonnet-4-5"},
            {"provider": "anthropic", "model": "claude-haiku-4-5"},
        ])
        repo.set_setting(conn, "llm.auto_fallback_order", None)
        assert len(fallback.resolve_chain(conn, vault)) == 1 + fallback.MAX_CHAIN_FALLBACKS
    finally:
        conn.close()


def test_resolve_chain_excludes_local_and_custom_from_auto(settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.primary_model", {"provider": "custom", "model": "gpt-x-pro"})
        repo.set_setting(conn, "providers.custom.models_cache", {"models": [{"id": "gpt-x-mini", "extra": {}}]})
        assert fallback.resolve_chain(conn, None) == [
            {"provider": "custom", "model": "gpt-x-pro", "source": "primary"}]   # 직접 입력 공급자는 자동 체인 없음
    finally:
        conn.close()


# ── 3. runner 통합: 429·503 자동 폴백 ────────────────────────────────────
def test_429_auto_falls_back_to_same_key_flash_quietly_in_simple_mode(client, auth, fake_llm, settings, monkeypatch):
    from broccoli.core import runner
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup_gemini(client, auth, fake_llm)          # ui.mode 미설정 = 일반 모드
    fake_llm.model_errors = {"gemini-2.5-pro": (429, '{"error":{"message":"RESOURCE_EXHAUSTED: quota"}}')}
    fake_llm.script = [_plan("respond", text="Flash가 대신 답했어요.")]

    sid, run_id = _start(client, auth, "한도 테스트")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status

    # Pro 는 429 라 재시도 없이 한 번만, 다음은 같은 키의 Flash (Flash-Lite 아님, 다른 공급자 아님)
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-2.5-pro", "gemini-2.5-flash"]
    events = _events(client, auth, run_id)
    # 일반 모드: 조용히 동작 — 폴백 안내(notice) 없음 (확정 D3)
    assert not [d for t, d in events if t == "notice"]
    assert any(d.get("text") == "Flash가 대신 답했어요." for t, d in events if t == "message")
    usage = _db(settings, "SELECT provider, model, purpose FROM llm_usage WHERE run_id = ?", (run_id,))
    assert usage == [{"provider": "gemini", "model": "gemini-2.5-flash", "purpose": "chat"}]


def test_429_auto_fallback_emits_notice_in_developer_mode(client, auth, fake_llm, settings, monkeypatch):
    from broccoli.core import runner
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup_gemini(client, auth, fake_llm, **{"ui.mode": "developer"})
    fake_llm.model_errors = {"gemini-2.5-pro": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')}
    fake_llm.script = [_plan("respond", text="개발자 모드 답변")]

    _sid, run_id = _start(client, auth, "한도 테스트")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    events = _events(client, auth, run_id)
    notices = [d.get("text", "") for t, d in events if t == "notice"]
    assert any("자동 전환" in n and "gemini-2.5-flash" in n for n in notices), notices


def test_transient_503_also_auto_falls_back_and_chain_reaches_flash_lite(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup_gemini(client, auth, fake_llm)
    fake_llm.model_errors = {
        "gemini-2.5-pro": (503, '{"error":{"message":"The model is overloaded"}}'),
        "gemini-2.5-flash": (503, '{"error":{"message":"The model is overloaded"}}'),
    }
    fake_llm.script = [_plan("respond", text="Flash-Lite가 답했어요.")]
    _sid, run_id = _start(client, auth, "503 테스트")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"]


def test_all_candidates_429_shows_single_friendly_message(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup_gemini(client, auth, fake_llm)
    fake_llm.model_errors = {
        "gemini-2.5-pro": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}'),
        "gemini-2.5-flash": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}'),
        "gemini-2.5-flash-lite": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}'),
    }
    _sid, run_id = _start(client, auth, "전부 한도")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "rate_limit"
    assert status["error"] == HINT
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"]


def test_auth_error_on_primary_does_not_fall_back(client, auth, fake_llm):
    _setup_gemini(client, auth, fake_llm)
    fake_llm.model_errors = {"gemini-2.5-pro": (401, '{"error":{"message":"Invalid API key"}}')}
    fake_llm.script = [_plan("respond", text="오면 안 되는 답")]
    _sid, run_id = _start(client, auth, "키 오류")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "auth"
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-2.5-pro"]


def test_auto_fallback_toggle_off_disables_same_key_chain(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _setup_gemini(client, auth, fake_llm, **{"llm.auto_fallback": False})
    fake_llm.model_errors = {"gemini-2.5-pro": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')}
    _sid, run_id = _start(client, auth, "자동 폴백 끔")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["error"] == HINT
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-2.5-pro"]


def test_unregistered_other_provider_in_explicit_fallbacks_is_skipped(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    # Anthropic 키는 넣지 않는다 — 명시 폴백에만 적어 둔 상태
    _setup_gemini(client, auth, fake_llm, **{
        "llm.fallback_models": [{"provider": "anthropic", "model": "claude-haiku-4-5"}]})
    fake_llm.model_errors = {"gemini-2.5-pro": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')}
    fake_llm.script = [_plan("respond", text="같은 키 Flash가 답했어요.")]
    _sid, run_id = _start(client, auth, "미등록 공급자")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    # Anthropic 은 시도하지 않고 같은 Gemini 키의 Flash 로 넘어간다
    assert [b["model"] for b in _calls(fake_llm)] == ["gemini-2.5-pro", "gemini-2.5-flash"]


# ── 4. 설정 API · 개발자 UI ──────────────────────────────────────────────
def test_auto_fallback_settings_validation_and_chain_api(client, auth, fake_llm, settings):
    assert client.put("/api/settings", headers=auth, json={"llm.auto_fallback": "yes"}).status_code == 422
    ok = client.put("/api/settings", headers=auth, json={"llm.auto_fallback": False})
    assert ok.status_code == 200 and ok.json()["settings"]["llm.auto_fallback"] is False
    for bad in ("nope", ["gemini"], {"unknown": ["m"]}, {"gemini": "not-list"}, {"gemini": [1]},
                {"gemini": ["m1", "m2", "m3", "m4", "m5", "m6"]}):
        assert client.put("/api/settings", headers=auth, json={"llm.auto_fallback_order": bad}).status_code == 422, bad
    good = {"gemini": ["gemini-2.5-flash-lite", "gemini-2.5-flash"]}
    r = client.put("/api/settings", headers=auth, json={"llm.auto_fallback_order": good, "llm.auto_fallback": True})
    assert r.status_code == 200 and r.json()["settings"]["llm.auto_fallback_order"] == good
    assert client.put("/api/settings", headers=auth, json={"llm.auto_fallback_order": None}).status_code == 200

    _setup_gemini(client, auth, fake_llm)
    body = client.get("/api/llm/fallback-chain", headers=auth).json()
    assert body["primary"] == {"provider": "gemini", "model": "gemini-2.5-pro"}
    assert [t["model"] for t in body["chain"]] == ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    assert [t["source"] for t in body["chain"]] == ["primary", "auto", "auto"]
    assert body["auto_fallback"] is True and body["auto_ladder"] == ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    gem = body["candidates"]["gemini"]
    assert gem["has_key"] is True and "gemini-2.5-flash" in gem["models"]
    assert body["candidates"]["openai"]["has_key"] is False
    assert "local" not in body["candidates"] and "custom" not in body["candidates"]


def test_developer_mode_settings_has_chain_panel(client):
    js = client.get("/settings.js").text
    assert 'id="m34-chain-box"' in js and 'id="m34-auto-fallback"' in js
    assert "/api/llm/fallback-chain" in js
    assert "자동 폴백 체인" in js and "지금 시도 순서" in js
    assert 'data-chain-up' in js and 'data-chain-down' in js and 'data-chain-del' in js
    assert "자동 규칙으로 되돌리기" in js
    css = client.get("/style.css").text
    assert ".chain-list" in css and ".chain-row" in css
