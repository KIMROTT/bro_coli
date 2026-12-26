"""한국어 음성 명령 → 레시피 동작 매핑(v0.9.0 Phase 3).

규칙(정규식)뿐이라 LLM 없이 1ms 안에 끝난다. 여기서 못 잡은 문장은 AI 경로로 넘어간다.
"""

from __future__ import annotations

import re

from .base import RecipeCall, parse_clock_seconds

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
YT_WORDS = ("유튜브", "영상", "동영상", "타임라인")
SEEK_VERBS = ("옮겨", "이동", "점프", "맞춰", "바꿔", "가줘", "이동해", "이동시켜")


def _yt_context(text: str, foreground: str) -> bool:
    return foreground == "browser" or any(w in text for w in YT_WORDS)


def _kind(word: str) -> str:
    if word in ("문서",):
        return "doc"
    if word in ("사진",):
        return "image"
    if word in ("영상", "동영상"):
        return "video"
    return "any"


def _field(text: str, pattern: str) -> str:
    m = re.search(pattern, text)
    return (m.group(1).strip(" ,.:") if m else "")[:300]


def match(text: str, *, foreground: str = "other") -> RecipeCall | None:
    raw = str(text or "").strip()
    t = re.sub(r"\s+", " ", raw)
    if not t:
        return None
    fg = str(foreground or "other")

    # 1) 최근 한글 문서 (files 보다 먼저)
    if ("한글" in t or "hwpx" in t.lower() or "hwp" in t.lower()) and "최근" in t:
        if any(v in t for v in ("열어", "켜", "보여")):
            return RecipeCall("hwpx", "open_recent", {}, text=raw)
        return RecipeCall("hwpx", "list_recent", {}, text=raw)

    # 2) 최근 문서·파일·사진·영상
    m = re.search(r"최근\s*(문서|파일|사진|영상|동영상)?\s*(?:을|를|이|가)?\s*(열어|켜|보여|뭐|목록|알려)", t)
    if m:
        kind = _kind(m.group(1) or "")
        if any(v in (m.group(2) or "") for v in ("열어", "켜")):
            return RecipeCall("files", "open_recent", {"kind": kind}, text=raw)
        return RecipeCall("files", "list_recent", {"kind": kind}, text=raw)

    # 3) YouTube 타임라인 이동
    if _yt_context(t, fg) and ("초" in t or ":" in t or "분" in t):
        if "타임라인" in t or "구간" in t or (any(v in t for v in SEEK_VERBS) and ("분" in t or "초" in t)):
            seconds = parse_clock_seconds(t)
            if seconds is not None and seconds > 0:
                return RecipeCall("youtube", "seek", {"seconds": int(seconds)}, text=raw)

    # 4) YouTube 재생 제어
    if _yt_context(t, fg):
        if "다음 영상" in t:
            return RecipeCall("youtube", "next", {}, text=raw)
        if "이전 영상" in t:
            return RecipeCall("youtube", "previous", {}, text=raw)
        if "음소거" in t:
            if any(v in t for v in ("풀", "해제", "켜")):
                return RecipeCall("youtube", "unmute", {}, text=raw)
            return RecipeCall("youtube", "mute", {}, text=raw)
        if any(v in t for v in ("일시정지", "정지해", "잠깐 멈", "멈춰줘", "멈춰 줘")):
            return RecipeCall("youtube", "pause", {}, text=raw)
        if any(v in t for v in ("다시 재생", "재생해", "재생 시작", "플레이", "계속 재생", "틀어줘")):
            return RecipeCall("youtube", "play", {}, text=raw)
        rate = re.search(r"(\d+(?:\.\d+)?)\s*배(?:속)?(?:로)?\s*(?:틀어|재생|해|바꿔)", t)
        if rate and any(v in t for v in ("영상", "유튜브", "재생", "배속")):
            return RecipeCall("youtube", "speed", {"rate": float(rate.group(1))}, text=raw)

    # 5) YouTube 검색 (freefall 이 먼저 잡지 못한 표현만 여기 도달)
    m = re.search(r"유튜브에서\s+(.+?)\s*(?:검색|찾아)", t)
    if m and m.group(1).strip():
        return RecipeCall("youtube", "search", {"query": m.group(1).strip()}, text=raw)

    # 6) Gmail 작성
    if any(k in t for k in ("메일", "이메일", "편지")):
        em = EMAIL_RE.search(t)
        if em and any(v in t for v in ("써", "작성", "보내", "쓰")):
            subject = _field(t, r"제목(?:은|이|:)?\s*(.+?)(?=\s*(?:,|그리고|내용|본문|$))")
            body = _field(t, r"(?:내용|본문)(?:은|이|:)?\s*(.+)$")
            return RecipeCall("gmail", "compose", {"to": em.group(0), "subject": subject, "body": body}, text=raw)
        m2 = re.search(r"(?:지메일|메일|gmail)\s*에서\s+(.+?)\s*(?:찾아|검색)", t, re.IGNORECASE)
        if m2 and m2.group(1).strip():
            return RecipeCall("gmail", "search", {"query": m2.group(1).strip()}, text=raw)
        m3 = re.search(r"(받은편지함|보낸편지함|임시보관함|스팸|휴지통)\s*(?:을|를|이|가)?\s*(열어|보여|가줘)", t)
        if m3:
            return RecipeCall("gmail", "folder", {"name": m3.group(1)}, text=raw)

    # 7) 웹 검색 URL
    m = re.search(r"^(네이버|구글|다음)에서\s+(.+?)\s*(?:검색|찾아)", t)
    if m and m.group(2).strip():
        site = {"네이버": "naver", "구글": "google", "다음": "google"}[m.group(1)]
        return RecipeCall("websearch", "search", {"site": site, "query": m.group(2).strip()}, text=raw)
    return None


__all__ = ["match", "EMAIL_RE"]
