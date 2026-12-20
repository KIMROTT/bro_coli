"""/api/health 와 실행 토큰 인증."""

from __future__ import annotations

from conftest import TEST_TOKEN


def test_health_without_token(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["name"] == "브로콜리"
    assert body["port"] == 8765
    assert body["version"]
    assert TEST_TOKEN not in r.text


def test_api_without_token_is_401(client):
    r = client.get("/api/anything")
    assert r.status_code == 401
    assert r.json() == {
        "error": {
            "code": "unauthorized",
            "message": "인증 토큰이 없거나 올바르지 않습니다. 앱을 다시 실행해 주세요.",
        }
    }


def test_api_with_wrong_token_is_401(client):
    r = client.get("/api/anything", headers={"Authorization": "Bearer wrong-token"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_api_with_token_passes_auth_but_unknown_path_is_404(client, auth):
    r = client.get("/api/anything", headers=auth)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_sse_query_token_is_accepted(client):
    # 감사 M3: 쿼리 토큰은 SSE 이벤트 경로에서만 허용한다
    r = client.get(f"/api/runs/no-such-run/events?token={TEST_TOKEN}")
    assert r.status_code == 404  # 인증 통과, run 없음
    blocked = client.get(f"/api/anything?token={TEST_TOKEN}")
    assert blocked.status_code == 401  # SSE 경로 밖 query token 거부


def test_wrong_query_token_is_401(client):
    r = client.get("/api/anything?token=wrong")
    assert r.status_code == 401
