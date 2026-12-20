"""http_request 도구 + 외부 API 키(금고의 이름 있는 키) + 정책 판정 + /api/keys."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import policy
from broccoli.secrets.vault import Vault
from broccoli.tools import ToolContext, ToolError, get_tool

SECRET = "s3cr3t-value-9876"


class _EchoServer:
    """127.0.0.1 임시 포트의 아주 작은 에코 서버 — 받은 method/path/query/auth 여부/body 를 JSON 으로 돌려준다."""

    def __init__(self):
        self.received: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # 조용히
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
                record = {
                    "method": self.command,
                    "path": self.path,
                    "auth_ok": self.headers.get("Authorization") == f"Bearer {SECRET}",
                    "api_key_header": self.headers.get("X-API-KEY") == SECRET,
                    "content_type": self.headers.get("Content-Type", ""),
                    "body": body,
                    "had_secret_in_header": SECRET in json.dumps(dict(self.headers.items()), ensure_ascii=False),
                }
                outer.received.append(record)
                if self.path.startswith("/missing"):
                    payload = json.dumps({"error": "not found", "path": self.path}).encode("utf-8")
                    self.send_response(404)
                elif self.path.startswith("/created"):
                    payload = json.dumps({"saved": True, "echo": json.loads(body) if body else None}, ensure_ascii=False).encode("utf-8")
                    self.send_response(201)
                else:
                    payload = json.dumps({"ok": True, "method": self.command, "path": self.path,
                                          "auth_ok": record["auth_ok"], "api_key_header": record["api_key_header"],
                                          "content_type": record["content_type"]}, ensure_ascii=False).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def root(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def echo():
    server = _EchoServer()
    try:
        yield server
    finally:
        server.close()


def _ctx(tmp_path: Path, *, with_key: bool = True, allow_local: bool = True) -> ToolContext:
    settings = Settings(data_dir=tmp_path / "data", token="t")
    (settings.data_dir).mkdir(parents=True, exist_ok=True)
    if with_key:
        Vault(settings.data_dir / "vault.dat").set("named:demo", SECRET)
    return ToolContext(settings=settings, conn=None, allowed_folders=[], allow_local_fetch=allow_local)


def test_http_get_with_named_key_and_query(tmp_path, echo):
    ctx = _ctx(tmp_path)
    out = get_tool("http_request").handler({
        "url": echo.root + "/items", "query": {"q": "브로콜리", "n": 2}, "key": "demo",
    }, ctx)
    assert out["ok"] is True and out["status"] == 200 and out["method"] == "GET"
    assert out["json"]["method"] == "GET" and out["json"]["auth_ok"] is True
    assert "q=%EB%B8%8C%EB%A1%9C%EC%BD%9C%EB%A6%AC" in out["json"]["path"] and "n=2" in out["json"]["path"]
    assert echo.received[0]["had_secret_in_header"] is True        # 실제로는 금고 값이 헤더에 실려 나갔다
    assert SECRET not in json.dumps(out, ensure_ascii=False)       # 도구 출력에는 키가 절대 없다


def test_http_custom_key_header_prefix_and_headers(tmp_path, echo):
    ctx = _ctx(tmp_path)
    out = get_tool("http_request").handler({
        "url": echo.root + "/search", "key": "demo", "key_header": "X-API-KEY", "key_prefix": "",
        "headers": {"Accept-Language": "ko"},
    }, ctx)
    assert out["json"]["api_key_header"] is True and out["json"]["auth_ok"] is False
    assert SECRET not in json.dumps(out, ensure_ascii=False)


def test_http_post_json_body_and_error_status(tmp_path, echo):
    ctx = _ctx(tmp_path)
    out = get_tool("http_request").handler({
        "url": echo.root + "/created", "method": "POST", "body": {"name": "콜리", "count": 3},
    }, ctx)
    assert out["ok"] is True and out["status"] == 201
    assert out["json"]["echo"] == {"name": "콜리", "count": 3}
    assert echo.received[-1]["content_type"].startswith("application/json")
    assert json.loads(echo.received[-1]["body"])["count"] == 3

    missing = get_tool("http_request").handler({"url": echo.root + "/missing", "method": "DELETE"}, ctx)
    assert missing["ok"] is False and missing["status"] == 404 and "not found" in missing["text"]
    assert missing["json"]["error"] == "not found"


def test_http_rejects_unsafe_or_bad_requests(tmp_path, echo):
    ctx = _ctx(tmp_path)
    spec = get_tool("http_request")
    with pytest.raises(ToolError):
        spec.handler({"url": "ftp://example.com/x"}, ctx)
    with pytest.raises(ToolError):
        spec.handler({"url": echo.root + "/x", "method": "TRACE"}, ctx)
    with pytest.raises(ToolError):  # 헤더 인젝션
        spec.handler({"url": echo.root + "/x", "headers": {"X-Test": "a\r\nInjected: 1"}}, ctx)
    with pytest.raises(ToolError):
        spec.handler({"url": echo.root + "/x", "headers": {f"H{i}": "v" for i in range(11)}}, ctx)
    with pytest.raises(ToolError):  # GET 에 body
        spec.handler({"url": echo.root + "/x", "body": {"a": 1}}, ctx)
    with pytest.raises(ToolError):
        spec.handler({"url": echo.root + "/x", "query": ["not", "dict"]}, ctx)


def test_http_private_host_blocked_and_key_errors(tmp_path, echo):
    ctx_blocked = _ctx(tmp_path, allow_local=False)
    with pytest.raises(ToolError) as excinfo:
        get_tool("http_request").handler({"url": echo.root + "/x"}, ctx_blocked)
    assert excinfo.value.error_class == "policy"

    ctx = _ctx(tmp_path, with_key=False)
    with pytest.raises(ToolError) as excinfo:
        get_tool("http_request").handler({"url": echo.root + "/x", "key": "missing_key"}, ctx)
    assert "외부 API 키" in excinfo.value.message and excinfo.value.error_class == "permanent"
    with pytest.raises(ToolError):
        get_tool("http_request").handler({"url": echo.root + "/x", "key": "bad name!"}, ctx)


def test_policy_verdicts_for_http_request():
    get_args = {"url": "https://api.example.com/v1", "method": "GET"}
    post_args = {"url": "https://api.example.com/v1", "method": "POST"}
    assert policy.check("http_request", get_args, mode="approve")[0] == policy.VERDICT_ALLOW
    assert policy.check("http_request", {"url": "https://api.example.com/v1"}, mode="approve")[0] == policy.VERDICT_ALLOW  # 기본 GET
    assert policy.check("http_request", post_args, mode="approve")[0] == policy.VERDICT_APPROVAL
    assert policy.check("http_request", {"url": "https://x.y", "method": "DELETE"}, mode="approve")[0] == policy.VERDICT_APPROVAL
    assert policy.check("http_request", post_args, mode="autonomy")[0] == policy.VERDICT_APPROVAL  # 감사 H1: 자율 모드도 외부 쓰기는 승인
    assert policy.check("http_request", post_args, mode="readonly")[0] == policy.VERDICT_DENY
    assert policy.check("http_request", get_args, mode="readonly")[0] == policy.VERDICT_ALLOW
    # 감사 H2: 금고 키·사용자 헤더를 외부로 보내는 GET 은 승인 필요(읽기 전용은 거부)
    key_get = {"url": "https://api.example.com/v1", "method": "GET", "key": "weather"}
    assert policy.check("http_request", key_get, mode="approve")[0] == policy.VERDICT_APPROVAL
    assert policy.check("http_request", key_get, mode="autonomy")[0] == policy.VERDICT_APPROVAL
    assert policy.check("http_request", key_get, mode="readonly")[0] == policy.VERDICT_DENY
    hdr_get = {"url": "https://api.example.com/v1", "method": "GET", "headers": {"Authorization": "Bearer x"}}
    assert policy.check("http_request", hdr_get, mode="approve")[0] == policy.VERDICT_APPROVAL


def test_named_keys_api_roundtrip_and_secrecy(client, auth, settings):
    assert client.get("/api/keys").status_code == 401  # 토큰 필요
    assert client.get("/api/keys", headers=auth).json() == {"keys": [], "count": 0}

    bad = client.post("/api/keys", headers=auth, json={"name": "bad name!", "value": "x"})
    assert bad.status_code == 422
    assert client.post("/api/keys", headers=auth, json={"name": "weather", "value": "  "}).status_code == 422

    created = client.post("/api/keys", headers=auth, json={"name": "search_api_key", "value": SECRET})
    assert created.status_code == 201
    body = created.json()
    assert body["key"] == {"name": "search_api_key", "last4": SECRET[-4:]}
    assert SECRET not in created.text

    listed = client.get("/api/keys", headers=auth).json()
    assert listed["count"] == 1 and listed["keys"][0]["name"] == "search_api_key" and listed["keys"][0]["last4"] == SECRET[-4:]
    assert SECRET not in json.dumps(listed)

    # 금고 파일에는 DPAPI 암호문만 있다(평문 키 없음)
    vault_file = settings.data_dir / "vault.dat"
    assert vault_file.exists() and SECRET.encode("utf-8") not in vault_file.read_bytes()
    assert Vault(vault_file).get("named:search_api_key") == SECRET

    # 같은 이름으로 다시 저장하면 덮어쓴다
    again = client.post("/api/keys", headers=auth, json={"name": "search_api_key", "value": "new-secret-1111"})
    assert again.status_code == 201 and again.json()["key"]["last4"] == "1111"
    assert client.get("/api/keys", headers=auth).json()["count"] == 1

    deleted = client.delete("/api/keys/search_api_key", headers=auth)
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert client.get("/api/keys", headers=auth).json()["count"] == 0
    assert client.delete("/api/keys/search_api_key", headers=auth).status_code == 404
    assert client.delete("/api/keys/bad%20name", headers=auth).status_code == 422
