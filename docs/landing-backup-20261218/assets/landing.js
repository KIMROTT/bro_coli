/* 브로, 콜리 소개 페이지 — 인터랙션 (의존성 없음) */
(function () {
  "use strict";

  var docEl = document.documentElement;

  /* ── 토스트 ───────────────────────────────────────────── */
  var toastEl = document.getElementById("toast");
  var toastTimer = 0;
  function toast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.classList.remove("show"); }, 3200);
  }

  /* ── 스크린샷 라이트박스 ──────────────────────────────── */
  var dlg = document.getElementById("lightbox");
  var dlgImg = document.getElementById("lb-img");
  var dlgCap = document.getElementById("lb-cap");

  function openShot(src, caption) {
    if (!dlg || !dlgImg) { window.open(src, "_blank", "noopener"); return; }
    dlgImg.src = src;
    dlgImg.alt = caption || "브로콜리 화면";
    if (dlgCap) dlgCap.textContent = caption || "";
    if (typeof dlg.showModal === "function") {
      if (!dlg.open) dlg.showModal();
    } else {
      dlg.setAttribute("open", "");
    }
  }

  if (dlg) {
    dlg.addEventListener("click", function (ev) {
      /* 바깥(backdrop) 클릭 또는 닫기 버튼 → 닫기 */
      if (ev.target === dlg || (ev.target.closest && ev.target.closest(".lb-close"))) {
        if (typeof dlg.close === "function") dlg.close(); else dlg.removeAttribute("open");
      }
    });
    dlg.addEventListener("close", function () {
      if (dlgImg) { dlgImg.removeAttribute("src"); }
    });
  }

  /* ── 클릭 위임: 스크린샷 라이트박스 ──────────────────── */
  document.addEventListener("click", function (ev) {
    var target = ev.target;
    if (!target || !target.closest) return;

    var shot = target.closest("[data-shot]");
    if (shot) {
      ev.preventDefault();
      openShot(shot.getAttribute("data-shot"), shot.getAttribute("data-cap") || "");
    }
  });

  /* ── 소개 영상(티저): 음소거 자동재생 보정 ───────────────── */
  var teaser = document.getElementById("teaser-video");
  if (teaser) {
    var reducedMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    if (reducedMotion) {
      /* 모션 최소화 설정이면 자동재생하지 않고 포스터만 보여 줌 (사용자가 재생 버튼을 누르면 재생) */
      teaser.removeAttribute("autoplay");
      try { teaser.pause(); } catch (e) {}
    } else {
      var playTeaser = function () {
        if (!teaser.paused) return;
        try {
          var p = teaser.play();
          if (p && typeof p.catch === "function") { p.catch(function () {}); }
        } catch (e) {}
      };
      /* 자동재생이 막힌 환경(저전력 모드·정책)에서도 준비되면 한 번 더 시도 */
      teaser.addEventListener("loadeddata", playTeaser);
      teaser.addEventListener("canplay", playTeaser);
      document.addEventListener("visibilitychange", function () {
        if (!document.hidden && teaser.dataset.userPaused !== "1") playTeaser();
      });
      teaser.addEventListener("pause", function () { teaser.dataset.userPaused = "1"; });
      teaser.addEventListener("play", function () { delete teaser.dataset.userPaused; });
    }
  }

  /* ── 스크롤 등장 ──────────────────────────────────────── */
  var revealItems = Array.prototype.slice.call(document.querySelectorAll(".reveal"));
  if (!("IntersectionObserver" in window)) {
    revealItems.forEach(function (el) { el.classList.add("in"); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    revealItems.forEach(function (el) { io.observe(el); });
  }

  /* ── liquid-glass 렌더러 상태 기록(디버그·CSS 훅) ──────── */
  function markGlass() {
    var scene = document.querySelector("liquid-glass");
    if (!scene) return;
    var mode = scene.dataset && scene.dataset.renderer;
    if (!mode) {
      /* 정의 전이면 업그레이드 대기 */
      var defined = !!(window.customElements && customElements.get("liquid-glass"));
      if (!defined) return;
      mode = "css";
    }
    docEl.setAttribute("data-glass", mode);
  }
  if (window.customElements && customElements.whenDefined) {
    customElements.whenDefined("liquid-glass").then(function () {
      markGlass();
      requestAnimationFrame(markGlass);
      setTimeout(markGlass, 800);
      setTimeout(markGlass, 2000);
    }).catch(function () {});
  }
  setTimeout(markGlass, 600);
  setTimeout(markGlass, 2600);
  if (!(window.customElements && customElements.whenDefined)) {
    docEl.setAttribute("data-glass", "none");
  }

  /* ── v0.5.0 모바일(iOS/Android) 접속 안내 ─────────────────── */
  function isMobileDevice() {
    var ua = navigator.userAgent || "";
    if (/Android|iPhone|iPad|iPod|Mobile/i.test(ua)) return true;
    return navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;   /* iPadOS */
  }

  function copyPageLink() {
    var url = window.location.href;
    function done() {
      var extra = document.getElementById("mn-url");
      if (extra) extra.remove();
      toast("링크를 복사했어요. PC 브라우저에서 붙여넣어 열어 주세요.");
    }
    function legacy() {
      try {
        var ta = document.createElement("textarea");
        ta.value = url; ta.setAttribute("readonly", "");
        ta.style.position = "fixed"; ta.style.top = "-1000px"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, url.length);
        var ok = document.execCommand("copy");
        ta.remove();
        if (ok) { done(); return; }
      } catch (e) { /* 아래 수동 선택 안내로 */ }
      var box = document.getElementById("mobile-notice");
      if (box) {
        var input = document.getElementById("mn-url");
        if (!input) {
          input = document.createElement("input");
          input.id = "mn-url"; input.className = "mn-url"; input.type = "text"; input.readOnly = true;
          box.appendChild(input);
        }
        input.value = url; input.focus(); input.select();
      }
      toast("자동 복사가 안 돼요 — 표시된 주소를 길게 눌러 복사해 주세요.");
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(done).catch(legacy);
    } else {
      legacy();
    }
  }

  if (isMobileDevice()) {
    document.body.classList.add("is-mobile");
    docEl.classList.add("is-mobile");
    var mobileNotice = document.getElementById("mobile-notice");
    if (mobileNotice) mobileNotice.hidden = false;
  }

  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    if (t.closest("[data-copy-link]")) { ev.preventDefault(); copyPageLink(); return; }
    if (t.closest("[data-notice-close]")) {
      var box = document.getElementById("mobile-notice");
      if (box) box.hidden = true;
    }
  });

  /* ── 푸터 연도 ────────────────────────────────────────── */
  var yearEl = document.getElementById("year");
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());
})();
