"""설정·키 금고·모델 목록·연결 테스트·대화(SSE·사용량) API — 가짜 공급자로 네트워크 없이."""

from __future__ import annotations

import json
import time

from conftest import TEST_TOKEN
from fakes.fake_llm import VALID_KEY
from broccoli.secrets.vault import Vault


def _put(client, auth, **kv):
    return client.put("/api/settings", headers=auth, json=kv)


def _wait_run(client, auth, run_id, timeout=6.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in ("completed", "failed", "canceled"):
            return status
        time.sleep(0.05)
    return status


def _sse_events(client, auth, run_id):
    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events", headers=auth) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        etype = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                etype = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                events.append((etype, json.loads(line.split(":", 1)[1].strip())))
    return events


def test_settings_endpoints_require_token(client, fake_llm):
    assert client.get("/api/settings").status_code == 401
    assert client.put("/api/settings", json={"llm.provider": "openai"}).status_code == 401
    assert client.post("/api/providers/openai/key", json={"api_key": VALID_KEY}).status_code == 401
    assert client.get("/api/providers/openai/models").status_code == 401
    assert client.post("/api/providers/openai/test").status_code == 401
    assert client.post("/api/sessions", json={}).status_code == 401


def test_settings_snapshot_and_update(client, auth):
    r = client.get("/api/settings", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert [p["id"] for p in body["providers"]] == ["gemini", "anthropic", "openai", "opengateway", "custom", "local"]
    assert all(p["has_key"] is False and p["last4"] is None for p in body["providers"])
    gw = [p for p in body["providers"] if p["id"] == "opengateway"][0]
    assert gw["base_url"] == "https://apis.opengateway.ai/v1" and gw["needs_key"] is True
    assert [p for p in body["providers"] if p["id"] == "local"][0]["local"] is True

    r2 = _put(client, auth, **{
        "llm.provider": "opengateway",
        "budget.monthly_cap_krw": 5000,
        "llm.primary_model": {"provider": "opengateway", "model": "anthropic/claude-haiku-5-5"},
    })
    assert r2.status_code == 200
    assert r2.json()["settings"]["budget.monthly_cap_krw"] == 5000
    assert r2.json()["settings"]["llm.primary_model"]["model"] == "anthropic/claude-haiku-5-5"

    assert _put(client, auth, **{"llm.provider": "nope"}).status_code == 422
    assert _put(client, auth, **{"hack.key": 1}).status_code == 422
    assert _put(client, auth, approval_mode="yolo").status_code == 200
    assert _put(client, auth, approval_mode="nonsense").status_code == 422
    assert _put(client, auth, **{"providers.custom.base_url": "http://127.0.0.1:1/v1"}).status_code == 200
    assert _put(client, auth, **{"providers.unknown.base_url": "http://x"}).status_code == 422


def test_key_saved_encrypted_and_never_echoed(client, auth, settings):
    r = client.post("/api/providers/opengateway/key", headers=auth, json={"api_key": VALID_KEY})
    assert r.status_code == 200
    body = r.json()
    assert body == {"ok": True, "has_key": True, "last4": VALID_KEY[-4:]}
    assert VALID_KEY not in json.dumps(body)

    snap = client.get("/api/settings", headers=auth).json()
    gw = [p for p in snap["providers"] if p["id"] == "opengateway"][0]
    assert gw["has_key"] is True and gw["last4"] == VALID_KEY[-4:]
    assert VALID_KEY not in json.dumps(snap)

    vault_file = settings.data_dir / "vault.dat"
    assert vault_file.exists() and VALID_KEY.encode() not in vault_file.read_bytes()

    assert client.post("/api/providers/opengateway/key", headers=auth, json={"api_key": "short"}).status_code == 422
    assert client.post("/api/providers/nope/key", headers=auth, json={"api_key": VALID_KEY}).status_code == 404

    d = client.delete("/api/providers/opengateway/key", headers=auth)
    assert d.status_code == 200 and d.json() == {"ok": True, "has_key": False}
    assert not Vault(settings.data_dir / "vault.dat").has("provider.opengateway.api_key")


def test_models_list_cache_refresh_and_errors(client, auth, fake_llm):
    _put(client, auth, **{"providers.custom.base_url": fake_llm.openai_base})
    r = client.get("/api/providers/custom/models", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert [m["id"] for m in body["models"]] == ["fake/model-a", "fake/model-b"] and body["cached"] is False
    assert client.get("/api/providers/custom/models", headers=auth).json()["cached"] is True
    assert client.get("/api/providers/custom/models?refresh=true", headers=auth).json()["cached"] is False

    # Anthropic 형식도 같은 경로 규칙으로 목록을 받는다
    client.post("/api/providers/anthropic/key", headers=auth, json={"api_key": VALID_KEY})
    _put(client, auth, **{"providers.anthropic.base_url": fake_llm.root})
    r_a = client.get("/api/providers/anthropic/models", headers=auth)
    assert r_a.status_code == 200 and len(r_a.json()["models"]) == 2

    # 키 없음 → 502 provider_error(auth)
    e = client.get("/api/providers/openai/models", headers=auth)
    assert e.status_code == 502
    assert e.json()["error"]["code"] == "provider_error" and e.json()["error"]["kind"] == "auth"
    assert "API 키를 먼저" in e.json()["error"]["message"]


def test_connection_test_ok_and_fail(client, auth, fake_llm):
    t0 = client.post("/api/providers/openai/test", headers=auth).json()
    assert t0["ok"] is False and t0["kind"] == "auth" and "키를 먼저" in t0["message"]

    _put(client, auth, **{"providers.custom.base_url": fake_llm.openai_base})
    t1 = client.post("/api/providers/custom/test", headers=auth).json()
    assert t1["ok"] is True and t1["kind"] == "ok" and t1["count"] == 2
    assert t1["sample"] == ["fake/model-a", "fake/model-b"] and "모델 2개" in t1["message"]

    client.post("/api/providers/opengateway/key", headers=auth, json={"api_key": "sk-wrong-000000000"})
    _put(client, auth, **{"providers.opengateway.base_url": fake_llm.openai_base})
    t2 = client.post("/api/providers/opengateway/test", headers=auth).json()
    assert t2["ok"] is False and t2["kind"] == "auth" and "거부" in t2["message"]
    assert "sk-wrong-000000000" not in json.dumps(t2)


def test_chat_flow_streams_and_records_usage(client, auth, fake_llm, settings):
    _put(client, auth, **{
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    })
    fake_llm.script = ['{"action":"respond","text":"안녕하세요, 저는 콜리예요."}']
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "안녕 콜리"})
    assert r.status_code == 200
    run_id = r.json()["run_id"]
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed", status

    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["content"] == "안녕하세요, 저는 콜리예요."

    usage = client.get("/api/usage?range=today", headers=auth).json()
    assert usage["today"]["calls"] == 1
    assert (usage["today"]["prompt_tokens"], usage["today"]["completion_tokens"]) == (11, 7)
    assert usage["by_model"][0]["model"] == "fake/model-a"

    events = _sse_events(client, auth, run_id)
    types = [t for t, _ in events]
    assert "message" in types and types[-1] == "done"
    assert any(d.get("text") == "안녕하세요, 저는 콜리예요." for t, d in events if t == "message")
    assert events[-1][1]["status"] == "completed"

    sessions = client.get("/api/sessions", headers=auth).json()
    assert sessions[0]["title"] == "안녕 콜리" and sessions[0]["last_message"].startswith("안녕하세요")

    # 토큰·키가 이벤트에 섞이지 않는다
    assert TEST_TOKEN not in json.dumps(events) and VALID_KEY not in json.dumps(events)


def test_primary_failure_falls_back_to_second_model(client, auth, fake_llm, monkeypatch):
    from broccoli.core import runner

    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))  # 재시도 대기(1s·2s)는 테스트에서 0으로
    _put(client, auth, **{
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "llm.fallback_model": {"provider": "custom", "model": "fake/model-b"},
        "ui.mode": "developer",   # v0.5.0: 폴백 안내(notice)는 개발자 모드에서만 남긴다
    })
    fake_llm.fail_models = {"fake/model-a"}
    fake_llm.script = ['{"action":"respond","text":"2순위 모델이 답했어요."}']
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "폴백 테스트"}).json()["run_id"]
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed", status

    events = _sse_events(client, auth, run_id)
    types = [t for t, _ in events]
    assert "notice" in types and types[-1] == "done"
    assert any("2순위 모델" in d.get("text", "") for t, d in events if t == "notice")
    assert any(d.get("text") == "2순위 모델이 답했어요." for t, d in events if t == "message")
    usage = client.get("/api/usage?range=today", headers=auth).json()
    assert usage["by_model"][0]["model"] == "fake/model-b" and usage["today"]["calls"] == 1


def test_no_model_configured_gives_korean_error(client, auth):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "안녕"}).json()["run_id"]
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "failed"
    assert "모델이 아직 정해지지 않았어요" in status["error"]
    events = _sse_events(client, auth, run_id)
    assert events[0][0] == "error" and events[-1][0] == "done"
    assert events[-1][1]["status"] == "failed"

    assert client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "   "}).status_code == 422
    assert client.post("/api/sessions/nope/messages", headers=auth, json={"content": "hi"}).status_code == 404
    assert client.get("/api/sessions/nope/messages", headers=auth).status_code == 404
    assert client.get("/api/runs/nope", headers=auth).status_code == 404
