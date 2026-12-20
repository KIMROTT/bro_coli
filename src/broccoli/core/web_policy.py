"""웹 접근 정책 — 사이트 차단 목록(security.website_blocklist) 판정.

- 설정 키 `security.website_blocklist` = {"enabled": bool, "domains": [문자열, …]}
- 도메인은 소문자로 비교하고, 와일드카드(`*`·`?`)가 없으면 그 도메인과 서브도메인을 함께 막는다
  (예: `example.com` → `example.com`, `www.example.com`). 와일드카드가 있으면 `fnmatch` 규칙.
- `fetch_url` 은 실행 전에 막고(도구 오류), `web_search` 는 결과 목록에서 걸러 낸다.
"""

from __future__ import annotations

import fnmatch
import ipaddress
import socket
import unicodedata
from urllib.parse import urlparse

SETTING_KEY = "security.website_blocklist"


def default_config() -> dict:
    return {"enabled": True, "domains": []}


def clean_domains(values) -> list[str]:
    """도메인 목록 정리 — 소문자·공백 제거·앞의 점 제거·중복 제거(순서 유지)."""
    out: list[str] = []
    for raw in values or []:
        text = str(raw or "").strip().lower().lstrip(".")
        if text and text not in out:
            out.append(text)
    return out


def config_from(get) -> dict:
    """get(key, default) 로 설정을 읽어 {"enabled", "domains"} 를 돌려준다(없거나 이상하면 기본값)."""
    raw = get(SETTING_KEY, None)
    if not isinstance(raw, dict):
        return default_config()
    enabled = raw.get("enabled", True)
    domains = raw.get("domains") if isinstance(raw.get("domains"), list) else []
    return {"enabled": bool(enabled), "domains": clean_domains(domains)}


def _normalize_host(host: str) -> str:
    """v0.6.2 S3: 유니코드 점(U+3002·U+FF0E·U+FF61)·전각 문자를 NFKC·소문자로 정규화하고 IDNA(ASCII)로 바꾼다.

    브라우저(WHATWG)는 `127.0.0.1。`·`localhost．` 같은 표기를 ASCII 점으로 바꿔 접속하므로 가드도 같게 본다.
    """
    text = str(host or "").strip()
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u3002", ".").replace("\uff0e", ".").replace("\uff61", ".")
    text = text.lower()
    if not text.isascii():
        try:
            text = text.encode("idna").decode("ascii").lower()
        except (UnicodeError, ValueError):
            pass
    return text


def _host_matches(host: str, pattern: str) -> bool:
    host = _normalize_host(host).rstrip(".")
    pattern = pattern.strip().lower().lstrip(".")
    if not host or not pattern:
        return False
    if any(ch in pattern for ch in "*?["):
        return fnmatch.fnmatch(host, pattern)
    return host == pattern or host.endswith("." + pattern)


def blocked_host(host: str, cfg: dict | None) -> str | None:
    """막힌 호스트면 걸린 규칙 문자열, 아니면 None."""
    if not cfg or not cfg.get("enabled"):
        return None
    host = _normalize_host(host)
    for pattern in cfg.get("domains") or []:
        if _host_matches(host, str(pattern)):
            return str(pattern)
    return None


def is_blocked_url(url: str, cfg: dict | None) -> str | None:
    """URL 이 차단 목록에 걸리면 그 규칙, 아니면 None."""
    if not cfg or not cfg.get("enabled"):
        return None
    try:
        host = urlparse(str(url or "")).hostname or ""
    except ValueError:
        return None
    return blocked_host(host, cfg)


def filter_results(results: list[dict], cfg: dict | None) -> tuple[list[dict], list[dict]]:
    """검색 결과에서 차단 도메인을 뺀다 → (남긴 것, 뺀 것)."""
    kept: list[dict] = []
    dropped: list[dict] = []
    for item in results or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("link") or "")
        if is_blocked_url(url, cfg):
            dropped.append(item)
        else:
            kept.append(item)
    return kept, dropped




# ── M5-2 브라우저 도구용 URL 가드 (SSRF 방어) ─────────────────────────
BLOCKED_SCHEMES_MSG = ("http:// 또는 https:// 주소만 브라우저로 열 수 있어요"
                       "(file://, chrome://, javascript:, data: 등은 막혀 있어요).")

# v0.5.7 보안: 100.64.0.0/10(통신사 공유 주소, CGNAT) — 공인 라우팅 불가 대역
_SHARED_ADDRESS_SPACE = ipaddress.ip_network("100.64.0.0/10")


def _ends_in_a_number(host: str) -> bool:
    """WHATWG URL 명세의 'ends in a number' 판정 — 마지막 라벨이 10진 숫자 또는 0x16진."""
    label = str(host or "").rsplit(".", 1)[-1].lower()
    if label and label.isdigit() and label.isascii():
        return True
    if label.startswith("0x") and all(ch in "0123456789abcdef" for ch in label[2:]):
        return True
    return False


def whatwg_ipv4(host: str) -> ipaddress.IPv4Address | None:
    """WHATWG URL IPv4 파서와 같은 규칙으로 호스트를 IPv4 로 해석한다(실패하면 None).

    브라우저(Chromium/Edge)는 `127.1`, `2130706433`, `0x7f000001`, `0177.0.0.1` 같은
    축약·정수·16진·8진 표기를 모두 IPv4 주소로 바꿔 접속한다. Windows 의 getaddrinfo 는
    이런 표기를 IPv4 리터럴로 보지 않기 때문에, 가드도 브라우저와 같은 규칙으로 먼저 해석해야 한다.
    """
    parts = _normalize_host(host).rstrip(".").split(".")
    if not parts or len(parts) > 4:
        return None
    nums: list[int] = []
    for part in parts:
        if part == "":
            return None
        base, digits = 10, part
        if part.startswith("0x"):
            base, digits = 16, part[2:]
        elif len(part) > 1 and part.startswith("0"):
            base, digits = 8, part[1:]
        if digits == "":
            nums.append(0)  # 명세: 접두어를 떼고 빈 문자열이면 0
            continue
        try:
            nums.append(int(digits, base))
        except ValueError:
            return None
    if any(n > 255 for n in nums[:-1]):
        return None
    if nums[-1] >= 256 ** (5 - len(nums)):
        return None
    value = nums[-1]
    for idx, n in enumerate(nums[:-1]):
        value += n * 256 ** (3 - idx)
    return ipaddress.IPv4Address(value)


def _ip_is_internal(ip) -> bool:
    """사설·루프백·링크로컬·예약·멀티캐스트·미지정·CGNAT 이면 True."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified or ip.is_multicast:
        return True
    return isinstance(ip, ipaddress.IPv4Address) and ip in _SHARED_ADDRESS_SPACE


def _host_is_private(host: str) -> bool:
    """호스트 이름/주소 하나가 내 PC·사설망을 가리키는지(브라우저와 같은 IPv4 해석 규칙 적용)."""
    host = _normalize_host(host).rstrip(".")
    if not host or host == "localhost" or host.endswith(".localhost") or host.endswith(".local") \
            or host.endswith(".internal"):
        return True
    if "%" in host or any(ord(ch) < 33 for ch in host):
        return True  # 인코딩된 NUL·공백 등 — 브라우저가 해석할 수 있는 형태를 아예 들이지 않는다
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = ipaddress.ip_address(host.strip("[]")) if host.startswith("[") else None
    if ip is not None:
        return _ip_is_internal(ip)
    if _ends_in_a_number(host):
        # 마지막 라벨이 숫자인데 유효한 IPv4 가 아니면 브라우저도 열지 못한다 — 보수적으로 차단한다.
        parsed = whatwg_ipv4(host)
        return True if parsed is None else _ip_is_internal(parsed)
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, OSError):
        return False  # 이름을 못 풀면 요청 단계에서 오류로 처리된다
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        except ValueError:
            continue
        if _ip_is_internal(ip):
            return True
    return False


def is_private_host(url: str) -> bool:
    """localhost·사설망·링크로컬 주소인지(SSRF 방지). web 도구와 브라우저 도구가 함께 쓴다."""
    try:
        parsed = urlparse(str(url or ""))
    except ValueError:
        return True
    if "\\" in (parsed.netloc or ""):
        return True  # 백슬래시가 든 authority 는 브라우저와 파이썬이 서로 다른 호스트로 읽는다
    return _host_is_private(parsed.hostname or "")


def browser_url_error(url: str, blocked_domains=()) -> str | None:
    """브라우저 도구가 열어도 되는 주소인지 검사한다 — 문제가 있으면 한국어 사유, 없으면 None.

    - http/https 만 허용(file:, chrome:, edge:, about:, javascript:, data:, view-source:, blob:, ftp: 차단)
    - localhost·사설망·링크로컬은 web_fetch_allow_local 설정과 무관하게 항상 차단
    - security.website_blocklist 차단 목록 적용
    """
    raw = str(url or "").strip()
    try:
        parsed = urlparse(raw)
    except ValueError:
        return f"주소 형식이 올바르지 않아요: {raw[:120]}"
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return BLOCKED_SCHEMES_MSG
    # v0.5.7: 브라우저(WHATWG)는 특수 스킴에서 백슬래시를 '/' 로 본다 — `http://127.0.0.1\@evil.example` 은
    # Python 파서와 브라우저가 서로 다른 호스트로 해석하므로(브라우저는 127.0.0.1) 아예 거부한다.
    if "\\" in parsed.netloc or any(ord(ch) <= 32 or ord(ch) == 127 for ch in raw):
        return "주소 형식이 올바르지 않아요(허용되지 않는 문자)."
    host = _normalize_host(parsed.hostname or "")
    if not host:
        return BLOCKED_SCHEMES_MSG
    if is_private_host(raw):
        return f"내 PC 안의 주소(localhost·사설망)는 브라우저 도구로 열 수 없어요: {host}"
    blocked = is_blocked_url(raw, {"enabled": True, "domains": list(blocked_domains or ())})
    if blocked:
        return f"차단 목록에 있는 사이트예요({blocked}). 설정에서 차단을 풀어야 열 수 있어요."
    return None


__all__ = ["SETTING_KEY", "default_config", "clean_domains", "config_from", "blocked_host",
           "is_blocked_url", "filter_results", "is_private_host", "browser_url_error", "_normalize_host"]
