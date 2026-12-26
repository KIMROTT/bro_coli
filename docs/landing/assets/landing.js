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

  /* ── 소개 영상(티저): 음소거 자동재생 보정 + 좁은 화면 세로 영상 ── */
  var teaser = document.getElementById("teaser-video");
  if (teaser) {
    var reducedMotion = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var teaserFrame = teaser.closest ? teaser.closest(".teaser-frame") : null;
    var playTeaser = function () {
      if (reducedMotion || !teaser.paused) return;
      try {
        var p = teaser.play();
        if (p && typeof p.catch === "function") { p.catch(function () {}); }
      } catch (e) {}
    };
    /* 좁은 화면에서는 글자가 잘 보이는 세로 영상(9:16)으로 바꿔 재생 */
    var setTeaserSource = function (vertical) {
      var src = vertical ? "assets/teaser-mobile.mp4?v=084" : "assets/teaser.mp4?v=084";
      if (teaser.getAttribute("src") === src) return;
      teaser.setAttribute("src", src);
      teaser.setAttribute("poster", vertical ? "assets/teaser-mobile-poster.jpg?v=084" : "assets/teaser-poster.jpg?v=084");
      if (teaserFrame) teaserFrame.classList.toggle("is-vertical", vertical);
      try { teaser.load(); } catch (e) {}
      playTeaser();
    };
    if (reducedMotion) {
      /* 모션 최소화 설정이면 자동재생하지 않고 포스터만 보여 줌 (사용자가 재생 버튼을 누르면 재생) */
      teaser.removeAttribute("autoplay");
      try { teaser.pause(); } catch (e) {}
    } else {
      /* 자동재생이 막힌 환경(저전력 모드·정책)에서도 준비되면 한 번 더 시도 */
      teaser.addEventListener("loadeddata", playTeaser);
      teaser.addEventListener("canplay", playTeaser);
      document.addEventListener("visibilitychange", function () {
        if (!document.hidden && teaser.dataset.userPaused !== "1") playTeaser();
      });
      teaser.addEventListener("pause", function () { teaser.dataset.userPaused = "1"; });
      teaser.addEventListener("play", function () { delete teaser.dataset.userPaused; });
    }
    var narrowScreen = window.matchMedia ? window.matchMedia("(max-width: 640px)") : null;
    if (narrowScreen) {
      setTeaserSource(narrowScreen.matches);
      if (narrowScreen.addEventListener) {
        narrowScreen.addEventListener("change", function (ev) { setTeaserSource(ev.matches); });
      }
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
      toast("자동 복사가 안 돼요. 표시된 주소를 길게 눌러 복사해 주세요.");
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

  /* ── 전/후 비교 슬라이더: 마우스·터치·키보드(←→, Shift+←→, Home, End) ── */
  document.querySelectorAll("[data-ba]").forEach(function (box) {
    var frame = box.querySelector(".ba-frame");
    var handle = box.querySelector(".ba-handle");
    if (!frame || !handle) return;
    var beforeTag = box.querySelector(".ba-tag-before");
    var afterTag = box.querySelector(".ba-tag-after");
    var beforeLabel = (beforeTag && beforeTag.textContent) || "전";
    var afterLabel = (afterTag && afterTag.textContent) || "후";
    var pos = 50, dragging = false;
    function set(p) {
      pos = Math.max(0, Math.min(100, p));
      frame.style.setProperty("--pos", pos + "%");
      handle.setAttribute("aria-valuenow", String(Math.round(pos)));
      handle.setAttribute("aria-valuetext", beforeLabel + " 화면 " + Math.round(pos) + "%, " + afterLabel + " 화면 " + Math.round(100 - pos) + "%");
    }
    function fromX(clientX) {
      var r = frame.getBoundingClientRect();
      return ((clientX - r.left) / r.width) * 100;
    }
    frame.addEventListener("pointerdown", function (ev) {
      dragging = true;
      try { frame.setPointerCapture(ev.pointerId); } catch (e) {}
      set(fromX(ev.clientX));
    });
    frame.addEventListener("pointermove", function (ev) { if (dragging) set(fromX(ev.clientX)); });
    function end() { dragging = false; }
    frame.addEventListener("pointerup", end);
    frame.addEventListener("pointercancel", end);
    handle.addEventListener("keydown", function (ev) {
      var step = ev.shiftKey ? 10 : 2;
      if (ev.key === "ArrowLeft") { set(pos - step); ev.preventDefault(); }
      else if (ev.key === "ArrowRight") { set(pos + step); ev.preventDefault(); }
      else if (ev.key === "Home") { set(0); ev.preventDefault(); }
      else if (ev.key === "End") { set(100); ev.preventDefault(); }
    });
    set(50);
  });

  /* ── 숫자 지표 Count Up (화면에 보일 때 0→목표치, 살짝 탄성) ── */
  (function () {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var nums = Array.prototype.slice.call(document.querySelectorAll(".stat strong[data-count]"));
    if (!nums.length || reduce) return;
    function fmt(el, n) { return String(n) + (el.getAttribute("data-suffix") || ""); }
    function run(el) {
      var target = parseInt(el.getAttribute("data-count"), 10) || 0;
      var dur = 850, t0 = performance.now();
      el.classList.add("is-counting");
      function tick(now) {
        var t = Math.min(1, (now - t0) / dur);
        var eased = 1 - Math.pow(1 - t, 3);
        el.textContent = fmt(el, Math.round(target * eased));
        if (t < 1) requestAnimationFrame(tick);
        else { el.textContent = fmt(el, target); }
      }
      el.textContent = fmt(el, 0);
      requestAnimationFrame(tick);
    }
    if (!("IntersectionObserver" in window)) { nums.forEach(run); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) { io.unobserve(entry.target); run(entry.target); }
      });
    }, { threshold: 0.35 });
    nums.forEach(function (el) { io.observe(el); });
  })();

  /* ── [다운로드] 자석 호버: 커서 방향으로 ±4px ── */
  (function () {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var fine = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    if (reduce || !fine) return;
    Array.prototype.forEach.call(document.querySelectorAll("[data-magnet]"), function (el) {
      el.addEventListener("pointermove", function (ev) {
        if (ev.pointerType === "touch") return;
        var r = el.getBoundingClientRect();
        var nx = (ev.clientX - (r.left + r.width / 2)) / Math.max(1, r.width / 2);
        var ny = (ev.clientY - (r.top + r.height / 2)) / Math.max(1, r.height / 2);
        el.style.setProperty("--mx", Math.max(-4, Math.min(4, nx * 4)).toFixed(2) + "px");
        el.style.setProperty("--my", Math.max(-4, Math.min(4, ny * 4)).toFixed(2) + "px");
      });
      el.addEventListener("pointerleave", function () {
        el.style.setProperty("--mx", "0px");
        el.style.setProperty("--my", "0px");
      });
    });
  })();

  /* ── 푸터 연도 ────────────────────────────────────────── */
  var yearEl = document.getElementById("year");
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());
})();
