"""http_request — 스킬이 외부 API를 부를 때 쓰는 HTTP 도구 (M2, §6.6).

- 인증은 금고의 **이름 있는 키**(`named:<이름>`)만 참조한다. 키 값은 프롬프트·응답·로그에 절대 넣지 않는다.
- GET/HEAD 는 읽기 요청(정책: 자동 허용), POST/PUT/PATCH/DELETE 는 승인 필요(policy.check 가 인자까지 본다).
- localhost·사설망 주소는 기본 차단(`web_fetch_allow_local` 설정을 켜야 허용).
- 응답은 최대 1.5MB 를 읽고, JSON 이면 `json` 필드로 파싱해 돌려준다. HTTP 4xx/5xx 는 ok=false + status + 본문 일부.
"""

from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

from ..secrets.redact import redact, redact_obj
from ..secrets.vault import Vault, VaultError
from .base import ToolContext, ToolError, ToolSpec, register
from .web import _open_url, is_private_host

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Broccoli/0.1"
MAX_RESPONSE = 1_500_000
DEFAULT_MAX_CHARS = 4000
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD")
KEY_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,39}$")
NAMED_KEY_PREFIX = "named:"


def named_key_ref(name: str) -> str:
    return NAMED_KEY_PREFIX + name


def valid_key_name(name: str) -> bool:
    return bool(KEY_NAME_RE.match(str(name or "")))


def _http_request(args: dict, ctx: ToolContext) -> dict:
    url = str(args.get("url") or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ToolError("http:// 또는 https:// 로 시작하는 주소가 필요합니다.")
    method = str(args.get("method") or "GET").upper()
    if method not in METHODS:
        raise ToolError(f"method 는 {', '.join(METHODS)} 중 하나여야 합니다.")
    if is_private_host(url) and not getattr(ctx, "allow_local_fetch", False):
        raise ToolError("내 PC 안의 주소(사설망·localhost)는 부를 수 없어요.", "policy")

    query = args.get("query")
    if query is not None and not isinstance(query, dict):
        raise ToolError("query 는 {'이름': '값'} 객체여야 해요.")
    if query:
        pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        pairs += [(str(k), str(v)) for k, v in query.items() if v is not None]
        parsed = parsed._replace(query=urllib.parse.urlencode(pairs))
        url = urllib.parse.urlunparse(parsed)

    headers: dict[str, str] = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain;q=0.9, */*;q=0.5",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    }
    raw_headers = args.get("headers")
    if raw_headers is not None and not isinstance(raw_headers, dict):
        raise ToolError("headers 는 {'이름': '값'} 객체여야 해요.")
    if raw_headers:
        if len(raw_headers) > 10:
            raise ToolError("headers 는 최대 10개까지 넣을 수 있어요.")
        for key, value in raw_headers.items():
            header_name, header_value = str(key).strip(), str(value)
            if not header_name or any(ch in header_name for ch in "\r\n:"):
                raise ToolError("헤더 이름이 올바르지 않아요.")
            if "\r" in header_value or "\n" in header_value or len(header_value) > 2000:
                raise ToolError("헤더 값이 올바르지 않아요.")
            headers[header_name] = header_value

    key_name = str(args.get("key") or "").strip()
    if key_name:
        if not valid_key_name(key_name):
            raise ToolError("키 이름은 영문으로 시작하고 영문·숫자·_·- 만 쓸 수 있어요(최대 40자).")
        if ctx.settings is None:
            raise ToolError("키 금고를 열 수 없어요.", "transient")
        try:
            secret = Vault(ctx.settings.data_dir / "vault.dat").get(named_key_ref(key_name))
        except VaultError as exc:
            raise ToolError(str(exc), "permanent") from None
        if not secret:
            raise ToolError(f"'{key_name}' 이름의 외부 API 키가 금고에 없어요. 설정 → 외부 API 키에서 먼저 저장해 주세요.", "permanent")
        header_name = str(args.get("key_header") or "Authorization").strip() or "Authorization"
        if any(ch in header_name for ch in "\r\n:"):
            raise ToolError("key_header 이름이 올바르지 않아요.")
        prefix = args.get("key_prefix")
        prefix = "Bearer " if prefix is None else str(prefix)
        headers[header_name] = prefix + secret

    body = args.get("body")
    body_bytes: bytes | None = None
    if body is not None and body != "":
        if method in ("GET", "HEAD"):
            raise ToolError("GET/HEAD 요청에는 body 를 넣을 수 없어요. query 를 쓰세요.")
        if isinstance(body, (dict, list)):
            body_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers.setdefault("Content-Type", "application/json; charset=utf-8")
        else:
            body_bytes = str(body).encode("utf-8")
            headers.setdefault("Content-Type", "text/plain; charset=utf-8")

    request = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)
    status, content_type, raw = 0, "", b""
    try:
        with _open_url(request, timeout=20, allow_private=bool(getattr(ctx, "allow_local_fetch", False))) as response:
            status = int(response.status)
            content_type = response.headers.get("Content-Type", "")
            raw = response.read(MAX_RESPONSE)
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        content_type = (exc.headers.get("Content-Type", "") if exc.headers else "")
        try:
            raw = exc.read(MAX_RESPONSE)
        except Exception:  # noqa: BLE001
            raw = b""
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError, ValueError):
        raise ToolError("요청을 보내지 못했어요. 주소와 인터넷 연결을 확인해 주세요.", "transient") from None

    text = raw.decode("utf-8", "replace")
    limit = max(200, min(int(args.get("max_chars") or DEFAULT_MAX_CHARS), 20000))
    clean = redact(text)
    out: dict = {
        "ok": 200 <= status < 400, "status": status,
        "content_type": content_type.split(";")[0].strip(),
        "method": method, "url": url,
        "text": clean[:limit], "chars": len(clean), "truncated": len(clean) > limit,
    }
    stripped = text.lstrip()
    if stripped[:1] in ("{", "["):
        try:
            parsed_json = json.loads(text)
        except ValueError:
            parsed_json = None
        if parsed_json is not None:
            sanitized = redact_obj(parsed_json)
            encoded = json.dumps(sanitized, ensure_ascii=False)
            if len(encoded) <= max(limit * 4, 16000):
                out["json"] = sanitized
            else:
                out["json_note"] = "응답 JSON 이 커서 json 대신 text(앞부분)만 담았어요."
    return out


def _register() -> None:
    register(ToolSpec(
        name="http_request",
        description="외부 API 에 HTTP 요청을 보낸다(스킬용). 인증이 필요하면 금고에 이름으로 저장한 외부 API 키를 "
                    "key=\"이름\" 으로 참조한다(키 값은 직접 쓰지 않는다). GET/HEAD 는 읽기로 자동 허용, "
                    "POST/PUT/PATCH/DELETE 는 승인이 필요하다. 내 PC 안 주소(localhost·사설망)는 기본 차단된다.",
        input_schema={"type": "object", "properties": {
            "url": {"type": "string", "minLength": 8, "maxLength": 2000},
            "method": {"type": "string", "enum": list(METHODS)},
            "query": {"type": "object"},
            "headers": {"type": "object"},
            "key": {"type": "string", "maxLength": 40},
            "key_header": {"type": "string", "maxLength": 80},
            "key_prefix": {"type": "string", "maxLength": 40},
            "body": {},
            "max_chars": {"type": "integer", "minimum": 200, "maximum": 20000},
        }, "required": ["url"]},
        side_effect="write", handler=_http_request, timeout_s=25.0, idempotent=False,
        summarize=lambda a: f"외부 API {str(a.get('method') or 'GET').upper()} {str(a.get('url') or '')[:70]}",
    ))


_register()
