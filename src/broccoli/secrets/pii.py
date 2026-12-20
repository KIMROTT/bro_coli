"""한국형 개인정보(PII) 마스킹·복원 — 외부 LLM 전송 직전에만 쓴다(v0.7.0 A4).

- 로그용 `redact.py` 와 달리 되돌릴 수 있는 토큰(`[PII_종류_N]`)으로 바꾼다.
- 매핑(토큰→원문)은 호출 중 로컬 메모리에만 두고 DB·로그·파일·전역에 남기지 않는다.
- 대상: 주민등록번호(RRN), 한국 전화번호(PHONE), 카드번호(CARD), 계좌번호(ACCOUNT).
- 날짜·금액·버전·파일크기·'010' 단독 같은 비PII 숫자는 건드리지 않는다.
"""

from __future__ import annotations

import copy
import re

__all__ = [
    "mask_text",
    "restore_text",
    "mask_messages",
    "StreamRestorer",
]

# (종류, 정규식, 추출 그룹, 검증 함수) — 우선순위 순. 같은 위치면 앞선 패턴이 이긴다.
_RRN_CONTEXT = r"(?:주민등록번호|주민번호|RRN|rrn)"
_CARD_CONTEXT = r"(?:신용카드|체크카드|카드번호|카드|card)"
_ACCOUNT_CONTEXT = r"(?:계좌번호|계좌|입금|송금|은행|account)"


def _valid_account_digits(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    return 10 <= len(digits) <= 14


def _valid_account_labeled(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if not 10 <= len(digits) <= 14:
        return False
    if "--" in value or value.startswith("-") or value.endswith("-"):
        return False
    return True


def _valid_card_labeled(value: str) -> bool:
    return 13 <= len(value) <= 19 and value.isdigit()


# 그룹 번호 0 은 전체 매치, 1 이상은 해당 캡처 그룹(라벨 문맥 제외).
_DETECTORS: list[tuple[str, re.Pattern[str], int, object]] = [
    # 주민등록번호: 하이픈/공백 6-7 형식은 문맥 없이도 인정
    ("RRN", re.compile(r"(?<!\d)\d{6}[- ]\d{7}(?!\d)"), 0, None),
    # 붙여쓴 13자리는 라벨 문맥이 있을 때만
    ("RRN", re.compile(rf"{_RRN_CONTEXT}\s*[:：=]?\s*(\d{{13}})(?!\d)"), 1, None),
    # 카드번호: 4-4-4-4 · 4-6-5 등 구분자 형식
    ("CARD", re.compile(r"(?<!\d)\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}(?!\d)"), 0, None),
    ("CARD", re.compile(r"(?<!\d)\d{4}[- ]\d{6}[- ]\d{5}(?!\d)"), 0, None),
    # 붙여쓴 카드번호는 라벨 문맥이 있을 때만
    ("CARD", re.compile(rf"{_CARD_CONTEXT}\s*(?:번호)?\s*[:：=]?\s*(\d{{13,19}})(?!\d)"), 1, _valid_card_labeled),
    # 휴대전화: 010/011/016~019, +82, 구분자 유무
    ("PHONE", re.compile(r"(?<!\d)(?:\+?82[-. ]?)?0?1[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"), 0, None),
    # 유선·지역번호: 02, 031~065
    ("PHONE", re.compile(r"(?<!\d)(?:\+?82[-. ]?)?0(?:2|[3-6][1-5])[-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"), 0, None),
    # 계좌번호: 하이픈 2~4단, 전체 숫자 10~14자리
    ("ACCOUNT", re.compile(r"(?<![\d-])\d{2,6}(?:-\d{2,7}){1,3}(?![\d-])"), 0, _valid_account_digits),
    # 라벨 문맥이 있으면 붙여쓴 계좌번호도 허용
    ("ACCOUNT", re.compile(rf"{_ACCOUNT_CONTEXT}\s*(?:번호)?\s*[:：=]?\s*(\d(?:[\d-]{{8,16}})\d)(?!\d)"), 1,
     _valid_account_labeled),
]

_TOKEN_RE = re.compile(r"\[PII_[A-Z]+_\d+\]")


def _candidates(text: str) -> list[tuple[int, int, int, str]]:
    found: list[tuple[int, int, int, str]] = []
    for priority, (kind, pattern, group, validator) in enumerate(_DETECTORS):
        for match in pattern.finditer(text):
            start, end = match.span(group)
            if start < 0 or end <= start:
                continue
            value = text[start:end]
            if validator is not None and not validator(value):
                continue
            found.append((start, end, priority, kind))
    # 왼쪽부터, 같은 시작이면 우선순위 순. 겹치면 먼저 채택된 것을 유지.
    found.sort(key=lambda item: (item[0], item[2], -(item[1] - item[0])))
    accepted: list[tuple[int, int, int, str]] = []
    last_end = -1
    for start, end, priority, kind in found:
        if start < last_end:
            continue
        accepted.append((start, end, priority, kind))
        last_end = end
    return accepted


class _Masker:
    """한 요청 안에서 종류별 번호를 이어 센다."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.mapping: dict[str, str] = {}

    def mask(self, text: str) -> str:
        if not text:
            return text
        matches = _candidates(text)
        if not matches:
            return text
        out: list[str] = []
        pos = 0
        for start, end, _priority, kind in matches:
            out.append(text[pos:start])
            count = self.counts.get(kind, 0) + 1
            self.counts[kind] = count
            token = f"[PII_{kind}_{count}]"
            self.mapping[token] = text[start:end]
            out.append(token)
            pos = end
        out.append(text[pos:])
        return "".join(out)


def mask_text(text: str) -> tuple[str, dict[str, str]]:
    """문자열에서 한국형 PII 를 토큰으로 치환하고 (마스킹문, 토큰→원문 매핑)을 돌려준다."""
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else "", {}
    masker = _Masker()
    masked = masker.mask(text)
    return masked, masker.mapping


def restore_text(text: str, mapping: dict[str, str]) -> str:
    """마스킹된 토큰을 로컬 매핑으로 원문 복원한다(한 번에 치환해 연쇄 복원 없음)."""
    if not isinstance(text, str) or not text or not mapping:
        return text
    return _TOKEN_RE.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)


def _walk_mask(obj, masker: _Masker):
    """복사본을 순회하며 'text'·'content' 문자열 값을 마스킹한다(원본 불변)."""
    if isinstance(obj, list):
        return [_walk_mask(item, masker) for item in obj]
    if isinstance(obj, dict):
        out: dict = {}
        for key, value in obj.items():
            if key in ("text", "content") and isinstance(value, str):
                out[key] = masker.mask(value)
            else:
                out[key] = _walk_mask(value, masker)
        return out
    return obj


def mask_messages(messages: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """메시지 목록을 깊은 복사해 텍스트 필드의 PII 를 토큰으로 치환한다.

    원본 messages 는 변하지 않는다. 모든 역할(system 포함)의 content(str 또는 parts list)와
    dict 안의 'text' 필드를 마스킹한다.
    """
    if not isinstance(messages, list):
        return [], {}
    copied = copy.deepcopy(messages)
    masker = _Masker()
    masked = [_walk_mask(message, masker) for message in copied]
    return masked, masker.mapping


class StreamRestorer:
    """스트림 델타에서 토큰이 조각나도 복원되도록 꼬리 일부를 보류하는 복원기.

    매핑에 있는 토큰의 접두사와 일치하는 꼬리만 다음 청크까지 버퍼에 남긴다.
    스트림이 끝나면 flush() 로 남은 버퍼를 내보낸다.
    """

    def __init__(self, mapping: dict[str, str]):
        self._mapping = mapping or {}
        self._buf = ""
        self._keys = list(self._mapping.keys())

    def _hold_len(self, buf: str) -> int:
        if not buf or not self._keys:
            return 0
        max_len = min(len(buf), max(len(k) for k in self._keys) - 1)
        for length in range(max_len, 0, -1):
            suffix = buf[-length:]
            if any(key.startswith(suffix) and len(key) > length for key in self._keys):
                return length
        return 0

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        if not self._mapping:
            return chunk
        self._buf += chunk
        hold = self._hold_len(self._buf)
        if hold:
            emit = self._buf[:-hold]
            self._buf = self._buf[-hold:]
        else:
            emit = self._buf
            self._buf = ""
        return restore_text(emit, self._mapping)

    def flush(self) -> str:
        if not self._buf:
            return ""
        rest = self._buf
        self._buf = ""
        return restore_text(rest, self._mapping)

    def reset(self) -> None:
        self._buf = ""
