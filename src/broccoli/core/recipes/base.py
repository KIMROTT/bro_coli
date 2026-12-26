"""단골 앱 레시피의 공통 계약(v0.9.0 Phase 3).

- 레시피 동작 하나 = (recipe, action) 키, 안전 등급(read / ui_write / irreversible), 실행 함수.
- 실행 함수는 RecipeContext 를 받아 RecipeResult 를 돌려준다.
- 웹 이동은 ① 브로콜리 전용 브라우저(CDP, 떠 있을 때) → ② 사용자 브라우저 주소창(Ctrl+L, 앞에 있을 때) 순서.
  모든 URL 은 기존 web_policy 검사를 통과해야 한다. 키 입력은 H-1 가드(터미널·실행 창·Win 조합 금지)를 거친다.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

SAFETY_READ = "read"
SAFETY_UI_WRITE = "ui_write"
SAFETY_IRREVERSIBLE = "irreversible"
SAFETY_ORDER = {SAFETY_READ: 0, SAFETY_UI_WRITE: 1, SAFETY_IRREVERSIBLE: 2}


@dataclass
class RecipeCall:
    recipe: str
    action: str
    args: dict = field(default_factory=dict)
    text: str = ""

    def key(self) -> str:
        return f"{self.recipe}.{self.action}"


@dataclass
class RecipeContext:
    settings: Any = None
    foreground: str = "other"
    session_id: str = ""
    run_id: str = ""
    confirmed: bool = False
    now: float | None = None
    allow_browser_launch: bool = False


@dataclass
class RecipeResult:
    ok: bool
    message: str
    recipe: str = ""
    action: str = ""
    evidence: dict = field(default_factory=dict)
    needs_confirm: bool = False
    via: str = ""
    tainted: bool = True

    def as_dict(self) -> dict:
        return {"ok": self.ok, "message": self.message, "recipe": self.recipe, "action": self.action,
                "evidence": self.evidence, "needs_confirm": self.needs_confirm, "via": self.via,
                "tainted": self.tainted}


_ACTIONS: dict[str, dict] = {}


def action(recipe: str, name: str, *, safety: str = SAFETY_UI_WRITE, label: str = "",
           examples: tuple = ()):
    """레시피 동작 등록 데코레이터."""
    def deco(fn: Callable[[RecipeContext, dict], RecipeResult]):
        _ACTIONS[f"{recipe}.{name}"] = {
            "recipe": recipe, "action": name, "safety": safety, "label": label or name,
            "examples": list(examples or ()), "fn": fn,
        }
        return fn
    return deco


def registered() -> dict[str, dict]:
    return dict(_ACTIONS)


def action_meta(recipe: str, name: str) -> dict | None:
    return _ACTIONS.get(f"{recipe}.{name}")


def safety_of(recipe: str, name: str) -> str:
    meta = action_meta(recipe, name)
    return str(meta.get("safety") or SAFETY_UI_WRITE) if meta else SAFETY_UI_WRITE


def catalog() -> list[dict]:
    out = []
    for key in sorted(_ACTIONS):
        m = _ACTIONS[key]
        out.append({"recipe": m["recipe"], "action": m["action"], "safety": m["safety"],
                    "label": m["label"], "examples": list(m["examples"])})
    return out


def execute(call: RecipeCall, ctx: RecipeContext) -> RecipeResult:
    """레시피 동작 실행. 되돌릴 수 없는 동작은 확인(confirmed) 없이 실행하지 않는다."""
    meta = action_meta(call.recipe, call.action)
    if meta is None:
        return RecipeResult(False, "그런 앱 동작은 아직 없어요.", recipe=call.recipe, action=call.action)
    safety = str(meta.get("safety") or SAFETY_UI_WRITE)
    if safety == SAFETY_IRREVERSIBLE and not ctx.confirmed:
        return RecipeResult(False, "되돌릴 수 없는 동작이라 확인이 필요해요.", recipe=call.recipe,
                            action=call.action, needs_confirm=True)
    try:
        res = meta["fn"](ctx, dict(call.args or {}))
    except Exception as exc:  # noqa: BLE001 — 레시피 실패가 전체를 멈추지 않게
        return RecipeResult(False, f"실행하지 못했어요: {exc}", recipe=call.recipe, action=call.action)
    if not isinstance(res, RecipeResult):
        return RecipeResult(False, "레시피 결과 형식이 올바르지 않아요.", recipe=call.recipe, action=call.action)
    res.recipe, res.action = call.recipe, call.action
    return res


# ── 공통 도우미 ────────────────────────────────────────────────────────────
def fmt_clock(seconds: int) -> str:
    s = max(0, int(seconds))
    if s >= 3600:
        return f"{s // 3600}시간 {(s % 3600) // 60}분 {s % 60}초"
    if s >= 60:
        return f"{s // 60}분 {s % 60}초" if s % 60 else f"{s // 60}분"
    return f"{s}초"


def parse_clock_seconds(text: str) -> int | None:
    """'7분 26초', '7분26초', '446초', '7:26' → 초. 없으면 None."""
    raw = str(text or "")
    m = re.search(r"(\d{1,2})\s*:\s*(\d{2})(?!\d)", raw)
    if m and not re.search(r"\d{1,2}\s*분", raw):
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.search(r"(?:(\d{1,3})\s*분)?\s*(\d{1,3})\s*초", raw)
    if m and (m.group(1) or m.group(2)):
        return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)
    m = re.search(r"(\d{1,3})\s*분", raw)
    if m:
        return int(m.group(1)) * 60
    return None


def valid_web_url(url: str) -> str:
    """빈 문자열이면 허용, 아니면 거부 사유(web_policy 재사용)."""
    try:
        from .. import web_policy
        return str(web_policy.browser_url_error(str(url or ""), ()) or "")
    except Exception:  # noqa: BLE001
        return "주소를 확인하지 못했어요."


def browser_manager(settings):
    try:
        from .. import browser as browser_core
        return browser_core.manager_for(settings) if settings is not None else None
    except Exception:  # noqa: BLE001
        return None


def is_browser_foreground(ctx: RecipeContext) -> bool:
    return str(ctx.foreground or "") == "browser"


def navigate_web(url: str, ctx: RecipeContext, *, prefer_user: bool = False) -> dict:
    """웹 주소 이동. ① 전용 브라우저(CDP) → ② 사용자 브라우저 주소창(Ctrl+L)."""
    problem = valid_web_url(url)
    if problem:
        return {"ok": False, "error": problem, "via": ""}
    m = browser_manager(ctx.settings)
    if m is not None and m.running and not prefer_user:
        try:
            from .. import web_policy
            blocked = tuple(getattr(ctx, "blocked_domains", ()) or ())
            m.set_guard(lambda u: "" if not web_policy.browser_url_error(u, blocked) else "blocked")
            m.navigate(url)
            snap = m.snapshot(max_chars=240, include_elements=False)
            return {"ok": True, "via": "dedicated", "url": str(snap.get("url") or url),
                    "title": str(snap.get("title") or "")}
        except Exception as exc:  # noqa: BLE001
            if prefer_user or not is_browser_foreground(ctx):
                return {"ok": False, "error": str(exc)[:160], "via": "dedicated"}
            # 전용 브라우저 실패 + 사용자 브라우저가 앞에 있으면 주소창 경로로 폴백
    if not is_browser_foreground(ctx):
        return {"ok": False, "via": "",
                "error": "브라우저 창이 앞에 있을 때만 주소를 바꿀 수 있어요. 브라우저를 앞에 두고 다시 말씀해 주세요."}
    try:
        from .. import drive
        ex = drive.LocalExecutor()
        ex.execute({"kind": "address_input", "args": {"text": url}})
        return {"ok": True, "via": "user_browser", "url": url, "title": ""}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:160], "via": "user_browser"}


def send_keys_guarded(tokens: list[str], ctx: RecipeContext, *, need_browser: bool = True) -> dict:
    """H-1 가드를 거쳐 키 조합을 보낸다. Win 조합·터미널 앞 창·(필요 시)비브라우저는 거부."""
    try:
        from .. import drive, keynames, win_input
        combo = keynames.parse_combo("+".join(str(t) for t in tokens))
        if not combo or "win" in combo:
            return {"ok": False, "error": "이 단축키는 화면 조작으로 누를 수 없어요."}
        info = drive.foreground_info_fn()
        who = drive.forbidden_input_foreground(info)
        if who:
            return {"ok": False, "error": f"앞 창이 {who} 이라 키를 보내지 않았어요."}
        if need_browser and not is_browser_foreground(ctx):
            return {"ok": False, "error": "브라우저가 앞에 있을 때만 이 단축키를 쓸 수 있어요."}
        win_input.send_keys(combo)
        return {"ok": True, "via": "keys"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:160]}


def current_browser_url(ctx: RecipeContext, *, allow_focus_probe: bool = True) -> str:
    """앞에 있는 브라우저의 지금 주소. UIA 주소창 값 → 없으면 Ctrl+L 로 주소창을 열어 읽고 Esc."""
    try:
        from .. import uia_host
        host = uia_host.shared() if uia_host.IS_WINDOWS else None
    except Exception:  # noqa: BLE001
        host = None
    if host is not None:
        try:
            snap = host.snapshot(timeout=1.5, fresh=True)
            els = snap.get("elements") if snap.get("ok") else []
        except Exception:  # noqa: BLE001
            els = []
        url = _pick_http_value(els)
        if url:
            return url
    if not allow_focus_probe or not is_browser_foreground(ctx) or host is None:
        return ""
    # 주소창이 비어 있으면 Ctrl+L 로 열어(글자 선택 상태) 주소를 읽고 Esc 로 닫는다.
    if not send_keys_guarded(["ctrl", "l"], ctx, need_browser=True).get("ok"):
        return ""
    time.sleep(0.25)
    url = ""
    try:
        snap = host.snapshot(timeout=1.5, fresh=True)
        els = snap.get("elements") if snap.get("ok") else []
        url = _pick_http_value(els)
    except Exception:  # noqa: BLE001
        url = ""
    try:
        send_keys_guarded(["escape"], ctx, need_browser=True)
    except Exception:  # noqa: BLE001
        pass
    return url


def _pick_http_value(elements) -> str:
    for el in elements if isinstance(elements, list) else []:
        if not isinstance(el, dict) or el.get("password"):
            continue
        val = str(el.get("value") or "").strip()
        if val.startswith(("http://", "https://")) and " " not in val:
            return val
    return ""


def js_json(manager, body: str) -> dict:
    """고정 스크립트(우리 코드)만 실행한다. 결과는 JSON 문자열로 돌려받는다."""
    expr = "(function(){try{" + body + "}catch(e){return JSON.stringify({ok:false,error:String(e&&e.message||e)})}})()"
    raw = manager.evaluate(expr)
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(str(raw or "{}"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "bad_result"}
    return data if isinstance(data, dict) else {"ok": False, "error": "bad_result"}


__all__ = [
    "RecipeCall", "RecipeContext", "RecipeResult", "action", "registered", "action_meta", "safety_of",
    "catalog", "execute", "fmt_clock", "parse_clock_seconds", "valid_web_url", "browser_manager",
    "is_browser_foreground", "navigate_web", "send_keys_guarded", "current_browser_url", "js_json",
    "SAFETY_READ", "SAFETY_UI_WRITE", "SAFETY_IRREVERSIBLE", "SAFETY_ORDER",
]
