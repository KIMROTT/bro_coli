"""M4-6: 설정 홈 = 세부 설정 목록(카테고리) + 항목별 설정 팝업 · 개발자 고급 값 정리 · 시작 마법사 모드 선택."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


def test_m46_settings_home_is_category_list_with_popup_editor(client):
    js = client.get("/settings.js").text
    for needle in [
        "var SETTINGS_CATEGORIES = [", "function openSettingsCategory(root, catId)",
        "function closeSettingsCategory(root, restoreFocus)", 'id="settings-cat-list"',
        "settings-cat-card", 'id="settings-cat-count"', 'id="settings-cat-hint"',
        'id="settings-modal-root"', 'id="settings-modal-body"', 'role="dialog" aria-modal="true"',
        'id="settings-modal-close"', 'aria-label="설정 팝업 닫기"',
        'id="settings-sections-store" hidden',
        "settingsModalState.lastFocus", "document.addEventListener(\"keydown\", settingsModalState.keyHandler, true)",
        "e.key === \"Escape\"", "e.key === \"Tab\"", "modalRoot.addEventListener(\"mousedown\"",
    ]:
        assert needle in js, needle
    # 분류 수는 SETTINGS_CATEGORIES 길이에서 계산해 표시한다
    general = re.findall(r'\{ id: "([a-z0-9-]+)", mode: "simple"', js)
    dev = re.findall(r'\{ id: "([a-z0-9-]+)", mode: "dev"', js)
    assert general == ["usage", "ai", "soul", "voice", "behavior", "browser", "quick", "safety", "backup", "advanced"], general
    assert dev == ["keys", "mcp", "m34", "m37", "m37b", "dev-extra"], dev
    # 16개 카테고리의 노드 선택자가 모두 실제 설정 DOM 에 존재한다
    nodes = re.findall(r'nodes: \[([^\]]+)\]', js)
    assert len(nodes) == 16
    selectors = [m for group in nodes for m in re.findall(r'"#([a-z0-9-]+)"', group)]
    for sel in selectors:
        assert f'id="{sel}"' in js, sel
    # 설정 홈 설명·문구
    assert "세부 설정 목록" in js and "항목을 누르면 팝업에서 바꾸고 저장할 수 있어요" in js
    assert "settings-cat-grid" in js and "settings-cat-title" in js and "settings-cat-desc" in js
    # 모드에 따라 카테고리 카드 수/안내가 바뀐다
    assert 'root.querySelectorAll(".settings-cat-card")' in js
    assert 'countEl.textContent = shown + "개 분류";' in js
    assert '"일반 설정 " + simpleCats + "개 분류와 개발자 전용 " + devCats + "개 분류' in js
    assert "7개 분류" not in js.replace("settings-cat-count", "")
    # 카테고리 클릭 → openSettingsCategory(root, data-cat-id)
    assert 'btn.addEventListener("click", function () { openSettingsCategory(root, btn.getAttribute("data-cat-id")); });' in js
    # 설정 팝업은 root 내부에 있어 기존 paint* 함수(root.querySelector)가 그대로 동작한다
    assert "'  <div class=\"modal-root settings-modal-root\" id=\"settings-modal-root\" hidden>'," in js
    assert "body.appendChild(el)" in js and "store.appendChild(el)" in js


def test_m46_developer_extra_clean_accordion_with_search(client):
    js = client.get("/settings.js").text
    for needle in [
        "function renderDevExtra(root, snap)", "var DEV_GROUP_DESCS = {",
        'class="dev-extra-panel"', 'id="dev-extra-search"', 'id="dev-extra-save"',
        'class="dev-group-card"', 'class="dev-group-main"', 'class="dev-group-title"',
        'class="dev-group-desc"', 'class="dev-group-count"', 'class="dev-group-body"',
        'class="dev-row', 'class="dev-row-info"', 'class="dev-row-label"', 'class="dev-row-control"',
        'class="dev-hint"', 'id="dev-extra-empty"', "function applyFilter()",
        "row.hidden = !hit;", "if (q && matches) d.open = true;",
        "syncBoolLabels", "cache.devDirty", "그룹을 펼쳐 고치고 [변경 저장]을 누르면 바꾼 항목만 저장돼요.",
    ]:
        assert needle in js, needle
    for group in [
        "에이전트 · 실행 안전", "작업별 보조 모델 (JSON)", "대화 압축 · 스트리밍",
        "도구 루프 가드 · 출력 상한", "세션 · 큐레이터(스킬·기억 정리)", "로깅 · 진단 · 내부 상태",
    ]:
        assert f'"{group}"' in js, group
    # 42개 키 + 내부 상태 메타데이터는 그대로 유지
    assert js.count('key: "') >= 43
    css = client.get("/style.css").text
    for cls in (".dev-extra-panel", ".dev-group-card", ".dev-group-body", ".dev-row", ".dev-row-control",
                ".dev-hint", ".dev-extra-tools", ".dev-empty"):
        assert cls in css, cls
    # 예전 지저분한 한 판 그리드 의존 제거(마크업에서 dev-grid 미사용)
    assert 'class="dev-grid"' not in js


def test_m46_onboarding_introduces_and_selects_mode(client):
    """v0.5.5: 온보딩 다이어트 — Google 무료 시작 중심 단일 화면, 모드·말투·폴더·저장 방식은 기본값 자동 세팅 후 설정에 위임."""
    onb = client.get("/onboarding.js").text
    for needle in [
        "Google 계정으로 무료 시작", "이미 다른 API 키가 있어요", "나중에 할게요",
        'id="onb-google-start"', 'id="onb-next"', "시작하기", "다음",
        # 기본값 자동 세팅 + 설정 위임
        '"ui.mode": "simple"', 'theme: "system"', "skill_save_mode: \"auto\"", "memory_save_mode: \"auto\"",
        "onboarding_done: true", "설정에서 언제든 바꿀 수 있어요",
        # 모달 위 모달 금지 — 온보딩을 닫고 연결 마법사만 연다
        "close();", "BroccoliGeminiWizard.open", "onCancel", "onDone",
        # 직접 입력: 키 미입력 시 [다음] 비활성화 + 연결 확인·모델 자동 선택
        "function syncNextState()", "btn.disabled = ob.busy || !canProceedManual()",
        "/api/providers/", "/api/soul/preset", "/test", "/models",
        # 스마트 모드 안내 문구(실제 동작과 일치)
        "읽기·정리는 바로", "새로 쓰거나 삭제·외부 전송은 먼저 확인해요",
        # API 키 도우미(설명 모달)는 보조 경로에 유지
        "API 키 발급, 어렵지 않아요", 'id="onb-api-guide-box"', 'id="onb-api-guide-open"',
        "API 키 발급 가이드", "openApiHelp(ob.provider)",
    ]:
        assert needle in onb, needle
    # 6단계 마법사 잔재(단계 번호 충돌·스텝 도트 6개)가 남아 있지 않다
    for gone in ("1단계 ·", "2단계 ·", "3단계 ·", "4단계 ·", "5단계 ·", "6단계 ·", "i <= 6",
                 "stepMode", "stepAI", "stepModel", "stepSoul", "stepLang", "stepSave", "/api/onboarding/data-dir"):
        assert gone not in onb, gone
    import re as _re
    assert _re.findall(r"\bstep[1-6]\(\)", onb) == []
    css = client.get("/style.css").text
    for cls in (".onb-hero", ".onb-hero-title", ".onb-smart-note",
                ".onb-api-guide-box", ".onb-api-guide-text"):
        assert cls in css, cls
    # 설정 토글 색상은 클래스로 즉시 반영(:checked 스타일 지연 제거)
    sjs = client.get("/settings.js").text
    assert 'sw.classList.toggle("is-on", devToggle.checked)' in sjs
    assert 'sw.classList.toggle("is-on", dev)' in sjs
    assert ".dev-switch.is-on .dev-switch-track" in css and "transition: none;" in css


def test_m47_count_alignment_popup_stack_fonts_and_guide_box(client):
    css = client.get("/style.css").text
    js = client.get("/settings.js").text
    # 개수 배지('N개')가 모든 그룹에서 같은 위치·같은 폭으로 정렬된다(제목 길이와 무관)
    assert "grid-template-columns: minmax(0, 1fr) 64px 16px;" in css
    assert ".dev-group-count { width: 100%; box-sizing: border-box;" in css
    assert "text-align: center;" in css.split(".dev-group-count {")[1].split("}")[0]
    assert ".dev-group-chevron { text-align: center;" in css
    # 팝업이 커져도 상단 툴바 블러/스택 컨텍스트에 가리지 않게: 모달 중 페이지 애니메이션(스택 컨텍스트) 해제 + z-index 상향
    assert ".page.has-settings-modal { animation: none !important; }" in css
    assert ".settings-modal-root { z-index: 70; }" in css
    assert 'pageEl.classList.add("has-settings-modal")' in js
    assert 'pageEl2.classList.remove("has-settings-modal")' in js
    # 헤더가 flex-shrink로 찌그러져 제목이 잘리지 않게 고정 + 본문만 스크롤
    assert ".settings-modal-head {\n  flex: 0 0 auto;" in css
    assert ".settings-modal-body { flex: 1 1 auto; min-height: 0;" in css
    assert ".api-help-head { flex: 0 0 auto;" in css
    assert ".api-help-scroll { flex: 1 1 auto; min-height: 0;" in css
    # 세부 설정 안쪽 예제/코드 입력 폰트: 모노 클래스·플레이스홀더에 적용, 일반 입력은 앱 폰트
    assert ".modal input.input, .modal select.input, .modal textarea.input { font-family: var(--font); }" in css
    assert ".input.mono::placeholder, textarea.input.mono::placeholder" in css
    assert "font-family: var(--mono);" in css.split(".modal .input.mono")[1].split("}")[0]
    assert ".field-hint code, .dev-hint code, .meta-line code { font-family: var(--mono);" in css
    assert ".input::placeholder, .input::-webkit-input-placeholder { font-family: inherit; }" in css
