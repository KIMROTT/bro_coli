/* v0.6.0 파트 B — 채팅·알림 마이크로 인터랙션 공통 헬퍼
 * 1) swapText / swapButtonText: 버튼·상태 라벨을 위아래 슬라이드·페이드(총 200ms)로 교체
 * 2) collapse: 목록 항목을 높이·투명도 250ms 로 접어 제거(아래 목록이 자연스럽게 올라온다)
 * 3) dissolveClear: 입력칸 비우기 — blur+opacity 150ms 로 흐려진 뒤 value 초기화
 * 4) toast: 같은 자리에 겹쳐 쌓이고 마우스 오버 시 펼쳐지는 토스트 스택(최대 3개 · 2600ms 자동 사라짐)
 * 원칙: 모든 전환 300ms 이하, 기본 easing cubic-bezier(0.2, 0.8, 0.2, 1),
 *       prefers-reduced-motion: reduce 에서는 즉시/정적 처리(신규 행 즉시 제거 포함).
 * 공개: window.BroccoliMotion = { toast, swapText, swapButtonText, collapse, dissolveClear,
 *       reducedMotion, EASE, SWAP_MS, COLLAPSE_MS, DISSOLVE_MS, TOAST_MS, TOAST_MAX, TOAST_LEAVE_MS }
 */
(function () {
  "use strict";

  var EASE = "cubic-bezier(0.2, 0.8, 0.2, 1)";
  var SWAP_MS = 200;
  var COLLAPSE_MS = 250;
  var DISSOLVE_MS = 150;
  var TOAST_MS = 2600;
  var TOAST_MAX = 3;
  var TOAST_LEAVE_MS = 180;

  function reducedMotion() {
    try {
      return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (err) {
      return false;
    }
  }

  /* ── 2) 텍스트 상태 스왑 (총 200ms: 나가는 100ms + 들어오는 100ms) ── */
  function settle(el, value, resolve) {
    el.classList.remove("text-swap-out", "text-swap-in");
    el.textContent = value;
    if (resolve) resolve();
  }

  function swapText(el, text, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      if (!el) { resolve(); return; }
      var next = String(text == null ? "" : text);
      var total = Math.max(0, Number(opts.ms) || SWAP_MS);
      if (reducedMotion() || !el.classList || total === 0) {
        el.textContent = next;
        resolve();
        return;
      }
      /* 진행 중이던 스왑이 있으면 취소하고 즉시 정리 */
      if (el.__swapOutTimer) { clearTimeout(el.__swapOutTimer); el.__swapOutTimer = null; }
      if (el.__swapInTimer) { clearTimeout(el.__swapInTimer); el.__swapInTimer = null; }
      if (el.__swapResolve) { var prev = el.__swapResolve; el.__swapResolve = null; el.classList.remove("text-swap-out", "text-swap-in"); prev(); }
      if (el.textContent === next) { resolve(); return; }

      el.__swapResolve = resolve;
      var half = Math.round(total / 2);
      el.classList.remove("text-swap-in");
      el.classList.add("text-swap-out");
      el.__swapOutTimer = setTimeout(function () {
        el.__swapOutTimer = null;
        el.textContent = next;
        el.classList.remove("text-swap-out");
        try { void el.offsetWidth; } catch (err) { /* ignore */ }
        el.classList.add("text-swap-in");
        el.__swapInTimer = setTimeout(function () {
          el.__swapInTimer = null;
          el.classList.remove("text-swap-in");
          var done = el.__swapResolve;
          el.__swapResolve = null;
          if (done) done();
        }, Math.max(0, total - half));
      }, half);
    });
  }

  /* 버튼 안에 라벨 span 을 두어 hold-fill 같은 자식 요소를 지우지 않고 텍스트만 교체한다 */
  function labelSpan(btn) {
    if (!btn) return null;
    for (var i = 0; i < btn.children.length; i += 1) {
      if (btn.children[i].classList && btn.children[i].classList.contains("motion-label")) return btn.children[i];
    }
    var span = document.createElement("span");
    span.className = "motion-label";
    var kids = Array.prototype.slice.call(btn.childNodes);
    for (var j = 0; j < kids.length; j += 1) {
      var node = kids[j];
      if (node.nodeType === 1 && node.classList && node.classList.contains("hold-fill")) continue;
      span.appendChild(node);
    }
    btn.appendChild(span);
    return span;
  }

  function swapButtonText(btn, text, opts) {
    if (!btn) return Promise.resolve();
    if (reducedMotion()) {
      /* 모션 축소: 기존 자식(hold-fill 포함) 유지한 채 라벨만 즉시 교체 */
      var label = labelSpan(btn);
      if (label) label.textContent = String(text == null ? "" : text);
      return Promise.resolve();
    }
    return swapText(labelSpan(btn), text, opts);
  }

  function swapTextOrButton(el, text, opts) {
    if (!el) return Promise.resolve();
    if (el.tagName === "BUTTON") return swapButtonText(el, text, opts);
    return swapText(el, text, opts);
  }

  /* ── 4) 삭제 접힘 (높이·투명도 250ms) ───────────────────────────── */
  function collapse(el, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      if (!el || !el.parentNode) { resolve(); return; }
      var ms = Math.max(0, Number(opts.ms) || COLLAPSE_MS);
      var remove = opts.remove !== false;
      var done = function () {
        if (el.__collapseTimer) { clearTimeout(el.__collapseTimer); el.__collapseTimer = null; }
        el.classList.remove("is-collapsing");
        if (remove && el.parentNode) el.parentNode.removeChild(el);
        resolve();
      };
      /* 모션 축소: 즉시 제거 */
      if (reducedMotion() || ms === 0) { done(); return; }
      var style = el.style;
      var rect = el.getBoundingClientRect ? el.getBoundingClientRect() : { height: 0 };
      style.height = Math.max(0, rect.height) + "px";
      style.overflow = "hidden";
      style.transition = "height " + ms + "ms " + EASE + ", opacity " + ms + "ms " + EASE +
        ", margin-top " + ms + "ms " + EASE + ", margin-bottom " + ms + "ms " + EASE +
        ", padding-top " + ms + "ms " + EASE + ", padding-bottom " + ms + "ms " + EASE;
      try { void el.offsetHeight; } catch (err) { /* ignore */ }
      el.classList.add("is-collapsing");
      var go = function () {
        style.height = "0px";
        style.opacity = "0";
        style.marginTop = "0px";
        style.marginBottom = "0px";
        style.paddingTop = "0px";
        style.paddingBottom = "0px";
        el.__collapseTimer = setTimeout(done, ms + 20);
      };
      if (window.requestAnimationFrame) window.requestAnimationFrame(go);
      else go();
    });
  }

  /* ── 5) 입력 비우기 디졸브 (150ms blur+opacity → value 초기화) ────── */
  function dissolveClear(input, onClear, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      if (!input) {
        if (typeof onClear === "function") onClear();
        resolve();
        return;
      }
      var ms = Math.max(0, Number(opts.ms) || DISSOLVE_MS);
      var hadFocus = false;
      try { hadFocus = document.activeElement === input; } catch (err) { hadFocus = false; }
      var apply = function () {
        input.classList.remove("input-dissolving");
        try { input.style.filter = ""; input.style.opacity = ""; } catch (err) { /* ignore */ }
        if (typeof onClear === "function") {
          try { onClear(); } catch (err) { setTimeout(function () { throw err; }, 0); }
        }
        if (hadFocus) { try { input.focus(); } catch (err) { /* ignore */ } }
        resolve();
      };
      if (reducedMotion() || !input.classList || ms === 0) { apply(); return; }
      input.classList.remove("input-dissolving");
      try { void input.offsetWidth; } catch (err) { /* ignore */ }
      input.classList.add("input-dissolving");
      setTimeout(apply, ms);
    });
  }

  /* ── 3) 토스트 스택 ─────────────────────────────────────────────── */
  function toast(text, opts) {
    opts = opts || {};
    var stack = document.getElementById("toast");
    if (!stack) return null;
    var msg = String(text == null ? "" : text);
    var duration = Math.max(0, Number(opts.duration) || TOAST_MS);

    var item = document.createElement("div");
    item.className = "toast-item";
    item.textContent = msg;
    item.title = msg;

    var state = { remaining: duration, started: Date.now(), timer: null, paused: false };
    var dismiss = function () {
      if (!item.parentNode) return;
      if (state.timer) { clearTimeout(state.timer); state.timer = null; }
      if (reducedMotion()) {
        if (item.parentNode) item.parentNode.removeChild(item);
        return;
      }
      item.classList.add("leaving");
      setTimeout(function () { if (item.parentNode) item.parentNode.removeChild(item); }, TOAST_LEAVE_MS);
    };
    var schedule = function () {
      state.started = Date.now();
      state.timer = setTimeout(dismiss, Math.max(0, state.remaining));
    };
    var pause = function () {
      if (state.paused) return;
      state.paused = true;
      if (state.timer) { clearTimeout(state.timer); state.timer = null; }
      state.remaining -= (Date.now() - state.started);
      if (state.remaining < 0) state.remaining = 0;
    };
    var resume = function () {
      if (!state.paused) return;
      state.paused = false;
      schedule();
    };
    item.addEventListener("mouseenter", pause);
    item.addEventListener("mouseleave", resume);
    item.addEventListener("focusin", pause);
    item.addEventListener("focusout", resume);

    stack.appendChild(item);
    /* 최대 개수 유지 — 가장 오래된 항목부터 제거 */
    var items = stack.querySelectorAll(".toast-item");
    for (var i = 0; i < items.length - TOAST_MAX; i += 1) {
      if (items[i].parentNode) items[i].parentNode.removeChild(items[i]);
    }
    try { void item.offsetWidth; } catch (err) { /* ignore */ }
    item.classList.add("show");
    schedule();
    return item;
  }

  window.BroccoliMotion = {
    toast: toast,
    swapText: swapTextOrButton,
    swapPlainText: swapText,
    swapButtonText: swapButtonText,
    collapse: collapse,
    dissolveClear: dissolveClear,
    reducedMotion: reducedMotion,
    EASE: EASE,
    SWAP_MS: SWAP_MS,
    COLLAPSE_MS: COLLAPSE_MS,
    DISSOLVE_MS: DISSOLVE_MS,
    TOAST_MS: TOAST_MS,
    TOAST_MAX: TOAST_MAX,
    TOAST_LEAVE_MS: TOAST_LEAVE_MS
  };
})();
