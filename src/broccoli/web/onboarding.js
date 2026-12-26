/* v0.5.5 첫 실행 시작 — Google 무료 키로 바로 시작하는 심플한 흐름.
 * - 첫 화면: Google 계정으로 무료 시작(기본) 하나 + [이미 다른 AI 키가 있어요] 보조 경로 + [나중에 할게요].
 * - 화면 모드·말투·데이터 폴더·저장 방식은 기본값으로 자동 세팅하고 설정에 위임한다(단계 축소).
 * - Google 경로: 온보딩 모달을 닫고 Gemini 연결 마법사(단일 1/3→3/3 번호)만 띄운다(모달 위 모달 금지).
 * - 직접 입력 경로: 키 미입력 시 [다음] 비활성화 → 연결 확인·모델 자동 선택 → [시작하기].
 * API: /api/settings, /api/providers/*, /api/soul/preset, /api/onboarding. */
(function () {
  "use strict";

  var ob = { step: 1, manual: false, providers: [], provider: "gemini", models: [], model: "", busy: false, test: null, error: "",
             voice: {}, voiceEngine: "", hotkey: "" };

  function H() { return window.Broccoli; }
  function ph(name) { return window.phIcon ? window.phIcon(name) : ""; }
  function Vault() { return window.BroccoliVault || {}; }
  function stripModels(id) { return Vault().stripModelsPrefix ? Vault().stripModelsPrefix(id) : String(id == null ? "" : id).replace(/^models\//, ""); }
  /* 키 저장 성공: 스크램블 잠금 + 체크마크 / 실패: ±6px 250ms 흔들림 (공통 vault_ux) */
  function lockKey(input, len) {
    if (!input || !Vault().scrambleLock) return Promise.resolve();
    var statusEl = document.getElementById("onb-key-status");
    return Promise.resolve(Vault().scrambleLock(input, { length: len || 8, messageHost: statusEl }));
  }
  function shakeKeyInput() {
    var input = document.getElementById("onb-key");
    if (input && Vault().shake) Vault().shake(input);
  }
  /* 기본 모델 선택 — 서버가 정한 primary 우선, Gemini 는 고성능(비-lite flash) → 추천(lite) 순 */
  function pickModelId(def, models, keyRes) {
    var ids = (models || []).map(function (m) { return stripModels(m && m.id ? m.id : m); }).filter(Boolean);
    var pref = keyRes && keyRes.primary && keyRes.primary.model ? stripModels(keyRes.primary.model) : "";
    if (pref && ids.indexOf(pref) >= 0) return pref;
    if (def && def.id === "gemini") {
      var high = ids.filter(function (id) { return Vault().modelTag && Vault().modelTag(id) === "고성능"; })[0];
      if (high) return high;
      var lite = ids.filter(function (id) { return Vault().modelTag && Vault().modelTag(id) === "빠름 · 추천"; })[0];
      if (lite) return lite;
    }
    return ids[0] || "";
  }
  function defaultPreset() {
    var st = H().state || {};
    return (st.onboarding && st.onboarding.default_preset) || "friendly";
  }

  function root() { return document.getElementById("modal-root"); }

  function initProviders(snap) {
    if (!snap) return;
    ob.providers = snap.providers || [];
    var cur = snap.settings && snap.settings["llm.provider"];
    ob.provider = cur || "gemini";
  }

  function open() {
    var r = root();
    if (!r) return;
    r.hidden = false;
    ob.step = 1; ob.manual = false; ob.models = []; ob.model = ""; ob.busy = false; ob.test = null; ob.error = "";
    ob.voice = {}; ob.voiceEngine = ""; ob.hotkey = "";
    var state = H().state || {};
    initProviders(state.settings || {});
    paint();
    /* 설정 스냅샷이 비어 있으면(재시작 직후) 한 번 더 불러와 공급자·키 상태를 채운다. */
    if (!ob.providers.length && typeof H().loadSettings === "function") {
      H().loadSettings().then(function (s2) {
        if (!s2) return;
        var mr = root();
        if (!mr || mr.hidden) return;
        initProviders(s2);
        if (ob.step === 1) paint();
      }).catch(function () {});
    }
  }

  function close() {
    var r = root();
    if (r) { r.hidden = true; r.innerHTML = ""; }
  }

  function currentProvider() {
    return ob.providers.filter(function (p) { return p.id === ob.provider; })[0] ||
      { id: ob.provider || "gemini", name: "Google Gemini", needs_key: true, has_key: false, needs_base_url: false };
  }

  function applySoul(overwrite) {
    return H().api("/api/soul/preset", { method: "POST", body: { preset: defaultPreset(), overwrite: overwrite } }).then(function (res) {
      if (res && res.needs_confirm) {
        /* v0.6.2(B3): 기존 성격 내용을 자동으로 덮어쓰지 않고 사용자가 확인한 경우에만 덮어쓴다. */
        return window.BroccoliModal.confirm("지금 쓰는 성격 내용을 기본 프리셋으로 덮어쓸까요?", { title: "성격 덮어쓰기", confirmText: "덮어쓰기" })
          .then(function (ok) { return ok ? applySoul(true) : res; });
      }
      return res;
    });
  }

  function alreadyOnboarded() {
    var st = H().state || {};
    if (st.onboarding && st.onboarding.done) return true;
    var s = st.settings && st.settings.settings;
    return !!(s && s.onboarding_done === true);
  }

  /* 완료: 모드(일반)·테마(시스템)·저장 방식(자동)은 첫 실행에서만 기본값으로 세팅한다.
     이미 온보딩을 마친 뒤 [시작 마법사 다시 열기]로 들어온 경우에는 기존 SOUL.md·모드·테마·저장 방식을 건드리지 않는다. */
  function finish(extra, toastText) {
    close();
    var firstRun = !alreadyOnboarded();
    var chain = Promise.resolve();
    if (firstRun) {
      chain = chain.then(function () { return applySoul(false); });
    }
    return chain.then(function () {
      var body = Object.assign({}, extra || {});
      if (firstRun) {
        Object.assign(body, {
          onboarding_done: true, "ui.mode": "simple", theme: "system",
          skill_save_mode: "auto", memory_save_mode: "auto"
        });
      }
      if (!Object.keys(body).length) return null;
      return H().api("/api/settings", { method: "PUT", body: body });
    }).then(function () {
      return H().loadOnboardingState();
    }).then(function () {
      return H().onboardingFinished(false);
    }).then(function () {
      if (toastText) H().toast(toastText);
    });
  }

  function skip() {
    /* v0.5.5: '나중에'도 완료로 기록해 다음 실행에서 같은 마법사가 반복되지 않게 한다.
       채팅 화면의 연결 배너에서 AI를 언제든 연결할 수 있다. */
    finish({}, "설정에서 언제든 AI를 연결할 수 있어요.").catch(function () {
      H().onboardingFinished(false);
    });
  }

  function startGoogle() {
    if (!window.BroccoliGeminiWizard) {
      H().toast("연결 마법사를 불러오지 못했어요. 설정에서 AI를 연결해 주세요.");
      return;
    }
    /* 모달 위 모달 번호 충돌 제거 — 온보딩을 닫고 연결 마법사만 띄운다. 취소하면 온보딩으로 돌아온다. */
    /* v0.6.0: 좌측 [Google 계정으로 무료 시작] → quick-setup mode:'free' (flash-lite 메인·보조) */
    close();
    window.BroccoliGeminiWizard.open({
      manual: false,
      mode: "free",
      onDone: function () {
        /* v0.8.6: AI 연결 뒤 음성 제어·음성 엔진 선택 단계를 거쳐 시작한다. */
        enterVoiceStep();
        return null;
      },
      onCancel: function () { open(); }
    });
  }

  function canProceedManual() {
    var def = currentProvider();
    if (!def.needs_key || def.has_key) return true;
    var input = document.getElementById("onb-key");
    return !!(input && (input.value || "").trim().length >= 8);
  }

  /* v0.6.0 파트 B: 버튼 텍스트 상태 스왑(다음 → 확인 중… → 시작하기/완료) — 공통 vault 헬퍼 */
  function setNextLabel(btn, text) {
    if (!btn) return;
    if (btn.getAttribute("data-motion-label") === text) return;
    btn.setAttribute("data-motion-label", text);
    if (Vault().setButtonState) Vault().setButtonState(btn, text);
    else btn.textContent = text;
  }

  function syncNextState() {
    var btn = document.getElementById("onb-next");
    var back = document.getElementById("onb-back");
    if (!btn) return;
    if (ob.step === "voice") {
      btn.hidden = false;
      setNextLabel(btn, "시작하기");
      btn.disabled = !!ob.busy;
      if (back) { back.hidden = false; back.textContent = "이전"; }
      return;
    }
    if (ob.step === 2) {
      btn.hidden = false;
      setNextLabel(btn, ob.busy ? "확인 중…" : "다음");
      btn.disabled = ob.busy;
      if (back) { back.hidden = false; back.textContent = "이전"; }
      return;
    }
    if (ob.manual) {
      btn.hidden = false;
      setNextLabel(btn, ob.busy ? "확인 중…" : "다음");
      btn.disabled = ob.busy || !canProceedManual();
      if (back) { back.hidden = false; back.textContent = "← 서비스 다시 고르기"; }
    } else {
      btn.hidden = true;
      setNextLabel(btn, "시작하기");
      btn.disabled = ob.busy;
      if (back) { back.hidden = true; }
    }
  }

  function paint() {
    var r = root();
    if (!r) return;
    r.innerHTML = '<div class="modal onb-modal" role="dialog" aria-modal="true" aria-label="브로콜리 시작하기">' +
      '<div class="modal-head"><h2 class="modal-title" id="onb-title"></h2></div>' +
      '<div class="modal-body" id="onb-body"></div>' +
      '<div class="modal-foot">' +
      '  <button class="btn ghost small" type="button" id="onb-skip">나중에 할게요</button>' +
      '  <span class="spacer"></span>' +
      '  <button class="btn" type="button" id="onb-back" hidden>이전</button>' +
      '  <button class="btn primary" type="button" id="onb-next">시작하기</button>' +
      '</div></div>';
    var skipBtn = r.querySelector("#onb-skip");
    if (skipBtn) skipBtn.addEventListener("click", skip);
    var backBtn = r.querySelector("#onb-back");
    if (backBtn) backBtn.addEventListener("click", function () {
      if (ob.step === "voice") {
        ob.error = "";
        if (ob.manual) { ob.step = 2; } else { ob.step = 1; ob.manual = false; }
        paint();
      }
      else if (ob.step === 2) { ob.step = 1; ob.manual = true; ob.error = ""; paint(); }
      else if (ob.manual) { ob.manual = false; ob.error = ""; paint(); }
    });
    var nextBtn = r.querySelector("#onb-next");
    if (nextBtn) nextBtn.addEventListener("click", next);
    if (ob.step === "voice") stepVoice();
    else if (ob.step === 2) stepDone(); else stepStart();
    syncNextState();
  }

  function title(text) {
    var el = document.getElementById("onb-title");
    if (el) el.textContent = text;
  }

  /* 1단계(기본): 좌(Google 무료 시작) · 우(BYOK 업체 선택) 2열 카드
     v0.6.0: 우측 '이미 다른 AI 키가 있어요' 목록에도 Google Gemini 경로를 분리해 명시한다(키 입력 → 고성능 메인). */
  var BYOK_OPTIONS = [
    { id: "gemini", label: "Google Gemini", hint: "이미 발급받은 API 키로 고성능 모델" },
    { id: "openai", label: "OpenAI", hint: "GPT 모델" },
    { id: "anthropic", label: "Anthropic", hint: "Claude 모델" },
    { id: "opengateway", label: "OpenGateway", hint: "여러 모델을 API 키 하나로" },
    { id: "custom", label: "직접 입력(OpenAI 호환)", hint: "사내 서버·호환 서버" },
    { id: "local", label: "내 PC(Ollama·LM Studio)", hint: "내 PC에서 무료로" }
  ];

  function stepStart() {
    var opts = ob.providers.map(function (p) {
      return '<option value="' + H().esc(p.id) + '"' + (p.id === ob.provider ? " selected" : "") + '>' + H().esc(p.name) + '</option>';
    }).join("");
    var def = currentProvider();
    var apiGuide = '<div class="onb-api-guide-box" id="onb-api-guide-box">' +
      '<div class="onb-api-guide-text"><strong>API 키 발급, 어렵지 않아요</strong>' +
      '<p>고른 업체의 API 키 발급 방법을 그림과 함께 차근차근 알려 드려요.</p></div>' +
      '<button class="btn small primary" type="button" id="onb-api-guide-open">API 키 발급 가이드</button></div>';
    var keyArea = def.needs_key
      ? '<div class="field"><label for="onb-key">' + H().esc(def.name) + ' API 키</label>' +
        '<input class="input" id="onb-key" type="password" autocomplete="off" spellcheck="false" placeholder="API 키를 붙여넣으세요" />' +
        '<p class="field-hint" id="onb-key-status" role="status" aria-live="polite"></p>' +
        (def.has_key ? '<p class="field-hint ok-text">API 키가 저장돼 있어요 (••••' + H().esc(def.last4 || "") + ')</p>' : '') + '</div>'
      : '';
    var baseArea = (def.needs_base_url || def.id === "custom" || def.id === "local")
      ? '<div class="field"><label for="onb-base">서버 주소</label><input class="input mono" id="onb-base" type="text" spellcheck="false" value="' +
        H().esc(def.base_url || def.base_url_default || "") + '" placeholder="' + H().esc(def.base_url_default || "http://127.0.0.1:11434/v1") + '" /></div>'
      : '';
    var smartNote = '<p class="onb-smart-note"><strong>스마트 모드(기본)</strong> — 읽기·정리는 바로 하고, 새로 쓰거나 삭제·외부 전송은 먼저 확인해요. 설정에서 바꿀 수 있어요.</p>';

    if (ob.manual) {
      title("AI 서비스 연결");
      document.getElementById("onb-body").innerHTML =
        '<p class="modal-sub">' + H().esc(def.name) + ' 연결에 필요한 정보를 입력해 주세요. API 키는 이 PC에만 안전하게 저장돼요.</p>' +
        '<div id="onb-manual-panel" class="onb-manual-panel"><div class="panel">' +
        apiGuide +
        '<div class="field"><label for="onb-provider">AI 서비스</label><select class="input" id="onb-provider">' + opts + '</select></div>' +
        keyArea + baseArea +
        '<p class="meta-line ' + (ob.test && !ob.test.ok ? "err-text" : "") + '" id="onb-test-msg" role="status">' +
        (ob.error ? H().esc(ob.error) : "") + '</p>' +
        '<p class="field-hint">API 키는 이 PC에만 암호화 저장되고, 화면에 다시 표시되지 않아요.</p>' +
        '</div></div>' + smartNote;
    } else {
      title("브로콜리 시작하기");
      var byokHtml = BYOK_OPTIONS.map(function (o) {
        return '<button class="onb-byok-item" type="button" data-onb-provider="' + H().esc(o.id) + '">' +
          '<span class="onb-byok-name">' + H().esc(o.label) + '</span>' +
          '<span class="onb-byok-hint">' + H().esc(o.hint) + '</span>' +
          '<span class="onb-byok-arrow" aria-hidden="true">→</span></button>';
      }).join("");
      document.getElementById("onb-body").innerHTML =
        '<p class="modal-sub">API 키 하나만 연결하면 바로 시작할 수 있어요. 나머지 설정은 알맞게 맞춰 두니 나중에 설정에서 언제든 바꿔도 돼요.</p>' +
        '<div class="onb-grid">' +
        '  <section class="panel onb-card onb-hero onb-card-google" aria-label="Google 계정으로 무료 시작">' +
        '    <span class="provider-badges"><span class="provider-badge recommended">처음이면 이걸 추천해요</span><span class="provider-badge free">카드 없이 무료 · 1분 완료</span></span>' +
        '    <strong class="onb-hero-title">Google 계정으로 무료 시작</strong>' +
        '    <p class="onb-hero-desc">구글 계정만 있으면 카드 등록 없이 무료로 쓸 수 있어요. 버튼을 누르면 API 키 만들기부터 연결·기본 모델 설정까지 차근차근 안내해 드려요.</p>' +
        '    <button class="btn primary onb-card-btn" type="button" id="onb-google-start">Google 계정으로 무료 시작</button>' +
        '  </section>' +
        '  <section class="panel onb-card onb-card-byok" aria-label="이미 다른 API 키가 있어요">' +
        '    <span class="provider-badges"><span class="provider-badge free">내가 쓰는 AI 연결</span></span>' +
        '    <strong class="onb-hero-title">이미 다른 API 키가 있어요</strong>' +
        '    <p class="onb-hero-desc">쓰고 있는 AI 서비스를 고르면 API 키 입력 화면으로 바로 넘어가요.</p>' +
        '    <div class="onb-byok-list" role="group" aria-label="지원하는 AI 서비스">' + byokHtml + '</div>' +
        '  </section>' +
        '</div>' + smartNote;
    }

    var gbtn = document.getElementById("onb-google-start");
    if (gbtn) gbtn.addEventListener("click", startGoogle);
    var byokBtns = document.querySelectorAll("[data-onb-provider]");
    Array.prototype.forEach.call(byokBtns, function (btn) {
      btn.addEventListener("click", function () {
        ob.provider = btn.getAttribute("data-onb-provider") || "openai";
        ob.manual = true; ob.test = null; ob.error = "";
        paint();
      });
    });
    var guideBtn = document.getElementById("onb-api-guide-open");
    if (guideBtn) guideBtn.addEventListener("click", function () {
      if (typeof H().openApiHelp === "function") H().openApiHelp(ob.provider);
    });
    var sel = document.getElementById("onb-provider");
    if (sel) sel.addEventListener("change", function () {
      ob.provider = sel.value; ob.test = null; ob.error = ""; paint();
    });
    var keyInput = document.getElementById("onb-key");
    if (keyInput) keyInput.addEventListener("input", syncNextState);
    if (ob.manual) syncNextState();
  }

  /* 2단계(직접 입력 완료): 기본값 요약 + 시작하기 */
  function stepDone() {
    title("준비가 끝났어요");
    var def = currentProvider();
    var modelLine = def.name + (ob.model ? " · " + stripModels(ob.model) : "");
    document.getElementById("onb-body").innerHTML =
      '<p class="modal-sub">AI 연결을 마쳤어요. 아래 기본값으로 시작하고, 모두 설정에서 언제든 바꿀 수 있어요.</p>' +
      '<ul class="check-list">' +
      '<li><strong>AI</strong>: ' + H().esc(modelLine) + '</li>' +
      '<li><strong>화면 모드</strong>: 일반 사용자 모드</li>' +
      '<li><strong>말투</strong>: 친근한 비서형(해요체) · [기억·성격]에서 바꿀 수 있어요</li>' +
      '<li><strong>저장 방식</strong>: 스킬·기억 자동 저장 — 설정에서 [물어보고 저장]으로 바꿀 수 있어요</li>' +
      '<li><strong>스마트 모드(기본)</strong>: 읽기·정리는 바로, 새로 쓰거나 삭제·외부 전송은 먼저 확인해요</li>' +
      '<li>대화·기억·스킬은 이 PC에만 저장돼요(서버·회원가입 없음)</li>' +
      '</ul>';
  }

  /* ── v0.8.6: 음성 제어(PTT)·음성 인식 엔진 선택 단계 ───────────── */
  function enterVoiceStep() {
    ob.step = "voice";
    ob.error = "";
    ob.busy = false;
    ob.voice = ob.voice || {};
    paint();
    H().api("/api/voice/status").then(function (st) {
      ob.voice = { info: st || {} };
      if (!ob.voiceEngine) {
        var info = ob.voice.info || {};
        var localInstalled = !!(info.local_installed || info.small_installed || info.large_installed);
        if (info.stt_backend === "local" && localInstalled) ob.voiceEngine = "local";
        else if (info.stt_backend === "openai" && info.openai_ready) ob.voiceEngine = "openai";
        else if (info.openai_ready) ob.voiceEngine = "openai";
        else if (localInstalled) ob.voiceEngine = "local";
        else ob.voiceEngine = "skip";
      }
      if (ob.step === "voice") paint();
    }).catch(function () {
      ob.voice = { info: {} };
      if (!ob.voiceEngine) ob.voiceEngine = "skip";
      if (ob.step === "voice") paint();
    });
  }

  function voiceComboFromEvent(e) {
    var mods = [];
    if (e.ctrlKey) mods.push("ctrl");
    if (e.shiftKey) mods.push("shift");
    if (e.altKey) mods.push("alt");
    if (e.metaKey) mods.push("win");
    var k = String(e.key || "");
    if (["Control", "Shift", "Alt", "Meta", "Escape"].indexOf(k) >= 0) return "";
    if (k === " ") k = "space";
    else if (k.indexOf("Arrow") === 0) k = k.slice(5).toLowerCase();
    else k = k.toLowerCase();
    mods.push(k);
    return mods.join("+");
  }

  function bindVoiceHotkeyBox() {
    var box = document.getElementById("onb-hotkey-box");
    var msg = document.getElementById("onb-hotkey-msg");
    if (!box) return;
    function showMsg(text, ok) {
      if (!msg) return;
      msg.textContent = text || "단축키를 누르는 동안만 마이크를 듣고, 떼면 명령을 실행해요.";
      msg.className = "field-hint" + (ok ? " ok-text" : "");
    }
    box.addEventListener("keydown", function (e) {
      if (e.key === "Tab") return;
      e.preventDefault();
      e.stopPropagation();
      var raw = voiceComboFromEvent(e);
      if (!raw) return;
      H().api("/api/voice/hotkey/validate", { method: "POST", body: { hotkey: raw } }).then(function (res) {
        if (res && res.ok) {
          ob.hotkey = res.hotkey;
          box.textContent = res.display || res.hotkey;
          box.classList.add("is-recording");
          showMsg("쓸 수 있는 단축키예요: " + (res.display || res.hotkey), true);
        } else {
          ob.hotkey = "";
          box.classList.remove("is-recording");
          showMsg((res && res.message) || "쓸 수 없는 단축키예요.", false);
        }
      }).catch(function () { showMsg("단축키를 확인하지 못했어요.", false); });
    });
    box.addEventListener("click", function () {
      box.textContent = "지금 원하는 단축키를 눌러 주세요";
      try { box.focus(); } catch (err) { /* ignore */ }
    });
    var clearBtn = document.getElementById("onb-hotkey-clear");
    if (clearBtn) clearBtn.addEventListener("click", function () {
      ob.hotkey = "";
      box.classList.remove("is-recording");
      box.textContent = "박스를 클릭한 뒤 원하는 단축키를 누르세요 (예: Ctrl+Space)";
      showMsg("", true);
    });
  }

  function stepVoice() {
    title("음성 제어 · 음성 인식");
    var info = (ob.voice && ob.voice.info) || {};
    var loaded = !!(ob.voice && ob.voice.info);
    var localOk = !!(info.small_installed || info.large_installed || info.local_installed);
    var openaiOk = !!info.openai_ready;
    var eng = ob.voiceEngine || "skip";
    var localHint = localOk
      ? "이 PC에서 무료로 동작해요. 설치가 이미 준비돼 있어요."
      : "아직 설치 전이에요. 시작한 뒤 설정 › 음성 · PTT에서 설치할 수 있어요.";
    var openaiHint = openaiOk
      ? "저장된 OpenAI API 키를 사용해요."
      : "OpenAI API 키가 있어야 쓸 수 있어요.";
    document.getElementById("onb-body").innerHTML =
      '<p class="modal-sub">단축키를 누르고 말해서 컴퓨터를 제어할 수 있어요. 지금 정하지 않아도 설정 › 음성 · PTT에서 언제든 바꿀 수 있어요.</p>' +
      '<div class="panel">' +
      '  <div class="field"><label>음성 인식 엔진</label>' +
      '    <label class="card-check"><input type="radio" name="onb-voice-engine" value="local"' + (eng === "local" ? " checked" : "") + (loaded && !localOk ? " disabled" : "") + ' /> <span><strong>로컬 Whisper</strong> <span class="field-soft">' + H().esc(loaded ? localHint : "확인 중…") + '</span></span></label>' +
      '    <label class="card-check"><input type="radio" name="onb-voice-engine" value="openai"' + (eng === "openai" ? " checked" : "") + (loaded && !openaiOk ? " disabled" : "") + ' /> <span><strong>OpenAI API</strong> <span class="field-soft">' + H().esc(loaded ? openaiHint : "확인 중…") + '</span></span></label>' +
      '    <label class="card-check"><input type="radio" name="onb-voice-engine" value="skip"' + (eng === "skip" ? " checked" : "") + ' /> <span><strong>나중에 정할게요</strong> <span class="field-soft">설정에서 언제든 고를 수 있어요.</span></span></label>' +
      '  </div>' +
      '  <div class="field"><label for="onb-hotkey-box">전역 단축키 (PTT)</label>' +
      '    <div class="voice-hotkey-capture" id="onb-hotkey-box" tabindex="0" role="button">' + (ob.hotkey ? H().esc(ob.hotkey) : "박스를 클릭한 뒤 원하는 단축키를 누르세요 (예: Ctrl+Space)") + '</div>' +
      '    <p class="field-hint" id="onb-hotkey-msg">단축키를 누르는 동안만 마이크를 듣고, 떼면 명령을 실행해요.</p>' +
      '    <button class="btn small" type="button" id="onb-hotkey-clear">단축키 비우기</button>' +
      '  </div>' +
      '  <label class="card-check"><input type="checkbox" id="onb-voice-enable" /> <span><strong>지금 바로 음성 제어(PTT) 켜기</strong> <span class="field-soft">단축키를 정한 경우에만 켜져요.</span></span></label>' +
      '</div>';
    document.querySelectorAll('input[name="onb-voice-engine"]').forEach(function (r) {
      r.addEventListener("change", function () { ob.voiceEngine = r.value; });
    });
    bindVoiceHotkeyBox();
  }

  function saveVoiceStep() {
    var info = (ob.voice && ob.voice.info) || {};
    var eng = ob.voiceEngine || "skip";
    var body = {};
    if (eng === "local" && (info.small_installed || info.large_installed || info.local_installed)) {
      body.stt_backend = "local";
      if (info.local_model) body.local_model = info.local_model;
    } else if (eng === "openai" && info.openai_ready) {
      body.stt_backend = "openai";
    }
    if (ob.hotkey) body.hotkey = ob.hotkey;
    var enableEl = document.getElementById("onb-voice-enable");
    if (enableEl && enableEl.checked) {
      if (!ob.hotkey) {
        H().toast("음성 제어를 켜려면 전역 단축키를 먼저 정해 주세요.");
      } else {
        body.enabled = true;
        body.mode = "ptt";
      }
    }
    if (!Object.keys(body).length) return Promise.resolve();
    return H().api("/api/voice/config", { method: "PUT", body: body }).catch(function (err) {
      H().toast((err && err.message) || "음성 설정을 저장하지 못했어요. 설정 › 음성 · PTT에서 다시 정해 주세요.");
      return null;
    });
  }

  function manualNext() {
    var def = currentProvider();
    var keyInput = document.getElementById("onb-key");
    var key = keyInput ? (keyInput.value || "").trim() : "";
    if (def.needs_key && !def.has_key && key.length < 8) {
      H().toast("API 키를 먼저 입력해 주세요.");
      shakeKeyInput();
      return;
    }
    var baseInput = document.getElementById("onb-base");
    var base = baseInput ? (baseInput.value || "").trim() : "";
    ob.busy = true; ob.error = ""; syncNextState();
    var keyRes = null;
    var keyLen = key.length;
    var chain = Promise.resolve();
    if (base) {
      var body = {};
      body["providers." + def.id + ".base_url"] = base;
      chain = chain.then(function () { return H().api("/api/settings", { method: "PUT", body: body }); });
    }
    if (key && def.needs_key) {
      chain = chain.then(function () {
        var payload = { api_key: key };
        /* v0.6.0: Gemini 키 저장 시 기본 모델(최신 비-lite flash + flash-lite)도 함께 맞춘다 */
        if (def.id === "gemini") payload.set_default = true;
        return H().api("/api/providers/" + encodeURIComponent(def.id) + "/key", { method: "POST", body: payload });
      }).then(function (res) {
        keyRes = res || null;
        key = "";
        if (keyInput) keyInput.value = "";
        /* 키 평문 제거 후 스크램블 잠금 + 체크마크 드로우 */
        return lockKey(keyInput, keyLen);
      });
    }
    chain.then(function () {
      return H().api("/api/settings", { method: "PUT", body: { "llm.provider": def.id } });
    }).then(function () {
      return H().api("/api/providers/" + encodeURIComponent(def.id) + "/test", { method: "POST", body: {} });
    }).then(function (res) {
      if (!res || !res.ok) {
        ob.busy = false;
        ob.error = (res && res.message) || "연결하지 못했어요. API 키와 서버 주소를 확인해 주세요.";
        paint();
        shakeKeyInput();
        return null;
      }
      return H().api("/api/providers/" + encodeURIComponent(def.id) + "/models").then(function (mres) {
        ob.models = ((mres && mres.models) || []).map(function (m) {
          return { id: stripModels(m && m.id ? m.id : m) };
        });
        return ob.models;
      });
    }).then(function (models) {
      if (models === null || models === undefined) return;
      if (!models.length) {
        ob.busy = false;
        ob.error = "연결은 됐지만 모델 목록을 받지 못했어요. 서버 주소를 확인하거나 설정에서 모델을 골라 주세요.";
        paint();
        return;
      }
      ob.model = pickModelId(def, models, keyRes);
      return H().api("/api/settings", { method: "PUT", body: { "llm.primary_model": { provider: def.id, model: ob.model } } })
        .then(function () { ob.busy = false; ob.step = 2; paint(); });
    }).catch(function (err) {
      ob.busy = false;
      ob.error = (err && err.message) || "연결하지 못했어요.";
      paint();
      shakeKeyInput();
    });
  }

  function next() {
    if (ob.busy) return;
    if (ob.step === "voice") {
      var btn = document.getElementById("onb-next");
      ob.busy = true;
      syncNextState();
      saveVoiceStep().then(function () {
        ob.busy = false;
        var goFinish = function () {
          finish({}, "시작할 준비가 됐어요. 콜리에게 물어보세요.").catch(function (err) {
            if (btn) { btn.disabled = false; setNextLabel(btn, "시작하기"); }
            H().toast(err.message);
          });
        };
        if (Vault().setButtonState) Vault().setButtonState(btn, "완료").then(goFinish);
        else goFinish();
      });
      return;
    }
    if (ob.step === 2) {
      /* v0.8.6: AI 연결을 마쳐도 바로 끝내지 않고 음성 제어·엔진 선택 단계를 거친다. */
      enterVoiceStep();
      return;
    }
    if (!ob.manual) { startGoogle(); return; }
    manualNext();
  }

  window.BroccoliOnboarding = { open: open, close: close };
})();
