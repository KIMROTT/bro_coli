"""v0.7.1: 턴 사이 맥락 이어받기 · 같은 대화에서 이미 확인한 스킬/도구 그룹 캐시.

- 직전 턴(바로 앞 실행)에서 확인한 도구 결과·답변·승인 상태를 짧게 정리해 다음 턴 프롬프트에 넣는다.
  ("네", "ㅇㅇ" 같은 짧은 긍정 응답이면 직전 작업을 대상으로 이어서 진행하라고 명시한다.)
- 같은 대화(세션)에서 이미 불러온 도구 그룹·검색/열람한 스킬을 모아 한 줄 캐시로 보여 주고,
  같은 그룹을 다시 tool_load 하거나 같은 질문으로 skill_search 하지 않도록 가드에 쓴다.
"""

from __future__ import annotations

import json
import re

AFFIRMATIVE_RE = re.compile(
    r"^(?:네+|넵+|넹|예+|응+|엉|어+|ㅇ+ㅋ*|ㅇ+|오케이|오키|ok(?:ay)?|yes|y|좋아(?:요)?|좋습니다|그래(?:요)?|"
    r"맞아(?:요)?|맞습니다|그렇게(?:요)?|그렇게\s*해(?:요|줘)?|해(?:요|줘)?|해주세요|해\s*줘|진행(?:해(?:요|줘)?)?|"
    r"계속(?:해(?:요|줘)?)?|부탁(?:해(?:요)?)|고고|ㄱㄱ|콜|당연(?:하지|히)?)[\s.!~ㅋㅎ]*$",
    re.IGNORECASE,
)
_SKILL_PATH_RE = re.compile(r"(?:^|[\\/])skills[\\/]([a-z0-9][a-z0-9_-]{0,63})\.md$", re.IGNORECASE)
_FACT_SKIP_TOOLS = {"ask_user", "tool_load", "skill_search"}
_SKIP_OBS_PREFIXES = ("도구 실행 실패", "실행할 수 없습니다", "알 수 없는 도구", "이번 실행에서 이미 확인")
_DECISION_WORD = {"approved": "승인됨", "rejected": "거절됨", "expired": "만료됨", "pending": "대기 중"}


def short_affirmative(text: str) -> bool:
    """'네', 'ㅇㅇ', '좋아', '해줘' 처럼 짧은 긍정·진행 응답인지 판단한다."""
    s = " ".join(str(text or "").split()).strip()
    if not s or len(s) > 20:
        return False
    return bool(AFFIRMATIVE_RE.match(s))


def _safe_json(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            val = json.loads(raw)
            return val if isinstance(val, dict) else {}
        except ValueError:
            return {}
    return {}


def _clip(text: str, limit: int) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[: max(0, limit - 1)] + "…"


def _skill_slug_from_path(raw) -> str:
    s = str(raw or "").strip().replace("\\", "/")
    m = _SKILL_PATH_RE.search(s)
    return m.group(1).lower() if m else ""


def session_caches(conn, session_id: str, exclude_run_id: str = "") -> dict:
    """같은 대화에서 이미 불러온 도구 그룹·검색/열람한 스킬을 모은다(최근 호출 기준)."""
    out: dict = {"groups": [], "skills": [], "queries": [], "skill_lines": {}}
    if conn is None or not session_id:
        return out
    try:
        from ..tools.base import tool_group_of
    except Exception:  # noqa: BLE001
        return out
    try:
        rows = conn.execute(
            "SELECT t.tool, t.args_json, t.output_json FROM tool_calls t JOIN runs r ON r.id = t.run_id "
            "WHERE r.session_id = ? AND t.status = 'succeeded' AND t.run_id <> ? "
            "ORDER BY t.rowid DESC LIMIT 400",
            (session_id, str(exclude_run_id or "")),
        ).fetchall()
    except Exception:  # noqa: BLE001
        return out
    groups: list[str] = []
    skills: list[str] = []
    queries: list[str] = []
    skill_lines: dict[str, str] = {}

    def add(lst: list[str], val: str) -> None:
        if val and val not in lst:
            lst.append(val)

    for row in rows:
        tool = str(row["tool"] or "")
        args = _safe_json(row["args_json"])
        output = _safe_json(row["output_json"])
        if tool == "tool_load":
            for gid in (output.get("loaded_groups") or output.get("groups") or []):
                add(groups, str(gid or "").strip().lower())
            raw_g = str(args.get("group") or "").strip().lower()
            if raw_g:
                try:
                    from ..tools.base import resolve_tool_group
                    add(groups, resolve_tool_group(raw_g) or raw_g)
                except Exception:  # noqa: BLE001
                    add(groups, raw_g)
            continue
        if tool == "skill_search":
            q = " ".join(str(args.get("query") or "").split()).casefold()
            add(queries, q)
            for slug in (output.get("slugs") or []):
                add(skills, str(slug or "").strip().lower())
            continue
        if tool == "fs_read":
            slug = _skill_slug_from_path(args.get("path"))
            if slug:
                text = str(output.get("text") or "")
                first = next((ln.strip(" #") for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("---")), "")
                if first:
                    skill_lines.setdefault(slug, _clip(first, 80))
                add(skills, slug)
            gid = tool_group_of(tool)        # 스킬 본문을 읽지 않은 fs_read 도 '파일(fs)' 그룹을 불러온 것으로 본다
            if gid:
                add(groups, gid)
            continue
        gid = tool_group_of(tool)
        if gid:
            add(groups, gid)
    out["groups"] = [g for g in groups if g]
    out["skills"] = [s for s in skills if s]
    out["queries"] = [q for q in queries if q]
    out["skill_lines"] = skill_lines
    return out


def _skill_descriptions(conn, slugs: list[str]) -> dict[str, str]:
    if conn is None or not slugs:
        return {}
    marks = ",".join("?" for _ in slugs)
    try:
        rows = conn.execute(f"SELECT slug, name, description FROM skills WHERE slug IN ({marks})", slugs).fetchall()
    except Exception:  # noqa: BLE001
        return {}
    return {str(r["slug"]).lower(): f"{r['name']} — {_clip(r['description'], 90)}" for r in rows}


def session_cache_note(conn, caches: dict) -> str:
    """프롬프트에 넣는 '이미 확인한 것' 요약 — 다시 skill_search/tool_load 하지 않게 한다."""
    groups = list(caches.get("groups") or [])
    skills = list(caches.get("skills") or [])
    if not groups and not skills:
        return ""
    lines = ["## 이 대화에서 이미 확인한 것 (다시 찾지 말 것)"]
    if groups:
        lines.append(f"- 이미 불러온 도구 그룹: {', '.join(groups)}. 이 그룹들은 프롬프트의 '불러온 도구 목록'에 이미 들어 있으니 "
                     "tool_load로 다시 부르지 말고 바로 도구를 호출한다.")
    if skills:
        descs = _skill_descriptions(conn, skills)
        shown = []
        for slug in skills[:8]:
            desc = descs.get(slug) or str((caches.get("skill_lines") or {}).get(slug) or "")
            shown.append(f"{slug}({desc})" if desc else slug)
        lines.append("- 이미 찾은 스킬: " + " · ".join(shown) +
                     ". 같은 skill_search를 반복하지 말고, 절차는 이 스킬 기준으로 이어서 진행한다.")
        lines.append("- 스킬 본문(skills/<슬러그>.md)은 한 실행에서 두 번 이상 읽지 않는다. 앞서 확인한 절차가 기억나지 않으면 "
                     "직전에 확인한 내용을 바탕으로 진행하고, 꼭 필요할 때만 한 번 다시 읽는다.")
    return "\n".join(lines)


def _previous_attachments(conn, prev_run_id: str, *, limit: int = 3, chars: int = 600) -> list[str]:
    """직전 턴 사용자 메시지에 붙어 있던 첨부와 글자 추출(OCR·문서 본문)을 짧게 정리한다."""
    try:
        rows = conn.execute(
            "SELECT a.kind, a.filename, a.chars, a.truncated, a.text_content FROM attachments a "
            "JOIN messages m ON m.id = a.message_id WHERE m.run_id = ? AND m.role = 'user' "
            "ORDER BY m.created_at ASC, a.created_at ASC, a.rowid ASC LIMIT ?",
            (str(prev_run_id), int(limit)),
        ).fetchall()
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for row in rows:
        kind = str(row["kind"] or "")
        name = str(row["filename"] or ("이미지" if kind == "image" else "파일"))
        label = "이미지" if kind == "image" else "파일"
        text = " ".join(str(row["text_content"] or "").split())
        if kind == "image" and text:
            suffix = "…" if len(text) > chars or row["truncated"] else ""
            out.append(f"{label} {name} — 글자 추출: {text[:chars]}{suffix}")
        else:
            out.append(f"{label} {name} — 첨부 파일은 대화 기록에 그대로 들어 있음")
    return out


def previous_turn_note(conn, session_id: str, current_run_id: str, *, current_goal: str = "",
                       max_steps: int = 5, obs_chars: int = 220, total_chars: int = 4200) -> str:
    """바로 전 실행(직전 턴)의 요청·답변·첨부·확인한 도구 결과·승인 상태를 짧게 정리한다."""
    if conn is None or not session_id:
        return ""
    try:
        prev = conn.execute(
            "SELECT * FROM runs WHERE session_id = ? AND id <> ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (session_id, str(current_run_id or "")),
        ).fetchone()
    except Exception:  # noqa: BLE001
        return ""
    if prev is None:
        return ""
    prev_id = str(prev["id"])
    goal = str(prev["goal"] or "").strip()
    lines: list[str] = []
    if goal:
        lines.append(f"- 직전 요청: {_clip(goal, 160)}")
    try:
        msg = conn.execute(
            "SELECT content FROM messages WHERE run_id = ? AND role = 'assistant' ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (prev_id,),
        ).fetchone()
    except Exception:  # noqa: BLE001
        msg = None
    if msg is not None and str(msg["content"] or "").strip():
        lines.append("- 직전 답변: " + _clip(msg["content"], 480))
    attachments = _previous_attachments(conn, prev_id)
    if attachments:
        lines.append("- 직전 첨부와 글자 추출(다음 턴에서도 이 내용을 그대로 근거로 쓴다):")
        lines.extend("  - " + item for item in attachments)
    # 직전 실행에서 확인한 도구 결과 (스킬 검색·도구 불러오기·질문은 뺀다)
    facts: list[str] = []
    try:
        steps = conn.execute(
            "SELECT step_no, plan_json, observation FROM run_steps WHERE run_id = ? AND observation IS NOT NULL "
            "ORDER BY step_no ASC", (prev_id,),
        ).fetchall()
    except Exception:  # noqa: BLE001
        steps = []
    for row in steps:
        try:
            plan = json.loads(row["plan_json"] or "{}")
        except ValueError:
            continue
        action = str(plan.get("action") or "")
        if action != "tool":
            continue
        tool = str(plan.get("tool") or "")
        if tool in _FACT_SKIP_TOOLS or tool.startswith("drive_"):
            continue  # v0.9.3: 화면 캡처·조작 기록은 다음 턴 프롬프트에 쌓지 않는다
        obs = str(row["observation"] or "").strip()
        if not obs or obs.startswith(_SKIP_OBS_PREFIXES):
            continue
        args = plan.get("args") if isinstance(plan.get("args"), dict) else {}
        brief = ""
        for key in ("path", "query", "url", "output", "folder", "command", "name"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                brief = _clip(val.strip(), 60)
                break
        facts.append(f"  - {tool}({brief}): {_clip(obs, obs_chars)}")
    if facts:
        lines.append("- 직전에 확인한 내용:")
        lines.extend(facts[-max_steps:])
    # 승인 상태
    try:
        arows = conn.execute(
            "SELECT t.tool, a.decision FROM approvals a JOIN tool_calls t ON t.id = a.tool_call_id "
            "WHERE t.run_id = ? ORDER BY a.created_at ASC", (prev_id,),
        ).fetchall()
    except Exception:  # noqa: BLE001
        arows = []
    if arows:
        seen: list[str] = []
        for r in arows:
            label = f"{r['tool']} {_DECISION_WORD.get(str(r['decision']), str(r['decision']))}"
            if label not in seen:
                seen.append(label)
        lines.append("- 직전 승인 상태: " + " · ".join(seen[:6]))
    if not lines:
        return ""
    head = ["## 직전 턴 이어받기 (같은 대화의 바로 전 실행)"]
    head.extend(lines)
    if short_affirmative(current_goal):
        head.append(f'- 지금 사용자 메시지("{_clip(current_goal, 20)}")는 직전 작업에 대한 짧은 긍정 응답입니다. '
                    "직전 요청과 위에서 확인한 내용을 그대로 이어받아 하던 작업을 계속 진행하세요. "
                    "같은 스킬 검색·도구 불러오기·파일 다시 읽기를 반복하지 않는다.")
    else:
        head.append(f'- 지금 사용자 메시지("{_clip(current_goal, 50)}")는 직전 작업의 후속 요청입니다. '
                    "위 직전 요청·직전 답변·직전 첨부의 글자 추출 내용을 이미 가진 정보로 그대로 이어받아 바로 실행하세요. "
                    "직전 답변에서 파일을 아직 만들지 않았거나 저장 위치를 물었다면 지금이 만들 차례이므로, "
                    "같은 내용을 다시 묻거나 skill_search·fs_list·fs_read로 영수증·자료를 다시 찾지 말고 "
                    "직전 첨부의 추출 내용과 직전 답변을 근거로 도구를 호출해 끝낸다.")
    return "\n".join(head)[: int(total_chars)]


__all__ = ["AFFIRMATIVE_RE", "short_affirmative", "session_caches", "session_cache_note", "previous_turn_note"]
