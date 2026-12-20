"""v0.7.0 파트 C1~C3 — 진행률 바 · 「내 자료」 화면 정리 · Press Scale/Spring 모션 정적 계약 검증."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


def _read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


def _css() -> str:
    return _read("style.css")


# ── C1. 입력창 위 실시간 진행률 바 ─────────────────────────────────────────
def test_progress_bar_markup_sits_inside_composer_above_queue_bar(client):
    index = client.get("/").text
    composer_at = index.index('<form class="composer" id="composer"')
    form_end = index.index("</form>", composer_at)
    queue_at = index.index('<div class="queue-bar" id="queue-bar" hidden></div>')
    bar_at = index.index('<div class="progress-bar" id="progress-bar" hidden></div>')
    assert composer_at < queue_at < bar_at < form_end
    assert index.count('id="progress-bar"') == 1
    # 대기열 바는 그대로 유지(중복/제거 없음)
    assert index.count('id="queue-bar"') == 1


def test_progress_bar_script_uses_step_events_max_steps_and_format():
    js = _read("chat.js")
    for needle in (
        "progressState", "function progressOnStepStart(runId, data)", "function progressOnStep(runId, data)",
        "function renderProgress()", "function hideProgress(animate)", "function syncProgressSpace(visible, bar)",
        "function setProgressRun(runId, planTotal)", "PROGRESS_DEFAULT_MAX = 60",
        'progressOnStepStart(runId, data);', 'progressOnStep(runId, data);',
        'aria-expanded="', 'aria-controls="progress-list"', 'class="progress-list" id="progress-list"',
        "progressState.open = !progressState.open;",
        'progress-bar', 'progress-inner', 'progress-head', 'progress-text', 'progress-track', 'progress-fill',
        'data.tool', 'data.summary', 'data.step_no',
        'res && res.plan_total', 'setProgressRun(res.run_id, res && res.plan_total)',
        'progressState.done = Math.max(1, no + 1);',
        'function progressPlanOf(value)',
        'Math.max(0, Math.min(100, Math.round(done / plan * 100)))',
        'done + "/" + plan + " · " + pct + "%"',
        '("실행 중 · " + Math.max(1, done) + "단계")',
        'class="progress-fill indeterminate"',
        'body.classList.add("has-progress")', 'body.classList.remove("has-progress")',
        'setProperty("--progress-bar-h"', 'removeProperty("--progress-bar-h")',
        "getBoundingClientRect().height",
        'resetProgress()', 'setProgressRun(res.run_id',
    ):
        assert needle in js, needle
    # 핸들러 연결: step_start / step 이벤트에서 진행률 갱신
    assert 'type === "step_start"' in js and 'type === "step"' in js
    start_branch = js[js.index('} else if (type === "step_start") {'):]
    start_branch = start_branch[:start_branch.index('} else if (type === "step") {')]
    assert "progressOnStepStart(runId, data);" in start_branch
    step_branch = js[js.index('} else if (type === "step") {'):]
    step_branch = step_branch[:step_branch.index('setLive("think", "생각 중…");')]
    assert "progressOnStep(runId, data);" in step_branch
    # 완료 시 자동 접힘+숨김, 취소/오류는 즉시 숨김, 실행 시작 시 초기화
    finish = js[js.index("function finishRun(status, runId, isCron)"):]
    finish = finish[:finish.index("dropApprovalNotices(runId);")]
    assert 'hideProgress(status === "completed");' in finish
    assert "resetProgress();" in js
    hide = js[js.index("function hideProgress(animate)"):]
    hide = hide[:hide.index("/* ── 보내기·중지")]
    assert "progressState.open = false;" in hide
    assert "progressState.hideTimer = setTimeout(finish, 180);" in hide
    assert "bar.hidden = true;" in hide and 'bar.innerHTML = "";' in hide
    # 진행률 바는 대화 화면에서만 — 화면 전환 시 숨김
    app = _read("app.js")
    seg = app[app.index('var progressBar = document.getElementById("progress-bar");'):][:420]
    assert 'if (progressBar && name !== "chat")' in seg
    assert "progressBar.hidden = true;" in seg
    assert 'document.body.classList.remove("has-progress");' in seg
    assert 'document.documentElement.style.removeProperty("--progress-bar-h");' in seg


def test_progress_bar_style_stacks_with_queue_and_fits_narrow():
    css = _css()
    tokens = _read("tokens.css")
    assert "--progress-gap: 6px;" in tokens
    assert "--progress-bar-h: 32px;" in tokens
    block = css[css.index("/* ══ v0.7.0 파트 C1"):css.index("/* ══ v0.7.0 파트 C2")]
    assert ".progress-bar { position: absolute; left: 0; right: 0; bottom: calc(100% + var(--queue-gap)); z-index: 7; pointer-events: none; }" in block
    # 대기열 바와 함께 뜨면 대기열 위에 쌓인다
    assert "body.has-queue .progress-bar { bottom: calc(100% + var(--queue-gap) + var(--queue-bar-h) + var(--progress-gap)); }" in block
    # 한 줄 바(≈32px)·표준 표면·긴 요약은 말줄임
    assert "background: var(--bg-cell)" in block and "border: 1px solid var(--separator, var(--hairline))" in block
    assert ".progress-head { display: flex;" in block and "min-height: 22px;" in block
    assert "text-overflow: ellipsis;" in block and "white-space: nowrap;" in block and "min-width: 0;" in block
    assert "overflow-wrap" in block or "min-width: 0" in block
    # 펼친 목록은 위로 자라고 스크롤
    assert ".progress-list {" in block and "max-height: 34vh;" in block and "overflow-y: auto;" in block
    # 여백·토스트·팝오버가 바 높이를 비켜 간다(대기열과 겹치지 않음)
    for needle in (
        "body.has-progress .view { padding-bottom: calc(var(--bottom-clear) + var(--queue-gap) + var(--progress-bar-h)); }",
        "body.has-queue.has-progress .view { padding-bottom: calc(var(--bottom-clear) + var(--queue-gap) + var(--queue-bar-h) + var(--progress-gap) + var(--progress-bar-h)); }",
        "body.has-progress .toast { bottom: calc(var(--bottom-dock-h) + var(--queue-gap) + var(--progress-bar-h) + 12px); }",
        "body.has-queue.has-progress .toast { bottom: calc(var(--bottom-dock-h) + var(--queue-gap) + var(--queue-bar-h) + var(--progress-gap) + var(--progress-bar-h) + 12px); }",
    ):
        assert needle in block, needle
    # 좁은 창(390px)에서 가로 넘침 방지 — 바는 입력창 폭 100%, 목록 항목은 줄어들 수 있다
    assert ".progress-inner { pointer-events: auto; position: relative; width: 100%;" in block
    assert ".progress-item { display: flex; align-items: center; gap: 8px; min-width: 0;" in block
    assert "overflow-x" not in block


# ── C2. 「내 자료」 화면 정리 ──────────────────────────────────────────────
def test_kb_normal_view_has_no_embedding_controls_but_dev_settings_do():
    kb = _read("kb.js")
    settings = _read("settings.js")
    # 평소 내 자료 화면에는 뜻 찾기(임베딩) 조작 UI 가 없다 — 짧은 안내 한 줄만
    for gone in ("kb-embed", "set-kb-embed", "kb.embedding", "임베딩", "FTS5", "하이브리드", 'type="checkbox"'):
        assert gone not in kb, gone
    assert "설정 › 개발자 모드" in kb and "뜻으로 찾기" in kb
    # 개발자 모드 설정에는 그대로 존재
    for needle in ('data-mode="dev"><span class="field-label">내 자료 뜻으로 찾기',
                   'id="set-kb-embed"', 'id="set-kb-embed-model"', 'id="set-kb-embed-save"',
                   '"kb.embedding_enabled"', '"kb.embedding_model"'):
        assert needle in settings, needle
    at = settings.index("내 자료 뜻으로 찾기")
    assert settings.rfind('data-mode="dev"', 0, at) > 0


def test_kb_folder_add_button_prominent_and_titles_readable():
    kb = _read("kb.js")
    css = _css()
    # 상단·빈 상태에 primary [자료 폴더 추가] 버튼 + 기존 폴더 찾기 유지
    assert 'class="btn primary kb-add-top" id="kb-add-top" type="button" data-kb-add-top' in kb
    assert '자료 폴더 추가</button>' in kb
    assert 'class="btn primary kb-empty-add"' in kb and "data-kb-add-top" in kb
    assert 'id="kb-browse"' in kb and "폴더 찾기" in kb and "H.chooseFolder" in kb
    assert "function chooseAndAdd()" in kb and "function addFolder(path, alias)" in kb
    # 소스 카드 제목/경로 분리 + 검색 결과 제목 클래스
    assert 'class="kb-source-head"' in kb and 'class="kb-source-name"' in kb
    assert 'class="kb-source-path meta-line"' in kb and 'class="kb-source-stats meta-line"' in kb
    assert 'class="kb-hit-title"' in kb
    # 문서 제목 가독성 CSS
    block = css[css.index("/* ══ v0.7.0 파트 C2"):css.index("/* ══ v0.7.0 파트 C3")]
    assert ".kb-source-name {" in block
    name_rule = block[block.index(".kb-source-name {"):]
    name_rule = name_rule[:name_rule.index("}")]
    assert "font-size: var(--text-headline);" in name_rule and "font-weight: 700;" in name_rule
    assert "line-height: 1.4;" in name_rule and "-webkit-line-clamp: 2;" in name_rule
    assert "overflow-wrap: anywhere;" in name_rule
    path_rule = block[block.index(".kb-source-path {"):]
    path_rule = path_rule[:path_rule.index("}")]
    assert "word-break: break-all;" in path_rule
    assert ".kb-add-top {" in block and "min-height: 38px;" in block
    assert ".kb-add-row { flex-wrap: wrap; }" in block


# ── C3. Press Scale · Spring 모션 ─────────────────────────────────────────
def test_press_scale_rules_use_096_097_and_120ms_with_reduced_motion_guard():
    css = _css()
    # 기본 .btn · 주요 버튼(Press Scale) — 120ms transform, :active:not(:disabled) 로 비활성 제외
    assert "transform 120ms var(--ease-motion)" in css
    assert ".btn:active:not(:disabled) { transform: scale(0.97); }" in css
    block = css[css.index("/* ══ v0.7.0 파트 C3"):css.index("/* ══ v0.6.0 파트 B")]
    assert ".btn.primary:active:not(:disabled)," in block
    assert ".btn.solid:active:not(:disabled)," in block
    assert ".composer .send-btn:active:not(:disabled)," in block
    assert ".approval-card .btn.primary:active:not(:disabled) { transform: scale(0.96); }" in block
    assert ".btn.primary, .btn.solid, .composer .send-btn, .approval-card .btn.primary {" in block
    assert "transform 120ms var(--ease-motion)" in block
    # 비활성 버튼에는 적용되지 않는다
    assert ":active:not(:disabled)" in block and ":active:disabled" not in block
    # 모션 축소: 눌림 변형을 끈다
    reduced = block[block.index("@media (prefers-reduced-motion: reduce)"):]
    assert "transform: none;" in reduced


def test_spring_entrance_keyframes_220ms_on_modal_and_popovers():
    css = _css()
    block = css[css.index("/* ══ v0.7.0 파트 C3"):css.index("/* ══ v0.6.0 파트 B")]
    assert "@keyframes spring-pop {" in block
    kf = block[block.index("@keyframes spring-pop {"):block.index(".bc-modal-card {")]
    assert "scale(0.96)" in kf and "scale(1.01)" in kf and "scale(1)" in kf
    assert "opacity: 0" in kf and "opacity: 1" in kf
    assert ".bc-modal-card { transform-origin: center; animation: spring-pop 220ms var(--ease-motion) both; }" in block
    for sel in (".quick-pop", ".model-menu", ".reasoning-pop", ".attach-chips", ".chat-more-menu", ".goal-box"):
        assert sel in block, sel
    assert ".quick-pop, .model-menu, .reasoning-pop, .attach-chips, .chat-more-menu, .goal-box {" in block
    assert "animation: spring-pop 220ms var(--ease-motion) both;" in block
    # 튐은 1% 이하로 절제, 모션 축소에서는 애니메이션 제거
    reduced = block[block.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".bc-modal-card, .quick-pop, .model-menu, .reasoning-pop, .attach-chips, .chat-more-menu, .goal-box { animation: none !important; }" in reduced


def test_v070_motion_rules_do_not_break_v060_motion_contract():
    css = _css()
    tail = css[css.index("v0.6.0 파트 B — 채팅·알림 마이크로 인터랙션"):]
    # v0.6.0 검사 범위에는 v0.7.0 규칙이 섞이지 않는다(기존 계약 유지)
    assert ".send-btn" not in tail and "@keyframes spring-pop" not in tail
