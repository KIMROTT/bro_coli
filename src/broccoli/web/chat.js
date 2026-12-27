/* 대화 화면 — 메시지·단계 칩·승인 카드·질문 카드·스킬 카드·중지·SSE(§10.2). */
window.BroccoliViews = window.BroccoliViews || {};

(function () {
  "use strict";

  var run = { id: null, busy: false, es: null, watchEs: null, watchTimer: null, lastId: 0, startedAt: 0, replayCutoff: 0, pendingInputEventId: 0 };
  var currentRunIdGuess = "";
  /* UX5: 세션별 대기열(프론트 메모리) */
  var queues = {};
  var queueState = { open: false, failed: null, nextId: 1 };
  /* v0.7.0 C1: 실행 중 진행률 바 상태 — 실행(run) 단위로 초기화되고 첫 도구 단계에서 나타난다 */
  var progressState = { visible: false, runId: "", planTotal: 0, done: 0, label: "",
                        steps: [], open: false, hideTimer: null, fetched: false };
  /* UX4: 살아 있는 로딩 상태(경과 초) */
  var live = { state: "", label: "", started: 0, timer: null };
  var currentSessionId = null;

  /* ── M3-7: 컴포저 도구 상태 — 추론 강도 · 첨부(이미지·파일) · 자율 목표 ── */
  var REASONING_LEVELS = ["auto", "low", "medium", "high", "ultra", "max"];
  var REASONING_LABELS = { auto: "자동", low: "낮음", medium: "보통", high: "높음", ultra: "울트라", max: "맥스" };
  var composer = { attachments: [], pathRefs: [], reasoning: "auto", reasoningTouched: false, goalOn: false, nextChipId: 1,
                   pasteActive: false, pasteCollapsed: false };
  /* M4-2: quick_commands 팝오버 · 도구 칩 그룹 · 턴 요약 */
  var quick = { items: [], loaded: false, open: false, active: 0, filtered: [] };
  var goalRun = { id: null, started: 0, step: 0, max: 0, minutes: 0, timer: null };
  var attachBlobCache = {};
  var composerBound = false;
  var reasoningSaveTimer = null;
  var lastAssistantMessageId = null;
  /* v0.5.5: 모델 미설정 상태에서 보낸 문장 — 연결 마법사 완료 시 자동 전송한다. */
  var pendingConnectSend = false;
  var pendingConnectText = "";
  /* v0.8.6: 빈 홈 화면에서 추천 카드를 누르면 새 대화를 만든 뒤 그 문장을 바로 보낸다. */
  var pendingAutoSend = "";

  /* ── M3-11: 표시 개선(도구 이름·시각·비용) · 타이핑 지연(B8) ── */
  var TOOL_LABELS = {
    fs_read: "파일 읽기", fs_list: "폴더 보기", fs_search: "파일 검색",
    fs_disk_usage: "디스크 용량", fs_large_files: "큰 파일 찾기", fs_write: "파일 쓰기",
    fs_delete: "파일 삭제", fs_mkdir: "폴더 만들기", fs_move: "파일 옮기기",
    fs_batch_move: "파일 정리(이동)", fs_plan_organize: "정리 계획",
    browser_open: "브라우저 열기", browser_read: "페이지 읽기", browser_click: "페이지 클릭",
    browser_type: "입력", browser_screenshot: "스크린샷", browser_takeover: "직접 조작 요청",
    browser_close: "브라우저 닫기", browser_login_request: "보안 로그인 요청", browser_fill_secret: "저장 로그인 입력",
    shell_exec: "명령 실행", web_search: "웹 검색", fetch_url: "웹 페이지 읽기",
    http_request: "HTTP 요청", kb_search: "내 자료 검색", ask_user: "질문", file_read: "파일 읽기",
    hwpx_read: "한글 문서 읽기", hwpx_check: "한글 문서 검수", hwpx_fill: "한글 양식 채우기",
    hwpx_create: "한글 문서 만들기", hwpx_convert: "구형 한글 변환", hwpx_expense: "지출 문서 만들기",
    skill_search: "스킬 찾기", tool_load: "도구 불러오기", tool_batch: "도구 묶음 실행",
    session_search: "대화 기록 검색", system_info: "PC 정보 확인"
  };
  /* v0.7.2: 스킬 칩에도 내부 영문 슬러그(expense-report 등)를 그대로 노출하지 않는다. */
  var SKILL_LABELS = {
    "expense-report": "영수증 정리", "hwpx-docs": "한글 문서", "folder-organizer": "폴더 정리",
    "meeting-action-items": "회의록 정리", "youtube-content": "유튜브 요약"
  };
  function skillLabel(slug, name) {
    var key = String(slug || "").trim().toLowerCase();
    if (SKILL_LABELS[key]) return SKILL_LABELS[key];
    var given = String(name || "").trim();
    if (given && /[가-힣]/.test(given)) return given;
    return "스킬";
  }
  function snapSettings() { return (H().state && H().state.settings && H().state.settings.settings) || {}; }
  function displayCfg() {
    var s = snapSettings();
    function bool(key, def) { var v = s[key]; return (v === undefined || v === null) ? def : !!v; }
    function num(key, def) { var v = Number(s[key]); return isFinite(v) ? v : def; }
    return {
      timestamps: bool("display.timestamps", true), friendly: bool("display.friendly_tool_labels", true),
      showCost: bool("display.show_cost", false),
      delayOn: bool("human_delay.enabled", false), delayMin: num("human_delay.min_ms", 800),
      delayMax: num("human_delay.max_ms", 2500), rate: num("budget.usd_krw_rate", 1400),
      pasteCollapse: bool("display.paste_collapse", true), pasteLines: num("display.paste_collapse_lines", 12),
      pasteChars: num("display.paste_collapse_chars", 1500),
      grouping: bool("display.tool_progress_grouping", true), turnSummary: bool("display.turn_summary", true),
      previewLen: num("display.tool_preview_length", 80)
    };
  }
  /* M4-2 D9: 도구 인자 미리보기 길이(표시 전용) */
  function clipPreview(text) {
    var raw = String(text == null ? "" : text);
    var n = Math.round(Number(displayCfg().previewLen) || 0);
    if (!n || raw.length <= n) return raw;
    return raw.slice(0, n) + "…";
  }
  /* M4-2 D8: 턴 요약 문장 포맷(서버는 구조화 데이터만 준다) */
  function fmtDuration(ms) {
    ms = Math.max(0, Number(ms) || 0);
    if (ms <= 0) return "1초 미만";  /* DB 시각이 초 단위라 1초 안쪽 실행은 0ms 로 계산된다 */
    if (ms >= 60000) {
      var m = Math.floor(ms / 60000), s = Math.round((ms % 60000) / 1000);
      if (s === 60) { m += 1; s = 0; }
      return m + "분" + (s ? " " + s + "초" : "");
    }
    return (ms / 1000).toFixed(1) + "초";
  }
  function turnSummaryText(sum) {
    if (!sum) return "";
    var parts = [fmtDuration(sum.duration_ms)];
    var steps = Number(sum.steps) || 0;
    if (!steps) { parts.push("답변만"); return parts.join(" · "); }
    var by = sum.by_tool || {};
    var entries = Object.keys(by).map(function (k) { return [k, Number(by[k]) || 0]; });
    entries.sort(function (a, b) { return (b[1] - a[1]) || toolLabel(a[0]).localeCompare(toolLabel(b[0]), "ko"); });
    var shown = entries.slice(0, 3).map(function (e) { return toolLabel(e[0]) + " " + e[1]; }).join(" · ");
    if (entries.length > 3) shown += " 외 " + (entries.length - 3);
    var line = "도구 " + steps + "단계 (" + shown + ")";
    if (Number(sum.failures) > 0) line += " · 실패 " + Number(sum.failures);
    parts.push(line);
    return parts.join(" · ");
  }
  function toolLabel(name) {
    var raw = String(name || "도구");
    if (!displayCfg().friendly) return raw;
    return TOOL_LABELS[raw.toLowerCase()] || raw;
  }
  function fmtTime(iso) {
    var d = iso ? new Date(iso) : new Date();
    if (isNaN(d.getTime())) return "";
    var h = d.getHours(), m = d.getMinutes();
    return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m;
  }
  function fmtUsageShort(usage) {
    if (!usage) return "";
    var total = Number(usage.prompt_tokens || 0) + Number(usage.completion_tokens || 0);
    var parts = [];
    if (total > 0) parts.push("토큰 " + total);
    var cacheRead = Number(usage.cache_read_tokens || 0);
    if (cacheRead > 0) {
      var promptTokens = Number(usage.prompt_tokens || 0);
      var cacheWrite = Number(usage.cache_write_tokens || 0);
      var base = cacheWrite > 0 ? (promptTokens + cacheRead + cacheWrite) : Math.max(promptTokens, cacheRead);
      var pct = base > 0 ? Math.round(cacheRead / base * 100) : 0;
      parts.push("캐시 적중 " + cacheRead + (pct > 0 ? " (" + pct + "%)" : ""));
    }
    if (usage.cost_usd !== null && usage.cost_usd !== undefined) {
      var krw = Number(usage.cost_usd) * displayCfg().rate;
      if (krw >= 1) parts.push("≈" + H().fmtWon(Math.round(krw)));
      else if (krw > 0) parts.push("≈₩" + krw.toFixed(2));
      else parts.push("≈₩0");
    } else if (usage.calls > 0) {
      parts.push("단가 정보 없음");
    }
    return parts.join(" · ");
  }
  function humanDelayMs() {
    var c = displayCfg();
    if (!c.delayOn) return 0;
    var lo = Math.max(0, Math.min(c.delayMin, c.delayMax));
    var hi = Math.max(0, Math.max(c.delayMin, c.delayMax));
    return Math.round(lo + Math.random() * (hi - lo));
  }
  var humanPending = { count: 0, timers: [] };
  function clearHumanPending() {
    humanPending.timers.forEach(function (t) { clearTimeout(t); });
    humanPending.timers = [];
    humanPending.count = 0;
  }

  function H() { return window.Broccoli; }
  function $(id) { return document.getElementById(id); }
  function messagesBox() { return $("chat-messages"); }
  function viewEl() { return $("view"); }

  function scrollToBottom() {
    var v = viewEl();
    if (v) v.scrollTop = v.scrollHeight;
  }

  var EVENT_TYPES = ["retry", "step", "step_start", "approval", "approval_auto", "allow_folder", "question", "message", "notice", "error", "done",
    "browser_takeover", "browser_shot", "browser_login", "browser_login_consent", "browser_login_filled",
    "skill_saved", "skill_updated", "skill_suggested", "skill_used", "memory_saved", "memory_suggested",
    "token", "token_reset", "title"];

  /* ── 렌더 ──────────────────────────────────────────────── */
  window.BroccoliViews.chat = function renderChat(root, sessionId) {
    var ph = window.phIcon || function () { return ""; };
    root.innerHTML = [
      '<div class="chat">',
      '  <div class="chat-empty" id="chat-empty">',
      '    <h2 class="chat-title">오늘은 뭘 해볼까요?</h2>',
      '    <p class="chat-sub">영수증 정리·한글 문서, 메일, 파일 정리, 브라우저 일까지 대신해요. 읽기·정리는 바로 하고, 삭제·발송은 한 번만 확인받아요.</p>',
      '    <div class="starter-cards" role="group" aria-label="바로 시켜보기">',
      '      <p class="starter-head">바로 시켜보기</p>',
      '      <div class="starter-grid">',
      '        <button type="button" class="starter-card" data-voice-guide="1" data-voice-highlight="1">음성으로 내 PC 조작하기</button>',
      '        <button type="button" class="starter-card" data-prompt="다운로드 폴더 정리해 줘.">다운로드 폴더 정리해 줘</button>',
      '        <button type="button" class="starter-card" data-prompt="메일 초안 쓰고 보내 줘.">메일 초안 쓰고 보내 줘</button>',
      '        <button type="button" class="starter-card" data-prompt="브라우저로 로그인해서 처리해 줘.">브라우저로 로그인해서 처리해 줘</button>',
      '      </div>',
      '    </div>',
      '    <div class="voice-guide" id="voice-guide" hidden></div>',
      /* v0.8.6: 세션이 없는 빈 홈에서는 입력창·마이크 대신 이 버튼으로 실제 새 대화를 만든다. */
      '    <button type="button" class="empty-new-box" id="empty-new-session">',
      '      <span class="empty-new-title">새 대화 시작하기</span>',
      '      <span class="empty-new-sub">누르면 새 대화가 열리고 입력창이 나타나요</span>',
      '    </button>',
      '    <p class="stage-note" id="chat-setup-note" hidden></p>',
      '  </div>',
      '  <div class="messages" id="chat-messages" hidden></div>',
      '</div>'
    ].join("\n");

    /* v0.8.6: 빈 홈 추천 카드
       - '음성으로 내 PC 조작하기' → 설정 방법과 설정 › 음성 · PTT 바로가기를 안내
       - 나머지 카드 → 새 대화를 만들고 그 요청을 바로 보낸다 */
    var newBox = root.querySelector("#empty-new-session");
    if (newBox) newBox.addEventListener("click", startEmptySession);
    var voiceCard = root.querySelector("[data-voice-guide]");
    if (voiceCard) voiceCard.addEventListener("click", showEmptyVoiceGuide);
    root.querySelectorAll("[data-prompt]").forEach(function (card) {
      card.addEventListener("click", function () {
        startNewSessionWithPrompt(card.getAttribute("data-prompt") || "");
      });
    });

    resetRun();
    currentSessionId = sessionId || null;
    renderQueueBar();
    updateSessionAllowChip();
    resetPasteState();
    closeQuick();
    loadQuickCommands(false);
    updateSetupNote();
    bindComposerTools();
    paintTools();
    updateComposer();
    if (currentSessionId) loadMessages(currentSessionId); else showEmpty();
    /* v0.8.6: 추천 카드로 새 대화를 만든 직후라면 그 요청을 바로 보낸다. */
    if (currentSessionId && pendingAutoSend) {
      var queued = pendingAutoSend;
      pendingAutoSend = "";
      var inp = $("composer-input");
      if (inp) { inp.value = queued; updateComposer(); }
      setTimeout(function () { onSubmit(); }, 0);
    }
  };

  function resetRun() {
    closeStreams();
    clearHumanPending();
    clearLive();
    lastAssistantMessageId = null;
    run.id = null; run.busy = false; run.lastId = 0; run.startedAt = 0; run.replayCutoff = 0; run.pendingInputEventId = 0;
    var stop = $("btn-stop");
    if (stop) stop.hidden = true;
  }

  function hasModel() {
    var hs = H().state.settings;
    return !!(hs && hs.settings && hs.settings["llm.primary_model"]);
  }

  function appendConnectNote() {
    var box = messagesBox();
    if (!box) return;
    var note = document.createElement("div");
    note.className = "note error";
    note.innerHTML = H().ph("warning-circle") +
      '<span>아직 AI 연결이 안 됐어요. 연결하면 방금 입력한 문장을 바로 보내 드려요. ' +
      '<button class="inline-link" type="button" data-connect-now>무료로 AI 연결하기</button></span>';
    note.querySelector("[data-connect-now]").addEventListener("click", function () {
      if (pendingConnectText) pendingConnectSend = true;
      openConnectWizardForPending();
    });
    box.appendChild(note);
    scrollToBottom();
  }

  function openConnectWizardForPending() {
    if (!window.BroccoliGeminiWizard) {
      H().toast("연결 마법사를 불러오지 못했어요. 설정에서 AI를 연결해 주세요.");
      if (typeof H().openOnboarding === "function") H().openOnboarding();
      return;
    }
    window.BroccoliGeminiWizard.open({
      manual: false,
      mode: "free",
      onDone: function () {
        if (!pendingConnectSend) return null;
        pendingConnectSend = false;
        var input = $("composer-input");
        if (input && !input.value.trim() && pendingConnectText) {
          input.value = pendingConnectText;
          updateComposer();
        }
        /* 상태 갱신(loadSettings)은 마법사가 끝낸 뒤 onDone 을 부른다 — 이제 모델이 있으니 바로 전송 */
        setTimeout(function () { onSubmit(); }, 0);
        return null;
      },
      onCancel: function () { pendingConnectSend = false; }
    });
  }

  function updateSetupNote() {
    var note = $("chat-setup-note");
    if (!note) return;
    if (hasModel()) { note.hidden = true; return; }
    note.hidden = false;
    note.innerHTML = H().ph("info") +
      '<span>아직 AI 연결이 안 됐어요. Google 계정만 있으면 무료로 3분 만에 연결할 수 있어요. ' +
      '<button class="inline-link" type="button" data-open-wizard>무료로 AI 연결하기</button></span>';
    note.querySelector("[data-open-wizard]").addEventListener("click", function () {
      if (!pendingConnectText) pendingConnectSend = false;
      openConnectWizardForPending();
    });
  }

  function updateComposer() {
    var input = $("composer-input");
    var send = $("btn-send");
    if (!input || !send) return;
    input.disabled = !H().state.token;
    send.disabled = (!input.value.trim() && !composer.attachments.length && !composer.pathRefs.length) || !H().state.token;
    send.setAttribute("aria-label", run.busy ? "대기열에 추가" : "보내기");
    send.title = run.busy ? "실행 중 — 대기열에 추가 (완료되면 자동 실행)" : "보내기";
    var inputHint = run.busy ? "메시지를 입력하세요… (전송하면 대기열에 추가)" : "메시지를 입력하세요…";
    if (input.placeholder !== inputHint) input.placeholder = inputHint;
    syncPasteState(input);
    if (composer.pasteActive && composer.pasteCollapsed) {
      input.style.height = "84px";
    } else {
      input.style.height = "auto";
      input.style.height = Math.min(160, input.scrollHeight || 44) + "px";
    }
    input.classList.toggle("paste-collapsed", !!(composer.pasteActive && composer.pasteCollapsed));
    paintTools();
  }

  /* ── M4-2 D4·D5: 긴 텍스트 붙여넣기 접기 ─────────────────── */
  function pasteStats(text) {
    var value = String(text || "");
    var lines = value ? value.split("\n").length : 0;
    return { lines: lines, chars: value.length };
  }
  function pasteOverLimit(text) {
    var cfg = displayCfg();
    if (!cfg.pasteCollapse) return false;
    var st = pasteStats(text);
    return st.lines > cfg.pasteLines || st.chars > cfg.pasteChars;
  }
  function syncPasteState(input) {
    if (!input) input = $("composer-input");
    var bar = $("paste-collapse-bar");
    var comp = $("composer");
    if (!input || !bar) return;
    var cfg = displayCfg();
    if (!cfg.pasteCollapse || !composer.pasteActive || !pasteOverLimit(input.value)) {
      composer.pasteActive = false;
      composer.pasteCollapsed = false;
    }
    var show = composer.pasteActive;
    bar.hidden = !show;
    if (comp) comp.classList.toggle("has-paste-bar", show);
    if (!show) { bar.innerHTML = ""; return; }
    var st = pasteStats(input.value);
    bar.innerHTML = '<span class="paste-info"></span>' +
      '<button class="inline-link paste-toggle" type="button" id="paste-toggle"></button>' +
      '<button class="icon-btn paste-clear" type="button" id="paste-clear" aria-label="붙여넣은 텍스트 지우기" title="지우기">' + H().ph("x") + '</button>';
    bar.querySelector(".paste-info").textContent = "긴 텍스트 붙여넣음 · " + st.lines + "줄 · " + st.chars.toLocaleString("ko-KR") + "자";
    bar.querySelector("#paste-toggle").textContent = composer.pasteCollapsed ? "펼치기" : "접기";
  }
  function resetPasteState() {
    composer.pasteActive = false;
    composer.pasteCollapsed = false;
    var bar = $("paste-collapse-bar");
    var comp = $("composer");
    if (bar) { bar.hidden = true; bar.innerHTML = ""; }
    if (comp) comp.classList.remove("has-paste-bar");
  }

  /* ── M4-2 D1~D3: 자주 쓰는 프롬프트 단축어(/이름) ─────────── */
  function loadQuickCommands(force) {
    if (quick.loaded && !force) return Promise.resolve(quick.items);
    return H().api("/api/quick-commands").then(function (res) {
      quick.items = (res && res.items) || [];
      quick.loaded = true;
      return quick.items;
    }).catch(function () { return quick.items; });
  }
  function closeQuick() {
    quick.open = false;
    quick.filtered = [];
    quick.active = 0;
    var pop = $("quick-pop");
    if (pop) { pop.hidden = true; pop.innerHTML = ""; }
  }
  function quickMatch() {
    var input = $("composer-input");
    if (!input) return null;
    var val = input.value;
    if (val.charAt(0) !== "/") return null;
    var m = val.match(/^\/([^\s]*)(?:\s([\s\S]*))?$/);
    if (!m) return null;
    var q = (m[1] || "").toLowerCase();
    var tail = (m[2] || "").replace(/^\s+/, "");
    var filtered = quick.items.filter(function (it) {
      if (!q) return true;
      var name = String(it.name || "").toLowerCase();
      var desc = String(it.description || "").toLowerCase();
      return name.indexOf(q) >= 0 || desc.indexOf(q) >= 0;
    });
    return { q: q, tail: tail, filtered: filtered };
  }
  function paintQuickPopup(match) {
    var pop = $("quick-pop");
    if (!pop) return;
    if (!match) { closeQuick(); return; }
    quick.open = true;
    quick.filtered = match.filtered;
    if (quick.active >= quick.filtered.length) quick.active = Math.max(0, quick.filtered.length - 1);
    pop.hidden = false;
    pop.innerHTML = "";
    if (!quick.filtered.length) {
      var empty = document.createElement("div");
      empty.className = "quick-empty";
      empty.textContent = quick.items.length
        ? "맞는 단축어가 없어요."
        : "저장된 단축어가 없어요 — 설정 → 자주 쓰는 프롬프트에서 추가해 주세요.";
      pop.appendChild(empty);
      return;
    }
    quick.filtered.forEach(function (it, idx) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quick-item" + (idx === quick.active ? " active" : "");
      btn.setAttribute("role", "option");
      btn.setAttribute("data-qc-id", String(it.id));
      btn.innerHTML = '<span class="quick-name"></span><span class="quick-desc"></span><span class="quick-use"></span>';
      btn.querySelector(".quick-name").textContent = "/" + it.name;
      btn.querySelector(".quick-desc").textContent = it.description || "";
      btn.querySelector(".quick-use").textContent = "사용 " + (it.use_count || 0) + "회";
      btn.addEventListener("mousedown", function (e) { e.preventDefault(); });
      btn.addEventListener("click", function () { selectQuick(it, match.tail); });
      pop.appendChild(btn);
    });
  }
  function updateQuickPopup() {
    var input = $("composer-input");
    if (!input || !$("quick-pop")) return;
    var val = input.value;
    if (val.charAt(0) !== "/") { if (quick.open) closeQuick(); return; }
    if (!quick.loaded) {
      /* 첫 '/' 입력이면 목록을 불러온 뒤 다시 그린다 */
      loadQuickCommands(false).then(function () {
        if (currentSessionId !== undefined && $("composer-input") && $("composer-input").value.charAt(0) === "/") {
          var m = quickMatch();
          if (m) paintQuickPopup(m);
        }
      });
    }
    var match = quickMatch();
    if (match) paintQuickPopup(match); else closeQuick();
  }
  function selectQuick(it, tail) {
    var input = $("composer-input");
    if (!input || !it) return;
    var text = String(it.body || "");
    if (tail) text += "\n\n" + tail;
    input.value = text;
    closeQuick();
    composer.pasteActive = false;
    composer.pasteCollapsed = false;
    updateComposer();
    input.focus();
    try { input.setSelectionRange(input.value.length, input.value.length); } catch (err) { /* ignore */ }
    it.use_count = (Number(it.use_count) || 0) + 1;
    H().api("/api/quick-commands/" + encodeURIComponent(String(it.id)) + "/used", { method: "POST", body: {} }).catch(function () { /* 사용 횟수 실패는 입력을 막지 않는다 */ });
  }
  function onQuickKeyDown(e) {
    if (!quick.open) return false;
    if (e.isComposing) return false;
    if (e.key === "Escape") { e.preventDefault(); closeQuick(); return true; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!quick.filtered.length) return true;
      e.preventDefault();
      var delta = e.key === "ArrowDown" ? 1 : -1;
      quick.active = (quick.active + delta + quick.filtered.length) % quick.filtered.length;
      var m = quickMatch();
      if (m) paintQuickPopup(m);
      return true;
    }
    if ((e.key === "Enter" || e.key === "Tab") && !e.shiftKey) {
      if (!quick.filtered.length) return false;
      e.preventDefault();
      var tail = (quickMatch() || {}).tail || "";
      selectQuick(quick.filtered[quick.active], tail);
      return true;
    }
    return false;
  }

  function setBusy(busy) {
    run.busy = busy;
    var stop = $("btn-stop");
    if (stop) stop.hidden = !busy;
    updateComposer();
  }

  /* v0.8.6: 빈 홈(세션 없음)에서는 하단 입력창·마이크를 숨기고 [새 대화 시작하기] 상자를 보여 준다. */
  function syncComposerForEmpty() {
    var view = (H().state && H().state.view) || "chat";
    var homeEmpty = view === "chat" && !currentSessionId;
    var comp = $("composer");
    if (comp) comp.hidden = (view !== "chat") || homeEmpty;
    var blur = document.querySelector(".composer-blur");
    if (blur) blur.hidden = (view !== "chat") || homeEmpty;
    var empty = $("chat-empty");
    if (empty) empty.classList.toggle("is-home", !currentSessionId && view === "chat");
  }

  function showEmpty() {
    var empty = $("chat-empty");
    if (empty) empty.style.display = "";
    var box = messagesBox();
    if (box) box.hidden = true;
    syncComposerForEmpty();
  }

  function hideEmpty() {
    var empty = $("chat-empty");
    if (empty) empty.style.display = "none";
    var box = messagesBox();
    if (box) box.hidden = false;
    syncComposerForEmpty();
  }

  /* ── v0.8.6: 빈 홈 새 대화 상자 · 추천 카드 · 음성 PC 조작 안내 ───────── */
  function startEmptySession() {
    var H0 = H();
    if (typeof H0.newSession === "function") {
      return H0.newSession().then(function () {
        setTimeout(function () {
          var input = $("composer-input");
          if (input && !input.hidden) { try { input.focus(); } catch (err) { /* ignore */ } }
        }, 30);
      }).catch(function () {
        H0.toast("새 대화를 만들지 못했어요. 잠시 후 다시 시도해 주세요.");
      });
    }
    return H0.api("/api/sessions", { method: "POST", body: {} }).then(function (s) {
      if (typeof H0.showView === "function") H0.showView("chat", s.id);
      H0.loadSessions();
    }).catch(function () {
      H0.toast("새 대화를 만들지 못했어요. 잠시 후 다시 시도해 주세요.");
    });
  }

  function startNewSessionWithPrompt(text) {
    var value = String(text || "").trim();
    if (!value) return;
    pendingAutoSend = value;
    startEmptySession();
  }

  function openVoiceSettings() {
    var H0 = H();
    if (typeof H0.showView === "function") H0.showView("settings", null);
    var tries = 0;
    (function tryOpen() {
      var view = document.getElementById("view");
      var modal = view && view.querySelector("#settings-modal-root");
      if (modal) {
        if (window.BroccoliSettings && window.BroccoliSettings.openCategory) {
          window.BroccoliSettings.openCategory("voice");
        } else if (tries++ < 40) {
          setTimeout(tryOpen, 80);
        }
        return;
      }
      if (tries++ < 40) setTimeout(tryOpen, 80);
    })();
  }

  function voiceGuideStepsHtml() {
    return [
      '<strong class="voice-guide-title">음성으로 PC를 조작하는 방법</strong>',
      '<ol class="voice-guide-steps">',
      '  <li><b>음성 인식 엔진</b>: 설정 › 음성 · PTT에서 <b>로컬 Whisper</b> 또는 <b>OpenAI API</b> 중 하나를 고릅니다. 로컬 Whisper 모델이 있으면 [시작하기]로 바로 켤 수 있어요.</li>',
      '  <li><b>마이크</b>: 같은 화면에서 마이크 장치를 고르고 [마이크 테스트]로 소리가 잘 들어오는지 확인합니다.</li>',
      '  <li><b>전역 단축키</b>: [단축키 정하기]로 Ctrl+Space 같은 단축키를 정하고 <b>음성 제어(PTT)</b>를 켭니다.</li>',
      '</ol>',
      '<p class="voice-guide-foot">준비가 끝나면 단축키를 누르고 말해 보세요. 예: “유튜브 검색창에 빅헤드 검색해줘”</p>',
      '<div class="voice-guide-actions"><button type="button" class="btn small primary" data-open-voice-settings>설정 › 음성 · PTT 열기</button></div>'
    ].join("");
  }

  function bindVoiceGuideButtons(scope) {
    if (!scope) return;
    scope.querySelectorAll("[data-open-voice-settings]").forEach(function (btn) {
      btn.addEventListener("click", openVoiceSettings);
    });
  }

  function showEmptyVoiceGuide() {
    var panel = $("voice-guide");
    if (!panel) return;
    panel.hidden = false;
    panel.innerHTML = voiceGuideStepsHtml();
    bindVoiceGuideButtons(panel);
    try { panel.scrollIntoView({ block: "nearest", behavior: "smooth" }); } catch (err) { /* ignore */ }
  }

  function appendVoiceGuideCard() {
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    var row = document.createElement("div");
    row.className = "msg assistant voice-guide-msg";
    row.innerHTML = '<div><div class="bubble">' + voiceGuideStepsHtml() + '</div></div>';
    bindVoiceGuideButtons(row);
    box.appendChild(row);
    scrollToBottom();
  }

  function handleVoiceGuideSubmit(text) {
    var ensure = currentSessionId ? Promise.resolve(currentSessionId) : H().api("/api/sessions", { method: "POST", body: {} }).then(function (s) {
      currentSessionId = s.id;
      H().state.sessionId = s.id;
      history.replaceState(null, "", location.pathname + location.search + "#/chat/" + encodeURIComponent(s.id));
      H().loadSessions();
      return s.id;
    });
    ensure.then(function () {
      var input = $("composer-input");
      if (input) { input.value = ""; updateComposer(); }
      appendBubble("user", text, null, [], new Date().toISOString());
      appendVoiceGuideCard();
    }).catch(function () {
      H().toast("안내를 보여 주지 못했어요. 잠시 후 다시 시도해 주세요.");
    });
  }

  function wantsVoiceGuide(text) {
    var t = String(text || "");
    return /음성(?:으로)?\s*(?:내\s*)?(?:pc|컴퓨터|피시)\s*(?:를|를\s*)?(?:조작|제어|다뤄|사용)/i.test(t);
  }

  /* ── 메시지·노트·칩 ────────────────────────────────────── */
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).catch(function () { /* ignore */ });
      return;
    }
    var ta = document.createElement("textarea");
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); } catch (err) { /* ignore */ }
    ta.remove();
  }

  function appendBubble(role, content, messageId, atts, createdAt, usage, extra) {
    var box = messagesBox();
    if (!box) return null;
    hideEmpty();
    var cfg = displayCfg();
    var timeText = cfg.timestamps ? fmtTime(createdAt) : "";
    var costText = (role === "assistant" && cfg.showCost) ? fmtUsageShort(usage) : "";
    extra = extra || {};
    var row = document.createElement("div");
    row.className = "msg " + role;
    if (messageId) row.setAttribute("data-message-id", messageId);
    if (role === "assistant") {
      if (extra.runId) row.setAttribute("data-run-id", extra.runId);
      row.innerHTML = '<div><div class="bubble">' + H().md(content) + '</div>' +
        '<div class="msg-tools"><button class="icon-btn" type="button" aria-label="복사" title="복사">' + H().ph("copy") + '</button>' +
        '<span class="msg-time"></span><span class="msg-cost"></span></div>' +
        '<div class="turn-summary" hidden></div></div>';
      row.querySelector("button").addEventListener("click", function () {
        copyText(content);
        H().toast("복사했어요");
      });
      row.querySelector(".msg-time").textContent = timeText;
      row.querySelector(".msg-cost").textContent = costText;
      applyTurnSummary(row, extra.summary);
    } else {
      var wrap = document.createElement("div");
      wrap.className = "msg-user-wrap";
      var bubble = document.createElement("div");
      bubble.className = "bubble";
      buildAttachmentNodes(atts).forEach(function (node) { bubble.appendChild(node); });
      if (content) {
        var txt = document.createElement("div");
        txt.className = "bubble-text";
        txt.textContent = content;
        bubble.appendChild(txt);
      }
      wrap.appendChild(bubble);
      if (timeText) {
        var um = document.createElement("div");
        um.className = "msg-meta user-meta";
        um.innerHTML = '<span class="msg-time"></span>';
        um.querySelector(".msg-time").textContent = timeText;
        wrap.appendChild(um);
      }
      row.appendChild(wrap);
    }
    box.appendChild(row);
    scrollToBottom();
    return row;
  }

  /* M3-11 S7: 완료된 실행의 토큰·비용을 해당 답변 아래에 붙인다 */
  function attachRunUsage(runId, messageId) {
    if (!displayCfg().showCost) return;
    var mid = messageId || lastAssistantMessageId;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
      if (!st || !st.usage) return;
      var box = messagesBox();
      if (!box) return;
      var row = null;
      if (mid) row = box.querySelector('.msg.assistant[data-message-id="' + String(mid).replace(/"/g, '\\"') + '"]');
      else {
        var rows = box.querySelectorAll(".msg.assistant");
        row = rows.length ? rows[rows.length - 1] : null;
      }
      if (!row) return;  /* 지연 표시 중이면 아직 말풍선이 없다 — 타이머가 붙일 때 다시 부른다 */
      var costEl = row.querySelector(".msg-cost");
      if (!costEl) return;
      costEl.textContent = fmtUsageShort(st.usage);
    }).catch(function () { /* 표시 실패는 대화에 영향 없음 */ });
  }

  /* M4-2 D8: 어시스턴트 말풍선 아래 턴 요약 한 줄 */
  function applyTurnSummary(row, sum) {
    if (!row) return;
    var el = row.querySelector(".turn-summary");
    if (!el) return;
    if (!sum || !displayCfg().turnSummary) { el.hidden = true; el.textContent = ""; return; }
    var text = turnSummaryText(sum);
    if (!text) { el.hidden = true; return; }
    el.textContent = text;
    el.hidden = false;
  }
  function findAssistantRowByRun(box, runId) {
    if (!box || !runId) return null;
    var rows = box.querySelectorAll(".msg.assistant[data-run-id]");
    for (var i = rows.length - 1; i >= 0; i--) {
      if (rows[i].getAttribute("data-run-id") === String(runId)) return rows[i];
    }
    return null;
  }
  function attachRunSummary(runId) {
    if (!displayCfg().turnSummary) return;
    var sid = currentSessionId;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
      if (currentSessionId !== sid) return;
      if (!st || !st.summary) return;
      var box = messagesBox();
      if (!box) return;
      var row = findAssistantRowByRun(box, runId);
      if (!row) return;  /* 이 실행의 답변 말풍선이 없으면(실패·취소) 다른 실행 말풍선에 붙이지 않는다 */
      applyTurnSummary(row, st.summary);
    }).catch(function () { /* 요약 표시 실패는 대화에 영향 없음 */ });
  }

  /* ── 최종 답변 스트리밍(M3-3) — token 이벤트 조각을 반쪽 버블에 이어 붙이고,
        최종 message 이벤트가 오면 지운 뒤 정식 말풍선으로 바꾼다 ─────────── */
  function streamCursorText() {
    var snap = (H().state && H().state.settings && H().state.settings.settings) || {};
    return snap["streaming.cursor"] || "▉";
  }

  function streamRow() {
    var box = messagesBox();
    if (!box) return null;
    var row = box.querySelector(".msg.assistant.streaming");
    if (row) return row;
    hideEmpty();
    row = document.createElement("div");
    row.className = "msg assistant streaming";
    row.innerHTML = '<div><div class="bubble streaming" aria-live="polite"><span class="stream-text"></span>' +
      '<span class="stream-cursor" aria-hidden="true"></span></div></div>';
    row.querySelector(".stream-cursor").textContent = streamCursorText();
    box.appendChild(row);
    return row;
  }

  function appendStream(delta) {
    var row = streamRow();
    if (!row) return;
    row.querySelector(".stream-text").textContent += String(delta || "");
    scrollToBottom();
  }

  function clearStream() {
    var box = messagesBox();
    if (!box) return;
    box.querySelectorAll(".msg.assistant.streaming").forEach(function (row) { row.remove(); });
  }

  /* v0.5.3: 상황별 윈도우 알림 — 제목·본문은 백엔드 toast.compose 가 kind 에 맞게 만든다(아이콘 없이 텍스트만).
     kind: done(작업 완료) · approval(승인이 필요해요!) · input(정보를 입력해 주세요!) · error(작업에 문제) · canceled(작업 중단).
     detail 은 한 줄 요약(작업 요약·승인 도구/요약·질문·오류 사유), nav 는 클릭 시 이동할 대화방/예약. */
  function toastOneLine(text, limit) {
    var t = String(text || "").replace(/\s+/g, " ").trim();
    var n = limit || 120;
    return t.length > n ? t.slice(0, n - 1).trim() + "…" : t;
  }
  /* 사용자가 지금 이 대화방을 보고 있고 창이 포커스 상태인지 — 그러면 불필요한 윈도우 토스트를 띄우지 않는다. */
  function viewingNavTarget(nav) {
    var st = (H().state || {});
    if (!nav || nav.view === "cron" || nav.job_id) return false;
    var sid = String(nav.session_id || "");
    if (!sid) return false;
    return st.view === "chat" && String(currentSessionId || "") === sid;
  }
  function desktopToast(kind, detail, nav, name) {
    try {
      if (viewingNavTarget(nav) && document.hasFocus() && !document.hidden) return;
      if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.notify === "function") {
        window.pywebview.api.notify(kind, detail || "", nav || null, "", name || "").catch(function () { /* 알림 실패는 무시 */ });
      }
    } catch (err) { /* ignore */ }
  }
  var toastShown = {};
  function desktopToastOnce(key, kind, detail, nav, name) {
    if (key && toastShown[key]) return;
    if (key) toastShown[key] = true;
    desktopToast(kind, detail, nav, name);
  }
  /* 실행 중 마지막으로 받은 오류 문구 — 실패 알림의 한 줄 요약에 쓴다. */
  var errorTexts = {};
  function approvalToastDetail(data) {
    var tool = "";
    try { tool = toolLabel(data.tool) || ""; } catch (err) { tool = ""; }
    tool = String(tool || (data && data.tool) || "").trim();
    var sum = toastOneLine((data && data.summary) || "", 90);
    if (tool && sum && sum !== tool) return tool + " · " + sum;
    return sum || tool || "도구 실행";
  }
  function loginToastDetail(data) {
    var site = toastOneLine((data && data.site) || "", 60);
    return (site ? "보안 로그인 · " + site : "보안 로그인") + " — 로그인이 필요해요";
  }
  /* 완료 알림의 작업 요약 — 이번 실행의 마지막 답변 첫 줄(없으면 빈 문자열 → 기본 문구). */
  function lastAssistantToastSummary(runId) {
    try {
      var box = messagesBox();
      if (!box) return "";
      var rows = box.querySelectorAll(".msg.assistant");
      var pick = null;
      for (var i = rows.length - 1; i >= 0; i--) {
        var rid = rows[i].getAttribute("data-run-id");
        if (runId && rid && rid !== String(runId)) continue;
        pick = rows[i]; break;
      }
      if (!pick) return "";
      var bubble = pick.querySelector(".bubble");
      return toastOneLine(bubble ? bubble.textContent : pick.textContent, 110);
    } catch (err) { return ""; }
  }

  function appendNote(text, kind) {
    var box = messagesBox();
    if (!box) return;
    /* v0.5.6: 이미 처리된 승인 재전송으로 생기는 409 문구는 화면에 쌓지 않는다(백엔드도 멱등 200). */
    if (/지금 기다리는 승인 요청이 아닙니다|이미 처리된 승인입니다/.test(String(text || ""))) return;
    /* 같은 오류/안내 노트가 연속으로 두 번 렌더링되는 것 방지(SSE error + 종료 후 상태 재확인 등) */
    var last = box.lastElementChild;
    if (last && last.classList && last.classList.contains("note") && last.textContent.trim() === String(text || "").trim()) {
      scrollToBottom();
      return;
    }
    hideEmpty();
    var el = document.createElement("div");
    el.className = "note" + (kind ? " " + kind : "");
    el.innerHTML = H().ph(kind === "error" ? "warning-circle" : (kind === "ok" ? "check" : "info")) + "<span></span>";
    el.querySelector("span").textContent = text;
    box.appendChild(el);
    scrollToBottom();
  }

  /* ── M4-2 D6·D7: 도구 진행 칩(그룹 묶기 · 접기/펼치기 · 재생) ── */
  function makeChipEl(text, kind, iconName, title) {
    var chip = document.createElement("div");
    chip.className = "chip" + (kind ? " " + kind : "");
    chip.innerHTML = H().ph(iconName || "check") + "<span></span>";
    chip.querySelector("span").textContent = text;
    if (title) chip.title = title;
    return chip;
  }
  function findGroup(box, runId) {
    if (!box || !runId) return null;
    var groups = box.querySelectorAll(".activity-group[data-run-id]");
    for (var i = groups.length - 1; i >= 0; i--) {
      if (groups[i].getAttribute("data-run-id") === String(runId)) return groups[i];
    }
    return null;
  }
  function groupHasKey(group, key) {
    if (!group || !key) return false;
    var chips = group.querySelectorAll(".activity-chips .chip");
    for (var i = 0; i < chips.length; i++) {
      if (chips[i].getAttribute("data-ev-key") === key) return true;
    }
    return false;
  }
  function refreshGroup(group) {
    if (!group) return;
    var btn = group.querySelector(".activity-toggle");
    var wrap = group.querySelector(".activity-chips");
    if (!btn || !wrap) return;
    var chips = [];
    for (var i = 0; i < wrap.children.length; i++) {
      if (wrap.children[i].classList.contains("chip")) chips.push(wrap.children[i]);
    }
    /* v0.7.2: 단계 수에는 도구 단계 칩만 센다(스킬 사용 칩은 단계 수에 넣지 않아 하단 요약과 맞춘다). */
    var toolChips = chips.filter(function (c) { return !c.classList.contains("skill"); });
    var n = toolChips.length;
    var done = group.classList.contains("done");
    var expanded = group.getAttribute("data-expanded") === "1";
    if (!n) { btn.hidden = true; wrap.hidden = true; return; }
    if (done && n === 1) {
      /* 1단계뿐이면 지금처럼 칩 하나만 보여 준다 */
      btn.hidden = true; wrap.hidden = false;
      chips.forEach(function (c) { c.hidden = false; });
      return;
    }
    if (done) {
      var fails = Number(group.getAttribute("data-failures") || 0);
      btn.hidden = false;
      btn.textContent = "도구 " + n + "단계" + (fails ? " · 실패 " + fails : "") + (expanded ? " ▾" : " ▸");
      btn.setAttribute("aria-expanded", expanded ? "true" : "false");
      wrap.hidden = !expanded;
      chips.forEach(function (c) { c.hidden = false; });
      return;
    }
    var showOlder = expanded || n <= 2;
    btn.hidden = n <= 2;
    if (n > 2) {
      btn.textContent = (expanded ? "전체 접기" : "이전 " + (n - 2) + "단계") + (expanded ? " ▾" : " ▸");
      btn.setAttribute("aria-expanded", expanded ? "true" : "false");
    }
    wrap.hidden = false;
    chips.forEach(function (c, idx) { c.hidden = !(showOlder || idx >= n - 2); });
  }
  function ensureGroup(box, runId) {
    var group = findGroup(box, runId);
    if (group) return group;
    group = document.createElement("div");
    group.className = "activity-group running";
    group.setAttribute("data-run-id", String(runId));
    group.setAttribute("data-expanded", "0");
    group.setAttribute("data-failures", "0");
    group.innerHTML = '<button class="activity-toggle" type="button" aria-expanded="false"></button><div class="activity-chips"></div>';
    group.querySelector(".activity-toggle").addEventListener("click", function () {
      group.setAttribute("data-expanded", group.getAttribute("data-expanded") === "1" ? "0" : "1");
      refreshGroup(group);
    });
    var typingEl = box.querySelector("#run-typing");
    if (typingEl) box.insertBefore(group, typingEl); else box.appendChild(group);
    return group;
  }
  function appendChipToGroup(group, text, kind, iconName, key, title) {
    if (!group) return;
    if (key && groupHasKey(group, key)) return;  /* 재생+실시간 중복 방지 */
    var wrap = group.querySelector(".activity-chips");
    var chip = makeChipEl(text, kind, iconName, title);
    if (key) chip.setAttribute("data-ev-key", key);
    wrap.appendChild(chip);
    if (kind === "fail") {
      group.setAttribute("data-failures", String(Number(group.getAttribute("data-failures") || 0) + 1));
      group.setAttribute("data-failed-keys", ((group.getAttribute("data-failed-keys") || "") + "|" + key).replace(/\|\|+/g, "|"));
    }
    refreshGroup(group);
  }
  function addChip(text, kind, iconName, opts) {
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    opts = opts || {};
    var cfg = displayCfg();
    if (!cfg.grouping || !opts.runId) {
      var act = box.querySelector(".activity");
      if (!act) {
        act = document.createElement("div");
        act.className = "activity";
        var typing = box.querySelector("#run-typing");
        if (typing) box.insertBefore(act, typing); else box.appendChild(act);
      }
      /* v0.5.6: 이벤트 ID 기준 중복 칩 방지(재생+실시간, 재접속 replay) */
      if (opts.evKey) {
        var old = act.querySelectorAll(".chip");
        for (var oi = 0; oi < old.length; oi++) {
          if (old[oi].getAttribute("data-ev-key") === opts.evKey) { scrollToBottom(); return; }
        }
      }
      var chipEl = makeChipEl(text, kind, iconName, opts.title);
      if (opts.evKey) chipEl.setAttribute("data-ev-key", opts.evKey);
      act.appendChild(chipEl);
      scrollToBottom();
      return;
    }
    var group = ensureGroup(box, opts.runId);
    appendChipToGroup(group, text, kind, iconName, opts.evKey || "", opts.title);
    scrollToBottom();
  }
  function finishToolGroup(runId) {
    var box = messagesBox();
    if (!box) return;
    var group = findGroup(box, runId);
    if (!group) return;
    group.classList.remove("running");
    group.classList.add("done");
    group.setAttribute("data-expanded", "0");
    group.setAttribute("aria-expanded", "0");
    group.querySelector(".activity-toggle").setAttribute("aria-expanded", "false");
    refreshGroup(group);
  }

    /* v0.5.6: 화면 전환 뒤에도 경과 시간은 백엔드 실행 시작 시각(started_at) 기준 — 0초로 초기화하지 않는다 */
    function parseStartedAt(st) {
      var raw = st && (st.started_at || st.created_at);
      var ts = raw ? Date.parse(raw) : NaN;
      return isFinite(ts) ? ts : 0;
    }
    /* UX4: 살아 있는 로딩 상태 머신 — 상단 필 + 말풍선 타이핑(점 모션·단계·경과 초) */
    function liveElapsedText() {
      var sec = Math.max(0, Math.floor((Date.now() - (live.started || Date.now())) / 1000));
    if (sec >= 60) return Math.floor(sec / 60) + "분 " + String(sec % 60).padStart(2, "0") + "초";
    return sec + "초";
  }
  function renderLive() {
    var labelEl = $("run-typing-label");
    var elapsedEl = $("run-typing-elapsed");
    if (!live.state) return;
    if (labelEl) labelEl.textContent = live.label;
    if (elapsedEl) elapsedEl.textContent = (live.state === "approval" || live.state === "waiting") ? "" : liveElapsedText();
  }
  function setLive(state, label) {
    var changed = (state !== live.state) || (label && label !== live.label);
    /* v0.5.6: 상태(도구↔생각↔작성)가 바뀌어도 경과 시간은 실행 시작 시각 그대로 이어 간다. */
    if (!live.started) live.started = (run && run.startedAt) || Date.now();
    live.state = state || "";
    live.label = label || "";
    if (live.timer) { clearInterval(live.timer); live.timer = null; }
    if (live.state) live.timer = setInterval(renderLive, 250);
    renderLive();
    if (changed && !$("run-typing") && live.state && run.busy) showTyping();
  }
  function clearLive() {
    if (live.timer) { clearInterval(live.timer); live.timer = null; }
    live.state = ""; live.label = ""; live.started = 0;
    renderLive();
  }
  function liveStateForTool(tool) { return "도구 실행 중 · " + toolLabel(tool); }

  /* 진행 중 표시: 점 3개 모션 + 단계 라벨 + 경과 초 */
  function showTyping() {
    var box = messagesBox();
    if (!box) return;
    var el = $("run-typing");
    if (!el) {
      el = document.createElement("div");
      el.className = "typing";
      el.id = "run-typing";
      el.innerHTML = '<span class="typing-dots" aria-hidden="true"><i></i><i></i><i></i></span>' +
        '<span class="typing-text"><span id="run-typing-label" class="shimmer-text">콜리가 생각하고 있어요…</span> <span id="run-typing-elapsed" class="typing-elapsed"></span></span>';
      box.appendChild(el);
    }
    if (!live.state) {
      live.state = "think"; live.label = "생각 중…";
      if (!live.started) live.started = (run && run.startedAt) || Date.now();
    }
    if (!live.timer) live.timer = setInterval(renderLive, 250);
    renderLive();
    scrollToBottom();
  }

  function hideTyping() {
    if (humanPending.count > 0) return;  /* M3-11 B8: 지연 중인 답이 아직 화면에 안 떴다 */
    var el = $("run-typing");
    if (el) el.remove();
    clearLive();
  }

  /* ── 대화 불러오기 ─────────────────────────────────────── */
  /* M3-8 D4: 저장된 skill_updated 이벤트를 대화 열 때 노트로 재생(토스트 없이) */
  function replaySkillNotes(sid) {
    H().api("/api/sessions/" + encodeURIComponent(sid) + "/notes").then(function (res) {
      if (currentSessionId !== sid) return;
      var box = messagesBox();
      if (!box) return;
      ((res && res.events) || []).forEach(function (ev) {
        if (ev && ev.type === "skill_updated" && ev.data) appendSkillUpdated(ev.data, { silent: true });
      });
    }).catch(function () { /* 노트 재생 실패는 대화 표시에 영향을 주지 않는다 */ });
  }

  /* M4-2 D7: 저장된 도구 단계 이벤트(step·skill_used)를 그룹으로 재생한다 */
  function replayToolSteps(sid) {
    H().api("/api/sessions/" + encodeURIComponent(sid) + "/tool-steps").then(function (res) {
      if (currentSessionId !== sid) return;
      var box = messagesBox();
      if (!box) return;
      var cfg = displayCfg();
      ((res && res.runs) || []).forEach(function (bucket) {
        if (!bucket || !bucket.run_id || !bucket.events || !bucket.events.length) return;
        var rid = String(bucket.run_id);
        var live = (run.id === rid && run.busy);
        if (!cfg.grouping) {
          /* 그룹 끔: 낱개 칩을 한 덩어리(.activity)로 재생 */
          var act = document.createElement("div");
          act.className = "activity";
          bucket.events.forEach(function (ev) { if (ev.type === "browser_shot") appendBrowserShot(ev); else renderReplayChip(act, ev, rid, cfg); });
          var row0 = findAssistantRowByRun(box, rid);
          if (row0) box.insertBefore(act, row0); else box.appendChild(act);
          return;
        }
        var group = ensureGroup(box, rid);
        group.classList.remove("done");
        group.classList.add("running");
        group.setAttribute("data-expanded", "0");
        bucket.events.forEach(function (ev) {
          if (ev.type === "step") {
            var no = Number(ev.step_no || 0) + 1;
            var rawArg = String(ev.summary || "");
            var full = "[" + no + "] " + toolLabel(ev.tool) + " · " + rawArg + (ev.ok === false ? " (실패)" : "");
            var shownReplay = "[" + no + "] " + toolLabel(ev.tool) + " · " + clipPreview(rawArg) + (ev.ok === false ? " (실패)" : "");
            appendChipToGroup(group, shownReplay, ev.ok === false ? "fail" : "ok",
              ev.ok === false ? "x" : "check", rid + ":step:" + String(ev.step_no) + ":" + String(ev.event_id || ev.tool || ""), full);
          } else if (ev.type === "skill_used") {
            appendChipToGroup(group, "스킬 사용 · " + skillLabel(ev.slug, ev.name) + " (누적 " + (ev.use_count || 0) + "회)",
              "skill", "sparkle", rid + ":skill:" + String(ev.step_no) + ":" + String(ev.slug || "") + ":" + String(ev.event_id || ""));
          } else if (ev.type === "browser_shot") {
            appendBrowserShot(ev);
          }
        });
        if (live) {
          group.setAttribute("data-expanded", "1");  /* 새로고침 직후 진행 중이면 이력 펼침 */
          refreshGroup(group);
        } else {
          group.classList.remove("running");
          group.classList.add("done");
          group.setAttribute("data-expanded", "0");
          refreshGroup(group);
        }
        var row = findAssistantRowByRun(box, rid);
        if (row && group.nextSibling !== row) {
          /* 그룹은 해당 실행의 답변 말풍선 바로 위에 둔다 */
          if (group.nextElementSibling !== row) box.insertBefore(group, row);
        }
      });
    }).catch(function () { /* 재생 실패는 대화 표시에 영향 없음 */ });
  }
  function renderReplayChip(act, ev, rid, cfg) {
    if (ev.type === "step") {
      var no = Number(ev.step_no || 0) + 1;
      var rawArg = String(ev.summary || "");
      var full = "[" + no + "] " + toolLabel(ev.tool) + " · " + rawArg + (ev.ok === false ? " (실패)" : "");
      var shownFlat = "[" + no + "] " + toolLabel(ev.tool) + " · " + clipPreview(rawArg) + (ev.ok === false ? " (실패)" : "");
      var flatKey = rid + ":step:" + String(ev.step_no) + ":" + String(ev.event_id || ev.tool || "");
      var oldFlat = act.querySelectorAll(".chip");
      for (var fi = 0; fi < oldFlat.length; fi++) {
        if (oldFlat[fi].getAttribute("data-ev-key") === flatKey) return;
      }
      var chip = makeChipEl(shownFlat, ev.ok === false ? "fail" : "ok",
        ev.ok === false ? "x" : "check", full);
      chip.setAttribute("data-ev-key", flatKey);
      act.appendChild(chip);
    } else if (ev.type === "skill_used") {
      var skKey = rid + ":skill:" + String(ev.step_no) + ":" + String(ev.slug || "") + ":" + String(ev.event_id || "");
      var oldSk = act.querySelectorAll(".chip");
      for (var si = 0; si < oldSk.length; si++) {
        if (oldSk[si].getAttribute("data-ev-key") === skKey) return;
      }
      var sk = makeChipEl("스킬 사용 · " + skillLabel(ev.slug, ev.name) + " (누적 " + (ev.use_count || 0) + "회)", "skill", "sparkle");
      sk.setAttribute("data-ev-key", skKey);
      act.appendChild(sk);
    }
  }

  function loadMessages(sid) {
    H().api("/api/sessions/" + encodeURIComponent(sid) + "/messages").then(function (rows) {
      if (currentSessionId !== sid) return;
      var box = messagesBox();
      if (!box) return;
      box.innerHTML = "";
      runResultFiles = {}; resultFilesLoaded = {}; autoSaveByRun = {};
      var list = rows || [];
      list.forEach(function (m) {
        var extra = (m.role === "assistant") ? { runId: m.run_id, summary: m.summary } : null;
        if (m.role === "user" || m.role === "assistant") {
          var rowEl = appendBubble(m.role, m.content, m.id, m.attachments || [], m.created_at, m.usage, extra);
          if (m.role === "assistant" && m.run_id) hydrateResultFiles(rowEl, m.run_id);
        }
      });
      if (list.length) hideEmpty(); else showEmpty();
      updateComposer();
      replaySkillNotes(sid);
      replayToolSteps(sid);
      rollbackShown = {}; undoShown = {}; shotShown = {};
      for (var ri = list.length - 1; ri >= 0; ri--) {
        if (list[ri].run_id) { maybeShowRollback(list[ri].run_id, "completed"); break; }
      }
      var last = list.length ? list[list.length - 1] : null;
      if (last && last.role === "user" && last.run_id) {
        H().api("/api/runs/" + encodeURIComponent(last.run_id)).then(function (st) {
          if (currentSessionId !== sid) return;
          /* v0.6.2(B2): 대화를 다시 열 때 이전 화면의 처리 기록이 남아 승인·질문·직접조작·로그인 카드가 사라지지 않게 초기화한다.
             서버가 알려 준 처리 완료 승인만 다시 기억하고, 재연결 중복 방지(seenEventIds)는 스트림 안에서만 유지한다. */
          handledApprovalIds = {};
          delete seenEventIds[String(last.run_id)];
          delete pendingApprovalBadges[String(last.run_id)];
          rememberApprovalDecisions(st && st.approval_decisions);  /* v0.5.6: 처리된 승인 replay 카드 방지 */
          if (["waiting_approval", "waiting_input", "created", "queued", "running"].indexOf(st.status) >= 0) {
            run.id = last.run_id; run.lastId = 0; setBusy(true);
            resetProgress(last.run_id, st.plan_total);
            /* v0.5.6: 방을 다시 열 때 백엔드 실행 시작 시각(started_at)으로 타이머를 복원한다. */
            run.startedAt = parseStartedAt(st);
            live.started = run.startedAt || Date.now();
            /* v0.5.6: 지난 조작 요청 카드 replay 필터 — 현재 대기 중 입력 카드 이벤트만 다시 그린다 */
            run.replayCutoff = Number(st.last_event_id || 0);
            run.pendingInputEventId = st.status === "waiting_input" ? Number(st.pending_input_event_id || 0) : 0;
            if (run.pendingInputEventId) delete handledInputCards[String(run.pendingInputEventId)];
            showTyping();
            if (st.goal_mode) startGoalStatus(st);
            attachRun(last.run_id, 0);
          } else if (st.status === "failed" && st.stop_reason === "max_steps_exceeded") {
            hideTyping(); clearLive(); setBusy(false);
            showContinueNote(last.run_id, st);
          } else if (st.status === "failed" && st.error) {
            hideTyping(); clearLive(); setBusy(false);
            appendNote("지난 실행이 실패했어요: " + st.error, "error");
          } else {
            /* 이미 완료/중지된 실행 — 답변 작성 중 표시를 다시 띄우지 않는다. */
            hideTyping(); clearLive(); setBusy(false);
          }
        }).catch(function () {});
      }
    }).catch(function (err) {
      var box = messagesBox();
      if (box) {
        hideEmpty();
        box.innerHTML = '<div class="note error">' + H().ph("warning-circle") + "<span>" + H().esc(H().errText(err, "대화를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.")) + "</span></div>";
      }
    });
  }

  /* ── SSE 스트림 ────────────────────────────────────────── */
  function streamUrl(runId, lastId, postRun) {
    return "/api/runs/" + encodeURIComponent(runId) + "/events?token=" + encodeURIComponent(H().state.token) +
      "&last_event_id=" + (lastId || 0) + (postRun ? "&post_run=1" : "");
  }

  function closeStreams() {
    if (run.es) { try { run.es.close(); } catch (err) { /* ignore */ } run.es = null; }
    if (run.watchEs) { try { run.watchEs.close(); } catch (err) { /* ignore */ } run.watchEs = null; }
    if (run.watchTimer) { clearTimeout(run.watchTimer); run.watchTimer = null; }
  }

  function attachRun(runId, lastId) {
    if (run.es) { try { run.es.close(); } catch (err) { /* ignore */ } run.es = null; }
    run.id = runId;
    currentRunIdGuess = String(runId || "");
    run.lastId = lastId || 0;
    var es = new EventSource(streamUrl(runId, run.lastId));
    run.es = es;
    syncGoalStatus(runId);  // M3-7: 자율 목표 실행이면 턴·시간 상태 줄을 켠다
    EVENT_TYPES.forEach(function (type) {
      es.addEventListener(type, function (ev) {
        if (run.es !== es) return;
        /* "error" 라는 이름은 서버가 보내는 event: error 와 연결 오류(네이티브)가 겹친다 — data 가 있는 것만 서버 이벤트 */
        if (type === "error" && typeof ev.data !== "string") return;
        var evId = ev.lastEventId ? String(ev.lastEventId) : "";
        if (ev.lastEventId) run.lastId = Math.max(run.lastId, Number(ev.lastEventId) || 0);
        /* v0.5.6: 같은 이벤트 ID가 재접속 replay 로 두 번 와도 한 번만 처리한다 */
        if (evId) {
          var seenRun = seenEventIds[String(runId)] || (seenEventIds[String(runId)] = {});
          if (seenRun[evId]) return;
          seenRun[evId] = true;
        }
        var data = {};
        try { data = JSON.parse(ev.data || "{}"); } catch (err) { data = {}; }
        handleEvent(type, data, runId, evId);
      });
    });
    es.onopen = function () {
      if (run.es === es) run.retries = 0;
    };
    es.onerror = function () {
      if (run.es !== es) return;
      try { es.close(); } catch (err) { /* ignore */ }
      run.es = null;
      if (!run.busy || run.id !== runId) return;
      /* 스트림이 승인·질문 대기로 닫혔거나 잠깐 끊겼다 → 상태를 확인해서 이어 붙인다.
         무한 재시도를 막기 위해 지수 backoff + 최대 10회 상한을 둔다. */
      function retryAttach(baseDelay) {
        if (!run.busy || run.id !== runId) return;
        run.retries = Number(run.retries || 0);
        if (run.retries >= 10) {
          /* v0.6.2(B7): 재시도 상한을 넘으면 잠금을 풀고 다시 연결 안내를 남긴다. */
          run.busy = false;
          setBusy(false);
          hideTyping();
          clearLive();
          var box = messagesBox();
          if (box) {
            hideEmpty();
            var note = document.createElement("div");
            note.className = "note error";
            note.innerHTML = H().ph("warning-circle") + "<span>서버와 연결이 끊겼어요. </span>";
            var retryBtn = document.createElement("button");
            retryBtn.type = "button";
            retryBtn.className = "inline-link";
            retryBtn.textContent = "다시 연결";
            retryBtn.addEventListener("click", function () {
              if (run.busy) return;
              note.remove();
              setBusy(true);
              showTyping();
              run.retries = 0;
              run.lastId = 0;
              delete seenEventIds[String(runId)];
              attachRun(runId, 0);
            });
            note.appendChild(retryBtn);
            box.appendChild(note);
            scrollToBottom();
          }
          return;
        }
        var delay = Math.min(baseDelay * Math.pow(1.6, run.retries), 10000);
        run.retries += 1;
        setTimeout(function () { if (run.busy && run.id === runId) attachRun(runId, run.lastId); }, delay);
      }
      H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
        if (!run.busy || run.id !== runId) return;
        if (st.status === "waiting_approval" || st.status === "waiting_input") {
          /* v0.6.2(B7): 카드가 DOM 에 없으면(화면 전환·재진입 등) replay 기록을 지우고 카드를 다시 만든다. */
          var box = messagesBox();
          var hasCard = false;
          if (st.status === "waiting_approval") {
            hasCard = !!(box && box.querySelector(".approval-card"));
          } else {
            hasCard = !!(box && box.querySelector(".takeover-card, .login-card, .question-card, .allow-folder-card"));
          }
          if (hasCard) return;
          delete seenEventIds[String(runId)];
          run.replayCutoff = Number(st.last_event_id || 0);
          run.pendingInputEventId = st.status === "waiting_input" ? Number(st.pending_input_event_id || 0) : 0;
          if (run.pendingInputEventId) delete handledInputCards[String(run.pendingInputEventId)];
          var targetId = st.status === "waiting_input"
            ? Number(st.pending_input_event_id || 0)
            : Number(st.last_event_id || 0);
          attachRun(runId, Math.max(0, targetId - 1));
          return;
        }
        if (st.status === "completed" || st.status === "failed" || st.status === "canceled") {
          if (st.status !== "completed" && st.error) appendNote("문제가 생겼어요: " + st.error, "error");
          finishRun(st.status, runId);
          return;
        }
        retryAttach(700);
      }).catch(function () {
        retryAttach(1200);
      });
    };
  }

  function handleEvent(type, data, runId, eventId) {
    if (runId) currentRunIdGuess = String(runId);
    if (type === "retry") {
      /* v0.6.0: 서버가 혼잡해 재시도하는 중 — 상태 문구를 실시간으로 교체(다음 step/token/message/done/error 에서 정리) */
      var retryText = (data && data.text) || "서버가 혼잡해 다시 연결하는 중이에요…";
      setLive("retry", retryText);
      showTyping();
    } else if (type === "step_start") {
      setLive("tool", liveStateForTool(data.tool));
      showTyping();
      progressOnStepStart(runId, data);
    } else if (type === "step") {
      hideTyping();
      progressOnStep(runId, data);
      rememberResultFiles(runId, data.files);
      forgetResultFiles(runId, data.removed_files);
      setLive("think", "생각 중…");
      showTyping();
      if (goalRun.id === runId) goalRun.step = Math.min(goalRun.max || 999, Number(data.step_no || 0) + 1);
      var stepNo = Number(data.step_no) || 0;
      var prefix = "[" + (stepNo + 1) + "] " + toolLabel(data.tool);
      var rawArg = String(data.summary || "");
      var shown = prefix + " · " + clipPreview(rawArg) + (data.ok === false ? " (실패)" : "");
      var fullChip = prefix + " · " + rawArg + (data.ok === false ? " (실패)" : "");
      /* v0.5.6: 중복 칩 제거는 이벤트 ID 기준(서버 step 이벤트 id == SSE lastEventId == 재생 event_id) */
      var stepKeyId = String(eventId || data.event_id || data.call_id || data.tool || "");
      addChip(shown, data.ok === false ? "fail" : "ok", data.ok === false ? "x" : "check",
        { runId: runId, evKey: runId + ":step:" + String(stepNo) + ":" + stepKeyId, title: fullChip });
      var pend = pendingApprovalBadges[String(runId)];
      if (pend) {
        if (!pend.callId || String(data.call_id || "").indexOf(String(pend.callId)) >= 0) {
          var boxP = messagesBox();
          if (boxP) {
            var allChips = boxP.querySelectorAll(".activity-group .chip, .activity .chip");
            if (allChips.length) {
              showApprovalBadgeOnce(pend.approvalId, allChips[allChips.length - 1], pend.text, pend.title);
              delete pendingApprovalBadges[String(runId)];
            }
          }
        }
      }
    } else if (type === "skill_used") {
      addChip("스킬 사용 · " + skillLabel(data.slug, data.name) + " (누적 " + (data.use_count || 0) + "회)", "skill", "sparkle",
        { runId: runId, evKey: runId + ":skill:" + String(data.step_no) + ":" + String(data.slug || "") + ":" + String(eventId || data.event_id || "") });
    } else if (type === "approval") {
      if (handledApprovalIds[String(data.approval_id || "")]) return;  /* 이미 처리된 승인 카드 replay 무시 */
      hideTyping();
      live.state = "approval"; live.label = "승인을 기다리는 중…";
      if (!live.started) live.started = (run && run.startedAt) || Date.now();
      renderLive();
      showApprovalCard(data, runId);
      desktopToastOnce("approval:" + String(data.approval_id || ""), "approval", approvalToastDetail(data),
        { view: "chat", session_id: currentSessionId, run_id: runId, approval_id: data.approval_id, kind: "approval" });
    } else if (type === "approval_auto") {
      /* 스마트 모드에서 안전한 동작을 바로 실행한 것을 칩으로 알린다. */
      var autoTool = data && data.tool ? toolLabel(data.tool) : "도구";
      addChip("안전해서 바로 실행했어요 · " + autoTool, "ok", "check",
        { runId: runId, evKey: runId + ":approval-auto:" + String((data && data.step_no != null) ? data.step_no : eventId || "") + ":" + String(data && data.summary || "").slice(0, 80),
          title: data && data.reason ? "안전해서 바로 실행했어요: " + data.reason : "안전해서 바로 실행했어요" });
    } else if (type === "allow_folder") {
      if (isReplayedInputCard(eventId)) return;
      hideTyping();
      live.state = "waiting"; live.label = "폴더 허용을 기다리는 중…"; renderLive();
      showAllowFolderCard(data, runId);
      if (eventId && Number(eventId) === Number(run.pendingInputEventId || 0)) run.pendingInputEventId = 0;
      desktopToastOnce("approval:folder:" + String(runId) + ":" + String(data.path || ""), "approval",
        "폴더 접근 허용 · " + toastOneLine(data.path || "", 90),
        { view: "chat", session_id: currentSessionId, run_id: runId, kind: "approval" });
    } else if (type === "question") {
      if (isReplayedInputCard(eventId)) return;
      hideTyping();
      live.state = "waiting"; live.label = "입력을 기다리는 중…"; renderLive();
      showQuestionCard(data, runId);
      if (eventId && Number(eventId) === Number(run.pendingInputEventId || 0)) run.pendingInputEventId = 0;
      desktopToastOnce("input:question:" + String(runId) + ":" + toastOneLine(data.question || "", 40), "input",
        toastOneLine(data.question || "콜리가 확인할 내용을 물어보고 있어요.", 140),
        { view: "chat", session_id: currentSessionId, run_id: runId, kind: "input" });
    } else if (type === "message") {
      clearLive();
      clearStream();
      lastAssistantMessageId = data.message_id || null;
      var delay = humanDelayMs();
      if (delay > 0) {
        /* M3-11 B8: 타이핑 지연 연출 — '생각 중' 표시를 유지한 채 잠깐 뒤에 답을 보여 준다 */
        humanPending.count += 1;
        showTyping();  /* 단계 칩 뒤에 사라진 '생각 중' 표시를 지연 동안 다시 보여 준다 */
        var msgText = data.text || "", msgId = data.message_id, rid = runId;
        var timer = setTimeout(function () {
          humanPending.count = Math.max(0, humanPending.count - 1);
          var mrow = appendBubble("assistant", msgText, msgId, [], new Date().toISOString(), null, { runId: rid });
          attachResultFiles(mrow, rid);
          attachRunUsage(rid, msgId);
          if (humanPending.count === 0) hideTyping();
        }, delay);
        humanPending.timers.push(timer);
      } else {
        hideTyping();
        var arow = appendBubble("assistant", data.text || "", data.message_id, [], null, null, { runId: runId });
        attachResultFiles(arow, runId);
      }
    } else if (type === "token") {
      if (displayCfg().delayOn) return;  /* 지연 연출 중에는 조각을 숨기고 완성된 답만 잠깐 뒤에 보여 준다 */
      hideTyping();
      setLive("writing", "답변 작성 중…"); showTyping();
      appendStream(data.delta || "");
    } else if (type === "token_reset") {
      clearStream();
    } else if (type === "title") {
      /* M3-4 D1: 백그라운드에서 지은 새 제목 — 사이드바와 상단 제목을 새로고침 */
      if (typeof H().loadSessions === "function") H().loadSessions();
    } else if (type === "notice") {
      var noticeText = data.text || "";
      appendNote(noticeText, "ok");
      if (runId && /^승인됐어요/.test(noticeText)) {
        /* v0.6.3: 직접 조작 카드가 떠 있으면 이 승인 완료 안내를 잠시 숨겨 두었다가
           [다 했어요 · 계속하기]를 눌렀을 때 보여 준다(카드 위에 먼저 뜨는 혼동 방지). */
        var noteBox = messagesBox();
        var lastNote = noteBox && noteBox.lastElementChild;
        if (lastNote && lastNote.classList && lastNote.classList.contains("note")) {
          lastNote.setAttribute("data-approval-note", String(runId));
          if (noteBox.querySelector('.takeover-card[data-takeover-run="' + String(runId).replace(/"/g, "") + '"]') ||
              noteBox.querySelector('.login-card[data-login-run="' + String(runId).replace(/"/g, "") + '"]')) {
            holdApprovalNotices(runId);
          }
        }
      }
    } else if (type === "error") {
      hideTyping();
      if (runId) errorTexts[String(runId)] = data.message || "";
      /* v0.5.5 (2위): 모델 미설정은 막다른 에러 대신 연결 마법사로 안내하고, 연결하면 방금 문장을 다시 보낸다. */
      if (data && (data.code === "no_model" || String(data.message || "").indexOf("모델이 아직 정해지지 않았어요") >= 0)) {
        appendConnectNote();
      } else {
        appendNote("문제가 생겼어요: " + (data.message || ""), "error");
      }
    } else if (type === "done") {
      hideTyping();
      clearLive();
      finishRun(data.status || "completed", runId, !!data.cron);
    } else if (type === "skill_saved") {
      appendSkillSaved(data);
    } else if (type === "skill_updated") {
      appendSkillUpdated(data);
    } else if (type === "skill_suggested") {
      appendSkillSuggestion(data);
    } else if (type === "memory_saved") {
      noteAutoSave(runId, "memory", (data.texts || []).length || 1);
    } else if (type === "memory_suggested") {
      appendMemorySuggestion(data, runId);
    } else if (type === "browser_takeover") {
      if (isReplayedInputCard(eventId)) return;
      if (eventId && handledInputCards[String(eventId)]) return;
      hideTyping();
      var twoFa = !!(data && (data.two_factor === true || data.kind === "browser_takeover_2fa" || data.kind === "two_factor"));
      live.state = "waiting";
      live.label = twoFa ? "휴대폰 2단계 인증을 기다리는 중…" : "직접 조작을 기다리는 중…";
      renderLive();
      showTakeoverCard(data, runId, eventId);
      holdApprovalNotices(runId);
      if (eventId && Number(eventId) === Number(run.pendingInputEventId || 0)) run.pendingInputEventId = 0;
      if (!twoFa) desktopToastOnce("input:takeover:" + String(runId) + ":" + String(eventId || ""), "input",
        "브라우저에서 직접 해 주세요 · " + toastOneLine(data.reason || data.expect || "", 100),
        { view: "chat", session_id: currentSessionId, run_id: runId, kind: "input" });
    } else if (type === "browser_login") {
      if (isReplayedInputCard(eventId)) return;
      if (eventId && handledInputCards[String(eventId)]) return;
      hideTyping();
      showLoginCard(data, runId);
      holdApprovalNotices(runId);
      if (eventId && Number(eventId) === Number(run.pendingInputEventId || 0)) run.pendingInputEventId = 0;
      desktopToastOnce("input:login:" + String(runId) + ":" + String(data.site || ""), "input", loginToastDetail(data),
        { view: "chat", session_id: currentSessionId, run_id: runId, kind: "input" });
    } else if (type === "browser_login_consent") {
      showLoginConsentCard(data, runId);
    } else if (type === "browser_login_filled") {
      /* v0.6.2(B9): 금고에 저장한 로그인 정보를 자동으로 입력했다는 안내 */
      var fillField = data && data.field === "password" ? "비밀번호" : "아이디";
      var fillHost = data && data.host ? String(data.host) : "";
      addChip("저장한 로그인 정보를 자동으로 입력했어요 · " + (fillHost ? fillHost + " " : "") + fillField, "ok", "lock-simple",
        { runId: runId, evKey: runId + ":login-filled:" + String(fillHost) + ":" + String(fillField) + ":" + String(eventId || ""),
          title: "이 PC에 안전하게 저장된 로그인 정보를 브라우저에 입력했어요." });
    } else if (type === "browser_shot") {
      appendBrowserShot(data);
    }
  }

  function finishRun(status, runId, isCron) {
    stopGoalStatus();
    /* v0.7.0 C1: 완료면 접히며 사라지고, 취소·오류면 즉시 숨긴다 */
    hideProgress(status === "completed");
    dropApprovalNotices(runId);
    hideTyping();
    clearLive();
    clearStream();
    closeStreams();
    finishToolGroup(runId);
    run.busy = false;
    setBusy(false);
    /* v0.5.3: 상황별 윈도우 알림. 예약 실행(isCron)은 백엔드가 '예약 작업 완료' 알림을 한 번만 보내므로 여기선 건너뛴다. */
    if (!isCron) {
      var toastNav = { view: "chat", session_id: currentSessionId, run_id: runId, kind: status };
      if (status === "completed") {
        desktopToastOnce("done:" + String(runId || ""), "done", lastAssistantToastSummary(runId), toastNav);
      } else if (status === "failed") {
        desktopToastOnce("error:" + String(runId || ""), "error",
          errorTexts[String(runId || "")] || "작업이 실패했어요. 대화에서 원인을 확인해 주세요.", toastNav);
      } else if (status === "canceled") {
        desktopToastOnce("canceled:" + String(runId || ""), "canceled", "사용자가 중지했어요.", toastNav);
      }
    }
    if (status === "completed" && window.BroccoliBell && window.BroccoliBell.playComplete) {
      try { window.BroccoliBell.playComplete(); } catch (err) { /* 알림음 실패는 무시 */ }
    }
    attachRunSummary(runId);
    var box = messagesBox();
    if (box) {
      /* v0.6.2(B4): 스킬·기억 제안 카드는 질문 카드 클래스를 함께 쓰지만 실행 종료 뒤에도 눌러야 하므로 잠그지 않는다. */
      box.querySelectorAll(".approval-card button, .question-card button, .takeover-card button, .login-card button, .approval-card input, .question-card input, .login-card input").forEach(function (el) {
        if (el.closest && el.closest(".skill-suggest-card, .memory-suggest-card")) return;
        el.disabled = true;
      });
    }
    var lastId = run.lastId;
    if (status === "completed" && lastId) {
      watchPostRun(runId, lastId);
      attachRunUsage(runId);
    }
    H().refreshAfterRun();
    updateSessionAllowChip();
    updateComposer();
    maybeShowRollback(runId, status);
    maybeShowContinue(runId, status);
    var sid = currentSessionId;
    if (sid && (status === "completed" || status === "canceled")) {
      queueState.failed = null;
      setTimeout(function () { if (currentSessionId === sid && !run.busy) dispatchQueue(sid); }, 60);
    } else if (sid && status === "failed" && queueFor(sid).length) {
      queueState.failed = sid;
      renderQueueBar();
    }
  }

  /* v0.4.0: 단계 한도(max_steps)로 멈췄을 때 [이어서 계속 진행] 버튼 카드 */
  function maybeShowContinue(runId, status) {
    if (!runId || status !== "failed") return;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (info) {
      if (info && info.stop_reason === "max_steps_exceeded") showContinueNote(runId, info);
    }).catch(function () { /* 이어서 진행 정보 실패는 무시 */ });
  }

  function showContinueNote(runId, info) {
    var box = messagesBox();
    if (!box) return;
    if (box.querySelector('[data-continue-run="' + String(runId).replace(/"/g, '\\"') + '"]')) return;
    hideEmpty();
    var stepNo = Number((info && info.step_no) || 0);
    var card = document.createElement("div");
    card.className = "card continue-card";
    card.setAttribute("data-continue-run", runId);
    card.innerHTML =
      '<div class="card-head">' + H().ph("arrow-clockwise") + '단계 한도에 도달했어요</div>' +
      '<div class="card-summary">지금까지 ' + H().esc(String(stepNo)) + '단계를 진행했어요. 이어서 계속 진행하면 다음 60단계를 더 쓸 수 있어요.</div>' +
      '<div class="card-actions">' +
      '<button class="btn primary" type="button" data-act="continue-run">이어서 계속 진행</button>' +
      '</div>';
    var btn = card.querySelector('[data-act="continue-run"]');
    btn.addEventListener("click", function () {
      if (btn.disabled) return;
      btn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/continue", { method: "POST" }).then(function (res) {
        card.remove();
        appendBubble("user", "이어서 계속 진행");
        addChip("계속 진행 중", "ok", "check");
        setBusy(true);
        setLive("think", "이어서 진행 중…");
        showTyping();
        resetProgress(runId, res && res.plan_total);
        attachRun(runId, run.lastId || 0);
        if (res && res.max_steps) H().toast("다음 60단계를 이어서 진행해요");
      }).catch(function (err) {
        btn.disabled = false;
        H().toast(H().errText(err, "이어서 진행하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
    box.appendChild(card);
    scrollToBottom();
  }

  /* 완료된 실행이 파일을 바꿨으면 "이번 작업 되돌리기" 버튼을 보여 준다(체크포인트) */
  var rollbackShown = {};

  function maybeShowRollback(runId, status) {
    if (!runId || (rollbackShown[runId] && undoShown[runId])) return;
    if (status !== "completed" && status !== "failed" && status !== "canceled") return;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (info) {
      if (info && info.restorable > 0) showRollbackNote(runId, info.restorable);
      if (info && info.move_restorable > 0) showUndoMovesNote(runId, info.move_restorable);
    }).catch(function () { /* 되돌리기 정보는 실패해도 대화에 영향 없음 */ });
  }

  /* M5-1: 정리(이동)한 파일을 원래 자리로 되돌리는 노트 — 기존 되돌리기 노트와 같은 패턴 */
  var undoShown = {};

  function showUndoMovesNote(runId, count) {
    if (undoShown[runId]) return;
    undoShown[runId] = true;
    var box = messagesBox();
    if (!box) return;
    var el = document.createElement("div");
    el.className = "note ok";
    el.innerHTML = H().ph("arrow-counter-clockwise") + '<span>정리한 파일 <strong>' + H().esc(String(count)) +
      '개</strong>를 원래대로 되돌릴 수 있어요</span>';
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "inline-link";
    btn.textContent = "정리 되돌리기";
    btn.addEventListener("click", function () {
      if (btn.disabled) return;
      btn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/undo-moves", { method: "POST" }).then(function (res) {
        var parts = [];
        if (res.restored && res.restored.length) parts.push("원위치 " + res.restored.length + "개");
        if (res.failed && res.failed.length) parts.push("실패 " + res.failed.length + "개");
        var tail = res.failed && res.failed.length ? " — " + res.failed.map(function (f) { return f.error || f.path; }).join(", ") : "";
        appendNote("정리한 파일을 되돌렸어요" + (parts.length ? " (" + parts.join(", ") + ")" : " (되돌릴 파일이 없었어요)") + tail,
          res.failed && res.failed.length ? "error" : "ok");
        btn.textContent = "되돌림";
      }).catch(function (err) {
        btn.disabled = false;
        H().toast(H().errText(err, "파일을 되돌리지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
    el.appendChild(btn);
    box.appendChild(el);
    scrollToBottom();
  }

  function showRollbackNote(runId, count) {
    if (rollbackShown[runId]) return;
    rollbackShown[runId] = true;
    var box = messagesBox();
    if (!box) return;
    var el = document.createElement("div");
    el.className = "note ok";
    el.innerHTML = H().ph("arrow-counter-clockwise") + '<span>이번 작업에서 바꾼 파일 <strong>' + H().esc(String(count)) +
      '개</strong>를 되돌릴 수 있어요</span>';
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "inline-link";
    btn.textContent = "이번 작업 되돌리기";
    btn.addEventListener("click", function () {
      if (btn.disabled) return;
      btn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/rollback", { method: "POST" }).then(function (res) {
        var parts = [];
        if (res.restored && res.restored.length) parts.push("복원 " + res.restored.length + "개");
        if (res.removed && res.removed.length) parts.push("지운 파일 " + res.removed.length + "개");
        if (res.failed && res.failed.length) parts.push("실패 " + res.failed.length + "개");
        var tail = res.failed && res.failed.length ? " — " + res.failed.map(function (f) { return f.path; }).join(", ") : "";
        appendNote("파일을 되돌렸어요" + (parts.length ? " (" + parts.join(", ") + ")" : " (되돌릴 파일이 없었어요)") + tail,
          res.failed && res.failed.length ? "error" : "ok");
        btn.textContent = "되돌림";
      }).catch(function (err) {
        btn.disabled = false;
        H().toast(H().errText(err, "파일을 되돌리지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
    el.appendChild(btn);
    box.appendChild(el);
    scrollToBottom();
  }

  /* 완료(done) 뒤 백그라운드 기억·스킬 정리 결과(skill_saved 등)를 잠깐 더 받아 온다 */
  /* M3-8 D4: 완료 뒤 백그라운드 정리(기억·스킬)를 최대 15초까지 받는다 — 메인 답변·입력은 이미 풀려 있다.
     사용자가 바로 다음 메시지를 보내도 이 관찰용 스트림은 이어지고, 다른 대화로 옮겨 갈 때만 닫힌다. */
  var POST_RUN_WATCH_MS = 17000;
  function watchPostRun(runId, lastId) {
    if (run.watchEs) { try { run.watchEs.close(); } catch (err) { /* ignore */ } run.watchEs = null; }
    if (run.watchTimer) clearTimeout(run.watchTimer);
    var watchSession = currentSessionId;
    var es = new EventSource(streamUrl(runId, lastId, true));
    run.watchEs = es;
    ["skill_saved", "skill_updated", "skill_suggested", "memory_saved", "memory_suggested", "title"].forEach(function (type) {
      es.addEventListener(type, function (ev) {
        if (run.watchEs !== es) return;
        if (currentSessionId !== watchSession) return;
        var data = {};
        try { data = JSON.parse(ev.data || "{}"); } catch (err) { data = {}; }
        handleEvent(type, data, runId, ev.lastEventId ? String(ev.lastEventId) : "");
      });
    });
    es.onerror = function () {
      if (run.watchEs === es) { try { es.close(); } catch (err) { /* ignore */ } run.watchEs = null; }
    };
    run.watchTimer = setTimeout(function () {
      if (run.watchEs === es) { try { es.close(); } catch (err) { /* ignore */ } run.watchEs = null; }
    }, POST_RUN_WATCH_MS);
  }

  /* ── 카드: 승인 ────────────────────────────────────────── */
  /* D3-7: 승인 성공은 별도 초록 박스 대신 해당 도구 칩 안의 작은 배지로 합친다 */
  var pendingApprovalBadges = {};
  var handledApprovalIds = {};    /* v0.5.6: 이미 처리된 승인 ID — replay·중복 클릭 방지 */
  var approvalBadgeShown = {};    /* v0.5.6: 승인 배지는 승인 ID 당 1회만 */
  var seenEventIds = {};          /* v0.5.6: run 별 처리한 SSE 이벤트 ID */
  var handledInputCards = {};     /* v0.5.6: 처리한 조작 요청·보안 로그인 카드 이벤트 ID — 재등장 방지 */
  var deferredApprovalNotices = {}; /* v0.6.3: 직접 조작·로그인 카드가 대기 중이면 승인 완료 안내를 미뤄 둔다 */
  function holdApprovalNotices(runId) {
    var box = messagesBox();
    if (!box || !runId) return;
    var key = String(runId).replace(/"/g, "");
    box.querySelectorAll('.note.ok[data-approval-note="' + key + '"]').forEach(function (el) {
      var list = deferredApprovalNotices[String(runId)] || (deferredApprovalNotices[String(runId)] = []);
      list.push(el.textContent || "");
      el.remove();
    });
  }
  function releaseApprovalNotices(runId) {
    var list = deferredApprovalNotices[String(runId)] || [];
    delete deferredApprovalNotices[String(runId)];
    list.forEach(function (text) { if (text) appendNote(text, "ok"); });
  }
  function dropApprovalNotices(runId) { delete deferredApprovalNotices[String(runId)]; }
  /* 재접속 replay 로 이미 지나간 입력 카드가 맨 아래에 다시 붙지 않게 막는다.
     현재 waiting_input 카드 이벤트(pendingInputEventId)만 replay 를 허용하고, 새 실시간 이벤트는 항상 통과. */
  function isReplayedInputCard(eventId) {
    var id = Number(eventId || 0);
    if (!id) return false;
    var cutoff = Number(run.replayCutoff || 0);
    if (!cutoff || id > cutoff) return false;
    return id !== Number(run.pendingInputEventId || 0);
  }
  function markInputCardHandled(eventId) {
    if (eventId) handledInputCards[String(eventId)] = true;
    run.pendingInputEventId = 0;
  }
  function rememberApprovalDecisions(map) {
    if (!map || typeof map !== "object") return;
    Object.keys(map).forEach(function (id) {
      var d = String(map[id] || "");
      if (d && d !== "pending") handledApprovalIds[String(id)] = d;
    });
  }
  function applyBadgeToChip(runId, callId, text, title, approvalId) {
    var box = messagesBox();
    if (!box) return false;
    if (approvalId && approvalBadgeShown[String(approvalId)]) return true;
    var group = findGroup(box, runId);
    var chips = group ? group.querySelectorAll(".chip") : box.querySelectorAll(".activity-group .chip, .activity .chip");
    for (var i = chips.length - 1; i >= 0; i--) {
      var key = chips[i].getAttribute("data-ev-key") || "";
      if ((callId && key.indexOf(String(callId)) >= 0) || (!callId && key.indexOf(String(runId)) === 0)) {
        return showApprovalBadgeOnce(approvalId, chips[i], text, title);
      }
    }
    return false;
  }
  function addChipBadge(chip, text, title) {
    if (!chip || chip.querySelector(".chip-badge")) return false;
    var b = document.createElement("span");
    b.className = "chip-badge";
    b.textContent = text;
    if (title) b.title = title;
    chip.appendChild(b);
    return true;
  }
  function showApprovalBadgeOnce(approvalId, chip, text, title) {
    if (approvalId && approvalBadgeShown[String(approvalId)]) return false;
    if (!addChipBadge(chip, text, title)) return false;
    if (approvalId) approvalBadgeShown[String(approvalId)] = true;
    return true;
  }
  function mergeApprovalBadge(runId, callId, text, title, approvalId) {
    if (approvalId && approvalBadgeShown[String(approvalId)]) return;
    if (!applyBadgeToChip(runId, callId, text, title, approvalId)) {
      pendingApprovalBadges[String(runId)] = { callId: callId, text: text, title: title, approvalId: approvalId || "" };
    }
  }
  /* D3-4: 현재 대화에 적용된 세션 자동 허용 개수 칩 + 모두 해제 */
  function updateSessionAllowChip() {
    var sid = currentSessionId;
    if (!sid || !H().api) return;
    H().api("/api/sessions/" + encodeURIComponent(sid) + "/session-allows").then(function (res) {
      if (currentSessionId !== sid) return;
      var old = document.getElementById("session-allow-chip");
      if (old) old.remove();
      var allows = (res && res.allows) || [];
      if (!allows.length) return;
      var comp = document.getElementById("composer");
      if (!comp || !comp.parentNode) return;
      var el = document.createElement("div");
      el.id = "session-allow-chip";
      el.className = "session-allow-chip";
      var span = document.createElement("span");
      span.textContent = "이 대화 자동 허용 " + allows.length + "개 · " + allows.map(function (a) { return a.label; }).join(", ");
      var btn = document.createElement("button");
      btn.type = "button"; btn.className = "inline-link"; btn.textContent = "모두 해제";
      btn.addEventListener("click", function () {
        H().api("/api/sessions/" + encodeURIComponent(sid) + "/session-allows", { method: "DELETE" }).then(function () {
          el.remove(); H().toast("이 대화의 자동 허용을 모두 해제했어요");
        }).catch(function (err) { H().toast(H().errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      });
      el.appendChild(span); el.appendChild(document.createTextNode(" ")); el.appendChild(btn);
      comp.parentNode.insertBefore(el, comp);
    }).catch(function () {});
  }

  /* ── v0.4.0: 결과 파일 [파일 열기]/[폴더 열기] ───────────── */
  var runResultFiles = {};
  var resultFilesLoaded = {};

  function rememberResultFiles(runId, files) {
    if (!runId || !Array.isArray(files) || !files.length) return;
    var rid = String(runId);
    var list = runResultFiles[rid] || (runResultFiles[rid] = []);
    files.forEach(function (f) {
      if (!f || !f.path) return;
      if (list.some(function (x) { return x.path === f.path; })) return;
      list.push({ path: String(f.path), name: String(f.name || String(f.path).split(/[\\/]/).pop()), dir: String(f.dir || ""), action: f.action || "" });
    });
  }

  function forgetResultFiles(runId, paths) {
    if (!runId || !Array.isArray(paths) || !paths.length) return;
    var rid = String(runId);
    var gone = {};
    paths.forEach(function (p) { if (p) gone[String(p)] = true; });
    if (runResultFiles[rid]) runResultFiles[rid] = runResultFiles[rid].filter(function (x) { return !gone[x.path]; });
    var box = messagesBox();
    if (box) {
      paths.forEach(function (p) {
        box.querySelectorAll(".result-file-row").forEach(function (row) {
          if (row.getAttribute("data-path") === String(p)) {
            var wrap = row.parentNode;
            row.remove();
            if (wrap && !wrap.querySelector(".result-file-row")) wrap.remove();
          }
        });
      });
    }
  }

  function openResultPath(path, reveal, btn) {
    if (btn) btn.disabled = true;
    H().api("/api/system/open", { method: "POST", body: { path: path, reveal: !!reveal } }).then(function () {
      if (btn) btn.disabled = false;
    }).catch(function (err) {
      if (btn) btn.disabled = false;
      H().toast(H().errText(err, "파일을 열지 못했어요. 잠시 후 다시 시도해 주세요."));
    });
  }

  function attachResultFiles(row, runId) {
    if (!row || !runId) return;
    var rid = String(runId);
    var files = runResultFiles[rid] || [];
    if (!files.length) return;
    var host = row.querySelector(".msg-tools");
    if (!host) return;
    var old = row.querySelector(".result-files");
    if (old) old.remove();
    var wrap = document.createElement("div");
    wrap.className = "result-files";
    var head = document.createElement("div");
    head.className = "result-files-head";
    head.textContent = "결과 파일";
    wrap.appendChild(head);
    files.forEach(function (f) {
      var line = document.createElement("div");
      line.className = "result-file-row";
      line.setAttribute("data-path", f.path);
      var nm = document.createElement("span");
      nm.className = "result-file-name";
      nm.textContent = f.name;
      nm.title = f.path;
      line.appendChild(nm);
      var openBtn = document.createElement("button");
      openBtn.type = "button"; openBtn.className = "btn small result-open"; openBtn.textContent = "파일 열기";
      openBtn.addEventListener("click", function () { openResultPath(f.path, false, openBtn); });
      line.appendChild(openBtn);
      var folderBtn = document.createElement("button");
      folderBtn.type = "button"; folderBtn.className = "btn small ghost result-folder"; folderBtn.textContent = "폴더 열기";
      folderBtn.addEventListener("click", function () { openResultPath(f.path, true, folderBtn); });
      line.appendChild(folderBtn);
      wrap.appendChild(line);
    });
    var tools = row.querySelector(".msg-tools");
    tools.parentNode.insertBefore(wrap, tools);
    scrollToBottom();
  }

  function hydrateResultFiles(row, runId) {
    if (!row || !runId || resultFilesLoaded[runId]) return;
    resultFilesLoaded[runId] = true;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
      if (!st || !Array.isArray(st.result_files) || !st.result_files.length) return;
      rememberResultFiles(runId, st.result_files);
      attachResultFiles(row, runId);
    }).catch(function () { /* 결과 파일 정보 실패는 대화 표시에 영향 없음 */ });
  }

  /* ── v0.4.0: 맡긴 폴더 밖 접근 → [이 폴더 맡기고 계속] 카드 ── */
  function showAllowFolderCard(data, runId) {
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    var existing = box.querySelector('[data-allow-folder-run="' + String(runId).replace(/"/g, '\\"') + '"]');
    if (existing) existing.remove();
    var card = document.createElement("div");
    card.className = "card allow-folder-card";
    card.setAttribute("role", "alertdialog");
    card.setAttribute("aria-label", "폴더 맡기기");
    card.setAttribute("data-allow-folder-run", runId);
    card.innerHTML =
      '<div class="card-head">' + H().ph("folder") + '이 폴더도 맡겨 주실래요?</div>' +
      '<div class="card-summary">작업에 필요한 폴더가 아직 맡긴 폴더에 없어요. 한 번 맡기면 바로 이어서 진행해요.</div>' +
      '<div class="allow-folder-path"><code></code></div>' +
      '<div class="card-meta"></div>' +
      '<div class="card-actions">' +
      '<button class="btn ghost" type="button" data-act="allow-cancel">취소</button>' +
      '<button class="btn primary" type="button" data-act="allow-ok">이 폴더 맡기고 계속</button>' +
      '</div>';
    card.querySelector(".allow-folder-path code").textContent = data.path || "";
    card.querySelector(".card-meta").textContent = data.summary ? ("요청: " + data.summary) : "";
    var okBtn = card.querySelector('[data-act="allow-ok"]');
    var cancelBtn = card.querySelector('[data-act="allow-cancel"]');
    okBtn.addEventListener("click", function () {
      if (okBtn.disabled) return;
      okBtn.disabled = true; cancelBtn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/allow-folder", { method: "POST", body: { path: data.path } })
        .then(function () {
          card.remove();
          appendBubble("user", "이 폴더를 맡겼어요: " + (data.path || ""));
          addChip("폴더를 맡겼어요", "ok", "check");
          setBusy(true);
          attachRun(runId, run.lastId);
          if (typeof H().loadSettings === "function") H().loadSettings();
        })
        .catch(function (err) {
          okBtn.disabled = false; cancelBtn.disabled = false;
          appendNote(H().errText(err, "폴더를 허용하지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
        });
    });
    cancelBtn.addEventListener("click", function () {
      if (cancelBtn.disabled) return;
      okBtn.disabled = true; cancelBtn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/cancel", { method: "POST" }).then(function () {
        card.remove();
        appendNote("작업을 취소했어요.", null);
      }).catch(function (err) {
        okBtn.disabled = false; cancelBtn.disabled = false;
        H().toast(H().errText(err, "취소하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
    box.appendChild(card);
    scrollToBottom();
  }

  /* ── v0.5.5 (4위): 승인 카드 일반인 눈높이 ──────────────────
     "실행할까요?" 대신 자연어 질문 + 짧은 파일명/경로. 원시 JSON·요청 해시·도구명은
     '다음에도 묻지 않기(고급)' 안으로 숨기고, 고급 옵션이 비어 있으면 details 자체를 렌더하지 않는다. */
  function _approvalFileName(path) {
    var s = String(path || "").replace(/[\\/]+$/, "");
    var parts = s.split(/[\\/]/);
    return parts[parts.length - 1] || s;
  }
  function _approvalFolder(path) {
    var s = String(path || "").replace(/[\\/]+$/, "");
    var idx = Math.max(s.lastIndexOf("\\"), s.lastIndexOf("/"));
    return idx > 0 ? s.slice(0, idx) : "";
  }
  function _approvalTarget(data) {
    var args = data.args || {};
    var tool = String(data.tool || "");
    var total = 0;
    var path = args.path || args.output || args.source || args.target || args.from || args.dest || args.destination || "";
    if (tool === "fs_batch_delete" || tool === "fs_batch_move") {
      var list = Array.isArray(args.paths) ? args.paths : [];
      if (!list.length && Array.isArray(args.moves)) {
        list = args.moves.map(function (mv) { return mv && (mv.from || mv.src || mv.source || ""); });
      }
      total = list.length;
      if (!path && total) path = String(list[0] || "");
    }
    if (!path && Array.isArray(args.paths) && args.paths.length) { path = String(args.paths[0] || ""); total = total || args.paths.length; }
    if (!path && args.folder) path = args.folder;
    if (!path && args.url) path = args.url;
    if (!path) return { name: "", dir: "", total: 0 };
    return { name: _approvalFileName(path), dir: _approvalFolder(path), total: total };
  }
  function _approvalCopy(data) {
    var tool = String(data.tool || "");
    var target = _approvalTarget(data);
    var many = target.total > 1;
    var map = {
      fs_delete: [ "이 파일을 휴지통으로 보낼까요?", "휴지통으로 보내기", "trash" ],
      fs_batch_delete: [ many ? "이 파일 " + target.total + "개를 휴지통으로 보낼까요?" : "이 파일을 휴지통으로 보낼까요?", "휴지통으로 보내기", "trash" ],
      fs_write: [ "이 파일에 내용을 저장할까요?", "저장하기", "file-arrow-down" ],
      fs_mkdir: [ "이 폴더를 만들까요?", "폴더 만들기", "folder-plus" ],
      fs_move: [ "이 파일을 다른 폴더로 옮길까요?", "옮기기", "folder-simple" ],
      fs_batch_move: [ many ? "이 파일 " + target.total + "개를 정리해서 옮길까요?" : "이 파일을 정리해서 옮길까요?", "정리하기", "folder-simple" ],
      hwpx_fill: [ "이 한글 양식을 채워 새 파일로 저장할까요?", "한글 문서 저장하기", "file-text" ],
      hwpx_create: [ "새 한글 문서를 만들까요?", "한글 문서 만들기", "file-text" ],
      hwpx_convert: [ "구형 한글 문서를 새 형식으로 변환할까요?", "변환하기", "file-text" ],
      shell_exec: [ "이 명령을 실행할까요?", "명령 실행하기", "terminal" ],
      http_request: [ "이 내용을 외부로 보낼까요?", "보내기", "paper-plane-tilt" ],
      browser_click: [ "브라우저에서 이 버튼을 누를까요?", "누르기", "cursor-click" ],
      browser_type: [ "브라우저 입력칸에 이 내용을 입력할까요?", "입력하기", "keyboard" ],
      browser_fill_secret: [ "저장된 비밀번호를 이 입력칸에 넣을까요?", "비밀번호 입력하기", "key" ]
    };
    var entry = map[tool] || [ "이 작업을 실행할까요?", "실행하기", "shield-check" ];
    return { question: entry[0], action: entry[1], icon: entry[2], file: target.name, dir: target.dir, total: target.total };
  }

  function showApprovalCard(data, runId) {
    var box = messagesBox();
    if (!box) return;
    if (handledApprovalIds[String(data.approval_id || "")]) return;  /* v0.5.6: 이미 처리한 승인 replay 무시 */
    if (box.querySelector('[data-approval-id="' + data.approval_id + '"]')) return; /* 재연결 replay 중복 방지 */
    hideEmpty();
    var card = document.createElement("div");
    card.className = "card approval-card";
    card.setAttribute("role", "alertdialog");
    card.setAttribute("aria-label", "실행 승인");
    card.setAttribute("data-approval-id", data.approval_id);
    var copy = _approvalCopy(data);
    var hasFile = !!copy.file;
    var hasAdvanced = !!(data.allow_for_always || data.allow_for_prefix);
    /* v0.8.0: 도구·요청 해시 같은 개발자용 메타 줄은 개발자 모드에서만 계산·표시한다. */
    var isDevMode = !!(H().uiMode && H().uiMode() === "developer");
    var meta = isDevMode
      ? ("도구: " + (data.tool || "") + " · 요청 해시 " + String(data.args_hash || "").slice(0, 12) + "…")
      : "";
    /* v0.8.0: 같은 대화 동안 다시 묻지 않기 버튼은 적용 범위에 맞는 말로 보여 준다. */
    var scopeText = String(data.session_scope_label || "");
    var isSiteScope = data.tool === "http_request" || data.tool === "browser_click" || data.tool === "browser_type"
      || data.tool === "browser_fill_secret" || /사이트|요청/.test(scopeText);
    var sessionAllowLabel = isSiteScope ? "이 사이트는 이 대화 동안 다시 묻지 않기" : "이 폴더는 이 대화 동안 다시 묻지 않기";
    /* v0.8.0: 위험 클릭(보내기·결제·삭제 등)은 사이트 전체가 아니라 그 범주만 이 대화 동안 다시 묻지 않는다. */
    var riskSession = !!(data.allow_for_risk_session && data.risk_session_label);
    if (riskSession) sessionAllowLabel = String(data.risk_session_label);
    var canSession = !!(data.allow_for_session || riskSession);
    var scopeNote = riskSession ? String(data.risk_session_label) : (scopeText || "이 대화에서 허용한 동작");
    card.innerHTML =
      '<div class="card-head">' + H().ph(copy.icon || "shield-check") + '<span class="card-question"></span></div>' +
      (hasFile
        ? '<div class="card-target"><strong class="card-file"></strong><span class="card-dir"></span></div>'
        : '') +
      '<div class="card-summary"></div>' +
      '<div class="card-reason" hidden></div>' +
      '<pre class="card-preview" hidden></pre>' +
      '<div class="card-actions card-actions-approval">' +
      '<button class="btn ghost" type="button" data-act="reject">취소</button>' +
      '<button class="btn primary" type="button" data-act="approve"></button>' +
      (canSession
        ? '<button class="btn session-allow-btn" type="button" data-act="approve-session">' + H().esc(sessionAllowLabel) + '</button>'
        : '') +
      '</div>' +
      (canSession
        ? '<div class="card-scope-label">적용 범위: ' + H().esc(scopeNote) + '</div>'
        : '') +
      '<div class="card-meta"><span class="card-timer" role="status"></span>' +
      '<span class="card-once-hint">이번 한 번만 실행해요</span></div>' +
      (hasAdvanced
        ? '<details class="card-advanced"><summary>다음에도 묻지 않기(고급)</summary>' +
          (data.allow_for_always
            ? '<label class="card-check"><input type="checkbox" data-act="always-allow" /> 다음에도 묻지 않기 (설정에서 지울 수 있어요)</label>'
            : '') +
          (data.allow_for_prefix
            ? '<label class="card-check"><input type="checkbox" data-act="prefix-allow" /> "' + H().esc(data.prefix_token || "") + '" 로 시작하는 읽기 명령도 다음에도 묻지 않기</label>'
            : '') +
          '<div class="card-advanced-meta"' + (isDevMode ? '' : ' hidden') + '><span class="card-tool-meta"></span>' +
          '<pre class="card-args"></pre></div></details>'
        : '');
    card.querySelector(".card-question").textContent = copy.question;
    card.querySelector('[data-act="approve"]').textContent = (riskSession && data.risk_category_label)
      ? String(data.risk_category_label) + " 승인" : copy.action;
    if (hasFile) {
      card.querySelector(".card-file").textContent = copy.file;
      card.querySelector(".card-dir").textContent = copy.dir;
      card.querySelector(".card-target").title = copy.dir ? (copy.dir + "\\" + copy.file) : copy.file;
    }
    var summaryEl = card.querySelector(".card-summary");
    var summaryText = String(data.summary || "").trim();
    if (summaryText) summaryEl.textContent = summaryText; else summaryEl.hidden = true;
    /* v0.9.2 P1-1: 승인 사유(오염 출처 포함)를 카드에 함께 보여 준다 */
    var reasonEl = card.querySelector(".card-reason");
    var reasonText = String(data.reason || "").trim();
    if (reasonEl) {
      if (reasonText && reasonText !== summaryText) {
        reasonEl.hidden = false;
        reasonEl.textContent = reasonText;
      } else {
        reasonEl.hidden = true;
      }
    }
    /* 사람이 판단할 재료(쓰기 diff·삭제 설명·실행할 명령)만 코드 블록으로 보여 준다 */
    var previewEl = card.querySelector(".card-preview");
    var previewText = data.preview ? String(data.preview) : "";
    if (!previewText && data.tool === "shell_exec") previewText = String((data.args || {}).command || "");
    if (previewText) {
      previewEl.hidden = false;
      previewEl.textContent = previewText.slice(0, 4000);
    }
    var timerEl = card.querySelector(".card-timer");
    var approveBtn = card.querySelector('[data-act="approve"]');
    var rejectBtn = card.querySelector('[data-act="reject"]');
    /* M3-6 B: '명령 한 줄' 기억과 '읽기 명령 접두어' 기억은 함께 고르지 않는다(둘 중 하나만) */
    var alwaysChkEl = card.querySelector('[data-act="always-allow"]');
    var prefixChkEl = card.querySelector('[data-act="prefix-allow"]');
    if (alwaysChkEl && prefixChkEl) {
      alwaysChkEl.addEventListener("change", function () { if (alwaysChkEl.checked) prefixChkEl.checked = false; });
      prefixChkEl.addEventListener("change", function () { if (prefixChkEl.checked) alwaysChkEl.checked = false; });
    }
    var expires = Date.parse(data.expires_at || "");
    var timer = null;
    function tick() {
      if (!isFinite(expires)) { timerEl.textContent = ""; return; }
      var left = Math.round((expires - Date.now()) / 1000);
      if (left <= 0) {
        timerEl.textContent = "시간이 지나서 이 작업은 취소돼요.";
        approveBtn.disabled = true; rejectBtn.disabled = true;
        clearInterval(timer);
        return;
      }
      /* 확인을 기다리는 시간 안내 — 몇 분 남았는지 문장으로 알려 준다 */
      timerEl.textContent = Math.max(1, Math.ceil(left / 60)) + "분 안에 누르지 않으면 이 작업은 취소돼요";
    }
    tick();
    timer = setInterval(tick, 1000);
    card._stopTimer = function () { clearInterval(timer); };

    var metaEl = card.querySelector(".card-tool-meta");
    if (metaEl) metaEl.textContent = meta;
    var argsEl = card.querySelector(".card-args");
    if (argsEl) argsEl.textContent = JSON.stringify(data.args || {}, null, 2).slice(0, 1400);

    var sessionBtn = card.querySelector('[data-act="approve-session"]');
    function lockCard() {
      card.dataset.done = "1";
      card.classList.add("locked");
      card.setAttribute("aria-busy", "true");
      var controls = card.querySelectorAll("button, input, textarea, select");
      for (var ci = 0; ci < controls.length; ci++) controls[ci].disabled = true;
      clearInterval(timer);
    }
    function unlockCard() {
      card.dataset.done = "";
      card.classList.remove("locked");
      card.removeAttribute("aria-busy");
      var controls = card.querySelectorAll("button, input, textarea, select");
      for (var ci = 0; ci < controls.length; ci++) controls[ci].disabled = false;
      timer = setInterval(tick, 1000);
      tick();
    }
    function handleAlreadyHandled() {
      /* 이미 서버에서 처리된 승인 — 에러를 쌓지 않고 카드만 닫고 상태를 맞춘다 */
      lockCard();
      card.remove();
      H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
        rememberApprovalDecisions(st && st.approval_decisions);
        if (st && st.status === "waiting_approval" || st && st.status === "waiting_input") {
          setBusy(true);
          attachRun(runId, run.lastId);
        } else if (st && (st.status === "completed" || st.status === "failed" || st.status === "canceled")) {
          finishRun(st.status, runId);
        } else if (run.busy) {
          attachRun(runId, run.lastId);
        }
      }).catch(function () { if (run.busy) attachRun(runId, run.lastId); });
    }
    function decide(decision, autoSession) {
      if (card.dataset.done === "1") return;
      lockCard();  /* v0.5.6: 누르는 즉시 모든 버튼·입력 잠금(중복 클릭 방지) */
      var body = { approval_id: data.approval_id, decision: decision };
      if (decision === "approved" && autoSession) body.allow_for_session = true;
      var alwaysChk = card.querySelector('[data-act="always-allow"]');
      if (decision === "approved" && alwaysChk && alwaysChk.checked) body.always_allow = true;
      var prefixChk = card.querySelector('[data-act="prefix-allow"]');
      if (decision === "approved" && prefixChk && prefixChk.checked && !(alwaysChk && alwaysChk.checked)) body.always_allow_prefix = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/approvals", {
        method: "POST", body: body
      }).then(function (res) {
        if (res && res.ok === false) {
          handledApprovalIds[String(data.approval_id || "")] = "expired";
          card.remove();
          appendNote("승인 시간이 지나 실행이 취소됐어요.", "error");
          finishRun("canceled", runId);
          return;
        }
        handledApprovalIds[String(data.approval_id || "")] = decision === "approved" ? "approved" : "rejected";
        card.remove();  /* v0.5.6: 성공 응답 즉시 카드 제거 */
        if (decision === "approved") {
          mergeApprovalBadge(runId, data.tool_call_id, "승인됐어요",
            autoSession
              ? (riskSession
                ? ("승인됐어요 · " + String(data.risk_session_label || ""))
                : ("승인됐어요 · " + (isSiteScope ? "이 사이트는" : "이 폴더는") + " 이 대화 동안 다시 묻지 않기"))
              : ("승인됐어요 · " + (riskSession ? String(data.risk_category_label || copy.action) : copy.action) + " 1회 승인"),
            data.approval_id);
          if (autoSession) updateSessionAllowChip();
        }
        setBusy(true);
        attachRun(runId, run.lastId);
      }).catch(function (err) {
        var msg = String((err && err.message) || "");
        if (/이미 처리된 승인|지금 기다리는 승인 요청이 아닙니다|이미 승인/.test(msg)) {
          handleAlreadyHandled();
          return;
        }
        /* 일시 오류 — 카드 잠금을 풀어 다시 누를 수 있게 하고, 에러 노트는 한 줄만 토스트로 */
        unlockCard();
        H().toast("승인을 보내지 못했어요: " + msg);
      });
    }
    approveBtn.addEventListener("click", function () { decide("approved", false); });
    if (sessionBtn) sessionBtn.addEventListener("click", function () { decide("approved", true); });
    rejectBtn.addEventListener("click", function () { decide("rejected", false); });
    card.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { e.stopPropagation(); decide("rejected", false); }
    });
    box.appendChild(card);
    /* v0.5.6: 승인 카드가 그려지면 채팅을 맨 아래로 자동 스크롤 + [취소]에 포커스(스크롤은 건드리지 않음) */
    try { rejectBtn.focus({ preventScroll: true }); } catch (err) { rejectBtn.focus(); }
    scrollToBottom();
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(function () { scrollToBottom(); });
    }
    setTimeout(scrollToBottom, 0);
  }

  /* ── 카드: 되묻기(ask_user) ─────────────────────────────── */
  function showQuestionCard(data, runId) {
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    var card = document.createElement("div");
    card.className = "card question-card";
    card.setAttribute("role", "group");
    card.setAttribute("aria-label", "콜리의 질문");
    card.innerHTML =
      '<div class="card-head">' + H().ph("chat-teardrop-text") + '콜리가 물어봐요</div>' +
      '<div class="card-summary"></div>' +
      '<div class="field-row"><input class="input" type="text" placeholder="답변을 입력하세요" aria-label="답변" />' +
      '<button class="btn primary" type="button">답변 보내기</button></div>';
    card.querySelector(".card-summary").textContent = data.question || "";
    var input = card.querySelector("input");
    var btn = card.querySelector("button");
    function send() {
      var answer = input.value.trim();
      if (!answer) { input.focus(); return; }
      btn.disabled = true; input.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/input", { method: "POST", body: { answer: answer } })
        .then(function () {
          card.remove();
          appendBubble("user", answer);
          /* v0.8.6: 답변 직후 '✓ 답변을 보냈어요' 칩은 어색하고 중복이라 표시하지 않는다(말풍선으로 충분). */
          setBusy(true);
          attachRun(runId, run.lastId);
        })
        .catch(function (err) {
          btn.disabled = false; input.disabled = false;
          appendNote(H().errText(err, "답변을 보내지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
        });
    }
    btn.addEventListener("click", send);
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); send(); }
    });
    box.appendChild(card);
    scrollToBottom();
    input.focus();
  }

  /* ── M5-2: 브라우저 직접 조작(takeover) 카드 ─────────────── */
  var TAKEOVER_DONE_ANSWER = "브라우저 조작을 마쳤어요. 계속 진행해 주세요.";
  var TAKEOVER_2FA_TEXT = "휴대폰(다른 기기)에서 2단계 인증 알림을 승인한 뒤 [인증 완료 · 계속 진행]을 눌러 주세요";
  var TAKEOVER_2FA_ANSWER = "휴대폰에서 2단계 인증을 승인했어요. 계속 진행해 주세요.";

  function showTakeoverCard(data, runId, eventId) {
    var box = messagesBox();
    if (!box) return;
    if (eventId && handledInputCards[String(eventId)]) return;
    if (box.querySelector('[data-takeover-run="' + runId + '"]')) return;
    hideEmpty();
    var twoFa = !!(data && (data.two_factor === true || data.kind === "browser_takeover_2fa" || data.kind === "two_factor"));
    var card = document.createElement("div");
    card.className = "card takeover-card" + (twoFa ? " takeover-2fa" : "");
    card.setAttribute("role", "alertdialog");
    card.setAttribute("aria-label", twoFa ? "휴대폰 2단계 인증 승인 대기" : "브라우저에서 직접 마무리해 주세요");
    card.setAttribute("data-takeover-run", runId);
    if (eventId) card.setAttribute("data-takeover-event", String(eventId));
    card.innerHTML =
      '<div class="card-head">' + H().ph("chat-teardrop-text") + (twoFa ? '휴대폰에서 2단계 인증을 승인해 주세요' : '브라우저에서 직접 마무리해 주세요') + '</div>' +
      '<div class="card-summary"></div>' +
      '<div class="card-meta takeover-expect"></div>' +
      '<picture class="takeover-shot" hidden><img alt="브라우저 화면" /></picture>' +
      '<div class="card-meta takeover-site"></div>' +
      '<div class="card-actions">' +
      '<button class="btn ghost" type="button" data-act="takeover-cancel">취소</button>' +
      '<button class="btn primary" type="button" data-act="takeover-done">' + (twoFa ? '인증 완료 · 계속 진행' : '다 했어요 · 계속하기') + '</button>' +
      '</div>';
    card.querySelector(".card-summary").textContent = twoFa ? TAKEOVER_2FA_TEXT : (data.reason || "브라우저에서 직접 확인해 주세요.");
    var expectEl = card.querySelector(".takeover-expect");
    if (twoFa) {
      /* 휴대폰 승인형 2단계 인증 — 같은 백그라운드 세션을 유지한 채 문장형 대기 카드만 보여 준다 */
      expectEl.textContent = "";
      expectEl.hidden = true;
    } else {
      expectEl.textContent = data.expect ? "할 일: " + data.expect : "";
      expectEl.hidden = !data.expect;
    }
    card.querySelector(".takeover-site").textContent = data.url ? ("사이트: " + data.url + (data.title ? " · " + data.title : "")) : "";
    if (data.shot_att_id) {
      var pic = card.querySelector(".takeover-shot");
      var img = pic.querySelector("img");
      attachmentBlobUrl({ id: data.shot_att_id, url: "/api/attachments/" + encodeURIComponent(data.shot_att_id) }).then(function (u) {
        if (!u) return;
        img.src = u;
        pic.hidden = false;
        img.addEventListener("click", function () { openLightbox(u); });
      });
    }
    var doneBtn = card.querySelector('[data-act="takeover-done"]');
    var cancelBtn = card.querySelector('[data-act="takeover-cancel"]');
    doneBtn.addEventListener("click", function () {
      if (doneBtn.disabled) return;
      doneBtn.disabled = true; cancelBtn.disabled = true;
      var answer = twoFa ? TAKEOVER_2FA_ANSWER : TAKEOVER_DONE_ANSWER;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/input", { method: "POST", body: { answer: answer } })
        .then(function () {
          markInputCardHandled(eventId);
          card.remove();
          appendBubble("user", twoFa ? "인증 완료 · 계속 진행" : "다 했어요 · 계속하기");
          addChip(twoFa ? "2단계 인증 승인 확인" : "브라우저 조작을 마쳤어요", "ok", "check");
          releaseApprovalNotices(runId);
          setBusy(true);
          attachRun(runId, run.lastId);
        })
        .catch(function (err) {
          doneBtn.disabled = false; cancelBtn.disabled = false;
          appendNote(H().errText(err, "완료 신호를 보내지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
        });
    });
    cancelBtn.addEventListener("click", function () {
      if (cancelBtn.disabled) return;
      doneBtn.disabled = true; cancelBtn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/cancel", { method: "POST" }).then(function () {
        markInputCardHandled(eventId);
        card.remove();
        dropApprovalNotices(runId);
        appendNote(twoFa ? "2단계 인증 대기를 취소했어요." : "브라우저 작업을 취소했어요.", null);
      }).catch(function (err) {
        doneBtn.disabled = false; cancelBtn.disabled = false;
        H().toast(H().errText(err, "취소하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
    box.appendChild(card);
    scrollToBottom();
  }

  /* ── v0.5.2 P1: 보안 로그인 카드(아이디·비밀번호 — AI 비노출, DPAPI 금고 저장) ───── */
  var LOGIN_SAVED_ANSWER = "로그인 정보를 입력했어요. 계속 진행해 주세요.";

  function showLoginCard(data, runId) {
    var box = messagesBox();
    if (!box) return;
    if (box.querySelector('[data-login-run="' + runId + '"]')) return;
    hideEmpty();
    var site = String((data && data.site) || "");
    var card = document.createElement("div");
    card.className = "card login-card";
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-label", "보안 로그인");
    card.setAttribute("data-login-run", runId);
    card.setAttribute("data-login-site", site);
    card.innerHTML =
      '<div class="card-head">' + H().ph("lock-simple") + '보안 로그인</div>' +
      '<div class="card-summary"></div>' +
      '<div class="card-meta login-site"></div>' +
      '<form class="login-form" autocomplete="off" novalidate>' +
      '  <label class="login-field"><span class="field-label">아이디</span>' +
      '    <input type="text" class="login-user" name="broccoli-login-user" autocomplete="off" spellcheck="false" maxlength="200" /></label>' +
      '  <label class="login-field"><span class="field-label">비밀번호</span>' +
      '    <input type="password" class="login-pass" name="broccoli-login-pass" autocomplete="off" maxlength="500" /></label>' +
      '  <p class="login-guard">입력한 비밀번호는 AI가 볼 수 없으며 내 PC에만 암호화 저장됩니다.</p>' +
      '  <p class="login-error" hidden></p>' +
      '  <div class="card-actions">' +
      '    <button class="btn ghost" type="button" data-act="login-cancel">취소</button>' +
      '    <button class="btn primary" type="submit" data-act="login-save">저장하고 계속</button>' +
      '  </div>' +
      '</form>';
    card.querySelector(".card-summary").textContent = (data && data.reason) || (site + " 로그인이 필요해요.");
    card.querySelector(".login-site").textContent = "사이트: " + site + ((data && data.title) ? " · " + data.title : "") +
      ((data && data.has_saved_login) ? " · 저장된 로그인 있음(다시 입력하면 바뀝니다)" : "");
    var form = card.querySelector(".login-form");
    var userEl = card.querySelector(".login-user");
    var passEl = card.querySelector(".login-pass");
    var saveBtn = card.querySelector('[data-act="login-save"]');
    var cancelBtn = card.querySelector('[data-act="login-cancel"]');
    var errEl = card.querySelector(".login-error");
    function showErr(msg) { errEl.textContent = msg || ""; errEl.hidden = !msg; }
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (saveBtn.disabled) return;
      var username = userEl.value || "";
      var password = passEl.value || "";
      if (!password) { showErr("비밀번호를 입력해 주세요."); passEl.focus(); return; }
      showErr("");
      saveBtn.disabled = true; cancelBtn.disabled = true;
      H().api("/api/browser/login", { method: "POST", body: { site: site, username: username, password: password } })
        .then(function () {
          passEl.value = "";   // 화면·메모리에 비밀번호를 남기지 않는다
          userEl.value = "";
          /* v0.6.2(B6): 카드 제거·성공 안내는 실행 쪽 /input 이 성공한 뒤에만 한다. */
          return H().api("/api/runs/" + encodeURIComponent(runId) + "/input", { method: "POST", body: { answer: LOGIN_SAVED_ANSWER } });
        })
        .then(function () {
          card.remove();
          appendBubble("user", LOGIN_SAVED_ANSWER);
          addChip("로그인 정보를 안전하게 저장했어요 (AI 비노출)", "ok", "lock-simple");
          releaseApprovalNotices(runId);
          setBusy(true);
          attachRun(runId, run.lastId);
        })
        .catch(function (err) {
          saveBtn.disabled = false; cancelBtn.disabled = false;
          showErr(H().errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요."));
        });
    });
    cancelBtn.addEventListener("click", function () {
      if (cancelBtn.disabled) return;
      saveBtn.disabled = true; cancelBtn.disabled = true;
      H().api("/api/runs/" + encodeURIComponent(runId) + "/cancel", { method: "POST" }).then(function () {
        passEl.value = ""; userEl.value = "";
        card.remove();
        dropApprovalNotices(runId);
        appendNote("로그인을 취소했어요.", null);
      }).catch(function (err) {
        saveBtn.disabled = false; cancelBtn.disabled = false;
        showErr(H().errText(err, "취소하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
    box.appendChild(card);
    scrollToBottom();
    try { userEl.focus(); } catch (e) { /* ignore */ }
  }

  /* ── v0.5.2 P1: '이 사이트 로그인을 기억할까요?' 1회 동의 카드 ───────────── */
  function showLoginConsentCard(data, runId) {
    var box = messagesBox();
    if (!box) return;
    var host = String((data && data.host) || "");
    if (!host) return;
    if (box.querySelector('[data-consent-host="' + host + '"]')) return;
    hideEmpty();
    var card = document.createElement("div");
    card.className = "card login-consent-card";
    card.setAttribute("data-consent-host", host);
    card.innerHTML =
      '<div class="card-head">' + H().ph("shield-check") + '이 사이트 로그인을 기억할까요?</div>' +
      '<div class="card-summary"></div>' +
      '<div class="card-meta">기억하기를 고르면 다음에 브라우저를 다시 열어도 로그인 상태(쿠키)를 유지하고, 아이디·비밀번호는 이 PC의 암호화 금고에만 보관해요.</div>' +
      '<div class="card-actions">' +
      '  <button class="btn ghost" type="button" data-act="consent-once">이번만</button>' +
      '  <button class="btn primary" type="button" data-act="consent-remember">기억하기</button>' +
      '</div>';
    card.querySelector(".card-summary").textContent = host;
    var onceBtn = card.querySelector('[data-act="consent-once"]');
    var keepBtn = card.querySelector('[data-act="consent-remember"]');
    function finish(btn, url, body, chipText, chipKind, chipIcon) {
      if (btn.disabled) return;
      onceBtn.disabled = true; keepBtn.disabled = true;
      H().api(url, { method: "POST", body: body }).then(function () {
        card.remove();
        addChip(chipText, chipKind, chipIcon);
      }).catch(function (err) {
        onceBtn.disabled = false; keepBtn.disabled = false;
        H().toast(H().errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    }
    keepBtn.addEventListener("click", function () {
      finish(keepBtn, "/api/browser/remember", { host: host, remember: true },
        host + " 로그인을 기억할게요", "ok", "check");
    });
    onceBtn.addEventListener("click", function () {
      finish(onceBtn, "/api/browser/forget", { host: host },
        host + " — 이번만 로그인 유지 (저장한 로그인 정보 삭제)", null, "info");
    });
    box.appendChild(card);
    scrollToBottom();
  }

  /* ── M5-2: 브라우저 스크린샷 썸네일 ───────────────────────── */
  var shotShown = {};

  function appendBrowserShot(ev) {
    if (!ev || !ev.att_id) return;
    var key = String(ev.att_id);
    if (shotShown[key]) return;
    shotShown[key] = true;
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    var wrap = document.createElement("div");
    wrap.className = "shot-note";
    var img = document.createElement("img");
    img.className = "shot-thumb";
    img.alt = ev.caption || "브라우저 화면";
    img.hidden = true;
    img.title = "눌러서 크게 보기";
    attachmentBlobUrl({ id: ev.att_id, url: "/api/attachments/" + encodeURIComponent(ev.att_id) }).then(function (u) {
      if (!u) return;
      img.src = u; img.hidden = false;
      img.addEventListener("click", function () { openLightbox(u); });
    });
    var cap = document.createElement("span");
    cap.className = "shot-cap";
    cap.textContent = (ev.caption || "브라우저 화면") + (ev.title ? " · " + ev.title : "");
    wrap.appendChild(img);
    wrap.appendChild(cap);
    box.appendChild(wrap);
    scrollToBottom();
  }

  /* ── 스킬 저장 알림·제안 카드 ──────────────────────────── */
  /* v0.4.0 배지 다이어트: 기억·스킬 자동 저장은 초록 배지 여러 줄 대신 한 줄 요약으로 접는다 */
  var autoSaveByRun = {};
  function noteAutoSave(runId, kind, count, slug) {
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    var key = String(runId || currentSessionId || "all");
    var st = autoSaveByRun[key];
    if (!st || !st.el || !st.el.parentNode) {
      var el = document.createElement("div");
      el.className = "auto-save-line";
      var existing = box.querySelector('[data-autosave-key="' + key.replace(/"/g, '\\"') + '"]');
      if (existing) existing.remove();
      el.setAttribute("data-autosave-key", key);
      box.appendChild(el);
      st = { el: el, memory: 0, skill: 0, updated: 0, slug: "" };
      autoSaveByRun[key] = st;
    }
    if (kind === "memory") st.memory += Number(count || 1);
    else if (kind === "skill") st.skill += Number(count || 1);
    else if (kind === "updated") st.updated += Number(count || 1);
    if (slug) st.slug = slug;
    var parts = [];
    if (st.memory) parts.push("기억 " + st.memory + "개");
    if (st.skill) parts.push("스킬 " + st.skill + "개");
    if (st.updated) parts.push("스킬 보강 " + st.updated + "개");
    st.el.innerHTML = H().ph("sparkle") + '<span>자동 저장 · ' + H().esc(parts.join(" · ")) + '</span>';
    if (st.slug) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "inline-link";
      btn.textContent = "보기";
      btn.addEventListener("click", function () { location.hash = "#/skills/" + encodeURIComponent(st.slug); });
      st.el.appendChild(btn);
    }
    scrollToBottom();
  }

  function appendSkillSaved(data) {
    if (!messagesBox()) return;
    H().loadSessions();
    noteAutoSave(currentRunIdGuess, "skill", 1, data.slug);
  }

  function appendSkillUpdated(data, opts) {
    opts = opts || {};
    if (!messagesBox()) return;
    if (opts.silent) { noteAutoSave("history-" + String(data.slug || ""), "updated", 1, data.slug); return; }
    noteAutoSave(currentRunIdGuess, "updated", 1, data.slug);
  }

  function appendSkillSuggestion(data) {
    var box = messagesBox();
    if (!box) return;
    hideEmpty();
    var isUpdate = !!(data.update_slug || data.update);
    var isFailure = data.reason === "failures";
    var failText = "";
    if (isFailure && Array.isArray(data.failures)) {
      failText = data.failures.map(function (f) {
        var args = "";
        if (f.args && typeof f.args === "object") {
          args = Object.keys(f.args).map(function (k) { return k + "=" + String(f.args[k]).slice(0, 80); }).join(", ");
        }
        var errs = (f.errors || []).join("; ");
        return "• " + (f.tool || "도구") + "(" + args + ") ×" + (f.count || 0) + "회 실패" + (errs ? " — " + errs : "");
      }).join("\n");
    }
    var diffText = (isFailure && data.diff) ? String(data.diff) : "";
    var head = isFailure
      ? "같은 실패가 반복돼요 — 스킬 수정안을 반영할까요?"
      : (isUpdate ? "이번 대화에서 배운 걸로 이 스킬을 보강할까요?" : "이번 대화에서 배운 걸 스킬로 저장할까요?");
    var card = document.createElement("div");
    card.className = "card question-card skill-suggest-card" + (isFailure ? " failure-suggest" : "");
    card.innerHTML =
      '<div class="card-head">' + H().ph("sparkle") + head + '</div>' +
      '<div class="card-summary"><strong>' + H().esc(data.name || "") + '</strong> — ' + H().esc(data.description || "") + '</div>' +
      (data.improved_reason ? '<div class="card-reason">' + (data.improved ? '향상 사유: ' : '사유: ') + H().esc(String(data.improved_reason)) + '</div>' : '') +
      (failText ? '<pre class="card-failures"></pre>' : '') +
      (diffText ? '<pre class="card-preview card-diff"></pre>' : '') +
      '<pre class="card-args" hidden></pre>' +
      '<div class="card-actions">' +
      '<button class="btn ghost small" type="button" data-act="view">' + (diffText ? '전체 내용 보기' : '내용 보기') + '</button>' +
      '<button class="btn ghost small" type="button" data-act="ignore">무시</button>' +
      '<button class="btn primary small" type="button" data-act="save">' + (isFailure ? '반영' : (isUpdate ? '보강' : '저장')) + '</button>' +
      '</div>';
    if (failText) card.querySelector(".card-failures").textContent = failText;
    if (diffText) card.querySelector(".card-diff").textContent = diffText;
    var pre = card.querySelector(".card-args");
    pre.textContent = data.body || "";
    card.querySelector('[data-act="view"]').addEventListener("click", function () { pre.hidden = !pre.hidden; });
    card.querySelector('[data-act="ignore"]').addEventListener("click", function () { card.remove(); });
    card.querySelector('[data-act="save"]').addEventListener("click", function (e) {
      var btn = e.currentTarget;
      btn.disabled = true;
      var req = isUpdate
        ? H().api("/api/skills/" + encodeURIComponent(data.update_slug), {
            method: "PUT",
            body: { description: data.description, body: data.body, triggers: data.triggers || [] }
          })
        : H().api("/api/skills", {
            method: "POST",
            body: { name: data.name, description: data.description, body: data.body, triggers: data.triggers || [] }
          });
      req.then(function (res) {
        card.remove();
        var skill = (res && res.skill) || data;
        if (isUpdate) appendSkillUpdated({ slug: skill.slug, name: skill.name, version: skill.version,
          improved: !!data.improved, improved_reason: data.improved_reason || "" });
        else appendSkillSaved({ slug: skill.slug, name: skill.name });
      }).catch(function (err) {
        btn.disabled = false;
        appendNote(H().errText(err, "스킬을 저장하지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
      });
    });
    box.appendChild(card);
    scrollToBottom();
  }

  /* ── 기억 '물어보고 저장' 카드 ─────────────────────────── */
  var MEM_KIND_LABELS = { fact: "사실", preference: "선호", project: "진행 중", contact: "연락처", rule: "하지 말 것" };

  function appendMemorySuggestion(data, runId) {
    var box = messagesBox();
    if (!box) return;
    var items = Array.isArray(data.items) ? data.items : [];
    var mdPatch = String(data.memory_md_patch || "").trim();
    if (!items.length && !mdPatch) return;
    hideEmpty();
    var card = document.createElement("div");
    card.className = "card question-card memory-suggest-card";
    card.innerHTML =
      '<div class="card-head">' + H().ph("star") + '이번 대화에서 기억할 것이 있어요</div>' +
      '<div class="card-mem-list"></div>' +
      (mdPatch ? '<div class="card-meta">MEMORY.md 에 덧붙일 내용</div><pre class="card-preview card-mem-md"></pre>' : '') +
      '<div class="card-actions">' +
      '<button class="btn ghost small" type="button" data-act="ignore">무시</button>' +
      '<button class="btn primary small" type="button" data-act="save">기억에 저장</button>' +
      '</div>';
    var list = card.querySelector(".card-mem-list");
    items.forEach(function (it) {
      var row = document.createElement("label");
      row.className = "card-mem-item";
      row.innerHTML = '<input type="checkbox" checked />' +
        '<span class="kind-badge">' + H().esc(MEM_KIND_LABELS[it.kind] || it.kind || "기타") + '</span>' +
        '<span class="card-mem-text"></span>';
      var cb = row.querySelector("input");
      cb.setAttribute("data-kind", it.kind || "fact");
      cb.setAttribute("data-pinned", it.pinned ? "1" : "0");
      row.querySelector(".card-mem-text").textContent = it.text || "";
      list.appendChild(row);
    });
    if (mdPatch) card.querySelector(".card-mem-md").textContent = mdPatch;

    var saveBtn = card.querySelector('[data-act="save"]');
    var ignoreBtn = card.querySelector('[data-act="ignore"]');
    function send(body, done) {
      saveBtn.disabled = true; ignoreBtn.disabled = true;
      H().api("/api/memory/suggestions/apply", { method: "POST", body: body }).then(function (res) {
        card.remove();
        done(res || {});
      }).catch(function (err) {
        saveBtn.disabled = false; ignoreBtn.disabled = false;
        appendNote(H().errText(err, "기억을 저장하지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
      });
    }
    ignoreBtn.addEventListener("click", function () {
      /* 무시해도 보관해 둔 후보는 지운다 */
      send({ run_id: data.run_id || runId, items: [], memory_md_patch: "" }, function () {
        appendNote("이번 기억 후보를 무시했어요.", "");
      });
    });
    saveBtn.addEventListener("click", function () {
      var selected = [];
      card.querySelectorAll(".card-mem-item input:checked").forEach(function (cb) {
        selected.push({
          kind: cb.getAttribute("data-kind") || "fact",
          text: (cb.parentElement.querySelector(".card-mem-text").textContent || "").trim(),
          pinned: cb.getAttribute("data-pinned") === "1"
        });
      });
      if (!selected.length && !mdPatch) { H().toast("저장할 항목을 골라 주세요."); return; }
      send({ run_id: data.run_id || runId, items: selected, memory_md_patch: mdPatch }, function (res) {
        var parts = [];
        if (res.texts && res.texts.length) parts.push(res.texts.slice(0, 3).join(" / "));
        if (res.md_applied) parts.push("MEMORY.md 갱신");
        var tail = (res.rejected && res.rejected.length) ? " (건너뜀 " + res.rejected.length + "개)" : "";
        appendNote("기억에 저장했어요" + (parts.length ? ": " + parts.join(" · ") : "") + tail, "ok");
        if (H().refreshAfterRun) H().refreshAfterRun();
      });
    });
    box.appendChild(card);
    scrollToBottom();
  }

  /* ── M3-7: 컴포저 도구 — 추론 강도 · 첨부 · 자율 목표 ────── */
  function composerInfo() {
    var snap = (H().state && H().state.settings) || {};
    return snap.composer || {};
  }

  function attachLimits() {
    var info = composerInfo();
    return Object.assign({ max_images: 4, max_files: 5, max_file_mb: 20, max_file_chars: 20000,
      embed_target_bytes: 262144, image_max_bytes: 10485760 }, info.attach || {});
  }

  function goalLimits() {
    var info = composerInfo();
    return Object.assign({ max_turns: 20, max_minutes: 30, used_pct: null, used_krw: 0, cap_krw: 0 }, info.goal || {});
  }

  function fmtSize(n) {
    n = Number(n) || 0;
    if (n >= 1048576) return (n / 1048576).toFixed(1) + "MB";
    if (n >= 1024) return (n / 1024).toFixed(1) + "KB";
    return n + "B";
  }

  function paintTools() {
    var info = composerInfo();
    var rr = info.reasoning || {};
    if (!composer.reasoningTouched && REASONING_LEVELS.indexOf(rr.level) >= 0) composer.reasoning = rr.level;
    var levelLabel = REASONING_LABELS[composer.reasoning] || "자동";
    var valueEl = $("reasoning-value");
    if (valueEl) valueEl.textContent = levelLabel;
    var menuValue = $("reasoning-menu-value");
    if (menuValue) menuValue.textContent = levelLabel;
    var btnR = $("btn-reasoning");
    if (btnR) {
      btnR.classList.toggle("has-level", composer.reasoning !== "auto");
      btnR.setAttribute("aria-label", "생각 깊이: " + levelLabel);
      btnR.title = (rr.note ? rr.note + " · " : "") + "생각 깊이: " + levelLabel + " (자동 · 낮음 · 보통 · 높음 · 울트라 · 맥스)";
    }
    var noteEl = $("reasoning-note");
    if (noteEl) noteEl.textContent = rr.note || (rr.support === "supported" ? "이 모델은 생각 깊이 조절을 지원해요." : "");
    var range = $("reasoning-range");
    if (range && document.activeElement !== range) range.value = String(Math.max(0, REASONING_LEVELS.indexOf(composer.reasoning)));
    var img = info.image || {};
    var attachBtn = $("btn-attach");
    if (attachBtn) {
      var hideAttach = img.mode === "off" || (img.mode === "auto" && img.model_vision === false);
      attachBtn.hidden = hideAttach;
      attachBtn.title = hideAttach ? "지금 모델은 이미지를 볼 수 없어요 — 설정 › 이미지·파일에서 모드를 바꿀 수 있어요"
        : "이미지·파일 첨부 (붙여넣기 Ctrl+V · 끌어다 놓기)";
    }
    var goalBtn = $("btn-goal");
    if (goalBtn) {
      goalBtn.classList.toggle("active", !!composer.goalOn);
      goalBtn.setAttribute("aria-pressed", composer.goalOn ? "true" : "false");
      goalBtn.title = composer.goalOn ? "알아서 끝까지 모드 켜짐: 눌러서 끄기" : "알아서 끝까지 모드: 확인 없이 여러 번 이어서 실행해요 (요금 주의)";
    }
  }

  function bindComposerTools() {
    if (composerBound) return;
    composerBound = true;
    var btnR = $("btn-reasoning");
    var pop = $("reasoning-pop");
    var range = $("reasoning-range");
    if (btnR && pop) {
      btnR.addEventListener("click", function (e) {
        e.stopPropagation();
        var open = pop.hidden;
        pop.hidden = !open;
        btnR.setAttribute("aria-expanded", open ? "true" : "false");
        if (open) paintTools();
      });
      document.addEventListener("click", function (e) {
        if (pop.hidden) return;
        if (pop.contains(e.target) || (btnR && btnR.contains(e.target))) return;
        pop.hidden = true;
        btnR.setAttribute("aria-expanded", "false");
      });
    }
    if (range) {
      range.addEventListener("input", function () {
        var lv = REASONING_LEVELS[Number(range.value)] || "auto";
        composer.reasoning = lv;
        composer.reasoningTouched = true;
        paintTools();
        clearTimeout(reasoningSaveTimer);
        reasoningSaveTimer = setTimeout(function () {
          H().api("/api/settings", { method: "PUT", body: { "llm.reasoning_level": lv } }).then(function (snap) {
            if (snap) H().state.settings = snap;
            paintTools();
          }).catch(function (err) { H().toast(H().errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
        }, 300);
      });
    }
    var btnAttach = $("btn-attach");
    var fileInput = $("file-input");
    if (btnAttach && fileInput) {
      btnAttach.addEventListener("click", function () { fileInput.click(); });
      fileInput.addEventListener("change", function () {
        addFiles(fileInput.files);
        fileInput.value = "";
      });
    }
    var btnGoal = $("btn-goal");
    if (btnGoal) {
      btnGoal.addEventListener("click", function () {
        if (composer.goalOn) { composer.goalOn = false; paintTools(); return; }
        openGoalModal();
      });
    }
    var goalEnable = $("goal-enable");
    var goalCancel = $("goal-cancel");
    var goalModal = $("goal-modal");
    if (goalEnable) goalEnable.addEventListener("click", function () {
      composer.goalOn = true;
      closeGoalModal();
      paintTools();
      var input = $("composer-input");
      if (input) input.focus();
    });
    if (goalCancel) goalCancel.addEventListener("click", closeGoalModal);
    if (goalModal) goalModal.addEventListener("mousedown", function (e) { if (e.target === goalModal) closeGoalModal(); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeGoalModal();
    });
    /* M4-2 D4: 긴 텍스트 붙여넣기 접기 — 입력창 paste 후 결과가 기준을 넘으면 접는다 */
    var pasteInput = $("composer-input");
    if (pasteInput) pasteInput.addEventListener("paste", function () {
      setTimeout(function () {
        if (pasteOverLimit(pasteInput.value)) {
          composer.pasteActive = true;
          composer.pasteCollapsed = true;
        }
        updateComposer();
      }, 0);
    });
    var pasteBar = $("paste-collapse-bar");
    if (pasteBar) pasteBar.addEventListener("click", function (e) {
      var btn = e.target && e.target.closest ? e.target.closest("button") : null;
      if (!btn) return;
      if (btn.id === "paste-toggle") {
        composer.pasteCollapsed = !composer.pasteCollapsed;
        updateComposer();
      } else if (btn.id === "paste-clear") {
        /* v0.6.0 파트 B: 입력 비우기 — 150ms blur+opacity 디졸브 후 value 초기화.
           입력값/전송 상태는 그대로 두고 포커스는 입력창에 유지한다(SEND 버튼 모션 없음). */
        var inp = $("composer-input");
        if (!inp) return;
        var finishClear = function () {
          inp.value = "";
          resetPasteState();
          updateComposer();
          try { inp.focus(); } catch (err) { /* ignore */ }
        };
        if (window.BroccoliMotion && window.BroccoliMotion.dissolveClear) {
          window.BroccoliMotion.dissolveClear(inp, finishClear);
        } else {
          finishClear();
        }
      }
    });
    /* 붙여넣기(Ctrl+V) · 끌어다 놓기 — 대화 화면이면 어디서든 이미지·파일을 받는다 */
    document.addEventListener("paste", function (e) {
      var comp = $("composer");
      if (!comp || comp.hidden) return;
      var items = (e.clipboardData && e.clipboardData.items) || [];
      var files = [];
      for (var i = 0; i < items.length; i++) {
        var it = items[i];
        if (it.kind === "file" && it.type && it.type.indexOf("image/") === 0) {
          var f = it.getAsFile();
          if (f) files.push(f);
        }
      }
      if (!files.length) return;
      e.preventDefault();
      addFiles(files);
    });
    var view = viewEl();
    if (view) {
      ["dragover", "dragenter"].forEach(function (name) {
        view.addEventListener(name, function (e) {
          var comp = $("composer");
          if (!comp || comp.hidden) return;
          var types = (e.dataTransfer && e.dataTransfer.types) || [];
          if (Array.prototype.indexOf.call(types, "Files") >= 0) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; }
        });
      });
      view.addEventListener("drop", function (e) {
        var comp = $("composer");
        if (!comp || comp.hidden) return;
        if (window.pywebview && window.pywebview.api) {
          /* 데스크톱 앱: Python DOM drop 리스너가 실제 로컬 경로(파일·폴더)를 broccoliOnNativeDrop 으로 넘긴다 */
          if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) e.preventDefault();
          return;
        }
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
          e.preventDefault();
          addFiles(e.dataTransfer.files);
        }
      });
    }
  }

  function openGoalModal() {
    var modal = $("goal-modal");
    if (!modal) return;
    var lim = goalLimits();
    var budget = lim.used_pct == null ? "한도 없음" : (lim.used_pct + "% (" + H().fmtWon(lim.used_krw) + " / 한도 " + H().fmtWon(lim.cap_krw) + ")");
    var a = $("goal-modal-turns"), b = $("goal-modal-minutes"), cc = $("goal-modal-budget");
    if (a) a.textContent = String(lim.max_turns);
    if (b) b.textContent = String(lim.max_minutes);
    if (cc) cc.textContent = budget;
    modal.hidden = false;
    var cancel = $("goal-cancel");
    if (cancel) cancel.focus();
  }

  function closeGoalModal() {
    var modal = $("goal-modal");
    if (modal) modal.hidden = true;
  }

  function renderChips() {
    var box = $("attach-chips");
    if (!box) return;
    box.innerHTML = "";
    if (!composer.attachments.length && !composer.pathRefs.length) { box.hidden = true; return; }
    box.hidden = false;
    (composer.pathRefs || []).forEach(function (ref) {
      var pel = document.createElement("div");
      pel.className = "attach-chip path";
      pel.setAttribute("data-path-chip", ref.id);
      pel.title = ref.path;
      var pthumb = document.createElement("span");
      pthumb.className = "attach-thumb file";
      pthumb.innerHTML = H().ph(ref.isDir ? "folder" : "file-text");
      pel.appendChild(pthumb);
      var pmeta = document.createElement("span");
      pmeta.className = "attach-meta";
      var pname = document.createElement("span");
      pname.className = "attach-name";
      pname.textContent = ref.name;
      var psub = document.createElement("span");
      psub.className = "attach-sub";
      psub.textContent = (ref.isDir ? "폴더 · " : "파일 · ") + ref.path;
      pmeta.appendChild(pname);
      pmeta.appendChild(psub);
      pel.appendChild(pmeta);
      var prm = document.createElement("button");
      prm.type = "button"; prm.className = "attach-x"; prm.setAttribute("aria-label", "첨부 빼기"); prm.title = "첨부 빼기";
      prm.innerHTML = H().ph("x");
      prm.addEventListener("click", function () { removePathRef(ref.id); });
      pel.appendChild(prm);
      box.appendChild(pel);
    });
    composer.attachments.forEach(function (chip) {
      var el = document.createElement("div");
      el.className = "attach-chip " + chip.kind + (chip.status === "error" ? " error" : "") + (chip.status === "uploading" ? " uploading" : "");
      el.setAttribute("data-chip", chip.id);
      var thumb;
      if (chip.kind === "image") {
        thumb = document.createElement("span");
        thumb.className = "attach-thumb";
        if (chip.previewUrl) {
          var im = document.createElement("img");
          im.src = chip.previewUrl; im.alt = chip.name;
          thumb.appendChild(im);
        } else { thumb.innerHTML = H().ph("image"); }
      } else {
        thumb = document.createElement("span");
        thumb.className = "attach-thumb file";
        thumb.innerHTML = H().ph("file-text");
      }
      el.appendChild(thumb);
      var meta = document.createElement("span");
      meta.className = "attach-meta";
      var name = document.createElement("span");
      name.className = "attach-name";
      name.textContent = chip.name;
      var sub = document.createElement("span");
      sub.className = "attach-sub";
      sub.textContent = chip.status === "uploading" ? "올리는 중…" : chip.status === "error" ? (chip.error || "실패") :
        (chip.kind === "file" ? fmtSize(chip.size) + (chip.chars ? " · " + Number(chip.chars).toLocaleString("ko-KR") + "자" : "") : fmtSize(chip.size));
      meta.appendChild(name);
      meta.appendChild(sub);
      el.appendChild(meta);
      var rm = document.createElement("button");
      rm.type = "button"; rm.className = "attach-x"; rm.setAttribute("aria-label", "첨부 빼기"); rm.title = "첨부 빼기";
      rm.innerHTML = H().ph("x");
      rm.addEventListener("click", function () { removeChip(chip.id); });
      el.appendChild(rm);
      box.appendChild(el);
    });
  }

  function removeChip(id) {
    composer.attachments = composer.attachments.filter(function (chip) {
      if (chip.id !== id) return true;
      if (chip.previewUrl) { try { URL.revokeObjectURL(chip.previewUrl); } catch (err) { /* ignore */ } }
      return false;
    });
    renderChips();
    updateComposer();
  }

  function removePathRef(id) {
    composer.pathRefs = (composer.pathRefs || []).filter(function (ref) { return ref.id !== id; });
    renderChips();
    updateComposer();
  }

  function clearChips(keepUrls) {
    composer.attachments.forEach(function (chip) {
      if (chip.previewUrl && !keepUrls) { try { URL.revokeObjectURL(chip.previewUrl); } catch (err) { /* ignore */ } }
    });
    composer.attachments = [];
    composer.pathRefs = [];
    renderChips();
    updateComposer();
  }

  /* v0.4.0: 끌어다 놓은 파일·폴더의 실제 경로를 첨부 칩으로 — 경로를 몰라도 바로 지시에 쓸 수 있다 */
  function addPathRefs(paths) {
    var added = 0;
    (paths || []).forEach(function (item) {
      var raw = (item && typeof item === "object") ? item.path : item;
      var isDir = !!(item && typeof item === "object" && item.is_dir);
      var p = String(raw || "").trim().replace(/^"|"$/g, "");
      if (!p) return;
      if (composer.pathRefs.some(function (x) { return x.path.toLowerCase() === p.toLowerCase(); })) return;
      if (composer.pathRefs.length >= 20) { H().toast("한 번에 최대 20개 경로까지 첨부할 수 있어요."); return; }
      var norm = p.replace(/\\/g, "/").replace(/\/+$/, "");
      var name = norm.split("/").filter(Boolean).pop() || p;
      composer.pathRefs.push({ id: "p" + (composer.nextChipId++), path: p, name: name, isDir: isDir || /[\\/]$/.test(String(raw || p)) });
      added += 1;
    });
    if (!added) return;
    renderChips();
    updateComposer();
    H().toast(added + "개 경로를 첨부했어요");
    var inp = $("composer-input");
    if (inp) inp.focus();
  }

  function contentWithPathRefs(text) {
    var refs = composer.pathRefs || [];
    if (!refs.length) return text;
    var lines = refs.map(function (r) { return "- " + r.path + (r.isDir ? " (폴더)" : " (파일)"); });
    var head = text ? (text + "\n\n") : "";
    return head + "[첨부한 로컬 경로 — 이 경로를 그대로 사용해 주세요]\n" + lines.join("\n");
  }

  window.broccoliOnNativeDrop = function (paths) { addPathRefs(paths); };

  function addFiles(fileList) {
    var info = composerInfo();
    var imgMode = (info.image || {}).mode || "auto";
    var modelVision = (info.image || {}).model_vision;
    var lim = attachLimits();
    Array.prototype.slice.call(fileList || []).forEach(function (file) {
      var isImage = (file.type && file.type.indexOf("image/") === 0) || /\.(png|jpe?g|webp|gif)$/i.test(file.name || "");
      if (isImage) {
        if (imgMode === "off") { H().toast("이미지 입력이 꺼져 있어요 — 설정 › 이미지·파일에서 켤 수 있어요."); return; }
        if (imgMode === "auto" && modelVision === false) {
          H().toast("지금 모델은 이미지를 볼 수 없어요 — 다른 모델을 고르거나 이미지를 빼고 보내 주세요.");
          return;
        }
        var imgCount = composer.attachments.filter(function (chip) { return chip.kind === "image"; }).length;
        if (imgCount >= lim.max_images) { H().toast("이미지는 한 번에 최대 " + lim.max_images + "장까지 첨부할 수 있어요."); return; }
      } else {
        var fileCount = composer.attachments.filter(function (chip) { return chip.kind === "file"; }).length;
        if (fileCount >= lim.max_files) { H().toast("파일은 한 번에 최대 " + lim.max_files + "개까지 첨부할 수 있어요."); return; }
        if (file.size > lim.max_file_mb * 1024 * 1024) { H().toast("파일이 너무 커요 — 최대 " + lim.max_file_mb + "MB 까지 올릴 수 있어요."); return; }
      }
      startUpload(file, isImage, lim);
    });
  }

  function startUpload(file, isImage, lim) {
    var chip = {
      id: "c" + (composer.nextChipId++), kind: isImage ? "image" : "file",
      name: file.name || ("붙여넣은 이미지." + (String(file.type || "image/png").split("/")[1] || "png")),
      size: file.size || 0, status: "uploading", attId: null, previewUrl: null, error: "", chars: 0
    };
    composer.attachments.push(chip);
    renderChips();
    updateComposer();
    var prep = isImage ? resizeImageFile(file, lim.embed_target_bytes) : Promise.resolve({ blob: file, width: 0, height: 0 });
    prep.then(function (res) {
      if (isImage) {
        chip.previewUrl = URL.createObjectURL(res.blob);
        chip.width = res.width; chip.height = res.height; chip.size = res.blob.size;
        renderChips();
      }
      var url = "/api/attachments?filename=" + encodeURIComponent(chip.name);
      return H().apiFetch(url, {
        method: "POST",
        headers: { "Content-Type": res.blob.type || file.type || "application/octet-stream" },
        body: res.blob
      });
    }).then(function (resp) {
      return resp.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (err) { data = null; }
        if (!resp.ok) throw new Error((data && data.error && data.error.message) || ("첨부를 올리지 못했어요 (" + resp.status + ")"));
        return data;
      });
    }).then(function (meta) {
      chip.status = "done";
      chip.attId = meta.id; chip.kind = meta.kind; chip.size = meta.bytes;
      chip.chars = meta.chars || 0; chip.truncated = !!meta.truncated;
      chip.width = meta.width || 0; chip.height = meta.height || 0;
      renderChips();
      updateComposer();
      if (meta.notice) appendNote(meta.notice, "error");
    }).catch(function (err) {
      chip.status = "error";
      chip.error = H().errText(err, "올리지 못했어요. 다시 시도해 주세요.");
      renderChips();
      updateComposer();
      H().toast(chip.error);
    });
  }

  function loadBitmap(file) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error("이미지를 읽지 못했어요.")); };
      img.src = url;
    });
  }

  function canvasBlob(canvas, type, quality) {
    return new Promise(function (resolve) { canvas.toBlob(function (blob) { resolve(blob); }, type, quality); });
  }

  /* 이미지 리사이즈 — 긴 변 1568px 이하, PNG 우선(스크린샷 글자 선명) → WebP 품질 0.9→0.6 → 크기 0.85배씩(최소 768px) */
  function resizeImageFile(file, targetBytes) {
    var target = Number(targetBytes) || 262144;
    if (/^image\/gif$/i.test(file.type) && file.size <= target) {
      return Promise.resolve({ blob: file, width: 0, height: 0 });
    }
    return loadBitmap(file).then(function (img) {
      var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
      var scale = Math.min(1, 1568 / Math.max(1, Math.max(w, h)));
      w = Math.max(1, Math.round(w * scale));
      h = Math.max(1, Math.round(h * scale));
      function draw(cw, ch) {
        var c = document.createElement("canvas");
        c.width = cw; c.height = ch;
        c.getContext("2d").drawImage(img, 0, 0, cw, ch);
        return c;
      }
      var canvas = draw(w, h);
      return canvasBlob(canvas, "image/png").then(function (png) {
        if (png && png.size <= target) return { blob: png, width: w, height: h };
        var qualities = [0.9, 0.8, 0.7, 0.6];
        var chain = Promise.resolve(null);
        qualities.forEach(function (q) {
          chain = chain.then(function (best) {
            if (best) return best;
            return canvasBlob(canvas, "image/webp", q).then(function (b) {
              return (b && b.size <= target) ? { blob: b, width: w, height: h } : null;
            });
          });
        });
        return chain.then(function (best) {
          if (best) return best;
          function shrink(cw, ch, tries) {
            var nw = Math.max(1, Math.round(cw * 0.85)), nh = Math.max(1, Math.round(ch * 0.85));
            if (tries <= 0 || Math.max(nw, nh) < 768) return Promise.resolve(null);
            return canvasBlob(draw(nw, nh), "image/webp", 0.75).then(function (b) {
              if (b && b.size <= target) return { blob: b, width: nw, height: nh };
              return shrink(nw, nh, tries - 1);
            });
          }
          return shrink(w, h, 4).then(function (small) {
            return small || { blob: png, width: w, height: h };
          });
        });
      });
    });
  }

  /* 서버 첨부 이미지 — Bearer 헤더로 받아 blob URL 로 보여 준다(토큰을 img URL 에 노출하지 않는다) */
  function attachmentBlobUrl(att) {
    if (!att || !att.url) return Promise.resolve("");
    var key = att.id || att.url;
    if (attachBlobCache[key]) return Promise.resolve(attachBlobCache[key]);
    return H().apiFetch(att.url).then(function (resp) {
      if (!resp.ok) throw new Error("attachment");
      return resp.blob();
    }).then(function (blob) {
      var u = URL.createObjectURL(blob);
      attachBlobCache[key] = u;
      return u;
    }).catch(function () { return ""; });
  }

  function openLightbox(src) {
    var el = document.createElement("div");
    el.className = "lightbox";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    var img = document.createElement("img");
    img.src = src; img.alt = "첨부 이미지 크게 보기";
    el.appendChild(img);
    document.body.appendChild(el);
    function close() {
      el.remove();
      document.removeEventListener("keydown", onKey);
    }
    function onKey(e) { if (e.key === "Escape") close(); }
    el.addEventListener("click", close);
    document.addEventListener("keydown", onKey);
  }

  function downloadAttachment(att) {
    var url = (att && att.url) || "";
    if (!url) return;
    H().apiFetch(url + "?download=1").then(function (resp) {
      if (!resp.ok) throw new Error("내려받지 못했어요.");
      return resp.blob();
    }).then(function (blob) {
      var u = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = u; a.download = (att && att.filename) || "첨부파일";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () { URL.revokeObjectURL(u); }, 1500);
    }).catch(function (err) { H().toast(H().errText(err, "내려받지 못했어요. 잠시 후 다시 시도해 주세요.")); });
  }

  function buildAttachmentNodes(atts) {
    var nodes = [];
    var list = (atts || []).filter(function (a) { return a && typeof a === "object"; });
    var images = list.filter(function (a) { return a.kind === "image" || (a.kind !== "file" && (a.previewUrl || /^image\//.test(a.mime || ""))); });
    var files = list.filter(function (a) { return a.kind === "file"; });
    if (images.length) {
      var grid = document.createElement("div");
      grid.className = "att-grid";
      images.forEach(function (att) {
        var im = document.createElement("img");
        im.className = "att-img";
        im.alt = att.filename || "이미지";
        if (att.previewUrl) {
          im.src = att.previewUrl;
          im.addEventListener("click", function () { openLightbox(att.previewUrl); });
          grid.appendChild(im);
        } else if (att.url) {
          var holder = document.createElement("span");
          holder.className = "att-loading";
          holder.textContent = "불러오는 중…";
          grid.appendChild(holder);
          attachmentBlobUrl(att).then(function (u) {
            if (!u) { holder.textContent = "이미지를 불러오지 못했어요"; return; }
            im.src = u;
            im.addEventListener("click", function () { openLightbox(u); });
            holder.replaceWith(im);
          });
        }
      });
      if (grid.childNodes.length) nodes.push(grid);
    }
    if (files.length) {
      var fileBox = document.createElement("div");
      fileBox.className = "att-files";
      files.forEach(function (att) {
        var card = document.createElement("button");
        card.type = "button";
        card.className = "att-file";
        card.title = "클릭해서 내려받기";
        card.innerHTML = H().ph("file-text") + '<span class="att-file-name"></span><span class="att-file-meta"></span>';
        card.querySelector(".att-file-name").textContent = att.filename || "파일";
        var meta = fmtSize(att.bytes);
        if (att.chars) meta += " · " + Number(att.chars).toLocaleString("ko-KR") + "자";
        card.querySelector(".att-file-meta").textContent = meta;
        card.addEventListener("click", function () { downloadAttachment(att); });
        fileBox.appendChild(card);
      });
      nodes.push(fileBox);
    }
    return nodes;
  }

  /* 자율 목표 상태 줄 — "자율 목표 · 7/20턴 · 03:12 / 30:00" */
  function syncGoalStatus(runId) {
    if (goalRun.id === runId) return;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
      if (st && st.goal_mode) startGoalStatus(st); else if (goalRun.id !== runId) stopGoalStatus();
    }).catch(function () { /* 상태 줄은 실패해도 조용히 */ });
  }

  function startGoalStatus(st) {
    stopGoalStatus();
    var lim = goalLimits();
    var created = Date.parse(st.created_at || "");
    goalRun = {
      id: st.id, started: isFinite(created) ? created : Date.now(), step: Number(st.step_no || 0),
      max: Number(st.max_steps || lim.max_turns || 20), minutes: Number(lim.max_minutes || 30), timer: null
    };
    renderGoalStatus();
    goalRun.timer = setInterval(renderGoalStatus, 1000);
  }

  function stopGoalStatus() {
    if (goalRun.timer) { clearInterval(goalRun.timer); goalRun.timer = null; }
    goalRun.id = null; goalRun.step = 0; goalRun.max = 0;
    var el = $("goal-status");
    if (el) { el.hidden = true; el.textContent = ""; }
  }

  function renderGoalStatus() {
    var el = $("goal-status");
    if (!el) return;
    if (!goalRun.id) { el.hidden = true; return; }
    function mmss(sec) {
      var m = Math.floor(sec / 60), s = sec % 60;
      return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    }
    var elapsed = Math.max(0, Math.floor((Date.now() - goalRun.started) / 1000));
    var total = goalRun.minutes > 0 ? goalRun.minutes * 60 : 0;
    el.textContent = "자율 목표 · " + goalRun.step + "/" + goalRun.max + "턴 · " + mmss(elapsed) + (total ? " / " + mmss(total) : "");
    el.hidden = false;
  }

  /* ── v0.7.0 C1: 입력창 위 실시간 진행률 바 (다단계 도구 실행) ──────────
     SSE step_start/step payload 로 지금 실행의 단계 수·진행률·현재 작업을 한 줄로 보여 준다.
     첫 도구 단계가 시작될 때 나타나며, 클릭하면 위로 펼쳐 지금까지의 도구·파일 목록을 보여 준다.
     완료 시 자동으로 접힌 뒤 사라지고, 취소·오류·화면 전환 시 즉시 숨긴다. */
  var PROGRESS_DEFAULT_MAX = 60;  // 옛 기본값(참고용) — 진행률 분모로는 쓰지 않는다.
  function progressDefaultTotal() { return PROGRESS_DEFAULT_MAX; }
  function progressBarEl() { return $("progress-bar"); }
  function syncProgressSpace(visible, bar) {
    var rootEl = document.documentElement;
    if (!visible) {
      document.body.classList.remove("has-progress");
      rootEl.style.removeProperty("--progress-bar-h");
      return;
    }
    document.body.classList.add("has-progress");
    var inner = bar ? bar.querySelector(".progress-inner") : null;
    var h = inner ? Math.ceil(inner.getBoundingClientRect().height) : 0;
    if (h > 0) rootEl.style.setProperty("--progress-bar-h", h + "px");
  }
  function hideProgressNow() {
    var bar = progressBarEl();
    if (bar) { bar.hidden = true; bar.innerHTML = ""; bar.classList.remove("progress-leaving"); }
    syncProgressSpace(false);
  }
  /* v0.7.1: 분모는 '명시적 단계 계획'(plan_total)이 있을 때만 쓴다. max_steps(최대 60)는 계획이 아니다. */
  function progressPlanOf(value) {
    var t = Number(value);
    return (isFinite(t) && t > 0) ? Math.floor(t) : 0;
  }
  function resetProgress(runId, planTotal) {
    if (progressState.hideTimer) { clearTimeout(progressState.hideTimer); progressState.hideTimer = null; }
    progressState.visible = false;
    progressState.runId = runId ? String(runId) : "";
    progressState.planTotal = progressPlanOf(planTotal);
    progressState.done = 0;
    progressState.label = "";
    progressState.steps = [];
    progressState.open = false;
    progressState.fetched = false;
    hideProgressNow();
  }
  function fetchProgressTotal(runId) {
    if (progressState.fetched || !runId) return;
    progressState.fetched = true;
    H().api("/api/runs/" + encodeURIComponent(runId)).then(function (st) {
      if (!st || progressState.runId !== String(runId)) return;
      var t = progressPlanOf(st.plan_total);
      if (t > 0) { progressState.planTotal = t; renderProgress(); }
    }).catch(function () { /* 실행 정보 조회 실패는 계획 없음으로 계속 */ });
  }
  /* 현재 실행(run)에 맞춰 진행률 상태를 준비한다. 계획(plan_total)이 없으면 0 으로 두고 '실행 중 · N단계'로 보여 준다. */
  function setProgressRun(runId, planTotal) {
    if (!runId) return;
    var rid = String(runId);
    var t = progressPlanOf(planTotal);
    if (progressState.runId !== rid) {
      progressState.runId = rid;
      progressState.planTotal = t;
      progressState.done = 0; progressState.label = ""; progressState.steps = [];
      progressState.open = false; progressState.visible = false; progressState.fetched = false;
      hideProgressNow();
    } else if (t > 0) {
      progressState.planTotal = t;
    }
    fetchProgressTotal(rid);
  }
  function progressWorkLabel(tool, summary) {
    var toolText = toolLabel(tool);
    var raw = String(summary == null ? "" : summary).replace(/\s+/g, " ").trim();
    if (!raw) return toolText;
    var detail = raw;
    if (/^https?:\/\//i.test(detail)) detail = detail.replace(/^https?:\/\//i, "");
    else if (detail.indexOf("\\") >= 0 || detail.indexOf("/") >= 0) {
      var parts = detail.split(/[\\/]+/).filter(function (p) { return !!p; });
      if (parts.length) detail = parts[parts.length - 1];
    }
    /* v0.7.2: '직접 조작 요청 · 직접 조작 요청: ...' 처럼 같은 라벨이 두 번 붙지 않게 한다. */
    var lowTool = toolText.toLowerCase(), lowDetail = detail.toLowerCase();
    if (lowDetail === lowTool) detail = "";
    else if (lowDetail.indexOf(lowTool) === 0) detail = detail.slice(toolText.length).replace(/^[\s:：·\-]+/, "");
    if (!detail) return toolText;
    if (detail.length > 42) detail = detail.slice(0, 41) + "…";
    return toolText + " · " + detail;
  }
  function upsertProgressStep(no, tool, summary, status) {
    var list = progressState.steps;
    for (var i = 0; i < list.length; i++) {
      if (list[i].no === no) {
        if (tool) list[i].tool = tool;
        if (summary) list[i].summary = summary;
        if (status) list[i].status = status;
        return list[i];
      }
    }
    var entry = { no: no, tool: tool || "tool", summary: summary || "", status: status || "running" };
    list.push(entry);
    list.sort(function (a, b) { return a.no - b.no; });
    return entry;
  }
  function progressOnStepStart(runId, data) {
    if (!runId) return;
    setProgressRun(runId, data && data.plan_total);
    var no = Math.max(0, Number(data && data.step_no) || 0);
    var tool = String((data && data.tool) || "");
    var summary = String((data && data.summary) || "");
    upsertProgressStep(no, tool, summary, "running");
    progressState.visible = true;
    progressState.done = Math.max(1, no + 1);
    progressState.label = progressWorkLabel(tool, summary);
    renderProgress();
  }
  function progressOnStep(runId, data) {
    if (!runId) return;
    setProgressRun(runId, data && data.plan_total);
    var no = Math.max(0, Number(data && data.step_no) || 0);
    var tool = String((data && data.tool) || "");
    var summary = String((data && data.summary) || "");
    var failed = !!(data && data.ok === false);
    upsertProgressStep(no, tool, summary, failed ? "fail" : "ok");
    progressState.visible = true;
    progressState.done = Math.max(progressState.done, no + 1);
    progressState.label = progressWorkLabel(tool, summary) + (failed ? " (실패)" : "");
    renderProgress();
  }
  /* v0.7.1: 계획이 있으면 'k/N · P%', 없으면 '실행 중 · N단계' — 최대 단계 수(60)를 진척처럼 보여 주지 않는다. */
  function progressText() {
    var done = Math.max(0, Number(progressState.done) || 0);
    var plan = progressPlanOf(progressState.planTotal);
    var pct = plan > 0 ? Math.max(0, Math.min(100, Math.round(done / plan * 100))) : 0;
    var text = plan > 0 ? (done + "/" + plan + " · " + pct + "%") : ("실행 중 · " + Math.max(1, done) + "단계");
    if (progressState.label) text += " · " + progressState.label;
    return { done: done, plan: plan, pct: pct, text: text };
  }
  function renderProgress() {
    var bar = progressBarEl();
    if (!bar) return;
    if (!progressState.visible || !progressState.runId) { hideProgressNow(); return; }
    var info = progressText();
    var open = !!progressState.open;
    var html = '<div class="progress-inner">' +
      '<button type="button" class="progress-head" aria-expanded="' + (open ? "true" : "false") +
      '" aria-controls="progress-list" title="' + (open ? "진행 목록 접기" : "진행 목록 펼치기") + '">' +
      '<span class="progress-text">' + H().esc(info.text) + '</span>' + H().ph("caret-down") +
      '</button>';
    if (open) {
      html += '<ol class="progress-list" id="progress-list">' + progressState.steps.map(function (st) {
        var statusText = st.status === "ok" ? "완료" : (st.status === "fail" ? "실패" : "진행 중");
        var statusIcon = st.status === "ok" ? "check" : (st.status === "fail" ? "x" : "circle-notch");
        var raw = String(st.summary || "");
        return '<li class="progress-item ' + H().esc(st.status) + '">' +
          '<span class="progress-status" aria-label="' + statusText + '">' + H().ph(statusIcon) + '</span>' +
          '<span class="progress-item-tool">' + H().esc(toolLabel(st.tool)) + '</span>' +
          '<span class="progress-item-text" title="' + H().esc(raw) + '">' + H().esc(raw || statusText) + '</span>' +
          '</li>';
      }).join("") + '</ol>';
    }
    var fill = info.plan > 0
      ? '<div class="progress-fill" style="width:' + info.pct + '%"></div>'
      : '<div class="progress-fill indeterminate"></div>';
    html += '<div class="progress-track" aria-hidden="true">' + fill + '</div></div>';
    bar.hidden = false;
    bar.classList.remove("progress-leaving");
    bar.innerHTML = html;
    var head = bar.querySelector(".progress-head");
    if (head) head.addEventListener("click", function () {
      progressState.open = !progressState.open;
      renderProgress();
    });
    syncProgressSpace(true, bar);
  }
  /* 실행 종료: 완료면 살짝 접히며 사라지고, 취소·오류·화면 전환은 즉시 숨긴다 */
  function hideProgress(animate) {
    if (progressState.hideTimer) { clearTimeout(progressState.hideTimer); progressState.hideTimer = null; }
    progressState.visible = false;
    progressState.open = false;
    var bar = progressBarEl();
    if (!bar) { syncProgressSpace(false); return; }
    var finish = function () {
      progressState.hideTimer = null;
      if (progressState.visible) return;
      bar.hidden = true;
      bar.innerHTML = "";
      bar.classList.remove("progress-leaving");
      syncProgressSpace(false);
    };
    if (animate && window.BroccoliMotion && !window.BroccoliMotion.reducedMotion()) {
      var list = bar.querySelector(".progress-list");
      if (list && list.parentNode) list.parentNode.removeChild(list);
      var head = bar.querySelector(".progress-head");
      if (head) head.setAttribute("aria-expanded", "false");
      bar.classList.add("progress-leaving");
      progressState.hideTimer = setTimeout(finish, 180);
    } else {
      finish();
    }
  }

  /* ── 보내기·중지 ───────────────────────────────────────── */
  /* UX5: 세션별 대기열 */
  function queueFor(sid) {
    sid = String(sid || "");
    if (!queues[sid]) queues[sid] = [];
    return queues[sid];
  }
  function queueBarEl() { return $("queue-bar"); }
  /* v0.5.3: 입력창 바로 위 접이식 대기열 바 — 0건이면 숨김, 1건 이상이면 "대기 중인 요청 N건" 바를 입력창 위에 띄운다.
     클릭해 펼치면 아래(입력창)는 그대로 두고 위로 열리며 순번·대화 내용 미리보기·개별 취소 버튼이 보인다.
     앞 요청이 끝나면 dispatchQueue 가 바로 다음 요청을 올린다. */
  var QUEUE_PREVIEW_CHARS = 80;
  /* 대기열 바가 떠 있는 동안 body.has-queue 로 대화 영역 아래 여백('생각 중…' 표시 자리)과 토스트 위치를 비켜 준다.
     --queue-bar-h 에는 지금 그려진 바의 실제 높이(접힘 한 줄 · 펼침은 목록까지)를 넣어 토스트가 바 위로 올라간다. */
  function syncQueueBarSpace(visible, bar) {
    var rootEl = document.documentElement;
    if (!visible) {
      document.body.classList.remove("has-queue");
      rootEl.style.removeProperty("--queue-bar-h");
      return;
    }
    document.body.classList.add("has-queue");
    var inner = bar ? bar.querySelector(".queue-inner") : null;
    var h = inner ? Math.ceil(inner.getBoundingClientRect().height) : 0;
    if (h > 0) rootEl.style.setProperty("--queue-bar-h", h + "px");
  }
  function renderQueueBar() {
    var bar = queueBarEl();
    if (!bar) return;
    var sid = currentSessionId;
    var list = sid ? queueFor(sid) : [];
    if (!list.length || (H().state && H().state.view && H().state.view !== "chat")) {
      bar.hidden = true; bar.innerHTML = ""; queueState.open = false; syncQueueBarSpace(false); return;
    }
    bar.hidden = false;
    var failed = queueState.failed === sid;
    var open = !!queueState.open;
    var html = '<div class="queue-inner"><div class="queue-head">' +
      '<button type="button" class="queue-toggle" aria-expanded="' + (open ? "true" : "false") + '" aria-controls="queue-list" title="' +
      (open ? "대기열 접기" : "대기열 펼치기") + '">' + H().ph("caret-down") +
      '<span class="queue-count">대기 중인 요청 ' + list.length + '건</span></button>' +
      (failed ? '<button type="button" class="btn small primary" data-queue-retry>다음 요청 실행</button>'
              : '<span class="queue-hint">현재 요청이 끝나면 차례로 실행해요</span>') +
      '</div>';
    if (open) {
      html += '<ol class="queue-list" id="queue-list">' + list.map(function (item, idx) {
        var raw = String(item.content || "").replace(/\s+/g, " ").trim();
        var prev = raw ? (raw.length > QUEUE_PREVIEW_CHARS ? raw.slice(0, QUEUE_PREVIEW_CHARS) + "…" : raw) : "(첨부만 있음)";
        var att = (item.attachment_ids || []).length;
        return '<li class="queue-item" data-queue-id="' + H().esc(String(item.id)) + '">' +
          '<span class="queue-idx" aria-label="순번 ' + (idx + 1) + '">' + (idx + 1) + '</span>' +
          '<span class="queue-item-text" title="' + H().esc(raw) + '">' + H().esc(prev) + (att ? ' <span class="queue-att">첨부 ' + att + '</span>' : '') + '</span>' +
          '<button type="button" class="queue-cancel" data-queue-cancel="' + H().esc(String(item.id)) + '" aria-label="' + (idx + 1) + '번 대기 요청 취소">취소</button></li>';
      }).join("") + '</ol><div class="queue-foot"><button type="button" class="inline-link" data-queue-clear>모두 취소</button></div>';
    }
    html += '</div>';
    bar.innerHTML = html;
    syncQueueBarSpace(true, bar);
    var tog = bar.querySelector(".queue-toggle");
    if (tog) tog.addEventListener("click", function () { queueState.open = !queueState.open; renderQueueBar(); });
    var retry = bar.querySelector("[data-queue-retry]");
    if (retry) retry.addEventListener("click", function () { queueState.failed = null; renderQueueBar(); if (sid) dispatchQueue(sid); });
    bar.querySelectorAll("[data-queue-cancel]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var qid = btn.getAttribute("data-queue-cancel");
        queues[String(sid)] = list.filter(function (x) { return String(x.id) !== String(qid); });
        renderQueueBar();
      });
    });
    var clr = bar.querySelector("[data-queue-clear]");
    if (clr) clr.addEventListener("click", function () {
      queues[String(sid)] = []; queueState.open = false; queueState.failed = null; renderQueueBar();
    });
  }
  function enqueueCurrent() {
    var input = $("composer-input");
    if (!input) return;
    var text = contentWithPathRefs(input.value.trim());
    var pending = composer.attachments.slice();
    if (!text && !pending.length) return;
    if (!H().state.token) { H().toast("접속 정보가 만료됐어요. 앱을 다시 열어 주세요."); return; }
    if (pending.some(function (c) { return c.status === "uploading"; })) {
      H().toast("첨부를 올리는 중이에요 — 잠깐만 기다려 주세요."); return;
    }
    if (pending.some(function (c) { return c.status !== "done" || !c.attId; })) {
      H().toast("실패한 첨부는 빼고 보내 주세요."); return;
    }
    var item = {
      id: queueState.nextId++, content: text,
      attachment_ids: pending.map(function (c) { return c.attId; }),
      optimistic: pending.map(function (c) {
        return { kind: c.kind, filename: c.name, bytes: c.size, chars: c.chars || 0, previewUrl: c.previewUrl || "", url: "" };
      }),
      reasoning: composer.reasoning, goal_mode: !!composer.goalOn
    };
    var sid = currentSessionId || H().state.sessionId || "__new__";
    queueFor(sid).push(item);
    input.value = ""; resetPasteState(); closeQuick(); clearChips(true);
    composer.goalOn = false; paintTools(); updateComposer();
    renderQueueBar();
    H().toast("대기열에 추가했어요 (" + queueFor(sid).length + "건)");
  }
  function dispatchQueue(sid) {
    sid = String(sid || currentSessionId || "");
    if (!sid || run.busy) return;
    var list = queueFor(sid);
    if (!list.length) { renderQueueBar(); return; }
    var item = list.shift();
    renderQueueBar();
    executeQueued(sid, item);
  }
  function executeQueued(sid, item) {
    var attachIds = (item.attachment_ids || []).slice();
    var optimistic = (item.optimistic || []).slice();
    if (item.content) appendBubble("user", item.content, null, optimistic, new Date().toISOString());
    else if (optimistic.length) appendBubble("user", "", null, optimistic, new Date().toISOString());
    var box = messagesBox();
    if (box) { var old = box.querySelector(".activity"); if (old) old.remove(); }
    if (run.es) { try { run.es.close(); } catch (err) { /* ignore */ } run.es = null; }
    run.id = null; run.lastId = 0; run.startedAt = 0;
    resetProgress();
    setBusy(true);
    live.started = 0;
    setLive("think", "생각 중…"); showTyping();
    var body = { content: item.content || "", reasoning: item.reasoning || "auto", goal_mode: !!item.goal_mode };
    if (attachIds.length) body.attachment_ids = attachIds;
    H().api("/api/sessions/" + encodeURIComponent(sid) + "/messages", { method: "POST", body: body }).then(function (res) {
      run.id = res.run_id;
      setProgressRun(res.run_id, res && res.plan_total);
      attachRun(res.run_id, 0);
      H().loadSessions();
    }).catch(function (err) {
      hideTyping(); clearLive(); setBusy(false); hideProgress(false);
      appendNote(H().errText(err, "메시지를 보내지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
      var input = $("composer-input");
      if (input && !input.value.trim() && item.content) { input.value = item.content; updateComposer(); }
      queueFor(sid).unshift(item);
      queueState.failed = sid;
      renderQueueBar();
    });
  }

  function onSubmit() {
    if (run.busy) { enqueueCurrent(); return; }
    var input = $("composer-input");
    if (!input) return;
    var text = contentWithPathRefs(input.value.trim());
    var pending = composer.attachments.slice();
    if (!text && !pending.length) return;
    if (!H().state.token) { H().toast("접속 정보가 만료됐어요. 앱을 다시 열어 주세요."); return; }
    if (pending.some(function (c) { return c.status === "uploading"; })) {
      H().toast("첨부를 올리는 중이에요 — 잠깐만 기다려 주세요.");
      return;
    }
    if (pending.some(function (c) { return c.status !== "done" || !c.attId; })) {
      H().toast("실패한 첨부는 빼고 보내 주세요.");
      return;
    }
    pendingConnectText = text;
    /* v0.8.6: "음성으로 PC 조작하고 싶어" 처럼 물으면 AI 호출 없이 설정 방법과 바로가기를 안내한다. */
    if (!pending.length && wantsVoiceGuide(text)) {
      pendingConnectText = "";
      handleVoiceGuideSubmit(text);
      return;
    }
    /* v0.5.5 (2위): 모델 미설정 상태에서 보내면 에러 대신 연결 마법사를 띄우고,
       연결을 마치면 방금 입력한 문장을 자동 전송한다. (입력창 내용은 그대로 둔다) */
    if (!hasModel()) {
      pendingConnectSend = true;
      H().toast("AI를 연결하면 방금 쓴 문장을 바로 보내 드릴게요");
      openConnectWizardForPending();
      return;
    }
    var body = { content: text, reasoning: composer.reasoning, goal_mode: !!composer.goalOn };
    if (pending.length) body.attachment_ids = pending.map(function (c) { return c.attId; });
    /* 낙관적 말풍선용 — 칩의 미리보기 URL 을 그대로 쓴다(전송 성공 뒤에도 말풍선을 위해 유지) */
    var optimistic = pending.map(function (c) {
      return { kind: c.kind, filename: c.name, bytes: c.size, chars: c.chars || 0, previewUrl: c.previewUrl || "", url: "" };
    });

    var ensure = currentSessionId ? Promise.resolve(currentSessionId) : H().api("/api/sessions", { method: "POST", body: {} }).then(function (s) {
      currentSessionId = s.id;
      H().state.sessionId = s.id;
      history.replaceState(null, "", location.pathname + location.search + "#/chat/" + encodeURIComponent(s.id));
      return s.id;
    });
    ensure.then(function (sid) {
      input.value = "";
      resetPasteState();
      closeQuick();
      updateComposer();
      appendBubble("user", text, null, optimistic, new Date().toISOString());
      var box = messagesBox();
      if (box) {
        var old = box.querySelector(".activity");
        if (old) old.remove();
      }
      if (run.es) { try { run.es.close(); } catch (err) { /* ignore */ } run.es = null; }
      run.id = null; run.lastId = 0; run.startedAt = 0;
      resetProgress();
      setBusy(true);
      live.started = 0;
      setLive("think", "생각 중…");
      showTyping();
      return H().api("/api/sessions/" + encodeURIComponent(sid) + "/messages", { method: "POST", body: body }).then(function (res) {
        run.id = res.run_id;
        setProgressRun(res.run_id, res && res.plan_total);
        clearChips(true);            // 업로드된 첨부 칩 비움(낙관적 말풍선의 미리보기 URL 은 유지)
        if (composer.goalOn) { composer.goalOn = false; }  // 자율 목표는 1회성 — 보내면 자동으로 꺼진다
        paintTools();
        attachRun(res.run_id, 0);
        H().loadSessions();
      });
    }).catch(function (err) {
      hideTyping();
      setBusy(false);
      hideProgress(false);
      appendNote(H().errText(err, "메시지를 보내지 못했어요. 잠시 후 다시 시도해 주세요."), "error");
    });
  }

  function onInput() { updateComposer(); updateQuickPopup(); }

  function onStop() {
    if (!run.busy || !run.id) return;
    var runId = run.id;
    /* v0.3: [중지] 즉시 중단 — 서버 취소 신호를 보내는 즉시 화면·입력창을 바로 풀고,
       진행 중 LLM 스트림·도구·서브프로세스는 서버가 cancel_event 로 즉시 끊는다. */
    H().api("/api/runs/" + encodeURIComponent(runId) + "/cancel", { method: "POST", body: {} })
      .catch(function (err) { appendNote(H().errText(err, "중지를 요청하지 못했어요. 잠시 후 다시 시도해 주세요."), "error"); });
    H().toast("중지했어요");
    finishRun("canceled", runId);
  }

  /* v0.8.2: 음성 명령이 현재 열려 있는 세션에서 시작되면 화면에도 바로 붙는다 */
  var voiceRunSeen = "";
  function checkVoiceDriveRun() {
    var H0 = H();
    if (!currentSessionId || document.hidden || !H0 || !H0.api) return;
    if (!(H0.state && H0.state.token)) return;
    if (run.busy) return;
    H0.api("/api/voice/status").then(function (st) {
      var ad = st && st.active_drive;
      if (!ad || !ad.run_id) return;
      if (String(ad.session_id || "") !== String(currentSessionId || "")) {
        /* 열려 있는 대화가 없을 때만 새로 생긴 음성 대화를 연다 */
        if (currentSessionId) return;
        if (voiceRunSeen === ad.run_id) return;
        voiceRunSeen = ad.run_id;
        if (H0.openSession) H0.openSession(ad.session_id);
        return;
      }
      if (voiceRunSeen === ad.run_id) return;
      voiceRunSeen = ad.run_id;
      loadMessages(currentSessionId);
    }).catch(function () {});
  }
  window.setInterval(checkVoiceDriveRun, 2000);

  window.BroccoliChat = {
    onSubmit: onSubmit, onInput: onInput, onStop: onStop, onKeyDown: onQuickKeyDown,
    refreshTools: function () { paintTools(); }, updateSetupNote: updateSetupNote
  };
})();
