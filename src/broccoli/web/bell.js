/* M4-2 D10·D11: 완료 알림음 — Web Audio 합성 2음 차임(외부 파일 없음). */
(function () {
  "use strict";
  var ctx = null;

  function settings() {
    return (window.Broccoli && window.Broccoli.state && window.Broccoli.state.settings &&
      window.Broccoli.state.settings.settings) || {};
  }
  function ensureCtx() {
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    try {
      if (!ctx) ctx = new AC();
      if (ctx.state === "suspended" && typeof ctx.resume === "function") {
        var p = ctx.resume();
        if (p && typeof p.catch === "function") p.catch(function () { /* ignore */ });
      }
      return ctx;
    } catch (err) {
      return null;
    }
  }
  function tone(freq, start, dur, gainValue) {
    var c = ensureCtx();
    if (!c) return;
    var t0 = (Number(c.currentTime) || 0) + start;
    var osc = c.createOscillator();
    var g = c.createGain();
    osc.type = "sine";
    osc.frequency.value = freq;
    if (g.gain && g.gain.setValueAtTime) {
      g.gain.setValueAtTime(0.0001, t0);
      if (g.gain.exponentialRampToValueAtTime) g.gain.exponentialRampToValueAtTime(gainValue, t0 + 0.02);
      if (g.gain.exponentialRampToValueAtTime) g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    } else {
      g.gain.value = gainValue;
    }
    osc.connect(g);
    g.connect(c.destination);
    osc.start(t0);
    osc.stop(t0 + dur + 0.03);
  }
  function playVolume(volume) {
    var vol = Math.max(0, Math.min(100, Number(volume)));
    if (!(vol > 0)) return;
    if (Number(settings()["display.bell_volume"]) === 0 && arguments.length === 1) {
      /* 미리 듣기에서도 0이면 무음 */
      return;
    }
    var master = 0.25 * (vol / 100);
    tone(880, 0, 0.16, master);
    tone(1318.5, 0.13, 0.20, master);
  }
  function playComplete() {
    var s = settings();
    if (s["display.bell_on_complete"] !== true) return;
    var raw = s["display.bell_volume"];
    var vol = (raw === undefined || raw === null) ? 60 : Number(raw);
    if (!(vol > 0)) return;
    var master = 0.25 * (Math.max(0, Math.min(100, vol)) / 100);
    tone(880, 0, 0.16, master);
    tone(1318.5, 0.13, 0.20, master);
  }
  function preview(volume) {
    var vol = Number(volume);
    if (!(vol > 0)) return;
    var master = 0.25 * (Math.max(0, Math.min(100, vol)) / 100);
    tone(880, 0, 0.16, master);
    tone(1318.5, 0.13, 0.20, master);
  }
  function unlock() { ensureCtx(); }
  document.addEventListener("pointerdown", unlock, { once: true, capture: true });
  document.addEventListener("keydown", unlock, { once: true, capture: true });
  /* v0.8.2: 우측 상단 종 아이콘 배지 — 업데이트 확인 결과를 반영한다. */
  function setUpdateBadge(visible) {
    try {
      var dot = document.getElementById("update-bell-dot");
      if (dot) dot.hidden = !visible;
      var btn = document.getElementById("btn-update-bell");
      if (btn) btn.classList.toggle("has-update", !!visible);
    } catch (err) { /* ignore */ }
  }
  window.BroccoliBell = { unlock: unlock, playComplete: playComplete, preview: preview, setUpdateBadge: setUpdateBadge };
})();
