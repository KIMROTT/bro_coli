"""단골 앱 레시피 도구(v0.9.0 Phase 3b) — AI 모드에서 결정적 레시피(app_recipe)를 부른다.

모델이 매번 화면을 추측하지 않고 youtube.seek / gmail.compose 같은 고정 동작을 실행하게 한다.
안전 등급은 core/recipes 의 선언을 따르고, 정책 검사(policy.check)가 read / ui_write / irreversible 를 구분한다.
"""

from __future__ import annotations

from ..core import drive, recipes, win_input
from .base import ToolContext, ToolError, ToolSpec, register

TOOL_NAMES = ("app_recipe",)


def _catalog_text() -> str:
    try:
        items = recipes.catalog()
    except Exception:  # noqa: BLE001
        items = []
    parts = []
    for m in items:
        ex = (" 예: " + m["examples"][0]) if m.get("examples") else ""
        parts.append(f"{m['recipe']}.{m['action']}({m['label']}, {m['safety']}){ex}")
    return " | ".join(parts)


def _app_recipe(args: dict, ctx: ToolContext) -> dict:
    recipe = str(args.get("recipe") or "").strip()
    action = str(args.get("action") or "").strip()
    meta = recipes.action_meta(recipe, action)
    if meta is None:
        raise ToolError("그런 앱 레시피 동작이 없어요. 쓸 수 있는 것: " + _catalog_text(), "permanent")
    if getattr(ctx, "cancel_event", None) is not None and ctx.cancel_event.is_set():
        raise ToolError("사용자가 중지했어요.", "transient")
    raw_args = args.get("args")
    rargs = dict(raw_args) if isinstance(raw_args, dict) else {}

    # 다른 대화/음성 작업이 PC 를 점유 중이면 막는다(음성 작업과 같은 규칙).
    try:
        owner = drive.pc_lock_owner()
        rid = str(getattr(ctx, "run_id", "") or "")
        if owner and rid and str(owner.get("owner") or "") != rid:
            raise ToolError("다른 대화에서 음성/화면 조작 중이에요. 그 작업을 멈추거나 끝낸 뒤에 다시 시도해 주세요.", "policy")
    except ToolError:
        raise
    except Exception:  # noqa: BLE001
        rid = str(getattr(ctx, "run_id", "") or "")

    safety = str(meta.get("safety") or recipes.SAFETY_UI_WRITE)
    # 되돌릴 수 없는 동작은 정책이 항상 사람 승인 카드를 띄운다. 승인 뒤에도 confirmed=true 가 있어야 실행한다.
    confirmed = bool(args.get("confirmed")) and safety == recipes.SAFETY_IRREVERSIBLE
    try:
        fg = win_input.foreground_kind()
    except Exception:  # noqa: BLE001
        fg = "other"
    rctx = recipes.RecipeContext(
        settings=getattr(ctx, "settings", None), foreground=str(fg or "other"),
        session_id=str(getattr(ctx, "session_id", "") or ""), run_id=rid, confirmed=confirmed)
    res = recipes.execute(recipes.RecipeCall(recipe, action, rargs), rctx)
    if res.needs_confirm:
        return {"ok": False, "needs_confirm": True, "safety": safety,
                "message": res.message + " 사용자에게 먼저 확인을 받고, 확인되면 confirmed=true 로 다시 호출하세요."}
    out = {"ok": bool(res.ok), "message": res.message, "via": res.via, "safety": safety,
           "recipe": recipe, "action": action, "evidence": dict(res.evidence or {})}
    if not res.ok:
        out["hint"] = "이 레시피로 안 되면 drive_* 도구나 브라우저 도구로 화면을 확인해 다시 시도하거나, 할 수 없다고 솔직히 알려 주세요."
    return out


register(ToolSpec(
    name="app_recipe",
    description=("단골 앱(유튜브·지메일·최근 문서·한글 문서)을 화면 추측 없이 고정 동작으로 실행한다. "
                 "LLM 이 매번 화면을 보며 추론하지 말고 해당되는 작업은 이 도구를 먼저 쓴다. "
                 "동작 목록: " + _catalog_text() + ". "
                 "args 는 동작별 인자(예: youtube.seek → {\"seconds\": 446}, youtube.search → {\"query\": \"검색어\"}, "
                 "gmail.compose → {\"to\": \"a@example.com\", \"subject\": \"...\", \"body\": \"...\"}, files.open_recent → {\"kind\": \"doc\"}). "
                 "되돌릴 수 없는 동작(gmail.send)은 사람 확인이 필요하며, 확인 후 confirmed=true 로 다시 호출한다."),
    input_schema={"type": "object", "properties": {
        "recipe": {"type": "string", "minLength": 1, "maxLength": 40},
        "action": {"type": "string", "minLength": 1, "maxLength": 40},
        "args": {"type": "object"},
        "confirmed": {"type": "boolean"},
    }, "required": ["recipe", "action"]},
    side_effect="write", handler=_app_recipe, idempotent=False,
    summarize=lambda a: f"{a.get('recipe')}.{a.get('action')}",
))
