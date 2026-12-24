"""v0.6.2 — 프론트 버그(B1~B9) · 설정 정리(F1~F5) · 문구 순화(U) 가드."""

from __future__ import annotations

import re
from pathlib import Path

from broccoli.tools import browser as TB

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


def _js(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


# ── B1: 간편인증 페이지는 2FA 대기 카드가 아니라 실제 브라우저 창 안내 ─────────
def test_b1_simple_auth_popup_is_not_two_factor():
    page = "간편인증 로그인 수단 선택 휴대폰 인증"
    assert not TB.is_two_factor_wait_page("https://www.wetax.go.kr/login", "위택스", page)
    assert not TB.is_two_factor_wait_page("https://www.wetax.go.kr/login", "간편 인증", "간편 인증으로 로그인")
    # 실제 휴대폰 승인형 2단계 인증은 그대로 감지한다
    assert TB.is_two_factor_wait_page("https://nid.naver.com/login", "로그인 : 네이버",
                                      "네이버 앱에서 로그인 승인을 눌러 주세요")
    src = (ROOT / "src" / "broccoli" / "tools" / "browser.py").read_text(encoding="utf-8")
    strong = src.split("_TWO_FACTOR_STRONG = (", 1)[1].split(")", 1)[0]
    assert "간편인증" not in strong and "간편 인증" not in strong
    assert "_LOGIN_METHOD_PAGE" in src
    chat = _js("chat.js")
    # 2FA 가 아닌 직접 조작 카드는 reason/expect 안내를 그대로 보여 준다
    assert 'expectEl.textContent = data.expect ? "할 일: " + data.expect : "";' in chat
    assert "showTakeoverCard(data, runId, eventId);" in chat


# ── B2: 대화 재진입 시 replay 카드 복원 ───────────────────────────────────
def test_b2_reentry_resets_seen_and_handled_state():
    chat = _js("chat.js")
    block = chat[chat.index("function loadMessages(sid)"):chat.index("function streamUrl(")]
    assert "handledApprovalIds = {};" in block
    assert "delete seenEventIds[String(last.run_id)];" in block
    assert "delete pendingApprovalBadges[String(last.run_id)];" in block
    assert "if (run.pendingInputEventId) delete handledInputCards[String(run.pendingInputEventId)];" in block
    assert "attachRun(last.run_id, 0);" in block
    # 같은 스트림 재접속 중복 방지는 유지
    assert "if (seenRun[evId]) return;" in chat


# ── B3: 온보딩 다시 열기에서 SOUL/설정 덮어쓰지 않기 ───────────────────────
def test_b3_reopened_onboarding_does_not_overwrite():
    onb = _js("onboarding.js")
    apply = onb[onb.index("function applySoul(overwrite)"):onb.index("function alreadyOnboarded()")]
    assert "BroccoliModal.confirm" in apply
    assert "return applySoul(true); }" not in apply  # 자동 overwrite 금지
    assert "function alreadyOnboarded()" in onb
    finish = onb[onb.index("function finish(extra, toastText)"):onb.index("function skip()")]
    assert "var firstRun = !alreadyOnboarded();" in finish
    assert "if (firstRun) {" in finish
    assert "onboarding_done: true" in finish and '"ui.mode": "simple"' in finish
    # 기존 문구 유지
    assert "Google 계정으로 무료 시작" in onb and "나중에 할게요" in onb


# ── B4: 제안 카드 버튼은 실행 종료 뒤에도 잠그지 않는다 ────────────────────
def test_b4_finish_run_skips_suggest_cards():
    chat = _js("chat.js")
    block = chat[chat.index("function finishRun(status, runId, isCron)"):chat.index("function maybeShowContinue")]
    assert ".skill-suggest-card, .memory-suggest-card" in block
    assert "el.disabled = true;" in block


# ── B5: 사용량 위젯 → 설정 사용량 팝업 바로 열기 ───────────────────────────
def test_b5_usage_detail_opens_settings_category_popup():
    app = _js("app.js")
    settings = _js("settings.js")
    fn = app[app.index("function openUsageDetail()"):app.index("/* pywebview 브리지")]
    assert 'window.BroccoliSettings.openCategory("usage")' in fn
    assert "view.scrollTop - 110;" not in fn
    assert "window.BroccoliSettings = {" in settings
    assert "openCategory: function (catId)" in settings


# ── B6: 보안 로그인 카드는 /input 성공 뒤에만 제거 ─────────────────────────
def test_b6_login_card_removed_only_after_input_success():
    chat = _js("chat.js")
    start = chat.index('H().api("/api/browser/login"')
    block = chat[start:chat.index('cancelBtn.addEventListener("click"', start)]
    assert block.index('"/input"') < block.index("card.remove();")
    assert "saveBtn.disabled = false; cancelBtn.disabled = false;" in block
    assert "showErr(H().errText(err," in block


# ── B7: SSE 재시도 상한·카드 복원 ──────────────────────────────────────────
def test_b7_sse_retry_limit_unlocks_and_restore_missing_card():
    chat = _js("chat.js")
    start = chat.index("function retryAttach(baseDelay)")
    retry = chat[start:chat.index('H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {', start)]
    assert "if (run.retries >= 10)" in retry
    assert "setBusy(false);" in retry and "hideTyping();" in retry and "clearLive();" in retry
    assert "다시 연결" in retry
    onerr = chat[start:chat.index("function handleEvent(", start)]
    assert '.querySelector(".approval-card")' in onerr
    assert '.querySelector(".takeover-card, .login-card, .question-card, .allow-folder-card")' in onerr
    assert "delete seenEventIds[String(runId)];" in onerr
    assert "attachRun(runId, Math.max(0, targetId - 1));" in onerr


# ── B8: 상태코드·err.message 원문·Failed to fetch 노출 금지 ────────────────
def test_b8_friendly_errors_only():
    app = _js("app.js")
    chat = _js("chat.js")
    settings = _js("settings.js")
    assert "function errText(err, fallback)" in app
    assert "요청을 처리하지 못했어요 (" not in app
    assert "서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요." in app
    assert "내보내지 못했어요 (" not in app
    assert "Failed to fetch" not in app and "Failed to fetch" not in chat and "Failed to fetch" not in settings
    assert "H().toast(err.message)" not in chat
    assert "H().toast(err.message)" not in settings
    assert "err.message" not in settings
    assert "console.error" in app
    # 서버 응답 메시지로 처리 상태를 판별하는 내부 비교는 남아도 화면에 출력하지 않는다
    displayed = [line for line in chat.splitlines() if "err.message" in line and
                 any(tag in line for tag in ("appendNote", "toast(", "innerHTML", "textContent"))]
    assert not displayed, displayed


# ── B9: approval_auto · browser_login_filled 처리 ─────────────────────────
def test_b9_approval_auto_and_login_filled_events():
    chat = _js("chat.js")
    assert '"browser_login_filled"' in chat.split("var EVENT_TYPES = [", 1)[1].split("];", 1)[0]
    assert 'type === "approval_auto"' in chat
    assert "안전해서 바로 실행했어요" in chat
    assert 'type === "browser_login_filled"' in chat
    assert "저장한 로그인 정보를 자동으로 입력했어요" in chat


# ── F1: 설정 개수는 실제 배열 길이에서 계산 ────────────────────────────────
def test_f1_settings_counts_are_computed():
    js = _js("settings.js")
    assert "function countDevExtraItems()" in js
    assert "118개" not in js and "42개 세부" not in js and "7개 분류" not in js
    assert "SETTINGS_CATEGORIES.length + '개 분류" in js
    assert '"일반 설정 " + simpleCats + "개 분류와 개발자 전용 " + devCats + "개 분류' in js
    assert "countDevExtraItems()" in js


# ── F2: 자주 쓰는 항목 일반 모드로 승격 ────────────────────────────────────
def test_f2_frequent_settings_promoted_to_simple():
    js = _js("settings.js")
    for needle in ('<div class="field"><label for="set-ttl">확인을 기다리는 시간</label>',
                   '<div class="field"><span class="field-label">스킬 저장 방식</span>',
                   '<div class="field"><span class="field-label">기억 저장 방식</span>',
                   '<div class="field"><span class="field-label">허용 폴더</span>'):
        assert needle in js, needle
        assert 'data-mode="dev"' not in js[max(0, js.index(needle) - 80):js.index(needle)]


# ── F3: 모델 설정 한 곳 정리 · 자율 실행 라벨 ──────────────────────────────
def test_f3_model_settings_consolidated_and_yolo_label_removed():
    js = _js("settings.js")
    assert "자율(YOLO)" not in js and "YOLO" not in js
    assert 'label: "확인 없이 알아서 실행"' in js
    assert 'id="ai-model-fallback"' not in js and 'id="ai-model-aux"' not in js
    assert 'id="m34-aux-provider"' in js and 'id="m34-aux-model"' in js
    assert 'body["llm.aux_model"]' in js
    assert js.count("폴백 모델 목록") == 1
    assert "자동 폴백 체인" in js


# ── F4: 더보기 메뉴로 정리(기능·id 유지) · v0.8.0: 고급 도구는 설정 > 고급으로 ──
def test_f4_more_menu_holds_goal_reasoning_and_export():
    index = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="btn-chat-more"' in index and 'id="chat-more-menu"' in index
    menu = index[index.index('id="chat-more-menu"'):]
    menu = menu[:menu.index("</div>\n          </div>")]
    assert 'id="btn-export-session"' in menu
    assert 'id="btn-goal"' not in menu
    assert 'id="btn-reasoning"' not in menu and 'id="reasoning-pop"' not in menu
    form = index[index.index('id="composer"'):index.index("</form>")]
    dock = index[index.index('id="advanced-dock"'):]
    topbar = index[index.index('class="topbar"'):index.index("</header>")]
    assert 'id="composer-reasoning"' not in form and 'id="btn-reasoning"' not in form
    assert 'id="composer-model"' in topbar and 'id="composer-reasoning"' in topbar
    assert 'id="btn-goal"' in dock and 'id="composer-model"' not in dock
    assert 'id="model-picker"' in topbar and 'id="btn-reasoning"' in topbar
    pop = topbar[topbar.index('id="reasoning-pop"'):]
    assert 'id="reasoning-range"' in pop and 'id="reasoning-note"' in pop
    # 핸들러 유지
    app = _js("app.js")
    chat = _js("chat.js")
    assert "bindChatMoreMenu" in app and "closeMoreMenu" in app
    assert 'btnGoal.addEventListener("click"' in chat
    assert 'btnR.addEventListener("click"' in chat
    assert 'exportBtn.addEventListener("click"' in app


# ── F5: 비슷한 스킬 정리 안내 ──────────────────────────────────────────────
def test_f5_similar_skill_cleanup_hint():
    js = _js("skills.js")
    assert "function similarSkillSummary(items)" in js
    assert 'id="skill-dup-note"' in js
    assert "비슷한 이름의 스킬" in js and "정리해 보세요" in js


# ── U1~U7: 문구 순화 ──────────────────────────────────────────────────────
def test_u1_onboarding_and_settings_ai_key_wording():
    onb = _js("onboarding.js")
    settings = _js("settings.js")
    for blob in (onb, settings):
        assert "AI 열쇠" not in blob
        assert "DPAPI" not in blob
    assert "API 키" in onb and "API 키" in settings
    assert "이 PC에만 암호화 저장" in onb
    assert "이 PC에만 암호화 저장" in settings


def test_u2_api_help_plain_terms():
    text = _js("api_help.js")
    for gone in ("DPAPI", "revoke", "rate limit", "HTTP 429", "한도 초과(429)"):
        assert gone not in text, gone
    assert "요청 한도 초과" in text and "짧은 시간 요청 제한" in text and "키를 없애" in text


def test_u3_skills_plain_terms():
    js = _js("skills.js")
    for gone in ("프롬프트 인덱스", "슬러그", "마크다운", "토큰"):
        assert gone not in js, gone
    assert "식별 이름" in js and "AI 사용량" in js


def test_u4_kb_and_settings_no_embedding_jargon():
    kb = _js("kb.js")
    settings = _js("settings.js")
    for gone in ("임베딩", "FTS5", "하이브리드"):
        assert gone not in kb, gone
    assert "단어 + 뜻으로 찾기" in kb and "뜻으로 찾기" in kb
    block = settings[settings.index("내 자료 뜻으로 찾기"):settings.index("set-kb-embed-model")]
    for gone in ("임베딩", "FTS5", "공급자"):
        assert gone not in block, gone


def test_u5_token_wording_separated():
    chat = _js("chat.js")
    memory = _js("memory.js")
    settings = _js("settings.js")
    assert "접속 정보가 만료됐어요. 앱을 다시 열어 주세요." in chat
    assert "토큰이 없어요" not in chat
    assert "토큰" not in memory
    assert "요금이 더 들 수 있어요" in memory
    assert "요금 단위" not in settings
    assert "요금 단위" not in chat
    assert "토큰 (입력 / 출력)" in settings
    assert "토큰 수만 셉니다" in settings


def test_u6_index_plain_copy():
    index = (WEB / "index.html").read_text(encoding="utf-8")
    for gone in ("Markdown .md", "셸 명령", "턴까지", "API 비용", "추론 강도", "여러 턴"):
        assert gone not in index, gone
    assert "글 파일로 저장" in index and "명령 실행 같은 일" in index
    assert "번까지 스스로 이어서" in index and "요금이 평소보다" in index
    assert "생각 깊이" in index


def test_u7_empty_states_have_next_actions():
    memory = _js("memory.js")
    kb = _js("kb.js")
    assert "직접 추가하거나" in memory
    assert "다른 낱말로 다시 검색하거나" in kb
