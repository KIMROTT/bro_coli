"""반복 호출 가드 — 업스트림 참고 `tool_loop_guardrails` 참고(한국어·로컬 구조에 맞게 새로 구현).

- 도구 호출 기록(run 의 tool_calls 목록)만 보고 판정한다. 메모리 상태를 두지 않으므로
  승인·질문 대기로 멈췄다가 재개돼도 반복 횟수가 이어진다.
- 세 가지 반복:
  1) exact_failure       — 정확히 같은 (도구, 인자) 호출이 연속 실패
  2) same_tool_failure   — 같은 도구가 연속 실패
  3) idempotent_no_progress — 읽기 전용 도구가 같은 인자로 같은 결과만 되돌려 줌(무진행)
- 경고(warn)는 도구 결과 관찰 끝에 안내 문구를 붙여 모델이 스스로 벗어나게 하고(steer),
  중단(stop)은 임계를 넘으면 실행기(runner)가 그 실행을 멈추게 한다.
  임계 0 = 그 항목 끄기.
- 웹 검색 상한(loop_caps.max_web_searches)은 실행 전에 따로 검사한다.

설정 키(기본값):
  tool_loop_guardrails.warn_after.exact_failure 2 / same_tool_failure 3 / idempotent_no_progress 2
  tool_loop_guardrails.hard_stop_after.exact_failure 5 / same_tool_failure 8 / idempotent_no_progress 5
  tool_loop_guardrails.loop_caps.max_web_searches 50
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

# 실패로 세는 상태 — 거부(denied)·만료(canceled)도 모델 관점에서는 실패한 시도다.
FAILURE_STATUSES = ("failed", "denied", "canceled")

# 읽기 전용 도구 — 같은 인자로 같은 결과가 다시 나오면 '무진행'
READ_ONLY_TOOLS = frozenset({"fs_list", "fs_read", "fs_search", "web_search", "fetch_url", "kb_search"})

PREFIX = "tool_loop_guardrails."


@dataclass(frozen=True)
class GuardConfig:
    warn_exact: int = 2
    warn_same_tool: int = 3
    warn_no_progress: int = 2
    stop_exact: int = 5
    stop_same_tool: int = 8
    stop_no_progress: int = 5
    max_web_searches: int = 50


@dataclass(frozen=True)
class Verdict:
    action: str   # "warn" | "stop"
    kind: str     # "exact_failure" | "same_tool_failure" | "idempotent_no_progress"
    count: int
    message: str


def _as_int(value, default: int) -> int:
    if value is None or value == "" or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def load_config(get) -> GuardConfig:
    """get(key, default) 로 설정을 읽어 GuardConfig 를 만든다(없거나 이상한 값이면 기본값)."""
    base = GuardConfig()

    def n(name: str, default: int) -> int:
        return max(0, _as_int(get(PREFIX + name, default), default))

    return GuardConfig(
        warn_exact=n("warn_after.exact_failure", base.warn_exact),
        warn_same_tool=n("warn_after.same_tool_failure", base.warn_same_tool),
        warn_no_progress=n("warn_after.idempotent_no_progress", base.warn_no_progress),
        stop_exact=n("hard_stop_after.exact_failure", base.stop_exact),
        stop_same_tool=n("hard_stop_after.same_tool_failure", base.stop_same_tool),
        stop_no_progress=n("hard_stop_after.idempotent_no_progress", base.stop_no_progress),
        max_web_searches=n("loop_caps.max_web_searches", base.max_web_searches),
    )


def _args_hash(call: dict) -> str:
    return str(call.get("args_hash") or "")


def _output_hash(call: dict) -> str:
    raw = call.get("output_json")
    if raw is None:
        raw = json.dumps(call.get("output"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(str(raw).encode("utf-8")).hexdigest()[:16]


def _failed(call: dict) -> bool:
    return call.get("status") in FAILURE_STATUSES


def analyze(calls: list[dict], config: GuardConfig | None = None) -> Verdict | None:
    """run 의 도구 호출 기록(시간순, 마지막 호출 포함)을 보고 판정한다. 반복이 아니면 None."""
    cfg = config or GuardConfig()
    if not calls:
        return None
    last = calls[-1]
    tool = str(last.get("tool") or "")

    if _failed(last):
        n_exact = 0
        for call in reversed(calls):
            if _failed(call) and call.get("tool") == tool and _args_hash(call) == _args_hash(last):
                n_exact += 1
            else:
                break
        n_tool = 0
        for call in reversed(calls):
            if _failed(call) and call.get("tool") == tool:
                n_tool += 1
            else:
                break
        if cfg.stop_exact > 0 and n_exact >= cfg.stop_exact:
            return Verdict("stop", "exact_failure", n_exact, (
                f"같은 도구({tool})를 같은 인자로 {n_exact}번 실패해서 반복을 멈췄어요. "
                "다른 방법을 찾거나 사용자에게 도움을 요청하세요."))
        if cfg.stop_same_tool > 0 and n_tool >= cfg.stop_same_tool:
            return Verdict("stop", "same_tool_failure", n_tool, (
                f"도구({tool})가 {n_tool}번 연속 실패해서 반복을 멈췄어요. "
                "다른 방법을 찾거나 사용자에게 도움을 요청하세요."))
        if cfg.warn_exact > 0 and n_exact >= cfg.warn_exact:
            return Verdict("warn", "exact_failure", n_exact, (
                f"[반복 감지] 같은 도구({tool})를 같은 인자로 {n_exact}번 실패했어요. "
                "방법을 바꾸거나 지금까지 알아낸 것으로 답하세요."))
        if cfg.warn_same_tool > 0 and n_tool >= cfg.warn_same_tool:
            return Verdict("warn", "same_tool_failure", n_tool, (
                f"[반복 감지] 도구({tool})가 {n_tool}번 연속 실패했어요. "
                "방법을 바꾸거나 지금까지 알아낸 것으로 답하세요."))
        return None

    if last.get("status") == "succeeded" and tool in READ_ONLY_TOOLS:
        key = _args_hash(last)
        out = _output_hash(last)
        n_progress = 0
        for call in reversed(calls):
            if call.get("status") != "succeeded":
                continue
            if call.get("tool") != tool or _args_hash(call) != key:
                continue
            if _output_hash(call) == out:
                n_progress += 1
            else:
                break  # 같은 호출이 다른 결과를 냈으면 진행이 있었다 → 여기서 끊는다
        if cfg.stop_no_progress > 0 and n_progress >= cfg.stop_no_progress:
            return Verdict("stop", "idempotent_no_progress", n_progress, (
                f"같은 읽기({tool})가 같은 결과만 {n_progress}번 되돌려 줘서 반복을 멈췄어요. "
                "지금까지 알아낸 내용으로 답하거나 사용자에게 물어보세요."))
        if cfg.warn_no_progress > 0 and n_progress >= cfg.warn_no_progress:
            return Verdict("warn", "idempotent_no_progress", n_progress, (
                f"[반복 감지] 같은 읽기({tool})가 같은 결과를 {n_progress}번 되돌려 줬어요. "
                "새 정보가 없으니 다른 방법을 쓰거나 지금까지 알아낸 것으로 답하세요."))
    return None


def web_search_cap_reached(calls: list[dict], limit: int) -> bool:
    """이번 실행에서 이미 웹 검색을 limit 번(성공 기준) 했으면 True. limit <= 0 이면 상한 없음."""
    if limit <= 0:
        return False
    used = sum(1 for call in calls if call.get("tool") == "web_search" and call.get("status") == "succeeded")
    return used >= limit


__all__ = ["FAILURE_STATUSES", "READ_ONLY_TOOLS", "PREFIX", "GuardConfig", "Verdict", "load_config",
           "analyze", "web_search_cap_reached"]
