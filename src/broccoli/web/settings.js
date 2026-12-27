/* 설정 화면 — 사용량 상세 · AI 연결(공급자 6종·키·모델·연결 테스트) · 동작(승인·폴더·테마) · 지금 이 앱.
 * 데이터: GET /api/usage?range=today|month, GET/PUT /api/settings, /api/providers/* (§9.2).
 * 키 원문은 서버가 절대 돌려주지 않는다(has_key·last4 만) — 화면도 다시 채우지 않는다. */
window.BroccoliViews = window.BroccoliViews || {};

(function () {
  "use strict";

  var cache = { snapshot: null, provider: null, models: [], modelsProvider: null, test: null, busy: "" };
  var quickCache = { items: [], editingId: null, loaded: false };  /* M4-2: 자주 쓰는 프롬프트 */

  function errText(err, fallback) {
    var H = window.Broccoli || {};
    if (typeof H.errText === "function") return H.errText(err, fallback);
    try { if (window.console && console.error) console.error("[broccoli]", err); } catch (e) { /* ignore */ }
    return fallback || "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.";
  }

  function fmtNum(value) { return (Number(value) || 0).toLocaleString("ko-KR"); }
  function setText(root, selector, text) { var el = root.querySelector(selector); if (el) el.textContent = text; }
  function Vault() { return window.BroccoliVault || {}; }
  function stripModels(id) {
    return Vault().stripModelsPrefix ? Vault().stripModelsPrefix(id) : String(id == null ? "" : id).replace(/^models\//, "");
  }
  function modelOptionText(id) {
    var clean = stripModels(id);
    var tag = Vault().modelTag ? Vault().modelTag(clean) : "";
    return tag ? clean + " · " + tag : clean;
  }

  function tokenTotal(block) {
    return (Number(block.prompt_tokens) || 0) + (Number(block.completion_tokens) || 0);
  }

  function reload(root) {
    return window.Broccoli.loadSettings().then(function (snap) {
      cache.snapshot = snap;
      paintAi(root, snap);
      paintBehavior(root, snap);
      paintSafety(root, snap);
      paintM34(root, snap);
      paintM37(root, snap);
      paintM37b(root, snap);
      paintBrowser(root, snap);
      renderDevExtra(root, snap);
      applyUiMode(root, currentUiMode());
      return snap;
    });
  }

  /* ── 사용량 상세 ──────────────────────────────────────── */
  function paintUsageDetail(root, todayRange, monthRange) {
    var H = window.Broccoli || {};
    var esc = H.esc || function (s) { return String(s == null ? "" : s); };
    var fmtWon = H.fmtWon || function (v) { return "₩" + (Number(v) || 0); };

    var today = todayRange.today || {};
    var month = monthRange.month || {};
    var budget = monthRange.budget || {};
    var cap = Number(budget.monthly_cap_krw) || 0;
    var rate = Number(budget.usd_krw_rate) || 0;
    var pct = Math.round(Number(budget.used_pct) || 0);

    /* v0.6.4: 캐시 적중 토큰이 있을 때만 가볍게 표시(없으면 생략) */
    function cacheHitText(block) {
      var read = Number(block && block.cache_read_tokens) || 0;
      if (read <= 0) return "";
      var prompt = Number(block.prompt_tokens) || 0;
      var write = Number(block.cache_write_tokens) || 0;
      var total = write > 0 ? (prompt + read + write) : Math.max(prompt, read);
      var rate = total > 0 ? Math.round(read / total * 100) : 0;
      return "캐시 적중 " + fmtNum(read) + (rate > 0 ? " (" + rate + "%)" : "");
    }

    setText(root, "#usage-today-cost", fmtWon(today.cost_krw));
    var todayDetail = "호출 " + fmtNum(today.calls) + "회 · 토큰 " + fmtNum(tokenTotal(today));
    var todayCache = cacheHitText(today);
    if (todayCache) todayDetail += " · " + todayCache;
    setText(root, "#usage-today-detail", todayDetail);

    setText(root, "#usage-month-cost", fmtWon(month.cost_krw));
    var monthDetail = "호출 " + fmtNum(month.calls) + "회 · 토큰 " + fmtNum(tokenTotal(month));
    var monthCache = cacheHitText(month);
    if (monthCache) monthDetail += " · " + monthCache;
    if (cap) monthDetail += " · 한도 " + fmtWon(cap) + "의 " + pct + "%";
    setText(root, "#usage-month-detail", monthDetail);

    function modelLabel(raw) {
      var text = String(raw || "");
      if (window.BroccoliVault && typeof window.BroccoliVault.stripModelsPrefix === "function") {
        text = window.BroccoliVault.stripModelsPrefix(text);
      } else if (text.indexOf("models/") === 0) {
        text = text.slice("models/".length);
      }
      return text;
    }
    var wrap = root.querySelector("#usage-table-wrap");
    if (wrap) {
      var monthRows = monthRange.by_model || [];
      if (!monthRows.length) {
        wrap.innerHTML = '<div class="usage-empty">아직 사용 기록이 없어요. 대화를 시작하면 모델별 호출 수와 비용이 여기에 쌓입니다.</div>';
      } else {
        var todayByModel = {};
        (todayRange.by_model || []).forEach(function (row) { todayByModel[modelLabel(row.model)] = row; });
        var html = [
          '<table class="usage-table">',
          '<thead><tr>',
          '<th scope="col">모델</th>',
          '<th scope="col">오늘</th>',
          '<th scope="col">이번 달</th>',
          '<th scope="col">토큰 (입력 / 출력)</th>',
          '</tr></thead><tbody>'
        ];
        monthRows.forEach(function (row) {
          var label = modelLabel(row.model);
          var todayRow = todayByModel[label] || {};
          var rowCache = cacheHitText(row);
          html.push(
            '<tr>' +
            '<td class="model">' + esc(label) + '</td>' +
            '<td>' + fmtNum(todayRow.calls) + '회 · ' + fmtWon(todayRow.cost_krw) + '</td>' +
            '<td>' + fmtNum(row.calls) + '회 · ' + fmtWon(row.cost_krw) + '</td>' +
            '<td>' + fmtNum(row.prompt_tokens) + ' / ' + fmtNum(row.completion_tokens) +
            (rowCache ? '<span class="usage-cache">' + esc(rowCache) + '</span>' : '') + '</td>' +
            '</tr>'
          );
        });
        html.push('</tbody></table>');
        wrap.innerHTML = html.join("");
      }
    }

    var foot = root.querySelector("#usage-foot");
    if (foot) {
      var parts = ["비용은 공급자 단가로 계산한 추정값입니다."];
      if (rate) parts.push("원화는 1달러 = " + fmtWon(rate) + " 기준.");
      if (!cap) parts.push("이번 달 한도가 설정되지 않았습니다.");
      parts.push("단가를 모르는 모델은 토큰 수만 셉니다. 로컬 LLM은 항상 ₩0입니다.");
      foot.textContent = parts.join(" ");
    }
  }

  function loadUsageDetail(root) {
    var H = window.Broccoli || {};
    if (typeof H.fetchUsage !== "function") return;
    Promise.all([H.fetchUsage("today"), H.fetchUsage("month")])
      .then(function (pair) { paintUsageDetail(root, pair[0], pair[1]); })
      .catch(function () {
        var wrap = root.querySelector("#usage-table-wrap");
        if (wrap) wrap.innerHTML = '<div class="usage-empty">사용 기록을 불러오지 못했어요. 앱을 다시 실행해 주세요.</div>';
      });
  }

  /* ── AI 연결 ──────────────────────────────────────────── */
  function paintAi(root, snap) {
    var H = window.Broccoli;
    var box = root.querySelector("#ai-section");
    if (!box) return;
    var S = (snap && snap.settings) || {};
    var providers = (snap && snap.providers) || [];
    var activeId = S["llm.provider"] || "gemini";
    if (!cache.provider || !providers.some(function (p) { return p.id === cache.provider; })) cache.provider = activeId;
    var def = providers.filter(function (p) { return p.id === cache.provider; })[0] || providers[0];
    if (!def) { box.innerHTML = '<p class="meta-line">공급자 정보를 불러오지 못했어요.</p>'; return; }

    var primary = S["llm.primary_model"];
    var fallback = S["llm.fallback_model"];  /* 옛 단일 폴백(하위 호환) */
    var primaryModel = primary && typeof primary === "object" ? primary.model : (typeof primary === "string" ? primary : "");
    var primaryProvider = primary && typeof primary === "object" ? (primary.provider || activeId) : activeId;
    /* M3-4 D2: 폴백 목록(llm.fallback_models) 우선 — 없으면 옛 단일 값 한 개 */
    var fbList = Array.isArray(S["llm.fallback_models"])
      ? S["llm.fallback_models"].filter(function (x) { return x && typeof x === "object" && x.model; })
      : (fallback ? [fallback] : []);
    var fallbackModel = fbList.length ? String(fbList[0].model || "") : "";
    var fallbackProvider = fbList.length ? String(fbList[0].provider || def.id) : def.id;
    var aux = S["llm.aux_model"];
    var auxModel = aux && typeof aux === "object" ? aux.model : "";
    var auxProvider = aux && typeof aux === "object" ? (aux.provider || def.id) : def.id;
    var models = (cache.modelsProvider === def.id && cache.models) ? cache.models : [];
    var modelIds = models.map(function (m) { return stripModels(m.id); }).filter(Boolean);
    var test = cache.test && cache.test.provider === def.id ? cache.test.result : null;

    var cards = providers.map(function (p) {
      var active = p.id === def.id ? " active" : "";
      var keyState = p.has_key ? "키 저장됨 ••••" + (p.last4 || "") : (p.needs_key ? "키 없음" : "키 필요 없음");
      var badges = p.id === "gemini"
        ? '<span class="provider-badges"><span class="provider-badge recommended">처음이면 이걸 추천해요</span><span class="provider-badge free">카드 없이 무료 · 1분 완료</span></span>'
        : "";
      return '<button class="provider-card' + active + (p.has_key ? " has-key" : "") + (p.id === "gemini" ? " is-recommended" : "") + '" type="button" data-provider="' + H.esc(p.id) + '">' +
        badges +
        '<span class="p-name">' + H.esc(p.name) + '</span>' +
        '<span class="p-state">' + H.esc(keyState) + '</span>' +
        '</button>';
    }).join("");

    var html = [];
    html.push('<div class="section-head-row"><span class="field-hint">AI 회사에서 받은 API 키로 연결해요. 발급 방법이 궁금하면 물음표 버튼을 눌러 보세요.</span>' +
      '<button class="btn small help-btn" type="button" id="ai-help-btn" aria-label="API 키 도움말">? API 키 도움말</button></div>');
    html.push('<div class="provider-grid" role="group" aria-label="AI 공급자 선택">' + cards + '</div>');
    if (def.id === "gemini" && window.BroccoliGeminiWizard) {
      html.push('<div class="panel gq-quick" id="ai-gemini-quick">' +
        '<div class="gq-quick-text"><strong>Google Gemini로 1분 만에 시작</strong>' +
        '<p>카드 등록 없이 무료로 쓸 수 있어요. [1분 시작]을 누르면 키 만들기부터 연결·기본 모델 설정까지 안내해 드려요.</p></div>' +
        '<div class="gq-quick-actions"><button class="btn primary" type="button" id="ai-gemini-quick-go">Google Gemini로 1분 시작</button>' +
        '<button class="btn ghost" type="button" id="ai-gemini-quick-manual">이미 키가 있어요 — 직접 붙여넣기</button></div></div>');
    }
    html.push('<div class="panel">');
    html.push('<div class="panel-title">' + H.esc(def.name) + '</div>');
    if (def.hint) html.push('<p class="field-hint" style="margin-bottom:10px">' + H.esc(def.hint) + '</p>');

    if (def.needs_key) {
      html.push('<div class="field"><label for="ai-key">API 키' + (def.has_key ? ' <span class="badge on">저장됨 ••••' + H.esc(def.last4 || "") + '</span>' : '') + '</label>' +
        '<div class="field-row"><input class="input" id="ai-key" type="password" autocomplete="off" spellcheck="false" placeholder="API 키를 붙여넣으세요" />' +
        '<button class="btn primary" id="ai-key-save" type="button">키 저장</button>' +
        (def.has_key ? '<button class="btn danger" id="ai-key-del" type="button" data-hold="1">삭제</button>' : '') + '</div>' +
        '<p class="field-hint" id="ai-key-status" role="status" aria-live="polite"></p>' +
        '<p class="field-hint">API 키는 저장 후 화면에 다시 표시하지 않아요. 이 PC에만 암호화 저장합니다.</p></div>');
    }

    html.push('<div class="field"><label for="ai-base">서버 주소 (OpenAI 호환)</label>' +
      '<div class="field-row"><input class="input mono" id="ai-base" type="text" spellcheck="false" value="' + H.esc(def.base_url || def.base_url_default || "") + '" placeholder="' + H.esc(def.base_url_default || "https://…") + '" />' +
      '<button class="btn" id="ai-base-save" type="button">주소 저장</button></div></div>');

    html.push('<div class="field-row" style="margin-bottom:10px"><button class="btn" id="ai-test" type="button">' + H.ph("plugs-connected") + ' 연결 테스트</button>' +
      (test ? '<span class="meta-line ' + (test.ok ? "ok-text" : "err-text") + '">' + H.esc(test.message || "") + (test.ok ? " (" + fmtNum(test.latency_ms) + "ms)" : "") + '</span>' : '') + '</div>');

    html.push('<div class="field"><label for="ai-model-primary">1순위 모델</label><div class="field-row">' +
      '<select class="input" id="ai-model-primary">' +
      '<option value="">(모델을 고르세요)</option>' +
      (primaryModel && modelIds.indexOf(stripModels(primaryModel)) < 0 ? '<option value="' + H.esc(stripModels(primaryModel)) + '" selected>' + H.esc(modelOptionText(primaryModel)) + ' (현재)</option>' : '') +
      modelIds.map(function (id) {
        var sel = (stripModels(primaryModel) === id && primaryProvider === def.id) ? " selected" : "";
        return '<option value="' + H.esc(id) + '"' + sel + '>' + H.esc(modelOptionText(id)) + '</option>';
      }).join("") +
      '</select><button class="btn" id="ai-models-load" type="button">' + H.ph("arrows-clockwise") + ' 모델 목록</button></div>' +
      '<p class="field-hint">목록은 공급자 /models 에서 받아 옵니다. 없으면 아래에 직접 입력해도 돼요.</p></div>');

    html.push('<p class="field-hint">폴백 모델(2·3순위)과 보조 모델은 설정 › 모델·도구(개발자 모드)에서 한 곳에 모아 정해요.</p>');

    html.push('<div class="field"><label for="ai-model-manual">모델 ID 직접 입력</label><div class="field-row">' +
      '<input class="input mono" id="ai-model-manual" type="text" spellcheck="false" placeholder="예: anthropic/claude-haiku-5-5" />' +
      '<button class="btn" id="ai-model-manual-set" type="button">이 모델을 1순위로</button></div></div>');

    html.push('<p class="meta-line">1순위: <strong>' + H.esc(primaryModel ? (primaryProvider + " / " + stripModels(primaryModel)) : "아직 없음") + '</strong></p>');
    html.push('</div>');
    box.innerHTML = html.join("");

    /* 이벤트 */
    var aiHelpBtn = box.querySelector("#ai-help-btn");
    if (aiHelpBtn) aiHelpBtn.addEventListener("click", function () {
      if (typeof H.openApiHelp === "function") H.openApiHelp(def.id);
    });
    var gqGo = box.querySelector("#ai-gemini-quick-go");
    if (gqGo) gqGo.addEventListener("click", function () {
      /* v0.6.0: 1분 시작(무료 경로) → quick-setup mode:'free' */
      window.BroccoliGeminiWizard.open({ manual: false, mode: "free", onDone: function () { return reload(root); } });
    });
    var gqManual = box.querySelector("#ai-gemini-quick-manual");
    if (gqManual) gqManual.addEventListener("click", function () {
      /* 이미 키가 있어요(직접 붙여넣기) → 고성능(full) 기본 모델 */
      window.BroccoliGeminiWizard.open({ manual: true, mode: "full", onDone: function () { return reload(root); } });
    });
    box.querySelectorAll("[data-provider]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var pid = btn.getAttribute("data-provider");
        if (pid === def.id) return;
        H.api("/api/settings", { method: "PUT", body: { "llm.provider": pid } }).then(function (s) {
          cache.snapshot = s; cache.provider = pid; cache.test = null; cache.models = []; cache.modelsProvider = null;
          paintAi(root, s); loadModels(root, pid, false);
        }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      });
    });

    var keyInput = box.querySelector("#ai-key");
    var keySave = box.querySelector("#ai-key-save");
    if (keySave) keySave.addEventListener("click", function () {
      var value = (keyInput.value || "").trim();
      if (value.length < 8) { H.toast("API 키가 너무 짧아요. 다시 확인해 주세요."); if (Vault().shake) Vault().shake(keyInput); keyInput.focus(); return; }
      keySave.disabled = true;
      Vault().setButtonState(keySave, "확인 중…");
      var keyLen = value.length;
      var payload = { api_key: value };
      /* v0.6.0: Gemini 키를 새로 저장/교체할 때 기본 모델을 최신 비-lite flash(고성능)로 맞춘다.
         단, 다른 공급자를 메인으로 쓰는 중에 Gemini 키만 추가하는 경우엔 메인을 뺏지 않는다. */
      if (def.id === "gemini" && (!def.has_key || primaryProvider === "gemini" || !primaryModel)) payload.set_default = true;
      value = "";
      H.api("/api/providers/" + encodeURIComponent(def.id) + "/key", { method: "POST", body: payload }).then(function (res) {
        keyInput.value = "";
        /* 평문 즉시 제거 후 스크램블 잠금 + 체크마크 드로우 */
        if (Vault().scrambleLock) {
          var statusEl = box.querySelector("#ai-key-status");
          return Promise.resolve(Vault().scrambleLock(keyInput, { length: keyLen, messageHost: statusEl })).then(function () { return res; });
        }
        return res;
      }).then(function (res) {
        H.toast(res && res.default_model_set ? "키를 안전하게 저장하고 기본 모델을 맞췄어요" : "키를 안전하게 저장했어요");
        /* v0.6.0 파트 B: 저장 → 확인 중 → 완료 텍스트 스왑(200ms) 뒤 목록 갱신 */
        return Promise.resolve(Vault().setButtonState(keySave, "완료")).then(function () { return reload(root); });
      }).catch(function (err) { keySave.disabled = false; Vault().setButtonState(keySave, "키 저장"); if (Vault().shake) Vault().shake(keyInput); H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });
    var keyDel = box.querySelector("#ai-key-del");
    if (keyDel) {
      var doDeleteKey = function () {
        H.api("/api/providers/" + encodeURIComponent(def.id) + "/key", { method: "DELETE" }).then(function () {
          H.toast("키를 지웠어요");
          return reload(root);
        }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      };
      if (Vault().holdButton) {
        /* v0.6.1: 위험 버튼 — 2.0초 길게 누르면 게이지가 가득 차야 삭제(중간에 떼면 안내) */
        Vault().holdButton(keyDel, {
          ariaLabel: "저장된 API 키 삭제: 2초 길게 누르기",
          hint: "2초 길게 누르면 저장된 API 키를 지워요 (떼면 취소)",
          onConfirm: doDeleteKey
        });
      } else {
        keyDel.addEventListener("click", async function () {
          if (!(await window.BroccoliModal.confirm("저장된 API 키를 지울까요?", { title: "API 키 삭제", confirmText: "삭제" }))) return;
          doDeleteKey();
        });
      }
    }

    var baseSave = box.querySelector("#ai-base-save");
    if (baseSave) baseSave.addEventListener("click", function () {
      var value = (box.querySelector("#ai-base").value || "").trim();
      var body = {};
      body["providers." + def.id + ".base_url"] = value;
      baseSave.disabled = true;
      H.api("/api/settings", { method: "PUT", body: body }).then(function () {
        H.toast("주소를 저장했어요");
        return reload(root);
      }).catch(function (err) { baseSave.disabled = false; H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });

    var testBtn = box.querySelector("#ai-test");
    if (testBtn) testBtn.addEventListener("click", function () {
      if (cache.busy === "test") return;
      cache.busy = "test"; testBtn.disabled = true;
      H.api("/api/providers/" + encodeURIComponent(def.id) + "/test", { method: "POST", body: {} }).then(function (res) {
        cache.test = { provider: def.id, result: res };
        cache.busy = "";
        if (res.ok) { H.toast(res.message || "연결됐어요"); loadModels(root, def.id, false); return; }
        paintAi(root, cache.snapshot || snap);
      }).catch(function (err) {
        cache.busy = ""; cache.test = { provider: def.id, result: { ok: false, message: errText(err, "연결하지 못했어요. 잠시 후 다시 시도해 주세요.") } };
        paintAi(root, cache.snapshot || snap);
      });
    });

    var loadBtn = box.querySelector("#ai-models-load");
    if (loadBtn) loadBtn.addEventListener("click", function () { loadModels(root, def.id, true); });

    var primarySel = box.querySelector("#ai-model-primary");
    if (primarySel) primarySel.addEventListener("change", function () {
      if (!primarySel.value) return;
      H.api("/api/settings", { method: "PUT", body: { "llm.primary_model": { provider: def.id, model: stripModels(primarySel.value) } } }).then(function () {
        H.toast("1순위 모델을 정했어요");
        H.loadUsage();
        return reload(root);
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });
    var manualBtn = box.querySelector("#ai-model-manual-set");
    if (manualBtn) manualBtn.addEventListener("click", function () {
      var value = stripModels((box.querySelector("#ai-model-manual").value || "").trim());
      if (!value) { H.toast("모델 ID를 입력해 주세요"); return; }
      H.api("/api/settings", { method: "PUT", body: { "llm.primary_model": { provider: def.id, model: value } } }).then(function () {
        H.toast("1순위 모델을 정했어요");
        H.loadUsage();
        return reload(root);
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });

    if (models.length === 0 && primaryProvider === def.id && primaryModel) {
      /* 첫 진입 시 모델 목록을 조용히 채워 둔다(캐시가 있으면 즉시) */
    }
  }

  function loadModels(root, pid, refresh) {
    var H = window.Broccoli;
    var loadBtn = root.querySelector("#ai-models-load");
    if (loadBtn) { loadBtn.disabled = true; }
    H.api("/api/providers/" + encodeURIComponent(pid) + "/models" + (refresh ? "?refresh=true" : "")).then(function (res) {
      cache.models = (res && res.models) || [];
      cache.modelsProvider = pid;
      if (!cache.models.length && loadBtn) H.toast("모델 목록이 비어 있어요. 직접 입력해 주세요.");
      paintAi(root, cache.snapshot || H.state.settings);
    }).catch(function (err) {
      cache.models = []; cache.modelsProvider = pid;
      cache.test = { provider: pid, result: { ok: false, message: errText(err, "모델 목록을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.") } };
      paintAi(root, cache.snapshot || H.state.settings);
      if (loadBtn) loadBtn.disabled = false;
    });
  }

  /* ── 동작 ─────────────────────────────────────────────── */
  function paintBehavior(root, snap) {
    var H = window.Broccoli;
    var box = root.querySelector("#behavior-section");
    if (!box) return;
    var S = (snap && snap.settings) || {};
    var mode = S["approval_mode"] || "smart";
    var ttl = Number(S["approval_ttl_s"] || 300);
    var saveMode = S["skill_save_mode"] || "auto";
    var memSaveMode = S["memory_save_mode"] || "auto";
    var theme = S["theme"] || "system";
    var folders = Array.isArray(S["allowed_folders"]) ? S["allowed_folders"] : [];
    var kbEmbedOn = S["kb.embedding_enabled"] === true;
    var kbEmbedModel = S["kb.embedding_model"] || "";
    var allowLocal = !!S["web_fetch_allow_local"];
    var tsOn = S["display.timestamps"] !== false;
    var friendlyOn = S["display.friendly_tool_labels"] !== false;
    var costOn = S["display.show_cost"] === true;
    var delayOn = S["human_delay.enabled"] === true;
    var delayMin = S["human_delay.min_ms"] != null ? S["human_delay.min_ms"] : 800;
    var delayMax = S["human_delay.max_ms"] != null ? S["human_delay.max_ms"] : 2500;
    /* M4-2 S급 잔여 6종 */
    var turnSumOn = S["display.turn_summary"] !== false;
    var groupingOn = S["display.tool_progress_grouping"] !== false;
    var previewLen = S["display.tool_preview_length"] != null ? S["display.tool_preview_length"] : 80;
    var pasteOn = S["display.paste_collapse"] !== false;
    var pasteLines = S["display.paste_collapse_lines"] != null ? S["display.paste_collapse_lines"] : 12;
    var pasteChars = S["display.paste_collapse_chars"] != null ? S["display.paste_collapse_chars"] : 1500;
    var bellOn = S["display.bell_on_complete"] === true;
    var bellVolume = S["display.bell_volume"] != null ? S["display.bell_volume"] : 60;
    var ttlOptions = [60, 180, 300, 600];
    if (ttlOptions.indexOf(ttl) < 0) ttlOptions.push(ttl);
    ttlOptions.sort(function (a, b) { return a - b; });

    function seg(name, options, current) {
      return '<div class="seg" role="group">' + options.map(function (o) {
        return '<button type="button" class="' + (o.value === current ? "active" : "") + '" data-seg="' + name + '" data-value="' + o.value + '">' + o.label + '</button>';
      }).join("") + '</div>';
    }

    var html = [];
    html.push('<div class="panel">');
    html.push('<div class="field"><span class="field-label">언제 물어볼까요?</span>' +
      seg("approval_mode", [{ value: "smart", label: "알아서 하되 되돌리기 어려운 것만 확인(추천)" }, { value: "ask", label: "바꾸는 일은 항상 확인" }, { value: "yolo", label: "확인 없이 알아서 실행" }, { value: "readonly", label: "보기만 하기" }], (mode === "approve" ? "ask" : mode === "autonomy" ? "yolo" : mode)) +
      '<p class="field-hint">추천: 읽기·정리는 바로 하고, 새로 쓰거나 삭제·외부 전송처럼 되돌리기 어려운 일만 먼저 확인해요.<br>' +
      '바꾸는 일은 항상 확인: 파일을 쓰거나 명령을 돌릴 때마다 먼저 여쭤봐요.<br>' +
      '확인 없이 알아서 실행: 묻지 않고 실행해요. 삭제·외부 전송·보호한 파일은 그대로 막혀요. 보기만 하기: 파일을 바꾸거나 명령을 돌리지 않고, 주소·검색어에 긴 내용이나 비밀값을 실어 보내는 요청도 막아요.</p></div>');

    html.push('<div class="field"><label for="set-ttl">확인을 기다리는 시간</label><div class="field-row">' +
      '<select class="input" id="set-ttl" style="max-width:200px">' + ttlOptions.map(function (sec) {
        return '<option value="' + sec + '"' + (sec === ttl ? " selected" : "") + '>' + (sec >= 60 ? (sec / 60) + "분" : sec + "초") + ' (' + sec + '초)</option>';
      }).join("") + '</select><span class="field-hint">시간이 지나면 기다리던 확인을 접고 작업을 취소해요.</span></div></div>');

    html.push('<div class="field"><span class="field-label">스킬 저장 방식</span>' +
      seg("skill_save_mode", [{ value: "auto", label: "자동" }, { value: "ask", label: "물어보고 저장" }], saveMode) +
      '<p class="field-hint">자동이면 대화가 끝난 뒤 스킬을 조용히 저장하고 알려 줘요. 물어보고 저장이면 채팅에 카드를 띄워요.</p></div>');

    html.push('<div class="field"><span class="field-label">기억 저장 방식</span>' +
      seg("memory_save_mode", [{ value: "auto", label: "자동" }, { value: "ask", label: "물어보고 저장" }], memSaveMode) +
      '<p class="field-hint">자동이면 대화가 끝난 뒤 기억 후보를 바로 저장해요. 물어보고 저장이면 채팅 카드에서 고른 항목만 저장해요.</p></div>');

    html.push('<div class="field"><span class="field-label">화면 테마</span>' +
      seg("theme", [{ value: "system", label: "시스템" }, { value: "light", label: "라이트" }, { value: "dark", label: "다크" }], theme) + '</div>');

    html.push('<div class="field"><span class="field-label">허용 폴더</span>' +
      (folders.length
        ? '<div class="list-inline">' + folders.map(function (f) {
          return '<div class="folder-item"><span title="' + H.esc(f) + '">' + H.esc(f) + '</span>' +
            '<button class="icon-btn" type="button" data-folder-del="' + H.esc(f) + '" aria-label="폴더 제거" title="제거">' + H.ph("x") + '</button></div>';
        }).join("") + '</div>'
        : '<p class="field-hint">비어 있으면 사용자 홈 폴더 전체가 허용돼요. 폴더를 좁혀 두면 콜리가 그 밖의 파일을 다룰 수 없어요.</p>') +
      '<div class="field-row" style="flex-wrap:wrap"><input class="input mono" id="set-folder" type="text" spellcheck="false" placeholder="예: C:\\Users\\...\\Downloads" style="flex:1 1 240px" />' +
      '<button class="btn" id="set-folder-browse" type="button">' + H.ph("folder") + ' 폴더 찾기</button>' +
      '<button class="btn" id="set-folder-add" type="button">폴더 추가</button></div></div>');

    html.push('<div class="field" data-mode="dev"><label><input type="checkbox" id="set-allow-local"' + (allowLocal ? " checked" : "") + ' /> 내 PC 안 주소(localhost·사설망)도 웹 읽기 허용</label>' +
      '<p class="field-hint">기본은 꺼짐(SSRF 방지). 켜면 fetch_url 이 내 PC의 로컬 서버도 읽을 수 있어요.</p></div>');
    html.push('<div class="field" data-mode="dev"><span class="field-label">화면 표시</span>' +
      '<label class="card-check"><input type="checkbox" id="set-display-timestamps"' + (tsOn ? " checked" : "") + ' /> 말풍선 옆에 시각 표시 (HH:MM)</label>' +
      '<label class="card-check"><input type="checkbox" id="set-friendly-tools"' + (friendlyOn ? " checked" : "") + ' /> 도구 이름을 한국어로 (fs_read → 파일 읽기)</label>' +
      '<label class="card-check"><input type="checkbox" id="set-display-cost"' + (costOn ? " checked" : "") + ' /> 답변 아래 토큰·예상 비용 표시 (참고용)</label>' +
      '<label class="card-check"><input type="checkbox" id="set-display-turn-summary"' + (turnSumOn ? " checked" : "") + ' /> 답변 아래 턴 요약 표시 (12.4초 · 도구 4단계 …)</label>' +
      '<label class="card-check"><input type="checkbox" id="set-display-grouping"' + (groupingOn ? " checked" : "") + ' /> 도구 실행 단계 칩을 접이식 그룹으로 묶기</label>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:6px">' +
      '<label class="m37-field" style="max-width:240px">도구 인자 미리보기 글자 수 (0=제한 없음, 20~300)<input class="input" id="set-preview-length" type="number" min="0" max="300" step="1" value="' + H.esc(String(previewLen)) + '" /></label>' +
      '<button class="btn" id="set-preview-save" type="button">미리보기 길이 저장</button></div></div>');
    html.push('<div class="field" data-mode="dev"><span class="field-label">긴 붙여넣기 접기</span>' +
      '<label class="card-check"><input type="checkbox" id="set-paste-collapse"' + (pasteOn ? " checked" : "") + ' /> 긴 텍스트를 붙여넣으면 입력창을 접기</label>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:6px">' +
      '<label class="m37-field" style="max-width:180px">줄 수 기준 (4~60)<input class="input" id="set-paste-lines" type="number" min="4" max="60" step="1" value="' + H.esc(String(pasteLines)) + '" /></label>' +
      '<label class="m37-field" style="max-width:200px">글자 수 기준 (200~20000)<input class="input" id="set-paste-chars" type="number" min="200" max="20000" step="100" value="' + H.esc(String(pasteChars)) + '" /></label>' +
      '<button class="btn" id="set-paste-save" type="button">붙여넣기 설정 저장</button></div>' +
      '<p class="field-hint">줄 수나 글자 수 중 먼저 넘으면 입력창을 3줄로 접고 [펼치기] 바를 띄워요. 보내는 내용은 원문 그대로예요.</p></div>');
    /* v0.5.4: 내 자료 화면에 있던 의미 검색(임베딩) 고급 옵션을 개발자 모드 쪽으로 옮겼다. */
    html.push('<div class="field" data-mode="dev"><span class="field-label">내 자료 뜻으로 찾기</span>' +
      '<label class="card-check"><input type="checkbox" id="set-kb-embed"' + (kbEmbedOn ? " checked" : "") + ' /> 뜻으로 찾기 켜기</label>' +
      '<p class="field-hint">켜면 색인할 때 문서 문단 내용이 지금 쓰는 AI 서비스로 보내져 뜻을 비교할 준비를 해요. 끄면 이 PC 안에서 단어만 맞춰 찾아요. 뜻 찾기를 지원하지 않는 모델이면 자동으로 단어 검색만 동작해요.</p>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:8px">' +
      '<input class="input" id="set-kb-embed-model" type="text" maxlength="120" placeholder="뜻 찾기 모델 이름(비우면 지금 쓰는 모델)" value="' + H.esc(kbEmbedModel) + '" style="flex:1 1 240px; max-width:360px" />' +
      '<button class="btn" id="set-kb-embed-save" type="button">' + H.ph("floppy-disk") + ' 뜻 찾기 설정 저장</button></div></div>');
    html.push('<div class="field"><span class="field-label">완료 알림음</span>' +
      '<label class="card-check"><input type="checkbox" id="set-bell-on"' + (bellOn ? " checked" : "") + ' /> 답변이 끝나면 알림음 재생 (기본은 끔)</label>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:6px">' +
      '<label class="m37-field" style="max-width:180px">볼륨 (0~100)<input class="input" id="set-bell-volume" type="number" min="0" max="100" step="5" value="' + H.esc(String(bellVolume)) + '" /></label>' +
      '<button class="btn" id="set-bell-save" type="button">알림음 설정 저장</button>' +
      '<button class="btn" id="set-bell-preview" type="button">미리 듣기</button></div>' +
      '<p class="field-hint">완료된 실행에서만 울려요(실패·취소·예약 실행 제외). 브라우저 규칙상 화면을 한 번 클릭한 뒤부터 소리가 나요.</p></div>');
    html.push('<div class="field" data-mode="dev"><span class="field-label">타이핑 지연 연출</span>' +
      '<label class="card-check"><input type="checkbox" id="set-human-delay"' + (delayOn ? " checked" : "") + ' /> 답을 잠깐 생각한 뒤에 보여 주기 (기본은 끔)</label>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:6px">' +
      '<label class="m37-field" style="max-width:180px">최소 (ms, 0~5000)<input class="input" id="set-delay-min" type="number" min="0" max="5000" step="100" value="' + H.esc(String(delayMin)) + '" /></label>' +
      '<label class="m37-field" style="max-width:180px">최대 (ms, 0~8000)<input class="input" id="set-delay-max" type="number" min="0" max="8000" step="100" value="' + H.esc(String(delayMax)) + '" /></label>' +
      '<button class="btn" id="set-delay-save" type="button">지연 시간 저장</button></div>' +
      '<p class="field-hint">켜면 답이 완성될 때까지 "생각 중" 표시를 유지하고, 최소~최대 사이의 무작위 시간 뒤에 답을 보여 줘요. 실제 처리 속도는 그대로예요.</p></div>');
    html.push('</div>');
    box.innerHTML = html.join("");
    applyUiMode(root, currentUiMode());

    function put(body, message) {
      return H.api("/api/settings", { method: "PUT", body: body }).then(function (s) {
        cache.snapshot = s;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s;  // 채팅 표시 설정 즉시 반영
        if (message) H.toast(message);
        paintBehavior(root, s);
        return s;
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    }

    box.querySelectorAll("[data-seg]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var name = btn.getAttribute("data-seg");
        var value = btn.getAttribute("data-value");
        if (name === "theme") {
          H.setTheme(value).then(function (s) { cache.snapshot = s; paintBehavior(root, s); }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
          return;
        }
        var body = {};
        body[name] = value;
        var toastMsg = name === "skill_save_mode" ? "스킬 저장 방식을 바꿨어요"
          : (name === "memory_save_mode" ? "기억 저장 방식을 바꿨어요" : "물어보는 방식을 바꿨어요");
        put(body, toastMsg);
      });
    });
    var ttlSel = box.querySelector("#set-ttl");
    if (ttlSel) ttlSel.addEventListener("change", function () { put({ approval_ttl_s: Number(ttlSel.value) }, "승인 만료 시간을 바꿨어요"); });

    var folderAdd = box.querySelector("#set-folder-add");
    if (folderAdd) folderAdd.addEventListener("click", function () {
      var input = box.querySelector("#set-folder");
      var value = (input.value || "").trim();
      if (!value) { input.focus(); return; }
      var current = (cache.snapshot && cache.snapshot.settings && cache.snapshot.settings["allowed_folders"]) || [];
      if (current.indexOf(value) >= 0) { H.toast("이미 들어 있는 폴더예요"); return; }
      put({ allowed_folders: current.concat([value]) }, "허용 폴더에 추가했어요");
    });
    /* v0.5.4: 윈도우 폴더 선택 창으로 허용 폴더 경로를 고른다(직접 입력도 그대로 가능). */
    var folderBrowse = box.querySelector("#set-folder-browse");
    if (folderBrowse) folderBrowse.addEventListener("click", function () {
      var input = box.querySelector("#set-folder");
      if (typeof H.chooseFolder !== "function") { H.toast("앱 창에서만 폴더 선택 창을 열 수 있어요 — 경로를 직접 입력해 주세요."); return; }
      H.chooseFolder((input.value || "").trim()).then(function (res) {
        if (res && res.ok && res.path) { input.value = res.path; input.focus(); return; }
        if (res && res.unavailable) H.toast("앱 창에서만 폴더 선택 창을 열 수 있어요 — 경로를 직접 입력해 주세요.");
      });
    });
    /* v0.5.4: 내 자료 의미 검색(임베딩) — 개발자 모드 전용 저장 */
    var kbEmbedSave = box.querySelector("#set-kb-embed-save");
    if (kbEmbedSave) kbEmbedSave.addEventListener("click", function () {
      var on = !!(box.querySelector("#set-kb-embed") && box.querySelector("#set-kb-embed").checked);
      var modelEl = box.querySelector("#set-kb-embed-model");
      put({
        "kb.embedding_enabled": on,
        "kb.embedding_model": ((modelEl && modelEl.value) || "").trim()
      }, on ? "뜻으로 찾기를 켰어요. 다음 [다시 색인]부터 문서 내용을 준비합니다." : "뜻으로 찾기를 껐어요. 이제 단어로만 찾습니다.");
    });
    box.querySelectorAll("[data-folder-del]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = btn.getAttribute("data-folder-del");
        var current = (cache.snapshot && cache.snapshot.settings && cache.snapshot.settings["allowed_folders"]) || [];
        put({ allowed_folders: current.filter(function (x) { return x !== target; }) }, "허용 폴더에서 뺐어요");
      });
    });
    var allow = box.querySelector("#set-allow-local");
    if (allow) allow.addEventListener("change", function () { put({ web_fetch_allow_local: allow.checked }, allow.checked ? "내 PC 주소 읽기를 허용했어요" : "내 PC 주소 읽기를 막았어요"); });

    /* M3-11: 화면 표시 · 타이핑 지연 */
    var tsEl = box.querySelector("#set-display-timestamps");
    if (tsEl) tsEl.addEventListener("change", function () { put({ "display.timestamps": tsEl.checked }, tsEl.checked ? "메시지 시각을 표시해요" : "메시지 시각을 숨겼어요"); });
    var frEl = box.querySelector("#set-friendly-tools");
    if (frEl) frEl.addEventListener("change", function () { put({ "display.friendly_tool_labels": frEl.checked }, frEl.checked ? "도구 이름을 한국어로 보여 줘요" : "도구 이름을 원래대로 보여 줘요"); });
    var coEl = box.querySelector("#set-display-cost");
    if (coEl) coEl.addEventListener("change", function () { put({ "display.show_cost": coEl.checked }, coEl.checked ? "답변 아래 토큰·비용을 표시해요" : "답변 아래 토큰·비용을 숨겼어요"); });
    var hdEl = box.querySelector("#set-human-delay");
    if (hdEl) hdEl.addEventListener("change", function () { put({ "human_delay.enabled": hdEl.checked }, hdEl.checked ? "타이핑 지연 연출을 켰어요" : "타이핑 지연 연출을 껐어요"); });
    var delaySave = box.querySelector("#set-delay-save");
    if (delaySave) delaySave.addEventListener("click", function () {
      put({
        "human_delay.min_ms": Number(box.querySelector("#set-delay-min").value || 0),
        "human_delay.max_ms": Number(box.querySelector("#set-delay-max").value || 0)
      }, "타이핑 지연 시간을 저장했어요");
    });
    /* M4-2 S급 잔여 6종 */
    var turnSumEl = box.querySelector("#set-display-turn-summary");
    if (turnSumEl) turnSumEl.addEventListener("change", function () { put({ "display.turn_summary": turnSumEl.checked }, turnSumEl.checked ? "턴 요약을 표시해요" : "턴 요약을 숨겼어요"); });
    var groupingEl = box.querySelector("#set-display-grouping");
    if (groupingEl) groupingEl.addEventListener("change", function () { put({ "display.tool_progress_grouping": groupingEl.checked }, groupingEl.checked ? "도구 단계를 묶어서 보여 줘요" : "도구 단계를 낱개로 보여 줘요"); });
    var previewSave = box.querySelector("#set-preview-save");
    if (previewSave) previewSave.addEventListener("click", function () {
      put({ "display.tool_preview_length": Number(box.querySelector("#set-preview-length").value || 0) }, "미리보기 길이를 저장했어요");
    });
    var pasteEl = box.querySelector("#set-paste-collapse");
    if (pasteEl) pasteEl.addEventListener("change", function () { put({ "display.paste_collapse": pasteEl.checked }, pasteEl.checked ? "긴 붙여넣기 접기를 켰어요" : "긴 붙여넣기 접기를 껐어요"); });
    var pasteSave = box.querySelector("#set-paste-save");
    if (pasteSave) pasteSave.addEventListener("click", function () {
      put({
        "display.paste_collapse_lines": Number(box.querySelector("#set-paste-lines").value || 12),
        "display.paste_collapse_chars": Number(box.querySelector("#set-paste-chars").value || 1500)
      }, "붙여넣기 접기 기준을 저장했어요");
    });
    var bellEl = box.querySelector("#set-bell-on");
    if (bellEl) bellEl.addEventListener("change", function () { put({ "display.bell_on_complete": bellEl.checked }, bellEl.checked ? "완료 알림음을 켰어요" : "완료 알림음을 껐어요"); });
    var bellSave = box.querySelector("#set-bell-save");
    if (bellSave) bellSave.addEventListener("click", function () {
      put({ "display.bell_volume": Number(box.querySelector("#set-bell-volume").value || 0) }, "알림음 볼륨을 저장했어요");
    });
    var bellPreview = box.querySelector("#set-bell-preview");
    if (bellPreview) bellPreview.addEventListener("click", function () {
      var vol = Number((box.querySelector("#set-bell-volume") || {}).value || 60);
      if (window.BroccoliBell && window.BroccoliBell.preview) window.BroccoliBell.preview(vol);
    });
  }

  /* ── M4-2: 자주 쓰는 프롬프트 단축어 관리 ─────────────────── */
  function renderQuickCommands(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#quick-commands-section");
    if (!box) return;
    function paint() {
      var html = ['<div class="panel">',
        '<p class="field-hint">자주 쓰는 문장을 저장해 두고 채팅 입력창에서 <span class="mono">/이름</span> 으로 불러와요. 선택하면 입력창에 채워지고 자동으로 보내지 않아요.</p>',
        '<div class="qc-list" id="qc-list"></div>',
        '<div class="qc-form" id="qc-form">',
        '  <div class="field-row" style="flex-wrap:wrap">',
        '    <label class="m37-field" style="max-width:200px">이름 (앞에 / 가 붙어요)<input class="input" id="qc-name" maxlength="24" placeholder="번역" autocomplete="off" /></label>',
        '    <label class="m37-field" style="flex:1 1 260px">한 줄 설명 (선택)<input class="input" id="qc-desc" maxlength="80" placeholder="영어로 번역해요" autocomplete="off" /></label>',
        '  </div>',
        '  <label class="m37-field">본문 (입력창에 채워질 문장)<textarea class="input" id="qc-body" maxlength="4000" placeholder="다음 내용을 영어로 자연스럽게 번역해 줘:"></textarea></label>',
        '  <div class="field-row"><button class="btn primary" id="qc-save" type="button">단축어 저장</button>' +
        '<button class="btn" id="qc-cancel" type="button" hidden>편집 취소</button><span class="field-hint" id="qc-msg"></span></div>',
        '</div></div>'].join("");
      box.innerHTML = html;
      var list = box.querySelector("#qc-list");
      if (!quickCache.items.length) {
        list.innerHTML = '<p class="field-hint" style="margin:0 0 8px">저장된 단축어가 없어요. 아래에서 첫 단축어를 추가해 보세요.</p>';
      } else {
        list.innerHTML = quickCache.items.map(function (it) {
          return '<div class="qc-row" data-qc-id="' + it.id + '">' +
            '<div class="qc-row-main"><span class="qc-row-name">/' + H.esc(it.name) + '</span>' +
            '<span class="qc-row-desc">' + H.esc(it.description || "(설명 없음)") + '</span></div>' +
            '<span class="qc-row-meta">사용 ' + (it.use_count || 0) + '회</span>' +
            '<button class="btn small" type="button" data-qc-edit="' + it.id + '">편집</button>' +
            '<button class="btn small danger" type="button" data-qc-del="' + it.id + '">삭제</button></div>';
        }).join("");
      }
      var nameEl = box.querySelector("#qc-name"), descEl = box.querySelector("#qc-desc"), bodyEl = box.querySelector("#qc-body");
      var saveBtn = box.querySelector("#qc-save"), cancelBtn = box.querySelector("#qc-cancel"), msgEl = box.querySelector("#qc-msg");
      function resetForm() {
        quickCache.editingId = null;
        nameEl.value = ""; descEl.value = ""; bodyEl.value = ""; msgEl.textContent = "";
        saveBtn.textContent = "단축어 저장";
        cancelBtn.hidden = true;
      }
      function flash(text, isErr) { msgEl.textContent = text; msgEl.style.color = isErr ? "var(--red)" : "var(--label-2)"; }
      function reloadList() {
        return H.api("/api/quick-commands").then(function (res) {
          quickCache.items = (res && res.items) || [];
          quickCache.loaded = true;
          paint();
        }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      }
      box.querySelectorAll("[data-qc-edit]").forEach(function (b) {
        b.addEventListener("click", function () {
          var id = Number(b.getAttribute("data-qc-edit"));
          var it = quickCache.items.filter(function (x) { return Number(x.id) === id; })[0];
          if (!it) return;
          quickCache.editingId = id;
          nameEl.value = it.name; descEl.value = it.description || ""; bodyEl.value = it.body || "";
          saveBtn.textContent = "수정 저장"; cancelBtn.hidden = false;
          nameEl.focus();
        });
      });
      box.querySelectorAll("[data-qc-del]").forEach(function (b) {
        b.addEventListener("click", async function () {
          var id = Number(b.getAttribute("data-qc-del"));
          var it = quickCache.items.filter(function (x) { return Number(x.id) === id; })[0];
          if (!it) return;
          if (!(await window.BroccoliModal.confirm("단축어 '/" + it.name + "' 를 삭제할까요?", { title: "단축어 삭제", confirmText: "삭제" }))) return;
          H.api("/api/quick-commands/" + id, { method: "DELETE" }).then(function () {
            H.toast("단축어를 삭제했어요");
            if (quickCache.editingId === id) resetForm();
            return reloadList();
          }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
        });
      });
      cancelBtn.addEventListener("click", function () { resetForm(); flash("", false); });
      saveBtn.addEventListener("click", function () {
        var payload = { name: nameEl.value.trim(), description: descEl.value.trim(), body: bodyEl.value };
        if (!payload.name || !payload.body.trim()) { flash("이름과 본문을 입력해 주세요.", true); return; }
        var editing = quickCache.editingId;
        var req = editing
          ? H.api("/api/quick-commands/" + editing, { method: "PUT", body: payload })
          : H.api("/api/quick-commands", { method: "POST", body: payload });
        req.then(function () {
          H.toast(editing ? "단축어를 수정했어요" : "단축어를 저장했어요");
          resetForm();
          return reloadList();
        }).catch(function (err) { flash(errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요."), true); });
      });
    }
    H.api("/api/quick-commands").then(function (res) {
      quickCache.items = (res && res.items) || [];
      quickCache.loaded = true;
      paint();
    }).catch(function (err) {
      box.innerHTML = '<div class="panel"><p class="field-hint">' + H.esc(errText(err, "단축어를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.")) + '</p></div>';
    });
  }

  /* ── 외부 API 키(이름 있는 키) — 스킬의 http_request(key="이름")가 참조 ── */
  function renderKeys(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#keys-section");
    if (!box) return;
    H.api("/api/keys").then(function (res) {
      var keys = (res && res.keys) || [];
      var html = ['<div class="panel">',
        '<p class="field-hint">스킬이 <span class="mono">http_request(key="이름")</span> 으로 외부 서비스를 부를 때 쓰는 열쇠예요. 값은 이 PC에만 암호화 저장되고 다시 화면에 보여 주지 않아요.</p>'];
      if (keys.length) {
        html.push('<div class="list-inline" style="margin:8px 0">' + keys.map(function (k) {
          return '<div class="folder-item"><span class="mono">' + H.esc(k.name) + ' <span class="meta-line">••••' + H.esc(k.last4 || '') + '</span></span>' +
            '<button class="icon-btn" type="button" data-key-del="' + H.esc(k.name) + '" aria-label="키 삭제" title="제거">' + H.ph("x") + '</button></div>';
        }).join("") + '</div>');
      } else {
        html.push('<p class="meta-line" style="margin:8px 0">저장된 외부 API 키가 없어요.</p>');
      }
      html.push('<div class="field-row" style="flex-wrap:wrap">' +
        '<input class="input mono" id="key-name" type="text" maxlength="40" spellcheck="false" placeholder="이름 (예: my_key)" style="max-width:220px" />' +
        '<input class="input" id="key-value" type="password" autocomplete="off" placeholder="키 값 (저장 후 다시 안 보여요)" style="flex:1; min-width:200px" />' +
        '<button class="btn primary" id="key-add" type="button">' + H.ph("key") + ' 저장</button></div>',
        '</div>');
      box.innerHTML = html.join("");

      box.querySelectorAll("[data-key-del]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var name = btn.getAttribute("data-key-del");
          H.api("/api/keys/" + encodeURIComponent(name), { method: "DELETE" }).then(function () {
            H.toast("외부 API 키를 삭제했어요.");
            renderKeys(root);
          }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
        });
      });
      box.querySelector("#key-add").addEventListener("click", function () {
        var name = (box.querySelector("#key-name").value || "").trim();
        var value = box.querySelector("#key-value").value || "";
        if (!name || !value) { H.toast("이름과 키 값을 모두 넣어 주세요."); return; }
        H.api("/api/keys", { method: "POST", body: { name: name, value: value } }).then(function () {
          box.querySelector("#key-value").value = "";
          box.querySelector("#key-name").value = "";
          H.toast("외부 API 키를 저장했어요(이 PC에만 암호화).");
          renderKeys(root);
        }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      });
    }).catch(function (err) {
      /* v0.6.2(B8): 상세 오류는 콘솔에만 남기고 화면에는 고정된 안내를 보여 준다. */
      box.innerHTML = '<div class="panel"><p class="err-text">저장한 외부 열쇠를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.</p></div>';
    });
  }

  /* ── MCP 서버 (M2-8) — 등록한 서버만 실행, 발견된 도구는 기본 꺼짐 ───── */
  function renderMcp(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#mcp-section");
    if (!box) return;

    function load() {
      H.api("/api/mcp/servers").then(function (res) { paint((res && res.servers) || []); })
        .catch(function (err) { box.innerHTML = '<div class="panel"><p class="err-text">' + H.esc(errText(err, "불러오지 못했어요. 잠시 후 다시 시도해 주세요.")) + '</p></div>'; });
    }

    function paint(servers) {
      var html = ['<div class="panel">',
        '<p class="field-hint">콜리가 쓸 외부 도구 서버(MCP)를 등록합니다. <strong>등록한 서버만 실행</strong>하고, 발견된 도구는 <strong>기본 꺼짐</strong>이에요. 켠 도구만 콜리가 쓸 수 있고, 등급을 <strong>읽기 자동</strong> 또는 <strong>쓰기 승인</strong>으로 정합니다.</p>',
        '<div class="field-row" style="flex-wrap:wrap; margin-top:8px">',
        '<input class="input mono" id="mcp-alias" type="text" maxlength="20" spellcheck="false" placeholder="별칭 (예: notes)" style="max-width:160px" />',
        '<select class="input" id="mcp-transport" style="max-width:170px"><option value="stdio">stdio (명령 실행)</option><option value="http">http (Streamable)</option></select>',
        '</div>',
        '<div class="field-row" id="mcp-stdio-row" style="flex-wrap:wrap; margin-top:6px">',
        '<input class="input mono" id="mcp-command" type="text" spellcheck="false" placeholder="명령 (예: uv)" style="max-width:180px" />',
        '<input class="input mono" id="mcp-args" type="text" spellcheck="false" placeholder="인자 (예: run python server.py)" style="flex:1; min-width:220px" />',
        '</div>',
        '<div class="field-row" id="mcp-http-row" style="margin-top:6px" hidden>',
        '<input class="input mono" id="mcp-url" type="text" spellcheck="false" placeholder="주소 (예: http://127.0.0.1:9000/mcp)" style="flex:1" />',
        '</div>',
        '<div class="field-row" style="margin-top:8px"><button class="btn primary" id="mcp-add" type="button">' + H.ph("plus") + ' 서버 추가</button>',
        '<span class="meta-line" id="mcp-add-msg" role="status"></span></div>',
        '</div>'];

      if (!servers.length) {
        html.push('<div class="panel"><p class="meta-line">등록된 MCP 서버가 없어요.</p></div>');
      }
      servers.forEach(function (s) {
        var statusText = s.status === "ok" ? "연결됨" : (s.status === "error" ? "연결 실패" : "확인 전");
        var cmd = s.transport === "http" ? s.url : [s.command].concat(s.args || []).join(" ");
        html.push('<div class="panel mcp-card" data-mcp-id="' + H.esc(s.id) + '">');
        html.push('<div class="mcp-head"><strong class="mono">' + H.esc(s.alias) + '</strong>' +
          '<span class="badge' + (s.status === "ok" ? " on" : "") + '">' + statusText + '</span>' +
          (s.enabled ? "" : '<span class="badge">꺼짐</span>') +
          '<span class="mcp-cmd mono" title="' + H.esc(cmd) + '">' + H.esc(s.transport) + ' · ' + H.esc(cmd) + '</span></div>');
        html.push('<div class="field-row" style="flex-wrap:wrap">' +
          '<button class="btn small" type="button" data-mcp-act="test">' + H.ph("plugs-connected") + ' 연결 테스트</button>' +
          '<button class="btn small" type="button" data-mcp-act="toggle">' + (s.enabled ? "서버 끄기" : "서버 켜기") + '</button>' +
          '<button class="btn small ghost" type="button" data-mcp-act="del">삭제</button>' +
          (s.last_checked_at ? '<span class="meta-line">마지막 확인 ' + H.esc(H.fmtDateTime(s.last_checked_at)) + '</span>' : '') +
          '</div>');
        if (s.last_error) html.push('<p class="field-hint err-text">' + H.esc(s.last_error) + '</p>');
        if (s.tools && s.tools.length) {
          html.push('<div class="mcp-tools">');
          s.tools.forEach(function (t) {
            html.push('<div class="mcp-tool">' +
              '<label class="mcp-tool-name"><input type="checkbox" data-mcp-tool="' + H.esc(t.name) + '"' + (t.enabled ? " checked" : "") + ' />' +
              '<span class="mono">' + H.esc(t.full_name) + '</span></label>' +
              '<select class="input mcp-approval" data-mcp-approval="' + H.esc(t.name) + '" aria-label="승인 등급">' +
              '<option value="read"' + (t.approval === "read" ? " selected" : "") + '>읽기 자동</option>' +
              '<option value="write"' + (t.approval === "write" ? " selected" : "") + '>쓰기 승인</option>' +
              '</select>' +
              '<span class="meta-line mcp-tool-desc">' + H.esc(t.description || "") + '</span>' +
              '</div>');
          });
          html.push('</div>');
        } else {
          html.push('<p class="meta-line">아직 발견된 도구가 없어요. [연결 테스트]를 눌러 도구 목록을 불러오세요.</p>');
        }
        html.push('</div>');
      });
      box.innerHTML = html.join("");

      var transport = box.querySelector("#mcp-transport");
      function syncTransport() {
        var isHttp = transport.value === "http";
        box.querySelector("#mcp-stdio-row").hidden = isHttp;
        box.querySelector("#mcp-http-row").hidden = !isHttp;
      }
      transport.addEventListener("change", syncTransport);
      syncTransport();

      var msgEl = box.querySelector("#mcp-add-msg");
      box.querySelector("#mcp-add").addEventListener("click", function () {
        var body = {
          alias: (box.querySelector("#mcp-alias").value || "").trim(),
          transport: transport.value,
          command: (box.querySelector("#mcp-command").value || "").trim(),
          args: (box.querySelector("#mcp-args").value || "").trim(),
          url: (box.querySelector("#mcp-url").value || "").trim()
        };
        if (!body.alias) { H.toast("서버 별칭을 넣어 주세요"); return; }
        msgEl.textContent = "서버를 추가하고 연결을 확인하는 중…";
        H.api("/api/mcp/servers", { method: "POST", body: body }).then(function (res) {
          return H.api("/api/mcp/servers/" + encodeURIComponent(res.server.id) + "/test", { method: "POST" }).then(function (tres) {
            msgEl.textContent = "";
            H.toast(tres.ok ? ("서버를 추가했어요 · 도구 " + tres.count + "개를 찾았어요") : "서버는 추가했지만 연결하지 못했어요");
            load();
          });
        }).catch(function (err) {
          var mcpErr = errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요.");
          msgEl.textContent = mcpErr; H.toast(mcpErr);
        });
      });

      box.querySelectorAll("[data-mcp-id]").forEach(function (card) {
        var id = card.getAttribute("data-mcp-id");
        var base = "/api/mcp/servers/" + encodeURIComponent(id);
        var srv = servers.filter(function (x) { return x.id === id; })[0] || {};
        card.querySelectorAll("[data-mcp-act]").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var act = btn.getAttribute("data-mcp-act");
            if (act === "test") {
              btn.disabled = true;
              H.api(base + "/test", { method: "POST" }).then(function (res) {
                H.toast(res.ok ? ("연결됐어요 · 도구 " + res.count + "개") : ("연결하지 못했어요: " + (res.error || "")));
                load();
              }).catch(function (err) { btn.disabled = false; H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
            } else if (act === "toggle") {
              H.api(base, { method: "PATCH", body: { enabled: !srv.enabled } }).then(function () {
                H.toast(srv.enabled ? "서버를 껐어요(도구도 함께 꺼져요)" : "서버를 켰어요"); load();
              }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
            } else if (act === "del") {
              if (!(await window.BroccoliModal.confirm("이 MCP 서버를 삭제할까요?", { title: "MCP 서버 삭제", confirmText: "삭제" }))) return;
              H.api(base, { method: "DELETE" }).then(function () { H.toast("MCP 서버를 삭제했어요"); load(); })
                .catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
            }
          });
        });
        card.querySelectorAll("[data-mcp-tool]").forEach(function (cb) {
          cb.addEventListener("change", function () {
            var name = cb.getAttribute("data-mcp-tool");
            H.api(base + "/tools/" + encodeURIComponent(name), { method: "PATCH", body: { enabled: cb.checked } })
              .then(function () { H.toast(cb.checked ? "도구를 켰어요 · " + name : "도구를 껐어요 · " + name); load(); })
              .catch(function (err) { cb.checked = !cb.checked; H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
          });
        });
        card.querySelectorAll("[data-mcp-approval]").forEach(function (sel) {
          sel.addEventListener("change", function () {
            var name = sel.getAttribute("data-mcp-approval");
            H.api(base + "/tools/" + encodeURIComponent(name), { method: "PATCH", body: { approval: sel.value } })
              .then(function () { H.toast(sel.value === "read" ? "읽기 자동(승인 없이 실행)" : "쓰기 승인(실행 전에 물어봐요)"); load(); })
              .catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
          });
        });
      });
    }
    load();
  }

  /* ── 백업·복원 (M2-5B) ────────────────────────────────── */
  function renderBackup(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#backup-section");
    if (!box) return;
    box.innerHTML = '<div class="panel">' +
      '<p class="field-hint">전체 백업에는 대화·설정·기억·스킬·성격·암호화된 열쇠 금고가 들어가고, ' +
      '내 자료 색인·체크포인트·휴지통·로그는 빠집니다. 복원 후 내 자료는 [다시 색인]해 주세요. ' +
      '다른 PC에서는 API 키를 다시 입력해야 해요.</p>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:8px">' +
      '<button class="btn primary" type="button" id="backup-save">' + H.ph("download-simple") + ' 전체 백업 저장 (zip)</button>' +
      '<label class="btn" for="backup-file">백업에서 복원…</label>' +
      '<input type="file" id="backup-file" accept=".zip,application/zip" hidden />' +
      '</div>' +
      '<p class="meta-line" id="backup-msg" role="status"></p>' +
      '</div>';

    var saveBtn = box.querySelector("#backup-save");
    var msg = box.querySelector("#backup-msg");
    function setMsg(text, cls) { msg.textContent = text; msg.className = "meta-line" + (cls ? " " + cls : ""); }
    saveBtn.addEventListener("click", function () {
      saveBtn.disabled = true; setMsg("백업을 만드는 중…");
      fetch("/api/backup", { method: "POST", headers: { Authorization: "Bearer " + H.state.token } })
        .then(function (res) {
          if (!res.ok) {
            try { if (window.console && console.error) console.error("[broccoli backup]", res.status); } catch (e) { /* ignore */ }
            throw new Error("백업을 만들지 못했어요. 잠시 후 다시 시도해 주세요.");
          }
          var disp = res.headers.get("Content-Disposition") || "";
          var m = /filename="([^"]+)"/.exec(disp);
          return res.blob().then(function (blob) { H.downloadBlob(blob, m ? m[1] : "broccoli-backup.zip"); });
        })
        .then(function () { saveBtn.disabled = false; setMsg("백업 파일을 저장했어요.", "ok-text"); H.toast("전체 백업을 저장했어요"); })
        .catch(function (err) { saveBtn.disabled = false; setMsg(errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요."), "err-text"); });
    });
    var file = box.querySelector("#backup-file");
    file.addEventListener("change", async function () {
      var f = file.files && file.files[0];
      if (!f) return;
      if (!(await window.BroccoliModal.confirm("이 백업으로 지금 데이터를 바꿀까요? 복원 전 데이터는 자동으로 백업해 둡니다.", { title: "백업 복원", confirmText: "복원" }))) { file.value = ""; return; }
      setMsg("복원하는 중…");
      f.arrayBuffer().then(function (buf) {
        return fetch("/api/backup/restore", {
          method: "POST",
          headers: { Authorization: "Bearer " + H.state.token, "Content-Type": "application/zip" },
          body: buf
        });
      }).then(function (res) {
        return res.json().then(function (data) { return { ok: res.ok, data: data }; });
      }).then(function (r) {
        file.value = "";
        if (!r.ok) {
          setMsg((r.data && r.data.error && r.data.error.message) || "복원하지 못했어요.", "err-text");
          return;
        }
        setMsg("복원했어요. 앱을 다시 시작해 주세요." + (r.data.pre_backup ? " (복원 전 데이터 자동 백업: " + r.data.pre_backup + ")" : ""), "ok-text");
        H.toast("복원 완료 — 앱을 다시 시작해 주세요");
      }).catch(function (err) { file.value = ""; setMsg(errText(err, "복원하지 못했어요. 잠시 후 다시 시도해 주세요."), "err-text"); });
    });
  }

  /* ── 안전·정리 (M3-2) ─────────────────────────────────── */
  var DEFAULT_DENY_RULES = ["rm -rf *", "git push --force*", "shutdown*", "format *", "reg delete *"];

  function setVal(root, selector, prop, value) {
    var el = root.querySelector(selector);
    if (el) el[prop] = value;
  }

  function linesOf(text) {
    return String(text || "").split(/\r?\n/).map(function (x) { return x.trim(); })
      .filter(function (x) { return x.length > 0; });
  }

  function renderSafety(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#safety-section");
    if (!box) return;
    box.innerHTML =
      '<div class="panel">' +
      '<div class="field" data-mode="dev"><span class="field-label">사이트 차단 목록</span>' +
      '<label class="card-check"><input type="checkbox" id="set-block-enabled" /> 차단 목록 켜기</label>' +
      '<textarea class="input mono" id="set-block-domains" rows="3" spellcheck="false" placeholder="한 줄에 도메인 하나. 예: example.com (서브도메인 포함), *.ads.example"></textarea>' +
      '<p class="field-hint">fetch_url 은 막고 web_search 결과에서는 걸러요. 비어 있으면 막는 사이트가 없어요.</p></div>' +

      '<div class="field" data-mode="dev"><label for="set-deny-rules">명령 금지 규칙</label>' +
      '<textarea class="input mono" id="set-deny-rules" rows="4" spellcheck="false" placeholder="한 줄에 하나 (대소문자 무시, * 와일드카드)"></textarea>' +
      '<p class="field-hint">shell_exec 명령이 규칙에 걸리면 승인 모드·자율 모드 모두에서 막아요. 기본 규칙을 모두 지우려면 칸을 비우고 저장하세요.</p></div>' +

      '<div class="field" data-mode="dev"><label for="set-shell-prefixes">자율 모드에서 승인 없이 실행할 명령 접두어</label>' +
      '<textarea class="input mono" id="set-shell-prefixes" rows="3" spellcheck="false" placeholder="한 줄에 하나 (비우면 기본: Get-, dir, ls, echo, whoami, where, python --version, git status …)"></textarea>' +
      '<p class="field-hint">자율 모드에서 첫 단어가 이 접두어로 시작하는 명령은 승인 카드 없이 실행돼요(비우면 기본 목록). ' +
      '파이프(|)로 이은 읽기 전용 명령(예: Get-ChildItem … | Sort-Object … | Format-Table …)과 cmd /c dir · cmd /c ipconfig 같은 Windows 기본 조회 명령은 자율 모드에서 접두어와 상관없이 허용되고, ' +
      '; · && · &gt; 리다이렉트나 Remove-Item·Out-File 같은 쓰기 명령이 섞이면 계속 승인을 물어요.</p></div>' +

      '<div class="field"><span class="field-label">다시 묻지 않기로 기억한 동작</span><div id="set-allow-list"></div>' +
      '<p class="field-hint">확인 카드에서 [다음에도 묻지 않기]를 고른 동작이 여기 쌓여요. [삭제]하면 같은 동작을 다시 물어봐요. ' +
      '"접두어 · gci" 처럼 표시된 항목은 그 단어로 시작하는 읽기 명령을 기억한 것이에요.</p></div>' +

      '<div class="field-row" data-mode="dev" style="flex-wrap:wrap">' +
      '<div class="field" style="flex:1 1 150px"><label for="set-mem-limit">기억 상한(글자)</label>' +
      '<input class="input" id="set-mem-limit" type="number" min="0" max="20000" step="100" />' +
      '<p class="field-hint">MEMORY.md 를 프롬프트에 넣는 최대 글자 수. 0 = 제한 없음.</p></div>' +
      '<div class="field" style="flex:1 1 150px"><label for="set-mem-nudge">기억 넛지 간격(턴)</label>' +
      '<input class="input" id="set-mem-nudge" type="number" min="0" max="100" step="1" />' +
      '<p class="field-hint">사용자 메시지 N번마다 "기억할 것" 안내 한 줄. 0 = 끄기.</p></div>' +
      '</div>' +

      '<div class="field-row" data-mode="dev" style="flex-wrap:wrap">' +
      '<div class="field" style="flex:1 1 170px"><label class="card-check"><input type="checkbox" id="set-prune-on" /> 오래된 대화 자동 정리</label>' +
      '<p class="field-hint">앱을 시작할 때 하루 한 번만 지워요(진행 중인 대화·최근 대화는 남겨요).</p></div>' +
      '<div class="field" style="flex:0 1 130px"><label for="set-prune-days">보관 일수</label>' +
      '<input class="input" id="set-prune-days" type="number" min="1" max="3650" step="1" /></div>' +
      '</div>' +

      '<div class="field-row" style="flex-wrap:wrap">' +
      '<div class="field" style="flex:1 1 160px"><label class="card-check"><input type="checkbox" id="set-phone-mask" /> 전화번호도 가리기</label>' +
      '<p class="field-hint">도구 결과·오류에서 한국 전화번호를 [PHONE] 으로 바꿔요.</p></div>' +
      '<div class="field" data-mode="dev" style="flex:1 1 160px"><label class="card-check"><input type="checkbox" id="set-web-cache" /> 웹 검색 캐시</label>' +
      '<p class="field-hint">같은 검색 결과를 잠시 저장해 두고 다시 써요.</p></div>' +
      '<div class="field" data-mode="dev" style="flex:0 1 110px"><label for="set-cache-ttl">유지(분)</label>' +
      '<input class="input" id="set-cache-ttl" type="number" min="1" max="1440" step="1" /></div>' +
      '</div>' +

      '<div class="field-row" style="flex-wrap:wrap; margin-top:4px">' +
      '<button class="btn primary" type="button" id="safety-save">안전 설정 저장</button>' +
      '<span class="meta-line" id="safety-msg" role="status"></span>' +
      '</div>' +
      '</div>';

    var msg = box.querySelector("#safety-msg");
    function num(selector) {
      var el = box.querySelector(selector);
      return el ? Number(el.value || 0) : 0;
    }
    var save = box.querySelector("#safety-save");
    if (!save) return;
    save.addEventListener("click", function () {
      var body = {
        "security.website_blocklist": {
          enabled: !!box.querySelector("#set-block-enabled").checked,
          domains: linesOf(box.querySelector("#set-block-domains").value)
        },
        "approvals.deny": linesOf(box.querySelector("#set-deny-rules").value),
        "shell_autonomy_prefixes": linesOf(box.querySelector("#set-shell-prefixes").value),
        "memory.memory_char_limit": num("#set-mem-limit"),
        "memory.nudge_interval": num("#set-mem-nudge"),
        "sessions.auto_prune": !!box.querySelector("#set-prune-on").checked,
        "sessions.retention_days": num("#set-prune-days"),
        "security.redact_phone_numbers": !!box.querySelector("#set-phone-mask").checked,
        "web.cache_enabled": !!box.querySelector("#set-web-cache").checked,
        "web.cache_ttl_minutes": num("#set-cache-ttl")
      };
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s) {
        cache.snapshot = s;
        paintSafety(root, s);
        msg.textContent = "저장했어요.";
        msg.className = "meta-line ok-text";
        H.toast("안전·정리 설정을 저장했어요");
      }).catch(function (err) {
        msg.textContent = "저장하지 못했어요. 잠시 후 다시 시도해 주세요.";
        msg.className = "meta-line err-text";
        H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
  }

  /* ── M5-2: 브라우저(브라우저로 일하게 하기) ───────────────── */
  var browserStatusCache = null;

  function loadBrowserStatus(root) {
    if (!window.Broccoli || !window.Broccoli.api) return;
    window.Broccoli.api("/api/browser/status").then(function (st) {
      browserStatusCache = st;
      paintBrowserStatus(root, st);
    }).catch(function () { /* 상태 조회 실패는 화면에 영향 없음 */ });
  }

  function paintBrowserStatus(root, st) {
    var H = window.Broccoli || {};
    var statusEl = root.querySelector("#set-browser-status");
    if (statusEl && st) {
      var installed = st.installed ? String(st.installed).split(/[\\/]/).pop() : null;
      if (!installed) statusEl.textContent = "설치된 Edge/Chrome을 찾지 못했어요";
      else if (st.running) statusEl.textContent = "실행 중 · " + (st.mode === "headless" ? "백그라운드(헤드리스)" : "창 표시") + (st.url ? " · " + st.url : "");
      else statusEl.textContent = "설치됨: " + installed + " · 지금은 꺼져 있음";
    }
    var row = root.querySelector("#settings-browser-status");
    if (row && st) {
      row.textContent = st.installed ? (st.enabled === false ? "꺼짐 (도우미 미사용)" : ("사용 중 · " + String(st.installed).split(/[\\/]/).pop())) : "설치 안 됨";
    }
  }

  function paintBrowser(root, snap) {
    var H = window.Broccoli;
    var box = root.querySelector("#browser-section");
    if (!box) return;
    var S = (snap && snap.settings) || {};
    var enabled = S["browser.enabled"] === undefined ? true : !!S["browser.enabled"];
    var defaultBrowser = S["browser.default_browser"] === "chrome" ? "chrome" : "edge";
    var installedBrowser = browserStatusCache && browserStatusCache.installed
      ? String(browserStatusCache.installed).split(/[\\/]/).pop() : "";
    box.innerHTML =
      '<div class="panel">' +
      '  <div class="field"><span class="field-label">기본 브라우저</span>' +
      '    <div class="field-row" style="flex-wrap:wrap">' +
      '      <div class="seg" role="group" aria-label="기본 브라우저 선택" id="set-default-browser">' +
      '        <button type="button" class="' + (defaultBrowser === "edge" ? "active" : "") + '" data-default-browser="edge">Edge (기본값)</button>' +
      '        <button type="button" class="' + (defaultBrowser === "chrome" ? "active" : "") + '" data-default-browser="chrome">Chrome</button>' +
      '      </div>' +
      (installedBrowser ? '      <span class="meta-line">설치 발견: ' + H.esc(installedBrowser) + '</span>' : '') +
      '    </div>' +
      '    <p class="field-hint">채팅에서 브라우저를 따로 말하지 않으면 이 브라우저로 열어요(“브라우저로 열어줘”). 고른 브라우저가 설치돼 있지 않거나 복구할 수 없이 실패할 때만 나머지 브라우저로 자동으로 넘어가요.</p></div>' +
      '  <div class="field"><label class="card-check"><input type="checkbox" id="set-browser-enabled"' + (enabled ? " checked" : "") + ' /> 브라우저로 일하게 하기</label>' +
      '  <p class="field-hint">브로콜리가 이 PC의 Edge나 Chrome을 따로 열어서 페이지를 읽고 버튼을 눌러요. 로그인처럼 직접 해야 할 때만 창을 보여 줘요. 끄면 브라우저로 하는 일을 하지 않아요.</p></div>' +
      '  <div class="field"><span class="field-label">브라우저 상태</span><span class="meta-line" id="set-browser-status">확인 중…</span></div>' +
      '  <div class="field"><button class="btn small" type="button" id="btn-browser-reset">브라우저 세션 초기화</button>' +
      '  <p class="field-hint">브로콜리 전용 프로필의 쿠키·로그인 세션·캐시와, 보안 로그인 카드로 저장한 사이트 로그인 정보·기억 설정을 한 번에 지워요. 평소 쓰는 개인 브라우저와는 따로예요.</p></div>' +
      '</div>';
    box.querySelectorAll("[data-default-browser]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var kind = btn.getAttribute("data-default-browser");
        if (kind === defaultBrowser) return;
        H.api("/api/settings", { method: "PUT", body: { "browser.default_browser": kind } }).then(function (s) {
          cache.snapshot = s;
          if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s;
          H.toast(kind === "chrome" ? "기본 브라우저를 Chrome으로 바꿨어요" : "기본 브라우저를 Edge로 바꿨어요");
          paintBrowser(root, s);
        }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      });
    });
    var chk = box.querySelector("#set-browser-enabled");
    if (chk) chk.addEventListener("change", function () {
      H.api("/api/settings", { method: "PUT", body: { "browser.enabled": chk.checked } }).then(function (s) {
        cache.snapshot = s;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s;
        H.toast(chk.checked ? "브라우저로 일하기를 켰어요" : "브라우저로 일하기를 껐어요");
        loadBrowserStatus(root);
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); chk.checked = !chk.checked; });
    });
    var resetBtn = box.querySelector("#btn-browser-reset");
    if (resetBtn) {
      var doResetBrowser = function () {
        resetBtn.disabled = true;
        H.api("/api/browser/reset", { method: "POST" }).then(function (res) {
          H.toast(res && res.ok ? "브라우저 세션을 초기화했어요" : "지울 브라우저 세션이 없었어요");
          resetBtn.disabled = false;
          loadBrowserStatus(root);
        }).catch(function (err) { resetBtn.disabled = false; H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      };
      if (Vault().holdButton) {
        /* v0.6.1: 위험(초기화) 버튼도 2초 길게 눌러 게이지가 차야 실행 */
        Vault().holdButton(resetBtn, {
          ariaLabel: "브라우저 세션 초기화 — 2초 길게 누르기",
          hint: "2초 길게 누르면 브라우저 세션을 초기화해요 (떼면 취소)",
          onConfirm: doResetBrowser
        });
      } else {
        resetBtn.addEventListener("click", async function () {
          if (!(await window.BroccoliModal.confirm("브로콜리 전용 브라우저의 쿠키·로그인 세션·캐시와 저장한 사이트 로그인 정보를 모두 지울까요?", { title: "브라우저 세션 초기화", confirmText: "초기화" }))) return;
          doResetBrowser();
        });
      }
    }
    if (browserStatusCache) paintBrowserStatus(root, browserStatusCache);
    loadBrowserStatus(root);
  }

  function paintSafety(root, snap) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#safety-section");
    if (!box || !box.querySelector("#safety-save")) return;
    var S = (snap && snap.settings) || {};
    var block = (S["security.website_blocklist"] && typeof S["security.website_blocklist"] === "object")
      ? S["security.website_blocklist"] : { enabled: true, domains: [] };
    var domains = Array.isArray(block.domains) ? block.domains : [];
    var deny = Array.isArray(S["approvals.deny"]) ? S["approvals.deny"] : DEFAULT_DENY_RULES;
    var always = Array.isArray(S["command_allowlist"]) ? S["command_allowlist"] : [];
    setVal(box, "#set-block-enabled", "checked", block.enabled !== false);
    setVal(box, "#set-block-domains", "value", domains.join("\n"));
    setVal(box, "#set-deny-rules", "value", deny.join("\n"));
    setVal(box, "#set-shell-prefixes", "value", (Array.isArray(S["shell_autonomy_prefixes"]) ? S["shell_autonomy_prefixes"] : []).join("\n"));
    setVal(box, "#set-mem-limit", "value", S["memory.memory_char_limit"] == null ? 2200 : S["memory.memory_char_limit"]);
    setVal(box, "#set-mem-nudge", "value", S["memory.nudge_interval"] == null ? 10 : S["memory.nudge_interval"]);
    setVal(box, "#set-prune-on", "checked", !!S["sessions.auto_prune"]);
    setVal(box, "#set-prune-days", "value", S["sessions.retention_days"] == null ? 90 : S["sessions.retention_days"]);
    setVal(box, "#set-phone-mask", "checked", S["security.redact_phone_numbers"] !== false);
    setVal(box, "#set-web-cache", "checked", S["web.cache_enabled"] !== false);
    setVal(box, "#set-cache-ttl", "value", S["web.cache_ttl_minutes"] == null ? 20 : S["web.cache_ttl_minutes"]);

    var listEl = box.querySelector("#set-allow-list");
    if (!listEl) return;
    if (!always.length) {
      listEl.innerHTML = '<p class="field-hint">아직 다시 묻지 않기로 기억한 동작이 없어요.</p>';
      return;
    }
    function allowLabel(item) {
      var text = String(item || "");
      return text.indexOf("shell_prefix:") === 0 ? "접두어 · " + text.slice("shell_prefix:".length) : text;
    }
    listEl.innerHTML = '<div class="list-inline">' + always.map(function (item) {
      return '<div class="folder-item"><span title="' + H.esc(item) + '">' + H.esc(allowLabel(item)) + '</span>' +
        '<button class="icon-btn" type="button" data-allow-del="' + H.esc(item) + '" aria-label="기억한 동작 삭제" title="삭제">' +
        H.ph("x") + '</button></div>';
    }).join("") + '</div>';
    listEl.querySelectorAll("[data-allow-del]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var target = btn.getAttribute("data-allow-del");
        var current = (cache.snapshot && cache.snapshot.settings && cache.snapshot.settings["command_allowlist"]) || [];
        H.api("/api/settings", {
          method: "PUT",
          body: { command_allowlist: current.filter(function (x) { return x !== target; }) }
        }).then(function (s) {
          cache.snapshot = s;
          paintSafety(root, s);
          H.toast("기억한 동작에서 지웠어요. 이제 같은 동작은 다시 물어봐요");
        }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
      });
    });
  }

  /* ── 모델·도구 (M3-4) — 보조 모델 슬롯 · 폴백 목록 · 폴더 지침 · 외부 스킬 · 시간대 · 상태 진단 ── */
  var AUX_SLOT_LABELS = [["compression", "긴 대화 압축"], ["title", "대화 제목"], ["reflection", "기억·스킬 정리"], ["approval_judge", "승인 판정(스마트)"]];

  function m34ProviderOptions(providers, selectedId) {
    var H = window.Broccoli || {};
    return (providers || []).map(function (p) {
      return '<option value="' + H.esc(p.id) + '"' + (p.id === selectedId ? " selected" : "") + '>' + H.esc(p.name) + '</option>';
    }).join("");
  }

  function renderM34(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#m34-section");
    if (!box) return;
    var slotHtml = AUX_SLOT_LABELS.map(function (pair) {
      var slot = pair[0];
      return '<div class="field" style="flex:1 1 260px; min-width:220px"><label for="m34-slot-' + slot + '">' + H.esc(pair[1]) + '</label>' +
        '<div class="field-row">' +
        '<select class="input" id="m34-slot-' + slot + '" data-slot-provider="' + slot + '" style="flex:0 1 130px" aria-label="' + H.esc(pair[1]) + ' 공급자"></select>' +
        '<input class="input mono" id="m34-slot-' + slot + '-model" data-slot-model="' + slot + '" type="text" spellcheck="false" placeholder="모델 ID (비우면 기본 보조)" />' +
        '</div></div>';
    }).join("");
    var fbHtml = [0, 1, 2].map(function (i) {
      return '<div class="field-row" data-fb-row="' + i + '" style="margin-bottom:6px">' +
        '<select class="input" data-fb-provider aria-label="폴백 ' + (i + 1) + ' 공급자" style="flex:0 1 140px"></select>' +
        '<input class="input mono" data-fb-model type="text" spellcheck="false" placeholder="폴백 ' + (i + 1) + ' 모델 ID (비우면 안 씀)" />' +
        '<button class="btn small" type="button" data-fb-clear="' + i + '">비움</button></div>';
    }).join("");

    box.innerHTML =
      '<div class="panel">' +
      '<div class="field"><label for="m34-aux-provider">기본 보조 모델 (기억·스킬 정리와 긴 대화 요약에 써요)</label>' +
      '<div class="field-row">' +
      '<select class="input" id="m34-aux-provider" style="flex:0 1 160px" aria-label="기본 보조 모델 AI 회사"></select>' +
      '<input class="input mono" id="m34-aux-model" type="text" spellcheck="false" placeholder="모델 ID (비우면 주 모델)" />' +
      '</div><p class="field-hint">비워 두면 정리·요약도 주 모델로 해요. 작업별로 다르게 쓰려면 아래 작업별 보조 모델을 채워 주세요.</p></div>' +
      '<div class="field"><span class="field-label">작업별 보조 모델: 비워 두면 위 기본 보조 모델 → 주 모델 순으로 써요</span>' +
      '<div class="field-row" style="flex-wrap:wrap; align-items:flex-end">' + slotHtml + '</div>' +
      '<label class="card-check"><input type="checkbox" id="m34-title-auto" /> 대화 제목 자동 짓기 (첫 답변이 끝나면 제목 슬롯으로 짧은 제목을 지어요)</label></div>' +

      '<div class="field"><span class="field-label">폴백 모델 목록 (최대 3개 — 위에서부터 차례로 시도)</span>' + fbHtml +
      '<p class="field-hint">1순위 모델이 잠깐 실패하면 이 순서대로 시도해요. 키 오류(auth)는 폴백하지 않아요.</p></div>' +

      '<div class="field" id="m34-chain-box"><span class="field-label">자동 폴백 체인 — 같은 공급자·같은 키의 더 가벼운 모델로 자동 전환 (v0.5.0)</span>' +
      '<label class="card-check"><input type="checkbox" id="m34-auto-fallback" checked /> 무료 사용 한도나 일시 오류가 나면 같은 키의 가벼운 모델로 자동 전환</label>' +
      '<p class="field-hint">일반 모드에서는 조용히 동작하고, 이 화면(개발자 모드)에서만 순서를 확인·조정해요. 키가 등록되지 않은 공급자·모델은 절대 시도하지 않아요.</p>' +
      '<div class="group-label">지금 시도 순서</div><ol class="chain-list" id="m34-chain-now"></ol>' +
      '<div class="group-label">자동 체인 순서 (같은 키 · <span id="m34-chain-prov">-</span>)</div><ol class="chain-list" id="m34-chain"></ol>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:6px">' +
      '<select class="input" id="m34-chain-add-model" style="flex:0 1 260px" aria-label="자동 체인에 추가할 모델"></select>' +
      '<button class="btn small" type="button" id="m34-chain-add">후보 추가</button>' +
      '<button class="btn small" type="button" id="m34-chain-save">체인 저장</button>' +
      '<button class="btn small ghost" type="button" id="m34-chain-reset">자동 규칙으로 되돌리기</button></div>' +
      '<p class="meta-line" id="m34-chain-msg" role="status"></p></div>' +

      '<div class="field"><span class="field-label">프로젝트 지침 파일</span>' +
      '<label class="card-check"><input type="checkbox" id="m34-ctx-enabled" /> 허용 폴더의 AGENTS.md · CLAUDE.md · .broccoli.md 를 프롬프트에 넣기</label>' +
      '<div class="field-row" style="flex-wrap:wrap">' +
      '<div class="field" style="flex:1 1 140px"><label for="m34-ctx-max">글자 상한</label><input class="input" id="m34-ctx-max" type="number" min="0" max="50000" step="500" /></div>' +
      '<div class="field" style="flex:1 1 140px"><label for="m34-ctx-timeout">읽기 타임아웃(초)</label><input class="input" id="m34-ctx-timeout" type="number" min="0.5" max="30" step="0.5" /></div>' +
      '</div><p class="field-hint">허용 폴더 맨 위(루트)의 파일만 읽고 읽기만 해요. 프롬프트에 넣으면 채팅에 "이 폴더 지침을 넣었어요" 안내가 떠요.</p></div>' +

      '<div class="field"><label for="m34-ext-dirs">외부 스킬 폴더 (읽기 전용 · 최대 5개 · 한 줄에 경로 하나)</label>' +
      '<textarea class="input mono" id="m34-ext-dirs" rows="3" spellcheck="false" placeholder="한 줄에 폴더 경로 하나"></textarea>' +
      '<div class="field-row" style="flex-wrap:wrap; align-items:flex-end">' +
      '<div class="field" style="flex:0 1 180px"><label for="m34-desc-limit">스킬 설명 길이(프롬프트)</label><input class="input" id="m34-desc-limit" type="number" min="10" max="200" step="5" /></div>' +
      '</div><p class="field-hint">그 폴더의 *.md 스킬을 목록·프롬프트에 읽기 전용으로 더해요. 앱 스킬과 이름(슬러그)이 같으면 앱 스킬을 써요.</p></div>' +

      '<div class="field-row" style="flex-wrap:wrap; align-items:flex-end">' +
      '<div class="field" style="flex:0 1 200px"><label for="m34-timezone">시간대 (IANA)</label><input class="input mono" id="m34-timezone" type="text" spellcheck="false" placeholder="Asia/Seoul" /></div>' +
      '<div class="field" style="flex:0 1 180px"><label for="m34-live-timeout">실측 타임아웃(초)</label><input class="input" id="m34-live-timeout" type="number" min="1" max="60" step="1" /></div>' +
      '</div>' +

      '<div class="field-row" style="flex-wrap:wrap; margin-top:4px">' +
      '<button class="btn primary" type="button" id="m34-save">모델·도구 설정 저장</button>' +
      '<button class="btn" type="button" id="m34-doctor">' + H.ph("stethoscope") + ' 상태 진단</button>' +
      '<span class="meta-line" id="m34-msg" role="status"></span>' +
      '</div>' +
      '<div id="m34-doctor-out" hidden style="margin-top:8px"></div>' +
      '</div>';

    var msg = box.querySelector("#m34-msg");
    var out = box.querySelector("#m34-doctor-out");
    box.querySelectorAll("[data-fb-clear]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var row = btn.closest("[data-fb-row]");
        var input = row ? row.querySelector("[data-fb-model]") : null;
        if (input) input.value = "";
      });
    });

    box.querySelector("#m34-save").addEventListener("click", function () {
      var body = {
        "title.auto": !!box.querySelector("#m34-title-auto").checked,
        "context_file.enabled": !!box.querySelector("#m34-ctx-enabled").checked,
        "context_file.max_chars": Number(box.querySelector("#m34-ctx-max").value || 0),
        "context_file.read_timeout": Number(box.querySelector("#m34-ctx-timeout").value || 2),
        "skills.external_dirs": linesOf(box.querySelector("#m34-ext-dirs").value),
        "skills.index_desc_limit": Number(box.querySelector("#m34-desc-limit").value || 60),
        "timezone": (box.querySelector("#m34-timezone").value || "").trim(),
        "doctor.live_probe_timeout": Number(box.querySelector("#m34-live-timeout").value || 10)
      };
      var auxPid = box.querySelector("#m34-aux-provider").value;
      var auxModelVal = (box.querySelector("#m34-aux-model").value || "").trim();
      body["llm.aux_model"] = auxModelVal ? { provider: auxPid, model: auxModelVal } : null;
      AUX_SLOT_LABELS.forEach(function (pair) {
        var slot = pair[0];
        var pid = box.querySelector('[data-slot-provider="' + slot + '"]').value;
        var model = (box.querySelector('[data-slot-model="' + slot + '"]').value || "").trim();
        body["auxiliary." + slot] = model ? { provider: pid, model: model } : null;
      });
      var fb = [];
      box.querySelectorAll("[data-fb-row]").forEach(function (row) {
        var pid = row.querySelector("[data-fb-provider]").value;
        var model = (row.querySelector("[data-fb-model]").value || "").trim();
        if (model) fb.push({ provider: pid, model: model });
      });
      body["llm.fallback_models"] = fb;
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s) {
        cache.snapshot = s;
        paintM34(root, s);
        msg.textContent = "저장했어요.";
        msg.className = "meta-line ok-text";
        H.toast("모델·도구 설정을 저장했어요");
      }).catch(function (err) {
        msg.textContent = "저장하지 못했어요. 잠시 후 다시 시도해 주세요.";
        msg.className = "meta-line err-text";
        H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });

    /* v0.5.0 개발자 모드 — 자동 폴백 체인 패널 */
    loadChain(root);
    var chainBox = box.querySelector("#m34-chain-box");
    if (chainBox) chainBox.addEventListener("click", function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute) return;
      var up = t.getAttribute("data-chain-up"), down = t.getAttribute("data-chain-down"), del = t.getAttribute("data-chain-del");
      if (up !== null) { var iu = Number(up); if (iu > 0) { var tmp = chain.list[iu - 1]; chain.list[iu - 1] = chain.list[iu]; chain.list[iu] = tmp; paintChain(root); } }
      else if (down !== null) { var idn = Number(down); if (idn < chain.list.length - 1) { var tmp2 = chain.list[idn + 1]; chain.list[idn + 1] = chain.list[idn]; chain.list[idn] = tmp2; paintChain(root); } }
      else if (del !== null) { chain.list.splice(Number(del), 1); paintChain(root); }
    });
    var chainAdd = box.querySelector("#m34-chain-add");
    if (chainAdd) chainAdd.addEventListener("click", function () {
      var sel = box.querySelector("#m34-chain-add-model");
      var value = sel ? String(sel.value || "") : "";
      if (!value || chain.list.indexOf(value) >= 0) return;
      chain.list.push(value);
      paintChain(root);
    });
    var chainSave = box.querySelector("#m34-chain-save");
    if (chainSave) chainSave.addEventListener("click", function () { saveChain(root); });
    var chainReset = box.querySelector("#m34-chain-reset");
    if (chainReset) chainReset.addEventListener("click", function () {
      var d = chain.data || {};
      var pid = chain.provider || "";
      chain.list = ((d.auto_ladder) || []).slice();
      var body = { "llm.auto_fallback_order": null };
      if (pid) {
        var keep = {};
        var old = d.auto_order || {};
        Object.keys(old).forEach(function (k) { if (k !== pid) keep[k] = old[k]; });
        if (Object.keys(keep).length) body["llm.auto_fallback_order"] = keep;
      }
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s) {
        cache.snapshot = s;
        H.toast("자동 규칙으로 되돌렸어요");
        loadChain(root);
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });

    box.querySelector("#m34-doctor").addEventListener("click", function () {
      var btn = box.querySelector("#m34-doctor");
      btn.disabled = true;
      out.hidden = false;
      out.innerHTML = '<p class="meta-line">진단 중… (공급자 실측은 최대 ' + (box.querySelector("#m34-live-timeout").value || 10) + '초)</p>';
      H.api("/api/doctor?live=1").then(function (res) {
        btn.disabled = false;
        var checks = (res && res.checks) || [];
        out.innerHTML = '<div class="group-label" style="margin-top:0">진단 결과 — ' + (res && res.ok ? "이상 없음" : "확인 필요") + ' · 공급자 실측 포함</div>' +
          checks.map(function (c) {
            var badge = c.level === "warn" ? "badge stale" : (c.ok ? "badge on" : "badge user");
            var mark = c.level === "warn" ? "주의" : (c.ok ? "정상" : "문제");
            return '<div class="row"><span class="row-k">' + H.esc(c.label) + '</span>' +
              '<span class="row-v"><span class="' + badge + '">' + mark + '</span> ' + H.esc(c.detail || "") + '</span></div>';
          }).join("");
      }).catch(function (err) {
        btn.disabled = false;
        out.innerHTML = '<p class="err-text">' + H.esc(errText(err, "진단하지 못했어요. 잠시 후 다시 시도해 주세요.")) + '</p>';
      });
    });
  }

  function paintM34(root, snap) {
    var box = root.querySelector("#m34-section");
    if (!box || !box.querySelector("#m34-save")) return;
    var S = (snap && snap.settings) || {};
    var providers = (snap && snap.providers) || [];
    var primary = (S["llm.primary_model"] && typeof S["llm.primary_model"] === "object" && S["llm.primary_model"].provider)
      || S["llm.provider"] || (providers[0] && providers[0].id) || "";
    var auxCur = S["llm.aux_model"];
    var auxHas = auxCur && typeof auxCur === "object";
    var auxProvEl = box.querySelector("#m34-aux-provider");
    var auxModelEl = box.querySelector("#m34-aux-model");
    if (auxProvEl) auxProvEl.innerHTML = m34ProviderOptions(providers, auxHas ? auxCur.provider : primary);
    if (auxModelEl) auxModelEl.value = auxHas ? (auxCur.model || "") : "";
    AUX_SLOT_LABELS.forEach(function (pair) {
      var slot = pair[0];
      var cur = S["auxiliary." + slot];
      var has = cur && typeof cur === "object";
      var selEl = box.querySelector('[data-slot-provider="' + slot + '"]');
      var modelEl = box.querySelector('[data-slot-model="' + slot + '"]');
      if (selEl) selEl.innerHTML = m34ProviderOptions(providers, has ? cur.provider : primary);
      if (modelEl) modelEl.value = has ? (cur.model || "") : "";
    });
    setVal(box, "#m34-title-auto", "checked", S["title.auto"] !== false);
    var fb = Array.isArray(S["llm.fallback_models"]) ? S["llm.fallback_models"]
      : (S["llm.fallback_model"] ? [S["llm.fallback_model"]] : []);
    box.querySelectorAll("[data-fb-row]").forEach(function (row, i) {
      var item = fb[i] && typeof fb[i] === "object" ? fb[i] : {};
      var selEl = row.querySelector("[data-fb-provider]");
      var modelEl = row.querySelector("[data-fb-model]");
      if (selEl) selEl.innerHTML = m34ProviderOptions(providers, item.provider || primary);
      if (modelEl) modelEl.value = item.model || "";
    });
    setVal(box, "#m34-ctx-enabled", "checked", S["context_file.enabled"] !== false);
    setVal(box, "#m34-ctx-max", "value", S["context_file.max_chars"] == null ? 8000 : S["context_file.max_chars"]);
    setVal(box, "#m34-ctx-timeout", "value", S["context_file.read_timeout"] == null ? 2 : S["context_file.read_timeout"]);
    setVal(box, "#m34-ext-dirs", "value", (Array.isArray(S["skills.external_dirs"]) ? S["skills.external_dirs"] : []).join("\n"));
    setVal(box, "#m34-desc-limit", "value", S["skills.index_desc_limit"] == null ? 60 : S["skills.index_desc_limit"]);
    setVal(box, "#m34-timezone", "value", S["timezone"] || "Asia/Seoul");
    setVal(box, "#m34-live-timeout", "value", S["doctor.live_probe_timeout"] == null ? 10 : S["doctor.live_probe_timeout"]);
  }

  /* ── v0.5.0 자동 폴백 체인 패널 (개발자 모드) ─────────────── */
  var chain = { data: null, provider: "", list: [] };

  function chainSourceLabel(src) {
    if (src === "primary") return "1순위";
    if (src === "explicit") return "명시 폴백";
    return "자동 전환";
  }

  function loadChain(root) {
    var H = window.Broccoli || {};
    H.api("/api/llm/fallback-chain").then(function (res) {
      chain.data = res || null;
      var pid = res && res.primary ? String(res.primary.provider || "") : "";
      chain.provider = pid;
      var order = (res && res.auto_order) || {};
      chain.list = (order[pid] && order[pid].length) ? order[pid].slice() : ((res && res.auto_ladder) || []).slice();
      paintChain(root);
    }).catch(function () {
      chain.data = null;
      paintChain(root);
    });
  }

  function paintChain(root) {
    var H = window.Broccoli || {};
    var nowEl = root.querySelector("#m34-chain-now");
    var listEl = root.querySelector("#m34-chain");
    if (!nowEl || !listEl) return;
    var d = chain.data;
    if (!d) { nowEl.innerHTML = '<li class="chain-empty">불러오는 중…</li>'; listEl.innerHTML = ""; return; }
    var cb = root.querySelector("#m34-auto-fallback");
    if (cb) cb.checked = d.auto_fallback !== false;
    var pid = chain.provider || "";
    var cands = (d.candidates || {})[pid] || {};
    var provEl = root.querySelector("#m34-chain-prov");
    if (provEl) provEl.textContent = (cands.name || pid || "-") + (cands.has_key ? " · 키 등록됨" : " · 키 없음");
    var rows = (d.chain || []).map(function (t, i) {
      return '<li class="chain-row"><span class="chain-idx">' + (i + 1) + '</span><span class="chain-tag">' + chainSourceLabel(t.source) + '</span>' +
        '<span class="mono chain-model">' + H.esc((t.provider || "") + " / " + (t.model || "")) + '</span></li>';
    }).join("");
    nowEl.innerHTML = rows || '<li class="chain-empty">1순위 모델이 없어요. AI 연결에서 먼저 모델을 골라 주세요.</li>';

    if (!pid) {
      listEl.innerHTML = '<li class="chain-empty">1순위 모델이 없어요.</li>';
    } else if (!chain.list.length) {
      listEl.innerHTML = '<li class="chain-empty">자동 후보가 없어요. 아래에서 모델을 골라 추가할 수 있어요.</li>';
    } else {
      listEl.innerHTML = chain.list.map(function (m, i) {
        return '<li class="chain-row"><span class="chain-idx">' + (i + 1) + '</span><span class="chain-tag auto">자동</span>' +
          '<span class="mono chain-model">' + H.esc(m) + '</span>' +
          '<span class="chain-btns"><button class="btn small" type="button" data-chain-up="' + i + '"' + (i === 0 ? " disabled" : "") + ' aria-label="위로 이동">위</button>' +
          '<button class="btn small" type="button" data-chain-down="' + i + '"' + (i === chain.list.length - 1 ? " disabled" : "") + ' aria-label="아래로 이동">아래</button>' +
          '<button class="btn small ghost" type="button" data-chain-del="' + i + '">빼기</button></span></li>';
      }).join("");
    }
    var sel = root.querySelector("#m34-chain-add-model");
    if (sel) {
      var models = (cands.models || []).filter(function (m) { return chain.list.indexOf(m) < 0; });
      sel.innerHTML = '<option value="">' + (cands.has_key ? "(추가할 모델 고르기)" : "(이 공급자에 등록된 키가 없어요)") + '</option>' +
        models.map(function (m) { return '<option value="' + H.esc(m) + '">' + H.esc(m) + '</option>'; }).join("");
    }
  }

  function saveChain(root) {
    var H = window.Broccoli || {};
    var d = chain.data || {};
    var pid = chain.provider || "";
    var cb = root.querySelector("#m34-auto-fallback");
    var msg = root.querySelector("#m34-chain-msg");
    if (!pid) { H.toast("1순위 모델을 먼저 골라 주세요"); return; }
    var order = {};
    var old = d.auto_order || {};
    Object.keys(old).forEach(function (k) { order[k] = old[k]; });
    if (chain.list.length) order[pid] = chain.list.slice(); else delete order[pid];
    var body = {
      "llm.auto_fallback": cb ? !!cb.checked : true,
      "llm.auto_fallback_order": Object.keys(order).length ? order : null
    };
    H.api("/api/settings", { method: "PUT", body: body }).then(function (s) {
      cache.snapshot = s;
      if (msg) { msg.textContent = "자동 폴백 체인을 저장했어요."; msg.className = "meta-line ok-text"; }
      H.toast("자동 폴백 체인을 저장했어요");
      loadChain(root);
    }).catch(function (err) {
      if (msg) { msg.textContent = "저장하지 못했어요. 잠시 후 다시 시도해 주세요."; msg.className = "meta-line err-text"; }
      H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요."));
    });
  }

  /* ── 화면 ─────────────────────────────────────────────── */
  /* ── M3-7: 이미지·파일 첨부 / 자율 목표 설정 ─────────────── */
  function paintM37(root, snap) {
    var H = window.Broccoli;
    var box = root.querySelector("#m37-section");
    if (!box) return;
    var S = (snap && snap.settings) || {};
    var comp = (snap && snap.composer) || {};
    var img = comp.image || {};
    var vision = img.model_vision === true ? "이미지 인식 가능" : img.model_vision === false ? "이미지 인식 불가(텍스트만)" : "알 수 없음";
    function num(key, def) { var v = S[key]; return (v === undefined || v === null || v === "") ? def : v; }
    var gl = comp.goal || {};
    var gTurns = num("goals.max_turns", 20), gMinutes = num("goals.max_minutes", 30);
    var gUsage = (gl.used_pct === null || gl.used_pct === undefined)
      ? "이번 달 사용 한도 없음"
      : ("이번 달 사용 " + H.esc(String(gl.used_pct)) + "% (" + H.esc(H.fmtWon(gl.used_krw || 0)) + " / 한도 " + H.esc(H.fmtWon(gl.cap_krw || 0)) + ")");
    var mode = S["agent.image_input_mode"] || "auto";
    var modes = [["auto", "자동 (모델 보고 판단)"], ["on", "항상 켜기"], ["off", "끄기"]];
    box.innerHTML = [
      '<div class="panel">',
      '  <div class="panel-title">이미지·파일 첨부</div>',
      '  <p class="field-hint" style="margin-bottom:10px">지금 모델의 이미지 지원: <strong>' + H.esc(vision) + '</strong> · 이미지와 파일은 데이터 폴더 attachments/ 에 저장돼요.</p>',
      '  <div class="m37-grid">',
      '    <label class="m37-field">이미지 입력 모드<select class="input" id="m37-img-mode">' +
           modes.map(function (o) { return '<option value="' + o[0] + '"' + (mode === o[0] ? ' selected' : '') + '>' + o[1] + '</option>'; }).join("") +
           '</select></label>',
      '    <label class="m37-field">이미지 목표 용량 (KB, 64~1024)<input class="input" id="m37-embed-kb" type="number" min="64" max="1024" value="' + Math.round(Number(num("vision.embed_target_bytes", 262144)) / 1024) + '" /></label>',
      '    <label class="m37-field">다시 보낼 최근 이미지 수<input class="input" id="m37-replay" type="number" min="1" max="10" value="' + H.esc(String(num("vision.replay_recent_images", 3))) + '" /></label>',
      '    <label class="m37-field">메시지당 최대 이미지 수<input class="input" id="m37-max-images" type="number" min="1" max="8" value="' + H.esc(String(num("attachments.max_images", 4))) + '" /></label>',
      '    <label class="m37-field">메시지당 최대 파일 수<input class="input" id="m37-max-files" type="number" min="0" max="10" value="' + H.esc(String(num("attachments.max_files", 5))) + '" /></label>',
      '    <label class="m37-field">파일 최대 용량 (MB)<input class="input" id="m37-max-file-mb" type="number" min="1" max="100" value="' + H.esc(String(num("attachments.max_file_mb", 20))) + '" /></label>',
      '    <label class="m37-field">파일당 글자 수 상한<input class="input" id="m37-max-chars" type="number" min="2000" max="100000" step="1000" value="' + H.esc(String(num("attachments.max_file_chars", 20000))) + '" /></label>',
      '  </div>',
      '  <div class="field-row" style="margin-top:12px"><button class="btn primary" id="m37-attach-save" type="button">이미지·파일 설정 저장</button>' +
      '<span class="meta-line">지원: 텍스트/코드 · PDF · DOCX · XLSX · PPTX · HWPX(한글) · 이미지(PNG/JPEG/WebP/GIF)</span></div>',
      '</div>',
      '<div class="panel">',
      '  <div class="panel-title">자율 목표 모드 — 최대 턴 수 · 최대 제한 시간</div>',
      '  <p class="field-hint" style="margin-bottom:10px">목표를 이룰 때까지 승인 없이 스스로 이어서 실행하는 모드예요. 컴포저 오른쪽 위 [자율 목표] 버튼으로 켜고 끄며, 켤 때마다 경고를 한 번 더 확인해요.</p>',
      '  <div class="cost-warn" id="m37-goal-warn" role="note">' + H.ph("warning-circle") +
      '    <div><strong>API 요금 주의</strong> — 자율 목표 모드는 목표를 이룰 때까지 모델을 여러 번 호출해요. 턴 수·시간을 크게 잡을수록 요금이 많이 나올 수 있어요. 최대 턴 수·최대 제한 시간·이번 달 사용 한도 중 먼저 닿는 쪽에서 자동으로 멈춰요.</div>' +
      '  </div>',
      '  <div class="m37-grid">',
      '    <label class="m37-field">최대 턴 수 (3~50)<input class="input" id="m37-goal-turns" type="number" min="3" max="50" value="' + H.esc(String(gTurns)) + '" /></label>',
      '    <label class="m37-field">최대 제한 시간 (분, 1~120)<input class="input" id="m37-goal-minutes" type="number" min="1" max="120" value="' + H.esc(String(gMinutes)) + '" /></label>',
      '  </div>',
      '  <p class="field-hint" style="margin:8px 0 0">지금 적용: <strong>최대 ' + H.esc(String(gTurns)) + '턴 · 최대 ' + H.esc(String(gMinutes)) + '분</strong> · ' + gUsage + ' · 이번 달 사용 한도에 닿으면 자동으로 멈춰요.</p>',
      '  <div class="field-row" style="margin-top:12px"><button class="btn primary" id="m37-goal-save" type="button">자율 목표 설정 저장</button></div>',
      '</div>'
    ].join("");
    function val(sel) { var el = box.querySelector(sel); return el ? el.value : ""; }
    var attachSave = box.querySelector("#m37-attach-save");
    if (attachSave) attachSave.addEventListener("click", function () {
      var body = {
        "agent.image_input_mode": val("#m37-img-mode") || "auto",
        "vision.embed_target_bytes": Math.round(Number(val("#m37-embed-kb") || 256) * 1024),
        "vision.replay_recent_images": Number(val("#m37-replay") || 3),
        "attachments.max_images": Number(val("#m37-max-images") || 4),
        "attachments.max_files": Number(val("#m37-max-files") || 5),
        "attachments.max_file_mb": Number(val("#m37-max-file-mb") || 20),
        "attachments.max_file_chars": Number(val("#m37-max-chars") || 20000)
      };
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s2) {
        cache.snapshot = s2;
      if (H && H.state) H.state.settings = s2;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s2;
        paintM37(root, s2);
        if (window.BroccoliChat && window.BroccoliChat.refreshTools) window.BroccoliChat.refreshTools();
        H.toast("이미지·파일 설정을 저장했어요");
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });
    var goalSave = box.querySelector("#m37-goal-save");
    if (goalSave) goalSave.addEventListener("click", function () {
      var body = {
        "goals.max_turns": Number(val("#m37-goal-turns") || 20),
        "goals.max_minutes": Number(val("#m37-goal-minutes") || 30)
      };
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s2) {
        cache.snapshot = s2;
      if (H && H.state) H.state.settings = s2;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s2;
        paintM37(root, s2);
        if (window.BroccoliChat && window.BroccoliChat.refreshTools) window.BroccoliChat.refreshTools();
        H.toast("자율 목표 설정을 저장했어요");
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });
  }

  /* ── M3-7: 로컬 LLM 자동 감지 · 업데이트 확인 ─────────────── */
  function paintM37b(root, snap) {
    var H = window.Broccoli;
    var box = root.querySelector("#m37b-section");
    if (!box) return;
    var S = (snap && snap.settings) || {};
    var repoValue = S["updates.repo"] || "";
    var defaultRepoId = "KIM" + "RO" + "TT" + "/bro_coli";
    var checkOn = S["updates.check"] !== false;
    var ports = S["local_runtime.detect_ports"] || "11434,1234,8000,8080";
    var localOn = S["local_runtime.enabled"] !== false;
    if (box) box.innerHTML = [
      '<div class="panel">',
      '  <div class="panel-title">내 PC (로컬 LLM) 자동 감지</div>',
      '  <p class="field-hint" style="margin-bottom:10px">Ollama(11434) · LM Studio(1234) 같은 로컬 AI 서버를 찾으면 모델 목록에 반영해요. 이 PC(127.0.0.1)의 포트만 살펴봐요.</p>',
      '  <div class="field-row"><label class="check"><input type="checkbox" id="m37-local-on"' + (localOn ? ' checked' : '') + ' /> 자동 감지 켜기</label>' +
      '<input class="input mono" id="m37-local-ports" type="text" spellcheck="false" style="max-width:240px" value="' + H.esc(ports) + '" placeholder="11434,1234,8000,8080" />' +
      '<button class="btn" id="m37-local-probe" type="button">' + H.ph("arrows-clockwise") + ' 다시 감지</button></div>',
      '  <div class="local-detect" id="m37-local-result"><p class="meta-line">감지 결과를 불러오는 중…</p></div>',
      '</div>'
    ].join("");
    var updBox = root.querySelector("#app-info-section");
    var appVer = S.version || (H.state && H.state.server && H.state.server.version) || "";
    /* v0.6.3: 일반 모드는 한 줄 상태 + [업데이트 확인] + 작은 [변경 내역 보기]만.
       저장소 입력·자동 확인·저장은 개발자 모드에서 두 줄로 정리한다. */
    if (updBox) updBox.innerHTML = [
      '<div class="panel upd-panel">',
      '  <div class="upd-line">',
      '    <span class="upd-status" id="m37-upd-result">현재 버전 <strong id="m37-upd-current">v' + H.esc(appVer) + '</strong> · 최신 버전이에요</span>',
      '    <span class="upd-extra" id="m37-upd-extra"></span>',
      '    <span class="upd-progress" id="m37-upd-progress"></span>',
      '    <button class="btn primary" id="m37-upd-run" type="button">업데이트 확인</button>',
      '    <a class="upd-changelog" id="m37-upd-releases" href="#" target="_blank" rel="noopener">변경 내역 보기</a>',
      '  </div>',
      '  <div class="upd-dev" data-mode="dev">',
      '    <div class="upd-dev-row">',
      '      <label class="upd-dev-label" for="m37-upd-repo">릴리스 저장소</label>',
      '      <input class="input mono" id="m37-upd-repo" type="text" spellcheck="false" placeholder="owner/repo (예: owner/broccoli)" value="' + H.esc(repoValue) + '" />',
      '      <button class="btn" id="m37-upd-default" type="button">기본값으로</button>',
      '    </div>',
      '    <div class="upd-dev-row">',
      '      <label class="check upd-check"><input type="checkbox" id="m37-upd-check"' + (checkOn ? ' checked' : '') + ' /> 자동 확인</label>',
      '      <button class="btn" id="m37-upd-save" type="button">저장</button>',
      '    </div>',
      '  </div>',
      '</div>'
    ].join("");
    var relLink = root.querySelector("#m37-upd-releases");
    if (relLink) {
      var relUrl = S["updates.releases_url"] || ("https://github.com/" + (S["updates.repo"] || "") + "/releases");
      relLink.href = relUrl;
    }
    function q(sel) { return root.querySelector(sel); }
    function renderLocal(data) {
      var out = root.querySelector("#m37-local-result");
      if (!out) return;
      if (!data || data.enabled === false) {
        out.innerHTML = '<p class="meta-line">자동 감지가 꺼져 있어요 — 위의 [자동 감지 켜기]를 체크하고 저장해 주세요.</p>';
        return;
      }
      var servers = (data && data.servers) || [];
      if (!servers.length) {
        out.innerHTML = '<p class="meta-line">실행 중인 로컬 AI 서버를 찾지 못했어요. Ollama(11434)나 LM Studio(1234)를 켜고 [다시 감지]를 눌러 주세요.</p>';
        return;
      }
      out.innerHTML = servers.map(function (srv, idx) {
        return '<div class="local-server"><span>● ' + H.esc(srv.name || "로컬 AI 서버") + '</span>' +
          '<span class="meta-line mono">' + H.esc(srv.base_url || "") + ' · 모델 ' + Number(srv.count || 0) + '개' +
          (srv.models && srv.models.length ? ' (' + H.esc(srv.models.slice(0, 3).join(", ")) + (srv.models.length > 3 ? " …" : "") + ')' : '') + '</span>' +
          '<button class="btn small" type="button" data-local-use="' + idx + '">이 서버 사용</button></div>';
      }).join("");
      out.querySelectorAll("[data-local-use]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var srv = servers[Number(btn.getAttribute("data-local-use"))];
          if (!srv) return;
          btn.disabled = true;
          H.api("/api/local/use", { method: "POST", body: { base_url: srv.base_url, models: srv.models || [] } }).then(function (res) {
            H.toast("로컬 서버를 연결했어요 · 모델 " + Number((res && res.count) || 0) + "개");
            return H.loadSettings().then(function (s2) {
              cache.snapshot = s2;
      if (H && H.state) H.state.settings = s2;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s2;
              if (s2) { paintAi(root, s2); paintM37(root, s2); paintM37b(root, s2); }
              H.api("/api/providers/local/test", { method: "POST", body: {} }).then(function (t) {
                if (t) H.toast(t.message || "연결 테스트를 마쳤어요");
                if (t) { loadModels(root, "local", false); }
              }).catch(function () {});
            });
          }).catch(function (err) { btn.disabled = false; H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
        });
      });
    }
    function loadLocal() {
      H.api("/api/local/probe").then(renderLocal).catch(function () { renderLocal(null); });
    }
    var probeBtn = root.querySelector("#m37-local-probe");
    if (probeBtn) probeBtn.addEventListener("click", function () {
      probeBtn.disabled = true;
      var body = {
        "local_runtime.enabled": !!(q("#m37-local-on") && q("#m37-local-on").checked),
        "local_runtime.detect_ports": (q("#m37-local-ports") && q("#m37-local-ports").value) || ""
      };
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s2) {
        cache.snapshot = s2;
      if (H && H.state) H.state.settings = s2;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s2;
        if (q("#m37-local-on")) q("#m37-local-on").checked = !!(s2.settings && s2.settings["local_runtime.enabled"] !== false);
        if (q("#m37-local-ports") && s2.settings) q("#m37-local-ports").value = s2.settings["local_runtime.detect_ports"] || "";
        return H.api("/api/local/probe", { method: "POST", body: {} });
      }).then(renderLocal).catch(function (err) {
        H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요."));
        var out = root.querySelector("#m37-local-result");
        if (out) out.innerHTML = '<p class="meta-line">' + H.esc(errText(err, "감지하지 못했어요. 잠시 후 다시 시도해 주세요.")) + '</p>';
      }).then(function () { probeBtn.disabled = false; });
    });
    /* v0.5.3: [지금 업데이트] — ① %TEMP% 로 내려받아 파일 검증 → ② 도우미 스크립트로 무음 설치·재실행(앱은 스스로 종료) */
    function startAutoUpdate(btn, data) {
      if (!btn || btn.disabled) return;
      var latest = data && data.latest ? String(data.latest) : "";
      var msg = (latest ? "지금 v" + latest + " 로 업데이트할까요?\n\n" : "지금 업데이트할까요?\n\n") +
        "· 최신 설치 파일을 내려받아 SHA-256 해시로 무결성을 확인해요.\n" +
        "· 잠시 앱이 닫히고 새 버전으로 자동 설치한 뒤 다시 열려요.\n" +
        "· 대화·기억·스킬·API 키(금고)는 그대로 남아요.";
      var ask = (window.BroccoliModal && window.BroccoliModal.confirm)
        ? window.BroccoliModal.confirm(msg, { title: "지금 업데이트", confirmText: "업데이트" })
        : Promise.resolve(true);
      ask.then(function (ok) {
        if (!ok) return;
        btn.disabled = true;
        var out = root.querySelector("#m37-upd-result");
        if (out) out.innerHTML = '<span class="upd-step">업데이트 파일을 내려받는 중… (v' + H.esc(latest || "최신") + ')</span>';
        H.api("/api/updates/download", { method: "POST", body: {} }).then(function () {
          if (out) out.innerHTML = '<span class="upd-step">내려받은 파일을 확인했어요 — 설치를 시작해요. 잠시 뒤 앱이 새 버전으로 다시 열려요…</span>';
          return H.api("/api/updates/install", { method: "POST", body: {} }).then(function (res) {
            if (out) out.innerHTML = '<span class="upd-step">설치 도우미를 실행했어요 — 앱이 곧 닫히고 새 버전으로 다시 열려요. (v' + H.esc((res && res.version) || latest) + ')</span>';
            H.toast("새 버전으로 업데이트하는 중…");
          });
        }).catch(function (err) {
          btn.disabled = false;
          var m = errText(err, "업데이트를 시작하지 못했어요. 잠시 후 다시 시도해 주세요.");
          if (out) out.innerHTML = '<span class="upd-step err-text">' + H.esc(m) + '</span>';
          H.toast(m);
        });
      });
    }

    function renderUpdate(data) {
      var out = root.querySelector("#m37-upd-result");
      var extra = root.querySelector("#m37-upd-extra");
      if (!out || !data) return;
      /* v0.6.3: 한 줄 상태 — 현재 버전 + 최신/새 버전 여부. 버전·저장소 정보를 두 번 보여 주지 않는다. */
      var cur = H.esc(data.current || appVer || "");
      var status = '현재 버전 <strong id="m37-upd-current">v' + cur + '</strong>';
      if (data.has_update && data.latest) {
        status += ' · 새 버전 <strong>v' + H.esc(data.latest) + '</strong>이 있어요';
      } else if (data.latest) {
        status += ' · 최신 버전이에요';
      } else {
        status += ' · ' + H.esc(data.error ? (data.message || "업데이트를 확인하지 못했어요.")
          : (data.message || "아직 확인하지 않았어요."));
      }
      out.innerHTML = status;
      var parts = [];
      if (data.has_update) {
        if (data.can_self_update) {
          parts.push('<button class="btn small primary" type="button" id="m37-upd-install">' + H.ph("arrow-clockwise") + ' 지금 업데이트</button>');
        } else {
          parts.push('<span class="upd-note">' + H.esc(data.installable === false
            ? "자동 업데이트는 설치된 앱(EXE)에서만 돼요."
            : "이 릴리스에는 자동 업데이트 정보가 없어요.") + '</span>');
        }
      }
      if (currentUiMode() === "developer" && data.url) {
        parts.push('<a class="btn small" href="' + H.esc(data.url) + '" target="_blank" rel="noopener">릴리스 열기</a>');
        parts.push('<button class="btn small" type="button" id="m37-upd-copy">복사</button>');
      }
      if (extra) extra.innerHTML = parts.join("");
      var copyBtn = root.querySelector("#m37-upd-copy");
      if (copyBtn) copyBtn.addEventListener("click", function () {
        var text = data.url || "";
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { H.toast("릴리스 주소를 복사했어요"); }).catch(function () { H.toast("복사하지 못했어요"); });
        } else { H.toast("복사하지 못했어요"); }
      });
      var instBtn = root.querySelector("#m37-upd-install");
      if (instBtn) instBtn.addEventListener("click", function () { startAutoUpdate(instBtn, data); });
      if (typeof H.loadUpdateBadge === "function") H.loadUpdateBadge();
    }
    var runBtn = root.querySelector("#m37-upd-run");
    if (runBtn) runBtn.addEventListener("click", function () {
      if (runBtn.disabled) return;
      runBtn.disabled = true;
      var startedAt = Date.now();
      var prog = root.querySelector("#m37-upd-progress");
      function tickProg() { if (prog && runBtn.disabled) prog.textContent = "확인 중… " + Math.round((Date.now() - startedAt) / 1000) + "초"; }
      if (prog) prog.textContent = "확인 중… 0초";
      var timer = setInterval(tickProg, 500);
      H.api("/api/updates/check", { method: "POST", body: {} }).then(renderUpdate).catch(function (err) {
        var out = root.querySelector("#m37-upd-result");
        if (out) out.textContent = errText(err, "업데이트를 확인하지 못했어요. 잠시 후 다시 시도해 주세요.");
      }).then(function () { clearInterval(timer); runBtn.disabled = false; if (prog) prog.textContent = ""; });
    });
    var defBtn = root.querySelector("#m37-upd-default");
    if (defBtn) defBtn.addEventListener("click", function () { var inp = q("#m37-upd-repo"); if (inp) inp.value = defaultRepoId; });
    var saveBtn = root.querySelector("#m37-upd-save");
    if (saveBtn) saveBtn.addEventListener("click", function () {
      var body = {
        "updates.repo": (((q("#m37-upd-repo") && q("#m37-upd-repo").value) || "").trim() || defaultRepoId),
        "updates.check": !!(q("#m37-upd-check") && q("#m37-upd-check").checked)
      };
      H.api("/api/settings", { method: "PUT", body: body }).then(function (s2) {
        cache.snapshot = s2;
      if (H && H.state) H.state.settings = s2;
        if (window.Broccoli && window.Broccoli.state) window.Broccoli.state.settings = s2;
        paintM37b(root, s2);
        H.toast("업데이트 설정을 저장했어요");
      }).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
    });
    loadLocal();
    H.api("/api/updates").then(renderUpdate).catch(function () {});
  }


  /* ── M4-5: 일반 사용자 모드 / 개발자 모드 ─────────────────── */
  function currentUiMode() {
    if (window.Broccoli && typeof window.Broccoli.uiMode === "function") return window.Broccoli.uiMode();
    var snap = cache.snapshot || (window.Broccoli && window.Broccoli.state && window.Broccoli.state.settings);
    var box = snap && snap.settings;
    return (box && box["ui.mode"] === "developer") ? "developer" : "simple";
  }

  function countDevExtraItems() {
    var n = 0;
    (typeof DEV_SETTINGS !== "undefined" ? DEV_SETTINGS : []).forEach(function (g) { n += (g.items || []).length; });
    return n;
  }

  function applyUiMode(root, mode) {
    if (!root) return;
    var dev = mode === "developer";
    root.querySelectorAll('[data-mode="dev"]').forEach(function (el) { el.hidden = !dev; });
    var input = root.querySelector("#set-dev-mode");
    if (input) {
      input.checked = dev; input.setAttribute("aria-checked", dev ? "true" : "false");
      var sw = input.closest(".dev-switch");
      if (sw) sw.classList.toggle("is-on", dev);
    }
    var title = root.querySelector("#ui-mode-title");
    if (title) title.textContent = dev ? "개발자 모드" : "일반 사용자 모드";
    var simpleCats = SETTINGS_CATEGORIES.filter(function (c) { return c.mode === "simple"; }).length;
    var devCats = SETTINGS_CATEGORIES.filter(function (c) { return c.mode === "dev"; }).length;
    var devItems = countDevExtraItems();
    var desc = root.querySelector("#ui-mode-desc");
    if (desc) desc.textContent = dev
      ? "수치 상한·로컬 포트·MCP·외부 스킬·예약 고급 식·진단/로그까지 " + devItems + "개 세부 설정이 모두 열려 있어요."
      : "처음 쓰는 분을 위한 화면이에요. AI 연결·말투·알림·기본 안전·백업처럼 꼭 필요한 설정만 보여요.";
    var countEl = root.querySelector("#settings-cat-count");
    if (countEl) {
      var shown = 0;
      root.querySelectorAll(".settings-cat-card").forEach(function (c) { if (!c.hidden) shown += 1; });
      countEl.textContent = shown + "개 분류";
    }
    var hintEl = root.querySelector("#settings-cat-hint");
    if (hintEl) hintEl.textContent = dev
      ? "일반 설정 " + simpleCats + "개 분류와 개발자 전용 " + devCats + "개 분류가 모두 열려 있어요. 항목을 누르면 팝업에서 바꾸고 저장할 수 있어요."
      : "자주 쓰는 설정만 모았어요. 항목을 누르면 팝업에서 바꾸고 저장할 수 있어요.";
  }

  function setUiMode(root, mode) {
    var H = window.Broccoli || {};
    if (typeof H.api !== "function") return;
    return H.api("/api/settings", { method: "PUT", body: { "ui.mode": mode } }).then(function (snap) {
      cache.snapshot = snap;
      if (H.state) H.state.settings = snap;
      applyUiMode(root, mode);
      if (typeof H.toast === "function") H.toast(mode === "developer" ? "개발자 모드를 켰어요 — 세부 설정이 모두 열려요" : "일반 사용자 모드로 바꿨어요");
      return snap;
    }).catch(function (err) {
      applyUiMode(root, currentUiMode());
      if (typeof H.toast === "function") H.toast(errText(err, "모드를 바꾸지 못했어요. 잠시 후 다시 시도해 주세요."));
    });
  }

  /* M4-5: 기본 UI가 없던 42개 키 + 내부 상태 1개를 개발자 모드에서 자동 생성 폼으로 노출한다. */
  var DEV_SETTINGS = [
    { group: "에이전트 · 실행 안전", items: [
      { key: "agent.api_max_retries", label: "API 재시도 횟수", type: "number", min: 0, max: 10, step: 1, def: 2, hint: "모델 호출이 일시 실패했을 때 다시 시도하는 횟수" },
      { key: "agent.budget_warning_ratio", label: "단계 예산 경고 비율 (0~1)", type: "number", min: 0.05, max: 0.99, step: 0.05, def: 0.8, hint: "실행 예산의 이 비율에 닿으면 경고해요" },
      { key: "agent.clarify_timeout", label: "되묻기 대기 시간 (초)", type: "number", min: 0, max: 600, step: 10, def: 120, hint: "ask_user 응답을 기다리는 최대 시간" },
      { key: "agent.empty_response_guard", label: "빈 응답 가드", type: "bool", def: true, hint: "모델이 빈 답을 연달아 내면 멈춤" },
      { key: "agent.execution_guidance", label: "실행 지침 프롬프트", type: "bool", def: true, hint: "플래너에 실행 지침을 넣음" },
      { key: "agent.max_verify_nudges", label: "검증 재촉 최대 횟수", type: "number", min: 0, max: 10, step: 1, def: 1 },
      { key: "agent.parallel_tool_call_guidance", label: "병렬 도구 호출 지침 프롬프트", type: "bool", def: true },
      { key: "agent.run_budget_seconds", label: "실행 예산 (초)", type: "number", min: 0, max: 3600, step: 30, def: 600 },
      { key: "agent.task_completion_guidance", label: "작업 완료 지침 프롬프트", type: "bool", def: true },
      { key: "agent.tool_use_enforcement", label: "도구 사용 강제", type: "bool", def: true },
      { key: "agent.verify_on_stop", label: "종료 전 검증", type: "bool", def: true },
      { key: "agent.max_steps", label: "턴당 최대 단계 수 (기본 60 · 최대 100)", type: "number", min: 1, max: 100, step: 1, def: 60 }
    ]},
    { group: "작업별 보조 모델 (JSON)", items: [
      { key: "auxiliary.compression", label: "압축 보조 모델", type: "json", def: null, hint: 'null 또는 {"provider":"공급자ID","model":"모델ID"} — 비우면 기본 보조 모델 사용' },
      { key: "auxiliary.reflection", label: "성찰 보조 모델", type: "json", def: null, hint: 'null 또는 {"provider":"공급자ID","model":"모델ID"}' },
      { key: "auxiliary.title", label: "제목 보조 모델", type: "json", def: null, hint: 'null 또는 {"provider":"공급자ID","model":"모델ID"}' },
      { key: "auxiliary.approval_judge", label: "승인 판정 보조 모델(스마트, 개발자 전용)", type: "json", def: null, hint: 'null 또는 {"provider":"공급자ID","model":"모델ID"} — 비우면 기본 보조 모델' }
    ]},
    { group: "대화 압축 · 스트리밍", items: [
      { key: "compression.protect_first_n", label: "압축 시 보호할 첫 메시지 수", type: "number", min: 0, max: 100, step: 1, def: 2 },
      { key: "compression.min_tail_user_messages", label: "보존할 최근 사용자 메시지 수", type: "number", min: 0, max: 100, step: 1, def: 4 },
      { key: "compression.max_attempts", label: "압축 최대 시도 횟수", type: "number", min: 0, max: 10, step: 1, def: 2 },
      { key: "streaming.enabled", label: "답변 스트리밍", type: "bool", def: true, hint: "답변을 조금씩 흘려 보내 표시" },
      { key: "streaming.buffer_threshold", label: "스트리밍 버퍼 임계값", type: "number", min: 1, max: 10000, step: 10, def: 120 },
      { key: "streaming.edit_interval", label: "스트리밍 갱신 간격 (초)", type: "number", min: 0, max: 5, step: 0.05, def: 0.12 }
    ]},
    { group: "도구 루프 가드 · 출력 상한", items: [
      { key: "tool_loop_guardrails.warn_after.exact_failure", label: "경고: 같은 실패 반복", type: "number", min: 0, max: 100, step: 1, def: 2 },
      { key: "tool_loop_guardrails.warn_after.same_tool_failure", label: "경고: 같은 도구 연속 실패", type: "number", min: 0, max: 100, step: 1, def: 3 },
      { key: "tool_loop_guardrails.warn_after.idempotent_no_progress", label: "경고: 같은 결과 반복", type: "number", min: 0, max: 100, step: 1, def: 2 },
      { key: "tool_loop_guardrails.hard_stop_after.exact_failure", label: "강제 중지: 같은 실패 반복", type: "number", min: 0, max: 100, step: 1, def: 3 },
      { key: "tool_loop_guardrails.hard_stop_after.same_tool_failure", label: "강제 중지: 같은 도구 연속 실패", type: "number", min: 0, max: 100, step: 1, def: 5 },
      { key: "tool_loop_guardrails.hard_stop_after.idempotent_no_progress", label: "강제 중지: 같은 결과 반복", type: "number", min: 0, max: 100, step: 1, def: 5 },
      { key: "tool_loop_guardrails.loop_caps.max_web_searches", label: "웹 검색 최대 횟수", type: "number", min: 0, max: 100, step: 1, def: 20 },
      { key: "tool_output.max_chars", label: "도구 결과 최대 글자 수", type: "number", min: 0, max: 1000000, step: 1000, def: 20000 },
      { key: "tool_output.max_lines", label: "도구 결과 최대 줄 수", type: "number", min: 0, max: 10000, step: 10, def: 400 },
      { key: "tool_output.max_line_chars", label: "도구 결과 한 줄 최대 글자 수", type: "number", min: 0, max: 10000, step: 10, def: 1000 }
    ]},
    { group: "세션 · 큐레이터(스킬·기억 정리)", items: [
      { key: "sessions.min_interval_hours", label: "세션 자동 정리 최소 간격 (시간)", type: "number", min: 0, max: 720, step: 1, def: 24 },
      { key: "curator.enabled", label: "큐레이터 켜기", type: "bool", def: true, hint: "오래된 스킬·기억을 정리" },
      { key: "curator.interval_hours", label: "큐레이터 실행 간격 (시간)", type: "number", min: 0, max: 720, step: 1, def: 24 },
      { key: "curator.min_idle_hours", label: "유휴 최소 시간 (시간)", type: "number", min: 0, max: 720, step: 1, def: 6 },
      { key: "curator.stale_after_days", label: "오래된 것으로 보는 일수", type: "number", min: 0, max: 3650, step: 1, def: 90 },
      { key: "curator.archive_after_days", label: "보관함으로 옮길 일수", type: "number", min: 0, max: 3650, step: 1, def: 180 },
      { key: "curator.archive_ttl_days", label: "보관함 보존 일수", type: "number", min: 0, max: 3650, step: 1, def: 365 },
      { key: "curator.backup.enabled", label: "큐레이터 백업", type: "bool", def: true },
      { key: "curator.backup.keep", label: "큐레이터 백업 보관 수", type: "number", min: 0, max: 100, step: 1, def: 5 }
    ]},
    { group: "이미지·스캔 문서 글자 추출(OCR)", items: [
      { key: "ocr.enabled", label: "이미지·스캔 PDF 글자 추출(OCR)", type: "bool", def: true, hint: "Windows 내장 OCR(또는 설치된 rapidocr)로 이미지·글자층 없는 PDF의 글자를 읽어요. 백엔드가 없으면 조용히 건너뜁니다" },
      { key: "ocr.max_pages", label: "OCR 최대 페이지 (1~100)", type: "number", min: 1, max: 100, step: 1, def: 20, hint: "글자층이 없는 PDF에서 OCR로 읽을 앞쪽 페이지 수" }
    ]},
    { group: "로깅 · 진단 · 내부 상태", items: [
      { key: "logging.level", label: "로그 수준", type: "select", options: ["debug", "info", "warning", "error"], def: "info" },
      { key: "logging.max_size_mb", label: "로그 파일 최대 크기 (MB)", type: "number", min: 0, max: 1000, step: 1, def: 5 },
      { key: "logging.backup_count", label: "로그 백업 보관 개수", type: "number", min: 0, max: 100, step: 1, def: 3 },
      { key: "onboarding_done", label: "온보딩 완료 여부 (내부 상태)", type: "readonly", hint: "온보딩을 다시 열려면 아래의 [시작 마법사 다시 열기]를 쓰세요" }
    ]}
  ];

  var DEV_GROUP_DESCS = {
    "에이전트 · 실행 안전": "모델 호출 재시도·실행 예산·빈 응답/검증 가드 같은 실행 규칙",
    "작업별 보조 모델 (JSON)": "압축·성찰·제목 작업에 따로 쓸 보조 모델 지정 (비우면 기본 보조 모델)",
    "대화 압축 · 스트리밍": "긴 대화를 요약해 줄이는 기준과 답변 스트리밍 갱신 간격",
    "도구 루프 가드 · 출력 상한": "같은 실패/결과 반복 시 경고·중지 기준, 도구 결과 글자·줄 상한",
    "세션 · 큐레이터(스킬·기억 정리)": "오래된 대화 정리 주기와 스킬·기억 큐레이터 실행 주기·보관 기간",
    "이미지·스캔 문서 글자 추출(OCR)": "이미지 첨부와 글자층 없는 PDF에서 글자를 읽는 OCR 켜기와 최대 페이지",
    "로깅 · 진단 · 내부 상태": "로그 수준·파일 크기·보관 개수와 온보딩 완료 여부(읽기 전용)"
  };

  function renderDevExtra(root, snap) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#dev-extra-section");
    if (!box) return;
    var S = (snap && snap.settings) || {};
    if (!cache.devDirty) cache.devDirty = {};
    var prevOpen = {};
    box.querySelectorAll(".dev-group-card[open]").forEach(function (d) { prevOpen[d.getAttribute("data-group-key")] = true; });

    function valOf(meta) {
      if (meta.type === "bool") return S[meta.key] === undefined ? !!meta.def : !!S[meta.key];
      if (meta.type === "readonly") return !!S[meta.key];
      var v = S[meta.key] === undefined ? meta.def : S[meta.key];
      if (v === null || v === undefined) return meta.type === "json" ? "" : (meta.type === "number" ? "" : (meta.def || ""));
      if (meta.type === "json") return typeof v === "string" ? v : JSON.stringify(v);
      return v;
    }

    var html = ['<div class="dev-extra-panel">',
      '<div class="dev-extra-top">',
      '  <div class="dev-extra-intro"><p class="field-hint">기본 설정 화면에는 없던 세부 값이에요. 그룹을 펼쳐 고치고 [변경 저장]을 누르면 바꾼 항목만 저장돼요.</p></div>',
      '  <div class="dev-extra-tools">',
      '    <input class="input" id="dev-extra-search" type="search" autocomplete="off" spellcheck="false" placeholder="설정 이름·키 검색 (예: retries, 로그 수준)" aria-label="개발자 고급 값 검색" />',
      '    <button class="btn primary" type="button" id="dev-extra-save">변경 저장</button>',
      '  </div>',
      '  <span class="meta-line" id="dev-extra-msg" role="status"></span>',
      '</div>',
      '<div class="dev-groups" id="dev-extra-groups">'];

    DEV_SETTINGS.forEach(function (grp, gi) {
      var gkey = "g" + gi;
      var desc = DEV_GROUP_DESCS[grp.group] || "";
      html.push('<details class="dev-group-card" data-group-key="' + gkey + '">' +
        '<summary><span class="dev-group-main"><strong class="dev-group-title">' + H.esc(grp.group) + '</strong>' +
        '<span class="dev-group-desc">' + H.esc(desc) + '</span></span>' +
        '<span class="dev-group-count">' + grp.items.length + '개</span>' +
        '<span class="dev-group-chevron" aria-hidden="true">▸</span></summary>' +
        '<div class="dev-group-body">');
      grp.items.forEach(function (meta, ii) {
        var inputId = "dev-" + gi + "-" + ii;
        var labelHtml = '<label class="dev-row-label" for="' + inputId + '">' + H.esc(meta.label) + '</label>' +
          '<span class="dev-key mono">' + H.esc(meta.key) + '</span>' +
          (meta.hint ? '<span class="dev-hint">' + H.esc(meta.hint) + '</span>' : '');
        var searchText = (meta.label + " " + meta.key + " " + (meta.hint || "")).toLowerCase();
        var control = "";
        if (meta.type === "bool") {
          control = '<label class="dev-check"><input id="' + inputId + '" type="checkbox" data-dev-key="' + H.esc(meta.key) + '"' + (valOf(meta) ? " checked" : "") + ' /><span>' + (valOf(meta) ? "켜짐" : "꺼짐") + '</span></label>';
        } else if (meta.type === "number") {
          control = '<input class="input" id="' + inputId + '" type="number" data-dev-key="' + H.esc(meta.key) + '" min="' + meta.min + '" max="' + meta.max + '" step="' + (meta.step || 1) + '" value="' + H.esc(String(valOf(meta))) + '" />';
        } else if (meta.type === "select") {
          control = '<select class="input" id="' + inputId + '" data-dev-key="' + H.esc(meta.key) + '">' +
            meta.options.map(function (o) { return '<option value="' + H.esc(o) + '"' + (String(valOf(meta)) === o ? " selected" : "") + '>' + H.esc(o) + '</option>'; }).join("") + '</select>';
        } else if (meta.type === "json") {
          control = '<textarea class="input mono" id="' + inputId + '" rows="2" spellcheck="false" data-dev-key="' + H.esc(meta.key) + '" placeholder=\'null 또는 {"provider":"...","model":"..."}\'>' + H.esc(String(valOf(meta))) + '</textarea>';
        } else {
          control = '<span class="dev-readonly">' + (valOf(meta) ? "완료 (true)" : "아직 (false)") + '</span>';
        }
        var wide = (meta.type === "json") ? " dev-row-wide" : "";
        html.push('<div class="dev-row' + wide + '" data-dev-row data-search="' + H.esc(searchText) + '">' +
          '<div class="dev-row-info">' + labelHtml + '</div>' +
          '<div class="dev-row-control">' + control + '</div></div>');
      });
      html.push('</div></details>');
    });
    html.push('</div>');
    var raw = {};
    DEV_SETTINGS.forEach(function (grp) { grp.items.forEach(function (m) { if (m.key !== "onboarding_done" && S[m.key] !== undefined) raw[m.key] = S[m.key]; }); });
    html.push('<details class="dev-raw"><summary>현재 개발자 설정 값 (원본 JSON 보기)</summary><pre>' + H.esc(JSON.stringify(raw, null, 2)) + '</pre></details>');
    html.push('<p class="field-hint dev-empty" id="dev-extra-empty" hidden>검색과 맞는 설정이 없어요.</p>');
    html.push('</div>');
    box.innerHTML = html.join("");

    function syncBoolLabels() {
      box.querySelectorAll(".dev-check input").forEach(function (el) {
        var span = el.parentNode && el.parentNode.querySelector("span");
        if (span) span.textContent = el.checked ? "켜짐" : "꺼짐";
      });
    }
    box.querySelectorAll("[data-dev-key]").forEach(function (el) {
      var key = el.getAttribute("data-dev-key");
      el.addEventListener("input", function () { cache.devDirty[key] = true; });
      el.addEventListener("change", function () { cache.devDirty[key] = true; if (el.type === "checkbox") syncBoolLabels(); });
    });
    box.querySelectorAll(".dev-group-card").forEach(function (d) {
      if (prevOpen[d.getAttribute("data-group-key")]) d.open = true;
    });

    var searchEl = box.querySelector("#dev-extra-search");
    var emptyEl = box.querySelector("#dev-extra-empty");
    function applyFilter() {
      var q = String((searchEl && searchEl.value) || "").trim().toLowerCase();
      var shown = 0;
      box.querySelectorAll(".dev-group-card").forEach(function (d) {
        var rows = d.querySelectorAll("[data-dev-row]");
        var matches = 0;
        rows.forEach(function (row) {
          var hit = !q || String(row.getAttribute("data-search") || "").indexOf(q) >= 0;
          row.hidden = !hit;
          if (hit) matches += 1;
        });
        d.hidden = matches === 0;
        var countEl = d.querySelector(".dev-group-count");
        if (countEl) countEl.textContent = q ? (matches + " / " + rows.length + "개") : (rows.length + "개");
        if (q && matches) d.open = true;
        if (!q) d.open = !!prevOpen[d.getAttribute("data-group-key")];
        if (matches) shown += 1;
      });
      if (emptyEl) emptyEl.hidden = shown > 0;
    }
    if (searchEl) searchEl.addEventListener("input", applyFilter);

    var saveBtn = box.querySelector("#dev-extra-save");
    var msg = box.querySelector("#dev-extra-msg");
    if (saveBtn) saveBtn.addEventListener("click", function () {
      var payload = {};
      var errors = [];
      DEV_SETTINGS.forEach(function (grp) {
        grp.items.forEach(function (meta) {
          if (meta.type === "readonly" || !cache.devDirty[meta.key]) return;
          var el = box.querySelector('[data-dev-key="' + meta.key + '"]');
          if (!el) return;
          if (meta.type === "bool") payload[meta.key] = !!el.checked;
          else if (meta.type === "select") payload[meta.key] = el.value;
          else if (meta.type === "number") {
            if (String(el.value).trim() === "") { errors.push(meta.label + " 값을 입력해 주세요."); return; }
            var n = Number(el.value);
            if (!isFinite(n)) { errors.push(meta.label + " 은(는) 숫자여야 해요."); return; }
            payload[meta.key] = n;
          } else if (meta.type === "json") {
            var text = String(el.value || "").trim();
            if (!text) payload[meta.key] = null;
            else {
              try {
                var parsed = JSON.parse(text);
                if (parsed !== null && (typeof parsed !== "object" || Array.isArray(parsed))) { errors.push(meta.label + " 은(는) JSON 객체 또는 null 이어야 해요."); return; }
                payload[meta.key] = parsed;
              } catch (err) { errors.push(meta.label + " JSON 형식이 올바르지 않아요."); }
            }
          } else payload[meta.key] = el.value;
        });
      });
      if (errors.length) { if (msg) { msg.textContent = errors[0]; msg.className = "meta-line err-text"; } if (H.toast) H.toast(errors[0]); return; }
      if (!Object.keys(payload).length) { if (H.toast) H.toast("바꾼 항목이 없어요"); return; }
      saveBtn.disabled = true;
      H.api("/api/settings", { method: "PUT", body: payload }).then(function (s2) {
        cache.snapshot = s2;
        if (H.state) H.state.settings = s2;
        cache.devDirty = {};
        box.querySelectorAll(".dev-group-card[open]").forEach(function (d) { prevOpen[d.getAttribute("data-group-key")] = true; });
        renderDevExtra(root, s2);
        if (H.toast) H.toast("개발자 고급 값을 저장했어요");
      }).catch(function (err) {
        saveBtn.disabled = false;
        if (msg) { msg.textContent = errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요."); msg.className = "meta-line err-text"; }
        if (H.toast) H.toast(errText(err, "저장하지 못했어요. 잠시 후 다시 시도해 주세요."));
      });
    });
  }

  function renderSimpleSoul(root) {
    var H = window.Broccoli || {};
    var box = root.querySelector("#simple-soul-section");
    if (!box) return;
    H.api("/api/soul").then(function (st) {
      var presets = (st && st.presets) || [];
      if (!presets.length) { box.innerHTML = '<p class="field-hint">말투·성격 프리셋을 불러오지 못했어요. [기억·성격] 화면에서 다시 시도해 주세요.</p>'; return; }
      var cur = presets.filter(function (p) { return p.id === st.preset; })[0];
      box.innerHTML = [
        '<div class="section-head-row"><span class="field-hint">지금 말투: <strong>' + H.esc(cur ? cur.label : (st.preset || "기본")) + '</strong>' +
        (st.modified ? ' <span class="badge stale">직접 수정함</span>' : '') + '</span>' +
        '<button class="btn small" type="button" id="simple-soul-open">기억·성격 화면 열기</button></div>',
        '<div class="preset-row">' + presets.map(function (p) {
          return '<button class="preset-btn' + (p.id === st.preset ? " active" : "") + '" type="button" data-simple-soul="' + H.esc(p.id) + '">' +
            '<span class="pre-name">' + H.esc(p.label) + '</span><span class="pre-desc">' + H.esc(p.description) + '</span></button>';
        }).join("") + '</div>',
        '<p class="field-hint" style="margin-top:8px">프리셋을 고르면 말투·성격이 바로 바뀌어요. 세부 편집은 [기억·성격] 화면에서 할 수 있어요.</p>'
      ].join("");
      var openBtn = box.querySelector("#simple-soul-open");
      if (openBtn) openBtn.addEventListener("click", function () {
        if (H.showView) H.showView("memory", "soul");
      });
      box.querySelectorAll("[data-simple-soul]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var preset = btn.getAttribute("data-simple-soul");
          async function apply(overwrite) {
            var res = await H.api("/api/soul/preset", { method: "POST", body: { preset: preset, overwrite: overwrite } });
              if (res && res.needs_confirm) {
                if (!(await window.BroccoliModal.confirm("지금 쓰는 성격 내용을 프리셋으로 덮어쓸까요?", { title: "성격 덮어쓰기", confirmText: "덮어쓰기" }))) return null;
                return apply(true);
              }
              if (res && res.ok === false) return null;
              H.toast("말투·성격 프리셋을 적용했어요");
              return H.loadSettings().then(function (s2) { if (s2) { cache.snapshot = s2; if (H.state) H.state.settings = s2; } renderSimpleSoul(root); });
          }
          apply(false).catch(function (err) { H.toast(errText(err, "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.")); });
        });
      });
    }).catch(function (err) {
      box.innerHTML = '<p class="field-hint">' + H.esc(errText(err, "성격 정보를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.")) + '</p>';
    });
  }

  /* M4-6: 설정 홈은 '세부 설정 목록'만 보여 주고, 항목을 누르면 팝업에서 수정·저장한다. */
  var SETTINGS_CATEGORIES = [
    { id: "usage", mode: "simple", title: "사용량", desc: "오늘·이번 달 사용량과 월 한도", nodes: ["#usage-detail", "#usage-foot"] },
    { id: "ai", mode: "simple", title: "AI 연결", desc: "AI 서비스·API 키·모델 선택", nodes: ["#ai-section"] },
    { id: "soul", mode: "simple", title: "말투·성격", desc: "콜리의 성격 프리셋 고르기", nodes: ["#simple-soul-section"] },
    { id: "voice", mode: "simple", title: "음성 · PTT", desc: "누르고 말해 명령하기 · 음성 인식 방식 · 말풍선", nodes: ["#voice-section"] },
    { id: "behavior", mode: "simple", title: "동작", desc: "언제 물어볼지·화면 테마·알림음·허용 폴더", nodes: ["#behavior-section"] },
    { id: "browser", mode: "simple", title: "브라우저", desc: "브라우저로 일하게 하기, 브라우저 데이터 지우기", nodes: ["#browser-section"] },
    { id: "quick", mode: "simple", title: "자주 쓰는 프롬프트", desc: "/단축어로 불러올 문장 관리", nodes: ["#quick-commands-section"] },
    { id: "safety", mode: "simple", title: "안전·정리", desc: "다시 묻지 않기로 기억한 동작·전화번호 가리기", nodes: ["#safety-section"] },
    { id: "backup", mode: "simple", title: "백업·복원", desc: "전체 백업 저장과 복원", nodes: ["#backup-section"] },
    { id: "advanced", mode: "simple", title: "고급", desc: "내 자료·스킬·기억·예약, 사용량·알아서 끝까지 모드", nodes: ["#advanced-section"] },
    { id: "keys", mode: "dev", title: "외부 API 키", desc: "스킬이 쓰는 이름 있는 API 키 금고", nodes: ["#keys-section"] },
    { id: "mcp", mode: "dev", title: "MCP 서버", desc: "외부 도구 서버 등록과 도구 권한", nodes: ["#mcp-section"] },
    { id: "m34", mode: "dev", title: "모델·도구", desc: "보조 모델·폴백·폴더 지침·외부 스킬·상태 진단", nodes: ["#m34-section"] },
    { id: "m37", mode: "dev", title: "이미지·파일 · 자율 목표", desc: "첨부 한도·이미지 압축·자율 목표 최대 턴/시간", nodes: ["#m37-section"] },
    { id: "m37b", mode: "dev", title: "로컬 LLM · 업데이트", desc: "로컬 서버 자동 감지·포트·업데이트 확인", nodes: ["#m37b-section"] },
    { id: "dev-extra", mode: "dev", title: "개발자 고급 값", desc: "기본 화면에 없는 " + countDevExtraItems() + "개 세부 설정: 그룹별 접기·검색", nodes: ["#dev-extra-section"] }
  ];

  var settingsModalState = { cat: null, lastFocus: null, keyHandler: null };

  function settingsCategoryById(id) {
    return SETTINGS_CATEGORIES.filter(function (c) { return c.id === id; })[0] || null;
  }

  function closeSettingsCategory(root, restoreFocus) {
    var modal = root && root.querySelector("#settings-modal-root");
    if (!modal) return;
    if (settingsModalState.cat) {
      if (settingsModalState.cat.id === "advanced") {
        /* v0.8.0: 설정 > 고급 팝업을 닫으면 옮겨 둔 도구 DOM 을 body 의 숨김 자리로 돌려놓는다. */
        var advDock = document.getElementById("advanced-dock");
        if (advDock) { advDock.hidden = true; document.body.appendChild(advDock); }
      }
      var store = root.querySelector("#settings-sections-store");
      settingsModalState.cat.nodes.forEach(function (sel) {
        var el = root.querySelector(sel);
        if (el && store) store.appendChild(el);
      });
    }
    modal.hidden = true;
    modal.removeAttribute("data-cat");
    var pageEl2 = root.querySelector(".page");
    if (pageEl2) pageEl2.classList.remove("has-settings-modal");
    var body = modal.querySelector("#settings-modal-body");
    if (body) body.innerHTML = "";
    if (settingsModalState.keyHandler) {
      document.removeEventListener("keydown", settingsModalState.keyHandler, true);
      settingsModalState.keyHandler = null;
    }
    var last = settingsModalState.lastFocus;
    settingsModalState.cat = null;
    settingsModalState.lastFocus = null;
    if (restoreFocus !== false && last && typeof last.focus === "function") {
      try { last.focus(); } catch (err) { /* ignore */ }
    }
  }

  function openSettingsCategory(root, catId) {
    var cat = settingsCategoryById(catId);
    if (!cat) return;
    if (cat.mode === "dev" && currentUiMode() !== "developer") return;
    var modal = root.querySelector("#settings-modal-root");
    var body = modal && modal.querySelector("#settings-modal-body");
    if (!modal || !body) return;
    if (!modal.hidden) closeSettingsCategory(root, false);
    settingsModalState.cat = cat;
    settingsModalState.lastFocus = document.activeElement;
    body.innerHTML = "";
    cat.nodes.forEach(function (sel) {
      var el = root.querySelector(sel);
      if (el) body.appendChild(el);
    });
    if (cat.id === "advanced") {
      /* v0.8.0: 설정 > 고급 카테고리로 옮긴 화면 메뉴·모델 선택·생각 깊이·사용량·알아서 끝까지 모드 도구를 보여 준다. */
      var dock = document.getElementById("advanced-dock");
      var advSection = body.querySelector("#advanced-section");
      if (dock && advSection) { dock.hidden = false; advSection.appendChild(dock); }
    }
    var titleEl = modal.querySelector("#settings-modal-title");
    var descEl = modal.querySelector("#settings-modal-desc");
    if (titleEl) titleEl.textContent = cat.title;
    if (descEl) descEl.textContent = cat.desc;
    modal.hidden = false;
    modal.setAttribute("data-cat", cat.id);
    var pageEl = root.querySelector(".page");
    if (pageEl) pageEl.classList.add("has-settings-modal");
    var panel = modal.querySelector(".settings-cat-modal");
    if (panel) panel.scrollTop = 0;
    if (body) body.scrollTop = 0;

    settingsModalState.keyHandler = function (e) {
      var m = root.querySelector("#settings-modal-root");
      if (!m || m.hidden) {
        document.removeEventListener("keydown", settingsModalState.keyHandler, true);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault(); e.stopPropagation();
        closeSettingsCategory(root, true);
        return;
      }
      if (e.key === "Tab") {
        var box = m.querySelector(".settings-cat-modal");
        if (!box) return;
        var items = Array.prototype.slice.call(box.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])'))
          .filter(function (el) { return !el.disabled && el.offsetParent !== null; });
        if (!items.length) return;
        var first = items[0], last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", settingsModalState.keyHandler, true);
    var closeBtn = modal.querySelector("#settings-modal-close");
    if (closeBtn) closeBtn.focus();
  }

  window.BroccoliViews.settings = function renderSettings(root) {
    var H = window.Broccoli || {};
    var ph = window.phIcon || function () { return ""; };
    var catCards = SETTINGS_CATEGORIES.map(function (cat) {
      var dev = cat.mode === "dev" ? ' data-mode="dev"' : "";
      return '<button class="settings-cat-card' + (cat.mode === "dev" ? " is-dev" : "") + '" type="button" data-cat-id="' + cat.id + '"' + dev + '>' +
        '<span class="settings-cat-main"><strong class="settings-cat-title">' + H.esc(cat.title) + '</strong>' +
        '<span class="settings-cat-desc">' + H.esc(cat.desc) + '</span></span>' +
        '<span class="settings-cat-arrow" aria-hidden="true">›</span></button>';
    }).join("\n");
    root.innerHTML = [
      '<div class="page wide">',
      '  <div class="page-head">',
      '    <h2 class="page-title">설정</h2>',
      '    <button class="btn small" type="button" id="btn-reopen-onboarding">' + ph("sparkle") + ' 시작 마법사 다시 열기</button>',
      '  </div>',
      '  <p class="page-desc">항목을 누르면 팝업에서 바꾸고 저장할 수 있어요.</p>',

      '  <div class="panel mode-bar" id="ui-mode-bar">',
      '    <div class="mode-bar-text">',
      '      <strong id="ui-mode-title">일반 사용자 모드</strong>',
      '      <p class="field-hint" id="ui-mode-desc">처음 쓰는 분을 위한 화면이에요. 꼭 필요한 설정만 보여요.</p>',
      '    </div>',
      '    <label class="dev-switch">',
      '      <input type="checkbox" id="set-dev-mode" role="switch" aria-checked="false" />',
      '      <span class="dev-switch-track" aria-hidden="true"></span>',
      '      <span class="dev-switch-label">개발자 모드</span>',
      '    </label>',
      '  </div>',

      '  <div class="group-label section-head-row settings-cat-head"><span>세부 설정 목록</span><span class="badge" id="settings-cat-count">' + SETTINGS_CATEGORIES.length + '개 분류</span></div>',
      '  <p class="field-hint settings-cat-hint" id="settings-cat-hint">자주 쓰는 설정만 모았어요. 항목을 누르면 팝업에서 바꾸고 저장할 수 있어요.</p>',
      '  <div class="settings-cat-grid" id="settings-cat-list">' + catCards + '</div>',

      /* 실제 설정 DOM — 설정 홈에서는 숨겨 두고, 카테고리 팝업이 열릴 때 해당 노드만 옮겨 보여 준다. */
      '  <div id="settings-sections-store" hidden>',
      '    <div class="group-label" id="usage-section">사용량</div>',
      '    <div class="usage-detail" id="usage-detail" tabindex="-1">',
      '      <div class="usage-cards">',
      '        <div class="usage-card"><div class="usage-card-k">오늘</div><div class="usage-card-v" id="usage-today-cost">₩0</div><div class="usage-card-d" id="usage-today-detail">호출 0회 · 토큰 0</div></div>',
      '        <div class="usage-card"><div class="usage-card-k">이번 달</div><div class="usage-card-v" id="usage-month-cost">₩0</div><div class="usage-card-d" id="usage-month-detail">호출 0회 · 토큰 0</div></div>',
      '      </div>',
      '      <div class="group" data-mode="dev"><div class="table-wrap" id="usage-table-wrap"><div class="usage-empty">사용 기록을 불러오는 중…</div></div></div>',
      '    </div>',
      '    <p class="usage-foot" id="usage-foot">비용은 공급자 단가로 계산한 추정값입니다.</p>',

      '    <div class="group-label">AI 연결</div>',
      '    <div id="ai-section"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label">말투·성격</div>',
      '    <div id="simple-soul-section" class="panel"><p class="meta-line">불러오는 중…</p></div>',

      '    <div class="group-label">음성 · PTT</div>',
      '    <div id="voice-section"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label">동작</div>',
      '    <div class="group-label" id="browser-section-label">브라우저</div>',
      '    <div id="browser-section"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',
      '    <div id="behavior-section"></div>',

      '    <div class="group-label">자주 쓰는 프롬프트</div>',
      '    <div id="quick-commands-section"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label" data-mode="dev">외부 API 키</div>',
      '    <div id="keys-section" data-mode="dev"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label" data-mode="dev">MCP 서버</div>',
      '    <div id="mcp-section" data-mode="dev"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label">백업·복원</div>',
      '    <div id="backup-section"></div>',

      '    <div class="group-label">안전·정리</div>',
      '    <div id="safety-section"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label">고급</div>',
      '    <div id="advanced-section"><p class="field-hint">내 자료·스킬·기억·예약 화면과 사용량, 알아서 끝까지 모드를 여기서 열 수 있어요.</p></div>',

      '    <div class="group-label" data-mode="dev">모델·도구</div>',
      '    <div id="m34-section" data-mode="dev"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label" data-mode="dev">이미지·파일 · 자율 목표</div>',
      '    <div id="m37-section" data-mode="dev"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label" data-mode="dev">로컬 LLM · 업데이트</div>',
      '    <div id="m37b-section" data-mode="dev"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',

      '    <div class="group-label" data-mode="dev">개발자 고급 값 (기본 화면에 없는 세부 설정)</div>',
      '    <div id="dev-extra-section" data-mode="dev"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',
      '  </div>',

      '  <div class="group-label">앱 정보 · 업데이트</div>',
      '  <div id="app-info-section"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',
      '  <div class="group-label">지금 이 앱</div>',
      '  <ul class="group" role="list">',
      '    <li class="row"><span class="row-k">데이터 폴더</span><span class="row-v mono" id="settings-data-dir">%LOCALAPPDATA%\\\\Broccoli</span></li>',
      '    <li class="row" data-mode="dev"><span class="row-k">서버 주소</span><span class="row-v">127.0.0.1 전용 (외부 접속 불가)</span></li>',
      '    <li class="row" data-mode="dev"><span class="row-k">데이터 저장</span><span class="row-v">SQLite 파일 1개 · 스키마 v13</span></li>',
      '    <li class="row" data-mode="dev"><span class="row-k">브라우저</span><span class="row-v" id="settings-browser-status">확인 중…</span></li>',
      '    <li class="row"><span class="row-k">버전</span><span class="row-v" id="settings-app-version">v…</span></li>',
      '  </ul>',

      '  <div class="modal-root settings-modal-root" id="settings-modal-root" hidden>',
      '    <div class="modal settings-cat-modal" role="dialog" aria-modal="true" aria-labelledby="settings-modal-title">',
      '      <div class="modal-head settings-modal-head">',
      '        <div><h2 class="modal-title" id="settings-modal-title"></h2><p class="modal-sub" id="settings-modal-desc" style="margin:4px 0 0"></p></div>',
      '        <button class="icon-btn" type="button" id="settings-modal-close" aria-label="설정 팝업 닫기" title="닫기">✕</button>',
      '      </div>',
      '      <div class="settings-modal-body" id="settings-modal-body"></div>',
      '    </div>',
      '  </div>',
      '</div>'
    ].join("\n");

    var reopen = root.querySelector("#btn-reopen-onboarding");
    if (reopen) reopen.addEventListener("click", function () { window.Broccoli.openOnboarding(); });
    var devToggle = root.querySelector("#set-dev-mode");
    if (devToggle) devToggle.addEventListener("change", function () {
      /* 색상·손잡이를 클릭 즉시 반영(:checked 스타일 지연/캐시 의존 제거) */
      var sw = devToggle.closest(".dev-switch");
      if (sw) sw.classList.toggle("is-on", devToggle.checked);
      setUiMode(root, devToggle.checked ? "developer" : "simple");
    });
    var modalClose = root.querySelector("#settings-modal-close");
    if (modalClose) modalClose.addEventListener("click", function () { closeSettingsCategory(root, true); });
    var modalRoot = root.querySelector("#settings-modal-root");
    if (modalRoot) modalRoot.addEventListener("mousedown", function (e) {
      if (e.target === modalRoot) closeSettingsCategory(root, true);
    });
    root.querySelectorAll(".settings-cat-card").forEach(function (btn) {
      btn.addEventListener("click", function () { openSettingsCategory(root, btn.getAttribute("data-cat-id")); });
    });
    applyUiMode(root, currentUiMode());

    loadUsageDetail(root);
    renderSimpleSoul(root);
    renderQuickCommands(root);
    renderKeys(root);
    renderMcp(root);
    renderBackup(root);
    renderSafety(root);
    renderM34(root);
    if (window.BroccoliVoice && typeof window.BroccoliVoice.render === "function") window.BroccoliVoice.render(root, H);
    loadBrowserStatus(root);
    H.api("/api/onboarding").then(function (ob) {
      var el = root.querySelector("#settings-data-dir");
      if (el && ob && ob.data_dir && ob.data_dir.path) { el.textContent = ob.data_dir.path; el.title = ob.data_dir.path; }
      var verEl = root.querySelector("#settings-app-version");
      var appVer = (H.state && H.state.server && H.state.server.version) || (cache.snapshot && cache.snapshot.version) || "";
      if (verEl && appVer) verEl.textContent = "v" + appVer;
    }).catch(function () {});
    cache.models = []; cache.modelsProvider = null; cache.test = null;
    reload(root).then(function (snap) {
      var active = cache.provider;
      if (active) loadModels(root, active, false);
    });
  };

  /* v0.6.2(B5): app.js 사용량 위젯에서 설정 '사용량' 팝업을 바로 열 수 있게 노출한다. */
  window.BroccoliSettings = {
    openCategory: function (catId) {
      var root = document.getElementById("view");
      if (root) openSettingsCategory(root, catId);
    },
    closeCategory: function () {
      var root = document.getElementById("view");
      if (root) closeSettingsCategory(root, true);
    }
  };

})();
