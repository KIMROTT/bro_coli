"""v0.5.3 — 입력창 바로 위 접이식 작업 대기열 바(Queue Bar) 가드."""

from __future__ import annotations

import re


def test_queue_bar_markup_sits_just_above_composer_inside_chat(client):
    index = client.get("/").text
    view_at = index.find('<section id="view"')
    composer_at = index.find('<form class="composer" id="composer"')
    form_end = index.find("</form>", composer_at)
    bar_at = index.find('<div class="queue-bar" id="queue-bar" hidden></div>')
    assert composer_at < bar_at < form_end           # 입력 도크(컴포저) 안 — 입력창 바로 위에 absolute 로 붙는다
    assert view_at < composer_at                      # 대화 영역 뒤·하단 도크
    # 상단(툴바·대화 영역 사이)에는 더 이상 대기열 바가 없다
    assert index.find("</header>") < view_at
    assert 'id="queue-bar"' not in index[index.find("</header>"):view_at]
    assert index.count('id="queue-bar"') == 1


def test_queue_bar_script_is_collapsible_numbered_and_cancellable(client):
    chat = client.get("/chat.js").text
    body = chat.split("function renderQueueBar")[1].split("function enqueueCurrent")[0]
    assert "대기 중인 요청 " in body and "건</span>" in body              # 예: 대기 중인 요청 N건
    assert "▴" not in body                                               # 화살표 문자 대신 아이콘
    for needle in ('H().ph("caret-down")', 'aria-expanded="', 'aria-controls="queue-list"', "queueState.open = !queueState.open",
                   '<ol class="queue-list"', "queue-idx", "aria-label=\"순번 ", "data-queue-cancel", "queue-cancel",
                   "QUEUE_PREVIEW_CHARS", "순번 ", "(첨부만 있음)", "차례로 실행해요",
                   "if (!list.length ||", "bar.hidden = true", "dispatchQueue(sid)",
                   "syncQueueBarSpace(false)", "syncQueueBarSpace(true, bar)"):
        assert needle in chat, needle
    # 0건이면 숨김 / 비대화 화면에서도 숨김
    assert "queueFor(sid) : []" in body
    assert 'H().state.view !== "chat"' in body
    assert body.count("bar.hidden = true") >= 1
    # 대기열이 떠 있는 동안 body.has-queue 로 '생각 중…' 자리·토스트를 비켜 주고,
    # 그려진 바의 실제 높이(접힘 한 줄 · 펼침은 목록까지)를 --queue-bar-h 에 넣는다
    assert 'document.body.classList.add("has-queue")' in chat
    assert 'document.body.classList.remove("has-queue")' in chat
    assert 'setProperty("--queue-bar-h"' in chat and 'removeProperty("--queue-bar-h")' in chat
    assert "getBoundingClientRect().height" in chat
    # 앞 요청 완료 시 다음 대기 요청이 바로 올라간다: 실행 완료 처리에서 dispatchQueue 호출
    assert re.search(r"if \(currentSessionId === sid && !run\.busy\) dispatchQueue\(sid\)", chat)
    assert "var item = list.shift();" in chat and "executeQueued(sid, item)" in chat


def test_queue_bar_style_attaches_above_composer_and_opens_upward(client):
    css = client.get("/style.css").text
    block = css[css.find(".queue-bar {"):css.find("body.has-queue .goal-status")]
    # 컴포저 안 absolute · 입력창 바로 위(컴포저 위쪽 끝 + 간격)에서 시작해 아래가 고정된 채 위로 자란다
    assert "position: absolute" in block
    assert "bottom: calc(100% + var(--queue-gap))" in block
    assert "top: calc(var(--topbar-h)" not in block
    assert "z-index: 7" in block
    assert "pointer-events: none" in block
    assert ".queue-inner { pointer-events: auto; width: 100%;" in block   # 입력창과 같은 폭·표준 표면
    assert "background: var(--bg-cell)" in block
    for needle in (".queue-head", "min-height: 26px", ".queue-toggle .icon", '.queue-toggle[aria-expanded="true"] .icon',
                   "rotate(180deg)", ".queue-idx", ".queue-cancel", ".queue-list", "max-height: 40vh", "overflow-y: auto",
                   "animation: queue-open", "@keyframes queue-open", "translateY(6px)"):
        assert needle in block, needle
    # 그라디언트·걸친 그림자 없음(표준 표면) · 색상은 토큰만
    assert "gradient" not in block and "box-shadow" not in block
    assert "#" not in block.replace("#queue", "")


def test_queue_bar_keeps_clear_of_thinking_row_and_toast(client):
    css = client.get("/style.css").text
    tokens = client.get("/tokens.css").text
    for needle in ("--queue-gap: 8px;", "--queue-bar-h: 36px;"):
        assert needle in tokens, needle
    assert "--queue-row-h" not in tokens and "--queue-row-h" not in css     # 바 높이는 실제로 그려진 높이 하나(--queue-bar-h)로만 계산
    # 대기열이 떠 있는 동안: 대화 영역 아래 여백을 지금 그려진 바 높이만큼 늘려 '생각 중…' 표시가 바(펼친 목록 포함) 위에 머문다
    assert "body.has-queue .view { padding-bottom: calc(var(--bottom-clear) + var(--queue-gap) + var(--queue-bar-h)); }" in css
    # 토스트는 하단 도크(70px) + 간격 + 대기열 바 높이 + 12px 위로 — 기본 위치(96px)에서 바 위로 올라간다
    assert "body.has-queue .toast { bottom: calc(var(--bottom-dock-h) + var(--queue-gap) + var(--queue-bar-h) + 12px); }" in css
    # 첨부 칩·단축어 팝오버·자율 목표 상태 줄도 바 위로 올라간다
    assert "body.has-queue .attach-chips," in css
    assert "body.has-queue .composer:not(.has-paste-bar) .quick-pop { bottom: calc(100% + var(--queue-gap) + var(--queue-bar-h) + 6px); }" in css
    assert "body.has-queue .goal-status { bottom: calc(100% + var(--queue-gap) + var(--queue-bar-h) + 4px); }" in css
    # 기본(대기열 없음) 토스트·대화 여백은 그대로다
    assert "padding: var(--topbar-clear) var(--sp-6) var(--bottom-clear);" in css
    assert "position: fixed; left: 50%; bottom: calc(var(--sp-7) * 3); z-index: 20;" in css


def test_queue_bar_hidden_when_leaving_chat_view(client):
    app = client.get("/app.js").text
    seg = app[app.find('var queueBar = document.getElementById("queue-bar")'):][:400]
    assert 'if (queueBar && name !== "chat")' in seg
    assert "queueBar.hidden = true;" in seg
    assert 'document.body.classList.remove("has-queue");' in seg
    assert 'document.documentElement.style.removeProperty("--queue-bar-h");' in seg


def test_existing_queue_behaviour_kept(client):
    chat = client.get("/chat.js").text
    # 작업 중 입력하면 대기열로 쌓이고, 끝나면 자동으로 다음 요청이 실행된다
    assert "function enqueueCurrent()" in chat and "queueFor(sid).push(item);" in chat
    assert "if (run.busy) { enqueueCurrent(); return; }" in chat
    assert "function dispatchQueue(sid)" in chat
    assert 'H().toast("대기열에 추가했어요 (" + queueFor(sid).length + "건)")' in chat
