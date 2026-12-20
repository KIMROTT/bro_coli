"""민감정보 마스킹 — 로그·오류 표시·도구 출력에 쓰기 전에 통과시킨다(§11.2).

- 키·토큰·카드번호·주민등록번호 모양은 항상 마스킹한다.
- 전화번호(한국 휴대전화·유선·+82 형식)는 설정 `security.redact_phone_numbers`(기본 켜짐)로 켜고 끈다.
  앱 시작(`maintenance.startup`)과 설정 변경(PUT /api/settings) 때 `set_phone_masking()` 으로 갱신된다.
- 카드번호·주민번호 패턴을 전화번호보다 먼저 적용해 겹쳐 마스킹되지 않게 한다.
"""

from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Authorization 헤더류
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"), r"\1[KEY]"),
    (re.compile(r"(?i)(x-api-key\s*[:=]\s*)[A-Za-z0-9._\-]{8,}"), r"\1[KEY]"),
    (re.compile(r"(?i)(authorization\s*:\s*basic\s+)[A-Za-z0-9+/=]{8,}"), r"\1[KEY]"),
    # sk-… / AIza… / gsk_… 같은 흔한 키 모양
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{8,}|sk-ant-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{20,}|gsk_[A-Za-z0-9]{16,})\b"), "[KEY]"),
    # v0.5.8: Google AI Studio 신형 인증 키(AQ.) — 끝이 "-" 일 수 있어 뒤에 \b 를 붙이지 않는다
    (re.compile(r"\bAQ\.[A-Za-z0-9_\-]{20,}"), "[KEY]"),
    (re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[A-Za-z0-9._\-]{8,}"), r"\1[KEY]"),
    # v0.5.7: 다른 공급자·서비스의 흔한 자격증명 모양
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "[KEY]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[KEY]"),
    (re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b"), "[KEY]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "[KEY]"),
    (re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}\b"), "[KEY]"),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{16,}\b"), "[KEY]"),
    (re.compile(r"\bsk-or-[A-Za-z0-9\-]{20,}\b"), "[KEY]"),
    (re.compile(r"\bxai-[A-Za-z0-9]{20,}\b"), "[KEY]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,}\b"), "[JWT]"),
    # v0.6.2 S4: GitLab·npm·PyPI·Google OAuth·SendGrid·DigitalOcean 자격증명 모양
    (re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}\b"), "[KEY]"),
    (re.compile(r"\bnpm_[A-Za-z0-9]{20,}\b"), "[KEY]"),
    (re.compile(r"\bpypi-[A-Za-z0-9_\-]{20,}\b"), "[KEY]"),
    (re.compile(r"\bya29\.[A-Za-z0-9_\-]{20,}\b"), "[KEY]"),
    (re.compile(r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}\b"), "[KEY]"),
    (re.compile(r"\bdop_v1_[A-Za-z0-9a-f]{20,}\b"), "[KEY]"),
    # 이름=값 형태의 token=·secret=·pass= (쿼리 문자열 포함)
    (re.compile(r"(?i)((?:^|[\s?&;,])(?:[a-z0-9_\-]*(?:token|secret|pass))\s*[=:]\s*)(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s&;,\"']{4,})"), r"\1[KEY]"),
    # 이름=값 형태의 비밀번호·시크릿 설정
    (re.compile(r"(?i)((?:password|passwd|pwd|비밀번호|패스워드)\s*[=:]\s*)(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]{4,})"), r"\1[KEY]"),
    (re.compile(r"(?i)((?:client[_-]?secret|secret[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token)\s*[=:]\s*)(?:\"[^\"\n]*\"|'[^'\n]*'|[A-Za-z0-9._\-]{8,})"), r"\1[KEY]"),
    # 쿠키 헤더 · URL 안의 user:pass@
    (re.compile(r"(?i)((?:set-)?cookie\s*:\s*)([^\r\n]{8,})"), r"\1[COOKIE]"),
    (re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://[^/\s:@]+:)([^/\s@]+)(@)"), r"\1[KEY]\3"),
    # 카드번호(4-4-4-4), 주민등록번호 모양(6-7)
    (re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"), "[CARD]"),
    (re.compile(r"\b\d{6}[- ]?\d{7}\b"), "[RRN]"),
]

# dict 키 이름이 비밀값을 담는 자리면 값 자체를 가린다(v0.5.7).
_SECRET_KEY_RE = re.compile(
    r"(?i)^(?:password|passwd|pwd|secret|client[_-]?secret|secret[_-]?key|api[_-]?key|apikey|"
    r"access[_-]?token|refresh[_-]?token|auth[_-]?token|id[_-]?token|private[_-]?key|"
    r"authorization|proxy[_-]?authorization|set[_-]?cookie|cookie|x-api-key|pass|token)$")

# 한국 전화번호 — 휴대전화(010/011/016~019, +82 허용), 유선·지역번호(02, 031~065)
# 010-1234-5678 · 010 1234 5678 · 01012345678 · +82 10-1234-5678 · 02-123-4567 · 031-1234-5678
_PHONE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?<!\d)(?:\+?82[-. ]?)?0?1[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"),
    re.compile(r"(?<!\d)(?:\+?82[-. ]?)?0(?:2|[3-6][1-5])[-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"),
]

PHONE_MASKING = True  # security.redact_phone_numbers — 앱 시작·설정 변경 때 갱신된다


def set_phone_masking(enabled: bool) -> None:
    """전화번호 마스킹을 켜거나 끈다(설정 `security.redact_phone_numbers`)."""
    global PHONE_MASKING
    PHONE_MASKING = bool(enabled)


def phone_masking_enabled() -> bool:
    return PHONE_MASKING


def redact(text: str, *, phone: bool | None = None) -> str:
    """문자열에서 키·카드번호·주민번호(+ 전화번호) 모양을 지운다.

    phone: None 이면 전역 설정(PHONE_MASKING)을 따른다. True/False 로 그 호출만 정할 수도 있다.
    """
    if not text:
        return text
    out = str(text)
    for pattern, repl in _PATTERNS:
        out = pattern.sub(repl, out)
    use_phone = PHONE_MASKING if phone is None else bool(phone)
    if use_phone:
        for pattern in _PHONE_PATTERNS:
            out = pattern.sub("[PHONE]", out)
    return out


def redact_obj(value, *, phone: bool | None = None):
    """dict/list 안의 문자열까지 재귀적으로 마스킹한다. 키 이름이 비밀값 자리면 값을 통째로 가린다(v0.5.7)."""
    if isinstance(value, str):
        return redact(value, phone=phone)
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if isinstance(k, str) and _SECRET_KEY_RE.match(k.strip()):
                if isinstance(v, str) and v.strip() and v.strip() not in ("[KEY]", "[REDACTED]"):
                    out[k] = "[KEY]" if len(v.strip()) >= 6 else redact(v, phone=phone)
                    continue
                if isinstance(v, (dict, list)):
                    out[k] = redact_obj(v, phone=phone)
                    continue
            out[k] = redact_obj(v, phone=phone)
        return out
    if isinstance(value, (list, tuple)):
        return [redact_obj(v, phone=phone) for v in value]
    return value


__all__ = ["redact", "redact_obj", "set_phone_masking", "phone_masking_enabled", "PHONE_MASKING"]
