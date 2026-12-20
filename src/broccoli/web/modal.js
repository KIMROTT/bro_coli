/* 브로콜리 자체 커스텀 모달 — 네이티브 확인·입력·알림 대화상자 대체 (WebView2 기본 대화상자의 127.0.0.1 출처 표시 제거) */
(function () {
  "use strict";

  var active = null;

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function openModal(opts) {
    return new Promise(function (resolve) {
      if (active) {
        try { active.close(null); } catch (e) { /* ignore */ }
      }
      var kind = opts.kind || "confirm";
      var title = opts.title || (kind === "prompt" ? "입력" : kind === "alert" ? "알림" : "확인");
      var message = String(opts.message == null ? "" : opts.message);
      var confirmText = opts.confirmText || "확인";
      var cancelText = opts.cancelText || "취소";
      var danger = !!opts.danger;
      var defaultValue = opts.defaultValue == null ? "" : String(opts.defaultValue);
      var maxLength = Number(opts.maxLength || 200);
      var placeholder = opts.placeholder || "";

      var overlay = document.createElement("div");
      overlay.className = "bc-modal-overlay";
      overlay.setAttribute("role", "dialog");
      overlay.setAttribute("aria-modal", "true");
      overlay.innerHTML =
        '<div class="bc-modal-card" role="document">' +
        '  <h2 class="bc-modal-title">' + esc(title) + '</h2>' +
        '  <div class="bc-modal-msg">' + esc(message).replace(/\n/g, "<br>") + '</div>' +
        (kind === "prompt"
          ? '  <label class="bc-modal-label" for="bc-modal-input">' + esc(opts.label || "내용") + '</label>' +
            '  <input class="input bc-modal-input" id="bc-modal-input" type="text" maxlength="' + maxLength + '" placeholder="' + esc(placeholder) + '" />' +
            '  <div class="bc-modal-count" id="bc-modal-count"></div>'
          : '') +
        '  <div class="bc-modal-actions">' +
        (kind === "alert" ? '' : '    <button type="button" class="btn" data-modal-cancel>' + esc(cancelText) + '</button>') +
        '    <button type="button" class="btn ' + (danger ? "danger" : "primary") + '" data-modal-ok>' + esc(confirmText) + '</button>' +
        '  </div>' +
        '</div>';
      document.body.appendChild(overlay);

      var previousFocus = document.activeElement;
      var input = overlay.querySelector("#bc-modal-input");
      var countEl = overlay.querySelector("#bc-modal-count");
      var okBtn = overlay.querySelector("[data-modal-ok]");
      var cancelBtn = overlay.querySelector("[data-modal-cancel]");
      var settled = false;

      function finish(value) {
        if (settled) return;
        settled = true;
        active = null;
        document.removeEventListener("keydown", onKey, true);
        try { overlay.remove(); } catch (e) { /* ignore */ }
        try { if (previousFocus && previousFocus.focus) previousFocus.focus(); } catch (e) { /* ignore */ }
        resolve(value);
      }

      function submit() {
        if (kind === "prompt") {
          var val = input ? input.value.trim() : "";
          finish(val);
        } else if (kind === "alert") {
          finish(true);
        } else {
          finish(true);
        }
      }

      function onKey(ev) {
        if (ev.key === "Escape") {
          ev.preventDefault(); ev.stopPropagation();
          finish(kind === "prompt" ? null : (kind === "alert" ? true : false));
        } else if (ev.key === "Enter" && !ev.shiftKey) {
          var tag = (ev.target && ev.target.tagName || "").toLowerCase();
          if (tag === "textarea" || (tag === "button" && ev.target !== okBtn && ev.target !== cancelBtn)) return;
          ev.preventDefault();
          submit();
        } else if (ev.key === "Tab") {
          var focusables = [input, cancelBtn, okBtn].filter(function (el) { return el && el.offsetParent !== null; });
          if (!focusables.length) return;
          var idx = focusables.indexOf(document.activeElement);
          ev.preventDefault();
          var next = ev.shiftKey ? (idx <= 0 ? focusables.length - 1 : idx - 1) : (idx < 0 || idx === focusables.length - 1 ? 0 : idx + 1);
          focusables[next].focus();
        }
      }

      function closeOutside(ev) {
        if (ev.target === overlay) finish(kind === "prompt" ? null : (kind === "alert" ? true : false));
      }

      active = { close: finish };
      overlay.addEventListener("mousedown", closeOutside);
      if (cancelBtn) cancelBtn.addEventListener("click", function () { finish(kind === "prompt" ? null : false); });
      okBtn.addEventListener("click", submit);
      document.addEventListener("keydown", onKey, true);

      if (input) {
        input.value = defaultValue;
        input.setAttribute("maxlength", String(maxLength));
        function updateCount() {
          if (countEl) countEl.textContent = input.value.length + " / " + maxLength;
        }
        input.addEventListener("input", updateCount);
        updateCount();
        setTimeout(function () { try { input.focus(); input.select(); } catch (e) { /* ignore */ } }, 0);
      } else {
        setTimeout(function () { try { okBtn.focus(); } catch (e) { /* ignore */ } }, 0);
      }
    });
  }

  window.BroccoliModal = {
    confirm: function (message, opts) {
      opts = opts || {};
      return openModal({
        kind: "confirm", message: message, title: opts.title || "확인",
        confirmText: opts.confirmText || "확인", cancelText: opts.cancelText || "취소",
        danger: opts.danger !== undefined ? opts.danger : true
      });
    },
    prompt: function (message, defaultValue, opts) {
      opts = opts || {};
      return openModal({
        kind: "prompt", message: message, title: opts.title || "입력",
        label: opts.label || "내용", defaultValue: defaultValue == null ? "" : defaultValue,
        maxLength: opts.maxLength || 200, placeholder: opts.placeholder || "",
        confirmText: opts.confirmText || "확인", cancelText: opts.cancelText || "취소", danger: false
      });
    },
    alert: function (message, opts) {
      opts = opts || {};
      return openModal({
        kind: "alert", message: message, title: opts.title || "알림",
        confirmText: opts.confirmText || "확인", danger: false
      });
    }
  };
})();
