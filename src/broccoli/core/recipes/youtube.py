"""YouTube 레시피(v0.9.0 Phase 3a) — 검색, 타임라인 이동, 재생 제어.

실행 경로:
  1) 브로콜리 전용 브라우저가 떠 있으면 CDP + 고정 스크립트로 video.currentTime / play() / pause() 를 직접 바꾼다.
  2) 없으면 사용자 브라우저(앞 창)에서 UIA 로 현재 주소를 읽어 `watch?v=…&t=초` 주소로 다시 연다(주소창 Ctrl+L).
  3) 재생/정지 같은 토글은 사용자 브라우저에서 YouTube 단축키(k, Shift+N, Shift+P, m)로 보낸다(H-1 가드 통과).
LLM 호출은 없다.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, quote_plus, urlparse

from .base import (
    RecipeContext, RecipeResult, action, browser_manager, current_browser_url, fmt_clock, js_json,
    navigate_web, send_keys_guarded,
)


def video_id(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        u = urlparse(raw)
    except ValueError:
        return ""
    host = (u.hostname or "").lower()
    if host.endswith("youtu.be"):
        vid = u.path.strip("/").split("/")[0]
        return vid if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid or "") else ""
    if "youtube.com" not in host:
        return ""
    q = parse_qs(u.query)
    v = (q.get("v") or [""])[0]
    if v and re.fullmatch(r"[A-Za-z0-9_-]{6,20}", v):
        return v
    m = re.match(r"^/(?:shorts|embed|live)/([A-Za-z0-9_-]{6,20})", u.path or "")
    return m.group(1) if m else ""


def _is_youtube(url: str) -> bool:
    try:
        host = (urlparse(str(url or "")).hostname or "").lower()
    except ValueError:
        return False
    return "youtube.com" in host or host.endswith("youtu.be")


def _dedicated(ctx: RecipeContext):
    m = browser_manager(ctx.settings)
    if m is not None and getattr(m, "running", False):
        return m
    return None


def _video_state(res: dict) -> dict:
    out = {"ok": bool(res.get("ok")), "url": str(res.get("url") or ""), "title": str(res.get("title") or "")}
    for k in ("currentTime", "duration", "paused", "rate", "muted"):
        if k in res:
            out[k] = res.get(k)
    if res.get("error"):
        out["error"] = str(res.get("error"))
    return out


def _js_seek(m, seconds: int) -> dict:
    body = (
        "var v=document.querySelector('video'); if(!v) return JSON.stringify({ok:false,error:'no_video'});"
        f"v.currentTime={int(seconds)}; try{{ if(v.paused) v.play(); }}catch(e){{}}"
        "return JSON.stringify({ok:true,currentTime:v.currentTime,duration:v.duration||0,paused:v.paused,"
        "title:document.title,url:location.href});"
    )
    return js_json(m, body)


def _js_playback(m, mode: str, rate: float | None = None) -> dict:
    if mode == "play":
        core = "if(v.paused){v.play();}"
    elif mode == "pause":
        core = "v.pause();"
    elif mode == "mute":
        core = "v.muted=true;"
    elif mode == "unmute":
        core = "v.muted=false;"
    elif mode == "speed" and rate:
        core = f"v.playbackRate={float(rate):.2f};"
    else:
        core = "if(v.paused){v.play();}else{v.pause();}"
    body = (
        "var v=document.querySelector('video'); if(!v) return JSON.stringify({ok:false,error:'no_video'});"
        f"{core} return JSON.stringify({{ok:true,currentTime:v.currentTime,duration:v.duration||0,paused:v.paused,"
        "rate:v.playbackRate,muted:v.muted,title:document.title,url:location.href});"
    )
    return js_json(m, body)


def _js_button(m, selector: str) -> dict:
    body = (
        f"var b=document.querySelector('{selector}'); if(!b) return JSON.stringify({{ok:false,error:'no_button'}});"
        "b.click(); return JSON.stringify({ok:true,url:location.href,title:document.title});"
    )
    return js_json(m, body)


def _from_dedicated(ctx: RecipeContext, js_fn) -> dict | None:
    m = _dedicated(ctx)
    if m is None:
        return None
    last = str(getattr(m, "last_url", "") or "")
    if last and not _is_youtube(last):
        # 전용 브라우저가 다른 사이트를 보고 있으면 유튜브 조작으로 보지 않는다(사용자 브라우저 경로로 넘김)
        return None
    try:
        return js_fn(m)
    except Exception:  # noqa: BLE001
        return None


def _user_browser_playback(ctx: RecipeContext, keys: list[str], what: str) -> RecipeResult:
    sent = send_keys_guarded(keys, ctx, need_browser=True)
    if not sent.get("ok"):
        return RecipeResult(False, str(sent.get("error") or "브라우저가 앞에 있을 때만 조작할 수 있어요."), via="keys")
    return RecipeResult(True, what, evidence={"keys": keys, "foreground": ctx.foreground}, via="user_browser_keys")


def _seek_via_user_browser(ctx: RecipeContext, seconds: int) -> RecipeResult:
    url = current_browser_url(ctx)
    if not _is_youtube(url):
        return RecipeResult(False, "앞에 열린 유튜브 영상을 찾지 못했어요. 영상 페이지를 연 브라우저를 앞에 두고 다시 말씀해 주세요.",
                            evidence={"url": url[:200]})
    vid = video_id(url)
    if not vid:
        return RecipeResult(False, "유튜브 영상 주소를 읽지 못했어요. 영상 페이지에서 다시 시도해 주세요.")
    new_url = f"https://www.youtube.com/watch?v={vid}&t={int(seconds)}s"
    nav = navigate_web(new_url, ctx, prefer_user=True)
    if not nav.get("ok"):
        return RecipeResult(False, str(nav.get("error") or "주소를 바꾸지 못했어요."), via="user_browser")
    return RecipeResult(True, f"타임라인을 {fmt_clock(seconds)}로 옮겼어요.",
                        evidence={"url": nav.get("url") or new_url, "seconds": int(seconds), "video_id": vid},
                        via="user_browser")


@action("youtube", "search", safety="ui_write", label="유튜브 검색",
        examples=("유튜브에서 빅헤드 검색해줘",))
def search(ctx: RecipeContext, args: dict) -> RecipeResult:
    q = str(args.get("query") or "").strip()
    if not q:
        return RecipeResult(False, "무엇을 검색할지 말씀해 주세요.")
    url = "https://www.youtube.com/results?search_query=" + quote_plus(q[:200])
    nav = navigate_web(url, ctx)
    if not nav.get("ok"):
        return RecipeResult(False, str(nav.get("error") or "브라우저를 열지 못했어요."), via=str(nav.get("via") or ""))
    return RecipeResult(True, f"유튜브에서 '{q[:40]}' 검색 결과를 열었어요.", evidence=nav, via=str(nav.get("via") or ""))


@action("youtube", "seek", safety="ui_write", label="타임라인 이동(분:초)",
        examples=("타임라인을 7분 26초로 바꿔줘", "영상 1분 30초로 옮겨줘"))
def seek(ctx: RecipeContext, args: dict) -> RecipeResult:
    try:
        seconds = int(args.get("seconds"))
    except (TypeError, ValueError):
        return RecipeResult(False, "몇 분 몇 초로 옮길지 알려 주세요.")
    if seconds < 0 or seconds > 24 * 3600:
        return RecipeResult(False, "이동할 시간이 너무 크거나 작아요.")
    state = _from_dedicated(ctx, lambda m: _js_seek(m, seconds))
    if state is not None:
        ev = _video_state(state)
        if ev.get("ok"):
            cur = float(ev.get("currentTime") or 0.0)
            if abs(cur - seconds) <= 1.5:
                return RecipeResult(True, f"타임라인을 {fmt_clock(seconds)}로 옮겼어요.", evidence=ev, via="dedicated_dom")
            return RecipeResult(False, f"타임라인을 옮기지 못했어요(현재 {fmt_clock(int(cur))}).", evidence=ev, via="dedicated_dom")
    if _dedicated(ctx) is not None and not str(ctx.foreground or "") == "browser":
        return RecipeResult(False, "전용 브라우저에 열린 영상이 없어요. 영상을 먼저 열어 주세요.", via="dedicated_dom")
    return _seek_via_user_browser(ctx, seconds)


def _playback(ctx: RecipeContext, mode: str, rate: float | None = None) -> RecipeResult:
    messages = {"play": "영상을 재생했어요.", "pause": "영상을 멈췄어요.", "toggle": "재생 상태를 바꿨어요.",
                "mute": "음소거했어요.", "unmute": "음소거를 풀었어요."}
    state = _from_dedicated(ctx, lambda m: _js_playback(m, mode, rate))
    if state is not None:
        ev = _video_state(state)
        if ev.get("ok"):
            msg = f"재생 속도를 {rate:g}배로 바꿨어요." if mode == "speed" else messages.get(mode, "바꿨어요.")
            return RecipeResult(True, msg, evidence=ev, via="dedicated_dom")
    keys = {"play": ["k"], "pause": ["k"], "toggle": ["k"], "mute": ["m"], "unmute": ["m"]}.get(mode)
    if mode == "speed":
        return RecipeResult(False, "재생 속도는 브로콜리 전용 브라우저에서만 바꿀 수 있어요.")
    if not keys:
        return RecipeResult(False, "그 동작은 지원하지 않아요.")
    what = {"play": "재생 상태를 바꿨어요(이미 재생 중이면 멈춰요).", "pause": "재생 상태를 바꿨어요(이미 멈춰 있으면 재생해요).",
            "toggle": "재생 상태를 바꿨어요.", "mute": "음소거 상태를 바꿨어요.", "unmute": "음소거 상태를 바꿨어요."}[mode]
    return _user_browser_playback(ctx, keys, what)


@action("youtube", "play", safety="ui_write", label="재생")
def play(ctx: RecipeContext, args: dict) -> RecipeResult:
    return _playback(ctx, "play")


@action("youtube", "pause", safety="ui_write", label="일시정지")
def pause(ctx: RecipeContext, args: dict) -> RecipeResult:
    return _playback(ctx, "pause")


@action("youtube", "toggle", safety="ui_write", label="재생/일시정지")
def toggle(ctx: RecipeContext, args: dict) -> RecipeResult:
    return _playback(ctx, "toggle")


@action("youtube", "next", safety="ui_write", label="다음 영상")
def next_video(ctx: RecipeContext, args: dict) -> RecipeResult:
    state = _from_dedicated(ctx, lambda m: _js_button(m, ".ytp-next-button"))
    if state is not None and state.get("ok"):
        return RecipeResult(True, "다음 영상으로 넘겼어요.", evidence=_video_state(state), via="dedicated_dom")
    return _user_browser_playback(ctx, ["shift", "n"], "다음 영상으로 넘겼어요.")


@action("youtube", "previous", safety="ui_write", label="이전 영상")
def previous_video(ctx: RecipeContext, args: dict) -> RecipeResult:
    state = _from_dedicated(ctx, lambda m: _js_button(m, ".ytp-prev-button"))
    if state is not None and state.get("ok"):
        return RecipeResult(True, "이전 영상으로 돌아갔어요.", evidence=_video_state(state), via="dedicated_dom")
    return _user_browser_playback(ctx, ["shift", "p"], "이전 영상으로 돌아갔어요.")


@action("youtube", "mute", safety="ui_write", label="음소거")
def mute(ctx: RecipeContext, args: dict) -> RecipeResult:
    return _playback(ctx, "mute")


@action("youtube", "unmute", safety="ui_write", label="음소거 해제")
def unmute(ctx: RecipeContext, args: dict) -> RecipeResult:
    return _playback(ctx, "unmute")


@action("youtube", "speed", safety="ui_write", label="재생 속도")
def speed(ctx: RecipeContext, args: dict) -> RecipeResult:
    try:
        rate = float(args.get("rate"))
    except (TypeError, ValueError):
        return RecipeResult(False, "몇 배속으로 할지 알려 주세요.")
    if rate < 0.25 or rate > 4.0:
        return RecipeResult(False, "재생 속도는 0.25배에서 4배 사이만 돼요.")
    return _playback(ctx, "speed", rate)
