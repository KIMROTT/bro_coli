"""Gmail 레시피(v0.9.0 Phase 3a) — 작성 창 URL, 검색·폴더 이동, 확인 후 전송.

- 작성(compose): `mail.google.com/mail/?view=cm&fs=1&to=…&su=…&body=…` 주소를 연다. 메일을 보내지는 않는다.
- 전송(send): 되돌릴 수 없는 동작(irreversible). ctx.confirmed 가 있을 때만, 브로콜리 전용 브라우저에서
  보내기 버튼을 누른다. 확인 없이는 실행하지 않는다(사람 확인 전용).
"""

from __future__ import annotations

from urllib.parse import quote, quote_plus, urlencode

from .base import (
    RecipeContext, RecipeResult, SAFETY_IRREVERSIBLE, action, browser_manager, js_json, navigate_web,
)

FOLDERS = {
    "받은편지함": "inbox", "받은": "inbox", "inbox": "inbox",
    "보낸편지함": "sent", "보낸": "sent", "sent": "sent",
    "임시보관함": "drafts", "임시": "drafts", "drafts": "drafts",
    "스팸": "spam", "spam": "spam", "휴지통": "trash", "trash": "trash",
    "별표": "starred", "중요": "imp", "전체": "all",
}


@action("gmail", "compose", safety="ui_write", label="메일 작성 창 열기",
        examples=("a@example.com에게 메일 써줘",))
def compose(ctx: RecipeContext, args: dict) -> RecipeResult:
    to = str(args.get("to") or "").strip()[:320]
    subject = str(args.get("subject") or "").strip()[:400]
    body = str(args.get("body") or "").strip()[:8000]
    if not to:
        return RecipeResult(False, "받는 사람을 알려 주세요.")
    params = {"view": "cm", "fs": "1", "to": to, "su": subject, "body": body}
    url = "https://mail.google.com/mail/?" + urlencode(params, quote_via=quote)
    nav = navigate_web(url, ctx)
    if not nav.get("ok"):
        return RecipeResult(False, str(nav.get("error") or "메일 작성 창을 열지 못했어요."), via=str(nav.get("via") or ""))
    who = to if "@" in to else to
    return RecipeResult(True, f"{who}에게 보낼 메일 작성 창을 열었어요. 보내기는 직접 확인해 주세요.",
                        evidence={"url": nav.get("url") or url, "to": to, "subject": subject,
                                  "body_chars": len(body)}, via=str(nav.get("via") or ""))


@action("gmail", "send", safety=SAFETY_IRREVERSIBLE, label="메일 전송(확인 필요)")
def send(ctx: RecipeContext, args: dict) -> RecipeResult:
    m = browser_manager(ctx.settings)
    if m is None or not getattr(m, "running", False):
        return RecipeResult(False, "메일 전송은 작성 창을 연 뒤 직접 보내기 버튼을 눌러 주세요.")
    try:
        raw = js_json(
            m,
            "var b=document.querySelector('div[role=\"button\"][aria-label*=\"Send\"],"
            "div[role=\"button\"][aria-label*=\"보내기\"]');"
            "if(!b) b=Array.from(document.querySelectorAll('div[role=\"button\"]')).find(function(x){"
            "return (x.textContent||'').trim()==='보내기'||(x.getAttribute('aria-label')||'').indexOf('Send')>=0;});"
            "if(!b) return JSON.stringify({ok:false,error:'no_send_button'});"
            "b.click(); return JSON.stringify({ok:true,title:document.title,url:location.href});",
        )
    except Exception as exc:  # noqa: BLE001
        return RecipeResult(False, f"보내기 버튼을 누르지 못했어요: {exc}")
    if not raw.get("ok"):
        return RecipeResult(False, "보내기 버튼을 찾지 못했어요. 작성 창에서 직접 확인해 주세요.")
    return RecipeResult(True, "메일을 보냈어요.", evidence={"title": raw.get("title"), "url": raw.get("url")},
                        via="dedicated_dom")


@action("gmail", "search", safety="read", label="메일 검색")
def search(ctx: RecipeContext, args: dict) -> RecipeResult:
    q = str(args.get("query") or "").strip()[:200]
    if not q:
        return RecipeResult(False, "무엇을 찾을지 말씀해 주세요.")
    url = "https://mail.google.com/mail/u/0/#search/" + quote(q)
    nav = navigate_web(url, ctx)
    if not nav.get("ok"):
        return RecipeResult(False, str(nav.get("error") or "메일 검색을 열지 못했어요."), via=str(nav.get("via") or ""))
    return RecipeResult(True, f"지메일에서 '{q}' 검색 결과를 열었어요.", evidence=nav, via=str(nav.get("via") or ""))


@action("gmail", "folder", safety="read", label="메일 폴더 열기")
def folder(ctx: RecipeContext, args: dict) -> RecipeResult:
    name = str(args.get("name") or "").strip().lower()
    key = FOLDERS.get(name) or FOLDERS.get(str(args.get("name") or "").strip())
    if not key:
        return RecipeResult(False, "그런 메일함은 찾지 못했어요. 받은편지함, 보낸편지함, 임시보관함, 스팸, 휴지통 중에서 말씀해 주세요.")
    url = f"https://mail.google.com/mail/u/0/#{key}"
    nav = navigate_web(url, ctx)
    if not nav.get("ok"):
        return RecipeResult(False, str(nav.get("error") or "메일함을 열지 못했어요."), via=str(nav.get("via") or ""))
    return RecipeResult(True, f"지메일 {args.get('name') or name}을(를) 열었어요.", evidence=nav, via=str(nav.get("via") or ""))
