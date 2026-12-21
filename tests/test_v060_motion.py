"""v0.6.0 파트 B — 채팅·알림 마이크로 인터랙션 정적/구조 검증.

대상: Shimmer 대기 문구 · 텍스트 상태 스왑 · 토스트 스택 · 삭제 접힘 · 입력 디졸브 ·
      300ms 이하·표준 easing·prefers-reduced-motion 원칙.
브라우저 동작은 motion.js/vault_ux.js 헬퍼와 style.css 규칙으로 확인한다.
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


def _tokens() -> str:
    return (WEB / "tokens.css").read_text(encoding="utf-8")


def _motion_css() -> str:
    css = _css()
    return css[css.index("v0.6.0 파트 B — 채팅·알림 마이크로 인터랙션"):]


# ── 0. 로드 순서 · 토스트 스택 마크업 ─────────────────────────────────────
def test_index_loads_motion_js_before_screen_scripts(client):
    r = client.get("/motion.js")
    assert r.status_code == 200
    index = client.get("/").text
    assert '<script src="/motion.js' in index
    # v0.8.0: settings.js 는 첫 화면에서 빼고 설정에 들어갈 때 지연 로드한다.
    assert 'src="/settings.js' not in index
    motion_at = index.index('src="/motion.js')
    for later in ("/vault_ux.js", "/chat.js", "/memory.js", "/cron.js", "/onboarding.js", "/gemini_wizard.js", "/app.js"):
        assert motion_at < index.index(f'src="{later}'), later
    assert "window.BroccoliMotion" in r.text


def test_toast_stack_markup_is_accessible(client):
    index = client.get("/").text
    m = re.search(r'<div[^>]*id="toast"[^>]*>', index)
    assert m, "toast stack element"
    tag = m.group(0)
    assert 'role="status"' in tag
    assert 'aria-live="polite"' in tag
    assert 'aria-atomic="false"' in tag


# ── 1. Shimmer text ──────────────────────────────────────────────────────
def test_shimmer_text_css_and_chat_status_wiring(client):
    css = _css()
    motion_css = _motion_css()
    assert ".shimmer-text" in motion_css
    block = motion_css[motion_css.index(".shimmer-text {"):]
    block = block[:block.index("}")]
    assert "linear-gradient" in block
    assert "background-clip: text" in block and "-webkit-background-clip: text" in block
    assert "animation: shimmer-sweep" in block
    assert "@keyframes shimmer-sweep" in motion_css
    sweep = motion_css[motion_css.index("@keyframes shimmer-sweep"):][:240]
    # 왼쪽 → 오른쪽으로 흐르는 방향(음수 → 양수 background-position)
    assert "background-position: -200% 0" in sweep and "background-position: 200% 0" in sweep

    chat = _js("chat.js")
    assert 'id="run-typing-label" class="shimmer-text"' in chat
    # 기존 상태 업데이트(setLive/renderLive/showTyping/retry)는 그대로 텍스트만 바꾼다
    assert "function renderLive" in chat and "labelEl.textContent = live.label" in chat
    assert "function setLive(state, label)" in chat
    assert 'setLive("retry", retryText)' in chat
    assert "function showTyping()" in chat
    # 모델 목록 로딩 문구에도 같은 shimmer 클래스
    assert '<span class="shimmer-text">모델 목록을 불러오는 중…</span>' in _js("app.js")

    # 모션 축소 시 정적 색(애니메이션 없음)
    reduced = motion_css[motion_css.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".shimmer-text" in reduced
    assert "animation: none !important" in reduced
    assert "background-image: none" in reduced
    assert "-webkit-text-fill-color: currentColor" in reduced


# ── 2. Text state swaps ─────────────────────────────────────────────────
def test_text_state_swap_helper_and_css(client):
    motion = _js("motion.js")
    assert "var SWAP_MS = 200;" in motion
    assert "function swapText(" in motion and "function swapButtonText(" in motion
    assert '"text-swap-out"' in motion and '"text-swap-in"' in motion
    assert "prefers-reduced-motion: reduce" in motion
    # 키 저장/연결 버튼 공통 헬퍼는 vault_ux.js
    vault = _js("vault_ux.js")
    assert "var SWAP_MS = 200;" in vault
    assert "function setButtonState(" in vault and "function swapText(" in vault
    assert "M.swapButtonText(btn, label, opts)" in vault
    assert "setButtonState: setButtonState" in vault and "swapText: swapText" in vault

    css = _css()
    motion_css = _motion_css()
    assert ".motion-label { display: inline-block; }" in motion_css
    assert ".text-swap-out { animation: text-swap-out 100ms var(--ease-motion) both; }" in motion_css
    assert ".text-swap-in { animation: text-swap-in 100ms var(--ease-motion) both; }" in motion_css
    assert "@keyframes text-swap-out" in motion_css and "@keyframes text-swap-in" in motion_css
    assert "translateY(-4px)" in motion_css and "translateY(4px)" in motion_css
    assert "--ease-motion: cubic-bezier(0.2, 0.8, 0.2, 1);" in _tokens()
    assert "text-swap-out, .text-swap-in" in motion_css[motion_css.index("@media (prefers-reduced-motion: reduce)"):]


def test_three_vault_screens_use_shared_button_swap(client):
    settings = _js("settings.js")
    onb = _js("onboarding.js")
    wiz = _js("gemini_wizard.js")

    # ① 설정 — 키 저장: 저장 → 확인 중… → 완료, 실패 시 복구
    assert 'Vault().setButtonState(keySave, "확인 중…")' in settings
    assert 'Vault().setButtonState(keySave, "완료")' in settings
    assert 'Vault().setButtonState(keySave, "키 저장")' in settings
    assert "keySave.disabled = true;" in settings and "keySave.disabled = false;" in settings

    # ② 온보딩 우측 BYOK — 다음 → 확인 중… → 시작하기/완료
    assert "function setNextLabel(btn, text)" in onb
    assert "Vault().setButtonState(btn, text)" in onb
    assert 'setNextLabel(btn, ob.busy ? "확인 중…" : "다음")' in onb
    assert 'Vault().setButtonState(btn, "완료").then(goFinish)' in onb
    assert "btn.disabled = ob.busy || !canProceedManual();" in onb

    # ③ Gemini 마법사 — 이 키로 연결 → 확인 중… (버튼 비활성 유지)
    assert "function connect(key, btn)" in wiz
    assert 'Vault().setButtonState(btn, "확인 중…")' in wiz
    assert "btn.disabled = true;" in wiz
    assert 'connect(wiz.detected, el.querySelector("#gq-use-detected"))' in wiz
    assert 'connect(value, el.querySelector("#gq-manual-go"))' in wiz
    # 연결 확인 중 문구에도 shimmer
    assert 'class="shimmer-text">연결 확인 중…</span>' in wiz


# ── 3. Toast stack ───────────────────────────────────────────────────────
def test_toast_stack_helper_and_css(client):
    motion = _js("motion.js")
    assert "var TOAST_MS = 2600;" in motion
    assert "var TOAST_MAX = 3;" in motion
    assert "function toast(text, opts)" in motion
    assert 'className = "toast-item"' in motion
    assert "mouseenter" in motion and "mouseleave" in motion
    assert "state.paused" in motion
    assert "items.length - TOAST_MAX" in motion

    # app.js : 기존 toast(text) 호출 API 유지, 공통 스택으로 위임
    app = _js("app.js")
    assert "function toast(text, opts)" in app
    assert "window.BroccoliMotion.toast(text, opts)" in app
    assert "toast: toast," in app

    css = _css()
    toast = css[css.index("/* ── 토스트"):]
    toast = toast[:toast.index("@supports not (")]  # v0.8.0: 주석 마커 대신 CSS 규칙으로 토스트 구역을 끊는다
    assert ".toast {" in toast and "position: fixed" in toast and "translateX(-50%)" in toast
    assert ".toast-item {" in toast
    # 겹침 간격(음수 margin) + 호버 시 펼침
    assert ".toast .toast-item + .toast-item { margin-top: -30px; }" in toast
    assert ".toast:hover .toast-item + .toast-item" in toast
    assert "margin-top: 6px" in toast
    assert ".toast-item.show" in toast and ".toast-item.leaving" in toast
    # 기존 대기열 토스트 위치 보정 규칙 유지
    assert "body.has-queue .toast { bottom: calc(var(--bottom-dock-h) + var(--queue-gap) + var(--queue-bar-h) + 12px); }" in css


# ── 4. Delete collapse ───────────────────────────────────────────────────
def test_delete_collapse_helper_and_list_wiring(client):
    motion = _js("motion.js")
    assert "var COLLAPSE_MS = 250;" in motion
    assert "function collapse(el, opts)" in motion
    assert "getBoundingClientRect" in motion
    assert 'style.height = "0px"' in motion and 'style.opacity = "0"' in motion
    assert "is-collapsing" in motion
    # 모션 축소 시 즉시 제거(전환 없이 done)
    assert "if (reducedMotion() || ms === 0) { done(); return; }" in motion

    motion_css = _motion_css()
    assert ".is-collapsing" in motion_css
    blk = motion_css[motion_css.index(".is-collapsing {"):]
    blk = blk[:blk.index("}")]
    assert "transition: height var(--dur-collapse)" in blk and "opacity var(--dur-collapse)" in blk
    assert "transition: none !important" in motion_css[motion_css.index("@media (prefers-reduced-motion: reduce)"):]

    app = _js("app.js")
    assert 'document.querySelectorAll("#session-list .session-item")' in app
    assert "window.BroccoliMotion.collapse(row)" in app
    # 삭제 API 실패 시 목록/항목은 그대로 — catch 는 토스트만
    del_fn = app[app.index("async function deleteSession("):app.index("/* ── v0.4.0: 윈도우 토스트 클릭")]
    assert ".catch(function (err) { toast(errText(err," in del_fn

    for name, needle in (
        ("memory.js", "collapse(row).then(function () { reload(); })"),
        ("kb.js", "collapse(panel).then(function () { loadSources(); })"),
        ("cron.js", "collapse(card).then(function () { return load(root); })"),
        ("skills.js", "window.BroccoliMotion.collapse(row).then(after)"),
    ):
        text = _js(name)
        assert "window.BroccoliMotion.collapse" in text or "window.BroccoliMotion && window.BroccoliMotion.collapse" in text, name
        assert needle in text, name
        assert ".catch(function (err)" in text and "toast(err.message)" in text, name


# ── 5. Input clear with dissolve ────────────────────────────────────────
def test_input_clear_dissolve_and_send_button_untouched(client):
    motion = _js("motion.js")
    assert "var DISSOLVE_MS = 150;" in motion
    assert "function dissolveClear(input, onClear, opts)" in motion
    assert "input.classList.add(\"input-dissolving\")" in motion
    assert "document.activeElement === input" in motion and "input.focus()" in motion

    motion_css = _motion_css()
    assert ".input-dissolving" in motion_css
    assert "@keyframes input-dissolve" in motion_css
    kf = motion_css[motion_css.index("@keyframes input-dissolve"):][:240]
    assert "filter: blur(2px)" in kf and "opacity: 0" in kf
    assert "animation: input-dissolve var(--dur-dissolve)" in motion_css
    assert "--dur-dissolve: 0.15s;" in _tokens()

    chat = _js("chat.js")
    seg = chat[chat.index('btn.id === "paste-clear"'):]
    seg = seg[:seg.index("),\n    /* 붙여넣기") if "),\n    /* 붙여넣기" in seg else 1200]
    assert "window.BroccoliMotion.dissolveClear(inp, finishClear)" in chat
    finish = chat[chat.index("var finishClear = function ()"):]
    finish = finish[:finish.index("};")]
    assert 'inp.value = ""' in finish
    assert "resetPasteState()" in finish and "updateComposer()" in finish and "inp.focus()" in finish

    # 자주 누르는 SEND 버튼에는 새 과한 모션을 넣지 않는다
    new_css = _motion_css()
    assert ".send-btn" not in new_css and ".btn-send" not in new_css


# ── 6. 모션 기본 원칙 · 300ms 이하 · 모션 축소 ──────────────────────────
def test_motion_principles_tokens_and_durations(client):
    tokens = _tokens()
    assert "--ease: cubic-bezier(0.2, 0.8, 0.2, 1);" in tokens
    assert "--ease-motion: cubic-bezier(0.2, 0.8, 0.2, 1);" in tokens
    assert "--dur-base: 0.3s;" in tokens

    vars_ = {
        "swap": re.search(r"--dur-swap:\s*([0-9.]+)s;", tokens),
        "collapse": re.search(r"--dur-collapse:\s*([0-9.]+)s;", tokens),
        "dissolve": re.search(r"--dur-dissolve:\s*([0-9.]+)s;", tokens),
        "toast": re.search(r"--dur-toast:\s*([0-9.]+)s;", tokens),
    }
    for name, m in vars_.items():
        assert m, name
        assert float(m.group(1)) <= 0.3, (name, m.group(1))

    motion = _js("motion.js")
    for const in ("SWAP_MS = 200", "COLLAPSE_MS = 250", "DISSOLVE_MS = 150", "TOAST_LEAVE_MS = 180"):
        assert const in motion, const
    for name, val in re.findall(r"var (SWAP_MS|COLLAPSE_MS|DISSOLVE_MS|TOAST_LEAVE_MS) = (\d+);", motion):
        assert int(val) <= 300, (name, val)

    # 새로 만든 전환 CSS 의 ms 리터럴은 전부 300ms 이하
    motion_css = _motion_css()
    css_durations = [int(x) for x in re.findall(r"(?:animation|transition)[^;{}]*?(\d+)ms", motion_css)]
    assert css_durations, "new motion CSS durations"
    assert all(ms <= 300 for ms in css_durations), css_durations


def test_reduced_motion_rules_cover_all_new_motion(client):
    motion = _js("motion.js")
    assert "prefers-reduced-motion: reduce" in motion
    assert "function reducedMotion()" in motion
    # swapText / collapse / dissolveClear 모두 즉시 처리 경로
    swap_fn = motion[motion.index("function swapText("):motion.index("/* 버튼 안에 라벨 span")]
    assert "if (reducedMotion()" in swap_fn
    collapse_fn = motion[motion.index("function collapse("):motion.index("/* ── 5) 입력 비우기")]
    assert "if (reducedMotion() || ms === 0) { done(); return; }" in collapse_fn
    dissolve_fn = motion[motion.index("function dissolveClear("):motion.index("/* ── 3) 토스트 스택")]
    assert "if (reducedMotion() || !input.classList || ms === 0) { apply(); return; }" in dissolve_fn
    # toast 도 dismiss 는 즉시 제거
    assert "if (reducedMotion()) {\n        if (item.parentNode) item.parentNode.removeChild(item);" in motion

    motion_css = _motion_css()
    reduced = motion_css[motion_css.index("@media (prefers-reduced-motion: reduce)"):]
    for sel in (".shimmer-text", ".text-swap-out", ".text-swap-in", ".input-dissolving", ".is-collapsing", ".toast-item"):
        assert sel in reduced, sel
