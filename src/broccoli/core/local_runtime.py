"""로컬 LLM 서버 자동 감지 — Ollama(11434)·LM Studio(1234) 등 루프백만 (M3-7).

- `local_runtime.enabled`(기본 true) · `local_runtime.detect_ports`("11434,1234,8000,8080")
- 127.0.0.1 의 지정 포트에만 아주 짧은 타임아웃(0.6s)으로 GET 한다(외부 주소는 절대 건드리지 않는다).
  · Ollama: `GET /api/tags` → {"models":[{"name": ...}]}
  · LM Studio·기타 OpenAI 호환: `GET /v1/models` → {"data":[{"id": ...}]}
- 결과는 `local_runtime.last_probe` 설정에 캐시하고, [이 서버 사용] 은 로컬 공급자의 base_url·모델 캐시를 채운다.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from ..db import repo

DEFAULT_PORTS = "11434,1234,8000,8080"
PROBE_TIMEOUT = 0.6
LAST_PROBE_KEY = "local_runtime.last_probe"
MAX_PORTS = 8
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def parse_ports(raw) -> list[int]:
    """쉼표·공백 구분 포트 문자열 → 정수 목록(1~65535, 중복 제거, 최대 8개). 잘못됐으면 ValueError."""
    if isinstance(raw, (list, tuple)):
        items = [str(x) for x in raw]
    else:
        items = re.split(r"[,\s]+", str(raw or "").strip())
    out: list[int] = []
    for item in items:
        token = item.strip()
        if not token:
            continue
        if not re.fullmatch(r"\d{1,5}", token):
            raise ValueError("포트는 숫자여야 합니다.")
        port = int(token)
        if not (1 <= port <= 65535):
            raise ValueError("포트는 1~65535 사이여야 합니다.")
        if port not in out:
            out.append(port)
    if not out:
        raise ValueError("감지 포트를 하나 이상 적어 주세요.")
    if len(out) > MAX_PORTS:
        raise ValueError(f"감지 포트는 최대 {MAX_PORTS}개까지 넣을 수 있어요.")
    return out


def config_from(get) -> dict:
    enabled = bool(get("local_runtime.enabled", True))
    raw = get("local_runtime.detect_ports", DEFAULT_PORTS)
    try:
        ports = parse_ports(raw)
    except ValueError:
        ports = parse_ports(DEFAULT_PORTS)
    return {"enabled": enabled, "ports": ports}


def _get_json(url: str, timeout: float = PROBE_TIMEOUT):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Broccoli-probe"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — 루프백 고정 주소
        return json.loads(resp.read().decode("utf-8", "replace") or "{}")


def _probe_port(port: int) -> dict | None:
    base = f"http://127.0.0.1:{port}"
    try:
        data = _get_json(base + "/api/tags")
        if isinstance(data, dict) and isinstance(data.get("models"), list):
            models = [str(m.get("name")) for m in data["models"] if isinstance(m, dict) and m.get("name")]
            return {"kind": "ollama", "name": "Ollama", "base_url": base + "/v1", "port": port,
                    "models": models[:50], "count": len(models)}
    except Exception:  # noqa: BLE001 — 감지 실패는 정상(서버 없음)
        pass
    try:
        data = _get_json(base + "/v1/models")
        items = data.get("data") if isinstance(data, dict) else None
        if isinstance(items, list):
            models = [str(i["id"]) for i in items if isinstance(i, dict) and i.get("id")]
            if port == 1234:
                name, kind = "LM Studio", "lmstudio"
            else:
                name, kind = "로컬 OpenAI 호환 서버", "openai_compat"
            return {"kind": kind, "name": name, "base_url": base + "/v1", "port": port,
                    "models": models[:50], "count": len(models)}
    except Exception:  # noqa: BLE001
        pass
    return None


def probe_ports(ports: list[int]) -> list[dict]:
    if not ports:
        return []
    with ThreadPoolExecutor(max_workers=min(4, len(ports))) as pool:
        results = list(pool.map(_probe_port, ports))
    return [r for r in results if r]


def probe(conn, *, get=None) -> dict:
    """지금 설정의 포트를 감지하고 캐시(`local_runtime.last_probe`)에 저장."""
    get = get or (lambda key, default=None: repo.get_setting(conn, key, default))
    cfg = config_from(get)
    servers = probe_ports(cfg["ports"]) if cfg["enabled"] else []
    result = {"enabled": cfg["enabled"], "at": repo.now_iso(), "ports": cfg["ports"], "servers": servers}
    repo.set_setting(conn, LAST_PROBE_KEY, result)
    return result


def last_probe(conn) -> dict | None:
    raw = repo.get_setting(conn, LAST_PROBE_KEY, None)
    return raw if isinstance(raw, dict) else None


def status(conn, *, run_if_missing: bool = True) -> dict:
    cached = last_probe(conn)
    if cached is None and run_if_missing:
        return probe(conn)
    if cached is None:
        cfg = config_from(lambda key, default=None: repo.get_setting(conn, key, default))
        return {"enabled": cfg["enabled"], "at": None, "ports": cfg["ports"], "servers": []}
    return cached


def normalize_local_base_url(base_url: str) -> str:
    """루프백 http 주소만 허용하고 base_url(…/v1) 형태로 돌려준다."""
    raw = str(base_url or "").strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme != "http" or (parsed.hostname or "").lower() not in LOOPBACK_HOSTS or not parsed.port:
        raise ValueError("로컬 서버 주소는 http://127.0.0.1:포트 형식이어야 합니다.")
    if not (1 <= int(parsed.port) <= 65535):
        raise ValueError("포트는 1~65535 사이여야 합니다.")
    path = (parsed.path or "").rstrip("/")
    if not path.endswith("/v1"):
        path = (path + "/v1") if path else "/v1"
    host = parsed.hostname
    return f"http://{host}:{parsed.port}{path}"


def apply_server(conn, base_url: str, models: list) -> dict:
    """[이 서버 사용] — 로컬 공급자 주소·모델 캐시를 채우고 공급자를 local 로 고른다."""
    from ..llm import registry

    url = normalize_local_base_url(base_url)
    cleaned: list[dict] = []
    for item in models or []:
        model_id = str(item.get("id") if isinstance(item, dict) else item or "").strip()
        if model_id and all(m["id"] != model_id for m in cleaned):
            cleaned.append({"id": model_id, "extra": {}})
    repo.set_setting(conn, registry.base_url_ref("local"), url)
    repo.set_setting(conn, registry.cache_ref("local"), {"at": repo.now_iso(), "models": cleaned})
    repo.set_setting(conn, "llm.provider", "local")
    primary = repo.get_setting(conn, "llm.primary_model", None)
    assigned = None
    if not primary and cleaned:
        repo.set_setting(conn, "llm.primary_model", {"provider": "local", "model": cleaned[0]["id"]})
        assigned = cleaned[0]["id"]
    return {"ok": True, "provider": "local", "base_url": url, "count": len(cleaned), "primary_model": assigned}


def start_probe_async(settings) -> threading.Thread | None:
    """앱 시작 뒤 백그라운드로 1회 감지(앱 기동을 막지 않는다). 테스트 Settings 는 꺼 둔다."""
    if not getattr(settings, "local_runtime_enabled", False):
        return None

    def run() -> None:
        try:
            from ..db.connection import connect
            conn = connect(settings.db_path)
            try:
                probe(conn)
            finally:
                conn.close()
        except Exception:  # noqa: BLE001 — 감지 실패가 앱을 망가뜨리지 않는다
            pass

    thread = threading.Thread(target=run, name="local-probe", daemon=True)
    thread.start()
    return thread


__all__ = ["DEFAULT_PORTS", "PROBE_TIMEOUT", "LAST_PROBE_KEY", "MAX_PORTS", "parse_ports", "config_from",
           "probe_ports", "probe", "last_probe", "status", "normalize_local_base_url", "apply_server",
           "start_probe_async"]
