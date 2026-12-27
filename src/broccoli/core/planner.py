"""플래너 — LLM에게 다음 행동을 JSON 하나로 받는다(§1.1 planner 계약).

출력(설명·코드펜스 없이 JSON 객체 하나):
  {"action":"tool","tool":"fs_list","args":{...},"thought":"..."}
  {"action":"respond","text":"최종 답변"}
  {"action":"ask_user","question":"되물을 질문"}
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

ACTIONS = ("tool", "respond", "ask_user", "tool_batch")
MAX_BATCH_CALLS = 6


class PlannerError(Exception):
    """플래너 출력이 계약(JSON)을 어겼을 때.

    kind: 형식 오류 유형(empty · dsml · action · json_truncated · json_invalid · missing_json · schema).
    """

    def __init__(self, message: str = "", kind: str = "schema"):
        super().__init__(message)
        self.kind = str(kind or "schema")


# v0.9.2 P1-3: 다른 모델 전용 도구 문법(DeepSeek DSML · tool_call 등)을 파싱 전에 감지한다.
FOREIGN_TOOL_TOKEN_RE = re.compile(
    r"</?\s*[|｜]\s*(?:DSML|tool[_\s▁-]*calls?|python_tag|function_call|invoke|im_start|im_end|"
    r"start_of_turn|end_of_turn|antml)[^<>\n]*[|｜]?\s*>"
    r"|[|｜]\s*DSML\s*[|｜]",
    re.IGNORECASE,
)


def strip_foreign_tool_tokens(text: str) -> tuple[str, bool]:
    """타 모델 전용 도구 토큰을 걷어 낸 (정리된 텍스트, 감지 여부)."""
    raw = str(text or "")
    found = bool(FOREIGN_TOOL_TOKEN_RE.search(raw))
    return FOREIGN_TOOL_TOKEN_RE.sub("", raw), found


@dataclass
class Plan:
    action: str
    tool: str | None = None
    args: dict = field(default_factory=dict)
    text: str = ""
    question: str = ""
    thought: str = ""
    calls: list[dict] = field(default_factory=list)   # M4-4: tool_batch [{tool, args}, ...]

    def as_dict(self) -> dict:
        if self.action == "tool":
            return {"action": "tool", "tool": self.tool, "args": self.args, "thought": self.thought}
        if self.action == "tool_batch":
            return {"action": "tool_batch", "calls": self.calls, "thought": self.thought}
        if self.action == "ask_user":
            return {"action": "ask_user", "question": self.question, "thought": self.thought}
        return {"action": "respond", "text": self.text, "thought": self.thought}


def build_system_prompt(tool_text: str, max_steps: int) -> str:
    return (
        "너는 '브로콜리'의 도우미 '콜리'다. 사용자의 요청을 해결하기 위해 도구를 쓰거나, 최종 답을 하거나, 되묻는다.\n"
        "[출력 형식 — 반드시 지킨다]\n"
        "- 설명·코드펜스 없이 JSON 객체 하나만 출력한다. JSON 앞뒤에 다른 글을 쓰지 않는다.\n"
        '  {"action":"respond","text":"사용자에게 보여 줄 한국어 답변"}\n'
        '  {"action":"tool","tool":"도구 이름","args":{...}}\n'
        '  {"action":"ask_user","question":"질문"}\n'
        "- 한 번에 한 행동만 한다.\n"
        "[규칙]\n"
        "- 읽기·검색 여러 개를 한 턴에 병렬: {\"action\":\"tool_batch\",\"calls\":[{\"tool\":\"web_search\",\"args\":{\"query\":\"...\"}},...]} (승인 불필요 도구만, 최대 6개)\n"
        "- 도구 결과를 지어내지 않는다. 반드시 앞에 주어진 [도구 결과] 에 근거해 다음 행동을 정한다.\n"
        "- 파일 쓰기·삭제·터미널 명령은 사람이 승인한다. 승인이 거부되면 같은 방법을 반복하지 말고 다른 방법을 찾거나 설명한다.\n"
        "- 정보가 부족해 꼭 사용자에게 물어야 할 때만 ask_user 를 쓴다.\n"
        f"- 이번 실행에서 쓸 수 있는 단계는 최대 {max_steps}개다. 목표를 이루면 respond 로 끝낸다.\n"
        "[도구 목록]\n"
        f"{tool_text}\n"
    )


def _balanced_object_end(raw: str, start: int) -> int | None:
    """`start` 의 '{' 부터 짝이 맞는 닫힌 '}' 위치를 찾는다(문자열 안의 괄호·이스케이프는 그대로 둔다)."""
    depth, in_str, escape = 0, False, False
    for index in range(start, len(raw)):
        ch = raw[index]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return index
    return None


def _strip_trailing_commas(text: str) -> str:
    """JSON 문자열 밖의 후행 쉼표(`,}` · `,]`)만 제거한다 — 따옴표 안 내용은 건드리지 않는다."""
    out: list[str] = []
    in_str, escape = False, False
    index, size = 0, len(text)
    while index < size:
        ch = text[index]
        if in_str:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            index += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            index += 1
            continue
        if ch == ",":
            look = index + 1
            while look < size and text[look] in " \t\r\n":
                look += 1
            if look < size and text[look] in "}]":
                index += 1
                continue
        out.append(ch)
        index += 1
    return "".join(out)


def extract_json(text: str) -> str:
    """코드펜스·앞뒤 설명을 걷어 내고 균형 잡힌 첫 JSON 객체 문자열을 찾는다.

    v0.6.0: 깨진 첫 후보가 설명 문장에 섞여 있어도 파싱되는 첫 dict 객체를 고른다.
    후행 쉼표는 문자열 밖에서만 제거한다.
    """
    raw = (text or "").strip()
    if not raw:
        raise PlannerError("JSON 객체를 찾지 못했습니다.", kind="empty")
    raw, foreign = strip_foreign_tool_tokens(raw)
    raw = raw.strip()
    if foreign:
        raise PlannerError("다른 모델 전용 도구 문법(DSML 등)이 섞여 있어 형식 오류입니다.", kind="dsml")
    if not raw:
        raise PlannerError("JSON 객체를 찾지 못했습니다.", kind="missing_json")
    first: str | None = None
    saw_open = False
    pos = 0
    while True:
        start = raw.find("{", pos)
        if start < 0:
            break
        saw_open = True
        end = _balanced_object_end(raw, start)
        if end is None:
            if first is None:
                raise PlannerError("JSON 객체가 닫히지 않았습니다.", kind="json_truncated")
            break
        cleaned = _strip_trailing_commas(raw[start:end + 1])
        if first is None:
            first = cleaned
        try:
            data = json.loads(cleaned)
        except ValueError:
            data = None
        if isinstance(data, dict):
            return cleaned
        pos = end + 1
    if first is not None:
        return first
    if saw_open:
        raise PlannerError("JSON 객체가 닫히지 않았습니다.", kind="json_truncated")
    raise PlannerError("JSON 객체를 찾지 못했습니다.", kind="missing_json")


def parse_json_object(text: str) -> dict:
    """텍스트에서 JSON 객체 하나를 꺼내 dict 로 돌려준다(실패 시 PlannerError)."""
    candidate = extract_json(text)
    try:
        data = json.loads(candidate)
    except ValueError as exc:
        raise PlannerError(f"JSON 형식이 올바르지 않습니다: {exc}", kind="json_invalid") from None
    if not isinstance(data, dict):
        raise PlannerError("JSON 객체여야 합니다.", kind="schema")
    return data


_PARTIAL_ACTION_RE = re.compile(r'"action"\s*:\s*"respond"')
_PARTIAL_TEXT_RE = re.compile(r'"text"\s*:\s*"')
_ESCAPE_MAP = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", '"': '"', "\\": "\\", "/": "/"}


def _new_partial_state() -> dict:
    return {"action_end": -1, "scan_from": 0, "text_start": -1, "text_scan": 0,
            "idx": 0, "out": [], "done": False, "buf_len": 0}


def _advance_partial(buffer: str, state: dict) -> tuple[bool, str]:
    """스트리밍 버퍼를 '마지막 인덱스부터 이어서' 파싱한다(v0.5.5 Step 2 — O(n²) 재스캔 제거).

    돌려주는 값: (respond 계획으로 확정됐는지, 이번 호출에서 새로 디코드한 text 조각).
    """
    for key, value in _new_partial_state().items():
        state.setdefault(key, value)
    if state["done"]:
        return True, ""
    fresh: list[str] = []
    if state["action_end"] < 0:
        start = max(0, min(state["scan_from"], len(buffer)))
        match = _PARTIAL_ACTION_RE.search(buffer, start)
        if not match:
            state["scan_from"] = max(0, len(buffer) - 24)  # 다음 조각에서 경계 걸친 매치만 다시 확인
            return False, ""
        state["action_end"] = match.end()
        state["text_scan"] = match.end()
    if state["text_start"] < 0:
        start = max(state["action_end"], min(state["text_scan"], len(buffer)))
        text_match = _PARTIAL_TEXT_RE.search(buffer, start)
        if not text_match:
            state["text_scan"] = max(state["action_end"], len(buffer) - 16)
            return True, ""
        state["text_start"] = text_match.end()
        state["idx"] = state["text_start"]
    index = state["idx"]
    size = len(buffer)
    while index < size:
        ch = buffer[index]
        if ch == '"':
            state["done"] = True
            index += 1
            break
        if ch != "\\":
            fresh.append(ch)
            index += 1
            continue
        if index + 1 >= size:
            break  # 이스케이프가 버퍼 끝에서 잘림 — 다음 조각을 기다린다
        nxt = buffer[index + 1]
        if nxt == "u":
            if index + 6 > size:
                break
            try:
                code = int(buffer[index + 2:index + 6], 16)
            except ValueError:
                break
            if 0xD800 <= code <= 0xDBFF:  # 서로게이트 쌍의 앞쪽
                if index + 12 <= size and buffer[index + 6:index + 8] == "\\u":
                    try:
                        low = int(buffer[index + 8:index + 12], 16)
                    except ValueError:
                        break
                    if 0xDC00 <= low <= 0xDFFF:
                        fresh.append(chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)))
                        index += 12
                        continue
                index += 6  # 짝이 없으면 버린다
                continue
            if 0xDC00 <= code <= 0xDFFF:
                index += 6
                continue
            fresh.append(chr(code))
            index += 6
            continue
        if nxt not in _ESCAPE_MAP:
            break  # 알 수 없는 이스케이프 → 지금까지 것만
        fresh.append(_ESCAPE_MAP[nxt])
        index += 2
    state["idx"] = index
    if fresh:
        state["out"].extend(fresh)
    return True, "".join(fresh)


def partial_respond_delta(buffer: str, state: dict) -> tuple[bool, str]:
    """런너 스트리밍용 증분 파서 — (respond 확정, 이번 조각에서 새로 나온 text)."""
    if not buffer:
        return False, ""
    if state.get("buf_len", 0) > len(buffer):  # 버퍼가 새로 시작됨
        state.clear()
    started, delta = _advance_partial(buffer, state)
    state["buf_len"] = len(buffer)
    return started, delta


def partial_respond_text(buffer: str, state: dict | None = None) -> str | None:
    """스트리밍 중인 JSON 버퍼에서 respond 계획의 text 를 부분 해석한다(M3-3).

    - 아직 respond 계획이라고 확정되지 않았으면 None (토큰을 흘리지 않는다).
    - respond 가 확정됐지만 text 문자열이 아직 시작되지 않았으면 "".
    - text 문자열을 읽을 수 있는 만큼 디코드해 돌려준다(닫는 따옴표 전이면 지금까지).
      이스케이프(\\n \\t \\" \\\\ \\/ \\uXXXX — 서로게이트 쌍 포함)는 완성된 것만 해석하고
      버퍼 끝에서 잘린 이스케이프는 다음 조각을 기다린다(무시).
    - state 를 주면 이전 호출에서 파싱한 위치부터 이어서 처리한다(같은 버퍼를 처음부터 다시 읽지 않는다).
    """
    if not buffer:
        return None
    st = state if state is not None else {}
    if state is None:
        started, _delta = _advance_partial(buffer, st)
        return "".join(st["out"]) if started else None
    started, _delta = partial_respond_delta(buffer, st)
    return "".join(st["out"]) if started else None


def parse_plan(text: str) -> Plan:
    """플래너 출력 → Plan. 계약을 어기면 PlannerError(사람이 읽을 수 있는 한국어 설명)."""
    candidate = extract_json(text)
    try:
        data = json.loads(candidate)
    except ValueError as exc:
        raise PlannerError(f"JSON 형식이 올바르지 않습니다: {exc}", kind="json_invalid") from None
    if not isinstance(data, dict):
        raise PlannerError("JSON 객체여야 합니다.", kind="schema")
    action = data.get("action")
    if action not in ACTIONS:
        raise PlannerError("action 은 tool / tool_batch / respond / ask_user 중 하나여야 합니다.", kind="action")
    thought = str(data.get("thought") or "").strip()[:300]
    if action == "respond":
        content = data.get("text")
        if not isinstance(content, str) or not content.strip():
            raise PlannerError("respond 에는 text(비어 있지 않은 문자열)가 필요합니다.", kind="schema")
        return Plan(action="respond", text=content.strip(), thought=thought)
    if action == "ask_user":
        question = data.get("question")
        if not isinstance(question, str) or not question.strip():
            raise PlannerError("ask_user 에는 question 이 필요합니다.", kind="schema")
        return Plan(action="ask_user", question=question.strip()[:500], thought=thought)
    if action == "tool_batch":
        raw_calls = data.get("calls")
        if not isinstance(raw_calls, list) or not raw_calls:
            raise PlannerError("tool_batch 에는 calls 배열(도구 호출 1~6개)이 필요합니다.", kind="schema")
        if len(raw_calls) > MAX_BATCH_CALLS:
            raise PlannerError(f"tool_batch 는 한 번에 최대 {MAX_BATCH_CALLS}개까지만 호출할 수 있습니다.", kind="schema")
        normalized: list[dict] = []
        for item in raw_calls:
            if not isinstance(item, dict):
                raise PlannerError("tool_batch 의 calls 항목은 {\"tool\":…,\"args\":{…}} 객체여야 합니다.", kind="schema")
            tname = item.get("tool")
            if not isinstance(tname, str) or not tname.strip():
                raise PlannerError("tool_batch 의 각 호출에는 tool 이름이 필요합니다.", kind="schema")
            targs = item.get("args")
            if targs is None:
                targs = {}
            if not isinstance(targs, dict):
                raise PlannerError("tool_batch 의 각 호출 args 는 JSON 객체여야 합니다.", kind="schema")
            normalized.append({"tool": tname.strip(), "args": targs})
        return Plan(action="tool_batch", calls=normalized, thought=thought)
    tool = data.get("tool")
    if not isinstance(tool, str) or not tool.strip():
        raise PlannerError("tool 에는 도구 이름이 필요합니다.", kind="schema")
    args = data.get("args")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise PlannerError("args 는 JSON 객체여야 합니다.", kind="schema")
    return Plan(action="tool", tool=tool.strip(), args=args, thought=thought)


__all__ = ["Plan", "PlannerError", "ACTIONS", "build_system_prompt", "extract_json", "parse_json_object",
           "parse_plan", "partial_respond_text", "partial_respond_delta",
           "FOREIGN_TOOL_TOKEN_RE", "strip_foreign_tool_tokens"]
