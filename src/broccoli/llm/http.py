"""공유 httpx 클라이언트 — 스텝마다 새 TCP+TLS 연결을 여는 비용을 없앤다(v0.5.5 Step 2).

- keep-alive 연결 풀을 앱 전체에서 1개 공유. h2 패키지가 설치돼 있으면 HTTP/2 도 협상한다.
- 스트리밍 응답은 abort() 가 Response.close() 로 즉시 깨운다.
"""

from __future__ import annotations

import importlib.util
import threading

import httpx

_CLIENT: httpx.Client | None = None
_LOCK = threading.Lock()
DEFAULT_TIMEOUT = 60.0


def _http2_available() -> bool:
    try:
        return importlib.util.find_spec("h2") is not None
    except Exception:  # noqa: BLE001
        return False


def shared_client() -> httpx.Client:
    """앱 전역 공유 httpx.Client (thread-safe). 닫혀 있으면 다시 만든다."""
    global _CLIENT
    client = _CLIENT
    if client is not None and not client.is_closed:
        return client
    with _LOCK:
        if _CLIENT is None or _CLIENT.is_closed:
            _CLIENT = httpx.Client(
                limits=httpx.Limits(max_connections=32, max_keepalive_connections=16, keepalive_expiry=60.0),
                timeout=httpx.Timeout(DEFAULT_TIMEOUT, connect=15.0),
                http2=_http2_available(),
                follow_redirects=False,
            )
        return _CLIENT


def close_shared_client() -> None:
    global _CLIENT
    with _LOCK:
        client = _CLIENT
        _CLIENT = None
    if client is not None and not client.is_closed:
        try:
            client.close()
        except Exception:  # noqa: BLE001
            pass
