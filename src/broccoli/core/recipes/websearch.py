"""웹 검색 URL 레시피(v0.9.0 Phase 3b)."""

from __future__ import annotations

from urllib.parse import quote_plus

from .base import RecipeContext, RecipeResult, action, navigate_web

SITES = {
    "naver": ("네이버", "https://search.naver.com/search.naver?query="),
    "google": ("구글", "https://www.google.com/search?q="),
    "youtube": ("유튜브", "https://www.youtube.com/results?search_query="),
}


@action("websearch", "search", safety="read", label="웹 검색",
        examples=("네이버에서 날씨 검색해줘",))
def search(ctx: RecipeContext, args: dict) -> RecipeResult:
    site = str(args.get("site") or "google").strip().lower()
    q = str(args.get("query") or "").strip()
    if site not in SITES:
        return RecipeResult(False, "네이버, 구글, 유튜브 중에서 골라 주세요.")
    if not q:
        return RecipeResult(False, "무엇을 검색할지 말씀해 주세요.")
    label, base = SITES[site]
    url = base + quote_plus(q[:200])
    nav = navigate_web(url, ctx)
    if not nav.get("ok"):
        return RecipeResult(False, str(nav.get("error") or "검색 페이지를 열지 못했어요."), via=str(nav.get("via") or ""))
    return RecipeResult(True, f"{label}에서 '{q[:40]}' 검색 결과를 열었어요.", evidence=nav, via=str(nav.get("via") or ""))
