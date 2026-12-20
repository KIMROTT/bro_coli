"""M4-11: 사이드바 대화 상대 시간 표시·hover 아이콘 교체·자동 갱신 + 비입력 요소 커서/선택 정리."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"


def test_m411_relative_time_format_and_periodic_refresh(client):
    js = client.get("/app.js").text
    for needle in [
        "function fmtRelativeTime(iso, nowMs)",
        'if (min < 1) return "방금";',
        'if (min < 60) return min + "분";',
        'if (hours < 24) return hours + "시간";',
        'if (days < 7) return days + "일";',
        "return (d.getMonth() + 1) + \"/\" + d.getDate();",
        "function refreshSessionTimes()",
        "setInterval(refreshSessionTimes, 30000)",
        'visibilitychange',
        'data-s-time=',
        'class="s-time"',
        'class="s-actions"',
        's.updated_at || s.created_at',
    ]:
        assert needle in js, needle
    # 7일 이상은 M/D 날짜, 그 미만은 일 단위
    assert "if (days < 7) return days" in js
    # 주기 갱신은 세션 목록 DOM 전체를 다시 그리지 않고 시간 글자만 교체
    fn = js[js.index("function refreshSessionTimes()"):]
    fn = fn[:fn.index("}") + 1]
    assert 'querySelectorAll("#session-list [data-s-time]")' in fn
    assert "textContent = text" in fn


def test_m411_sidebar_time_hover_swaps_actions_without_overlap(client):
    js = client.get("/app.js").text
    # 시간과 아이콘을 같은 오른쪽 슬롯(.s-meta) 안에 배치
    item = js[js.index('return \'<div class="session-item'):]
    item = item[:item.index("</div>';")]
    assert item.index('class="s-meta"') < item.index('class="s-time"') < item.index('class="s-actions"') < item.index("data-rename=")
    css = client.get("/style.css").text
    for needle in [
        ".session-item .s-meta { position: relative; flex: 0 0 56px; width: 56px; height: 26px;",
        ".session-item .s-time {",
        "font-size: var(--text-caption2); line-height: 1.2; color: var(--label-2);",
        ".session-item .s-actions {",
        "position: absolute; right: 0; top: 0; height: 26px; display: flex; align-items: center;",
        "opacity: 0; pointer-events: none;",
        ".session-item:hover .s-time, .session-item:focus-within .s-time { opacity: 0; }",
        ".session-item:hover .s-actions, .session-item:focus-within .s-actions { opacity: 1; pointer-events: auto; }",
    ]:
        assert needle in css, needle
    # 선택된 항목이라도 평소엔 시간이 보이고 hover/focus 때만 아이콘 표시(겹침 방지)
    assert ".session-item.active .icon-btn" not in css
    assert ".session-item:hover .icon-btn" not in css


def test_m411_caret_hidden_outside_inputs_and_ui_not_selectable(client):
    css = client.get("/style.css").text
    for needle in [
        "body { caret-color: transparent; }",
        "input, textarea, select, [contenteditable]:not([contenteditable=\"false\"]) {",
        "caret-color: auto;",
        "user-select: text; -webkit-user-select: text;",
        ".bubble, .bubble *, .preview, .preview *, pre, code, .dev-raw pre, .search-item-snippet {",
        ".sidebar, .topbar, .page-head, .modal-head, .btn, button, .icon-btn, .nav-item, .tab, .seg,",
        ".session-item, .group-label, .usage-widget, .model-picker, .goal-chip, .settings-cat-card,",
        "user-select: none; -webkit-user-select: none;",
    ]:
        assert needle in css, needle
    # 채팅 답변·코드 블록은 선택 가능, 입력창은 커서 표시 유지
    bubble_idx = css.index(".bubble, .bubble *, .preview, .preview *, pre, code")
    assert "user-select: text" in css[bubble_idx:bubble_idx + 220]
    inp_idx = css.index("input, textarea, select, [contenteditable]")
    assert "caret-color: auto;" in css[inp_idx:inp_idx + 180]
