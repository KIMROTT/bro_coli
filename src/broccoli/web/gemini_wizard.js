/* v0.5.0 — Google Gemini 무료 키 1분 시작 마법사 (3단계)
 * 1단계: [Google AI Studio 열기] + 3줄 안내 + 직접 붙여넣기
 * 2단계: 마법사가 열려 있는 동안에만 클립보드에서 AIza... / AQ.... 키 감지 → 마스킹 확인 후 채움
 *        (앱 창: pywebview 브리지, 브라우저 모드: [클립보드에서 붙여넣기] 버튼만)
 * 3단계: 연결 테스트 → 기본 모델(메인·보조) 자동 설정 → 채팅 화면으로 이동
 * 공개: window.BroccoliGeminiWizard = { open: open, close: close }
 */
(function () {
  "use strict";

  var GEMINI_KEY_URL = "https://aistudio.google.com/apikey";
  /* v0.5.8: 표준 키(AIza + 35자) + AI Studio 신형 인증 키(AQ. + 42~120자, 보통 53자) */
  var KEY_RE = /^(?:AIza[0-9A-Za-z_\-]{35}|AQ\.[0-9A-Za-z_\-]{42,120})$/;
  var TRUNCATED_MSG = "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요. AI Studio에서 키를 클릭해 상세 창의 [Copy key]를 누르면 전체 키가 복사돼요.";
  var POLL_MS = 900;

  var wiz = {
    step: 1, session: "", timer: 0, key: "", detected: "", busy: false,
    error: "", errorKind: "", message: "", onDone: null, onCancel: null, manualOpen: false, finished: false,
    /* v0.6.0: mode 'free'(무료 시작 → flash-lite 메인) / 'full'(고성능 → 최신 flash 메인) */
    mode: "full", locking: false, lockStarted: false, keyLen: 0, pending: null
  };
  var lastFocus = null;
  var keyHandler = null;

  function H() { return window.Broccoli; }
  function esc(t) { return (H() && typeof H().esc === "function") ? H().esc(t) : String(t == null ? "" : t); }
  function toast(t) { if (H() && typeof H().toast === "function") H().toast(t); }
  function Vault() { return window.BroccoliVault || {}; }
  function stripModels(id) {
    return Vault().stripModelsPrefix ? Vault().stripModelsPrefix(id) : String(id == null ? "" : id).replace(/^models\//, "");
  }
  /* 키 검증 실패 — 입력창 좌우 ±6px, 250ms 흔들림(공통 vault_ux) */
  function shakeKey() {
    var el = root();
    var input = el && el.querySelector("#gq-manual-key, #gq-lock-input");
    if (input && Vault().shake) Vault().shake(input);
  }
  function root() { return document.getElementById("gq-root"); }
  function bridge() {
    try { return (window.pywebview && window.pywebview.api) ? window.pywebview.api : null; } catch (err) { return null; }
  }
  function hasClipboardBridge() {
    var b = bridge();
    return !!(b && typeof b.clipboard_watch_start === "function" && typeof b.clipboard_probe === "function");
  }
  function maskKey(key) {
    var s = String(key || "");
    return s.length > 8 ? (s.slice(0, 4) + "••••••••" + s.slice(-4)) : "••••";
  }
  /* 목록에 줄여 보인 키(…)이거나 길이가 모자란 AIza/AQ. 문자열인지 — "전체 키를 복사" 안내용 */
  function looksTruncated(v) {
    var s = String(v == null ? "" : v).trim();
    if (!s || KEY_RE.test(s)) return false;
    if (s.indexOf("AQ.") === 0 || s.indexOf("AIza") === 0) return true;
    if ((s.indexOf("…") >= 0 || s.indexOf("...") >= 0) && (s.indexOf("AQ.") >= 0 || s.indexOf("AIza") >= 0)) return true;
    return false;
  }
  function newSessionId() {
    return "gq-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
  }

  /* ── 마법사 열기 / 닫기 ─────────────────────────────────── */
  function open(opts) {
    opts = opts || {};
    if (root()) return;
    wiz.step = 1; wiz.key = ""; wiz.detected = ""; wiz.busy = false;
    wiz.error = ""; wiz.errorKind = ""; wiz.message = ""; wiz.manualOpen = !!opts.manual;
    /* v0.6.0: 온보딩 좌측 무료 시작은 mode:'free'(quick-setup 이 flash-lite 를 메인·보조로) */
    wiz.mode = (opts && opts.mode === "free") ? "free" : "full";
    wiz.locking = false; wiz.lockStarted = false; wiz.keyLen = 0; wiz.pending = null;
    wiz.onDone = typeof opts.onDone === "function" ? opts.onDone : null;
    wiz.onCancel = typeof opts.onCancel === "function" ? opts.onCancel : null;
    wiz.finished = false;
    lastFocus = document.activeElement;
    var el = document.createElement("div");
    el.id = "gq-root";
    el.className = "gq-overlay";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-label", "Google Gemini 1분 시작");
    document.body.appendChild(el);
    keyHandler = function (e) {
      /* 발급 가이드 모달이 위에 떠 있으면 Escape 는 그 모달만 닫는다 */
      if (document.getElementById("api-guide-root") || document.getElementById("api-help-root")) return;
      if (e.key === "Escape") { e.preventDefault(); close(); }
    };
    document.addEventListener("keydown", keyHandler, true);
    window.addEventListener("pagehide", onPageHide);
    paint();
  }

  function onPageHide() { stopWatch(); }

  function close() {
    var wasFinished = wiz.finished;
    var onCancel = wiz.onCancel;
    stopWatch();
    var el = root();
    if (el) el.remove();
    if (keyHandler) { document.removeEventListener("keydown", keyHandler, true); keyHandler = null; }
    window.removeEventListener("pagehide", onPageHide);
    wiz.key = ""; wiz.detected = ""; wiz.busy = false;
    wiz.locking = false; wiz.lockStarted = false; wiz.keyLen = 0; wiz.pending = null;
    wiz.onDone = null; wiz.onCancel = null; wiz.finished = false;
    if (lastFocus && typeof lastFocus.focus === "function") {
      try { lastFocus.focus(); } catch (err) { /* ignore */ }
    }
    lastFocus = null;
    /* v0.5.5: 취소(Escape·[나중에])로 닫히면 호출한 쪽에 알린다(온보딩 재열기 / 입력창 유지). */
    if (!wasFinished && typeof onCancel === "function") {
      try { onCancel(); } catch (err) { /* ignore */ }
    }
  }

  /* ── 클립보드 감지 — 마법사가 열려 있는 동안에만 ─────────── */
  function startWatch() {
    stopWatch();
    if (!hasClipboardBridge()) return;
    wiz.session = newSessionId();
    var b = bridge();
    try { Promise.resolve(b.clipboard_watch_start(wiz.session)).catch(function () {}); } catch (err) { /* ignore */ }
    wiz.timer = setInterval(pollClipboard, POLL_MS);
    pollClipboard();
  }

  function pollClipboard() {
    if (!root() || wiz.step !== 2 || wiz.busy) { stopWatch(); return; }
    var b = bridge();
    if (!b || typeof b.clipboard_probe !== "function" || !wiz.session) { stopWatch(); return; }
    var session = wiz.session;
    Promise.resolve(b.clipboard_probe(session)).then(function (res) {
      if (!root() || wiz.step !== 2 || wiz.session !== session) return;
      if (!res) return;
      if (res.active === false) {  /* 만료 → 세션 갱신 */
        try { Promise.resolve(b.clipboard_watch_start(session)).catch(function () {}); } catch (err) { /* ignore */ }
        return;
      }
      if (res.found && res.key && KEY_RE.test(String(res.key))) {
        wiz.detected = String(res.key);
        stopWatch();               /* 키를 찾은 즉시 감지 중단 */
        paint();
      } else if (res.truncated) {
        /* v0.5.8: 목록에 줄여 보인 키(…)를 복사함 — 전체 키를 복사하도록 안내 */
        if (wiz.message !== TRUNCATED_MSG) { wiz.message = TRUNCATED_MSG; paint(); }
      } else if (wiz.message === TRUNCATED_MSG) {
        wiz.message = ""; paint();
      }
    }).catch(function () {});
  }

  function stopWatch() {
    if (wiz.timer) { clearInterval(wiz.timer); wiz.timer = 0; }
    var b = bridge();
    if (b && typeof b.clipboard_watch_stop === "function" && wiz.session) {
      try { Promise.resolve(b.clipboard_watch_stop(wiz.session)).catch(function () {}); } catch (err) { /* ignore */ }
    }
    wiz.session = "";
  }

  /* ── 1단계 동작 ─────────────────────────────────────────── */
  function openStudio() {
    var url = GEMINI_KEY_URL;
    var b = bridge();
    if (b && typeof b.open_url === "function") {
      Promise.resolve(b.open_url(url)).then(function (res) {
        if (!res || !res.ok) window.open(url, "_blank", "noopener");
      }).catch(function () { window.open(url, "_blank", "noopener"); });
    } else {
      window.open(url, "_blank", "noopener");
    }
    wiz.step = 2; wiz.detected = ""; wiz.message = ""; wiz.error = "";
    paint();
    startWatch();
  }

  function readClipboardOnce() {
    if (!navigator.clipboard || !navigator.clipboard.readText) {
      wiz.message = "이 환경에서는 클립보드를 읽을 수 없어요. 키를 직접 붙여넣어 주세요.";
      paint();
      return;
    }
    navigator.clipboard.readText().then(function (text) {
      var k = String(text || "").trim();
      if (KEY_RE.test(k)) { wiz.detected = k; wiz.message = ""; stopWatch(); paint(); }
      else if (looksTruncated(k)) { wiz.message = TRUNCATED_MSG; paint(); }
      else { wiz.message = "복사된 내용에서 AIza... 또는 AQ.... 형식의 키를 찾지 못했어요. 상세 창의 [Copy key]로 전체 키를 복사했는지 확인해 주세요."; paint(); }
    }).catch(function () {
      wiz.message = "클립보드를 읽지 못했어요. 키를 직접 붙여넣어 주세요.";
      paint();
    });
  }

  function openGuideModal() {
    /* v0.5.8: 전체 API 키 도움말이 아니라 Google AI Studio 6단계 이미지 가이드만 바로 연다 */
    if (window.BroccoliApiHelp && typeof window.BroccoliApiHelp.openGuide === "function") {
      window.BroccoliApiHelp.openGuide("gemini");
    } else if (window.BroccoliApiHelp && typeof window.BroccoliApiHelp.open === "function") {
      window.BroccoliApiHelp.open("gemini");
    }
  }

  /* ── 3단계: 연결 테스트 → 기본 모델 자동 설정 ────────────── */
  function connect(key, btn) {
    var value = String(key || "").trim();
    if (looksTruncated(value)) {
      /* v0.5.8: 서버에 보내기 전에 잘린 키를 걸러 안내한다 */
      wiz.busy = false; wiz.key = value; wiz.step = 3; wiz.error = TRUNCATED_MSG; wiz.errorKind = "auth";
      paint(); shakeKey(); return;
    }
    if (value.length < 8) { toast("API 키가 너무 짧아요. 다시 확인해 주세요."); shakeKey(); return; }
    if (wiz.busy) return;
    stopWatch();
    wiz.busy = true; wiz.key = value; wiz.error = ""; wiz.errorKind = ""; wiz.message = "";
    wiz.locking = false; wiz.lockStarted = false; wiz.pending = null;
    var start = function () {
      wiz.step = 3;
      paint();
      var mode = wiz.mode === "free" ? "free" : "full";
      H().api("/api/providers/gemini/quick-setup", { method: "POST", body: { api_key: value, mode: mode } }).then(function (res) {
        wiz.busy = false;
        if (res && res.ok) {
          /* v0.6.0: 키 평문을 상태에서도 즉시 비우고, 스크램블→마스크→체크마크 드로우 재생 후 완료 */
          wiz.keyLen = value.length;
          wiz.key = "";
          wiz.locking = true;
          wiz.lockStarted = false;
          wiz.pending = res;
          paint();
          return;
        }
        wiz.error = (res && res.message) || "연결하지 못했어요.";
        wiz.errorKind = (res && res.kind) || "unknown";
        paint();
        shakeKey();
      }).catch(function (err) {
        wiz.busy = false;
        wiz.error = (err && err.message) || "연결하지 못했어요.";
        wiz.errorKind = "network";
        paint();
        shakeKey();
      });
    };
    /* v0.6.0 파트 B: [이 키로 연결] → [확인 중…] 텍스트 스왑(200ms) 뒤 연결 확인 시작 */
    if (btn && Vault().setButtonState) {
      btn.disabled = true;
      Promise.resolve(Vault().setButtonState(btn, "확인 중…")).then(start);
    } else {
      start();
    }
  }

  function finish(res) {
    var onDone = wiz.onDone;
    wiz.finished = true;
    wiz.locking = false; wiz.lockStarted = false; wiz.pending = null;
    close();
    var pm = stripModels((res.primary && res.primary.model) || "");
    var am = stripModels((res.aux && res.aux.model) || "");
    toast("연결됐어요. 메인 " + pm + (am ? " · 보조 " + am : ""));
    var after = function () {
      var p = null;
      try { p = onDone ? onDone(res) : null; } catch (err) { p = null; }
      if (p && typeof p.then === "function") p.catch(function () {});
    };
    /* v0.5.5 (3위): loadSettings() 완료 후 화면 전환·배너 동기화 — 완료 직후 거짓 에러 배너 방지 */
    if (H() && typeof H().loadSettings === "function") {
      Promise.resolve(H().loadSettings()).then(after, after);
    } else {
      after();
    }
  }

  /* ── 그리기 ─────────────────────────────────────────────── */
  function dots() {
    var out = "";
    for (var i = 1; i <= 3; i += 1) out += '<span class="step-dot' + (i <= wiz.step ? " active" : "") + '"></span>';
    return '<div class="steps gq-steps" aria-hidden="true">' + out + '</div>';
  }

  function manualArea(label) {
    return '<div class="gq-manual">' +
      '<label class="gq-label" for="gq-manual-key">' + esc(label || "이미 키가 있어요 — 직접 붙여넣기") + '</label>' +
      '<div class="field-row"><input class="input mono" id="gq-manual-key" type="password" autocomplete="off" spellcheck="false" placeholder="AIza... 또는 AQ.... 로 시작하는 키를 붙여넣으세요" />' +
      '<button class="btn" id="gq-manual-go" type="button">이 키로 연결</button></div></div>';
  }

  function step1Html() {
    return '<div class="gq-body">' +
      '<p class="modal-sub">구글 계정만 있으면 카드 등록 없이 무료로 시작할 수 있어요. 1분이면 끝나요.</p>' +
      '<ol class="gq-guide">' +
      '<li>구글 계정으로 로그인</li>' +
      '<li>[API 키 만들기] 클릭 → 프로젝트는 [프로젝트 만들기] 선택</li>' +
      '<li>키를 클릭해 연 상세 창에서 [Copy key] / [키 복사] 누르기</li>' +
      '</ol>' +
      '<p class="field-hint">키는 AIza 또는 AQ.로 시작해요. 목록에 줄여 보이는 키가 아니라 상세 창의 [Copy key]·[키 복사]로 복사한 전체 키를 붙여넣어 주세요.</p>' +
      '<div class="gq-actions"><button class="btn primary" id="gq-open-studio" type="button">Google AI Studio 열기</button>' +
      '<button class="btn ghost" id="gq-guide" type="button">발급 가이드 보기</button>' +
      '<span class="field-hint">키를 복사하면 다음 화면에서 자동으로 찾아 드려요.</span></div>' +
      '<div class="gq-divider"><span>또는</span></div>' +
      manualArea("이미 키가 있어요 — 직접 붙여넣기") +
      '</div>';
  }

  function step2Html() {
    var bridgeOk = hasClipboardBridge();
    var body = '<div class="gq-body">';
    if (wiz.detected) {
      body += '<p class="modal-sub">복사된 키를 찾았어요. 이 키로 연결할까요?</p>' +
        '<div class="gq-found"><span class="gq-found-label">감지된 키</span><span class="mono gq-found-key">' + esc(maskKey(wiz.detected)) + '</span></div>' +
        '<div class="gq-actions"><button class="btn primary" id="gq-use-detected" type="button">이 키로 연결</button>' +
        '<button class="btn ghost" id="gq-rescan" type="button">다른 키를 복사할게요</button></div>' +
        '<div class="gq-actions"><button class="btn ghost" id="gq-prev-1" type="button">← 이전</button>' +
        '<button class="btn ghost" id="gq-guide-2" type="button">발급 가이드 보기</button></div>';
    } else {
      body += '<p class="modal-sub">' + (bridgeOk
        ? 'Google AI Studio에서 키를 복사하면 자동으로 찾아 드려요. 이 화면이 열려 있는 동안에만 확인해요.'
        : '키를 복사한 뒤 아래 [클립보드에서 붙여넣기]를 누르거나, 직접 붙여넣어 주세요.') + '</p>' +
        '<div class="gq-wait" id="gq-wait" role="status">' + (bridgeOk ? '복사된 키를 기다리는 중…' : '클립보드 확인 대기 중') + '</div>' +
        '<div class="gq-actions">' +
        (bridgeOk ? '' : '<button class="btn primary" id="gq-paste-clip" type="button">클립보드에서 붙여넣기</button>') +
        '<button class="btn ghost" id="gq-prev-1" type="button">← 이전</button>' +
        '<button class="btn ghost" id="gq-back-1" type="button">Google AI Studio 다시 열기</button>' +
        '<button class="btn ghost" id="gq-guide-2" type="button">발급 가이드 보기</button></div>';
      if (wiz.message) body += '<p class="meta-line err-text" role="status">' + esc(wiz.message) + '</p>';
    }
    body += '<div class="gq-divider"><span>또는</span></div>' + manualArea("직접 붙여넣기") +
      '<p class="field-hint">복사된 키는 이 PC의 암호화 금고에만 저장되고, 다른 내용은 읽거나 저장하지 않아요.</p>' +
      '</div>';
    return body;
  }

  function step3Html() {
    var body = '<div class="gq-body">';
    if (wiz.locking) {
      /* v0.6.0: 연결 성공 — 입력값 평문을 지우고 스크램블 잠금 + 체크마크 드로우(공통 vault_ux) */
      body += '<p class="modal-sub">연결됐어요. 키를 내 PC 금고에 안전하게 잠그는 중이에요…</p>' +
        '<div class="gq-found"><span class="gq-found-label">입력한 키</span><input class="input mono" id="gq-lock-input" type="password" value="" hidden autocomplete="off" spellcheck="false" /></div>' +
        '<div class="vault-status-line" id="gq-lock-status" role="status" aria-live="polite"></div>';
    } else if (wiz.busy) {
      body += '<p class="modal-sub">연결을 확인하고 기본 모델을 설정하고 있어요…</p>' +
        '<div class="gq-found"><span class="gq-found-label">입력한 키</span><span class="mono gq-found-key">' + esc(maskKey(wiz.key)) + '</span></div>' +
        '<div class="gq-wait" role="status"><span class="spinner" aria-hidden="true"></span> <span class="shimmer-text">연결 확인 중…</span></div>';
    } else if (wiz.error) {
      body += '<p class="modal-sub">연결하지 못했어요.</p>' +
        '<div class="gq-error" role="alert">' + esc(wiz.error) + '</div>' +
        '<div class="gq-actions"><button class="btn primary" id="gq-retry" type="button">다시 확인</button>' +
        '<button class="btn ghost" id="gq-prev-1" type="button">← 이전</button>' +
        '<button class="btn ghost" id="gq-back-1" type="button">Google AI Studio 열기</button>' +
        '<button class="btn ghost" id="gq-guide-3" type="button">발급 가이드 보기</button></div>' +
        manualArea("다른 키로 연결");
    }
    body += '</div>';
    return body;
  }

  function paint() {
    var el = root();
    if (!el) return;
    /* v0.5.5: 온보딩과 겹치지 않는 단일 번호 체계(1/3 → 2/3 → 3/3) */
    var titles = {
      1: "1/3 연결 — Google AI Studio 열기",
      2: "2/3 키 확인",
      3: "3/3 연결하고 시작하기"
    };
    var body = wiz.step === 1 ? step1Html() : (wiz.step === 2 ? step2Html() : step3Html());
    el.innerHTML = '<div class="gq-modal" role="document">' +
      '<div class="modal-head"><h2 class="modal-title" id="gq-title">' + esc(titles[wiz.step] || "") + '</h2>' +
      '<span class="gq-badge">' + (wiz.mode === "free" ? "무료 · 1분" : "고성능 · 1분") + '</span></div>' +
      dots() + body +
      '<div class="modal-foot"><button class="btn ghost small" id="gq-cancel" type="button">나중에</button><span class="spacer"></span>' +
      '<span class="field-hint">Google Gemini</span></div>' +
      '</div>';
    bind();
    if (wiz.step === 3 && wiz.locking && !wiz.lockStarted) startLockAnim();
  }

  /* v0.6.0: 키 확인 화면의 잠금 애니메이션 — 공통 BroccoliVault.scrambleLock 사용 */
  function startLockAnim() {
    wiz.lockStarted = true;
    var finishIt = function (res) {
      if (!res || !root()) return;
      wiz.locking = false;
      wiz.lockStarted = false;
      wiz.pending = null;
      finish(res);
    };
    setTimeout(function () {
      var el = root();
      if (!el) return;
      var input = el.querySelector("#gq-lock-input");
      var statusHost = el.querySelector("#gq-lock-status");
      var res = wiz.pending;
      if (input && Vault().scrambleLock) {
        Promise.resolve(Vault().scrambleLock(input, { length: wiz.keyLen, messageHost: statusHost })).then(function () {
          finishIt(res);
        });
      } else {
        finishIt(res);
      }
    }, 30);
  }

  function bind() {
    var el = root();
    if (!el) return;
    var on = function (id, ev, fn) {
      var n = el.querySelector("#" + id);
      if (n) n.addEventListener(ev, fn);
    };
    on("gq-cancel", "click", function () { close(); });
    on("gq-open-studio", "click", openStudio);
    on("gq-guide", "click", openGuideModal);
    on("gq-guide-2", "click", openGuideModal);
    on("gq-guide-3", "click", openGuideModal);
    on("gq-prev-1", "click", function () {
      stopWatch();
      wiz.step = 1; wiz.detected = ""; wiz.message = ""; wiz.error = ""; wiz.errorKind = "";
      paint();
    });
    on("gq-back-1", "click", function () { wiz.error = ""; openStudio(); });
    on("gq-paste-clip", "click", readClipboardOnce);
    on("gq-use-detected", "click", function () {
      if (wiz.detected) connect(wiz.detected, el.querySelector("#gq-use-detected"));
    });
    on("gq-rescan", "click", function () { wiz.detected = ""; wiz.message = ""; paint(); startWatch(); });
    on("gq-retry", "click", function () { if (wiz.key) connect(wiz.key, el.querySelector("#gq-retry")); });
    var manualGo = function () {
      var input = el.querySelector("#gq-manual-key");
      var value = input ? (input.value || "").trim() : "";
      if (value.length < 8) { toast("API 키가 너무 짧아요. 다시 확인해 주세요."); if (input) { if (Vault().shake) Vault().shake(input); input.focus(); } return; }
      connect(value, el.querySelector("#gq-manual-go"));
    };
    on("gq-manual-go", "click", manualGo);
    var manualInput = el.querySelector("#gq-manual-key");
    if (manualInput) manualInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); manualGo(); }
    });
    var primaryBtn = el.querySelector("#gq-open-studio, #gq-use-detected, #gq-paste-clip, #gq-retry");
    if (wiz.manualOpen && el.querySelector("#gq-manual-key")) {
      primaryBtn = el.querySelector("#gq-manual-key");
      wiz.manualOpen = false;
    }
    if (primaryBtn) { try { primaryBtn.focus(); } catch (err) { /* ignore */ } }
  }

  window.BroccoliGeminiWizard = { open: open, close: close, KEY_URL: GEMINI_KEY_URL };
})();
