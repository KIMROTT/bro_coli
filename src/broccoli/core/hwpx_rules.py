"""한글 공문서 규칙 (M5-3) — 순수 파이썬 규칙 모음. 엔진(hwpx_automation)을 import 하지 않는다.

- 금액 한글 병기: `format_amount(12340)` → ``금12,340원(금일만이천삼백사십원)``
  (행정 효율과 협업 촉진에 관한 규정 시행규칙 관행 — 위변조 방지 표기라 '일'을 생략하지 않는다:
   113560 → 일십일만삼천오백육십)
- 공문 날짜: `format_gongmun_date(date(2026, 7, 10))` → ``2026.7.10.(금)`` (0 없음, 일 뒤 마침표, 요일 괄호)
- 검수(각 함수는 이슈 dict 목록 반환: {"check","code","severity","message","context","where"}):
  `check_hierarchy`(□ > ○ > - 위계), `check_weekdays`(실제 달력 대조), `check_amounts`(병기 누락·불일치),
  `check_residue`({{}}·○○○·(예시)), `check_pii`(주민번호·휴대전화·이메일 — 마스킹), `check_blanks`(빈칸)
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Iterable, Sequence

WEEKDAYS = "월화수목금토일"

_DIGITS = "영일이삼사오육칠팔구"
_SMALL_UNITS = ((1000, "천"), (100, "백"), (10, "십"), (1, ""))
_BIG_UNITS = ((10**16, "경"), (10**12, "조"), (10**8, "억"), (10**4, "만"), (1, ""))
AMOUNT_STYLES = ("gongmun", "ilgeum")

_MAX_CONTEXT = 60


# ── 금액 한글 병기 ──────────────────────────────────────────
def _group_to_korean(n: int) -> str:
    """0~9999를 한글로. '일'을 생략하지 않는다(일천·일백·일십)."""
    parts: list[str] = []
    for value, unit in _SMALL_UNITS:
        digit, n = divmod(n, value)
        if digit:
            parts.append(_DIGITS[digit] + unit)
    return "".join(parts)


def amount_to_korean(n: int) -> str:
    """정수 금액의 한글 읽기. 예: 12340 → 일만이천삼백사십, 113560 → 일십일만삼천오백육십."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise ValueError("금액은 정수여야 합니다.")
    if n < 0:
        raise ValueError("금액은 음수일 수 없습니다.")
    if n == 0:
        return "영"
    parts: list[str] = []
    for value, unit in _BIG_UNITS:
        group, n = divmod(n, value)
        if group:
            parts.append(_group_to_korean(group) + unit)
    return "".join(parts)


def format_amount(n: int, style: str = "gongmun") -> str:
    """금액 표기 — gongmun: 금12,340원(금일만이천삼백사십원) / ilgeum: 일금 12,340원정(일금 일만이천삼백사십원정)."""
    if style not in AMOUNT_STYLES:
        raise ValueError(f"style 은 {'/'.join(AMOUNT_STYLES)} 중 하나여야 합니다: {style}")
    reading = amount_to_korean(n)
    if style == "gongmun":
        return f"금{n:,}원(금{reading}원)"
    return f"일금 {n:,}원정(일금 {reading}원정)"


# ── 공문 날짜·요일 ─────────────────────────────────────────
def parse_date(value) -> _dt.date:
    """date/datetime 또는 'YYYY-MM-DD'·'YYYY.M.D'·'YYYYMMDD' → date. 달력에 없으면 ValueError."""
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    text = str(value or "")
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", text)
    if m:
        y, mo, d = (int(x) for x in m.groups())
    else:
        digits = re.sub(r"\D", "", text)
        if len(digits) != 8:
            raise ValueError(f"날짜는 YYYY-MM-DD 형식이어야 합니다: {value}")
        y, mo, d = int(digits[:4]), int(digits[4:6]), int(digits[6:8])
    try:
        return _dt.date(y, mo, d)
    except ValueError:
        raise ValueError(f"달력에 없는 날짜입니다: {value}") from None


def weekday_of(value) -> str:
    return WEEKDAYS[parse_date(value).weekday()]


def format_gongmun_date(value) -> str:
    """공문 날짜 표기: 2026.7.10.(금) — 월·일 앞 0 없음, 일 뒤 마침표, 요일 괄호."""
    d = parse_date(value)
    return f"{d.year}.{d.month}.{d.day}.({WEEKDAYS[d.weekday()]})"


# ── 이슈 도우미 ─────────────────────────────────────────────
def _short(text: str, limit: int = _MAX_CONTEXT) -> str:
    s = " ".join(str(text or "").split())
    if len(s) <= limit:
        return s
    return s[: limit - 1] + "…"


def _context(text: str, start: int, end: int, pad: int = 20, mask: str | None = None) -> str:
    left = text[max(0, start - pad):start]
    right = text[end:end + pad]
    token = mask if mask is not None else text[start:end]
    return _short(left + token + right)


def _issue(check: str, code: str, severity: str, message: str, *, context: str = "", where: str = "") -> dict:
    return {"check": check, "code": code, "severity": severity, "message": message,
            "context": _short(context), "where": str(where or "")}


def _iter_items(items: Iterable[tuple[str, str]]):
    for where, text in items or []:
        yield str(where or ""), str(text or "")


# ── 행안부 글머리 위계 □ > ○ > - (※ 참고) ────────────────────
_HIERARCHY = (("□", 0), ("○", 1), ("◯", 1), ("-", 2), ("−", 2), ("–", 2))
_NOTES = ("※", "*", "＊")
_DASH = ("-", "−", "–")


def check_hierarchy(items: Sequence[tuple[str, str]]) -> list[dict]:
    """위계 검사 — 상승 폭이 2 이상(□→-, ○ 없이 -)이거나 □ 없이 시작하면 오류.

    상위로 되돌아가는 것(예: - 다음 ○, ○ 다음 □)과 ※/* 참고 줄은 정상으로 본다.
    """
    issues: list[dict] = []
    last_level: int | None = None
    last_mark = ""
    for where, text in _iter_items(items):
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.startswith(_NOTES):
                continue
            level = None
            mark = ""
            for symbol, lvl in _HIERARCHY:
                if not line.startswith(symbol):
                    continue
                if symbol in _DASH and len(line) > 1 and not line[1].isspace():
                    continue  # "-5도", "-quoted" 같은 값/하이픈은 항목 기호가 아니다
                level, mark = lvl, symbol
                break
            if level is None:
                continue
            if last_level is None:
                if level != 0:
                    issues.append(_issue(
                        "hierarchy", "hierarchy-start", "error",
                        f"위계를 건너뛰었어요: '{mark}' 항목은 '□' 대항목 아래에 와야 합니다.",
                        context=line, where=where))
                last_level, last_mark = level, mark
                continue
            if level > last_level + 1:
                need = "○" if last_level == 0 else "-"
                issues.append(_issue(
                    "hierarchy", "hierarchy-skip", "error",
                    f"위계를 건너뛰었어요: '{last_mark}' 다음에는 '{need}' 가 와야 합니다('{mark}' 바로 쓰기 금지).",
                    context=line, where=where))
            last_level, last_mark = level, mark
    return issues


# ── 날짜·요일 ────────────────────────────────────────────────
_WEEKDAY_DOT_RE = re.compile(
    r"(?<![\d.])((?:19|20)\d{2})\s*(?:\.\s*|-\s*|년\s*)(\d{1,2})\s*(?:\.\s*|-\s*|월\s*)(\d{1,2})\s*(?:\.|일)?\s*\(\s*([월화수목금토일])\s*\)")
_PLAIN_DOT_RE = re.compile(
    r"(?<![\d.])((?:19|20)\d{2})\s*([.\-/])\s*(\d{1,2})\s*([.\-/])\s*(\d{1,2})(\s*\.)?(?!\d)")
_NYMD_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일")


def _safe_date(y: int, m: int, d: int) -> _dt.date | None:
    try:
        return _dt.date(y, m, d)
    except ValueError:
        return None


def _year_hint(y: int, m: int, d: int, given: str) -> str:
    for dy in (-1, 1):
        other = _safe_date(y + dy, m, d)
        if other is not None and WEEKDAYS[other.weekday()] == given:
            return f" 혹시 {y + dy}년이라면 {given}요일이 맞아요 — 연도를 확인하세요."
    return ""


def check_weekdays(items: Sequence[tuple[str, str]]) -> list[dict]:
    """문서 안 날짜의 요일을 실제 달력과 대조하고, 공문 표기(마침표·요일·0 없음)를 검사한다."""
    issues: list[dict] = []
    for where, text in _iter_items(items):
        taken: list[tuple[int, int]] = []
        for m in _WEEKDAY_DOT_RE.finditer(text):
            taken.append(m.span())
            y, mo, d, given = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
            raw = m.group(0)
            if "-" in raw.split("(")[0]:
                issues.append(_issue("weekday", "date-hyphen", "warning",
                                     "공문 날짜는 하이픈 대신 마침표를 씁니다: 2026. 7. 10.(금)",
                                     context=_context(text, m.start(), m.end()), where=where))
            if re.search(r"\.\s*0\d|년\s*0\d|월\s*0\d", raw) or re.search(r"\.\s*0\d", raw):
                issues.append(_issue("weekday", "date-zero-pad", "warning",
                                     "월·일 앞에는 0을 쓰지 않아요: 2026. 7. 10.(금)",
                                     context=_context(text, m.start(), m.end()), where=where))
            real = _safe_date(y, mo, d)
            if real is None:
                issues.append(_issue("weekday", "date-invalid", "error",
                                     f"달력에 없는 날짜예요: {y}. {mo}. {d}.", context=_context(text, m.start(), m.end()), where=where))
                continue
            actual = WEEKDAYS[real.weekday()]
            if actual != given:
                issues.append(_issue(
                    "weekday", "weekday-mismatch", "error",
                    f"{y}. {mo}. {d}.({given})의 요일이 실제와 달라요 — {y}. {mo}. {d}.은 {actual}요일입니다."
                    + _year_hint(y, mo, d, given),
                    context=_context(text, m.start(), m.end()), where=where))
        for m in _PLAIN_DOT_RE.finditer(text):
            if any(s < m.end() and m.start() < e for s, e in taken):
                continue
            y, s1, mo, s2, d, trailing = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4), int(m.group(5)), m.group(6)
            ctx = _context(text, m.start(), m.end())
            if s1 == "-" or s2 == "-":
                issues.append(_issue("weekday", "date-hyphen", "warning",
                                     "공문 날짜는 하이픈 대신 마침표를 쓰고 요일을 붙입니다: 2026. 7. 10.(금)",
                                     context=ctx, where=where))
                continue
            real = _safe_date(y, mo, d)
            if real is None:
                issues.append(_issue("weekday", "date-invalid", "error", f"달력에 없는 날짜예요: {y}. {mo}. {d}.", context=ctx, where=where))
                continue
            if re.search(r"\.\s*0\d", m.group(0)):
                issues.append(_issue("weekday", "date-zero-pad", "warning",
                                     "월·일 앞에는 0을 쓰지 않아요: 2026. 7. 10.", context=ctx, where=where))
            if not trailing:
                issues.append(_issue("weekday", "weekday-missing", "warning",
                                     f"날짜 끝에 마침표와 요일을 붙여요: {y}. {mo}. {d}.({WEEKDAYS[real.weekday()]})",
                                     context=ctx, where=where))
            else:
                issues.append(_issue("weekday", "weekday-missing", "warning",
                                     f"날짜에 요일이 없어요: {y}. {mo}. {d}. → {y}. {mo}. {d}.({WEEKDAYS[real.weekday()]})",
                                     context=ctx, where=where))
    return issues


# ── 금액 병기 ────────────────────────────────────────────────
_PAIR_RE = re.compile(r"금\s*(\d[\d,]*)\s*원\s*\(\s*금\s*([가-힣]+?)\s*원\s*\)")
_PLAIN_AMOUNT_RE = re.compile(r"(?<![\d,])(\d{1,3}(?:,\d{3})+|\d{3,})\s*원")
_NUMBER_RE = re.compile(r"^\d{1,3}(?:,\d{3})*$|^\d+$")


def check_amounts(items: Sequence[tuple[str, str]], *, gongmun: bool = False) -> list[dict]:
    """금액 한글 병기 — 병기 누락(공문이면 error, 아니면 warning)·병기 한글 불일치(error)·'금 ' 띄어쓰기."""
    issues: list[dict] = []
    for where, text in _iter_items(items):
        spans: list[tuple[int, int]] = []
        for m in _PAIR_RE.finditer(text):
            spans.append(m.span())
            raw_num = m.group(1)
            ctx = _context(text, m.start(), m.end())
            if not _NUMBER_RE.match(raw_num):
                issues.append(_issue("amount", "amount-number-format", "warning",
                                     f"금액 숫자 표기가 올바르지 않아요: '{raw_num}'", context=ctx, where=where))
                continue
            n = int(raw_num.replace(",", ""))
            expected = amount_to_korean(n)
            given = m.group(2)
            if given != expected:
                issues.append(_issue(
                    "amount", "amount-korean-mismatch", "error",
                    f"금액 병기 한글이 숫자와 달라요: {raw_num}원의 한글은 '금{expected}원'입니다(지금: '금{given}원').",
                    context=ctx, where=where))
            if re.search(r"금\s+\d", m.group(0)) or re.search(r"\d\s+원", m.group(0)):
                issues.append(_issue("amount", "amount-space", "warning",
                                     "금액은 '금12,340원(금일만이천삼백사십원)'처럼 띄어 쓰지 않습니다.",
                                     context=ctx, where=where))
        for m in _PLAIN_AMOUNT_RE.finditer(text):
            if any(s < m.end() and m.start() < e for s, e in spans):
                continue
            digits = m.group(1).replace(",", "")
            if not digits.isdigit() or int(digits) < 1000:
                continue
            n = int(digits)
            issues.append(_issue(
                "amount", "amount-bracket-missing", "error" if gongmun else "warning",
                f"금액에 한글 병기가 없어요: '{m.group(0)}' → '{format_amount(n)}'",
                context=_context(text, m.start(), m.end()), where=where))
    return issues


# ── 잔존 마커·자리표시·예시 안내 ──────────────────────────────
_MARKER_RE = re.compile(r"\{\{[^{}\n]{1,40}\}\}")
_PLACEHOLDER_RE = re.compile(r"[○◯]{3,}|□{3,}|[△▲]{3,}|[×✕]{3,}")
_EXAMPLE_RE = re.compile(r"\(예시[^)\n]{0,20}\)|←\s*해당\s*시")


def check_residue(items: Sequence[tuple[str, str]]) -> list[dict]:
    issues: list[dict] = []
    for where, text in _iter_items(items):
        for m in _MARKER_RE.finditer(text):
            issues.append(_issue("residue", "residue-marker", "error",
                                 f"채우지 않은 마커가 남아 있어요: {m.group(0)}",
                                 context=_context(text, m.start(), m.end()), where=where))
        for m in _PLACEHOLDER_RE.finditer(text):
            issues.append(_issue("residue", "residue-placeholder", "error",
                                 f"자리표시가 남아 있어요: {m.group(0)}",
                                 context=_context(text, m.start(), m.end()), where=where))
        for m in _EXAMPLE_RE.finditer(text):
            issues.append(_issue("residue", "residue-example", "error",
                                 f"안내용 예시 표시가 남아 있어요: {m.group(0)}",
                                 context=_context(text, m.start(), m.end()), where=where))
    return issues


# ── 개인정보 ────────────────────────────────────────────────
_RRN_RE = re.compile(r"(?<!\d)(\d{6})\s?[-–]\s?([1-4]\d{6})(?!\d)")
_PHONE_RE = re.compile(r"(?<!\d)(01[016789])[-.\s]?(\d{3,4})[-.\s]?(\d{4})(?!\d)")
_EMAIL_RE = re.compile(r"(?<![\w.+-])([\w.+-]+)@([\w-]+(?:\.[\w-]+)+)")
PII_MASK = {"rrn": "******-*******", "phone": "010-****-****", "email": "a***@example.com"}


def _mask_all_pii(text: str) -> str:
    s = _RRN_RE.sub(PII_MASK["rrn"], text)
    s = _PHONE_RE.sub(lambda m: f"{m.group(1)}-****-****", s)
    s = _EMAIL_RE.sub(lambda m: f"{m.group(1)[:1]}***@{m.group(2)}", s)
    return s


def check_pii(items: Sequence[tuple[str, str]]) -> list[dict]:
    """개인정보(주민등록번호·휴대전화·이메일) — warning, 문맥은 통째로 마스킹한 사본에서만 잘라 남긴다."""
    issues: list[dict] = []

    def _masked_context(masked: str, m: re.Match) -> str:
        return _short(masked[max(0, m.start() - 20): m.end() + 24])

    for where, text in _iter_items(items):
        masked = _mask_all_pii(text)
        for m in _RRN_RE.finditer(text):
            issues.append(_issue("pii", "pii-rrn", "warning", "주민등록번호로 보이는 번호가 있어요 — 공개 문서면 지우세요.",
                                 context=_masked_context(masked, m), where=where))
        for m in _PHONE_RE.finditer(text):
            issues.append(_issue("pii", "pii-phone", "warning", "휴대전화번호로 보이는 번호가 있어요 — 공개 문서면 지우세요.",
                                 context=_masked_context(masked, m), where=where))
        for m in _EMAIL_RE.finditer(text):
            issues.append(_issue("pii", "pii-email", "warning", "이메일 주소가 있어요 — 공개 문서면 확인하세요.",
                                 context=_masked_context(masked, m), where=where))
    return issues


# ── 빈칸 ────────────────────────────────────────────────────
_LABEL_LINE_RE = re.compile(r"^\s*([가-힣A-Za-z][가-힣A-Za-z0-9()/·\s]{0,14}?)\s*[:：]\s*$")
_LABEL_WORDS = frozenset({
    "성명", "이름", "소속", "직위", "직급", "연락처", "전화", "전화번호", "팩스", "제목", "일시", "날짜", "시간",
    "장소", "참석자", "작성자", "담당", "담당자", "담당부서", "수신", "발신", "기안자", "보고자", "금액", "예산",
    "대상", "인원", "주소", "이메일", "회의명", "사업명", "기간", "목표", "부서", "학번", "생년월일",
})


def check_blanks(items: Sequence[tuple[str, str]], empty_cells: Sequence[dict] | None = None) -> list[dict]:
    """빈칸 — 라벨(:) 뒤가 빈 줄, 라벨 옆 빈 표 칸, 빈 표 칸(머리행 제외)."""
    issues: list[dict] = []
    for where, text in _iter_items(items):
        for line in text.splitlines():
            m = _LABEL_LINE_RE.match(line)
            if not m:
                continue
            label = m.group(1).strip()
            if label not in _LABEL_WORDS and len(label) > 10:
                continue
            issues.append(_issue("blank", "blank-label", "warning",
                                 f"라벨 '{label}:' 뒤가 비어 있어요.", context=line.strip(), where=where))
    for cell in empty_cells or []:
        label = str(cell.get("label") or "").strip()
        where = str(cell.get("where") or "")
        if label:
            issues.append(_issue("blank", "blank-cell", "warning",
                                 f"라벨 '{label}' 옆 칸이 비어 있어요.", context=label, where=where))
        else:
            issues.append(_issue("blank", "blank-cell", "warning", "빈 표 칸이 있어요.", context="", where=where))
    return issues


RULE_CHECKS = ("hierarchy", "weekday", "amount", "residue", "pii", "blank")


def run_text_checks(items: Sequence[tuple[str, str]], *, empty_cells: Sequence[dict] | None = None,
                    gongmun: bool = False, checks: Iterable[str] | None = None) -> list[dict]:
    """자체 규칙 검사 묶음 — checks 가 None 이면 RULE_CHECKS 전부. hierarchy 는 문단 항목만 본다."""
    wanted = set(RULE_CHECKS if checks is None else checks)
    issues: list[dict] = []
    if "hierarchy" in wanted:
        issues.extend(check_hierarchy(items))
    if "weekday" in wanted:
        issues.extend(check_weekdays(items))
    if "amount" in wanted:
        issues.extend(check_amounts(items, gongmun=gongmun))
    if "residue" in wanted:
        issues.extend(check_residue(items))
    if "pii" in wanted:
        issues.extend(check_pii(items))
    if "blank" in wanted:
        issues.extend(check_blanks(items, empty_cells))
    return issues


__all__ = [
    "WEEKDAYS", "AMOUNT_STYLES", "PII_MASK", "RULE_CHECKS",
    "amount_to_korean", "format_amount", "parse_date", "weekday_of", "format_gongmun_date",
    "check_hierarchy", "check_weekdays", "check_amounts", "check_residue", "check_pii", "check_blanks",
    "run_text_checks",
]
