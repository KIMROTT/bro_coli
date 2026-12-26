"""화면 조작 라우팅 사다리(v0.9.0 Phase 2).

우선순위(높을수록 먼저):
  1) 전용 브라우저 DOM/CDP (BrowserManager)  — 웹 작업에서만
  2) 사용자 브라우저 단축키·주소 + UIA(상주 호스트 동작 패턴)
  3) 스크린샷 + 1000 정규화 좌표 클릭 (앞의 방법이 모두 안 될 때만)
레시피(유튜브·Gmail 등)는 이 사다리를 대신해 고정 경로로 실행된다(app_recipe / 음성 즉시 명령).

이 모듈은 "지금 어떤 전략이 가능한지"를 판단하고, 상주 UIA 호스트를 통해 요소 찾기·동작을 제공한다.
실제 마우스 클릭·스크린샷은 core.drive.DriveController 가 맡는다.
"""

from __future__ import annotations

import sys

IS_WINDOWS = sys.platform == "win32"
# 클릭 대상이 될 수 없는 컨테이너 계열(control_type 끝말, 소문자)
CONTAINER_TYPES = (
    "pane", "window", "document", "titlebar", "menubar", "toolbar", "statusbar", "group",
    "header", "headeritem", "application", "scrollbar", "separator", "custom",
)
DOM_STRATEGIES = ("dom", "recipe", "shortcut", "uia", "coords")
DESKTOP_STRATEGIES = ("recipe", "uia", "shortcut", "coords")


def strategy_for(*, web: bool = True, dom_ready: bool = False, recipe_ready: bool = False,
                 uia_ready: bool = True) -> list[str]:
    """가능한 전략을 우선순위대로 돌려준다. 좌표(coords)는 항상 마지막 폴백이다."""
    order = DOM_STRATEGIES if web else DESKTOP_STRATEGIES
    out = []
    for s in order:
        if s == "dom" and not dom_ready:
            continue
        if s == "recipe" and not recipe_ready:
            continue
        if s == "uia" and not uia_ready:
            continue
        out.append(s)
    if "coords" not in out:
        out.append("coords")
    return out


def _is_container(el: dict) -> bool:
    ct = str(el.get("control_type") or "").strip().lower()
    # 상주 UIA 호스트가 골라 보낸 작은 이름 있는 Pane 은 구형 Win32/WinForms 버튼이다(컨테이너 아님).
    if ct.endswith("pane") and str(el.get("_via") or "") == "uia_host":
        return False
    return any(ct.endswith(t) for t in CONTAINER_TYPES)


def _geometry_ok(el: dict) -> bool:
    try:
        return int(el.get("w") or 0) >= 2 and int(el.get("h") or 0) >= 2
    except (TypeError, ValueError):
        return False


def match_elements(text: str, elements: list[dict], *, exact: bool = False) -> list[dict]:
    """UIA 요소 목록에서 글자가 맞는 것만 고른다(컨테이너 제외, 작은 면적 우선 정렬)."""
    from .drive import fuzzy_text_match, normalize_match_text

    want = str(text or "").strip()
    if not want:
        return []
    hits: list[dict] = []
    for el in elements if isinstance(elements, list) else []:
        if not isinstance(el, dict) or _is_container(el) or not _geometry_ok(el):
            continue
        name = str(el.get("name") or "").strip()
        value = "" if el.get("password") else str(el.get("value") or "").strip()
        if not name and not value:
            continue
        if exact:
            ok = normalize_match_text(name) == normalize_match_text(want) or (
                bool(value) and normalize_match_text(value) == normalize_match_text(want))
        else:
            ok = (bool(name) and fuzzy_text_match(want, name)) or (bool(value) and fuzzy_text_match(want, value))
        if ok:
            hits.append(el)
    hits.sort(key=lambda e: abs(int(e.get("w") or 0)) * abs(int(e.get("h") or 0)))
    return hits


def pick_action(el: dict) -> str:
    """이 요소를 누르는 대신 쓸 수 있는 UIA 동작 패턴을 고른다(없으면 빈 문자열 → 좌표 클릭)."""
    pats = [str(p) for p in (el.get("patterns") or []) if str(p)]
    for action in ("invoke", "toggle", "select", "expand"):
        if action in pats:
            return action
    return ""


def uia_find(text: str, *, exact: bool = False, timeout: float = 1.5) -> dict:
    """상주 UIA 호스트에서 글자로 요소를 찾는다. {"found", "matched", "patterns", "x", "y", "via", "token", "index"}."""
    if not IS_WINDOWS:
        return {"found": False, "query": str(text or ""), "count": 0, "candidates": []}
    try:
        from . import uia_host
        snap = uia_host.shared().snapshot(timeout=timeout)
    except Exception:  # noqa: BLE001
        snap = {"ok": False, "elements": []}
    if not snap.get("ok"):
        return {"found": False, "query": str(text or ""), "count": 0, "candidates": [], "via": "uia_host", "error": "unavailable"}
    hits = match_elements(text, snap.get("elements") or [], exact=exact)
    if not hits:
        return {"found": False, "query": str(text or ""), "count": 0, "candidates": [], "via": "uia_host"}
    top = hits[0]
    x = int(top.get("x") or 0) + int(top.get("w") or 0) // 2
    y = int(top.get("y") or 0) + int(top.get("h") or 0) // 2
    return {
        "found": True, "query": str(text or ""), "count": len(hits),
        "matched": str(top.get("name") or top.get("value") or ""),
        "control_type": str(top.get("control_type") or ""), "patterns": list(top.get("patterns") or []),
        "action": pick_action(top), "x": x, "y": y, "via": "uia_host",
        "token": str(top.get("_token") or ""), "index": int(top.get("_index") or 0),
        "candidates": [{"name": str(e.get("name") or ""), "control_type": str(e.get("control_type") or "")}
                       for e in hits[:5]],
    }


def uia_act(result: dict, *, action: str = "", value: str | None = None) -> dict:
    """uia_find 결과의 요소에 동작을 보낸다(패턴이 없으면 ok=False → 호출부가 좌표 클릭으로 폴백)."""
    if not result or not result.get("found"):
        return {"ok": False, "error": "not_found"}
    act = str(action or result.get("action") or "")
    if not act:
        return {"ok": False, "error": "no_pattern"}
    if act == "set_value" and not value:
        return {"ok": False, "error": "value_required"}
    try:
        from . import uia_host
        res = uia_host.shared().invoke(str(result.get("token") or ""), int(result.get("index") or 0),
                                       action=act, value=str(value or ""), timeout=2.0)
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "failed"}
    return res if isinstance(res, dict) else {"ok": False}


def dom_ready(settings) -> bool:
    """브로콜리 전용 브라우저가 떠 있고 CDP 연결이 살아 있는지."""
    try:
        from . import browser as browser_core
        m = browser_core.manager_for(settings)
        return bool(m is not None and m.running)
    except Exception:  # noqa: BLE001
        return False


__all__ = ["strategy_for", "match_elements", "pick_action", "uia_find", "uia_act", "dom_ready",
           "DOM_STRATEGIES", "DESKTOP_STRATEGIES", "CONTAINER_TYPES"]
