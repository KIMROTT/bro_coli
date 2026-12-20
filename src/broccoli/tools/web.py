"""web_search · fetch_url — 키 없이 쓰는 검색/본문 읽기 도구 (§5.2 ④⑤).

검색(web_search)은 여러 검색 엔진을 차례로 시도한다(키 필요 없음):
  1) keenable 공개 검색 API (POST https://api.keenable.ai/v1/search/public, X-Keenable-Title 헤더)
  2) Bing HTML (https://www.bing.com/search)
  3) DuckDuckGo HTML (https://html.duckduckgo.com/html/) — 요즘 202 봇 확인 페이지로 막히는 일이 많다

본문 읽기(fetch_url)는 먼저 직접 내려받아 HTML→텍스트로 바꾸고,
본문이 거의 비면(300자 미만 — JS로 그리는 페이지 등) 키 없는 추출기로 한 번 더 시도한다:
  1) keenable 공개 추출 API (GET https://api.keenable.ai/v1/fetch/public?url=)
  2) Jina Reader (https://r.jina.ai/<주소>)

- 어느 엔진이 답했는지 결과의 "provider"/"via" 에 남긴다(조용히 바꿔치기하지 않는다).
- localhost·사설망 주소는 기본 차단하고, 바깥 추출기로도 절대 보내지 않는다.
- 키가 필요한 검색 API(네이버 등)는 넣지 않았다 — 필요해지면 SEARCH_PROVIDERS 표에 한 줄 추가하면 된다.
"""

from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..core import web_policy
from ..core.web_policy import is_private_host  # noqa: F401 — 기존 경로(web.is_private_host) 호환
from ..db import repo
from ..secrets.redact import redact
from .base import ToolContext, ToolError, ToolSpec, register

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Broccoli/0.1"
MAX_PAGE = 1_500_000
DEFAULT_MAX_CHARS = 6000
MIN_EXTRACT_CHARS = 300      # 직접 뽑은 본문이 이보다 짧으면 추출기로 한 번 더 시도

DDG_URL = "https://html.duckduckgo.com/html/"
BING_URL = "https://www.bing.com/search"
KEENABLE_SEARCH_URL = "https://api.keenable.ai/v1/search/public"
KEENABLE_FETCH_URL = "https://api.keenable.ai/v1/fetch/public"
JINA_READER_URL = "https://r.jina.ai/"
KEENABLE_TITLE = "Broccoli (local desktop AI agent)"


def _fetch(url: str, *, timeout: float = 15.0, data: bytes | None = None,
           content_type: str | None = None, headers: dict | None = None,
           allow_private: bool = False) -> tuple[bytes, str]:
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise ToolError("http 또는 https 주소만 열 수 있어요.")
    merged = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8"}
    if content_type:
        merged["Content-Type"] = content_type
    if headers:
        merged.update(headers)
    request = urllib.request.Request(url, data=data, headers=merged)
    try:
        with _open_url(request, timeout=timeout, allow_private=allow_private) as response:
            return response.read(MAX_PAGE), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        kind = "transient" if exc.code >= 500 or exc.code == 429 else "permanent"
        raise ToolError(f"요청이 거부됐어요(HTTP {exc.code}).", kind) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError):
        raise ToolError("인터넷에 연결하지 못했어요. 연결을 확인해 주세요.", "transient") from None


def _decode(raw: bytes, content_type: str = "") -> str:
    match = re.search(r"charset=([\w\-]+)", content_type or "", re.I)
    encodings = ([match.group(1).lower()] if match else []) + ["utf-8", "cp949", "euc-kr"]
    for enc in encodings:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace")


def _json(raw: bytes):
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise ToolError("응답이 JSON 형식이 아니에요.", "permanent") from None


# ── 검색 엔진들 ─────────────────────────────────────────────
def search_keenable(query: str, max_results: int = 5, *, timeout: float = 15.0) -> list[dict]:
    """keenable 공개 검색(키 없음) — POST JSON, X-Keenable-Title 헤더로 앱 이름을 알려 준다."""
    payload = json.dumps({"query": query, "max_results": int(max_results)}).encode("utf-8")
    raw, _ = _fetch(KEENABLE_SEARCH_URL, timeout=timeout, data=payload, content_type="application/json",
                    headers={"X-Keenable-Title": KEENABLE_TITLE, "Accept": "application/json"})
    data = _json(raw)
    results: list[dict] = []
    seen: set[str] = set()
    for item in (data.get("results") if isinstance(data, dict) else None) or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        snippet = " ".join(str(item.get("snippet") or item.get("description") or "").split())[:300]
        results.append({"title": str(item.get("title") or url).strip(), "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


def search_bing(query: str, max_results: int = 5, *, timeout: float = 15.0) -> list[dict]:
    """Bing HTML 결과 페이지 파싱(키 없음, 비공식)."""
    qs = urllib.parse.urlencode({"q": query, "setlang": "ko", "cc": "KR"})
    raw, ctype = _fetch(f"{BING_URL}?{qs}", timeout=timeout)
    page = _decode(raw, ctype)
    results: list[dict] = []
    seen: set[str] = set()
    for block in re.findall(r'<li class="b_algo".*?</li>', page, re.S):
        match = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not match:
            continue
        url = html.unescape(match.group(1)).strip()
        if not url.startswith("http") or url in seen:
            continue
        seen.add(url)
        title = html.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip()
        snip_match = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        snippet = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", snip_match.group(1))).split())[:300] if snip_match else ""
        results.append({"title": title or url, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


def _clean_ddg_url(href: str) -> str:
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    if "duckduckgo.com/l/" in href:
        query = urllib.parse.urlparse(href).query
        target = urllib.parse.parse_qs(query).get("uddg")
        if target:
            return target[0]
    return href


def search_duckduckgo(query: str, max_results: int = 5, *, timeout: float = 15.0) -> list[dict]:
    """DuckDuckGo HTML 결과를 [{title, url, snippet}] 로 돌려준다(키 불필요). 요즘은 봇 차단(202)이 잦다."""
    body = urllib.parse.urlencode({"q": query}).encode("utf-8")
    raw, ctype = _fetch(DDG_URL, timeout=timeout, data=body, content_type="application/x-www-form-urlencoded")
    page = _decode(raw, ctype)
    titles = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    results: list[dict] = []
    seen: set[str] = set()
    for index, (href, title_html) in enumerate(titles):
        url = _clean_ddg_url(href)
        if not url or url in seen:
            continue
        seen.add(url)
        title = html.unescape(re.sub(r"<[^>]+>", "", title_html)).strip()
        snippet = ""
        if index < len(snippets):
            snippet = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", snippets[index])).split())[:300]
        results.append({"title": title or url, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


# 시도 순서 — 앞의 것이 실패하거나 0건이면 다음으로 넘어간다(키 없는 것만).
SEARCH_PROVIDERS: tuple[tuple[str, object], ...] = (
    ("keenable", search_keenable),
    ("bing", search_bing),
    ("duckduckgo", search_duckduckgo),
)


def search_web(query: str, max_results: int = 5) -> tuple[list[dict], str, list[str]]:
    """(결과, 답한 엔진 이름, 엔진별 실패 메모). 결과가 없으면 엔진 이름은 빈 문자열."""
    errors: list[str] = []
    for name, func in SEARCH_PROVIDERS:
        try:
            results = func(query, max_results)
        except ToolError as exc:
            errors.append(f"{name}: {exc.message}")
            continue
        except Exception as exc:  # noqa: BLE001 — 한 엔진의 버그로 전체 검색이 죽지 않게
            errors.append(f"{name}: {type(exc).__name__} {exc}")
            continue
        if results:
            return results, name, errors
        errors.append(f"{name}: 결과 0건")
    return [], "", errors


# ── 본문 추출기(2차 시도용) ─────────────────────────────────
def fetch_keenable(url: str, *, timeout: float = 25.0) -> dict:
    query = urllib.parse.urlencode({"url": url})
    raw, _ = _fetch(f"{KEENABLE_FETCH_URL}?{query}", timeout=timeout,
                    headers={"X-Keenable-Title": KEENABLE_TITLE, "Accept": "application/json"})
    data = _json(raw)
    if not isinstance(data, dict):
        raise ToolError("추출 응답이 올바르지 않아요.", "permanent")
    return {"title": str(data.get("title") or ""), "text": str(data.get("content") or "")}


def fetch_jina(url: str, *, timeout: float = 30.0) -> dict:
    """Jina Reader — r.jina.ai/<주소> 가 Markdown 으로 본문을 돌려준다(키 없음)."""
    raw, _ = _fetch(JINA_READER_URL + url, timeout=timeout, headers={"Accept": "text/plain"})
    text = raw.decode("utf-8", "replace")
    title = ""
    match = re.search(r"^\s*Title:\s*(.+)$", text, re.M)
    if match:
        title = match.group(1).strip()
    marker = text.find("Markdown Content:")
    if marker >= 0:
        text = text[marker + len("Markdown Content:"):]
    return {"title": title, "text": text.strip()}


EXTRACT_PROVIDERS: tuple[tuple[str, object], ...] = (
    ("keenable", fetch_keenable),
    ("jina", fetch_jina),
)


def html_to_text(raw: str) -> tuple[str, str]:
    """(제목, 본문 텍스트) — 태그를 걷어 내고 공백을 정리한다."""
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    title = " ".join(html.unescape(title_match.group(1)).split()) if title_match else ""
    text = re.sub(r"(?is)<(script|style|noscript|svg|template)[^>]*>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>|</tr>|</section>|</article>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return title, "\n".join(line for line in lines if line)


# is_private_host 는 core.web_policy 로 옮겼다(M5-2 — 브라우저 도구와 공유). 위 import 로 이 모듈에 그대로 노출된다.


_SENSITIVE_REDIRECT_HEADERS = ("authorization", "x-api-key", "cookie", "proxy-authorization")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """리다이렉트 매 홉마다 스킴·사설망 여부를 다시 검사하고, 호스트가 바뀌면 인증 헤더를 지운다."""

    def __init__(self, allow_private: bool = False):
        super().__init__()
        self.allow_private = bool(allow_private)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urljoin(req.full_url, newurl)
        parsed = urllib.parse.urlparse(target)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ToolError("리다이렉트 대상 주소가 올바르지 않아요.", "policy")
        if not self.allow_private and is_private_host(target):
            raise ToolError("내 PC 안의 주소로 리다이렉트되는 요청은 따라갈 수 없어요.", "policy")
        new_req = super().redirect_request(req, fp, code, msg, headers, target)
        if new_req is not None:
            old_host = (urllib.parse.urlparse(req.full_url).hostname or "").lower()
            new_host = (parsed.hostname or "").lower()
            if old_host != new_host:
                for header in list(new_req.headers):
                    low = header.lower()
                    if low in _SENSITIVE_REDIRECT_HEADERS or low.startswith("x-"):
                        new_req.remove_header(header)
        return new_req


def _open_url(request: urllib.request.Request, *, timeout: float, allow_private: bool = False):
    opener = urllib.request.build_opener(_SafeRedirectHandler(allow_private=allow_private))
    return opener.open(request, timeout=timeout)


# ── 웹 검색 캐시(web.cache_enabled · web.cache_ttl_minutes) ──
CACHE_TTL_DEFAULT_MIN = 20


def _cache_settings(ctx) -> tuple[bool, int]:
    """(캐시 켜짐, TTL 초). conn 이 없으면(단위 테스트 등) 캐시를 쓰지 않는다."""
    conn = getattr(ctx, "conn", None)
    if conn is None:
        return False, 0
    try:
        enabled = bool(repo.get_setting(conn, "web.cache_enabled", True))
        ttl_min = int(repo.get_setting(conn, "web.cache_ttl_minutes", CACHE_TTL_DEFAULT_MIN) or 0)
    except Exception:  # noqa: BLE001 — 설정을 못 읽으면 캐시 없이 진행
        return False, 0
    return (enabled and ttl_min > 0), max(0, ttl_min) * 60


def _cache_path(ctx, query: str, max_results: int) -> Path | None:
    base = getattr(getattr(ctx, "settings", None), "data_dir", None)
    if base is None:
        return None
    key = hashlib.sha256(f"{query.strip().lower()}|{int(max_results)}".encode("utf-8")).hexdigest()[:32]
    return Path(base) / "cache" / "web" / f"{key}.json"


def _cache_load(path: Path, ttl_s: int, query: str) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("out"), dict):
        return None
    if str(data.get("query") or "") != query.strip().lower():
        return None
    try:
        ts = float(data.get("ts") or 0)
    except (TypeError, ValueError):
        return None
    if ts <= 0 or time.time() - ts > ttl_s:
        return None
    return data


def _cache_save(path: Path, out: dict, query: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"ts": time.time(), "query": query.strip().lower(), "out": out}, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


# ── 도구 핸들러 ─────────────────────────────────────────────
def _web_search(args: dict, ctx: ToolContext) -> dict:
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolError("검색어(query)가 비어 있습니다.")
    max_results = max(1, min(int(args.get("max_results") or 5), 10))
    cfg = {"enabled": True, "domains": list(getattr(ctx, "blocked_domains", ()) or ())}
    cache_on, ttl_s = _cache_settings(ctx)
    path = _cache_path(ctx, query, max_results) if cache_on else None
    if path is not None:
        hit = _cache_load(path, ttl_s, query)
        if hit is not None:  # TTL(기본 20분) 안의 같은 검색은 저장해 둔 결과를 돌려준다
            out = dict(hit["out"])
            out["query"] = query
            out["cached"] = True
            return out

    results, provider, errors = search_web(query, max_results)
    dropped: list[dict] = []
    if cfg["domains"]:
        results, dropped = web_policy.filter_results(results, cfg)
    out = {"query": query, "count": len(results), "results": results, "provider": provider,
           "note": "" if results else "검색 결과가 없어요. 검색어를 바꿔 다시 시도해 보세요."}
    if dropped:
        out["blocked_count"] = len(dropped)
        if not results:
            out["note"] = "차단 목록 때문에 쓸 수 있는 검색 결과가 없어요."
    if not results and errors and not dropped:
        out["errors"] = errors[:3]
    if path is not None and results:  # 결과 없음·오류는 캐시하지 않는다
        _cache_save(path, out, query)
    return out


def _fetch_url(args: dict, ctx: ToolContext) -> dict:
    url = str(args.get("url") or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ToolError("http:// 또는 https:// 로 시작하는 주소가 필요합니다.")
    blocked = web_policy.is_blocked_url(url, {"enabled": True, "domains": list(getattr(ctx, "blocked_domains", ()) or ())})
    if blocked:
        raise ToolError(f"차단 목록에 있는 사이트예요({blocked}). 설정에서 차단을 풀어야 열 수 있어요.", "policy")
    private = is_private_host(url)
    if private and not ctx.allow_local_fetch:
        raise ToolError("내 PC 안의 주소(사설망·localhost)는 읽을 수 없어요.", "policy")

    title, text, via = "", "", "direct"
    direct_error: ToolError | None = None
    try:
        raw, ctype = _fetch(url, timeout=20.0, allow_private=bool(ctx.allow_local_fetch))
        page = _decode(raw, ctype)
        if "html" in (ctype or "").lower() or "<html" in page[:500].lower() or "<body" in page[:2000].lower():
            title, text = html_to_text(page)
        else:
            title, text = "", page
    except ToolError as exc:
        direct_error = exc

    # 본문이 거의 비었거나 직접 받기가 실패했으면 바깥 추출기로 한 번 더(내 PC 주소는 절대 보내지 않는다)
    if not private and len(text.strip()) < MIN_EXTRACT_CHARS:
        for name, func in EXTRACT_PROVIDERS:
            try:
                got = func(url)
            except ToolError:
                continue
            except Exception:  # noqa: BLE001
                continue
            candidate = str((got or {}).get("text") or "").strip()
            if len(candidate) > len(text.strip()):
                title = str((got or {}).get("title") or title)
                text, via = candidate, name
                if len(text) >= MIN_EXTRACT_CHARS:
                    break
    if direct_error is not None and len(text.strip()) < MIN_EXTRACT_CHARS:
        raise direct_error

    limit = max(500, min(int(args.get("max_chars") or DEFAULT_MAX_CHARS), 12000))
    clean = redact(text)
    return {"url": url, "title": title, "text": clean[:limit], "chars": len(clean),
            "truncated": len(clean) > limit, "via": via}


def _register() -> None:
    register(ToolSpec(
        name="web_search",
        description="웹을 검색해 제목·주소·요약 목록을 돌려준다(API 키 없음, 무료, 읽기 전용). "
                    "keenable → Bing → DuckDuckGo 순서로 자동 시도하고, 답한 엔진을 provider 에 알려 준다.",
        input_schema={"type": "object", "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 10},
        }, "required": ["query"]},
        side_effect="read", handler=_web_search,
        summarize=lambda a: f"웹 검색: {str(a.get('query') or '')[:60]}",
    ))
    register(ToolSpec(
        name="fetch_url",
        description="웹페이지 주소(http/https)를 열어 제목과 본문 텍스트를 읽는다(읽기 전용). JS로 그리는 페이지는 "
                    "keenable·Jina Reader 로 한 번 더 시도한다. 내 PC 안의 주소(localhost·사설망)는 기본 차단된다.",
        input_schema={"type": "object", "properties": {
            "url": {"type": "string", "minLength": 8, "maxLength": 2000},
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000},
        }, "required": ["url"]},
        side_effect="read", handler=_fetch_url,
        summarize=lambda a: f"웹페이지 읽기: {str(a.get('url') or '')[:70]}",
    ))


_register()
