/* 브로콜리 화면 부트스트랩 (M1 · Apple HIG 톤)
 * - URL의 ?token= 을 세션 저장소에 보관해 API 호출 헤더에 붙인다(실행마다 새 토큰).
 * - 해시 라우터(#/chat, #/chat/<id>, #/kb, #/skills[/<slug>], #/memory, #/settings)로 화면을 전환한다(§10.3).
 * - 사이드바: 대화 목록·하단 사용량 위젯(/api/usage)·메뉴.
 * - 테마: 시스템 설정을 따르고, 설정의 수동 토글(light/dark/system)이 우선한다(data-theme).
 * - 캐릭터 이미지는 사용하지 않는다(브랜드·빈 채팅·메시지는 텍스트와 레이아웃으로만 표시).
 */
(function () {
  "use strict";

  var params = new URLSearchParams(location.search);
  var tokenFromUrl = params.get("token");
  if (tokenFromUrl) {
    sessionStorage.setItem("broccoli_token", tokenFromUrl);
    /* 주소창·방문 기록에 토큰을 남기지 않는다(새로 고침은 sessionStorage 의 broccoli_token 사용). */
    params.delete("token");
    var qs = params.toString();
    try { history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + location.hash); } catch (err) { /* ignore */ }
  }

  var state = {
    token: sessionStorage.getItem("broccoli_token") || "",
    view: "chat",
    viewParam: null,
    server: null,
    usage: null,
    settings: null,
    sessions: [],
    sessionId: null,
    onboarding: null,
    theme: "system"
  };

  var VIEW_TITLES = { chat: "새 대화", kb: "내 자료", skills: "스킬", memory: "기억·성격", cron: "예약", settings: "설정" };

  /* v0.8.0: 첫 화면에는 설정 화면 스크립트를 내려받지 않는다. 설정에 들어갈 때 한 번만 불러온다. */
  var ASSET_VERSION = "20261224-v082";
  var settingsScriptPromise = null;
  function loadSettingsScript() {
    if (window.BroccoliViews && typeof window.BroccoliViews.settings === "function") return Promise.resolve();
    if (settingsScriptPromise) return settingsScriptPromise;
    settingsScriptPromise = new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = "/settings.js?v=" + ASSET_VERSION;
      s.setAttribute("data-broccoli-lazy", "settings");
      s.onload = function () { resolve(); };
      s.onerror = function () {
        settingsScriptPromise = null;
        reject(new Error("settings.js"));
      };
      document.head.appendChild(s);
    });
    return settingsScriptPromise;
  }

  /* v0.8.0: 설정 > 고급으로 옮긴 도구 DOM 은 다른 화면으로 넘어갈 때 본문(body)의 숨김 자리로 되돌린다. */
  var advancedDock = null;
  function restoreAdvancedDock() {
    if (!advancedDock || !advancedDock.isConnected) advancedDock = document.getElementById("advanced-dock") || advancedDock;
    if (!advancedDock) return;
    if (advancedDock.parentNode !== document.body) document.body.appendChild(advancedDock);
    advancedDock.hidden = true;
  }

  function ph(name) { return window.phIcon ? window.phIcon(name) : ""; }

  function apiFetch(path, options) {
    var opts = Object.assign({ headers: {} }, options || {});
    opts.headers = Object.assign({ Authorization: "Bearer " + state.token }, opts.headers || {});
    return fetch(path, opts);
  }

  /* v0.6.2: 화면에는 고정된 한국어 안내만 보여 주고, 자세한 원인은 콘솔에만 남긴다. */
  function errText(err, fallback) {
    try { if (window.console && console.error) console.error("[broccoli]", err); } catch (e) { /* ignore */ }
    return fallback || "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.";
  }

  /* JSON API 호출 — 실패하면 고정 한국어 오류로 Error 를 던진다(상세는 콘솔만). */
  function api(path, options) {
    var opts = options || {};
    var headers = { Authorization: "Bearer " + state.token };
    var body = opts.body;
    if (body !== undefined && body !== null && typeof body !== "string") body = JSON.stringify(body);
    if (body !== undefined && body !== null) headers["Content-Type"] = "application/json";
    return fetch(path, { method: opts.method || "GET", headers: headers, body: body }).then(function (res) {
      return res.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (err) { data = null; }
        if (!res.ok) {
          var serverMsg = data && data.error && data.error.message;
          if (!serverMsg) { try { if (window.console && console.error) console.error("[broccoli api]", res.status, data); } catch (e) { /* ignore */ } }
          var msg = serverMsg || "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.";
          var error = new Error(msg);
          error.status = res.status;
          error.data = data;
          throw error;
        }
        return data;
      });
    }).catch(function (err) {
      if (err && err.status) throw err;
      try { if (window.console && console.error) console.error("[broccoli api]", err); } catch (e) { /* ignore */ }
      var netErr = new Error("서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.");
      netErr.cause = err;
      throw netErr;
    });
  }

  /* 원화 표기: 1234 → "₩1,234" */
  function fmtWon(value) {
    var n = Math.round(Number(value) || 0);
    return "₩" + n.toLocaleString("ko-KR");
  }

  /* 날짜 표시: ISO → "2026-12-15 00:55" */
  function fmtDateTime(iso) {
    if (!iso) return "";
    var m = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(String(iso));
    return m ? m[1] + " " + m[2] : String(iso);
  }

  /* 사이드바 대화 목록 상대 시간 — 방금 / N분 / N시간 / N일 / 7일 이상은 M/D */
  function fmtRelativeTime(iso, nowMs) {
    if (!iso) return "";
    var t = Date.parse(iso);
    if (!isFinite(t)) return "";
    var now = typeof nowMs === "number" ? nowMs : Date.now();
    var diff = Math.max(0, now - t);
    var min = Math.floor(diff / 60000);
    if (min < 1) return "방금";
    if (min < 60) return min + "분";
    var hours = Math.floor(min / 60);
    if (hours < 24) return hours + "시간";
    var days = Math.floor(hours / 24);
    if (days < 7) return days + "일";
    var d = new Date(t);
    return (d.getMonth() + 1) + "/" + d.getDate();
  }

  /* HTML 이스케이프 */
  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  /* 아주 작은 마크다운 → HTML (제목·목록·굵게·코드·링크만) */
  function md(text) {
    var lines = String(text == null ? "" : text).replace(/\r\n/g, "\n").split("\n");
    var out = [], inList = false, inCode = false, codeBuf = [];
    function inline(s) {
      var v = esc(s);
      v = v.replace(/`([^`]+)`/g, "<code>$1</code>");
      v = v.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      v = v.replace(/(https?:\/\/[^\s<)]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>');
      return v;
    }
    function closeList() { if (inList) { out.push("</ul>"); inList = false; } }
    lines.forEach(function (line) {
      if (/^\s*```/.test(line)) {
        if (inCode) { out.push("<pre><code>" + esc(codeBuf.join("\n")) + "</code></pre>"); codeBuf = []; inCode = false; }
        else { closeList(); inCode = true; }
        return;
      }
      if (inCode) { codeBuf.push(line); return; }
      var m = /^(#{1,3})\s+(.*)$/.exec(line);
      if (m) { closeList(); var n = m[1].length; out.push("<h" + n + ">" + inline(m[2]) + "</h" + n + ">"); return; }
      m = /^\s*[-*]\s+(.*)$/.exec(line);
      if (m) { if (!inList) { out.push("<ul>"); inList = true; } out.push("<li>" + inline(m[1]) + "</li>"); return; }
      m = /^\s*\d+\.\s+(.*)$/.exec(line);
      if (m) { if (!inList) { out.push("<ul>"); inList = true; } out.push("<li>" + inline(m[1]) + "</li>"); return; }
      closeList();
      if (line.trim() === "") return;
      out.push("<p>" + inline(line) + "</p>");
    });
    closeList();
    if (inCode) out.push("<pre><code>" + esc(codeBuf.join("\n")) + "</code></pre>");
    return out.join("\n");
  }

  /* 서버 살아있는지 조용히 확인만 한다(화면에 상태줄은 두지 않는다). */
  function checkHealth() {
    return fetch("/api/health")
      .then(function (res) { return res.json(); })
      .then(function (body) {
        state.server = body;
        var verEl = document.getElementById("app-version");
        if (verEl && body && body.version) verEl.textContent = "v" + body.version;
      })
      .catch(function () { state.server = null; });
  }

  /* ── 사용량 위젯(사이드바 아래): [오늘 ₩0] [이번 달 한도 게이지] ────── */
  function fetchUsage(range) {
    return api("/api/usage?range=" + encodeURIComponent(range || "month"));
  }

  function renderUsage(u) {
    state.usage = u;
    var widget = document.getElementById("usage-widget");
    if (!widget) return;
    var costEl = document.getElementById("usage-cost");
    var fillEl = document.getElementById("usage-fill");

    var today = u.today || {};
    var month = u.month || {};
    var budget = u.budget || {};
    var cap = Number(budget.monthly_cap_krw) || 0;
    var pct = cap ? Math.min(100, Number(budget.used_pct) || 0) : 0;
    var primary = (u.model && u.model.primary) || "";

    costEl.textContent = "오늘 " + fmtWon(today.cost_krw);
    fillEl.style.width = pct + "%";
    widget.classList.toggle("warn", !!(cap && pct >= 80 && pct < 100));
    widget.classList.toggle("over", !!(cap && pct >= 100));

    var label = "사용량 상세 보기. 오늘 " + fmtWon(today.cost_krw);
    if (cap) label += ", 이번 달 한도 " + fmtWon(cap) + " 중 " + Math.round(pct) + "% 사용";
    if (primary) label += ", 지금 모델 " + primary;
    widget.setAttribute("aria-label", label);
    widget.title = (cap
      ? "이번 달 " + fmtWon(month.cost_krw) + " / 한도 " + fmtWon(cap)
      : "이번 달 " + fmtWon(month.cost_krw)) + " · 눌러서 사용량 상세 보기";
  }

  function loadUsage() {
    return fetchUsage("month").then(renderUsage).catch(function () {
      var costEl = document.getElementById("usage-cost");
      if (costEl) costEl.textContent = "오늘 ₩—";
    });
  }

  /* ── 모델 선택기(입력창): 채팅방에서 공급자+모델을 함께 바꾼다 (v0.6.0 멀티 공급자 탭) ── */
  var modelMenuOpen = false;
  var modelMenuProvider = null;
  var modelMenuCache = {};   /* providerId -> { loading, models: [{id}], error } */

  function Vault() { return window.BroccoliVault || {}; }
  function stripModels(id) {
    if (Vault().stripModelsPrefix) return Vault().stripModelsPrefix(id);
    return String(id == null ? "" : id).replace(/^models\//, "");
  }
  /* v0.6.4: 화면 표시용 모델 이름 — `회사/` 접두사를 떼고 모델 이름만 보여 준다.
     (내부 API 호출·저장 값은 원래 모델 ID 를 그대로 유지한다) */
  function displayModelName(id) {
    var text = stripModels(id);
    var slash = text.lastIndexOf("/");
    return slash >= 0 ? text.slice(slash + 1) : text;
  }
  function modelTagHtml(id) {
    return Vault().modelTagHtml ? Vault().modelTagHtml(id) : "";
  }

  function primaryInfo() {
    var s = (state.settings && state.settings.settings) || {};
    var primary = s["llm.primary_model"];
    var provider = s["llm.provider"] || "gemini";
    if (primary && typeof primary === "object" && primary.model) {
      return { provider: primary.provider || provider, model: stripModels(primary.model) };
    }
    if (typeof primary === "string" && primary.trim()) return { provider: provider, model: stripModels(primary.trim()) };
    return null;
  }

  function providerName(providerId) {
    var name = providerId;
    ((state.settings && state.settings.providers) || []).forEach(function (x) { if (x.id === providerId) name = x.name || x.id; });
    return name;
  }

  /* 실제로 활성화한 공급자만 — 키 저장(needs_key) 또는 URL 연결 완료(base_url_set).
     설정되지 않은 직접 입력·내 PC(Ollama·LM Studio)는 탭에 노출하지 않는다. */
  function providerActivated(p) {
    if (!p) return false;
    if (p.needs_key === true) return p.has_key === true;
    if (p.needs_key === false) return p.base_url_set === true;
    return false;
  }

  function providersForPicker() {
    var info = primaryInfo();
    var s = (state.settings && state.settings.settings) || {};
    var activeId = info ? info.provider : (s["llm.provider"] || "gemini");
    var list = ((state.settings && state.settings.providers) || []).filter(providerActivated);
    list.sort(function (a, b) {
      if (a.id === activeId && b.id !== activeId) return -1;
      if (b.id === activeId && a.id !== activeId) return 1;
      return 0;
    });
    if (list.length && !list.some(function (p) { return p.id === activeId; })) activeId = list[0].id;
    return { activeId: activeId, providers: list };
  }

  function updateModelPicker() {
    var btn = document.getElementById("model-picker");
    var nameEl = document.getElementById("model-picker-name");
    if (!btn || !nameEl) return;
    var info = primaryInfo();
    nameEl.textContent = info ? displayModelName(info.model) : "모델 선택";
    btn.classList.toggle("unset", !info);
    btn.title = info ? ("모델 바꾸기 — 지금: " + providerName(info.provider) + " / " + displayModelName(info.model)) : "쓸 모델을 골라 주세요";
  }

  function closeModelMenu() {
    var menu = document.getElementById("model-menu");
    var btn = document.getElementById("model-picker");
    if (menu) menu.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
    modelMenuOpen = false;
  }

  function modelMenuFootHtml() {
    return '<button class="model-menu-foot" type="button" id="model-menu-open-settings"><span>모델 관리 · 설정 열기</span>' + ph("caret-right") + '</button>';
  }

  function bindModelMenuFoot(menu) {
    var foot = menu.querySelector("#model-menu-open-settings");
    if (foot) foot.addEventListener("click", function () { closeModelMenu(); showView("settings"); });
  }

  function openModelMenu() {
    var menu = document.getElementById("model-menu");
    if (!menu) return;
    modelMenuOpen = true;
    menu.hidden = false;
    var btn = document.getElementById("model-picker");
    if (btn) btn.setAttribute("aria-expanded", "true");
    var pick = providersForPicker();
    modelMenuProvider = pick.activeId;
    if (!pick.providers.length) {
      menu.innerHTML = '<div class="model-menu-head">모델 바꾸기</div>' +
        '<div class="model-menu-note err-text">키가 저장된 공급자가 없어요. 설정에서 AI를 연결해 주세요.</div>' + modelMenuFootHtml();
      bindModelMenuFoot(menu);
      return;
    }
    renderModelShell(pick.providers, pick.activeId);
    loadProviderModels(pick.activeId);
  }

  function renderModelShell(providers, activeId) {
    var menu = document.getElementById("model-menu");
    if (!menu) return;
    var tabs = providers.map(function (p) {
      var on = p.id === activeId;
      return '<button class="model-tab' + (on ? " active" : "") + '" type="button" role="tab"' +
        ' id="model-tab-' + esc(p.id) + '" data-model-provider="' + esc(p.id) + '"' +
        ' aria-selected="' + (on ? "true" : "false") + '" aria-controls="model-menu-body"' +
        ' tabindex="' + (on ? "0" : "-1") + '" title="' + esc(p.name || p.id) + '">' +
        esc(p.name || p.id) + '</button>';
    }).join("");
    menu.innerHTML = '<div class="model-menu-head">모델 바꾸기 <span class="model-menu-prov">공급자 선택</span></div>' +
      '<div class="model-tabs" role="tablist" aria-label="AI 공급자">' + tabs + '</div>' +
      '<div class="model-menu-body" id="model-menu-body" role="tabpanel" aria-live="polite"></div>' +
      modelMenuFootHtml();
    var tablist = menu.querySelector(".model-tabs");
    menu.querySelectorAll("[data-model-provider]").forEach(function (tab) {
      tab.addEventListener("click", function () { selectModelTab(tab.getAttribute("data-model-provider"), false); });
    });
    if (tablist) tablist.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft" && e.key !== "Home" && e.key !== "End") return;
      var tabsEls = Array.prototype.slice.call(menu.querySelectorAll("[data-model-provider]"));
      var idx = tabsEls.indexOf(document.activeElement);
      if (idx < 0) idx = 0;
      if (e.key === "ArrowRight") idx = (idx + 1) % tabsEls.length;
      else if (e.key === "ArrowLeft") idx = (idx - 1 + tabsEls.length) % tabsEls.length;
      else if (e.key === "Home") idx = 0;
      else idx = tabsEls.length - 1;
      e.preventDefault();
      selectModelTab(tabsEls[idx].getAttribute("data-model-provider"), true);
    });
    bindModelMenuFoot(menu);
  }

  function selectModelTab(providerId, focusTab) {
    if (!providerId) return;
    modelMenuProvider = providerId;
    var menu = document.getElementById("model-menu");
    if (menu) {
      menu.querySelectorAll("[data-model-provider]").forEach(function (tab) {
        var on = tab.getAttribute("data-model-provider") === providerId;
        tab.classList.toggle("active", on);
        tab.setAttribute("aria-selected", on ? "true" : "false");
        tab.setAttribute("tabindex", on ? "0" : "-1");
        if (on && focusTab) { try { tab.focus(); } catch (err) { /* ignore */ } }
      });
    }
    loadProviderModels(providerId);
  }

  function loadProviderModels(providerId) {
    var cached = modelMenuCache[providerId];
    if (cached && !cached.loading && (cached.models.length || cached.error)) {
      renderProviderModels(providerId, cached);
      return;
    }
    modelMenuCache[providerId] = { loading: true, models: [], error: "" };
    renderProviderModels(providerId, modelMenuCache[providerId]);
    api("/api/providers/" + encodeURIComponent(providerId) + "/models").then(function (res) {
      var seen = {};
      var models = ((res && res.models) || []).map(function (m) {
        return { id: stripModels(m && m.id ? m.id : m) };
      }).filter(function (m) {
        if (!m.id || seen[m.id]) return false;
        seen[m.id] = true;
        return true;
      });
      modelMenuCache[providerId] = { loading: false, models: models, error: "" };
      if (modelMenuOpen && modelMenuProvider === providerId) renderProviderModels(providerId, modelMenuCache[providerId]);
    }).catch(function (err) {
      modelMenuCache[providerId] = { loading: false, models: [], error: errText(err, "모델 목록을 불러오지 못했어요.") };
      if (modelMenuOpen && modelMenuProvider === providerId) renderProviderModels(providerId, modelMenuCache[providerId]);
    });
  }

  function renderProviderModels(providerId, stateObj) {
    var menu = document.getElementById("model-menu");
    var body = menu && menu.querySelector("#model-menu-body");
    if (!body) return;
    var info = primaryInfo();
    var isCurrentProvider = !!info && info.provider === providerId;
    var current = isCurrentProvider ? info.model : "";
    var html = "";
    if (stateObj.loading) {
      html = '<div class="model-menu-note"><span class="shimmer-text">모델 목록을 불러오는 중…</span></div>';
    } else if (stateObj.error) {
      html = '<div class="model-menu-note err-text">모델 목록을 불러오지 못했어요: ' + esc(stateObj.error) + '</div>';
    } else if (!stateObj.models.length) {
      html = '<div class="model-menu-note">모델 목록이 비어 있어요. 설정에서 연결 테스트를 하거나 모델 ID를 직접 넣어 주세요.</div>';
    } else {
      html = '<div class="model-list" role="menu" aria-label="' + esc(providerName(providerId)) + ' 모델">' + stateObj.models.map(function (m) {
        var active = isCurrentProvider && m.id === current;
        return '<button class="model-item' + (active ? " active" : "") + '" type="button" role="menuitemradio"' +
          ' aria-checked="' + (active ? "true" : "false") + '" data-model="' + esc(m.id) + '">' +
          '<span class="model-item-name">' + esc(displayModelName(m.id)) + '</span>' + modelTagHtml(m.id) +
          (active ? ph("check") : "") + '</button>';
      }).join("") + '</div>';
    }
    body.innerHTML = html;
    body.querySelectorAll("[data-model]").forEach(function (item) {
      item.addEventListener("click", function () { pickModel(providerId, item.getAttribute("data-model")); });
    });
  }

  function pickModel(providerId, model) {
    model = stripModels(model);
    var menu = document.getElementById("model-menu");
    if (menu) menu.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
    /* 공급자와 모델을 함께 저장해 채팅방 안에서 공급자+모델 동시 전환 */
    api("/api/settings", { method: "PUT", body: {
      "llm.provider": providerId,
      "llm.primary_model": { provider: providerId, model: model }
    } }).then(function (snap) {
      state.settings = snap;
      updateModelPicker();
      if (window.BroccoliChat && window.BroccoliChat.refreshTools) window.BroccoliChat.refreshTools();
      loadUsage();
      closeModelMenu();
      toast("모델을 바꿨어요 · " + providerName(providerId) + " / " + displayModelName(model));
    }).catch(function (err) { closeModelMenu(); toast(errText(err, "모델을 바꾸지 못했어요. 잠시 후 다시 시도해 주세요.")); });
  }

  function bindModelPicker() {
    var btn = document.getElementById("model-picker");
    if (!btn) return;
    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      if (modelMenuOpen) closeModelMenu(); else openModelMenu();
    });
    document.addEventListener("click", function (e) {
      if (!modelMenuOpen) return;
      var menu = document.getElementById("model-menu");
      if (menu && (menu.contains(e.target) || (e.target.closest && e.target.closest("#model-picker")))) return;
      closeModelMenu();
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && modelMenuOpen) closeModelMenu(); });
  }

  function openUsageDetail() {
    showView("settings");
    /* v0.8.0: 설정 스크립트를 지연 로드하므로 openCategory 전에 로더가 끝났는지 보장한다. */
    loadSettingsScript().then(function () {
      if (state.view !== "settings") return;
      setTimeout(function () {
        /* v0.6.2: 숨은 저장소의 usage-detail 을 스크롤하지 않고 설정 '사용량' 팝업을 바로 연다. */
        if (window.BroccoliSettings && typeof window.BroccoliSettings.openCategory === "function") {
          window.BroccoliSettings.openCategory("usage");
        }
        var el = document.getElementById("usage-detail");
        if (!el) return;
        el.focus({ preventScroll: true });
        el.classList.add("flash");
        setTimeout(function () { el.classList.remove("flash"); }, 1600);
      }, 40);
    }).catch(function (err) { errText(err); });
  }

  /* pywebview 브리지 준비 완료 후에만 JS API를 호출한다(주입 스크립트와 부팅 스크립트 경합 방지) */
  function _pywebviewApiReady() {
    try {
      return !!(window.pywebview && window.pywebview.api && window.pywebview._returnValuesCallbacks);
    } catch (err) { return false; }
  }
  var _webviewApiQueue = [];
  function _flushWebviewApiQueue() {
    var q = _webviewApiQueue; _webviewApiQueue = [];
    q.forEach(function (item) { _invokePywebviewApi(item[0], item[1]); });
  }
  function _invokePywebviewApi(name, args) {
    try {
      var api = window.pywebview && window.pywebview.api;
      if (!api || typeof api[name] !== "function") return false;
      var pr = api[name].apply(null, args || []);
      if (pr && typeof pr.catch === "function") pr.catch(function () { /* 실패는 무시 */ });
      return true;
    } catch (err) { return false; }
  }
  function callPywebviewApi(name, args) {
    if (_pywebviewApiReady() && _invokePywebviewApi(name, args)) return true;
    _webviewApiQueue.push([name, args || []]);
    return false;
  }
  try { window.addEventListener("pywebviewready", _flushWebviewApiQueue); } catch (err) { /* ignore */ }

  /* ── 테마 ─────────────────────────────────────────────── */
  function applyTheme(theme, opts) {
    opts = opts || {};
    state.theme = theme || "system";
    var root = document.documentElement;
    if (state.theme === "light" || state.theme === "dark") root.setAttribute("data-theme", state.theme);
    else root.removeAttribute("data-theme");
    if (!opts.deferWindowTheme) syncWindowTheme();
    renderThemeToggle();
  }

  /* D2: 현재 유효 테마와 배경색을 pywebview 브리지로 보내 Windows 타이틀바·테두리(DWM)를 앱 배경과 맞춘다 */
  function syncWindowTheme() {
    try {
      var eff = state.theme;
      if (eff !== "light" && eff !== "dark") {
        eff = (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : "light";
      }
      var bg = "";
      try { bg = getComputedStyle(document.documentElement).getPropertyValue("--bg-grouped").trim(); } catch (err) { bg = ""; }
      if (!/^#[0-9a-fA-F]{3,8}$/.test(bg)) bg = (eff === "dark") ? "#1c1c1e" : "#f2f2f7";
      callPywebviewApi("set_window_icon", []);
      callPywebviewApi("set_window_theme", [eff, bg]);
    } catch (err) { /* ignore */ }
  }
  try {
    if (window.matchMedia) {
      var mqDark = window.matchMedia("(prefers-color-scheme: dark)");
      if (mqDark.addEventListener) mqDark.addEventListener("change", syncWindowTheme);
      else if (mqDark.addListener) mqDark.addListener(syncWindowTheme);
    }
    window.addEventListener("pywebviewready", syncWindowTheme);
  } catch (err) { /* ignore */ }

  /* M4-5: 화면 모드 — 기본은 일반 사용자 모드("simple"), 설정에 ui.mode="developer" 가 저장돼 있을 때만 개발자 모드 */
  function uiMode() {
    var box = state.settings && state.settings.settings;
    return (box && box["ui.mode"] === "developer") ? "developer" : "simple";
  }

  function loadSettings() {
    return api("/api/settings").then(function (snap) {
      state.settings = snap;
      if (snap && snap.settings) applyTheme(snap.settings.theme || "system");
      updateModelPicker();
      renderShortcuts();
      if (window.BroccoliChat && window.BroccoliChat.refreshTools) window.BroccoliChat.refreshTools();
      /* v0.5.5 (3·5위): 설정을 읽은 뒤 채팅의 'AI 미연결' 배너를 최신 상태로 동기화 —
         연결 직후 loadSettings 완료 전 옛 상태로 거짓 배너가 뜨지 않는다. */
      if (window.BroccoliChat && window.BroccoliChat.updateSetupNote) window.BroccoliChat.updateSetupNote();
      return snap;
    }).catch(function () { return null; });
  }

  function setTheme(theme, opts) {
    applyTheme(theme, opts);
    return api("/api/settings", { method: "PUT", body: { theme: theme } }).then(function (snap) {
      state.settings = snap;
      return snap;
    });
  }

  /* v0.8.2 → v0.8.4: 글래스모피즘 물방울 테마 전환.
     - 기존 파란 빛줄기/스윕 오버레이와 유리 링·프리즘 효과 제거.
     - 클릭한 버튼 중심(getBoundingClientRect)에서 화면 끝까지 원형 clip-path 로 펼친다(View Transition).
     - 0.5초 ease-in-out, 끝나면 즉시 정리하고, 연속 클릭은 busy 가드로 무시한다.
     - 타이틀바(DWM)는 전환 시작과 같은 시점에 새 테마로 맞춘다.
     - View Transition 미지원·모션 축소면 0.26초 페이드 폴백. */
  var THEME_TRANSITION_MS = 500;
  var THEME_FALLBACK_FADE_MS = 260;
  var _themeSwitching = false;
  function reduceMotion() {
    try { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); }
    catch (err) { return false; }
  }
  function _cleanupThemeLayers() {
    try {
      var nodes = document.querySelectorAll(".theme-fade-layer");
      for (var i = 0; i < nodes.length; i++) {
        if (nodes[i].parentNode) nodes[i].parentNode.removeChild(nodes[i]);
      }
      document.documentElement.classList.remove("theme-transitioning");
    } catch (err) { /* ignore */ }
  }
  function switchThemeWithBubble(next, originEl) {
    if (_themeSwitching) return Promise.resolve(null);
    _themeSwitching = true;
    var finished = false;
    var animRef = null;
    var finish = function () {
      if (finished) return;
      finished = true;
      try { if (animRef) animRef.cancel(); } catch (err) { /* ignore */ }
      animRef = null;
      _themeSwitching = false;
      _cleanupThemeLayers();
    };
    var apply = function () {
      return setTheme(next).then(function (snap) { if (snap) renderThemeToggle(); return snap; });
    };
    var applyDeferred = function () {
      return setTheme(next, { deferWindowTheme: true }).then(function (snap) {
        if (snap) renderThemeToggle();
        return snap;
      });
    };
    var failToast = function (err) {
      toast(errText(err, "테마를 바꾸지 못했어요. 잠시 후 다시 시도해 주세요."));
      return null;
    };
    /* View Transition 미지원·모션 축소: 깔끔한 페이드 폴백 */
    if (!document.startViewTransition || reduceMotion()) {
      var oldBg = "";
      try { oldBg = getComputedStyle(document.documentElement).getPropertyValue("--bg-grouped").trim(); } catch (err2) { oldBg = ""; }
      var layer = null;
      if (!reduceMotion()) {
        try {
          layer = document.createElement("div");
          layer.className = "theme-fade-layer";
          if (oldBg) layer.style.background = oldBg;
          document.body.appendChild(layer);
        } catch (err3) { layer = null; }
      }
      var p = apply().catch(failToast);
      if (layer) {
        try {
          var fade = layer.animate([{ opacity: 1 }, { opacity: 0 }], { duration: THEME_FALLBACK_FADE_MS, easing: "ease-out" });
          fade.finished.then(finish).catch(finish);
          setTimeout(finish, THEME_FALLBACK_FADE_MS + 120);
        } catch (err4) { finish(); }
      } else {
        finish();
      }
      return p;
    }
    var r = originEl && originEl.getBoundingClientRect
      ? originEl.getBoundingClientRect()
      : { left: 24, top: window.innerHeight - 60, width: 0, height: 0 };
    var x = r.left + r.width / 2;
    var y = r.top + r.height / 2;
    var dx = Math.max(x, window.innerWidth - x);
    var dy = Math.max(y, window.innerHeight - y);
    var radius = Math.ceil(Math.sqrt(dx * dx + dy * dy));
    var transition = null;
    try {
      transition = document.startViewTransition(function () {
        return applyDeferred().catch(failToast);
      });
    } catch (err5) {
      finish();
      return setTheme(next).catch(failToast);
    }
    if (!transition || !transition.ready) {
      finish();
      return setTheme(next).catch(failToast);
    }
    transition.ready.then(function () {
      try {
        var anim = document.documentElement.animate(
          { clipPath: ["circle(0px at " + x + "px " + y + "px)", "circle(" + radius + "px at " + x + "px " + y + "px)"] },
          { duration: THEME_TRANSITION_MS, easing: "ease-in-out", pseudoElement: "::view-transition-new(root)" }
        );
        animRef = anim;
        /* 전환 시작과 같은 순간에 타이틀바(DWM)도 새 테마로 맞춘다 */
        try { syncWindowTheme(); } catch (err6) { /* ignore */ }
        anim.finished.then(finish).catch(finish);
      } catch (err7) {
        try { syncWindowTheme(); } catch (err8) { /* ignore */ }
        finish();
      }
    }).catch(function () {
      try { syncWindowTheme(); } catch (err9) { /* ignore */ }
      finish();
    });
    if (transition.finished && transition.finished.then) {
      transition.finished.then(finish).catch(finish);
    }
    /* 안전장치: 어떤 이유로 이벤트가 끝나지 않아도 busy 가드와 잔상 레이어를 해제한다 */
    setTimeout(function () { if (!finished) finish(); }, THEME_TRANSITION_MS + 400);
    return (transition.updateCallbackDone || Promise.resolve()).catch(function () { return null; });
  }

  /* ── v0.8.1: 사이드바 바로가기(최대 4개) · 다크/라이트 테마 전환 ── */
  var SHORTCUT_DEFS = [
    { id: "usage", label: "사용량", icon: "chart-bar" },
    { id: "soul", label: "말투·성격", icon: "user" },
    { id: "kb", label: "내 자료", icon: "folder" },
    { id: "skills", label: "스킬", icon: "sparkle" },
    { id: "cron", label: "예약", icon: "clock" }
  ];
  var SHORTCUT_MAX = 4;
  var SHORTCUT_DEFAULT = ["usage", "soul"];

  function shortcutDef(id) {
    for (var i = 0; i < SHORTCUT_DEFS.length; i++) if (SHORTCUT_DEFS[i].id === id) return SHORTCUT_DEFS[i];
    return null;
  }

  function currentShortcuts() {
    var box = state.settings && state.settings.settings;
    var list = box && box["ui.sidebar_shortcuts"];
    if (!Array.isArray(list)) return SHORTCUT_DEFAULT.slice();
    var out = [];
    list.forEach(function (id) {
      if (shortcutDef(id) && out.indexOf(id) < 0 && out.length < SHORTCUT_MAX) out.push(id);
    });
    return out;
  }

  function renderShortcuts() {
    var box = document.getElementById("side-shortcuts");
    if (!box) return;
    var list = currentShortcuts();
    box.innerHTML =
      '<button class="shortcut-add" id="btn-shortcut-add" type="button" title="바로가기 추가" aria-label="바로가기 추가">' +
      ph("plus") + '<span>바로가기 추가</span><span class="shortcut-count">' + list.length + '/' + SHORTCUT_MAX + '</span></button>' +
      list.map(function (id) {
        var d = shortcutDef(id);
        return '<button class="nav-item shortcut-item" type="button" data-shortcut="' + esc(id) + '" title="' + esc(d.label) + '" aria-label="' + esc(d.label) + ' 열기">' +
          ph(d.icon) + '<span>' + esc(d.label) + '</span></button>';
      }).join("");
  }

  function effectiveTheme() {
    if (state.theme === "light" || state.theme === "dark") return state.theme;
    return (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : "light";
  }

  function renderThemeToggle() {
    var eff = effectiveTheme();
    var use = document.getElementById("theme-toggle-use");
    var label = document.getElementById("theme-toggle-label");
    if (use) use.setAttribute("href", "/vendor/phosphor/phosphor-sprite.svg#ph-" + (eff === "dark" ? "sun" : "moon"));
    if (label) label.textContent = eff === "dark" ? "라이트 모드" : "다크 모드";
  }

  function openShortcut(id) {
    if (id === "usage") { openUsageDetail(); return; }
    if (id === "soul") { showView("memory", "soul"); return; }
    if (id === "kb" || id === "skills" || id === "cron") showView(id, null);
  }

  function paintShortcutPicker() {
    var listBox = document.getElementById("shortcut-list");
    if (!listBox) return;
    var chosen = currentShortcuts();
    var full = chosen.length >= SHORTCUT_MAX;
    listBox.innerHTML = SHORTCUT_DEFS.map(function (d) {
      var on = chosen.indexOf(d.id) >= 0;
      var disabled = full && !on;
      return '<label class="shortcut-row' + (disabled ? " is-disabled" : "") + '">' +
        '<span>' + esc(d.label) + '</span>' +
        '<input type="checkbox" data-shortcut-id="' + esc(d.id) + '"' + (on ? " checked" : "") + (disabled ? " disabled" : "") + ' aria-label="' + esc(d.label) + ' 바로가기" />' +
        '</label>';
    }).join("");
    var hint = document.getElementById("shortcut-modal-hint");
    if (hint) hint.textContent = full
      ? "4개를 다 채웠어요. 다른 항목을 넣으려면 하나를 빼 주세요."
      : "최대 4개까지 넣을 수 있어요. 설정과 테마 전환은 항상 아래에 고정돼 있어요.";
  }

  function openShortcutPicker() {
    var modal = document.getElementById("shortcut-modal");
    if (!modal) return;
    paintShortcutPicker();
    modal.hidden = false;
    var done = document.getElementById("shortcut-done");
    if (done) done.focus();
  }

  function closeShortcutPicker() {
    var modal = document.getElementById("shortcut-modal");
    if (modal) modal.hidden = true;
  }

  function saveShortcuts(next) {
    return api("/api/settings", { method: "PUT", body: { "ui.sidebar_shortcuts": next } }).then(function (snap) {
      state.settings = snap;
      renderShortcuts();
      paintShortcutPicker();
    }).catch(function (err) {
      toast(errText(err, "바로가기를 저장하지 못했어요. 잠시 후 다시 시도해 주세요."));
      paintShortcutPicker();
    });
  }

  function bindSidebarShortcuts() {
    var box = document.getElementById("side-shortcuts");
    if (box) box.addEventListener("click", function (e) {
      var add = e.target.closest ? e.target.closest("#btn-shortcut-add") : null;
      if (add) { openShortcutPicker(); return; }
      var item = e.target.closest ? e.target.closest("[data-shortcut]") : null;
      if (item) openShortcut(item.getAttribute("data-shortcut"));
    });
    var themeBtn = document.getElementById("btn-theme-toggle");
    if (themeBtn) themeBtn.addEventListener("click", function (e) {
      var next = effectiveTheme() === "dark" ? "light" : "dark";
      switchThemeWithBubble(next, themeBtn);
      /* 마우스 클릭 뒤 파란 포커스 테두리가 남지 않게 정리(키보드 포커스는 유지) */
      if (e && e.detail > 0) { try { themeBtn.blur(); } catch (err) { /* ignore */ } }
    });
    var bellBtn = document.getElementById("btn-update-bell");
    if (bellBtn) bellBtn.addEventListener("click", function () {
      api("/api/updates").then(function (res) { openUpdateModal(res); }).catch(function () { openUpdateModal(null); });
    });
    var list = document.getElementById("shortcut-list");
    if (list) list.addEventListener("change", function (e) {
      var input = e.target;
      if (!input || !input.getAttribute || !input.getAttribute("data-shortcut-id")) return;
      var id = input.getAttribute("data-shortcut-id");
      var chosen = currentShortcuts();
      if (input.checked) {
        if (chosen.indexOf(id) < 0) {
          if (chosen.length >= SHORTCUT_MAX) { input.checked = false; toast("사이드바 바로가기는 최대 4개까지 넣을 수 있어요."); return; }
          chosen.push(id);
        }
      } else {
        chosen = chosen.filter(function (x) { return x !== id; });
      }
      saveShortcuts(chosen);
    });
    var done = document.getElementById("shortcut-done");
    if (done) done.addEventListener("click", closeShortcutPicker);
    var modal = document.getElementById("shortcut-modal");
    if (modal) modal.addEventListener("mousedown", function (e) {
      if (e.target === modal) closeShortcutPicker();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeShortcutPicker();
    });
  }

  /* ── 대화 목록 ────────────────────────────────────────── */
  function loadSessions() {
    return api("/api/sessions").then(function (rows) {
      state.sessions = rows || [];
      renderSessions();
      updateTitle();
    }).catch(function () {});
  }

  function renderSessions() {
    var box = document.getElementById("session-list");
    if (!box) return;
    if (!state.sessions.length) {
      box.innerHTML = '<p class="empty-note">아직 대화가 없어요.</p><p class="empty-sub">첫 대화를 시작하면 여기에 쌓입니다.</p>';
      return;
    }
    box.innerHTML = state.sessions.map(function (s) {
      var active = state.view === "chat" && s.id === state.sessionId ? " active" : "";
      var stamp = s.updated_at || s.created_at || "";
      return '<div class="session-item' + active + '" role="button" tabindex="0" data-id="' + esc(s.id) + '" title="' + esc(s.title) + ' (두 번 클릭하면 이름 바꾸기)">' +
        '<span class="s-title">' + esc(s.title || "새 대화") + '</span>' +
        '<span class="s-meta">' +
        '  <span class="s-time" data-s-time="' + esc(stamp) + '">' + esc(fmtRelativeTime(stamp)) + '</span>' +
        '  <span class="s-actions">' +
        '    <button class="icon-btn" type="button" data-rename="' + esc(s.id) + '" aria-label="대화 이름 바꾸기" title="이름 바꾸기">' + ph("pencil-simple") + '</button>' +
        '    <button class="icon-btn" type="button" data-del="' + esc(s.id) + '" aria-label="대화 삭제" title="삭제">' + ph("trash") + '</button>' +
        '  </span>' +
        '</span>' +
        '</div>';
    }).join("");
    refreshSessionTimes();
  }

  /* 사이드바 상대 시간 주기 갱신(30초) — 목록 DOM 전체를 다시 그리지 않고 시간 글자만 바꾼다. */
  function refreshSessionTimes() {
    var now = Date.now();
    document.querySelectorAll("#session-list [data-s-time]").forEach(function (el) {
      var iso = el.getAttribute("data-s-time");
      var text = fmtRelativeTime(iso, now);
      if (el.textContent !== text) el.textContent = text;
    });
  }

  function updateTitle() {
    var titleEl = document.getElementById("view-title");
    if (titleEl && state.view === "chat") {
      var s = state.sessions.filter(function (x) { return x.id === state.sessionId; })[0];
      titleEl.textContent = s ? (s.title || "새 대화") : "새 대화";
      titleEl.title = titleEl.textContent;   /* 와이드 제목 글꼴은 길면 잘리므로 마우스를 올리면 전체 제목 */
    }
  }

  function newSession() {
    return api("/api/sessions", { method: "POST", body: {} }).then(function (s) {
      state.sessionId = s.id;
      showView("chat", s.id);
      loadSessions();
      return s.id;
    });
  }

  function openSession(id) {
    showView("chat", id);
  }

  /* 대화 이름 바꾸기 — 목록의 연필 버튼 또는 두 번 클릭 */
  async function renameSession(id) {
    var s = state.sessions.filter(function (x) { return x.id === id; })[0];
    var current = s ? (s.title || "") : "";
    var next = await window.BroccoliModal.prompt("대화 이름 (80자까지)", current, { title: "대화 이름 바꾸기", label: "대화 이름", maxLength: 80 });
    if (next === null) return;
    next = next.trim();
    if (!next) { toast("이름이 비어 있어요"); return; }
    if (next.length > 80) { toast("이름은 80자까지 쓸 수 있어요"); return; }
    if (next === current) return;
    api("/api/sessions/" + encodeURIComponent(id), { method: "PATCH", body: { title: next } }).then(function () {
      toast("대화 이름을 바꿨어요");
      if (s) s.title = next;
      if (state.sessionId === id) updateTitle();
      loadSessions();
    }).catch(function (err) { toast(errText(err, "대화 이름을 바꾸지 못했어요. 잠시 후 다시 시도해 주세요.")); });
  }

  /* 파일 내려받기(브라우저 저장) — 대화 내보내기·전체 백업 */
  function downloadBlob(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
  }

  /* v0.5.4: 대화 내보내기 — 앱 창(pywebview)에서는 윈도우 [다른 이름으로 저장] 창(SAVE_DIALOG)으로
     원하는 위치·파일 이름에 .md 로 저장한다. 브라우저 모드에서는 평소처럼 내려받기로 떨어진다. */
  function saveMarkdownViaApp(filename, text) {
    var api = window.pywebview && window.pywebview.api;
    if (!api || typeof api.save_markdown_file !== "function") return Promise.resolve({ ok: false, unavailable: true });
    try {
      return Promise.resolve(api.save_markdown_file(filename, text)).then(function (res) {
        return (res && typeof res === "object") ? res : { ok: false, unavailable: true };
      }).catch(function () { return { ok: false, unavailable: true }; });
    } catch (err) {
      return Promise.resolve({ ok: false, unavailable: true });
    }
  }

  function exportSession(id) {
    if (!id) return;
    fetch("/api/sessions/" + encodeURIComponent(id) + "/export?format=md", {
      headers: { Authorization: "Bearer " + state.token }
    }).then(function (res) {
      if (!res.ok) {
        try { if (window.console && console.error) console.error("[broccoli export]", res.status); } catch (e) { /* ignore */ }
        throw new Error("내보내지 못했어요. 잠시 후 다시 시도해 주세요.");
      }
      var name = "broccoli-chat-" + id + ".md";
      try {
        var hdr = res.headers.get("X-Export-Filename") || "";
        if (hdr) name = decodeURIComponent(hdr);
      } catch (err) { /* 이름을 못 읽으면 기본 이름 */ }
      return res.text().then(function (text) { return { text: text, name: name }; });
    }).then(function (out) {
      return saveMarkdownViaApp(out.name, out.text).then(function (res) {
        if (res && res.ok) { toast("대화를 저장했어요 — " + (res.name || out.name)); return; }
        if (res && res.cancelled) return;                       /* 사용자가 저장 창을 닫음 */
        if (res && res.error) { toast("저장하지 못했어요: " + res.error); return; }
        downloadBlob(new Blob([out.text], { type: "text/markdown;charset=utf-8" }), out.name);
        toast("대화를 내보냈어요");
      });
    }).catch(function (err) { toast(errText(err, "대화를 내보내지 못했어요. 잠시 후 다시 시도해 주세요.")); });
  }

  /* v0.5.4: 윈도우 폴더 선택 창(pywebview FOLDER_DIALOG). 브라우저 모드면 unavailable 로 끝난다. */
  function chooseFolder(startPath) {
    var api = window.pywebview && window.pywebview.api;
    if (!api || typeof api.pick_folder !== "function") return Promise.resolve({ ok: false, unavailable: true });
    try {
      return Promise.resolve(api.pick_folder(startPath || "")).then(function (res) {
        return (res && typeof res === "object") ? res : { ok: false, unavailable: true };
      }).catch(function () { return { ok: false, unavailable: true }; });
    } catch (err) {
      return Promise.resolve({ ok: false, unavailable: true });
    }
  }

  async function deleteSession(id) {
    if (!(await window.BroccoliModal.confirm("이 대화를 지울까요? 되돌릴 수 없어요.", { title: "대화 삭제", confirmText: "삭제" }))) return;
    api("/api/sessions/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
      toast("대화를 지웠어요");
      if (state.sessionId === id) {
        state.sessionId = null;
        showView("chat", null);
      }
      /* v0.6.0 파트 B: 사이드바 항목을 높이·투명도 250ms 로 접은 뒤 목록을 갱신한다.
         모션 축소 시 즉시 제거. */
      var row = null;
      var rows = document.querySelectorAll("#session-list .session-item");
      for (var i = 0; i < rows.length; i += 1) {
        if (rows[i].getAttribute("data-id") === id) { row = rows[i]; break; }
      }
      if (row && window.BroccoliMotion && window.BroccoliMotion.collapse) {
        window.BroccoliMotion.collapse(row).then(function () { loadSessions(); });
      } else {
        if (row && row.parentNode) row.parentNode.removeChild(row);
        loadSessions();
      }
    }).catch(function (err) { toast(errText(err, "대화를 지우지 못했어요. 잠시 후 다시 시도해 주세요.")); });
  }

  /* ── v0.4.0: 윈도우 토스트 클릭 → 해당 대화/예약 화면으로 이동 ── */
  var navPollBusy = false;
  function applyPendingNav() {
    if (!state.token || navPollBusy) return Promise.resolve(false);
    navPollBusy = true;
    return api("/api/system/pending-nav").then(function (res) {
      navPollBusy = false;
      var nav = res && res.nav;
      if (!nav) return false;
      handlePendingNav(nav);
      return true;
    }).catch(function () { navPollBusy = false; return false; });
  }

  function handlePendingNav(nav) {
    if (!nav) return;
    if (nav.view === "cron" || nav.job_id) {
      if (nav.job_id) window.__broccoliFocusJob = String(nav.job_id);
      showView("cron", null);
      return;
    }
    var sid = nav.session_id || "";
    if (sid) {
      if (state.viewParam !== sid || state.view !== "chat") {
        loadSessions();
        showView("chat", sid);
      }
      return;
    }
    if (nav.run_id) {
      api("/api/runs/" + encodeURIComponent(nav.run_id)).then(function (st) {
        if (st && st.session_id) {
          loadSessions();
          showView("chat", st.session_id);
        }
      }).catch(function () {});
    }
  }

  /* ── v0.5.3: UI 존재 표시 — 창 포커스·현재 화면·대화방을 백엔드에 알린다.
     예약 작업 완료 같은 백그라운드 알림이 '사용자가 이미 보고 있는 대화방'이면 윈도우 토스트를 건너뛰게 한다. ── */
  var presenceBusy = false;
  function reportPresence() {
    if (!state.token || presenceBusy) return;
    presenceBusy = true;
    var done = function () { presenceBusy = false; };
    api("/api/system/presence", { method: "POST", body: {
      focused: !!document.hasFocus() && !document.hidden, view: state.view || "", session_id: state.sessionId || ""
    } }).then(done, done);
  }

  /* ── 해시 라우터 ───────────────────────────────────────── */
  function parseHash() {
    var m = /^#\/([a-z]+)(?:\/(.+))?$/.exec(location.hash || "");
    if (!m) return { view: "chat", param: null };
    var view = VIEW_TITLES[m[1]] ? m[1] : "chat";
    return { view: view, param: m[2] ? decodeURIComponent(m[2]) : null };
  }

  function showView(name, param) {
    if (!VIEW_TITLES[name]) name = "chat";
    state.view = name;
    state.viewParam = param || null;
    restoreAdvancedDock();
    if (name === "chat") state.sessionId = param || null;

    document.querySelectorAll(".nav-item").forEach(function (btn) {
      var on = btn.dataset.view === name;
      btn.classList.toggle("active", on);
      if (on) btn.setAttribute("aria-current", "page"); else btn.removeAttribute("aria-current");
    });

    var title = document.getElementById("view-title");
    if (title) { title.textContent = VIEW_TITLES[name] || "브로콜리"; title.title = title.textContent; }
    if (name === "chat") updateTitle();

    var composer = document.getElementById("composer");
    if (composer) composer.hidden = name !== "chat";
    /* v0.5.3: 대기열 바는 입력창 바로 위(대화 화면)에서만 보인다 — 다른 화면에선 숨기고 여백·토스트 보정도 푼다 */
    var queueBar = document.getElementById("queue-bar");
    if (queueBar && name !== "chat") {
      queueBar.hidden = true;
      document.body.classList.remove("has-queue");
      document.documentElement.style.removeProperty("--queue-bar-h");
    }
    /* v0.7.0 C1: 진행률 바도 대화 화면에서만 보인다 — 다른 화면으로 가면 숨기고 여백 보정을 푼다 */
    var progressBar = document.getElementById("progress-bar");
    if (progressBar && name !== "chat") {
      progressBar.hidden = true;
      progressBar.innerHTML = "";
      document.body.classList.remove("has-progress");
      document.documentElement.style.removeProperty("--progress-bar-h");
    }
    var composerBlur = document.querySelector(".composer-blur");
    if (composerBlur) composerBlur.hidden = name !== "chat";   /* 하단 블러는 대화(세션) 화면에서만 — 다른 화면 옵션에는 적용하지 않는다 */
    var moreBtn = document.getElementById("btn-chat-more");
    if (moreBtn) moreBtn.hidden = name !== "chat";
    /* v0.8.2: 모델 선택·생각 깊이는 채팅 화면 우측 상단에만 보인다 */
    ["composer-model", "composer-reasoning"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.hidden = name !== "chat";
    });
    var bell = document.getElementById("btn-update-bell");
    if (bell) bell.hidden = false;
    closeMoreMenu();
    var exportBtn = document.getElementById("btn-export-session");
    if (exportBtn) exportBtn.hidden = !(name === "chat" && state.sessionId);
    closeModelMenu();

    var wanted = "#/" + name;
    if (name === "chat" && state.sessionId) wanted += "/" + encodeURIComponent(state.sessionId);
    if (name !== "chat" && state.viewParam) wanted += "/" + encodeURIComponent(state.viewParam);
    if (location.hash !== wanted) history.replaceState(null, "", location.pathname + location.search + wanted);

    renderSessions();

    var root = document.getElementById("view");
    function renderCurrent() {
      var views = window.BroccoliViews || {};
      var render = views[name] || views.chat;
      if (root && typeof render === "function") render(root, state.viewParam);
      if (root) root.scrollTop = 0;
    }
    if (name === "settings" && !(window.BroccoliViews && typeof window.BroccoliViews.settings === "function")) {
      loadSettingsScript().then(function () {
        if (state.view === name && state.viewParam === (param || null)) renderCurrent();
      }).catch(function (err) {
        errText(err);
        if (state.view === name && root) {
          root.innerHTML = '<div class="page"><p class="page-desc">설정 화면을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.</p></div>';
        }
      });
    } else {
      renderCurrent();
    }
    reportPresence();   /* v0.5.3: 화면·대화방 전환을 바로 알린다(창 포커스 상태 포함) */
  }

  /* ── 온보딩 상태 ───────────────────────────────────────── */
  function loadOnboardingState() {
    if (!state.token) return Promise.resolve(null);
    return api("/api/onboarding").then(function (o) { state.onboarding = o; return o; }).catch(function () { return null; });
  }

  function onboardingFinished(skip) {
    if (skip) {
      try { sessionStorage.setItem("broccoli.onboarding.skipped", "1"); } catch (err) { /* ignore */ }
    } else if (state.onboarding) {
      state.onboarding.done = true;
    }
    /* v0.5.5 (3위): loadSettings() 완료 후 화면 전환 — 완료 직후 옛 설정으로 거짓 에러 배너가 뜨지 않는다. */
    return loadSettings().then(function () {
      loadUsage();
      return loadSessions();
    }).then(function () {
      var parsed = parseHash();
      showView(parsed.view, parsed.param);
    });
  }

  function openOnboarding() {
    if (window.BroccoliOnboarding) window.BroccoliOnboarding.open();
  }

  function refreshAfterRun() {
    loadUsage();
    loadSessions();
  }

  function closeMoreMenu() {
    var menu = document.getElementById("chat-more-menu");
    var moreBtn = document.getElementById("btn-chat-more");
    if (menu) menu.hidden = true;
    if (moreBtn) moreBtn.setAttribute("aria-expanded", "false");
  }

  function bindChatMoreMenu() {
    var moreBtn = document.getElementById("btn-chat-more");
    var menu = document.getElementById("chat-more-menu");
    if (!moreBtn || !menu) return;
    moreBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      var open = menu.hidden;
      menu.hidden = !open;
      moreBtn.setAttribute("aria-expanded", open ? "true" : "false");
      if (!open) closeMoreMenu();
    });
    document.addEventListener("click", function (e) {
      if (menu.hidden) return;
      if (menu.contains(e.target) || moreBtn.contains(e.target)) return;
      closeMoreMenu();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !menu.hidden) closeMoreMenu();
    });
    var goalBtn = document.getElementById("btn-goal");
    if (goalBtn) goalBtn.addEventListener("click", function () { closeMoreMenu(); });
    var exportBtn = document.getElementById("btn-export-session");
    if (exportBtn) exportBtn.addEventListener("click", function () { closeMoreMenu(); });
  }

  /* ── 이벤트 바인딩 ─────────────────────────────────────── */
  function bind() {
    document.querySelectorAll(".nav-item[data-view]").forEach(function (btn) {
      btn.addEventListener("click", function () { showView(btn.dataset.view, null); });
    });
    bindSidebarShortcuts();
    var widget = document.getElementById("usage-widget");
    if (widget) widget.addEventListener("click", openUsageDetail);
    bindModelPicker();
    var list = document.getElementById("session-list");
    if (list) {
      list.addEventListener("click", function (e) {
        var del = e.target.closest("[data-del]");
        if (del) { e.stopPropagation(); deleteSession(del.getAttribute("data-del")); return; }
        var ren = e.target.closest("[data-rename]");
        if (ren) { e.stopPropagation(); renameSession(ren.getAttribute("data-rename")); return; }
        var item = e.target.closest(".session-item");
        if (item) openSession(item.getAttribute("data-id"));
      });
      list.addEventListener("dblclick", function (e) {
        if (e.target.closest(".icon-btn")) return;
        var item = e.target.closest(".session-item");
        if (item) renameSession(item.getAttribute("data-id"));
      });
      list.addEventListener("keydown", function (e) {
        if (e.key !== "Enter" && e.key !== " ") return;
        var item = e.target.closest(".session-item");
        if (item && e.target === item) { e.preventDefault(); openSession(item.getAttribute("data-id")); }
      });
    }
    var btnNew = document.getElementById("btn-new-session");
    if (btnNew) btnNew.disabled = false;
    if (btnNew) btnNew.addEventListener("click", function () {
      newSession().then(function () {
        var input = document.getElementById("composer-input");
        if (input) input.focus();
      }).catch(function (err) { toast(errText(err, "새 대화를 만들지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });

    var composer = document.getElementById("composer");
    if (composer) {
      composer.addEventListener("submit", function (e) {
        e.preventDefault();
        if (state.view === "chat" && window.BroccoliChat && window.BroccoliChat.onSubmit) window.BroccoliChat.onSubmit();
      });
    }
    var input = document.getElementById("composer-input");
    if (input) {
      input.addEventListener("input", function () {
        if (window.BroccoliChat && window.BroccoliChat.onInput) window.BroccoliChat.onInput();
      });
      input.addEventListener("keydown", function (e) {
        if (window.BroccoliChat && window.BroccoliChat.onKeyDown && window.BroccoliChat.onKeyDown(e)) return;
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          if (state.view === "chat" && window.BroccoliChat && window.BroccoliChat.onSubmit) window.BroccoliChat.onSubmit();
        }
      });
    }
    var stop = document.getElementById("btn-stop");
    if (stop) stop.addEventListener("click", function () {
      if (window.BroccoliChat && window.BroccoliChat.onStop) window.BroccoliChat.onStop();
    });
    var exportBtn = document.getElementById("btn-export-session");
    if (exportBtn) exportBtn.addEventListener("click", function () { exportSession(state.sessionId); });
    bindChatMoreMenu();
  }

  /* ── Ctrl+K 대화 검색 팔레트 ───────────────────────────── */
  var search = { open: false, results: [], active: 0, timer: null, seq: 0 };
  var ROLE_LABELS = { user: "나", assistant: "콜리", system: "시스템", tool: "도구" };

  function searchEls() {
    return {
      modal: document.getElementById("search-modal"),
      input: document.getElementById("search-input"),
      results: document.getElementById("search-results")
    };
  }

  function openSearch() {
    var els = searchEls();
    if (!els.modal || search.open) return;
    search.open = true;
    els.modal.hidden = false;
    els.input.value = "";
    renderSearchResults([], "");
    setTimeout(function () { els.input.focus(); }, 0);
  }

  function closeSearch() {
    var els = searchEls();
    if (!els.modal || !search.open) return;
    search.open = false;
    els.modal.hidden = true;
    search.results = []; search.active = 0;
  }

  function renderSearchResults(results, query) {
    var box = searchEls().results;
    if (!box) return;
    search.results = results; search.active = 0;
    if (!query) {
      box.innerHTML = '<div class="search-hint">대화 제목이나 내용을 검색해요. 예: 예산, 회의록, python</div>';
      return;
    }
    if (!results.length) {
      box.innerHTML = '<div class="search-hint">' + esc(query) + ' — 찾는 대화가 없어요.</div>';
      return;
    }
    box.innerHTML = results.map(function (r, i) {
      var isTitle = r.matched === "title";
      var badge = isTitle ? '<span class="badge">제목</span>' : '<span class="badge">' + esc(ROLE_LABELS[r.role] || r.role || "메시지") + '</span>';
      return '<button class="search-item" type="button" role="option" data-i="' + i + '">' +
        ph(isTitle ? "chat-teardrop-text" : "chat-circle") +
        '<span class="search-item-text">' +
        '<span class="search-item-title">' + esc(r.title || "새 대화") + badge + '</span>' +
        (r.snippet ? '<span class="search-item-snippet">' + esc(r.snippet) + '</span>' : '') +
        '</span>' +
        '<span class="search-item-date">' + esc(fmtDateTime(r.created_at || r.updated_at)) + '</span>' +
        '</button>';
    }).join("");
    box.querySelectorAll(".search-item").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var r = search.results[Number(btn.getAttribute("data-i"))];
        if (!r) return;
        closeSearch();
        openSession(r.session_id);
      });
    });
  }

  function setSearchActive(index) {
    var box = searchEls().results;
    if (!box || !search.results.length) return;
    var n = search.results.length;
    search.active = (index + n) % n;
    box.querySelectorAll(".search-item").forEach(function (el, i) {
      el.classList.toggle("active", i === search.active);
      if (i === search.active && el.scrollIntoView) el.scrollIntoView({ block: "nearest" });
    });
  }

  function runSearch(query) {
    var q = (query || "").trim();
    var seq = ++search.seq;
    if (!q) { renderSearchResults([], ""); return; }
    api("/api/search?q=" + encodeURIComponent(q)).then(function (res) {
      if (seq !== search.seq || !search.open) return;
      renderSearchResults((res && res.results) || [], q);
    }).catch(function () {
      if (seq !== search.seq || !search.open) return;
      renderSearchResults([], q);
    });
  }

  function bindSearch() {
    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        if (search.open) closeSearch(); else openSearch();
        return;
      }
      if (!search.open) return;
      if (e.key === "Escape") { e.preventDefault(); closeSearch(); return; }
      if (e.key === "ArrowDown") { e.preventDefault(); setSearchActive(search.active + 1); return; }
      if (e.key === "ArrowUp") { e.preventDefault(); setSearchActive(search.active - 1); return; }
      if (e.key === "Enter" && !e.isComposing) {
        var r = search.results[search.active];
        if (r) { e.preventDefault(); closeSearch(); openSession(r.session_id); }
      }
    });
    var els = searchEls();
    if (!els.modal) return;
    els.modal.addEventListener("mousedown", function (e) { if (e.target === els.modal) closeSearch(); });
    els.input.addEventListener("input", function () {
      clearTimeout(search.timer);
      var value = els.input.value;
      search.timer = setTimeout(function () { runSearch(value); }, 160);
    });
  }

  /* ── 토스트 (v0.6.0 파트 B: motion.js 공통 스택 — 겹쳐 쌓이고 호버 시 펼침) ── */
  var toastTimer = null;
  function toast(text, opts) {
    if (window.BroccoliMotion && window.BroccoliMotion.toast) return window.BroccoliMotion.toast(text, opts);
    /* 폴백: motion.js 를 불러오지 못한 경우에도 메시지는 보이게 */
    var el = document.getElementById("toast");
    if (!el) return null;
    el.textContent = text;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("show"); }, 2600);
    return null;
  }

  /* 툴바 리퀴드 글래스 '+' 버튼은 제거됨(사용자 요청) — initLiquidGlass 호출 없음. */

  /* 예약 안 읽은 결과 배지 (M3-5) — 사이드바 '예약' 메뉴. 실패해도 조용히 넘어간다. */
  function loadCronBadge() {
    if (!state.token) return Promise.resolve(0);
    return api("/api/cron").then(function (res) {
      var n = (res && res.unread) || 0;
      var badge = document.getElementById("nav-cron-badge");
      if (badge) {
        badge.textContent = n > 99 ? "99+" : String(n);
        badge.hidden = n === 0;
      }
      return n;
    }).catch(function () { return 0; });
  }

  /* 업데이트 확인 결과 — 새 버전이 있으면 사이드바 '설정' 점 + 우측 상단 종 배지(v0.8.2). 실패해도 조용히. */
  function openUpdateModal(res) {
    var old = document.getElementById("update-modal");
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var data = res || {};
    var latest = data.latest ? "v" + data.latest : "새 버전";
    var fallbackRepo = (state.settings && state.settings.settings && state.settings.settings["updates.repo"]) || "";
    var releaseUrl = data.releases_url || ("https://github.com/" + fallbackRepo + "/releases");
    var modal = document.createElement("div");
    modal.className = "update-modal";
    modal.id = "update-modal";
    modal.innerHTML =
      '<div class="update-modal-card" role="dialog" aria-modal="true" aria-labelledby="update-modal-title">' +
      '  <div class="update-modal-head" id="update-modal-title">새 버전 ' + esc(latest) + '이 나왔어요</div>' +
      '  <div class="update-modal-body">' + esc(data.notes || "새 버전을 받을 수 있어요.") + '</div>' +
      '  <div class="update-modal-actions">' +
      '    <button class="btn ghost" type="button" id="update-modal-close">닫기</button>' +
      (data.has_update && data.can_self_update
        ? '<button class="btn primary" type="button" id="update-modal-install">지금 업데이트</button>'
        : '<a class="btn primary" href="' + esc(releaseUrl) + '" target="_blank" rel="noopener noreferrer">릴리스 페이지 열기</a>') +
      '  </div>' +
      '</div>';
    document.body.appendChild(modal);
    var close = modal.querySelector("#update-modal-close");
    if (close) close.addEventListener("click", function () { if (modal.parentNode) modal.parentNode.removeChild(modal); });
    modal.addEventListener("mousedown", function (e) { if (e.target === modal && modal.parentNode) modal.parentNode.removeChild(modal); });
    var inst = modal.querySelector("#update-modal-install");
    if (inst) inst.addEventListener("click", function () {
      inst.disabled = true;
      var body = modal.querySelector(".update-modal-body");
      if (body) body.textContent = "업데이트 파일을 내려받는 중…";
      api("/api/updates/download", { method: "POST", body: {} }).then(function () {
        return api("/api/updates/install", { method: "POST", body: {} });
      }).then(function () {
        toast("새 버전으로 업데이트하는 중…");
      }).catch(function (err) {
        inst.disabled = false;
        if (body) body.textContent = errText(err, "업데이트를 시작하지 못했어요. 잠시 후 다시 시도해 주세요.");
      });
    });
    var btn = modal.querySelector("#update-modal-install");
    if (btn) btn.focus();
  }

  function noteUpdateToast(res) {
    if (!res || !res.has_update || !res.latest) return;
    var key = "broccoli_update_notified_v1_" + String(res.latest);
    try { if (localStorage.getItem(key) === "1") return; localStorage.setItem(key, "1"); } catch (err) { /* ignore */ }
    var msg = "새 버전 v" + res.latest + "이 나왔어요. 오른쪽 위 종 아이콘을 눌러 업데이트하세요.";
    if (window.BroccoliMotion && window.BroccoliMotion.toast) window.BroccoliMotion.toast(msg, { actionLabel: "지금 보기", onAction: function () { openUpdateModal(res); } });
    else toast(msg);
  }

  function loadUpdateBadge() {
    if (!state.token) return Promise.resolve(null);
    return api("/api/updates").then(function (res) {
      var on = !!(res && res.has_update);
      var dot = document.getElementById("nav-update-dot");
      if (dot) dot.hidden = !on;
      if (window.BroccoliBell && window.BroccoliBell.setUpdateBadge) window.BroccoliBell.setUpdateBadge(on);
      else {
        var bdot = document.getElementById("update-bell-dot");
        if (bdot) bdot.hidden = !on;
      }
      noteUpdateToast(res);
      return res;
    }).catch(function () { return null; });
  }

  window.Broccoli = {
    state: state,
    api: api,
    apiFetch: apiFetch,
    errText: errText,
    showView: showView,
    toast: toast,
    fmtWon: fmtWon,
    fmtDateTime: fmtDateTime,
    fmtRelativeTime: fmtRelativeTime,
    refreshSessionTimes: refreshSessionTimes,
    esc: esc,
    md: md,
    ph: ph,
    fetchUsage: fetchUsage,
    loadUsage: loadUsage,
    openUsageDetail: openUsageDetail,
    loadSettings: loadSettings,
    uiMode: uiMode,
    setTheme: setTheme,
    applyTheme: applyTheme,
    switchThemeWithBubble: switchThemeWithBubble,
    openUpdateModal: openUpdateModal,
    loadSessions: loadSessions,
    loadCronBadge: loadCronBadge,
    loadUpdateBadge: loadUpdateBadge,
    newSession: newSession,
    openSession: openSession,
    refreshAfterRun: refreshAfterRun,
    onboardingFinished: onboardingFinished,
    openOnboarding: openOnboarding,
    loadOnboardingState: loadOnboardingState,
    updateModelPicker: updateModelPicker,
    downloadBlob: downloadBlob,
    chooseFolder: chooseFolder,
    openSearch: openSearch,
    closeSearch: closeSearch
  };

  /* ── 실행 로딩 화면(Splash) ─────────────────────────────
     0초부터 "브로, 콜리"가 한 글자씩 타이핑 → 다 써지면 반대로 언타이핑 → 다시 타이핑을
     본 화면 로딩이 끝날 때까지 반복한다. 준비가 끝나면(hide) 즉시 걷는다. */
  function startSplash() {
    var splash = document.getElementById("splash");
    var typed = document.getElementById("splash-typed");
    if (!splash || !typed) return { ready: Promise.resolve(), hide: function () {} };
    var text = "브로, 콜리";
    var reduce = false;
    try { reduce = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); } catch (err) { reduce = false; }
    var timers = [];
    var stopped = false;
    function later(fn, ms) { timers.push(setTimeout(function () { if (!stopped) fn(); }, ms)); }
    function clearTimers() { timers.forEach(function (t) { clearTimeout(t); }); timers = []; }
    function typeCycle() {
      if (stopped) return;
      splash.classList.remove("is-typed");
      if (reduce) {                       // 움직임 줄이기: 글자 전체 표시 ↔ 비움만 천천히 반복
        typed.textContent = text;
        splash.classList.add("is-typed");
        later(function () { splash.classList.remove("is-typed"); typed.textContent = ""; later(typeCycle, 1100); }, 1500);
        return;
      }
      var i = 0;
      function typeStep() {
        i += 1;
        typed.textContent = text.slice(0, i);
        if (i < text.length) { later(typeStep, 115); return; }
        splash.classList.add("is-typed");
        later(untypeCycle, 700);           // 다 찍은 뒤 잠깐 머묾
      }
      later(typeStep, 140);
    }
    function untypeCycle() {
      if (stopped) return;
      splash.classList.remove("is-typed");
      var j = text.length;
      function untypeStep() {
        j -= 1;
        typed.textContent = text.slice(0, Math.max(0, j));
        if (j > 0) { later(untypeStep, 75); return; }
        later(typeCycle, 420);             // 다 지운 뒤 잠깐 쉬었다가 다시 타이핑
      }
      later(untypeStep, 60);
    }
    typeCycle();

    var hidden = false;
    function hide() {
      if (hidden) return;
      hidden = true;
      stopped = true;
      clearTimers();
      splash.classList.add("is-hidden");
      setTimeout(function () { if (splash.parentNode) splash.parentNode.removeChild(splash); }, 340);
    }
    return { ready: Promise.resolve(), hide: hide };
  }

  function pollPendingNav() { applyPendingNav(); }

  document.addEventListener("DOMContentLoaded", function () {
    var splash = startSplash();
    bind();
    bindSearch();
    checkHealth();
    loadUsage();
    Promise.all([loadSettings(), loadOnboardingState()]).then(function () {
      return loadSessions();
    }).then(function () {
      loadCronBadge();
      setInterval(loadCronBadge, 60000);  // 예약 결과 안 읽음 배지 — 1분마다 가볍게 갱신(M3-5)
      setInterval(refreshSessionTimes, 30000);  // 대화 목록 상대 시간(방금/N분/N시간/N일/M/D) 30초마다 자동 갱신
      document.addEventListener("visibilitychange", function () { if (!document.hidden) refreshSessionTimes(); });
      loadUpdateBadge();                  // 새 버전 배지(M3-7) — 시작 때 + 10분마다(서버도 10분 주기로 확인)
      setInterval(loadUpdateBadge, 600000);
      window.addEventListener("focus", loadUpdateBadge);
      document.addEventListener("visibilitychange", function () { if (!document.hidden) loadUpdateBadge(); });
      var parsed = parseHash();
      showView(parsed.view, parsed.param);
      pollPendingNav();
      setInterval(pollPendingNav, 1200);
      /* v0.5.3: 창 포커스·화면/대화방 전환·10초 하트비트로 '보고 있는 곳'을 알린다(불필요한 윈도우 토스트 방지) */
      reportPresence();
      setInterval(reportPresence, 10000);
      window.addEventListener("focus", reportPresence);
      window.addEventListener("blur", reportPresence);
      document.addEventListener("visibilitychange", reportPresence);
      var skipped = false;
      try { skipped = sessionStorage.getItem("broccoli.onboarding.skipped") === "1"; } catch (err) { skipped = false; }
      var openOnboarding = state.token && state.onboarding && !state.onboarding.done && !skipped && window.BroccoliOnboarding;
      // 본 화면 준비가 끝난 즉시 로딩 화면을 걷고, 그다음 온보딩을 연다.
      splash.ready.then(function () {
        splash.hide();
        /* 네이티브 스플래시 오버레이도 같은 타이밍에 걷어 본 화면으로 자연스럽게 전환 */
        callPywebviewApi("app_ready", []);
        if (openOnboarding) window.BroccoliOnboarding.open();
      });
    });
  });
  window.addEventListener("hashchange", function () {
    var parsed = parseHash();
    if (parsed.view !== state.view || parsed.param !== state.viewParam) showView(parsed.view, parsed.param);
  });
})();
