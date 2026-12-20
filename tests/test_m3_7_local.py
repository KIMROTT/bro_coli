"""M3-7 로컬 LLM 자동 감지 — 포트 파서 · 가짜 Ollama/LM Studio 서버 감지 · [이 서버 사용] API."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from broccoli.core import local_runtime
from m37_helpers import db_rows


class _FakeLocal:
    """루프백 포트에서 /api/tags(Ollama) 또는 /v1/models(OpenAI 호환)를 돌려주는 가짜 로컬 서버."""

    def __init__(self, *, ollama_models=None, openai_models=None):
        data = {"ollama": ollama_models, "openai": openai_models}

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _send(self, code, obj):
                raw = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == "/api/tags" and data["ollama"] is not None:
                    return self._send(200, {"models": [{"name": m} for m in data["ollama"]]})
                if self.path == "/v1/models" and data["openai"] is not None:
                    return self._send(200, {"object": "list", "data": [{"id": m} for m in data["openai"]]})
                self._send(404, {"error": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_parse_ports_valid_and_invalid():
    assert local_runtime.parse_ports("11434,1234, 8000") == [11434, 1234, 8000]
    assert local_runtime.parse_ports("11434 11434") == [11434]
    assert local_runtime.parse_ports([11434]) == [11434]
    for bad in ("abc", "0", "70000", "", "1,2,3,4,5,6,7,8,9", "11434;1234"):
        with pytest.raises(ValueError):
            local_runtime.parse_ports(bad)


def test_probe_fake_ollama_server():
    srv = _FakeLocal(ollama_models=["llama3:8b", "qwen3:4b"])
    try:
        found = local_runtime.probe_ports([srv.port])
        assert len(found) == 1
        item = found[0]
        assert item["kind"] == "ollama" and item["name"] == "Ollama"
        assert item["base_url"] == f"http://127.0.0.1:{srv.port}/v1"
        assert item["models"] == ["llama3:8b", "qwen3:4b"] and item["count"] == 2
    finally:
        srv.close()


def test_probe_fake_openai_compatible_server():
    srv = _FakeLocal(openai_models=["local-model-a"])
    try:
        found = local_runtime.probe_ports([srv.port])
        assert len(found) == 1
        item = found[0]
        assert item["kind"] == "openai_compat" and item["name"] == "로컬 OpenAI 호환 서버"
        assert item["models"] == ["local-model-a"] and item["base_url"].endswith("/v1")
    finally:
        srv.close()


def test_probe_closed_port_returns_empty():
    srv = _FakeLocal(openai_models=["x"])
    port = srv.port
    srv.close()
    assert local_runtime.probe_ports([port]) == []


def test_normalize_local_base_url_allows_loopback_only():
    assert local_runtime.normalize_local_base_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434/v1"
    assert local_runtime.normalize_local_base_url("http://127.0.0.1:1234/v1/") == "http://127.0.0.1:1234/v1"
    assert local_runtime.normalize_local_base_url("http://localhost:8000") == "http://localhost:8000/v1"
    for bad in ("http://192.168.0.5:11434", "https://127.0.0.1:11434", "http://127.0.0.1", "ftp://127.0.0.1:21",
                "not a url", ""):
        with pytest.raises(ValueError):
            local_runtime.normalize_local_base_url(bad)


def test_local_probe_and_use_api(client, auth, settings):
    srv = _FakeLocal(ollama_models=["llama3:8b", "qwen3:4b"])
    try:
        r = client.put("/api/settings", headers=auth, json={"local_runtime.detect_ports": str(srv.port)})
        assert r.status_code == 200, r.text
        probe = client.post("/api/local/probe", headers=auth, json={})
        assert probe.status_code == 200, probe.text
        data = probe.json()
        assert data["enabled"] is True and data["ports"] == [srv.port]
        assert [s["name"] for s in data["servers"]] == ["Ollama"]
        # GET 은 캐시를 돌려준다
        cached = client.get("/api/local/probe", headers=auth).json()
        assert cached["servers"][0]["base_url"] == data["servers"][0]["base_url"]
        # [이 서버 사용]
        srv_item = data["servers"][0]
        use = client.post("/api/local/use", headers=auth,
                          json={"base_url": srv_item["base_url"], "models": srv_item["models"]})
        assert use.status_code == 200, use.text
        res = use.json()
        assert res["ok"] and res["provider"] == "local" and res["count"] == 2
        assert res["primary_model"] == "llama3:8b"
        rows = {r["key"]: json.loads(r["value_json"]) for r in db_rows(settings, "SELECT key, value_json FROM app_settings")}
        assert rows["providers.local.base_url"] == srv_item["base_url"]
        assert rows["llm.provider"] == "local"
        assert rows["llm.primary_model"] == {"provider": "local", "model": "llama3:8b"}
        cache = rows["providers.local.models_cache"]
        assert [m["id"] for m in cache["models"]] == ["llama3:8b", "qwen3:4b"]
        # 비루프백 주소는 422
        bad = client.post("/api/local/use", headers=auth,
                          json={"base_url": "http://192.168.0.10:11434/v1", "models": []})
        assert bad.status_code == 422
        # 빈 주소 422
        assert client.post("/api/local/use", headers=auth, json={"base_url": "", "models": []}).status_code == 422
    finally:
        srv.close()


def test_local_probe_disabled_returns_empty(client, auth):
    srv = _FakeLocal(ollama_models=["m"])
    try:
        client.put("/api/settings", headers=auth, json={
            "local_runtime.enabled": False, "local_runtime.detect_ports": str(srv.port)})
        data = client.post("/api/local/probe", headers=auth, json={}).json()
        assert data["enabled"] is False and data["servers"] == []
        got = client.get("/api/local/probe", headers=auth).json()
        assert got["servers"] == []
    finally:
        srv.close()


def test_local_settings_validation(client, auth):
    for bad in ({"local_runtime.detect_ports": "abc"}, {"local_runtime.detect_ports": "99999"},
                {"local_runtime.detect_ports": ""}, {"local_runtime.enabled": "yes"}):
        r = client.put("/api/settings", headers=auth, json=bad)
        assert r.status_code == 422, bad
    ok = client.put("/api/settings", headers=auth, json={"local_runtime.detect_ports": " 11434 , 1234 "})
    assert ok.status_code == 200 and ok.json()["settings"]["local_runtime.detect_ports"] == "11434,1234"


def test_start_probe_async_gated_by_settings_flag(settings, tmp_path):
    from broccoli.config import Settings
    s = Settings(data_dir=tmp_path / "off", token="t", local_runtime_enabled=False)
    assert local_runtime.start_probe_async(s) is None
