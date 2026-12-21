"""v0.6.0 파트 A 프론트 — 키 금고 UX · 온보딩 경로 분리 · 멀티 공급자 모델 전환 · 재시도 표시.

정적(문자열/구조) 검증 위주 + 서빙 확인. 브라우저 동작은 같은 규칙을 style.css/JS 헬퍼에서 확인한다.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


def _js(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def _css() -> str:
    return (WEB / "style.css").read_text(encoding="utf-8")


# ── 0. 공통 vault_ux.js + 로드 순서 ─────────────────────────────────────
def test_index_loads_vault_ux_before_screen_scripts(client):
    index = client.get("/").text
    assert '<script src="/vault_ux.js' in index
    # v0.8.0: settings.js 는 첫 화면에서 빼고 설정에 들어갈 때 지연 로드한다.
    assert 'src="/settings.js' not in index
    vault_at = index.index('src="/vault_ux.js')
    for later in ("/chat.js", "/onboarding.js", "/gemini_wizard.js", "/app.js"):
        assert vault_at < index.index(f'src="{later}'), later
    assert client.get("/vault_ux.js").status_code == 200


def test_vault_ux_scramble_lock_and_checkmark_draw(client):
    v = _js("vault_ux.js")
    # 스크램블 잠금: 1.0초 무작위 문자 → ••••••••, 평문 즉시 제거 + type=password/마스킹 span
    assert "SCRAMBLE_MS = 1000" in v
    assert "function randChars" in v
    assert 'input.value = ""' in v
    assert 'setAttribute("type", "password")' in v
    assert 'LOCK_TEXT = "••••••••"' in v
    assert 'className = "vault-mask"' in v
    assert "vault-mask-chars" in v
    # 체크마크 드로우: SVG 원+체크 + stroke-dasharray/offset 애니메이션 + 문구
    assert "vault-check-ring" in v and "vault-check-mark" in v
    assert "<circle" in v and "<path" in v
    assert "내 PC 금고에 안전하게 암호화됐어요" in v
    assert "BroccoliVault" in v and "scrambleLock" in v
    # CSS 애니메이션
    css = _css()
    assert ".vault-check-ring" in css and ".vault-check-mark" in css
    assert "stroke-dasharray" in css and "stroke-dashoffset" in css
    assert "@keyframes vault-ring-draw" in css and "@keyframes vault-check-draw" in css
    assert "stroke-dashoffset: 0" in css


def test_vault_ux_shake_and_hold_to_delete(client):
    v = _js("vault_ux.js")
    css = _css()
    # 오류 흔들림 ±6px / 250ms
    assert "SHAKE_MS = 250" in v
    assert "function shake" in v
    assert "vault-shake" in v
    assert "translateX(-6px)" in css and "translateX(6px)" in css
    assert "vault-shake 250ms" in css
    # Hold to Delete: 2.0초 게이지, 떼면 취소, 마우스/터치/키보드 (v0.6.1에서 2초로 연장)
    assert "HOLD_MS = 2000" in v
    assert "function holdButton" in v
    assert 'className = "hold-fill"' in v
    assert "pointerdown" in v and "pointerup" in v and "pointerleave" in v and "pointercancel" in v
    assert "keydown" in v and "keyup" in v and '" "' in v and '"Enter"' in v
    assert "aria-pressed" in v
    assert ".hold-btn" in css and ".hold-fill" in css and ".hold-btn.holding" in css


def test_three_screens_use_shared_vault_component(client):
    wiz = _js("gemini_wizard.js")
    onb = _js("onboarding.js")
    settings = _js("settings.js")
    for name, text in (("gemini_wizard.js", wiz), ("onboarding.js", onb), ("settings.js", settings)):
        assert "BroccoliVault" in text, name
        assert "scrambleLock" in text, name
        assert "shake" in text, name
    # ① 마법사 키 확인 화면 — 잠금 입력 + 공통 스크램블 + 완료 전 재생
    assert 'id="gq-lock-input"' in wiz and "startLockAnim" in wiz
    assert "Vault().scrambleLock" in wiz and "Vault().shake" in wiz
    # ② 온보딩 우측 BYOK 키 입력 화면
    assert 'id="onb-key-status"' in onb and "lockKey(" in onb and "shakeKeyInput" in onb
    assert "Vault().scrambleLock" in onb and "Vault().shake" in onb
    # ③ 설정 공급자 API 키 입력/저장/삭제 — 삭제는 1초 홀드
    assert 'id="ai-key-status"' in settings
    assert "Vault().holdButton(keyDel" in settings
    assert "Vault().scrambleLock" in settings and "Vault().shake" in settings
    # 두 화면 이상에서 홀드 버튼을 쓴다(키 삭제 + 브라우저 세션 초기화)
    assert "Vault().holdButton(resetBtn" in settings


# ── 1. 온보딩 무료/전체 경로 분리 · 모델 라벨 ─────────────────────────
def test_onboarding_free_and_full_paths(client):
    onb = _js("onboarding.js")
    wiz = _js("gemini_wizard.js")
    settings = _js("settings.js")
    # 좌측 [Google 계정으로 무료 시작] → 마법사에 mode:"free"
    google_block = onb[onb.index("function startGoogle()"):onb.index("function canProceedManual()")]
    assert 'mode: "free"' in google_block
    assert "BroccoliGeminiWizard.open" in google_block
    # 우측 '이미 다른 AI 키가 있어요' 목록에 Google Gemini 항목 명시
    assert '{ id: "gemini", label: "Google Gemini"' in onb
    # 우측 Gemini 키 저장은 set_default:true → 기본 메인 고성능 모델
    assert "payload.set_default = true" in onb
    assert 'def.id === "gemini"' in onb
    # 마법사: quick-setup 에 mode 전달(free/full), 기본 full
    assert 'mode: "full"' in wiz
    assert 'var mode = wiz.mode === "free" ? "free" : "full";' in wiz
    assert "body: { api_key: value, mode: mode }" in wiz
    assert "opts.mode === \"free\"" in wiz
    # 설정 직접 입력: Gemini 키 새 저장/교체 시 set_default:true, 1분 시작은 free·직접 붙여넣기는 full
    assert "payload.set_default = true" in settings
    assert 'window.BroccoliGeminiWizard.open({ manual: false, mode: "free"' in settings
    assert 'window.BroccoliGeminiWizard.open({ manual: true, mode: "full"' in settings
    assert 'if (def.id === "gemini" && (!def.has_key || primaryProvider === "gemini" || !primaryModel)) payload.set_default = true;' in settings


def test_model_labels_and_models_prefix_stripped(client):
    v = _js("vault_ux.js")
    # 중립 라벨 매핑
    for needle in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-carbon", "gemini-4-neon",
                   "gemini-3.1-pro", "빠름 · 추천", "고성능", "유료 키 전용"):
        assert needle in v, needle
    assert "function modelTag" in v and "function modelTagClass" in v and "function modelTagHtml" in v
    assert "function stripModelsPrefix" in v and '"models/"' in v
    assert "function isPaidOnlyModel" in v and "PAID_ONLY_MODELS" in v
    # 표시/저장 경로에서 models/ 접두사 제거 헬퍼 사용
    for name in ("app.js", "settings.js", "onboarding.js", "gemini_wizard.js"):
        text = _js(name)
        assert "stripModels" in text, name
    # 설정 모델 <option> 에 중립 태그 표시
    settings = _js("settings.js")
    assert "function modelOptionText" in settings and "modelOptionText(id)" in settings
    # 모델 선택기 팝오버 각 모델에 태그 배지
    app = _js("app.js")
    assert "modelTagHtml(m.id)" in app


# ── 2. 채팅방 멀티 공급자 모델 전환기 ───────────────────────────────────
def test_model_picker_multi_provider_tabs_and_switch(client):
    app = _js("app.js")
    # 키가 저장된 공급자·URL 연결을 완료한 공급자만 노출 (v0.6.1: 미설정 직접 입력·내 PC 숨김)
    assert "function providersForPicker" in app
    assert "function providerActivated" in app
    assert "p.needs_key === true) return p.has_key === true" in app
    assert "p.needs_key === false) return p.base_url_set === true" in app
    # 상단 탭 + 탭별 모델 로드/로딩/오류/빈 목록
    assert "function renderModelShell" in app and "function selectModelTab" in app
    assert 'role="tablist"' in app and 'role="tab"' in app
    assert 'data-model-provider="' in app and "aria-selected" in app
    assert "function loadProviderModels" in app
    assert 'api("/api/providers/" + encodeURIComponent(providerId) + "/models")' in app
    assert "모델 목록을 불러오는 중…" in app
    assert "모델 목록을 불러오지 못했어요" in app
    assert "모델 목록이 비어 있어요" in app
    # 키보드 좌우 탭 이동
    assert "ArrowRight" in app and "ArrowLeft" in app
    # 선택 시 llm.provider + llm.primary_model 동시 PUT
    pick = app[app.index("function pickModel("):app.index("function bindModelPicker()")]
    assert '"llm.provider": providerId' in pick
    assert '"llm.primary_model": { provider: providerId, model: model }' in pick
    assert "updateModelPicker()" in pick and "toast(" in pick


# ── 3. 재시도 SSE 실시간 표시 ─────────────────────────────────────────
def test_chat_retry_event_updates_status_and_error_path(client):
    chat = _js("chat.js")
    assert 'var EVENT_TYPES = ["retry",' in chat
    assert 'type === "retry"' in chat
    assert "setLive(\"retry\", retryText)" in chat
    assert 'data.text' in chat and "서버가 혼잡해 다시 연결하는 중이에요" in chat
    # 다음 step/token/message/done/error 가 기존 상태 전환으로 문구를 정리한다
    assert 'setLive("tool", liveStateForTool' in chat
    assert 'setLive("writing", "답변 작성 중…")' in chat
    assert '} else if (type === "message") {' in chat and "clearLive();" in chat
    assert '} else if (type === "done") {' in chat
    assert '} else if (type === "error") {' in chat and "hideTyping();" in chat
    # 최종 실패 말풍선은 백엔드 한국어 메시지를 그대로 표시
    assert 'appendNote("문제가 생겼어요: " + (data.message || ""), "error")' in chat
    # 무료 연결 경로는 마법사에 free 모드 전달
    assert 'mode: "free"' in chat


def test_css_v060_components_present(client):
    css = _css()
    for cls in (".vault-mask", ".vault-mask-chars", ".vault-check", ".vault-ok-msg",
                ".vault-status-line", ".vault-shake", ".hold-btn", ".hold-fill",
                ".model-tabs", ".model-tab", ".model-tag", ".model-tag.recommended",
                ".model-tag.high", ".model-tag.paid"):
        assert cls in css, cls
    # 모델 항목 태그 배지가 이름과 함께 배치된다
    assert ".model-tag.recommended" in css and "var(--green-soft)" in css
    assert ".model-tag.paid" in css and "var(--orange-soft)" in css
    assert not re.search(r"@media \(max-width", css)
