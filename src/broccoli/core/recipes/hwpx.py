"""한글(hwpx/hwp) 문서 레시피(v0.9.0 Phase 3b) — 최근 한글 문서를 찾아 연다.

문서를 새로 쓰거나 양식을 채우는 일은 기존 `hwpx_*` 도구(LLM 도구 호출)가 맡고,
여기서는 "최근 한글 문서 열어/보여줘" 같은 즉시 명령만 처리한다.
"""

from __future__ import annotations

from pathlib import Path

from .base import RecipeContext, RecipeResult, action
from .files import _open_path, _scan

HWP_EXTS = {".hwpx", ".hwp"}
MAX_DEPTH = 2


def recent_docs(limit: int = 5) -> list[dict]:
    items = _scan("doc", 40)
    out = [it for it in items if it["name"].lower().endswith((".hwpx", ".hwp"))]
    if len(out) < limit:
        # _scan("doc") 이 최근 문서 40개 안에 한글 문서가 없으면 전체에서 다시 찾는다
        seen = {it["path"] for it in out}
        for it in _scan("doc", 400):
            if it["path"] not in seen and it["name"].lower().endswith((".hwpx", ".hwp")):
                out.append(it)
            if len(out) >= limit:
                break
    return out[:limit]


@action("hwpx", "list_recent", safety="read", label="최근 한글 문서 목록")
def list_recent(ctx: RecipeContext, args: dict) -> RecipeResult:
    items = recent_docs(3)
    if not items:
        return RecipeResult(False, "최근 한글 문서를 찾지 못했어요.")
    return RecipeResult(True, "최근 한글 문서: " + ", ".join(it["name"] for it in items), evidence={"items": items})


@action("hwpx", "open_recent", safety="ui_write", label="최근 한글 문서 열기")
def open_recent(ctx: RecipeContext, args: dict) -> RecipeResult:
    items = recent_docs(1)
    if not items:
        return RecipeResult(False, "최근 한글 문서를 찾지 못했어요.")
    top = items[0]
    try:
        _open_path(Path(top["path"]))
    except Exception as exc:  # noqa: BLE001
        return RecipeResult(False, f"'{top['name']}' 문서를 열지 못했어요: {exc}")
    return RecipeResult(True, f"최근 한글 문서 '{top['name']}'을(를) 열었어요.",
                        evidence={"name": top["name"], "dir": top["dir"], "opened": True}, via="filesystem")
