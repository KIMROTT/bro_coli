"""긴 대화 압축 — 오래된 메시지를 요약해 프롬프트 토큰을 아끼고 맥락을 이어 간다(긴 대화 요약).

- 최근 KEEP_RECENT(12)개 메시지는 원문 그대로 두고, 그보다 오래된 메시지가 MIN_OLD(6)개 이상이고
  글자 수가 MIN_OLD_CHARS(3000) 이상일 때만 summarize 콜백(보조 모델)으로 하나의 요약으로 합친다.
- 요약은 app_settings `conv_summary.<session_id>` = {upto_id: 마지막으로 요약에 포함한 메시지 id, text} 로 저장하고,
  runner 가 system 프롬프트의 '이전 대화 요약' 구역에 넣는다.
- 이 모듈은 '언제·무엇을 요약할지'만 결정한다. 실제 LLM 호출은 runner 가 넘겨주는 summarize(previous, transcript) 가 한다.
"""

from __future__ import annotations

import sqlite3

from ..db import repo

KEEP_RECENT = 12
MIN_OLD = 6
MIN_OLD_CHARS = 3000
MAX_TRANSCRIPT_CHARS = 6000
MAX_SUMMARY_CHARS = 1600
# M3-2 기본값 — 설정 키(compression.*)로 바꿀 수 있다
PROTECT_FIRST_N = 3              # 첫 N개 메시지는 요약하지 않는다(첫 요청·첫 답 보호)
MIN_TAIL_USER_MESSAGES = 1       # 꼬리 구간(원문 유지)에 사용자 메시지를 이 수 이상 남긴다
# v0.5.5 Step 3: 실패 시 최대 1회만 재시도(기존 3회) — 무료 API 429·토큰 낭비를 줄인다.
MAX_ATTEMPTS = 2                 # 요약 실패(예외·빈 요약) 시 최대 시도 횟수

SUMMARY_PROMPT = (
    "너는 사용자와 콜리가 나눈 긴 대화의 앞부분을 요약하는 도우미다. 나중에 대화를 이어 갈 수 있도록 "
    "핵심 사실·사용자의 요청과 선호·내린 결정·실행 결과·아직 할 일만 한국어 8~12줄 이내로 정리하라.\n"
    "규칙:\n"
    "- [지금까지의 요약] 이 있으면 새 대화 내용과 합쳐 하나의 요약으로 다시 쓴다(기존 요약을 버리지 않는다).\n"
    "- 일회성 잡담·인사는 뺀다. 숫자·날짜·파일 이름처럼 나중에 다시 쓸 사실은 그대로 적는다.\n"
    "- 비밀번호·API 키·주민등록번호·카드번호 같은 민감정보는 쓰지 않는다.\n"
    "- 사용자가 한 말을 지어내지 않는다.\n"
    "출력은 요약문만(머리말·설명 없이)."
)


def _key(session_id: str) -> str:
    return f"conv_summary.{session_id}"


def get_summary(conn: sqlite3.Connection, session_id: str) -> dict:
    stored = repo.get_setting(conn, _key(session_id), None)
    if isinstance(stored, dict):
        return {"upto_id": str(stored.get("upto_id") or ""), "text": str(stored.get("text") or "")}
    return {"upto_id": "", "text": ""}


def clear_summary(conn: sqlite3.Connection, session_id: str) -> None:
    repo.set_setting(conn, _key(session_id), None)


def _unconsumed(messages: list[dict], upto_id: str) -> list[dict]:
    if not upto_id:
        return messages
    ids = [m["id"] for m in messages]
    if upto_id not in ids:
        return messages  # 요약이 가리키던 메시지가 사라졌으면 처음부터 다시
    return messages[ids.index(upto_id) + 1:]


def _int_setting(conn, key: str, default: int) -> int:
    value = repo.get_setting(conn, key, default)
    if isinstance(value, bool) or value is None or value == "":
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def maybe_compress(conn: sqlite3.Connection, session_id: str, *, summarize) -> dict | None:
    """요약이 새로 만들어졌으면 {count, chars, upto_id, text}, 아니면 None.

    summarize(previous_summary: str, transcript: str) -> str

    M3-2 설정:
    - compression.protect_first_n (기본 3): 대화의 첫 N개 메시지는 요약하지 않는다(첫 요청·첫 답 보호)
    - compression.min_tail_user_messages (기본 1): 최근 꼬리 구간에 사용자 메시지가 이 수만큼 남도록 원문 유지 범위를 넓힌다
    - compression.max_attempts (기본 3): summarize 가 예외를 내거나 빈 요약을 돌려주면 그 횟수까지 다시 시도
    """
    protect_n = max(0, _int_setting(conn, "compression.protect_first_n", PROTECT_FIRST_N))
    min_tail_user = max(0, _int_setting(conn, "compression.min_tail_user_messages", MIN_TAIL_USER_MESSAGES))
    max_attempts = max(1, _int_setting(conn, "compression.max_attempts", MAX_ATTEMPTS))
    messages = [m for m in repo.list_messages(conn, session_id, limit=200) if m["role"] in ("user", "assistant")]
    stored = get_summary(conn, session_id)
    unconsumed = _unconsumed(messages, stored["upto_id"])
    if len(unconsumed) <= KEEP_RECENT:
        return None
    tail_start = len(unconsumed) - KEEP_RECENT
    while tail_start > 0 and sum(1 for m in unconsumed[tail_start:] if m["role"] == "user") < min_tail_user:
        tail_start -= 1
    protected_ids = {m["id"] for m in messages[:protect_n]}
    candidates = [m for m in unconsumed[:tail_start] if m["id"] not in protected_ids]
    if len(candidates) < MIN_OLD:
        return None
    transcript = "\n".join(
        f"{'사용자' if m['role'] == 'user' else '콜리'}: {str(m['content'])[:600]}" for m in candidates)
    if len(transcript) < MIN_OLD_CHARS:
        return None
    transcript = transcript[-MAX_TRANSCRIPT_CHARS:]
    summary = ""
    for _attempt in range(max_attempts):
        try:
            summary = str(summarize(stored["text"], transcript) or "").strip()
        except Exception:  # noqa: BLE001 — 요약 실패는 다음 시도에서 다시
            summary = ""
        if summary:
            break
    if not summary:
        return None
    summary = summary[:MAX_SUMMARY_CHARS]
    repo.set_setting(conn, _key(session_id), {
        "upto_id": candidates[-1]["id"], "text": summary, "updated_at": repo.now_iso()})
    return {"count": len(candidates), "chars": len(summary), "upto_id": candidates[-1]["id"], "text": summary}


__all__ = ["KEEP_RECENT", "MIN_OLD", "MIN_OLD_CHARS", "MAX_SUMMARY_CHARS", "SUMMARY_PROMPT",
           "PROTECT_FIRST_N", "MIN_TAIL_USER_MESSAGES", "MAX_ATTEMPTS",
           "get_summary", "clear_summary", "maybe_compress"]
