"""브라우저 도구 7종 (M5-2) — 브로콜리 전용 프로필의 PC 브라우저(Edge→Chrome)를 쓴다.

읽기(자동 허용): browser_open · browser_read · browser_screenshot · browser_close
조작(승인/세션 허용): browser_click · browser_type
사용자 개입 요청(항상 허용): browser_takeover

- 모든 도구는 `shell_exec` 없이 `core/browser.py` 의 BrowserManager(CDP)만 쓴다.
- URL 안전 검사(SSRF·스킴·차단 목록)는 `core/web_policy.browser_url_error` — 로컬·사설망은 항상 차단.
- 클릭 대상 글자에 위험 키워드(결제·송금·삭제·제출 …)가 있으면 `policy_context` 가 risky=True → 승인 카드 강제.
- 비밀번호·카드 정보 같은 민감 입력칸은 browser_type 이 거부한다(정책 DENY + 실행 전 재확인).
- 입력값 원문은 결과·로그·DB에 남기지 않는다(길이만).
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from ..core import attachments, browser as browser_core, browser_login, policy, web_policy
from ..db import repo
from .base import ToolContext, ToolError, ToolSpec, register

TOOL_NAMES = ("browser_open", "browser_read", "browser_screenshot", "browser_click",
              "browser_type", "browser_takeover", "browser_close",
              "browser_login_request", "browser_fill_secret")
READ_TOOL_NAMES = ("browser_open", "browser_read", "browser_screenshot", "browser_close")
WRITE_TOOL_NAMES = ("browser_click", "browser_type", "browser_fill_secret")
LOGIN_CARD_CLASS = "login-card"
# v0.7.2: 같은 화면 결과를 캐시할 때 충분히 긴 본문을 한 번만 읽어 둔다(요청 max_chars 로 다시 잘라 제공).
_READ_CACHE_CHARS = 12000

TAKEOVER_ANSWER = "브라우저 조작을 마쳤어요. 계속 진행해 주세요."

# 위험 조작 키워드 — 클릭 대상 글자·페이지 제목·URL 에서 찾는다(보조 안전장치)
RISK_KEYWORDS_KO = ("결제", "구매", "주문", "송금", "이체", "출금", "삭제", "탈퇴", "해지", "신청", "제출",
                    "전송", "보내기", "확정", "예약완료", "예약 완료", "환불", "비밀번호 변경", "계좌", "인증번호 발송")
RISK_KEYWORDS_EN = ("pay", "checkout", "purchase", "buy", "order", "transfer", "delete", "remove account",
                    "submit", "send", "confirm", "book now", "refund", "unsubscribe")
_KO_RE = re.compile("|".join(re.escape(k) for k in RISK_KEYWORDS_KO))
_EN_RE = re.compile(r"\b(" + "|".join(k.replace(" ", r"\s+") for k in RISK_KEYWORDS_EN) + r")\b", re.I)
_URL_RISK_RE = re.compile(r"(checkout|payment|결제|order/|/orders|pay/|/pay)", re.I)

SENSITIVE_HINT_RE = re.compile(r"password|passwd|비밀번호|카드|card|cvc|cvv|주민|계좌|인증번호|otp", re.I)
BLOCKED_RE = re.compile(r"access denied|403 forbidden|just a moment|verify you are human|are you a robot|"
                        r"unusual traffic|captcha|로봇이 아닙니다|보안\s?확인|접근이 거부|비정상적인 접근", re.I)

REF_RE = re.compile(r"^e(\d+)$", re.I)


# ── 공용 도우미 ─────────────────────────────────────────────
def _mgr(ctx: ToolContext) -> browser_core.BrowserManager:
    m = browser_core.manager_for(getattr(ctx, "settings", None))
    if m is None:
        raise ToolError("브라우저를 쓸 수 없는 환경이에요.", "permanent")
    return m


def _ensure_enabled(ctx: ToolContext) -> None:
    """browser.enabled 가 꺼져 있으면 거부(러너 정책과 별개의 방어)."""
    conn = getattr(ctx, "conn", None)
    if conn is None:
        return
    try:
        if not bool(repo.get_setting(conn, "browser.enabled", True)):
            raise ToolError("설정에서 PC 브라우저 도우미가 꺼져 있어요. 설정 › 브라우저에서 켤 수 있어요.", "policy")
    except ToolError:
        raise
    except Exception:  # noqa: BLE001
        return


def _to_tool_error(exc: browser_core.BrowserError) -> ToolError:
    kind = exc.kind
    if kind == "sensitive":
        kind = "policy"
    elif kind not in ("transient", "policy", "permanent"):
        kind = "permanent"
    return ToolError(exc.message, kind)


def _guard_for(ctx: ToolContext):
    blocked = tuple(getattr(ctx, "blocked_domains", ()) or ())
    return lambda url: web_policy.browser_url_error(url, blocked)


def _guarded(m: browser_core.BrowserManager, ctx: ToolContext, fn):
    """URL 검사기를 붙이고 fn 을 실행한다(이동·리다이렉트·클릭마다 다시 검사)."""
    m.set_guard(_guard_for(ctx))
    try:
        return fn()
    except browser_core.BrowserError as exc:
        raise _to_tool_error(exc) from None
    except ToolError:
        raise
    finally:
        m.clear_guard()


def _clamp_chars(value, default: int = 6000) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(500, min(n, 12000))


def risk_match(*texts) -> bool:
    """위험 조작 키워드가 하나라도 있으면 True."""
    for text in texts:
        s = str(text or "")
        if not s:
            continue
        if _KO_RE.search(s) or _EN_RE.search(s):
            return True
    return False


def url_risk(url: str) -> bool:
    return bool(_URL_RISK_RE.search(str(url or "")))


def sensitive_text(text: str) -> bool:
    return bool(SENSITIVE_HINT_RE.search(str(text or "")))


def blocked_hint(title: str, text: str) -> bool:
    sample = f"{title or ''} {str(text or '')[:3000]}"
    return bool(BLOCKED_RE.search(sample))


def _clean_match_text(value) -> str:
    """매칭용 글자 정리 — v0.7.4: Gmail 버튼 라벨에 섞이는 양방향 제어 문자를 지운다."""
    s = re.sub(r"[\u200e\u200f\u202a-\u202e]", "", str(value or ""))
    return " ".join(s.split()).casefold()


def _is_field_el(el: dict) -> bool:
    tag = str(el.get("tag") or "").lower()
    role = str(el.get("role") or "").lower()
    return (tag in ("input", "textarea", "select", "div") and bool(el.get("editable"))
            or tag in ("input", "textarea", "select") or role in ("combobox", "textbox", "searchbox"))


def _is_unusable_el(el: dict) -> bool:
    """v0.7.5: 비활성·가려진 요소는 클릭 후보에서 먼저 뺀다."""
    return bool(el.get("disabled")) or bool(el.get("covered")) or el.get("visible") is False


def _candidate_label(el: dict, limit: int = 30) -> str:
    return str(el.get("text") or el.get("label") or el.get("placeholder") or "")[:limit]


def _text_match_hits(elements: list[dict], text, exact: bool):
    want = _clean_match_text(text)
    if not want:
        raise ToolError("ref 또는 text 중 하나로 대상 요소를 지정해 주세요.")
    hits: list[tuple[int, dict]] = []
    for i, el in enumerate(elements):
        cands = []
        for key in ("text", "placeholder", "label", "role"):
            s = _clean_match_text(el.get(key))
            if s:
                cands.append(s)
        if not cands:
            continue
        if any(((c == want) if exact else (want in c)) for c in cands):
            hits.append((i, el))
    return want, hits


def find_candidates(elements: list[dict], ref=None, text=None, exact: bool = False) -> list[tuple[int, dict]]:
    """글자로 일치하는 후보 전부(비활성·가려진 요소 제외). ref 면 그 요소 하나만 돌려준다."""
    if isinstance(ref, str) and ref.strip():
        match = REF_RE.match(ref.strip())
        if not match:
            raise ToolError("ref 는 'e1' 같은 형식이어야 해요. 최신 browser_read 결과의 elements 에서 골라 주세요.")
        idx = int(match.group(1)) - 1
        if idx < 0 or idx >= len(elements):
            raise ToolError(f"{ref.strip()} 요소가 없어요(ref는 호출마다 새로 발급돼요). "
                            "browser_read 로 최신 요소 목록을 다시 확인하세요.")
        return [(idx, elements[idx])]
    _want, hits = _text_match_hits(elements, text, exact)
    if not hits:
        sample = "; ".join(f"{el.get('ref')}「{_candidate_label(el)}」" for el in elements[:8])
        raise ToolError(f"「{text}」와 일치하는 요소를 찾지 못했어요. "
                        f"지금 보이는 요소: {sample or '(없음)'}")
    usable = [(i, el) for i, el in hits if not _is_unusable_el(el)]
    if not usable:
        listed = ", ".join(f"{el.get('ref')}(「{_candidate_label(el)}」)" for _i, el in hits[:6])
        raise ToolError(f"「{text}」와 일치하는 요소가 비활성화됐거나 가려져 있어 누를 수 없어요: {listed}")
    return usable


def find_target(elements: list[dict], ref=None, text=None, exact: bool = False) -> tuple[int, dict]:
    """요소 목록에서 ref('e12') 또는 보이는 글자(text)로 대상을 고른다 → (0-기반 index, 요소)."""
    if isinstance(ref, str) and ref.strip():
        return find_candidates(elements, ref=ref)[0]
    want = _clean_match_text(text)
    hits = find_candidates(elements, None, text, exact)
    if len(hits) > 1:
        # v0.7.5: 부분 일치가 여러 개여도 이름이 정확히 같은 요소가 하나면 그것을 고른다.
        # (Gmail '보내기' vs '보내기 옵션 더보기' 처럼 부분 일치가 겹치는 버튼)
        exact_hits = [
            (i, el) for i, el in hits
            if any(_clean_match_text(el.get(key)) == want for key in ("text", "placeholder", "label", "role"))
        ]
        if len(exact_hits) == 1:
            return exact_hits[0]
        # v0.7.1: 입력칸(콤보박스 포함)이 하나뿐이면 라벨 글자와 겹쳐도 그 입력칸을 고른다(Gmail '받는사람' 등)
        fields = [(i, el) for i, el in hits if _is_field_el(el)]
        if len(fields) == 1:
            return fields[0]
        listed = ", ".join(f"{el.get('ref')}(「{_candidate_label(el)}」)" for _i, el in hits[:6])
        raise ToolError(f"「{text}」와 일치하는 요소가 {len(hits)}개예요. ref 로 골라 주세요: {listed}")
    return hits[0]


def policy_context(args: dict, settings) -> dict:
    """승인 판정용 페이지 정보 — 브라우저를 새로 띄우지 않고 BrowserManager 캐시(마지막 스냅샷)만 본다.

    반환: {host, risky, sensitive, unknown, target, url, title, resolvable, resolution_error,
           candidates, submit_risky, risk_category}
    v0.8.0: resolvable("ok"|"missing"|"ambiguous") — 승인 카드 전에 대상을 찾을 수 있는지 선검사한다.
    """
    args = args or {}
    m = browser_core.manager_for(settings) if settings is not None else None
    snap = m.last_snapshot() if m is not None else None
    els = list((snap or {}).get("elements") or [])
    url = str((snap or {}).get("url") or "")
    title = str((snap or {}).get("title") or "")
    host = (urlparse(url).hostname or "").lower() if url.startswith(("http://", "https://")) else ""
    target_el = None
    unknown = False
    resolvable = "ok"
    resolution_error = ""
    try:
        _idx, target_el = find_target(els, args.get("ref"), args.get("text"), bool(args.get("exact")))
    except ToolError as exc:
        target_el = None
        resolution_error = str(exc.message or "")
        if not els and (args.get("ref") or args.get("text")):
            unknown = True
        if "개여요" in resolution_error or "ref 로 골라" in resolution_error:
            resolvable = "ambiguous"
        else:
            resolvable = "missing"
    candidates = ", ".join(
        f"{el.get('ref')}(「{_candidate_label(el)}」)" for el in els[:8] if isinstance(el, dict))
    el_text = str((target_el or {}).get("text") or "")
    probe = el_text or str(args.get("text") or "")
    risky = risk_match(probe, title) or url_risk(url)
    # v0.8.0: submit=true 는 위험 범주/위험 페이지일 때만 제출 위험으로 본다(받는사람·검색 combobox Enter 는 비위험).
    submit_risky = bool(risk_match(probe, title) or url_risk(url))
    # v0.8.0: 대상 글자의 범주를 먼저 보고, 없을 때만 페이지 제목·주소에서 범주를 고른다.
    category = policy.risk_category(probe) if risky else None
    if risky and not category:
        category = policy.risk_category(" ".join([title, url]))
    if not probe and target_el is None and args.get("ref"):
        sensitive = False
    else:
        sensitive = bool((target_el or {}).get("sensitive")) or sensitive_text(str(args.get("text") or ""))
    site_host = ""
    site_arg = str(args.get("site") or "").strip()
    if site_arg:
        try:
            site_host = browser_login.normalize_host(site_arg)
        except browser_login.LoginError:
            site_host = ""
    login_consent = False
    if m is not None and site_host:
        try:
            login_consent = bool(m.has_login_consent(site_host))
        except Exception:  # noqa: BLE001
            login_consent = False
    return {"host": host, "site_host": site_host, "login_consent": login_consent,
            "risky": risky, "sensitive": sensitive, "unknown": unknown,
            "target": probe[:80], "url": url[:200], "title": title[:120],
            "resolvable": resolvable, "resolution_error": resolution_error[:400],
            "candidates": candidates[:400], "submit_risky": submit_risky,
            "risk_category": category}


def _browser_precheck(args: dict, ctx: ToolContext) -> None:
    """v0.8.0: 승인 카드 전에 클릭·입력 대상을 찾을 수 있는지 미리 확인한다.

    찾지 못하거나 후보가 여러 개면 카드 없이 실패 처리(후보 목록을 관찰 메시지로 알려 준다).
    """
    info = policy_context(args or {}, getattr(ctx, "settings", None))
    if info.get("resolvable") == "ok":
        return
    err = str(info.get("resolution_error") or "").strip()
    candidates = str(info.get("candidates") or "").strip()
    if not err:
        err = ("브라우저 페이지 정보가 아직 없어서 조작할 요소를 확인하지 못했어요. "
               "browser_open 이나 browser_read 로 페이지를 먼저 확인하세요.")
    if info.get("resolvable") == "ambiguous" and candidates and "후보" not in err:
        err = f"{err} 후보: {candidates}"
    raise ToolError(err, "permanent")


def current_page_is_two_factor(settings) -> bool:
    """지금 백그라운드 브라우저 페이지가 실제 휴대폰 승인형 2단계 인증 화면인지(읽기만)."""
    m = browser_core.manager_for(settings) if settings is not None else None
    if m is None or not m.running:
        return False
    return bool(_current_is_two_factor(m))


def current_host(settings) -> str:
    """현재 탭의 호스트(세션 허용 키 `browser:{host}` 용) — 브라우저를 새로 띄우지 않는다."""
    m = browser_core.manager_for(settings) if settings is not None else None
    if m is None:
        return ""
    url = m.last_url or ""
    if not url:
        snap = m.last_snapshot() or {}
        url = str(snap.get("url") or "")
    if not url.startswith(("http://", "https://")):
        return ""
    return (urlparse(url).hostname or "").lower()


def resume_after_takeover(settings) -> bool:
    """takeover 완료 뒤 — 로그인 세션(쿠키)을 지키기 위해 헤드풀 창을 닫거나 재시작하지 않고 그대로 이어 쓴다.

    같은 CDP 세션·같은 페이지에서 다음 browser_* 도구가 바로 이어진다. 세션 쿠키까지 유지된다.
    """
    m = browser_core.manager_for(settings) if settings is not None else None
    if m is None or not m.running or m.headless is not False:
        return False
    try:
        return bool(m.keep_headful_session())
    except Exception:  # noqa: BLE001
        return False


def cancel_takeover(settings) -> bool:
    """직접 조작 대기 취소(v0.6.3) — 헤드풀 창과 대기 상태(스냅샷·재개 플래그)를 정리한다.

    취소된 작업의 브라우저 창이 남아 다음 요청에서 다시 쓰이거나 되살아나지 않게 닫는다.
    """
    m = browser_core.manager_for(settings) if settings is not None else None
    if m is None or not m.running:
        return False
    had = m.headless is False
    try:
        m.stop()
    except Exception:  # noqa: BLE001 — 정리 실패가 취소 자체를 막지 않는다
        return False
    return had


def return_to_headless(settings) -> bool:
    """옛 이름 호환 — 이제는 헤드풀 세션을 유지한다(resume_after_takeover)."""
    return resume_after_takeover(settings)


def _view(snap: dict, max_chars: int) -> dict:
    return {"url": snap["url"], "title": snap["title"], "text": snap["text"], "truncated": snap["truncated"],
            "elements": snap["elements"]}


# ── v0.5.6: 휴대폰(다른 기기) 2단계 인증 대기 — 브라우저 세션을 닫거나 새로 띄우지 않는다 ──
TWO_FACTOR_WAIT_TEXT = "휴대폰(다른 기기)에서 2단계 인증 알림을 승인한 뒤 [인증 완료 · 계속 진행]을 눌러 주세요"
_TWO_FACTOR_STRONG = (
    "2단계 인증", "2차 인증", "이중 인증", "추가 인증", "인증 앱", "인증앱",
    "일회용 비밀번호", "휴대폰으로 승인", "앱에서 승인", "알림을 승인", "로그인 승인", "승인 요청",
    "기기에서 승인", "다른 기기에서", "새 기기에서", "2-step verification", "two-factor", "two factor",
)
_TWO_FACTOR_DEVICE = ("휴대폰", "스마트폰", "모바일 기기", "다른 기기", "인증 앱", "인증앱", "네이버 앱", "카카오톡")
_TWO_FACTOR_ACTION = ("승인", "알림", "인증")
# v0.6.2: 간편인증(위택스·공공기관 등)은 로그인 수단 선택/입력 팝업일 뿐,
# 휴대폰 앱 승인 대기 화면이 아니다. 실제 PC 브라우저 창(browser_takeover)으로 안내한다.
_LOGIN_METHOD_PAGE = ("간편인증", "간편 인증", "간편로그인", "간편 로그인")
# v0.7.2: 이미 로그인된 앱 화면(예: Gmail 받은편지함·편지쓰기)은 본문에 '2단계 인증' 같은 단어가
# 섞여 있어도 2단계 인증 대기 화면이 아니다. 인증 경로이거나 짧은 인증 안내 화면만 2FA 로 본다.
_AUTH_HINT_RE = re.compile(
    r"(login|signin|sign-in|sign_in|/auth|challenge|verify|verification|2fa|two[-_ ]?factor|"
    r"two[-_ ]?step|otp|accounts\.|nid\.|로그인|인증)", re.I)
_APP_UI_RE = re.compile(
    r"(편지쓰기|받은편지함|보낸편지함|메일\s*검색|받는사람|참조\s*숨은참조|compose=new|"
    r"/mail/u/|#inbox|\binbox\b)", re.I)


def is_two_factor_wait_page(url: str | None, title: str | None, text: str | None) -> bool:
    """휴대폰 앱 승인형 2단계 인증 화면인지 판별한다(새 창·새로고침 금지 대상)."""
    url_s = str(url or "")
    title_s = str(title or "")
    text_s = " ".join(str(text or "").split())
    hay = " ".join([url_s, title_s, text_s]).lower()
    if not hay.strip():
        return False
    if any(k in hay for k in _LOGIN_METHOD_PAGE):
        return False
    strong = any(k in hay for k in _TWO_FACTOR_STRONG)
    device_action = any(d in hay for d in _TWO_FACTOR_DEVICE) and any(a in hay for a in _TWO_FACTOR_ACTION)
    if not strong and not device_action:
        return False
    # 로그인된 앱 화면(Gmail 등)은 큰 본문·앱 UI 표지가 있으면 2FA 대기 화면이 아니다.
    app_like = bool(_APP_UI_RE.search(hay))
    if app_like and (len(text_s) >= 500 or _APP_UI_RE.search(url_s) or _APP_UI_RE.search(title_s)):
        return False
    # 실제 인증 화면은 주소·제목에 인증 경로 힌트가 있거나 본문이 짧은 인증 안내여야 한다.
    auth_hint = bool(_AUTH_HINT_RE.search(url_s + " " + title_s))
    if len(text_s) > 1200 and not auth_hint:
        return False
    return True


def _current_is_two_factor(m) -> bool:
    """현재 백그라운드 세션 페이지를 읽기만 해서(이동·새로고침 없음) 2단계 인증 대기 화면인지 본다."""
    if m is None or not m.running:
        return False
    try:
        snap = m.snapshot(max_chars=4000, include_elements=False)
    except Exception:  # noqa: BLE001
        return False
    return is_two_factor_wait_page(snap.get("url"), snap.get("title"), snap.get("text"))


def _takeover_shot(ctx: ToolContext, m) -> str | None:
    """현재 화면 스크린샷을 첨부로 저장(실패해도 대기 카드 자체는 막지 않는다)."""
    try:
        data = m.screenshot()
        if ctx.conn is not None and ctx.settings is not None:
            att = attachments.save_upload(ctx.settings, ctx.conn, data, "브라우저 화면.png")
            return str(att.get("id") or "") or None
    except Exception:  # noqa: BLE001
        return None
    return None


# ── 핸들러 ─────────────────────────────────────────────────
def _browser_open(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    url = str(args.get("url") or "").strip()
    if len(url) > 2000:
        raise ToolError("주소가 너무 길어요(최대 2000자).")
    problem = web_policy.browser_url_error(url, tuple(getattr(ctx, "blocked_domains", ()) or ()))
    if problem:
        raise ToolError(problem, "policy")
    max_chars = _clamp_chars(args.get("max_chars"))
    try:
        wanted = browser_core.normalize_browser_choice(args.get("browser"))
    except ValueError as exc:
        raise ToolError(str(exc), "permanent") from None
    m = _mgr(ctx)
    # 2단계 인증 대기 중 같은 사이트를 다시 열거나 새로고침하면 인증 세션이 끊긴다 — 대기 카드로 안내
    if m.running and _current_is_two_factor(m):
        cur = str(m.last_url or "")
        try:
            same_site = bool(cur) and (urlparse(cur).hostname or "").lower() == (urlparse(url).hostname or "").lower()
        except Exception:  # noqa: BLE001
            same_site = False
        if same_site or url == cur:
            raise ToolError(
                "2단계 인증 대기 중에는 페이지를 새로고침하거나 다시 열지 마세요. "
                "현재 브라우저 세션을 그대로 유지한 채 browser_takeover로 [인증 완료 · 계속 진행] 대기 카드를 띄워 주세요.",
                "policy")

    def work():
        m.ensure(headless=True, browser=wanted or None)
        m.navigate(url)
        return m.snapshot(max_chars=_READ_CACHE_CHARS, include_elements=True)

    snap = _guarded(m, ctx, work)
    _remember_page_view(m, ctx, _view(snap, _READ_CACHE_CHARS))
    out = _view(snap, max_chars)
    out["blocked_hint"] = blocked_hint(snap["title"], snap["text"])
    out["browser"] = browser_core.browser_kind(m._binary) or ""
    return out


def _ensure_current_page_allowed(m: browser_core.BrowserManager, ctx: ToolContext) -> None:
    """지금 열려 있는 페이지 주소가 정책에 맞는지 다시 확인한다(v0.5.7).

    browser_open 의 사전 검사·이동 이벤트 검사를 통과했더라도(리다이렉트 경쟁·스크립트 이동 등)
    현재 문서가 사설망·차단 사이트면 내용을 읽거나 캡처하지 않고 페이지를 비운다.
    """
    url = str(getattr(m, "last_url", "") or "")
    if not url or url.startswith("about:"):
        return
    problem = web_policy.browser_url_error(url, tuple(getattr(ctx, "blocked_domains", ()) or ()))
    if not problem:
        return
    try:
        m.discard_blocked_page()
    except Exception:  # noqa: BLE001 — 비우기 실패가 원래 오류를 가리지 않게
        pass
    raise ToolError("지금 열린 페이지 주소는 안전 정책에 맞지 않아 내용을 읽을 수 없어요: " + problem, "policy")


def _remember_page_view(m, ctx: ToolContext, full_view: dict) -> None:
    """v0.7.2: 마지막 화면 결과를 실행(run) 단위로 기억해 같은 화면 browser_read 중복 호출을 막는다."""
    run_key = str(getattr(ctx, "run_id", "") or "")
    if not run_key:
        return
    try:
        m._read_cache = {run_key: {"seq": int(getattr(m, "_screen_seq", 0) or 0), "out": dict(full_view)}}
    except Exception:  # noqa: BLE001 — 캐시 기록 실패가 도구 동작을 막지 않게
        pass


def _cached_page_view(m, ctx: ToolContext, max_chars: int, include_elements: bool) -> dict | None:
    run_key = str(getattr(ctx, "run_id", "") or "")
    if not run_key or m is None:
        return None
    cache = (getattr(m, "_read_cache", None) or {}).get(run_key) or {}
    if not cache or cache.get("seq") != int(getattr(m, "_screen_seq", 0) or 0):
        return None
    full = cache.get("out") or {}
    if not isinstance(full, dict):
        return None
    text = str(full.get("text") or "")
    truncated = bool(full.get("truncated")) or len(text) > max_chars
    prev = {**full, "text": text[:max_chars], "truncated": truncated,
            "elements": list(full.get("elements") or []) if include_elements else []}
    prev["repeated"] = True
    prev["hint"] = ("같은 화면을 이번 실행에서 이미 읽었습니다. browser_read 를 다시 부르지 말고 "
                    "앞서 받은 elements·text 를 그대로 써서 클릭·입력이나 답을 진행하세요.")
    return prev


def _browser_read(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    max_chars = _clamp_chars(args.get("max_chars"))
    include_elements = bool(args.get("include_elements", True))
    m = _mgr(ctx)
    _ensure_current_page_allowed(m, ctx)
    # v0.7.1: 같은 화면을 같은 실행에서 두 번 이상 읽지 않는다 — 앞서 받은 결과를 그대로 돌려주고 반복을 막는 안내를 붙인다.
    # v0.7.2: max_chars 가 달라도 같은 화면이면 캐시에서 잘라 돌려준다(불필요한 재읽기 차단).
    cached = _cached_page_view(m, ctx, max_chars, include_elements)
    if cached is not None:
        return cached

    def work():
        m.ensure(headless=True)
        return m.snapshot(max_chars=_READ_CACHE_CHARS, include_elements=True)

    snap = _guarded(m, ctx, work)
    _remember_page_view(m, ctx, _view(snap, _READ_CACHE_CHARS))
    out = _view(snap, max_chars)
    if not include_elements:
        out["elements"] = []
    out["blocked_hint"] = blocked_hint(snap["title"], snap["text"])
    out["repeated"] = False
    return out


def _browser_screenshot(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    full_page = bool(args.get("full_page"))
    caption = " ".join(str(args.get("caption") or "").split())[:80]
    m = _mgr(ctx)
    _ensure_current_page_allowed(m, ctx)

    def work():
        m.ensure(headless=True)
        return m.screenshot(full_page=full_page)

    data = _guarded(m, ctx, work)
    if ctx.conn is None or ctx.settings is None:
        raise ToolError("스크린샷을 저장할 수 없어요(DB 연결 없음).", "permanent")
    try:
        att = attachments.save_upload(ctx.settings, ctx.conn, data, "브라우저 화면.png")
    except attachments.AttachmentError as exc:
        raise ToolError(str(exc), "permanent") from None
    att_id = str(att.get("id") or "")
    out = {"att_id": att_id, "width": att.get("width") or 0, "height": att.get("height") or 0,
           "bytes": len(data), "url": m.last_url, "title": m.last_title, "caption": caption,
           "att_url": f"/api/attachments/{att_id}"}
    if ctx.run_id:
        try:
            repo.add_event(ctx.conn, ctx.run_id, "browser_shot",
                           {"att_id": att_id, "caption": caption, "url": m.last_url, "title": m.last_title})
        except Exception:  # noqa: BLE001 — 이벤트 기록 실패가 스크린샷 자체를 막지 않게
            pass
    return out


def _last_unchanged_click(ctx: ToolContext, url: str) -> dict:
    """같은 페이지에서 바로 전 browser_click 이 화면 변화 없이 끝났으면 그 클릭 정보를 돌려준다."""
    conn = getattr(ctx, "conn", None)
    run_id = str(getattr(ctx, "run_id", "") or "")
    if conn is None or not run_id:
        return {}
    try:
        calls = repo.list_tool_calls(conn, run_id)
    except Exception:  # noqa: BLE001
        return {}
    for call in reversed(calls):
        if call.get("status") != "succeeded" or call.get("tool") != "browser_click":
            continue
        out = call.get("output") if isinstance(call.get("output"), dict) else {}
        if str(out.get("url") or "") != str(url or ""):
            return {}
        if out.get("changed") is False and isinstance(out.get("clicked"), dict):
            return out["clicked"]
        return {}
    return {}


def _same_clicked_el(el: dict, prev: dict) -> bool:
    ref, prev_ref = str(el.get("ref") or ""), str(prev.get("ref") or "")
    if ref and prev_ref and ref == prev_ref:
        return True
    t1, t2 = _clean_match_text(el.get("text")), _clean_match_text(prev.get("text"))
    return bool(t1 and t1 == t2
                and str(el.get("tag") or "") == str(prev.get("tag") or "")
                and str(el.get("href") or "") == str(prev.get("href") or ""))


def _browser_click(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    ref = args.get("ref")
    text = args.get("text")
    exact = bool(args.get("exact"))
    max_chars = _clamp_chars(args.get("max_chars"))
    m = _mgr(ctx)

    def work():
        m.ensure(headless=True)
        snap = m.snapshot(include_elements=True)
        idx, el = find_target(snap["elements"], ref, text, exact)
        if _is_unusable_el(el):
            why = "비활성화" if el.get("disabled") else "다른 요소에 가려져"
            raise ToolError(f"「{_candidate_label(el)}」 요소는 {why} 있어 누를 수 없어요. "
                            "browser_read로 화면을 다시 확인하거나 browser_takeover로 직접 눌러 주세요.")
        prev = _last_unchanged_click(ctx, snap.get("url") or "")
        if prev and _same_clicked_el(el, prev):
            others: list[dict] = []
            lookup = str(text or el.get("text") or "")
            if lookup:
                try:
                    cands = find_candidates(snap["elements"], None, lookup, exact if text else False)
                    others = [cand for _i, cand in cands if not _same_clicked_el(cand, prev)]
                except ToolError:
                    others = []
            if others:
                listed = ", ".join(f"{cand.get('ref')}(「{_candidate_label(cand)}」)" for cand in others[:5])
                raise ToolError("방금 누른 요소는 화면 변화가 없었어요. 같은 요소를 다시 누르지 않았어요. "
                                f"다른 후보: {listed}. 다른 요소를 누르려면 ref 로 골라 주세요.")
            raise ToolError("방금 누른 요소는 화면 변화가 없었어요. 같은 요소를 다시 누르지 않았어요. "
                            "browser_read로 화면을 다시 확인하거나 browser_takeover로 직접 눌러 주세요.")
        m.click(idx)
        after = m.snapshot(max_chars=_READ_CACHE_CHARS, include_elements=True)
        return el, snap, after

    el, before, after = _guarded(m, ctx, work)
    _remember_page_view(m, ctx, _view(after, _READ_CACHE_CHARS))
    changed = (after["url"] != before["url"] or after["title"] != before["title"]
               or after["text"][:200] != before["text"][:200])
    out = {"clicked": {"ref": str(el.get("ref") or ""), "text": str(el.get("text") or "")[:80],
                       "tag": str(el.get("tag") or ""), "href": str(el.get("href") or "")},
           "changed": changed, **_view(after, max_chars)}
    if not changed:
        out["note"] = ("화면 변화가 없었어요. 같은 요소를 다시 누르지 말고 다른 후보를 찾거나 "
                       "browser_read로 화면을 다시 확인하세요.")
    out["blocked_hint"] = blocked_hint(after["title"], after["text"])
    return out


def _browser_type(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    ref = args.get("ref")
    text = args.get("text")
    exact = bool(args.get("exact"))
    value = args.get("value")
    if not isinstance(value, str):
        raise ToolError("입력할 value(문자열)가 필요해요.")
    if len(value) > 5000:
        raise ToolError("한 번에 입력할 수 있는 값은 5,000자까지예요.")
    clear = bool(args.get("clear", True))
    submit = bool(args.get("submit", False))
    max_chars = _clamp_chars(args.get("max_chars"))
    m = _mgr(ctx)

    def work():
        m.ensure(headless=True)
        snap = m.snapshot(include_elements=True)
        idx, el = find_target(snap["elements"], ref, text, exact)
        if el.get("sensitive") or el.get("type") == "password":
            raise ToolError("비밀번호·결제 정보 같은 민감한 입력칸에는 제가 입력할 수 없어요. "
                            "대신 browser_takeover 로 브라우저 창을 띄워 직접 입력하시게 안내하세요.", "policy")
        meta = m.type_text(idx, value, clear=clear, submit=submit) or {}
        after = m.snapshot(max_chars=_READ_CACHE_CHARS, include_elements=True)
        return el, meta, after

    el, meta, after = _guarded(m, ctx, work)
    _remember_page_view(m, ctx, _view(after, _READ_CACHE_CHARS))
    out = {"typed": {"target": str(el.get("text") or el.get("placeholder") or el.get("label") or "")[:80],
                     "tag": str(el.get("tag") or ""), "chars": len(value), "cleared": clear,
                     "rich": bool(meta.get("rich")), "keyboard": bool(meta.get("keyboard")),
                     "verified": bool(meta.get("verified", True))},
           "submitted": submit, **_view(after, max_chars)}
    out["blocked_hint"] = blocked_hint(after["title"], after["text"])
    return out


def _browser_takeover(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    reason = " ".join(str(args.get("reason") or "").split())[:200]
    expect = " ".join(str(args.get("expect") or "").split())[:200]
    if not reason:
        raise ToolError("reason(왜 사용자가 직접 해야 하는지)이 필요해요.")
    m = _mgr(ctx)
    m.set_guard(_guard_for(ctx))
    try:
        # v0.5.6: 휴대폰(다른 기기) 앱 승인형 2단계 인증 화면 — 브라우저 세션을 닫거나 새 창을 띄우지 않는다.
        # (헤드리스→헤드풀 전환·새로고침은 진행 중인 2FA 세션을 끊어 빈 로그인 창으로 돌아간다)
        if _current_is_two_factor(m):
            shot_id = _takeover_shot(ctx, m)
            return {"waiting": True, "kind": "browser_takeover_2fa", "two_factor": True,
                    "reason": reason, "expect": TWO_FACTOR_WAIT_TEXT,
                    "url": m.last_url, "title": m.last_title, "shot_att_id": shot_id}
        m.ensure(headless=False)  # 같은 프로필의 헤드풀 창을 띄운다
        shot_id = _takeover_shot(ctx, m)
    except browser_core.BrowserError as exc:
        raise _to_tool_error(exc) from None
    finally:
        m.clear_guard()
    return {"waiting": True, "reason": reason, "expect": expect, "url": m.last_url, "title": m.last_title,
            "shot_att_id": shot_id}


def _browser_close(args: dict, ctx: ToolContext) -> dict:
    m = browser_core.manager_for(getattr(ctx, "settings", None))
    if m is not None:
        m.stop()
    return {"closed": True}


# ── v0.5.2 P1: AI 비노출 보안 로그인 카드·금고 입력 ─────────────────
def _browser_login_request(args: dict, ctx: ToolContext) -> dict:
    """로그인이 필요할 때 실행을 멈추고 채팅에 [보안 로그인] 카드를 띄운다(값은 카드에서만 입력)."""
    _ensure_enabled(ctx)
    site_raw = str(args.get("site") or "").strip()
    reason = " ".join(str(args.get("reason") or "").split())[:200]
    m = _mgr(ctx)
    m.set_guard(_guard_for(ctx))
    try:
        m.ensure(headless=True)
    except browser_core.BrowserError as exc:
        raise _to_tool_error(exc) from None
    finally:
        m.clear_guard()
    host = ""
    if site_raw:
        try:
            host = browser_login.normalize_host(site_raw)
        except browser_login.LoginError as exc:
            raise ToolError(str(exc), "permanent") from None
    else:
        host = browser_login.host_of_url(m.last_url)
    if not host:
        raise ToolError("로그인할 사이트(host)를 지정해 주세요. 예: site=\"mail.naver.com\"", "permanent")
    saved = False
    if ctx.settings is not None:
        try:
            saved = bool(browser_login.has_login(ctx.settings.data_dir, host))
        except Exception:  # noqa: BLE001
            saved = False
    return {"waiting": True, "kind": "browser_login", "site": host, "reason": reason,
            "url": m.last_url, "title": m.last_title, "has_saved_login": saved}


def _browser_fill_secret(args: dict, ctx: ToolContext) -> dict:
    """금고에 저장된 사이트 아이디·비밀번호를 현재 페이지 입력칸에 백엔드가 직접 입력한다.

    - 현재 페이지 호스트가 저장한 사이트(host)와 **정확히 일치**할 때만 입력한다(불일치 즉시 차단).
    - 값은 반환·이벤트·로그 어디에도 남기지 않는다.
    """
    _ensure_enabled(ctx)
    if ctx.settings is None:
        raise ToolError("설정을 읽을 수 없어 저장된 로그인 정보를 불러오지 못했어요.", "permanent")
    try:
        host = browser_login.normalize_host(args.get("site"))
    except browser_login.LoginError as exc:
        raise ToolError(str(exc), "permanent") from None
    field = str(args.get("field") or "").strip().lower()
    if field not in ("username", "password"):
        raise ToolError("field 는 'username' 또는 'password' 여야 해요.", "permanent")
    creds = browser_login.get_login(ctx.settings.data_dir, host)
    if creds is None:
        raise ToolError(f"{host} 에 저장된 로그인이 없어요. browser_login_request 로 보안 로그인 카드를 먼저 띄우세요.", "policy")
    secret = str(creds.get(field) or "")
    if not secret:
        label = "비밀번호" if field == "password" else "아이디"
        raise ToolError(f"저장된 {label}가 비어 있어요. 보안 로그인 카드에서 다시 입력해 주세요.", "policy")
    m = _mgr(ctx)
    m.set_guard(_guard_for(ctx))
    try:
        m.ensure(headless=True)
        current = browser_login.host_of_url(m.last_url)
        if current != host:
            raise ToolError(
                f"지금 열린 페이지({current or '없음'})의 호스트가 저장한 사이트({host})와 정확히 일치하지 않아 입력을 막았어요. "
                f"{host} 로그인 페이지로 이동한 뒤 다시 시도하세요.", "policy")
        res = m.fill_secret(field, secret)
    except browser_core.BrowserError as exc:
        raise _to_tool_error(exc) from None
    finally:
        m.clear_guard()
    if ctx.conn is not None and getattr(ctx, "run_id", ""):
        try:
            repo.add_event(ctx.conn, ctx.run_id, "browser_login_filled", {"host": host, "field": field})
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True, "site": host, "field": field, "filled": bool(res.get("ok"))}


def _preview_fill_secret(args: dict, ctx: ToolContext) -> str:
    try:
        host = browser_login.normalize_host(args.get("site"))
    except browser_login.LoginError:
        host = str(args.get("site") or "(사이트)")
    field = "비밀번호" if str(args.get("field") or "").lower() == "password" else "아이디"
    return (f"저장된 로그인 정보를 브라우저에 입력: {host} · {field}\n"
            "- 입력값은 화면·대화·로그에 표시되지 않아요.\n"
            "- 현재 페이지 호스트가 저장한 사이트와 정확히 같을 때만 입력해요.")[:2000]


# ── 미리보기(승인 카드) ──────────────────────────────────────
def _mask_value(value) -> str:
    s = str(value or "")
    if len(s) > 3:
        return s[:3] + "***"
    return "***"


def _send_preview_summary(args: dict, settings) -> dict:
    """v0.8.0: 보내기 승인 카드에 넣을 받는사람·제목·본문 요약 — 최신 스냅샷 요소와 args 에서 모은다."""
    out = {"to": "", "subject": "", "body": ""}
    args = args or {}
    for key, dest in (("to", "to"), ("recipient", "to"), ("받는사람", "to"), ("subject", "subject"),
                      ("제목", "subject"), ("body", "body"), ("본문", "body")):
        val = str(args.get(key) or "").strip()
        if val and not out[dest]:
            out[dest] = val[:160]
    m = browser_core.manager_for(settings) if settings is not None else None
    snap = m.last_snapshot() if m is not None else None
    for el in list((snap or {}).get("elements") or [])[:80]:
        if not isinstance(el, dict):
            continue
        label = _clean_match_text(" ".join(str(el.get(k) or "") for k in ("label", "placeholder", "alias", "aria")))
        if not label:
            continue
        val = str(el.get("text") or "").strip()
        placeholder = str(el.get("placeholder") or "").strip()
        if not val or val in (placeholder, str(el.get("label") or "").strip()):
            val = str(el.get("value") or "").strip()
        if not val:
            continue
        if (not out["to"] and any(k in label for k in ("받는사람", "받는 사람", "수신", "recipient"))) or (
                not out["to"] and re.search(r"(^|\s)to(\s|$)", label)):
            out["to"] = val[:160]
        elif not out["subject"] and any(k in label for k in ("제목", "subject")):
            out["subject"] = val[:160]
        elif not out["body"] and any(k in label for k in ("본문", "메시지", "body", "message")):
            out["body"] = val[:200]
    return out


def _preview_click(args: dict, ctx: ToolContext) -> str:
    info = policy_context(args, getattr(ctx, "settings", None))
    target = info.get("target") or str(args.get("text") or args.get("ref") or "(대상)")
    url = info.get("url") or "(아직 페이지 정보가 없어요)"
    title = info.get("title") or ""
    category = info.get("risk_category") or policy.risk_category(target)
    cat_label = policy.risk_category_label(category) if category else "위험 작업"
    lines = []
    if info.get("risky"):
        lines.append(f"⚠ 되돌리기 어려운 조작일 수 있어요: 클릭 「{target}」")
    else:
        lines.append(f"브라우저 조작: 클릭 「{target}」")
    lines.append(f"- 사이트: {url}" + (f" · 페이지 제목: {title}" if title else ""))
    if info.get("risky"):
        if category == "send":
            summary = _send_preview_summary(args, getattr(ctx, "settings", None))
            lines.append("- 보낼 내용 미리보기:")
            lines.append(f"  · 받는사람: {summary['to'] or '(아직 확인된 내용이 없어요)'}")
            lines.append(f"  · 제목: {summary['subject'] or '(없음)'}")
            body = summary["body"] or ""
            lines.append(f"  · 본문: {(body[:80] + ('…' if len(body) > 80 else '')) if body else '(비어 있음)'}")
        lines.append(f"- 이 사이트에서 {cat_label}는 이 대화 동안 다시 묻지 않게 할 수 있어요(같은 종류만).")
    else:
        lines.append("- 이 사이트에서 이번 대화 동안 클릭·입력을 허용할 수 있어요(체크박스).")
    return "\n".join(lines)[:2000]


def _preview_type(args: dict, ctx: ToolContext) -> str:
    info = policy_context(args, getattr(ctx, "settings", None))
    target = info.get("target") or str(args.get("text") or args.get("ref") or "(입력칸)")
    value = str(args.get("value") or "")
    submit = bool(args.get("submit"))
    submit_risky = submit and bool(info.get("submit_risky", True))
    risky = bool(info.get("risky")) or submit_risky
    category = info.get("risk_category") or policy.risk_category(target)
    cat_label = policy.risk_category_label(category) if category else "위험 작업"
    url = info.get("url") or "(아직 페이지 정보가 없어요)"
    title = info.get("title") or ""
    lines = []
    if risky:
        lines.append(f"⚠ 되돌리기 어려운 조작일 수 있어요: 입력 「{target}」" + (" 후 Enter(제출)" if submit_risky else ""))
    else:
        lines.append(f"브라우저 조작: 입력 「{target}」" + (" 후 Enter(확정)" if submit else ""))
    lines.append(f'- 입력 "{_mask_value(value)}" ({len(value)}자)')
    lines.append(f"- 사이트: {url}" + (f" · 페이지 제목: {title}" if title else ""))
    if risky:
        lines.append(f"- 이 사이트에서 {cat_label}는 이 대화 동안 다시 묻지 않게 할 수 있어요(같은 종류만).")
    else:
        lines.append("- 이 사이트에서 이번 대화 동안 클릭·입력을 허용할 수 있어요(체크박스).")
    return "\n".join(lines)[:2000]


# ── 등록 ────────────────────────────────────────────────────
def _register() -> None:
    register(ToolSpec(
        name="browser_open",
        description="PC에 설치된 Microsoft Edge(또는 Chrome)를 브로콜리 전용 프로필로 창 없이(헤드리스) 열어 "
                    "페이지 제목·최종 주소·본문 텍스트·요소 목록(elements: ref e1…, 클릭·입력 대상)을 읽는다. "
                    "사용자가 크롬/엣지 등 특정 브라우저를 명시하면 browser=\"chrome\" 또는 \"edge\" 를 넘긴다"
                    "(기본 설정·기존에 열린 브라우저와 달라도 요청한 브라우저로 연다). "
                    "JS로 그리는 페이지·로그인 후 화면에 쓴다(정적 페이지는 fetch_url 이 더 빠름). "
                    "http/https 만 열고 localhost·사설망·file://·차단 목록은 막힌다. 승인 불필요.",
        input_schema={"type": "object", "properties": {
            "url": {"type": "string", "minLength": 8, "maxLength": 2000},
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000},
            "browser": {"type": "string", "enum": ["auto", "edge", "chrome"]},
        }, "required": ["url"]},
        side_effect="read", handler=_browser_open,
        summarize=lambda a: f"브라우저 열기: {str(a.get('url') or '')[:70]}",
    ))
    register(ToolSpec(
        name="browser_read",
        description="지금 열린 브라우저 페이지의 본문 텍스트와 요소 목록(elements: ref e1…)을 읽는다. "
                    "browser_open·browser_click·browser_type 결과에도 최신 elements·text 가 들어 있으니 같은 화면에서 "
                    "browser_read 를 연속으로 다시 부르지 않는다(같은 실행에서 반복 호출하면 앞선 결과를 그대로 돌려준다). "
                    "ref 는 호출마다 새로 발급되므로 클릭·입력 직전에 최신 결과에서 고른다. 승인 불필요.",
        input_schema={"type": "object", "properties": {
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000},
            "include_elements": {"type": "boolean"},
        }, "required": []},
        side_effect="read", handler=_browser_read,
        summarize=lambda a: "현재 브라우저 페이지 읽기",
    ))
    register(ToolSpec(
        name="browser_screenshot",
        description="지금 브라우저 화면을 캡처해 채팅에 썸네일로 보여 준다(사용자용 — 모델에게는 이미지가 아니라 메타만). "
                    "승인 불필요.",
        input_schema={"type": "object", "properties": {
            "full_page": {"type": "boolean"},
            "caption": {"type": "string", "maxLength": 80},
        }, "required": []},
        side_effect="read", handler=_browser_screenshot,
        summarize=lambda a: "브라우저 화면 캡처" + (f" — {a.get('caption')}" if a.get("caption") else ""),
    ))
    register(ToolSpec(
        name="browser_click",
        description="브라우저 페이지에서 요소 하나를 실제로 클릭한다. ref(예: e3 — 최신 browser_read 결과) 또는 "
                    "보이는 글자 text 로 고른다(글자가 여러 요소와 일치하면 ref 를 고르라고 오류). "
                    "결제·구매·송금·삭제·제출·전송 같은 위험 키워드 버튼은 항상 승인 카드가 뜬다. "
                    "승인 모드에서는 첫 조작에 승인 카드 1장 + '이 사이트에서 이번 대화 동안 조작 허용' 체크.",
        input_schema={"type": "object", "properties": {
            "ref": {"type": "string", "maxLength": 10},
            "text": {"type": "string", "maxLength": 200},
            "exact": {"type": "boolean"},
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000},
        }, "required": []},
        side_effect="write", handler=_browser_click, idempotent=False, preview=_preview_click,
        precheck=_browser_precheck,
        summarize=lambda a: f"브라우저 클릭: 「{str(a.get('text') or a.get('ref') or '')[:40]}」",
    ))
    register(ToolSpec(
        name="browser_type",
        description="브라우저 페이지의 입력칸(ref 또는 보이는 글자·placeholder·aria-label text)에 값을 입력한다. "
                    "일반 input·textarea 뿐 아니라 contenteditable·role=\"textbox\" 같은 리치 에디터"
                    "(Gmail 본문/받는사람 칩, Notion, Slack 웹)와 role=\"combobox\" 입력칸"
                    "(Gmail 받는사람·제목·본문)도 실제 클릭·키보드 입력으로 지원하고, 받는사람 주소는 Enter로 칩을 확정한다. "
                    "clear 기본 true(기존 값 지우고 입력), false 면 끝에 이어 입력. "
                    "submit=true 면 Enter 를 실제 키 이벤트로 보내 제출하거나 받는사람 칩을 확정한다(제출·확정은 항상 승인 카드). "
                    "결과에 최신 text·elements 가 들어 있으니 다음 입력칸은 그 elements 로 바로 이어서 입력하고 같은 화면에서 browser_read 를 다시 부르지 않는다. "
                    "비밀번호·카드번호·주민번호·계좌 같은 민감 입력칸은 표시·리치 에디터 모두 거부하니 "
                    "browser_takeover 로 사용자에게 직접 입력을 안내한다. 입력값 원문은 결과·로그에 남지 않는다.",
        input_schema={"type": "object", "properties": {
            "ref": {"type": "string", "maxLength": 10},
            "text": {"type": "string", "maxLength": 200},
            "exact": {"type": "boolean"},
            "value": {"type": "string", "maxLength": 5000},
            "clear": {"type": "boolean"},
            "submit": {"type": "boolean"},
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000},
        }, "required": ["value"]},
        side_effect="write", handler=_browser_type, idempotent=False, preview=_preview_type,
        precheck=_browser_precheck,
        summarize=lambda a: (f"브라우저 입력: 「{str(a.get('text') or a.get('ref') or '')[:40]}」에 "
                             f"{len(str(a.get('value') or ''))}자" + (" + Enter" if a.get("submit") else "")),
    ))
    register(ToolSpec(
        name="browser_takeover",
        description="사용자가 직접 브라우저를 조작해야 할 때(로그인·캡차·결제 최종 확인·민감 정보 입력 등) "
                    "같은 프로필의 실제 브라우저 창을 화면에 띄우고, 채팅에 [조작 완료 · 계속 진행] 카드를 띄워 기다린다. "
                    "단, 로그인 뒤 휴대폰(다른 기기) 앱 승인형 2단계 인증 화면이면 브라우저 세션을 닫거나 새 창을 띄우지 않고 "
                    "현재 백그라운드 세션을 유지한 채 [인증 완료 · 계속 진행] 대기 카드만 띄운다. "
                    "이 도구는 실행이 그 자리에서 멈췄다가 사용자가 완료를 누르면 이어진다. "
                    "reason(왜 사람이 해야 하는지)과 expect(무엇을 하면 되는지)를 반드시 적는다.",
        input_schema={"type": "object", "properties": {
            "reason": {"type": "string", "minLength": 1, "maxLength": 200},
            "expect": {"type": "string", "maxLength": 200},
        }, "required": ["reason"]},
        side_effect="read", handler=_browser_takeover, idempotent=False,
        summarize=lambda a: f"직접 조작 요청: {str(a.get('reason') or '')[:60]}",
    ))
    register(ToolSpec(
        name="browser_close",
        description="작업 끝나면 브라우저 닫기(로그인 세션·쿠키는 유지).",
        input_schema={"type": "object", "properties": {}, "required": []},
        side_effect="read", handler=_browser_close,
        summarize=lambda a: "브라우저 닫기",
    ))
    register(ToolSpec(
        name="browser_login_request",
        description="웹사이트 로그인이 필요할 때 채팅에 전용 [보안 로그인] 카드(아이디·비밀번호 입력칸)를 띄우고 실행을 멈춰 기다린다. "
                    "사용자가 카드에 입력한 값은 백엔드가 Windows DPAPI 금고에만 암호화 저장하며 AI·대화 로그·LLM에는 "
                    "전달되지 않는다. site 에 로그인할 사이트 호스트(예: mail.naver.com)를 적는다 — 현재 페이지 호스트와 "
                    "정확히 일치할 때만 나중에 입력할 수 있다. 카드 제출로 재개되면 browser_fill_secret(site, field)로 "
                    "아이디·비밀번호를 채우고 로그인 버튼을 누른다. 비밀번호를 채팅으로 묻거나 browser_type 으로 입력하지 않는다.",
        input_schema={"type": "object", "properties": {
            "site": {"type": "string", "maxLength": 300},
            "reason": {"type": "string", "maxLength": 200},
        }, "required": []},
        side_effect="read", handler=_browser_login_request, idempotent=False,
        summarize=lambda a: f"보안 로그인 요청: {str(a.get('site') or '현재 페이지')[:60]}",
    ))
    register(ToolSpec(
        name="browser_fill_secret",
        description="보안 로그인 카드로 금고에 저장된 사이트 아이디(field='username') 또는 비밀번호(field='password')를 "
                    "현재 페이지의 입력칸에 백엔드가 직접 입력한다. 현재 페이지 호스트가 저장한 사이트와 정확히 일치할 때만 "
                    "동작하고 불일치하면 즉시 차단한다. 입력값은 AI에게 돌아오지 않으며, 비밀번호가 입력된 화면은 "
                    "browser_screenshot 캡처가 막힌다. 먼저 browser_login_request 로 보안 로그인 카드를 띄워 저장을 받아야 한다.",
        input_schema={"type": "object", "properties": {
            "site": {"type": "string", "minLength": 1, "maxLength": 300},
            "field": {"type": "string", "enum": ["username", "password"]},
        }, "required": ["site", "field"]},
        side_effect="write", handler=_browser_fill_secret, idempotent=False, preview=_preview_fill_secret,
        summarize=lambda a: (f"저장된 로그인 입력: {str(a.get('site') or '')[:60]} · "
                             f"{'비밀번호' if str(a.get('field')) == 'password' else '아이디'}"),
    ))


_register()

__all__ = [
    "TOOL_NAMES", "READ_TOOL_NAMES", "WRITE_TOOL_NAMES", "TAKEOVER_ANSWER", "LOGIN_CARD_CLASS",
    "policy_context", "current_host", "current_page_is_two_factor", "return_to_headless", "cancel_takeover", "risk_match", "url_risk",
    "sensitive_text", "blocked_hint", "find_target", "_browser_precheck",
]
