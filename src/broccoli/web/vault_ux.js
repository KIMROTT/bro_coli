/* v0.6.1 — API 키 금고 UX 공통 컴포넌트 (온보딩 · Gemini 마법사 · 설정 공유)
 * 1) 스크램블 잠금: 저장/연결 성공 시 입력값 평문을 즉시 비우고, 마스킹 span 위에서
 *    1.0초 동안 천천히 무작위 문자로 흔들다가 •••••••• 로 잠근다. (input.value 에 평문 잔상 없음)
 * 2) 체크마크 드로우: 잠금 직후 SVG 원+체크가 stroke-dasharray/offset 으로 그려지고
 *    "내 PC 금고에 안전하게 암호화됐어요" 문구를 2.0초 동안 보여 준 뒤 다음 단계로 넘어간다.
 * 3) 오류 흔들림: 키 검증 실패 시 입력창을 좌우 ±6px, 250ms 흔든다.
 * 4) Hold to Delete: 위험 버튼은 2.0초 길게 눌러 게이지가 가득 차야 실행(떼면 취소).
 *    짧게 눌렀다 떼면 "2초 동안 길게 눌러 주세요" 안내를 띄운다.
 *    마우스·터치(Pointer Events)와 키보드(Space/Enter 누르고 있기) 모두 지원.
 * 5) 모델 라벨: models/ 접두사 제거 + 모든 모델에 배지(빠름 · 추천 / 고성능 / 유료 키 전용 / (표준))
 * 공개: window.BroccoliVault = { scrambleLock, shake, holdButton, modelTag, modelTagClass,
 *        modelTagHtml, stripModelsPrefix, isPaidOnlyModel, HOLD_MS, SCRAMBLE_MS, LOCK_MSG }
 */
(function () {
  "use strict";

  var SCRAMBLE_MS = 1000;         /* v0.6.1: 1.0초 무작위 문자 스크램블 */
  var SCRAMBLE_TICK_MS = 50;
  var LOCK_HOLD_MS = 2000;        /* v0.6.1: 잠긴 뒤 체크 드로우·안내 문구 유지 시간 */
  var HOLD_MS = 2000;             /* v0.6.1: 2.0초 길게 누르기 */
  var SHAKE_MS = 250;
  var SWAP_MS = 200;              /* v0.6.0 파트 B: 버튼 상태 텍스트 스왑(위아래 슬라이드·페이드) */
  var LOCK_TEXT = "••••••••";
  var LOCK_MSG = "내 PC 금고에 안전하게 암호화됐어요";
  var HOLD_HINT = "2초 동안 길게 눌러 주세요";
  var SCRAMBLE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789#$%&@?";

  var RECOMMENDED = "빠름 · 추천";
  var HIGH = "고성능";
  var PAID = "유료 키 전용";
  var STANDARD = "(표준)";

  /* 방어적 유료 전용 목록(백엔드도 채팅/유료 모델을 거르지만 UI 라벨은 한 번 더 확인) */
  var PAID_ONLY_MODELS = [
    "gemini-4-carbon", "gemini-4-neon", "gemini-4-pro", "gemini-4-ultra",
    "gemini-3.1-pro", "gemini-3.1-pro-preview", "gemini-3.8-pro", "gemini-3.5-pro",
    "gemini-pro-latest"
  ];

  /* 체크마크 드로우용 SVG (원 + 체크) — stroke-dasharray/offset 은 style.css */
  var CHECK_SVG =
    '<svg class="vault-check" viewBox="0 0 48 48" aria-hidden="true" focusable="false">' +
    '<circle class="vault-check-ring" cx="24" cy="24" r="20"></circle>' +
    '<path class="vault-check-mark" d="M15 24.5l6 6 12-13"></path>' +
    "</svg>";

  function randChars(n) {
    var out = "";
    var len = Math.max(1, Number(n) || 8);
    for (var i = 0; i < len; i += 1) {
      out += SCRAMBLE_CHARS.charAt(Math.floor(Math.random() * SCRAMBLE_CHARS.length));
    }
    return out;
  }

  function stripModelsPrefix(id) {
    var text = String(id == null ? "" : id).trim();
    if (text.indexOf("models/") === 0) return text.slice("models/".length);
    return text;
  }

  function isPaidOnlyModel(id) {
    var m = stripModelsPrefix(id).toLowerCase();
    if (!m) return false;
    if (PAID_ONLY_MODELS.indexOf(m) >= 0) return true;
    if (m.indexOf("gemini-") !== 0) return false;
    var rest = m.slice("gemini-".length);
    var tokens = rest.split(/[-_./:\s]+/).filter(Boolean);
    if (tokens.indexOf("carbon") >= 0 || tokens.indexOf("neon") >= 0 || tokens.indexOf("ultra") >= 0) return true;
    if (tokens.indexOf("pro") >= 0) {
      if (tokens.indexOf("latest") >= 0) return true;
      var ver = rest.match(/^(\d+)(?:\.(\d+))?/);
      if (ver && (Number(ver[1]) > 3 || (Number(ver[1]) === 3 && Number(ver[2] || 0) >= 1))) return true;
      if (!ver) return true;
    }
    return false;
  }

  /* 중립 라벨 태그 — 특정 버전 이름을 박지 않고 규칙으로 매핑한다.
     v0.6.1: 모든 채팅 모델에 배지가 붙도록 기본값은 (표준) */
  function modelTag(id) {
    var m = stripModelsPrefix(id).toLowerCase();
    if (!m) return "";
    if (m === "gemini-3.5-flash-lite") return RECOMMENDED;
    if (m === "gemini-3.8-flash") return HIGH;
    if (isPaidOnlyModel(m)) return PAID;
    if (m.indexOf("gemini-") === 0 && m.indexOf("flash-lite") >= 0) return RECOMMENDED;
    if (m.indexOf("gemini-") === 0 && m.indexOf("flash") >= 0) return HIGH;
    if (m.indexOf("gemini-4-hydrogen") === 0 || m.indexOf("gemini-4-helium") === 0) return STANDARD;
    /* 신형 계열(예: gemini-4-hydrogen·helium) 포함, 별도 지정 없는 모델은 기본 배지 */
    return STANDARD;
  }

  function modelTagClass(id) {
    var label = modelTag(id);
    if (label === RECOMMENDED) return "recommended";
    if (label === HIGH) return "high";
    if (label === PAID) return "paid";
    if (label === STANDARD) return "standard";
    return "";
  }

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function modelTagHtml(id) {
    var label = modelTag(id);
    if (!label) return "";
    return '<span class="model-tag ' + modelTagClass(id) + '">' + esc(label) + "</span>";
  }

  /* ── v0.6.0 파트 B: 키 저장/연결 버튼 상태 텍스트 스왑 (저장 → 확인 중 → 완료)
     motion.js 의 공통 스왑 헬퍼 사용(없으면 즉시 교체). 반환: 교체 완료 Promise(총 200ms). ── */
  function setButtonState(btn, label, opts) {
    if (!btn) return Promise.resolve();
    var M = window.BroccoliMotion;
    if (M && M.swapButtonText) return M.swapButtonText(btn, label, opts);
    if (M && M.swapText) return M.swapText(btn, label, opts);
    btn.textContent = String(label == null ? "" : label);
    return Promise.resolve();
  }
  function swapText(el, label, opts) { return setButtonState(el, label, opts); }

  /* ── 1·2. 스크램블 잠금 + 체크마크 드로우 ───────────────────────── */
  function scrambleLock(input, opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      if (!input) { resolve(null); return; }
      var len = Math.max(8, Math.min(18, Number(opts.length) || String(input.value || "").length || 8));
      /* 평문 즉시 제거 — 아래부터 어떤 코드도 원문을 읽지 않는다 */
      try { input.value = ""; } catch (err) { /* ignore */ }
      try { input.setAttribute("type", "password"); } catch (err) { /* ignore */ }
      input.setAttribute("autocomplete", "off");
      input.setAttribute("spellcheck", "false");
      input.removeAttribute("data-plaintext");
      var host = opts.host || input.parentNode;
      if (!host) { resolve(null); return; }
      input.hidden = true;
      input.setAttribute("aria-hidden", "true");

      var mask = document.createElement("span");
      mask.className = "vault-mask";
      mask.setAttribute("data-vault-locked", "1");
      var chars = document.createElement("span");
      chars.className = "vault-mask-chars mono";
      chars.setAttribute("aria-hidden", "true");
      chars.textContent = randChars(len);
      mask.appendChild(chars);
      if (input.nextSibling) host.insertBefore(mask, input.nextSibling);
      else host.appendChild(mask);

      var started = Date.now();
      var timer = setInterval(function () {
        if (Date.now() - started >= SCRAMBLE_MS) {
          clearInterval(timer);
          lock();
          return;
        }
        chars.textContent = randChars(len);
      }, SCRAMBLE_TICK_MS);

      function lock() {
        mask.classList.add("is-locked");
        chars.textContent = LOCK_TEXT;
        var check = document.createElement("span");
        check.className = "vault-check-wrap";
        check.innerHTML = CHECK_SVG;
        mask.appendChild(check);
        var msg = document.createElement("span");
        msg.className = "vault-ok-msg";
        msg.setAttribute("role", "status");
        msg.textContent = opts.message || LOCK_MSG;
        var target = opts.messageHost || host;
        if (target && target !== host) {
          if (target.textContent) target.textContent = "";
          target.appendChild(msg);
        } else {
          mask.appendChild(msg);
        }
        /* v0.6.1: 잠긴 뒤 체크 드로우 + 안내 문구를 최소 2.0초 보여 준 뒤 다음 단계/닫기 진행 */
        var wait = opts.holdMs == null ? LOCK_HOLD_MS : Number(opts.holdMs);
        setTimeout(function () { resolve(mask); }, Math.max(0, wait));
      }
    });
  }

  /* ── 3. 오류 흔들림 (±6px, 250ms) ─────────────────────────────── */
  function shake(input) {
    if (!input || !input.classList) return;
    input.classList.remove("vault-shake");
    /* 강제 리플로우로 연속 실패에서도 다시 흔들리게 */
    try { void input.offsetWidth; } catch (err) { /* ignore */ }
    input.classList.add("vault-shake");
    setTimeout(function () { input.classList.remove("vault-shake"); }, SHAKE_MS);
  }

  /* ── 4. Hold to Delete (2.0초 게이지 · 짧게 떼면 안내) ───────────── */
  function holdButton(btn, opts) {
    if (!btn) return;
    opts = opts || {};
    var ms = Number(opts.ms) || HOLD_MS;
    var secs = Math.max(1, Math.round(ms / 1000));
    var holdText = secs + "초 길게 누르면 실행돼요 (떼면 취소)";
    var holding = false;
    var timer = null;
    var startedAt = 0;
    var lastReleaseAt = 0;

    btn.classList.add("hold-btn");
    btn.setAttribute("data-hold-ms", String(ms));
    btn.setAttribute("data-hold", "1");
    if (opts.ariaLabel) btn.setAttribute("aria-label", opts.ariaLabel);
    btn.title = opts.hint || holdText;

    var fill = document.createElement("span");
    fill.className = "hold-fill";
    fill.setAttribute("aria-hidden", "true");
    btn.insertBefore(fill, btn.firstChild);

    function showHint() {
      if (typeof opts.onClickHint === "function") {
        try { opts.onClickHint(); } catch (err) { /* ignore */ }
        return;
      }
      var toast = window.Broccoli && window.Broccoli.toast;
      if (typeof toast === "function") toast(opts.hintText || (secs === 2 ? HOLD_HINT : (secs + "초 동안 길게 눌러 주세요")));
    }

    function reset() {
      holding = false;
      if (timer) { clearTimeout(timer); timer = null; }
      btn.classList.remove("holding");
      btn.removeAttribute("aria-pressed");
      fill.style.transition = "none";
      fill.style.width = "0%";
    }

    function start() {
      if (holding || btn.disabled) return;
      holding = true;
      startedAt = Date.now();
      btn.classList.add("holding");
      btn.setAttribute("aria-pressed", "true");
      fill.style.transition = "none";
      fill.style.width = "0%";
      try { void fill.offsetWidth; } catch (err) { /* ignore */ }
      fill.style.transition = "width " + ms + "ms linear";
      fill.style.width = "100%";
      timer = setTimeout(function () {
        if (!holding) return;
        reset();
        if (typeof opts.onConfirm === "function") {
          try { opts.onConfirm(); } catch (err) { setTimeout(function () { throw err; }, 0); }
        }
      }, ms);
    }

    function cancel(reason) {
      if (!holding) return;
      var elapsed = Date.now() - startedAt;
      reset();
      if (reason === "release") {
        lastReleaseAt = Date.now();
        if (elapsed < ms) showHint();
      }
    }

    /* 포인터(마우스·터치·펜) */
    btn.addEventListener("pointerdown", function (e) {
      if (e.button != null && e.button !== 0) return;
      start();
    });
    btn.addEventListener("pointerup", function () { cancel("release"); });
    btn.addEventListener("pointerleave", function () { cancel("other"); });
    btn.addEventListener("pointercancel", function () { cancel("other"); });
    /* 터치 길게 누르기에서 브라우저 기본 메뉴/스크롤 방지 */
    btn.addEventListener("contextmenu", function (e) { if (holding) e.preventDefault(); });

    /* 키보드 접근성: Space/Enter 를 2초 누르고 있으면 실행, 떼면 취소 */
    btn.addEventListener("keydown", function (e) {
      if (e.key !== " " && e.key !== "Enter") return;
      e.preventDefault();
      if (e.repeat) return;
      start();
    });
    btn.addEventListener("keyup", function (e) {
      if (e.key !== " " && e.key !== "Enter") return;
      e.preventDefault();
      cancel("release");
    });
    btn.addEventListener("blur", function () { cancel("other"); });

    /* 일반 클릭은 위험 동작을 실행하지 않는다(다른 클릭 핸들러도 차단) */
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (!holding && Date.now() - lastReleaseAt > 80) showHint();
    }, true);
  }

  window.BroccoliVault = {
    scrambleLock: scrambleLock,
    shake: shake,
    holdButton: holdButton,
    setButtonState: setButtonState,
    swapText: swapText,
    modelTag: modelTag,
    modelTagClass: modelTagClass,
    modelTagHtml: modelTagHtml,
    stripModelsPrefix: stripModelsPrefix,
    isPaidOnlyModel: isPaidOnlyModel,
    HOLD_MS: HOLD_MS,
    SCRAMBLE_MS: SCRAMBLE_MS,
    LOCK_HOLD_MS: LOCK_HOLD_MS,
    SHAKE_MS: SHAKE_MS,
    SWAP_MS: SWAP_MS,
    LOCK_MSG: LOCK_MSG,
    HOLD_HINT: HOLD_HINT,
    PAID_ONLY_MODELS: PAID_ONLY_MODELS
  };
})();
