"""v0.6.0 파트 A 백엔드 — 채팅 모델 필터·온보딩 기본 모델 분기·폴백 버그·타임아웃/재시도·kb_search 숨김·플래너 JSON 보강."""

from __future__ import annotations

import json
import time

import pytest

from fakes.fake_llm import VALID_KEY
from broccoli.core import kb as kb_core
from broccoli.core import planner, prompts, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import fallback, openai_compat as oc_module, registry
from broccoli.llm.base import ProviderError
from broccoli.llm.openai_compat import OpenAICompatProvider
from broccoli.secrets.vault import Vault
from broccoli.tools import tool_catalog_text

TERMINAL = ("completed", "failed", "canceled")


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


def _chat_bodies(fake_llm, model=None):
    out = [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    return [b for b in out if b.get("model") == model] if model else out


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _point_custom(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "agent.api_max_retries": 0,
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


# ── 1. 전 공급자 채팅 모델 필터 ──────────────────────────────────────────
def test_chat_model_filter_common_keywords_and_normalize():
    assert registry.normalize_model_id("models/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"
    assert registry.normalize_model_id("anthropic/claude-haiku-5-5") == "anthropic/claude-haiku-5-5"
    assert registry.normalize_model_id("openai/gpt-5-nano") == "openai/gpt-5-nano"

    for bad in (
        "gemini-nano-banana-3", "models/gemini-nano-banana-3", "gemini-3.1-flash-lite-image",
        "imagen-3.0-generate-002", "gemini-3.8-live", "gemini-4-live", "text-embedding-004",
        "gemini-3-deep-research", "gemini-3-computer-use", "gemini-3.8-tts",
    ):
        assert not registry.is_chat_model("gemini", bad), bad
    for bad in ("gpt-4o-audio-preview", "whisper-1", "tts-1", "dall-e-3", "sora-2",
                "text-embedding-3-large", "omni-moderation-latest", "gpt-4o-realtime", "image-1"):
        assert not registry.is_chat_model("openai", bad), bad

    # 채팅 모델은 유지 — 'nano' 자체는 제외 키워드가 아니다(OpenAI gpt-5-nano)
    assert registry.is_chat_model("openai", "gpt-5-nano")
    assert registry.is_chat_model("opengateway", "anthropic/claude-haiku-5-5")
    assert registry.is_chat_model("gemini", "models/gemini-3.8-flash")
    assert registry.is_chat_model("gemini", "gemini-3.5-flash-lite")
    # Gemini 기존 제외(preview/exp/gemma)도 유지
    assert not registry.is_chat_model("gemini", "gemini-2.5-flash-preview-05-20")
    assert not registry.is_chat_model("gemini", "gemma-3-27b")
    assert not registry.is_chat_model("openai", {"id": "gpt-4o", "extra": {"status": "retired"}})

    models = [
        {"id": "models/gemini-3.8-flash", "extra": {"owned_by": "google"}},
        {"id": "models/gemini-nano-banana-3"},
        "gemini-3.5-flash-lite",
        "models/gemini-3.1-flash-lite-image",
        "text-embedding-004",
    ]
    filtered = registry.filter_chat_models("gemini", models)
    assert [m["id"] if isinstance(m, dict) else m for m in filtered] == [
        "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    assert filtered[0]["extra"] == {"owned_by": "google"}


def test_models_endpoint_and_test_endpoint_filter_and_normalize_cache(client, auth, fake_llm, settings):
    fake_llm.models = [
        "models/gemini-3.8-flash", "models/gemini-3.5-flash-lite",
        "models/gemini-nano-banana-3", "models/gemini-3.1-flash-lite-image",
        "text-embedding-004",
    ]
    assert client.put("/api/settings", headers=auth, json={"providers.gemini.base_url": fake_llm.openai_base}).status_code == 200
    assert client.post("/api/providers/gemini/key", headers=auth, json={"api_key": VALID_KEY}).status_code == 200

    r = client.get("/api/providers/gemini/models?refresh=true", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["cached"] is False
    assert [m["id"] for m in body["models"]] == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    cached = client.get("/api/providers/gemini/models", headers=auth).json()
    assert cached["cached"] is True and [m["id"] for m in cached["models"]] == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]

    conn = connect(settings.db_path)
    try:
        stored = repo.get_setting(conn, registry.cache_ref("gemini"))
        assert [m["id"] for m in stored["models"]] == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    finally:
        conn.close()

    # /test 도 같은 필터·정규화로 캐시를 갱신한다
    fake_llm.models = ["models/gemini-3.8-flash", "models/gemini-nano-banana-3", "gemini-3.5-flash-lite"]
    t = client.post("/api/providers/gemini/test", headers=auth).json()
    assert t["ok"] is True, t
    assert t["sample"][0] == "gemini-3.5-flash-lite"
    conn = connect(settings.db_path)
    try:
        stored = repo.get_setting(conn, registry.cache_ref("gemini"))
        assert [m["id"] for m in stored["models"]] == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    finally:
        conn.close()


def test_fallback_chain_candidates_exclude_non_chat_and_normalize(client, auth, settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.provider", "gemini")
        repo.set_setting(conn, "llm.primary_model", {"provider": "gemini", "model": "gemini-3.8-flash"})
        repo.set_setting(conn, registry.cache_ref("gemini"), {"models": [
            {"id": "models/gemini-3.8-flash", "extra": {}},
            {"id": "models/gemini-3.5-flash-lite", "extra": {}},
            {"id": "models/gemini-nano-banana-3", "extra": {}},
            {"id": "models/gemini-3.1-flash-lite-image", "extra": {}},
        ]})
    finally:
        conn.close()
    body = client.get("/api/llm/fallback-chain", headers=auth).json()
    gem = body["candidates"]["gemini"]
    assert gem["models"] == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    assert "gemini-nano-banana-3" not in json.dumps(body)
    assert body["auto_ladder"] == ["gemini-3.5-flash-lite"]


# ── 2. 온보딩 경로별 기본 모델 ────────────────────────────────────────────
def test_pick_gemini_models_free_and_full_modes():
    models = [
        {"id": "models/gemini-3.8-flash"},
        {"id": "gemini-3.5-flash-lite"},
        {"id": "gemini-3.1-flash-lite-image"},
        {"id": "gemini-nano-banana-3"},
        {"id": "gemini-2.5-flash"},
        {"id": "gemini-2.5-flash-lite"},
    ]
    assert registry.pick_gemini_models(models) == {
        "primary": "gemini-3.8-flash", "aux": "gemini-3.5-flash-lite"}
    assert registry.pick_gemini_models(models, mode="full") == {
        "primary": "gemini-3.8-flash", "aux": "gemini-3.5-flash-lite"}
    assert registry.pick_gemini_models(models, mode="free") == {
        "primary": "gemini-3.5-flash-lite", "aux": "gemini-3.5-flash-lite"}
    assert registry.pick_gemini_models([]) == {
        "primary": registry.GEMINI_FALLBACK_MODELS[0], "aux": registry.GEMINI_FALLBACK_MODELS[1]}
    assert all(not str(v).startswith("models/") for v in registry.pick_gemini_models([]).values())
    assert registry.pick_gemini_models([], mode="free")["primary"] == registry.GEMINI_FALLBACK_MODELS[1]


def test_quick_setup_mode_free_and_full(client, auth, fake_llm, settings):
    fake_llm.models = ["models/gemini-3.8-flash", "models/gemini-3.5-flash-lite", "models/gemini-nano-banana-3"]
    client.put("/api/settings", headers=auth, json={"providers.gemini.base_url": fake_llm.openai_base})

    assert client.post("/api/providers/gemini/quick-setup", headers=auth,
                       json={"api_key": VALID_KEY, "mode": "nope"}).status_code == 422
    free = client.post("/api/providers/gemini/quick-setup", headers=auth,
                       json={"api_key": VALID_KEY, "mode": "free"}).json()
    assert free["ok"] is True
    assert free["primary"] == {"provider": "gemini", "model": "gemini-3.5-flash-lite"}
    assert free["aux"] == {"provider": "gemini", "model": "gemini-3.5-flash-lite"}
    assert VALID_KEY not in json.dumps(free)
    snap = client.get("/api/settings", headers=auth).json()["settings"]
    assert snap["llm.primary_model"] == free["primary"] and snap["llm.aux_model"] == free["aux"]


def test_quick_setup_default_full_picks_latest_flash_and_lite(client, auth, fake_llm, settings):
    fake_llm.models = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-nano-banana-3"]
    client.put("/api/settings", headers=auth, json={"providers.gemini.base_url": fake_llm.openai_base})
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": VALID_KEY}).json()
    assert body["ok"] is True
    assert body["primary"] == {"provider": "gemini", "model": "gemini-3.8-flash"}
    assert body["aux"] == {"provider": "gemini", "model": "gemini-3.5-flash-lite"}


def test_save_gemini_key_set_default_uses_cached_chat_models(client, auth, settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, registry.cache_ref("gemini"), {"at": "now", "models": [
            {"id": "models/gemini-3.8-flash", "extra": {}},
            {"id": "models/gemini-3.5-flash-lite", "extra": {}},
            {"id": "models/gemini-nano-banana-3", "extra": {}},
            {"id": "models/gemini-3.1-flash-lite-image", "extra": {}},
        ]})
    finally:
        conn.close()
    r = client.post("/api/providers/gemini/key", headers=auth,
                    json={"api_key": VALID_KEY, "set_default": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["has_key"] is True and body["default_model_set"] is True
    assert body["primary"] == {"provider": "gemini", "model": "gemini-3.8-flash"}
    assert body["aux"] == {"provider": "gemini", "model": "gemini-3.5-flash-lite"}
    assert VALID_KEY not in json.dumps(body)
    snap = client.get("/api/settings", headers=auth).json()["settings"]
    assert snap["llm.provider"] == "gemini"
    assert snap["llm.primary_model"] == body["primary"]
    assert snap["llm.aux_model"] == body["aux"]

    # set_default 가 없으면 기존 응답 형식 그대로(키 원문 없음)
    r2 = client.post("/api/providers/gemini/key", headers=auth, json={"api_key": VALID_KEY})
    assert r2.json() == {"ok": True, "has_key": True, "last4": VALID_KEY[-4:]}


# ── 3. 폴백: 비채팅 모델 절대 제외 ───────────────────────────────────────
def test_auto_ladder_never_includes_nano_banana_or_prefixed_ids(settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, registry.cache_ref("gemini"), {"models": [
            {"id": "models/gemini-3.8-flash", "extra": {}},
            {"id": "models/gemini-3.5-flash-lite", "extra": {}},
            {"id": "models/gemini-nano-banana-3", "extra": {}},
            {"id": "models/gemini-3.1-flash-lite-image", "extra": {}},
        ]})
        assert fallback.auto_ladder(conn, "gemini", "gemini-3.8-flash") == ["gemini-3.5-flash-lite"]
    finally:
        conn.close()
    # 명시 목록을 넘겨도 비채팅 모델은 걸러진다
    assert fallback.auto_ladder(
        None, "gemini", "gemini-3.8-flash",
        models=["gemini-nano-banana-3", "gemini-3.1-flash-lite-image", "models/gemini-3.5-flash-lite"],
    ) == ["gemini-3.5-flash-lite"]


# ── 4. 403/유료 전용 vs 429 안내 + runner 최종 오류 ──────────────────────
def test_friendly_provider_message_403_and_429():
    paid = registry.friendly_provider_message(ProviderError("Forbidden", "auth", 403))
    assert paid == registry.PAID_MODEL_HINT
    assert "유료 결제" in paid and "gemini-3.5-flash-lite" in paid
    limited = registry.friendly_provider_message(ProviderError("RESOURCE_EXHAUSTED", "rate_limit", 429))
    assert limited == registry.RATE_LIMIT_HINT
    # 상태 403 + 유료 전용 문구(400 등)도 같은 안내
    assert registry.friendly_provider_message(ProviderError("This model is paid only", "permanent", 400)) == registry.PAID_MODEL_HINT
    tr_paid = runner._translate_provider_error(ProviderError("Forbidden", "auth", 403), [])
    assert tr_paid.message == registry.PAID_MODEL_HINT and tr_paid.kind == "auth"
    tr_limited = runner._translate_provider_error(ProviderError("quota", "rate_limit", 429), [])
    assert tr_limited.message == registry.RATE_LIMIT_HINT


def test_chat_403_shows_paid_model_hint_as_run_error(client, auth, fake_llm):
    _point_custom(client, auth, fake_llm)
    fake_llm.fail = (403, '{"error":{"message":"permission denied for this model"}}')
    _sid, run_id = _start(client, auth, "403 테스트")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "auth"
    assert status["error"] == registry.PAID_MODEL_HINT
    assert len(_chat_bodies(fake_llm, "fake/model-a")) == 1


def test_chat_429_shows_rate_limit_hint_and_no_retry_event(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner as runner_module
    monkeypatch.setattr(runner_module, "RETRY_DELAYS", (0.0, 0.0))
    _point_custom(client, auth, fake_llm, **{"agent.api_max_retries": 2})
    fake_llm.model_errors = {"fake/model-a": (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')}
    _sid, run_id = _start(client, auth, "429 테스트")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "rate_limit"
    assert status["error"] == registry.RATE_LIMIT_HINT
    assert len(_chat_bodies(fake_llm, "fake/model-a")) == 1
    assert not [d for t, d in _events(client, auth, run_id) if t == "retry"]


# ── 5. 타임아웃 · 재시도 · 진행 이벤트 ───────────────────────────────────
def test_openai_compat_default_chat_timeout_30(monkeypatch):
    p = OpenAICompatProvider("x", "X", "http://127.0.0.1:1/v1", "key")
    assert p.timeout == 30.0

    class Resp:
        status_code = 200

        def __init__(self, payload):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._data

        def close(self):
            pass

    class FakeClient:
        def __init__(self):
            self.timeouts = []
            self.replies = []

        def build_request(self, method, url, content=None, headers=None, timeout=None):
            self.timeouts.append(timeout)
            return object()

        def send(self, req, stream=False):
            return Resp(self.replies.pop(0))

    fc = FakeClient()
    monkeypatch.setattr(oc_module, "shared_client", lambda: fc)

    fc.replies.append({"model": "m", "choices": [{"message": {"content": "ok"}}], "usage": {}})
    p.chat("m", [{"role": "user", "content": "hi"}])
    assert fc.timeouts[-1] == 30.0
    fc.replies.append({"model": "m", "choices": [{"message": {"content": "ok"}}], "usage": {}})
    p.chat("m", [{"role": "user", "content": "hi"}], timeout=7.0)
    assert fc.timeouts[-1] == 7.0
    fc.replies.append({"data": []})
    p.list_models()
    assert fc.timeouts[-1] == 15


def test_config_api_max_retries_default_and_clamp(settings):
    import tempfile
    from pathlib import Path
    from broccoli.config import Settings
    from broccoli.db.migrate import init_db

    with tempfile.TemporaryDirectory() as tmp:
        s = Settings(data_dir=Path(tmp) / "B", token="t", reflection_enabled=False,
                     scheduler_enabled=False, seed_builtin_skills=False)
        init_db(s.db_path)
        conn = connect(s.db_path)
        try:
            assert runner._config(conn)["api_max_retries"] == 1
            repo.set_setting(conn, "agent.api_max_retries", 2)
            assert runner._config(conn)["api_max_retries"] == 2
            repo.set_setting(conn, "agent.api_max_retries", 99)
            assert runner._config(conn)["api_max_retries"] == 2
            repo.set_setting(conn, "agent.api_max_retries", -3)
            assert runner._config(conn)["api_max_retries"] == 0
        finally:
            conn.close()


def test_transient_retry_emits_event_then_succeeds(client, auth, fake_llm, monkeypatch):
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _point_custom(client, auth, fake_llm, **{"agent.api_max_retries": 1})          # 명시 1회 재시도(최대 2회 시도)
    fake_llm.fail_next = [(503, '{"error":{"message":"The model is overloaded"}}')]
    fake_llm.script = [_plan("respond", text="다시 연결해서 답했어요.")]
    _sid, run_id = _start(client, auth, "503 재시도")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed", status
    assert len(_chat_bodies(fake_llm, "fake/model-a")) == 2
    retries = [d for t, d in _events(client, auth, run_id) if t == "retry"]
    assert len(retries) == 1
    assert retries[0] == {
        "attempt": 1, "max_retries": 1, "provider": "custom", "model": "fake/model-a",
        "text": "서버가 혼잡해 다시 연결하는 중이에요 (1/1)...",
    }
    assert json.loads(json.dumps(retries[0], ensure_ascii=False))["attempt"] == 1


def test_transient_failure_exhausted_fails_after_two_attempts(client, auth, fake_llm, monkeypatch):
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    _point_custom(client, auth, fake_llm, **{"agent.api_max_retries": 1})
    fake_llm.fail = (503, '{"error":{"message":"The model is overloaded"}}')
    _sid, run_id = _start(client, auth, "503 계속 실패")
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "transient"
    assert "일시적인 문제" in status["error"]
    assert len(_chat_bodies(fake_llm, "fake/model-a")) == 2
    assert len([d for t, d in _events(client, auth, run_id) if t == "retry"]) == 1


# ── 6. kb_search 노출 차단 ───────────────────────────────────────────────
def test_kb_search_hidden_when_no_sources_and_shown_when_sources_exist(settings):
    conn = connect(settings.db_path)
    try:
        cfg = runner._config(conn)
        assert cfg["kb_enabled"] is False
        names = [t.name for t in runner.available_tools(cfg)]
        assert "kb_search" not in names
        catalog = tool_catalog_text(runner.available_tools(cfg))
        system = prompts.build_system_prompt(goal="질문", tool_schemas=catalog, kb_enabled=False)
        assert "kb_search" not in catalog
        assert "kb_search" not in system
        # 기존 즉시 실패 도구 동작은 그대로(도구 정의·timeout_s 유지)
        from broccoli.tools import get_tool
        spec = get_tool("kb_search")
        assert spec is not None and spec.timeout_s == 5.0

        conn.execute(
            "INSERT INTO knowledge_sources(id,path,alias,status,created_at) VALUES (?,?,?,?,?)",
            ("ks_v060", "C:/docs", "테스트", "ready", "2026-12-19T00:00:00+09:00"))
        conn.commit()
        assert kb_core.has_sources(conn) is True
        cfg2 = runner._config(conn)
        assert cfg2["kb_enabled"] is True
        names2 = [t.name for t in runner.available_tools(cfg2)]
        assert "kb_search" in names2
        catalog2 = tool_catalog_text(runner.available_tools(cfg2))
        system2 = prompts.build_system_prompt(goal="질문", tool_schemas=catalog2, kb_enabled=True)
        assert "kb_search" in catalog2 and "kb_search" in system2
        # browser.enabled 없는 기존 호출 호환(kb_enabled 키 없으면 kb_search 유지)
        assert "kb_search" in [t.name for t in runner.available_tools({"browser_enabled": True})]
    finally:
        conn.close()


def test_runner_system_prompt_tool_list_toggles_kb_search(client, auth, fake_llm, settings):
    _point_custom(client, auth, fake_llm)
    fake_llm.script = [_plan("respond", text="답1")]
    _sid, run_id = _start(client, auth, "kb 없음")
    assert _wait(client, auth, run_id)["status"] == "completed"
    first_system = _chat_bodies(fake_llm)[-1]["messages"][0]["content"]
    assert "kb_search" not in first_system

    conn = connect(settings.db_path)
    try:
        conn.execute(
            "INSERT INTO knowledge_sources(id,path,alias,status,created_at) VALUES (?,?,?,?,?)",
            ("ks_v060_run", "C:/docs", "테스트", "ready", "2026-12-19T00:00:00+09:00"))
        conn.commit()
    finally:
        conn.close()
    fake_llm.script = [_plan("respond", text="답2")]
    _sid2, run_id2 = _start(client, auth, "kb 있음")
    assert _wait(client, auth, run_id2)["status"] == "completed"
    second_system = _chat_bodies(fake_llm)[-1]["messages"][0]["content"]
    assert "kb_search" in second_system and "내 자료(지식 베이스) 규칙" in second_system


# ── 7. 플래너 JSON 강건화 ────────────────────────────────────────────────
def test_planner_parse_plan_accepts_fences_explanations_and_trailing_commas():
    fenced = '```json\n{"action":"respond","text":"코드펜스 응답"}\n```'
    assert planner.parse_plan(fenced).text == "코드펜스 응답"

    explained = '설명입니다. {"action":"tool","tool":"fs_list","args":{"path":"C:/work","note":"a } b"},} 뒤 설명'
    plan = planner.parse_plan(explained)
    assert plan.action == "tool" and plan.tool == "fs_list"
    assert plan.args == {"path": "C:/work", "note": "a } b"}

    tricky = '{"action":"respond","text":"쉼표, } 중괄호, {유지}", "thought":"x",}'
    assert planner.parse_plan(tricky).text == "쉼표, } 중괄호, {유지}"
    assert planner.parse_plan('{"action":"respond","text":"끝에 쉼표,", }').text == "끝에 쉼표,"

    # 설명 문장에 깨진 중괄호가 먼저 있어도 뒤의 올바른 객체를 찾는다
    repaired = '형식은 {예시} 처럼. 실제 출력: {"action":"respond","text":"두 번째"}'
    assert planner.parse_plan(repaired).text == "두 번째"

    ask = planner.parse_plan('{"action":"ask_user","question":"어느 폴더인가요?"}')
    assert ask.action == "ask_user" and ask.question == "어느 폴더인가요?"


def test_planner_parse_plan_still_rejects_truly_broken_output():
    for bad in (
        "", "   ", "그냥 평문입니다", "[1, 2, 3]", '{"action":"respond"',
        "{not json}", '{"action":"unknown"}', '{"action":"respond","text":""}',
        '{"action":"tool"}', '{"action":"ask_user"}',
    ):
        with pytest.raises(planner.PlannerError):
            planner.parse_plan(bad)


def test_planner_streaming_parser_still_works():
    state: dict = {}
    started, delta = planner.partial_respond_delta('{"action":"respond","text":"안녕', state)
    assert started is True and delta == "안녕"
    started2, delta2 = planner.partial_respond_delta('{"action":"respond","text":"안녕하세요"}', state)
    assert started2 is True and delta2 == "하세요"
    assert planner.partial_respond_text('{"action":"respond","text":"안녕하세요"}') == "안녕하세요"


def test_prompts_require_single_json_object_and_keep_other_rules():
    p = planner.build_system_prompt("fs_list: 목록", 20)
    assert "JSON 객체 하나만" in p and "설명·코드펜스 없이" in p
    assert '{"action":"respond","text":' in p
    assert '{"action":"tool","tool":' in p
    assert '{"action":"ask_user","question":' in p

    jr = prompts.JSON_RULES
    assert "## 응답 형식" in jr and "JSON 객체 하나만" in jr and "설명 글이나" in jr
    assert '{"action":"respond","text":' in jr
    assert '{"action":"tool","tool":' in jr
    assert '{"action":"ask_user","question":' in jr
    assert "tool_batch" in jr
    # 기존 다른 규칙·테스트 문구는 유지
    assert "kb_search 는 질문당 최대 2회" in prompts.KB_RULES
    assert "검색 예산" in prompts.HARD_RULES
