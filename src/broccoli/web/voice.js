/* v0.8.1 PTT 음성 제어 · 음성 인식(STT) 설정 화면
 * - 켤 때마다 모드 선택 모달(PTT 기본 / 실시간 상시 작동 + 요금 경고)
 * - 최초 1회 전역 단축키 지정(키 캡처 + 마우스 측면 버튼, 서버 검증)
 * - 금고 OpenAI 키 자동 스캔 · 로컬 whisper.cpp 설치 · 테스트 버튼 강조
 */
(function () {
  "use strict";

  var S = {
    root: null, H: null, status: null, poll: null,
    captureHandler: null, captureMouseHandler: null,
    hotkeyCandidate: "", hotkeyForEnable: false, pendingMode: "",
    hotkeyArmed: false, captureKeyHandler: null,
    testHighlight: "", installTimer: null,
    micLoaded: false, micTimer: null, micTesting: false, cmdData: null, micSyncTimer: null,
    gpuScan: null, gpuBusy: false, setupPoll: null, fastLoaded: false, providers: []
  };

  function H() { return S.H || window.Broccoli || {}; }
  function byId(id) { return document.getElementById(id); }
  function esc(s) { return (H().esc ? H().esc(s) : String(s == null ? "" : s)); }
  function toast(msg) { if (H().toast) H().toast(msg); }

  var TOGGLE_FIELDS = [
    ["live_preview", "voice-opt-live", "말하는 동안 실시간으로 글자 보여 주기"],
    ["confirm_danger", "voice-opt-confirm", "위험한 명령(창 닫기·화면 잠금 등)은 1초 확인 뒤 실행"],
    ["overlay_enabled", "voice-opt-overlay", "우측 상단 말풍선 오버레이 보여 주기"],
    ["ai_fallback", "voice-opt-ai", "목록에 없는 말은 AI가 화면을 보며 조작(Drive)"],
    ["drive_enabled", "voice-opt-drive", "AI 화면 조작 도구 사용"],
    ["tts_ack_enabled", "voice-opt-tts", "짧은 확인음을 소리로 듣기 (기본 꺼짐 · 개인정보·메일 본문은 읽지 않아요)"],
    ["close_to_tray", "voice-opt-tray", "PTT가 켜져 있을 때 창을 닫으면 트레이에 남기기"]
  ];

  function sectionHtml() {
    var toggles = TOGGLE_FIELDS.map(function (item) {
      return '<label class="card-check voice-opt-row"><input type="checkbox" id="' + item[1] + '" data-voice-field="' + item[0] + '" /> ' + esc(item[2]) + '</label>';
    }).join("");
    return [
      '<div class="voice-panel">',
      '  <div class="panel voice-master">',
      '    <div class="voice-master-text"><strong>음성 제어 (PTT)</strong>',
      '      <p class="field-hint" id="voice-master-hint">켜면 전역 단축키를 누르고 말해서 컴퓨터를 제어해요. 즉시 명령 80종 이상은 요금 없이 바로 실행돼요.</p></div>',
      '    <label class="dev-switch"><input type="checkbox" id="voice-ptt-toggle" role="switch" aria-checked="false" />',
      '      <span class="dev-switch-track" aria-hidden="true"></span><span class="dev-switch-label">켜기</span></label>',
      '  </div>',
      '  <p class="field-hint voice-status-line" id="voice-status-line">상태를 확인하는 중…</p>',
      '  <div class="voice-block">',
      '    <h3 class="voice-h">전역 단축키</h3>',
      '    <div class="field-row voice-hotkey-row"><span class="voice-hotkey-pill" id="voice-hotkey-display">아직 없음</span>',
      '      <button class="btn small" type="button" id="voice-hotkey-change">단축키 정하기</button></div>',
      '    <p class="field-hint">허용: 마우스 측면·가운데 버튼 또는 Ctrl/Shift + 키 하나. Windows 기본 단축키(Ctrl+C 등)와 알파벳 단독은 쓸 수 없어요. 관리자 권한으로 연 앱 위에서는 Windows 정책상 단축키가 전달되지 않아요.</p>',
      '  </div>',
      '  <div class="voice-block">',
      '    <h3 class="voice-h">PC 마이크</h3>',
      '    <div class="field-row voice-mic-row"><label for="voice-mic-device">마이크 장치</label>',
      '      <select class="input" id="voice-mic-device" aria-label="마이크 장치"><option value="">기본 장치</option></select></div>',
      '    <div class="voice-mic-test">',
      '      <div class="voice-level" role="meter" aria-label="마이크 입력 볼륨"><span class="voice-level-fill" id="voice-mic-level-fill"></span></div>',
      '      <p class="field-hint" id="voice-mic-level-msg">마이크 테스트를 누르면 지금 들어오는 소리의 크기를 보여 줘요.</p>',
      '      <div class="voice-mic-actions">',
      '        <button class="btn small primary" type="button" id="voice-mic-test-btn">마이크 테스트</button>',
      '        <button class="btn small" type="button" id="voice-mic-record-btn">짧게 녹음해서 들어보기</button>',
      '        <audio id="voice-mic-audio" controls hidden></audio>',
      '      </div>',
      '    </div>',
      '  </div>',
      '  <div class="voice-block">',
      '    <h3 class="voice-h">무료 즉시 명령</h3>',
      '    <div class="voice-cmd-tools"><button class="btn small" type="button" id="voice-cmd-open">무료 명령어 예제 보기</button>',
      '      <span class="field-hint">AI 요금 없이 바로 실행되는 한국어 명령을 카테고리와 검색으로 찾아볼 수 있어요.</span></div>',
      '  </div>',
      '  <div class="voice-block">',
      '    <h3 class="voice-h">음성 인식 (STT)</h3>',
      '    <div class="voice-stt-grid">',
      '      <div class="voice-stt-box" id="voice-box-openai">',
      '        <div class="voice-stt-head"><strong>OpenAI 음성 인식</strong><span class="badge" id="voice-openai-badge">확인 중</span></div>',
      '        <p class="field-hint" id="voice-openai-desc"></p>',
      '        <label class="card-check"><input type="radio" name="voice-stt" id="voice-stt-openai" value="openai" /> <span id="voice-stt-openai-label">OpenAI 사용</span></label>',
      '        <div class="voice-key-row" id="voice-openai-key-row" hidden>',
      '          <input class="input" id="voice-openai-key" type="password" autocomplete="off" spellcheck="false" placeholder="OpenAI API 키를 붙여넣으세요" aria-label="OpenAI API 키" />',
      '          <button class="btn small primary" type="button" id="voice-openai-save">키 저장</button>',
      '        </div>',
      '        <button class="btn small" type="button" id="voice-openai-link">AI 연결 설정 열기</button>',
      '      </div>',
      '      <div class="voice-stt-box" id="voice-box-local">',
      '        <div class="voice-stt-head"><strong>로컬 whisper.cpp</strong><span class="badge" id="voice-local-badge">확인 중</span></div>',
      '        <p class="field-hint" id="voice-local-desc"></p>',
      '        <label class="card-check"><input type="radio" name="voice-stt" id="voice-stt-local" value="local" /> 로컬 whisper.cpp 사용</label>',
      '        <div class="voice-model-pick" role="radiogroup" aria-label="로컬 음성 모델 선택">',
      '          <label class="card-check voice-model-opt"><input type="radio" name="voice-local-model" id="voice-model-small" value="small" /> <span><strong>Small</strong> <span class="field-soft">CPU 전용 · 약 466MB</span></span></label>',
      '          <label class="card-check voice-model-opt"><input type="radio" name="voice-local-model" id="voice-model-large" value="large" /> <span><strong>Large-v3-turbo-q5_0</strong> <span class="field-soft">GPU 전용 · 약 574MB</span></span></label>',
      '        </div>',
      '        <div class="voice-gpu-box" id="voice-large-gpu-box" hidden>',
      '          <p class="field-hint voice-gpu-notice" id="voice-large-notice">Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요</p>',
      '          <div class="field-row voice-gpu-row">',
      '            <button class="btn small" type="button" id="voice-gpu-scan">그래픽 카드 스캔하기</button>',
      '            <span class="field-hint" id="voice-gpu-result" role="status"></span>',
      '          </div>',
      '        </div>',
      '        <button class="btn small" type="button" id="voice-local-install">로컬 whisper.cpp 설치</button>',
      '        <div class="voice-progress" id="voice-install-progress" hidden><span class="voice-progress-fill" id="voice-install-fill"></span></div>',
      '        <p class="field-hint" id="voice-install-msg"></p>',
      '      </div>',
      '    </div>',
      '    <div class="field-row voice-test-row"><button class="btn small primary" type="button" id="voice-stt-test">테스트</button>',
      '      <span class="field-hint" id="voice-test-msg">누르면 지금 쓸 수 있는 음성 인식을 찾아서 알려 줘요.</span></div>',
      '  </div>',
      '  <div class="voice-block" id="voice-fast-model-block">',
      '    <h3 class="voice-h">음성·화면 조작 전용 빠른 모델</h3>',
      '    <div class="field-row voice-fast-row">',
      '      <select class="input" id="voice-fast-provider" aria-label="빠른 모델 AI 회사"></select>',
      '      <input class="input mono" id="voice-fast-model" type="text" spellcheck="false" placeholder="모델 ID (비우면 일반 대화 모델)" aria-label="빠른 모델 ID" />',
      '      <button class="btn small" type="button" id="voice-fast-save">저장</button>',
      '    </div>',
      '    <p class="field-hint" id="voice-fast-msg">일반 대화용 모델과 별도로 음성 명령과 화면 조작(Drive)에만 쓸 초고속 경량 모델을 정할 수 있어요. 비워 두면 지금 대화 모델을 그대로 써요. 지정한 모델의 API 키가 없으면 자동으로 일반 대화 모델로 돌아가요.</p>',
      '  </div>',
      '  <div class="voice-block">',
      '    <h3 class="voice-h">동작 세부 설정</h3>',
      '    <div class="voice-opts">' + toggles + '</div>',
      '    <div class="field-row voice-partial-row"><label for="voice-opt-partial">말하는 중간 글자 미리 보기</label>',
      '      <select class="input" id="voice-opt-partial" aria-label="중간 글자 미리 보기">',
      '        <option value="auto">자동 (대형 모델만)</option><option value="on">켜기</option><option value="off">끄기</option></select>',
      '      <p class="field-hint">대형 모델은 0.5초마다 최근 8초를 미리 읽고, CPU 소형 모델은 자동으로 꺼 둬요.</p></div>',
      '  </div>',
      '  <p class="field-hint">OpenAI 음성 인식은 말한 내용이 OpenAI로 전송돼요. 요금이 걱정되면 로컬 whisper.cpp 를 고르세요.</p>',
      '</div>'
    ].join("\n");
  }

  function render(root, Hobj) {
    S.root = root;
    S.H = Hobj || window.Broccoli;
    var box = byId("voice-section");
    if (!box) return;
    box.innerHTML = sectionHtml();
    bindEvents();
    loadStatus(true);
    loadFastModelConfig();
    if (S.poll) clearInterval(S.poll);
    S.poll = setInterval(function () {
      if (!byId("voice-section")) { clearInterval(S.poll); S.poll = null; return; }
      var sec = byId("voice-section");
      if (sec && sec.offsetParent === null) return;  // 설정 팝업이 닫혀 있으면 쉰다
      loadStatus(false);
    }, 1500);
  }

  function bindEvents() {
    var toggle = byId("voice-ptt-toggle");
    if (toggle) toggle.addEventListener("change", onToggleChange);
    var hkBtn = byId("voice-hotkey-change");
    if (hkBtn) hkBtn.addEventListener("click", function () { openHotkeyModal(false, ""); });
    ["voice-stt-openai", "voice-stt-local"].forEach(function (id) {
      var r = byId(id);
      if (r) r.addEventListener("change", onSttRadioChange);
    });
    var oaSave = byId("voice-openai-save");
    if (oaSave) oaSave.addEventListener("click", onOpenAiKeySave);
    var openaiLink = byId("voice-openai-link");
    if (openaiLink) openaiLink.addEventListener("click", function () {
      if (window.BroccoliSettings && window.BroccoliSettings.openCategory) window.BroccoliSettings.openCategory("ai");
    });
    var installBtn = byId("voice-local-install");
    if (installBtn) installBtn.addEventListener("click", onInstallClick);
    document.querySelectorAll('input[name="voice-local-model"]').forEach(function (r) {
      r.addEventListener("change", onLocalModelChange);
    });
    var gpuBtn = byId("voice-gpu-scan");
    if (gpuBtn) gpuBtn.addEventListener("click", function () { runGpuScan("voice"); });
    var fastSave = byId("voice-fast-save");
    if (fastSave) fastSave.addEventListener("click", saveFastModel);
    var testBtn = byId("voice-stt-test");
    if (testBtn) testBtn.addEventListener("click", onTestClick);
    var micSel = byId("voice-mic-device");
    if (micSel) micSel.addEventListener("change", function () {
      saveConfig({ input_device: String(micSel.value || "") }, { toast: "마이크 장치를 저장했어요." });
    });
    var micTestBtn = byId("voice-mic-test-btn");
    if (micTestBtn) micTestBtn.addEventListener("click", toggleMicTest);
    var micRecBtn = byId("voice-mic-record-btn");
    if (micRecBtn) micRecBtn.addEventListener("click", onMicRecord);
    var cmdBtn = byId("voice-cmd-open");
    if (cmdBtn) cmdBtn.addEventListener("click", openCommandsModal);
    var partialSel = byId("voice-opt-partial");
    if (partialSel) partialSel.addEventListener("change", function () {
      saveConfig({ live_preview_partial: String(partialSel.value || "auto") });
    });
    document.querySelectorAll("[data-voice-field]").forEach(function (chk) {
      chk.addEventListener("change", function () {
        var field = chk.getAttribute("data-voice-field");
        var body = {};
        body[field] = !!chk.checked;
        saveConfig(body);
      });
    });
  }

  function loadStatus(first) {
    return H().api("/api/voice/status").then(function (st) {
      S.status = st;
      paint(first);
      /* v0.8.6: 모달이 열려 있으면 설치 상태를 다시 그려 이미 준비된 모델에 [시작하기]를 바로 보여 준다. */
      if (byId("voice-setup-modal")) paintSetupInstall(st.install || {});
      return st;
    }).catch(function () {
      var line = byId("voice-status-line");
      if (line) line.textContent = "음성 설정을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.";
    });
  }

  function paint(first) {
    var st = S.status;
    if (!st) return;
    var toggle = byId("voice-ptt-toggle");
    if (toggle) {
      toggle.checked = !!st.enabled;
      toggle.setAttribute("aria-checked", st.enabled ? "true" : "false");
      var sw = toggle.closest(".dev-switch");
      if (sw) sw.classList.toggle("is-on", !!st.enabled);
    }
    var hint = byId("voice-master-hint");
    // v0.9.1: 훅이 살아 있어도 처리 오류·보조 훅 경고·실제 적용된 단축키 불일치를 숨기지 않는다.
    var hookWarn = st.enabled && st.hook_warning ? String(st.hook_warning) : "";
    var staleHotkey = !!(st.enabled && st.hook_running && st.hook_hotkey && st.hotkey && st.hook_hotkey !== st.hotkey);
    if (hint) hint.textContent = !st.enabled
      ? "켜면 전역 단축키를 누르고 말해서 컴퓨터를 제어해요. 즉시 명령 80종 이상은 요금 없이 바로 실행돼요."
      : (st.hook_error ? ("단축키 오류: " + st.hook_error)
        : (st.hook_running ? "음성 제어가 켜져 있어요. 단축키를 누르고 말해 보세요." : "켜짐 저장됨 · 지금 앱 창이 아닌 곳에서는 훅이 제한될 수 있어요."));
    var line = byId("voice-status-line");
    if (line) {
      var bits = [];
      bits.push(st.enabled ? "음성 제어 켜짐" : "음성 제어 꺼짐");
      bits.push(st.mode === "always" ? "실시간 상시 작동 (요금 주의)" : "PTT (누르고 말할 때만)");
      if (st.enabled) {
        if (st.hook_error) bits.push("단축키 오류: " + st.hook_error);
        else if (st.hook_running) {
          bits.push("전역 단축키 동작 중" + (hookWarn ? " (" + hookWarn + ")" : ""));
          if (staleHotkey) bits.push("적용된 단축키: " + st.hook_hotkey);
        } else bits.push("단축키 대기");
      }
      if (st.recording) bits.push("지금 듣는 중");
      if (st.drive_running) bits.push("AI 화면 조작 중");
      if (st.badge) bits.push("화면 전송 중");
      bits.push(st.stt_backend === "local" ? "인식: 로컬 whisper.cpp" : "인식: OpenAI");
      line.textContent = bits.join(" · ");
    }
    var hkPill = byId("voice-hotkey-display");
    if (hkPill) hkPill.textContent = st.hotkey_valid ? (st.hotkey_display || st.hotkey) : "아직 없음";
    var hkBtn = byId("voice-hotkey-change");
    if (hkBtn) hkBtn.textContent = st.hotkey_valid ? "단축키 바꾸기" : "단축키 정하기";

    // OpenAI 박스
    var oaBadge = byId("voice-openai-badge");
    if (oaBadge) {
      oaBadge.textContent = st.openai_ready ? ("키 있음 ••••" + (st.openai_last4 || "")) : "키 없음";
      oaBadge.className = "badge" + (st.openai_ready ? " on" : "");
    }
    var oaDesc = byId("voice-openai-desc");
    if (oaDesc) oaDesc.textContent = st.openai_ready
      ? "금고에 저장된 기존 OpenAI API 키를 그대로 써요."
      : "OpenAI API 키가 없어요. 설정 › AI 연결에서 키를 먼저 저장해 주세요.";
    var oaLabel = byId("voice-stt-openai-label");
    if (oaLabel) oaLabel.textContent = st.openai_ready ? "기존 OpenAI 키 자동 사용" : "OpenAI 키 입력";
    var rOa = byId("voice-stt-openai");
    if (rOa) rOa.checked = st.stt_backend === "openai" && !!st.openai_ready;
    var oaKeyRow = byId("voice-openai-key-row");
    if (oaKeyRow) oaKeyRow.hidden = !!st.openai_ready;

    // 로컬 박스 (v0.8.4: Small/Large 선택 + Large GPU 스캔)
    var localModel = st.local_model === "large" ? "large" : "small";
    var rSmall = byId("voice-model-small");
    var rLarge = byId("voice-model-large");
    if (rSmall) rSmall.checked = localModel === "small";
    if (rLarge) rLarge.checked = localModel === "large";
    var gpuBox = byId("voice-large-gpu-box");
    if (gpuBox) gpuBox.hidden = localModel !== "large";
    var selectedInstalled = localModel === "large" ? !!st.large_installed : !!st.small_installed;
    var locBadge = byId("voice-local-badge");
    if (locBadge) {
      locBadge.textContent = selectedInstalled ? "설치됨" : "설치 안 됨";
      locBadge.className = "badge" + (selectedInstalled ? " on" : "");
    }
    var locDesc = byId("voice-local-desc");
    if (locDesc) {
      if (localModel === "large") {
        locDesc.textContent = selectedInstalled
          ? "Large 모델을 GPU(CUDA)로 실행해요. 이 PC 안에서만 음성을 글자로 바꾸고 외부로 보내지 않아요."
          : "GPU 품질이 더 좋은 Large-v3-turbo-q5_0 모델이에요. NVIDIA 그래픽 카드(CUDA)와 약 574MB 모델이 필요해요.";
      } else {
        locDesc.textContent = selectedInstalled
          ? "이 PC 안에서만 음성을 글자로 바꿔요. CPU로 동작하고 127.0.0.1 로만 연결해 외부로 보내지 않아요."
          : "CPU에서 동작하는 Small 모델이에요. 약 466MB 모델을 내려받으며 앱 기본 용량에는 들어가지 않아요.";
      }
    }
    var rLoc = byId("voice-stt-local");
    if (rLoc) {
      rLoc.checked = st.stt_backend === "local" && !!selectedInstalled;
      rLoc.disabled = !selectedInstalled;
    }
    var installBtn = byId("voice-local-install");
    if (installBtn) {
      var downloading = !!(st.install && st.install.status === "downloading");
      var needsScan = localModel === "large" && !(S.gpuScan && S.gpuScan.ok);
      installBtn.hidden = !!selectedInstalled;
      installBtn.disabled = downloading || needsScan;
      installBtn.textContent = localModel === "large" ? "Large 모델 설치" : "로컬 whisper.cpp 설치";
    }
    paintGpuState("voice");
    paintInstall(st.install || {});

    // 세부 토글
    TOGGLE_FIELDS.forEach(function (item) {
      var chk = byId(item[1]);
      if (!chk) return;
      if (item[0] === "drive_enabled") chk.checked = !!st.drive_enabled;
      else chk.checked = !!st[item[0]];
    });
    var partialSel = byId("voice-opt-partial");
    if (partialSel) partialSel.value = String(st.live_preview_partial || "auto");
    paintFastModelStatus(st);
    // 테스트 강조 유지
    applyHighlight(S.testHighlight);
    if (first || !S.micLoaded) loadMicDevices();
    syncMicButton();
    if (first) loadInstallPolling();
  }

  function paintInstall(inst) {
    var prog = byId("voice-install-progress");
    var fill = byId("voice-install-fill");
    var msg = byId("voice-install-msg");
    var downloading = inst.status === "downloading";
    if (prog) prog.hidden = !downloading;
    if (fill) fill.style.width = Math.max(0, Math.min(100, Number(inst.progress) || 0)) + "%";
    if (msg) {
      if (inst.status === "downloading") msg.textContent = (inst.message || "내려받는 중…") + " (" + Math.round(Number(inst.progress) || 0) + "%)";
      else if (inst.status === "error") msg.textContent = inst.message || "설치하지 못했어요.";
      else if (inst.status === "done") msg.textContent = inst.message || "로컬 whisper.cpp 를 설치했어요.";
      else msg.textContent = "";
    }
  }

  function loadInstallPolling() {
    if (S.installTimer) clearInterval(S.installTimer);
    S.installTimer = setInterval(function () {
      var sec = byId("voice-section");
      var modal = byId("voice-setup-modal");
      var visible = (sec && sec.offsetParent !== null) || !!modal;
      if (!visible) return;
      var st = S.status;
      if (!st || !st.install || st.install.status !== "downloading") return;
      H().api("/api/voice/stt/install/status").then(function (res) {
        if (S.status) S.status.install = res;
        paintInstall(res);
        paintSetupInstall(res);
        if (res.status === "done" || res.status === "error") {
          if (res.status === "done") {
            var doneModel = res.model === "large" ? "Large 모델" : "로컬 whisper.cpp";
            toast(doneModel + "를 설치했어요.");
          }
          loadStatus(false);
        }
      }).catch(function () {});
    }, 1000);
  }

  function saveConfig(body, opts) {
    opts = opts || {};
    return H().api("/api/voice/config", { method: "PUT", body: body }).then(function (res) {
      if (res && res.status) {
        S.status = res.status;
        paint(false);
      }
      if (opts.toast && res && res.status && res.status.hotkey_display) toast(opts.toast);
      /* v0.8.4: 음성 제어를 처음 켤 때 한 번만 음성 인식 준비(모델 선택) 모달을 띄운다. */
      if (body && body.enabled === true && res && res.status && res.status.enabled && !setupSeen()) {
        markSetupSeen();
        openVoiceSetupModal();
      }
      return res;
    }).catch(function (err) {
      toast((err && err.message) || "음성 설정을 저장하지 못했어요.");
      loadStatus(false);
      return null;
    });
  }

  function onToggleChange() {
    var toggle = byId("voice-ptt-toggle");
    if (!toggle) return;
    var sw = toggle.closest(".dev-switch");
    if (toggle.checked) {
      if (sw) sw.classList.add("is-on");
      openModeModal();
    } else {
      if (sw) sw.classList.remove("is-on");
      saveConfig({ enabled: false });
    }
  }

  // ── 모드 선택 모달 ──
  function closeModeModal() {
    var m = byId("voice-mode-modal");
    if (m) m.remove();
  }

  function openModeModal() {
    closeModeModal();
    var wrap = document.createElement("div");
    wrap.className = "voice-modal";
    wrap.id = "voice-mode-modal";
    wrap.innerHTML = [
      '<div class="goal-box voice-mode-box" role="dialog" aria-modal="true" aria-labelledby="voice-mode-title">',
      '  <div class="goal-head"><span id="voice-mode-title">어떻게 동작할까요?</span></div>',
      '  <button class="voice-mode-opt" type="button" data-mode="ptt">',
      '    <strong>① PTT (누르고 말할 때만 작동)</strong>',
      '    <span>기본 추천 · 단축키를 누르는 동안만 듣고, 떼면 실행해요.</span>',
      '  </button>',
      '  <button class="voice-mode-opt is-warn" type="button" data-mode="always">',
      '    <strong>② 실시간 상시 작동</strong>',
      '    <span>마이크를 계속 들으며 말을 알아서 실행해요.</span>',
      '    <em class="voice-cost-warn">주의: API 요금이 많이 나갈 수 있어요. 계속 켜 두면 말소리가 계속 전송됩니다.</em>',
      '  </button>',
      '  <div class="goal-actions"><button class="btn ghost" type="button" id="voice-mode-cancel">취소</button></div>',
      '</div>'
    ].join("\n");
    document.body.appendChild(wrap);
    wrap.querySelectorAll("[data-mode]").forEach(function (btn) {
      btn.addEventListener("click", function () { chooseMode(btn.getAttribute("data-mode")); });
    });
    var cancel = wrap.querySelector("#voice-mode-cancel");
    if (cancel) cancel.addEventListener("click", function () {
      closeModeModal();
      revertToggle();
    });
    wrap.addEventListener("mousedown", function (e) {
      if (e.target === wrap) { closeModeModal(); revertToggle(); }
    });
  }

  function revertToggle() {
    if (S.status && S.status.enabled) return;
    var toggle = byId("voice-ptt-toggle");
    if (toggle) {
      toggle.checked = false;
      toggle.setAttribute("aria-checked", "false");
      var sw = toggle.closest(".dev-switch");
      if (sw) sw.classList.remove("is-on");
    }
  }

  function chooseMode(mode) {
    closeModeModal();
    S.pendingMode = mode;
    if (S.status && S.status.hotkey_valid) {
      saveConfig({ enabled: true, mode: mode }).then(function (res) {
        S.pendingMode = "";
        if (res && mode === "always") toast("실시간 상시 작동으로 켰어요. 요금이 많이 나갈 수 있어요.");
      });
    } else {
      openHotkeyModal(true, mode);
    }
  }

  // ── 단축키 캡처 모달 ──
  function closeHotkeyModal() {
    var m = byId("voice-hotkey-modal");
    if (m) m.remove();
    if (S.captureHandler) window.removeEventListener("keydown", S.captureHandler, true);
    if (S.captureMouseHandler) window.removeEventListener("mousedown", S.captureMouseHandler, true);
    S.captureHandler = null;
    S.captureMouseHandler = null;
    S.hotkeyCandidate = "";
    S.hotkeyArmed = false;
  }

  function armHotkeyCapture() {
    if (S.hotkeyArmed) return;
    S.hotkeyArmed = true;
    S.hotkeyCandidate = "";
    var box = byId("voice-hotkey-capture");
    if (box) {
      box.classList.add("is-recording");
      box.textContent = "지금 바로 단축키나 마우스 측면·가운데 버튼을 눌러 주세요";
      try { box.focus(); } catch (err) { /* ignore */ }
    }
    setHotkeyMessage("", true);
    var btn = byId("voice-hotkey-save");
    if (btn) btn.disabled = true;
  }

  function comboFromEvent(e) {
    var mods = [];
    if (e.ctrlKey) mods.push("ctrl");
    if (e.shiftKey) mods.push("shift");
    if (e.altKey) mods.push("alt");
    if (e.metaKey) mods.push("win");
    var k = String(e.key || "");
    if (["Control", "Shift", "Alt", "Meta"].indexOf(k) >= 0) return "";
    if (k === "Escape") return "";
    if (k === " ") k = "space";
    else if (k.indexOf("Arrow") === 0) k = k.slice(5).toLowerCase();
    else if (k === "Delete") k = "delete";
    else if (k === "Backspace") k = "backspace";
    else if (k === "Enter") k = "enter";
    else if (k === "Tab") k = "tab";
    else if (k.length === 1) k = k.toLowerCase();
    else k = k.toLowerCase();
    mods.push(k);
    return mods.join("+");
  }

  function setHotkeyMessage(text, ok) {
    var msg = byId("voice-hotkey-msg");
    if (msg) {
      msg.textContent = text || "";
      msg.className = "voice-hotkey-msg" + (ok ? " ok" : (text ? " bad" : ""));
    }
  }

  function validateCandidate(raw, onOk) {
    if (!raw) return;
    H().api("/api/voice/hotkey/validate", { method: "POST", body: { hotkey: raw } }).then(function (res) {
      if (res && res.ok) {
        S.hotkeyCandidate = res.hotkey;
        var box = byId("voice-hotkey-capture");
        if (box) box.textContent = res.display || res.hotkey;
        setHotkeyMessage("쓸 수 있는 단축키예요: " + (res.display || res.hotkey), true);
        var btn = byId("voice-hotkey-save");
        if (btn) btn.disabled = false;
      } else {
        S.hotkeyCandidate = "";
        setHotkeyMessage((res && res.message) || "쓸 수 없는 단축키예요.", false);
        var btn2 = byId("voice-hotkey-save");
        if (btn2) btn2.disabled = true;
      }
    }).catch(function () { setHotkeyMessage("단축키를 확인하지 못했어요.", false); });
  }

  function openHotkeyModal(forEnable, mode) {
    closeHotkeyModal();
    S.hotkeyForEnable = !!forEnable;
    S.pendingMode = mode || S.pendingMode || "";
    var wrap = document.createElement("div");
    wrap.className = "voice-modal";
    wrap.id = "voice-hotkey-modal";
    wrap.innerHTML = [
      '<div class="goal-box" role="dialog" aria-modal="true" aria-labelledby="voice-hotkey-title">',
      '  <div class="goal-head"><span id="voice-hotkey-title">전역 단축키 지정 (최초 1회)</span></div>',
      '  <p class="field-hint">Ctrl이나 Shift와 키 하나를 누르거나, 마우스 측면·가운데 버튼을 눌러 주세요. 예: Ctrl+Space, Shift+F9, 마우스 측면 버튼</p>',
      '  <div class="voice-hotkey-capture" id="voice-hotkey-capture" tabindex="0">박스를 클릭한 뒤 단축키를 눌러 주세요</div>',
      '  <p class="voice-hotkey-msg" id="voice-hotkey-msg"></p>',
      '  <div class="goal-actions"><button class="btn ghost" type="button" id="voice-hotkey-cancel">취소</button>',
      '    <button class="btn primary" type="button" id="voice-hotkey-save" disabled>이 단축키로 저장</button></div>',
      '</div>'
    ].join("\n");
    document.body.appendChild(wrap);
    var capture = byId("voice-hotkey-capture");

    S.captureHandler = function (e) {
      if (e.key === "Escape") {
        e.preventDefault(); e.stopPropagation();
        var m = byId("voice-hotkey-modal");
        if (m) closeHotkeyModal();
        if (S.hotkeyForEnable) { S.pendingMode = ""; revertToggle(); }
        return;
      }
      /* v0.8.4: 모달을 열자마자 녹음 대기하지 않는다. 박스를 클릭(또는 Enter/Space)한 뒤부터 단축키를 받는다. */
      if (!S.hotkeyArmed) {
        if ((e.key === "Enter" || e.key === " ") && document.activeElement === capture) {
          e.preventDefault(); e.stopPropagation();
          armHotkeyCapture();
        }
        return;
      }
      var raw = comboFromEvent(e);
      if (!raw) return;  // 수식키만 누른 상태
      e.preventDefault(); e.stopPropagation();
      validateCandidate(raw);
    };
    S.captureMouseHandler = function (e) {
      var target = e.target;
      if (!target || !target.closest || !target.closest("#voice-hotkey-capture")) return;
      var btn = typeof e.button === "number" ? e.button : -1;
      if (btn === 0) {
        /* 안내 박스 왼쪽 클릭: 녹음 시작(대기 전환)만 한다. 왼쪽 버튼 사용 불가 오류를 내지 않는다. */
        e.preventDefault(); e.stopPropagation();
        if (!S.hotkeyArmed) armHotkeyCapture();
        return;
      }
      if (btn === 2) { e.preventDefault(); e.stopPropagation(); return; }  // 오른쪽 클릭도 조용히 무시
      var name = btn === 1 ? "mouse:middle" : (btn === 3 ? "mouse:x1" : (btn === 4 ? "mouse:x2" : ""));
      if (!name) return;
      e.preventDefault(); e.stopPropagation();
      if (!S.hotkeyArmed) armHotkeyCapture();
      validateCandidate(name);
    };
    window.addEventListener("keydown", S.captureHandler, true);
    window.addEventListener("mousedown", S.captureMouseHandler, true);
    var cancel = byId("voice-hotkey-cancel");
    if (cancel) cancel.addEventListener("click", function () {
      closeHotkeyModal();
      if (S.hotkeyForEnable) { S.pendingMode = ""; revertToggle(); }
    });
    var save = byId("voice-hotkey-save");
    if (save) save.addEventListener("click", function () {
      if (!S.hotkeyCandidate) return;
      var body = { hotkey: S.hotkeyCandidate };
      if (S.hotkeyForEnable) { body.enabled = true; body.mode = S.pendingMode || (S.status && S.status.mode) || "ptt"; }
      saveConfig(body, { toast: "전역 단축키를 저장했어요." }).then(function (res) {
        if (res) {
          closeHotkeyModal();
          S.pendingMode = "";
        }
      });
    });
  }

  // ── STT ──
  function onOpenAiKeySave() {
    var input = byId("voice-openai-key");
    var btn = byId("voice-openai-save");
    var value = input ? String(input.value || "").trim() : "";
    if (value.length < 8) { toast("API 키가 너무 짧아요. 다시 확인해 주세요."); if (input) input.focus(); return; }
    if (btn) btn.disabled = true;
    H().api("/api/providers/openai/key", { method: "POST", body: { api_key: value } }).then(function () {
      if (input) input.value = "";
      if (btn) btn.disabled = false;
      toast("OpenAI API 키를 안전하게 저장했어요.");
      loadStatus(false);
    }).catch(function (err) {
      if (input) input.value = "";
      if (btn) btn.disabled = false;
      toast((err && err.message) || "API 키를 저장하지 못했어요.");
    });
  }

  function onSttRadioChange() {
    var r = byId("voice-stt-local");
    var choice = (r && r.checked) ? "local" : "openai";
    if (choice === "openai") {
      var st = S.status || {};
      if (!st.openai_ready) {
        toast("OpenAI API 키가 아직 없어요. AI 연결에서 키를 먼저 저장해 주세요.");
        if (H().state) { /* noop */ }
        var oa = byId("voice-box-openai");
        if (oa) { oa.classList.add("is-highlight"); setTimeout(function () { oa.classList.remove("is-highlight"); }, 1800); }
        loadStatus(false);
        return;
      }
      saveConfig({ stt_backend: "openai" }, { toast: "OpenAI 음성 인식으로 정했어요." });
      return;
    }
    var st2 = S.status || {};
    if (!st2.local_installed) {
      toast("로컬 whisper.cpp 를 먼저 설치해 주세요.");
      loadStatus(false);
      return;
    }
    saveConfig({ stt_backend: "local" }, { toast: "로컬 whisper.cpp 로 정했어요." });
  }

  function onInstallClick() {
    startInstallFlow(currentLocalModel(), function () {
      var btn = byId("voice-local-install");
      if (btn) { btn.disabled = true; }
    });
  }

  function currentLocalModel() {
    var rLarge = byId("voice-model-large");
    if (rLarge && rLarge.checked) return "large";
    var rSmall = byId("voice-model-small");
    if (rSmall && rSmall.checked) return "small";
    return (S.status && S.status.local_model === "large") ? "large" : "small";
  }

  function startInstallFlow(model, before) {
    model = model === "large" ? "large" : "small";
    if (model === "large" && !(S.gpuScan && S.gpuScan.ok)) {
      toast("Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요. 먼저 그래픽 카드 스캔을 해 주세요.");
      return;
    }
    if (before) before();
    H().api("/api/voice/stt/install", { method: "POST", body: { model: model } }).then(function (res) {
      if (S.status) S.status.install = res;
      paintInstall(res);
      paintSetupInstall(res);
      loadInstallPolling();
      if (res && res.status === "done") loadStatus(false);
    }).catch(function (err) {
      toast((err && err.message) || "설치를 시작하지 못했어요.");
      loadStatus(false);
    });
  }

  /* ── v0.8.4: 로컬 모델 선택 · GPU 스캔 · 최초 설정 모달 · 빠른 모델 ── */
  function setupSeen() {
    try { return localStorage.getItem("broccoli.voice.setupSeen") === "1"; }
    catch (err) { return false; }
  }
  function markSetupSeen() {
    try { localStorage.setItem("broccoli.voice.setupSeen", "1"); } catch (err) { /* ignore */ }
  }

  function onLocalModelChange() {
    var model = currentLocalModel();
    if (S.status) S.status.local_model = model;
    S.gpuScan = null;  // 모델을 새로 고르면 GPU 스캔을 다시 확인한다
    saveConfig({ local_model: model }).then(function (res) {
      if (!res) loadStatus(false);
      paint(false);
    });
  }

  function gpuResultEl(scope) {
    return byId(scope === "setup" ? "setup-gpu-result" : "voice-gpu-result");
  }

  function runGpuScan(scope) {
    if (S.gpuBusy) return;
    S.gpuBusy = true;
    var btn = byId(scope === "setup" ? "setup-gpu-scan" : "voice-gpu-scan");
    var resEl = gpuResultEl(scope);
    if (resEl) resEl.textContent = "그래픽 카드를 확인하는 중…";
    if (btn) btn.disabled = true;
    H().api("/api/voice/stt/gpu-scan", { method: "POST", body: {} }).then(function (res) {
      S.gpuBusy = false;
      S.gpuScan = res || { ok: false, message: "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요. Small 모델을 사용해 주세요." };
      paintGpuState("voice");
      paintGpuState("setup");
      /* v0.8.6: GPU 스캔 뒤에도 이미 설치된 Whisper 파일을 다시 확인해 불필요한 재설치를 막는다. */
      loadStatus(false);
      if (S.gpuScan && S.gpuScan.ok) toast(S.gpuScan.message || "NVIDIA 그래픽 카드(CUDA)를 찾았어요.");
      else toast((S.gpuScan && S.gpuScan.message) || "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요.");
    }).catch(function (err) {
      S.gpuBusy = false;
      var msg = (err && err.message) || "그래픽 카드를 확인하지 못했어요.";
      if (resEl) resEl.textContent = msg;
      paintGpuState("voice");
      paintGpuState("setup");
      if (scope === "voice") toast(msg);
    });
  }

  function paintGpuState(scope) {
    var resEl = gpuResultEl(scope);
    var btn = byId(scope === "setup" ? "setup-gpu-scan" : "voice-gpu-scan");
    if (btn) btn.disabled = !!S.gpuBusy;
    if (resEl) {
      if (S.gpuScan) resEl.textContent = S.gpuScan.message || (S.gpuScan.ok ? "NVIDIA 그래픽 카드(CUDA)를 찾았어요." : "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요. Small 모델을 사용해 주세요.");
      else resEl.textContent = "그래픽 카드를 스캔하면 설치 버튼이 열려요.";
    }
    if (scope === "setup") {
      paintSetupInstall((S.status && S.status.install) || {});
    } else {
      var rLarge = byId("voice-model-large");
      var localModel = (rLarge && rLarge.checked) ? "large" : ((S.status && S.status.local_model === "large") ? "large" : "small");
      var instBtn = byId("voice-local-install");
      if (instBtn) {
        var downloading = !!(S.status && S.status.install && S.status.install.status === "downloading");
        var installed = localModel === "large" ? !!(S.status && S.status.large_installed) : !!(S.status && S.status.small_installed);
        instBtn.disabled = downloading || (localModel === "large" && !(S.gpuScan && S.gpuScan.ok));
        instBtn.hidden = !!installed;
      }
    }
  }

  function providerOptionsHtml(providers, selectedId) {
    var list = (providers || []).filter(function (p) { return p && p.id; });
    if (!list.length) {
      list = [{ id: "gemini", name: "Google Gemini" }, { id: "openai", name: "OpenAI" },
              { id: "anthropic", name: "Anthropic" }, { id: "custom", name: "직접 입력(OpenAI 호환)" },
              { id: "local", name: "내 PC (Ollama · LM Studio)" }];
    }
    return list.map(function (p) {
      return '<option value="' + esc(p.id) + '"' + (p.id === selectedId ? " selected" : "") + '>' + esc(p.name || p.id) + '</option>';
    }).join("");
  }

  function defaultFastHint() {
    return "일반 대화용 모델과 별도로 음성 명령과 화면 조작(Drive)에만 쓸 초고속 경량 모델을 정할 수 있어요. 비워 두면 지금 대화 모델을 그대로 써요. 지정한 모델의 API 키가 없으면 자동으로 일반 대화 모델로 돌아가요.";
  }

  function paintFastModelStatus(st) {
    var msg = byId("voice-fast-msg");
    if (!msg) return;
    msg.textContent = (st && st.fast_model_note) ? st.fast_model_note : defaultFastHint();
  }

  function loadFastModelConfig() {
    if (typeof H().api !== "function") return;
    H().api("/api/settings").then(function (snap) {
      S.providers = (snap && snap.providers) || [];
      var settings = (snap && snap.settings) || {};
      var cur = settings["drive.fast_model"];
      var primary = settings["llm.primary_model"];
      var primaryProvider = primary && typeof primary === "object" ? primary.provider : "";
      var sel = byId("voice-fast-provider");
      if (sel) sel.innerHTML = providerOptionsHtml(S.providers, (cur && cur.provider) || primaryProvider || "gemini");
      var input = byId("voice-fast-model");
      if (input) input.value = (cur && cur.model) || "";
      S.fastLoaded = true;
      var msg = byId("voice-fast-msg");
      if (msg && S.status && S.status.fast_model_note) msg.textContent = S.status.fast_model_note;
    }).catch(function () {
      var sel = byId("voice-fast-provider");
      if (sel && !sel.options.length) sel.innerHTML = providerOptionsHtml([], "gemini");
    });
  }

  function saveFastModel() {
    var sel = byId("voice-fast-provider");
    var input = byId("voice-fast-model");
    var provider = sel ? String(sel.value || "") : "";
    var model = input ? String(input.value || "").trim() : "";
    if (model && !provider) { toast("빠른 모델의 AI 회사를 골라 주세요."); return; }
    var value = model ? { provider: provider, model: model } : null;
    H().api("/api/settings", { method: "PUT", body: { "drive.fast_model": value } }).then(function (snap) {
      if (H().state) H().state.settings = snap;
      toast(model ? "음성·화면 조작 전용 빠른 모델을 저장했어요." : "빠른 모델을 비웠어요. 일반 대화 모델을 써요.");
      loadStatus(false);
    }).catch(function (err) {
      toast((err && err.message) || "빠른 모델 설정을 저장하지 못했어요.");
    });
  }

  function closeVoiceSetupModal() {
    var m = byId("voice-setup-modal");
    if (m) m.remove();
  }

  function currentSetupModel() {
    var rLarge = byId("setup-model-large");
    if (rLarge && rLarge.checked) return "large";
    return "small";
  }

  function paintSetupInstall(inst) {
    var modal = byId("voice-setup-modal");
    if (!modal) return;
    inst = inst || {};
    var model = currentSetupModel();
    var st = S.status || {};
    var installed = model === "large" ? !!(st.large_installed || inst.large_installed)
                                      : !!(st.small_installed || inst.small_installed);
    var prog = byId("setup-progress");
    var fill = byId("setup-fill");
    var msg = byId("setup-msg");
    var downloading = inst.status === "downloading";
    if (prog) prog.hidden = !downloading;
    if (fill) fill.style.width = Math.max(0, Math.min(100, Number(inst.progress) || 0)) + "%";
    if (msg) {
      if (downloading) msg.textContent = (inst.message || "내려받는 중…") + " (" + Math.round(Number(inst.progress) || 0) + "%)";
      else if (inst.status === "error") msg.textContent = inst.message || "설치하지 못했어요.";
      else if (inst.status === "done") msg.textContent = inst.message || "설치를 마쳤어요.";
      else if (installed) msg.textContent = model === "large" ? "Large 모델이 준비됐어요." : "Small 모델이 준비됐어요.";
      else msg.textContent = "설치를 누르면 모델을 내려받아요.";
    }
    var btn = byId("setup-install");
    if (btn) {
      btn.hidden = !!installed;
      btn.disabled = downloading || (model === "large" && !(S.gpuScan && S.gpuScan.ok));
      btn.textContent = model === "large" ? "Large 모델 설치" : "Small 모델 설치";
    }
    /* v0.8.6: 선택한 모델이 준비돼 있으면 오른쪽 아래에 메인 강조 [시작하기]를 보여 준다. */
    var startBtn = byId("setup-start");
    if (startBtn) {
      startBtn.hidden = !installed;
      startBtn.disabled = downloading && !installed;
      startBtn.textContent = "시작하기";
    }
    var gpuBox = byId("setup-gpu-box");
    if (gpuBox) gpuBox.hidden = model !== "large";
    var resultEl = gpuResultEl("setup");
    if (resultEl) {
      if (S.gpuScan) resultEl.textContent = S.gpuScan.message || "";
      else resultEl.textContent = "그래픽 카드를 스캔하면 설치 버튼이 열려요.";
    }
    var scanBtn = byId("setup-gpu-scan");
    if (scanBtn) scanBtn.disabled = !!S.gpuBusy;
  }

  function openVoiceSetupModal() {
    closeVoiceSetupModal();
    var st = S.status || {};
    var model = (S.status && S.status.local_model === "large") ? "large" : "small";
    var wrap = document.createElement("div");
    wrap.className = "voice-modal";
    wrap.id = "voice-setup-modal";
    wrap.innerHTML = [
      '<div class="goal-box voice-setup-box" role="dialog" aria-modal="true" aria-labelledby="voice-setup-title">',
      '  <div class="goal-head"><span id="voice-setup-title">음성 인식 준비</span></div>',
      '  <p class="field-hint">로컬 Whisper 모델을 고를 수 있어요. 나중에 설정 › 음성 · PTT에서 언제든 바꿀 수 있어요.</p>',
      '  <div class="voice-model-pick" role="radiogroup" aria-label="로컬 음성 모델 선택">',
      '    <label class="card-check voice-model-opt"><input type="radio" name="setup-local-model" id="setup-model-small" value="small" /> <span><strong>Small</strong> <span class="field-soft">CPU 전용 · 약 466MB</span></span></label>',
      '    <label class="card-check voice-model-opt"><input type="radio" name="setup-local-model" id="setup-model-large" value="large" /> <span><strong>Large-v3-turbo-q5_0</strong> <span class="field-soft">GPU 전용 · 약 574MB</span></span></label>',
      '  </div>',
      '  <div class="voice-gpu-box" id="setup-gpu-box" hidden>',
      '    <p class="field-hint voice-gpu-notice" id="setup-gpu-notice">Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요</p>',
      '    <div class="field-row voice-gpu-row">',
      '      <button class="btn small" type="button" id="setup-gpu-scan">그래픽 카드 스캔하기</button>',
      '      <span class="field-hint" id="setup-gpu-result" role="status"></span>',
      '    </div>',
      '  </div>',
      '  <div class="voice-progress" id="setup-progress" hidden><span class="voice-progress-fill" id="setup-fill"></span></div>',
      '  <p class="field-hint" id="setup-msg"></p>',
      '  <div class="goal-actions">',
      '    <button class="btn ghost" type="button" id="setup-later">나중에</button>',
      '    <button class="btn primary" type="button" id="setup-start" hidden>시작하기</button>',
      '    <button class="btn primary" type="button" id="setup-install">Small 모델 설치</button>',
      '  </div>',
      '</div>'
    ].join("\n");
    document.body.appendChild(wrap);
    var rSmall = byId("setup-model-small");
    var rLarge = byId("setup-model-large");
    if (rSmall) rSmall.checked = model === "small";
    if (rLarge) rLarge.checked = model === "large";
    wrap.querySelectorAll('input[name="setup-local-model"]').forEach(function (r) {
      r.addEventListener("change", function () {
        var chosen = currentSetupModel();
        if (S.status) S.status.local_model = chosen;
        S.gpuScan = null;
        saveConfig({ local_model: chosen }).then(function (res) {
          if (!res) loadStatus(false);
          paintSetupInstall((S.status && S.status.install) || {});
        });
      });
    });
    var scanBtn = byId("setup-gpu-scan");
    if (scanBtn) scanBtn.addEventListener("click", function () { runGpuScan("setup"); });
    var installBtn = byId("setup-install");
    if (installBtn) installBtn.addEventListener("click", function () {
      startInstallFlow(currentSetupModel(), function () { installBtn.disabled = true; });
    });
    var later = byId("setup-later");
    if (later) later.addEventListener("click", closeVoiceSetupModal);
    var startBtn = byId("setup-start");
    if (startBtn) startBtn.addEventListener("click", onSetupStart);
    wrap.addEventListener("mousedown", function (e) {
      if (e.target === wrap) closeVoiceSetupModal();
    });
    paintSetupInstall((S.status && S.status.install) || {});
    /* v0.8.6: 모달을 열 때 최신 설치 상태를 다시 확인한다(이미 준비된 모델은 바로 [시작하기]). */
    loadStatus(false);
  }

  /* v0.8.6: [시작하기] — 선택한 로컬 모델을 음성 엔진으로 활성화하고 모달을 닫는다. */
  function onSetupStart() {
    var btn = byId("setup-start");
    var model = currentSetupModel();
    if (btn) btn.disabled = true;
    H().api("/api/voice/config", { method: "PUT", body: { stt_backend: "local", local_model: model } }).then(function (res) {
      if (res && res.status) S.status = res.status;
      closeVoiceSetupModal();
      toast((model === "large" ? "Large 모델" : "Small 모델") + "로 음성 인식을 켰어요. 이제 단축키를 누르고 말해 보세요.");
      paint(false);
      refreshMicStatus();
    }).catch(function (err) {
      if (btn) btn.disabled = false;
      toast((err && err.message) || "음성 인식을 켜지 못했어요. 잠시 후 다시 시도해 주세요.");
      loadStatus(false);
    });
  }

  // ── v0.8.2: PC 마이크 선택 · 레벨 테스트 · 직접 들어보기 ──
  function loadMicDevices() {
    return H().api("/api/voice/mic/devices").then(function (res) {
      S.micLoaded = true;
      var sel = byId("voice-mic-device");
      if (!sel) return res;
      var devices = (res && res.devices) || [];
      var current = String((res && res.selected) || (S.status && S.status.input_device) || "");
      var html = '<option value="">기본 장치</option>';
      devices.forEach(function (d) {
        var idx = String(d.index);
        html += '<option value="' + esc(idx) + '"' + (idx === current ? " selected" : "") + '>' + esc(d.name || ("마이크 " + (d.index + 1))) + '</option>';
      });
      sel.innerHTML = html;
      if (!devices.length) sel.value = "";
      return res;
    }).catch(function () { S.micLoaded = true; return null; });
  }

  function stopMicTest() {
    S.micTesting = false;
    if (S.micTimer) { clearTimeout(S.micTimer); S.micTimer = null; }
    var btn = byId("voice-mic-test-btn");
    if (btn) btn.textContent = "마이크 테스트";
  }

  function paintMicLevel(res) {
    var fill = byId("voice-mic-level-fill");
    var msg = byId("voice-mic-level-msg");
    var level = Math.max(0, Math.min(100, Number((res && res.level) || 0)));
    if (fill) {
      fill.style.width = level + "%";
      fill.classList.toggle("is-low", !!(res && res.too_quiet));
    }
    if (msg && res) {
      msg.textContent = res.too_quiet ? "조금만 더 크게 말씀해 주세요." : ("잘 들려요. (" + level + "%)");
    }
  }

  function micLevelTick() {
    if (!S.micTesting) return;
    var sec = byId("voice-mic-section") || byId("voice-section");
    if (!sec || sec.offsetParent === null) { stopMicTest(); return; }
    var sel = byId("voice-mic-device");
    var device = sel ? String(sel.value || "") : "";
    H().api("/api/voice/mic/level", { method: "POST", body: { device: device, ms: 200 } }).then(function (res) {
      if (!S.micTesting) return;
      paintMicLevel(res);
      S.micTimer = setTimeout(micLevelTick, 120);
    }).catch(function (err) {
      stopMicTest();
      var msg = byId("voice-mic-level-msg");
      if (msg) msg.textContent = (err && err.message) || "마이크를 열지 못했어요. 다른 앱이 쓰고 있는지 확인해 주세요.";
    });
  }

  function toggleMicTest() {
    if (S.micTesting) { stopMicTest(); return; }
    S.micTesting = true;
    var btn = byId("voice-mic-test-btn");
    if (btn) btn.textContent = "테스트 멈추기";
    micLevelTick();
  }

  function onMicRecord() {
    var btn = byId("voice-mic-record-btn");
    var audio = byId("voice-mic-audio");
    var msg = byId("voice-mic-level-msg");
    var sel = byId("voice-mic-device");
    if (!btn || btn.disabled) return;
    stopMicTest();
    btn.disabled = true;
    var oldText = btn.textContent;
    btn.textContent = "녹음하는 중… (3초)";
    if (msg) msg.textContent = "3초 동안 또박또박 말해 보세요.";
    H().api("/api/voice/mic/record", { method: "POST", body: { device: sel ? String(sel.value || "") : "", seconds: 3 } }).then(function (res) {
      btn.disabled = false;
      btn.textContent = oldText;
      if (msg) msg.textContent = (res && res.message) || "녹음을 마쳤어요. 들어 보세요.";
      if (audio && res && res.wav_base64) {
        audio.src = "data:audio/wav;base64," + res.wav_base64;
        audio.hidden = false;
        try { audio.play(); } catch (err) { /* ignore */ }
      }
      paintMicLevel(res);
    }).catch(function (err) {
      btn.disabled = false;
      btn.textContent = oldText;
      if (msg) msg.textContent = (err && err.message) || "마이크 녹음을 하지 못했어요.";
    });
  }

  // ── v0.8.2: 무료 명령어 예제 보기(서버의 실제 freefall 목록) ──
  function filterCommands(data, category, query) {
    var q = String(query || "").trim().toLowerCase();
    var out = [];
    var cats = (data && data.categories) || [];
    cats.forEach(function (cat) {
      if (category && category !== "전체" && cat.name !== category) return;
      (cat.commands || []).forEach(function (cmd) {
        var hay = [cmd.label, (cmd.examples || []).join(" "), cmd.result].join(" ").toLowerCase();
        if (!q || hay.indexOf(q) >= 0) out.push({ cat: cat.name, cmd: cmd });
      });
    });
    return out;
  }

  function paintCommandsModal() {
    var modal = byId("voice-commands-modal");
    if (!modal || !S.cmdData) return;
    var active = modal.getAttribute("data-cat") || "전체";
    var qEl = modal.querySelector("#voice-cmd-search");
    var q = qEl ? qEl.value : "";
    var chips = modal.querySelector("#voice-cmd-chips");
    if (chips) {
      var names = ["전체"].concat((S.cmdData.categories || []).map(function (c) { return c.name; }));
      chips.innerHTML = names.map(function (name) {
        return '<button class="voice-cmd-chip' + (name === active ? " active" : "") + '" type="button" data-cat="' + esc(name) + '">' + esc(name) + '</button>';
      }).join("");
      chips.querySelectorAll("[data-cat]").forEach(function (b) {
        b.addEventListener("click", function () {
          modal.setAttribute("data-cat", b.getAttribute("data-cat"));
          paintCommandsModal();
        });
      });
    }
    var list = modal.querySelector("#voice-cmd-list");
    if (!list) return;
    var rows = filterCommands(S.cmdData, active, q);
    if (!rows.length) {
      list.innerHTML = '<div class="voice-cmd-empty">찾는 명령이 없어요. 다른 키워드로 검색해 보세요.</div>';
      return;
    }
    list.innerHTML = rows.map(function (row) {
      var ex = (row.cmd.examples || []).map(function (x) { return "\"" + x + "\""; }).join(" · ");
      return '<div class="voice-cmd-item"><strong>' + esc(row.cmd.label) + ' <span class="field-soft">· ' + esc(row.cat) + '</span></strong>' +
        '<span>' + esc(ex || "예시 없음") + '</span></div>';
    }).join("");
  }

  function openCommandsModal() {
    var old = byId("voice-commands-modal");
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var wrap = document.createElement("div");
    wrap.className = "voice-modal";
    wrap.id = "voice-commands-modal";
    wrap.setAttribute("data-cat", "전체");
    wrap.innerHTML = [
      '<div class="goal-box" role="dialog" aria-modal="true" aria-labelledby="voice-commands-title" style="width:min(680px, calc(100% - 48px))">',
      '  <div class="goal-head"><span id="voice-commands-title">무료 명령어 예제 보기</span></div>',
      '  <div class="voice-cmd-tools"><input class="input voice-cmd-search" id="voice-cmd-search" type="search" placeholder="명령어 검색 (예: 스크롤, 복사, 화면)" aria-label="무료 명령어 검색" /></div>',
      '  <div class="voice-cmd-chips" id="voice-cmd-chips"></div>',
      '  <div class="voice-cmd-list" id="voice-cmd-list"><div class="voice-cmd-empty">불러오는 중…</div></div>',
      '  <div class="goal-actions"><button class="btn primary" type="button" id="voice-commands-close">닫기</button></div>',
      '</div>'
    ].join("\n");
    document.body.appendChild(wrap);
    wrap.addEventListener("mousedown", function (e) { if (e.target === wrap) wrap.remove(); });
    var close = wrap.querySelector("#voice-commands-close");
    if (close) close.addEventListener("click", function () { wrap.remove(); });
    var search = wrap.querySelector("#voice-cmd-search");
    if (search) search.addEventListener("input", paintCommandsModal);
    var show = function (data) {
      S.cmdData = data || { categories: [], total: 0 };
      paintCommandsModal();
    };
    if (S.cmdData) show(S.cmdData);
    else H().api("/api/voice/commands").then(show).catch(function () {
      var list = wrap.querySelector("#voice-cmd-list");
      if (list) list.innerHTML = '<div class="voice-cmd-empty">명령 목록을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.</div>';
    });
  }

  function applyHighlight(target) {
    ["voice-box-openai", "voice-box-local"].forEach(function (id) {
      var el = byId(id);
      if (!el) return;
      el.classList.remove("is-highlight");
      if ((target === "openai" || target === "both") && id === "voice-box-openai") el.classList.add("is-highlight");
      if ((target === "local" || target === "both") && id === "voice-box-local") el.classList.add("is-highlight");
    });
  }

  function onTestClick() {
    var msg = byId("voice-test-msg");
    if (msg) msg.textContent = "확인하는 중…";
    H().api("/api/voice/stt/test", { method: "POST", body: {} }).then(function (res) {
      S.testHighlight = (res && res.highlight) || "";
      applyHighlight(S.testHighlight);
      if (msg) msg.textContent = (res && res.message) || "확인을 마쳤어요.";
      if (S.testHighlight) {
        toast(S.testHighlight === "both" ? "둘 다 쓸 수 있어요. 하나를 골라 주세요." : "강조된 방법을 바로 쓸 수 있어요.");
      }
      loadStatus(false);
    }).catch(function (err) {
      if (msg) msg.textContent = "확인하지 못했어요. 잠시 후 다시 시도해 주세요.";
    });
  }

  // ── v0.8.2: 입력창 오른쪽 파란 마이크 버튼 + 첫 화면 카드 하이라이트 ──
  function syncMicButton() {
    var btn = byId("btn-mic");
    if (!btn) return;
    var on = !!(S.status && S.status.enabled);
    btn.classList.toggle("is-active", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.title = on ? "음성 제어 끄기" : "음성으로 말하기";
    btn.setAttribute("aria-label", on ? "음성 제어 끄기 (PTT)" : "음성 제어 (PTT)");
  }

  function refreshMicStatus() {
    if (!(window.Broccoli && window.Broccoli.state && window.Broccoli.state.token)) return;
    H().api("/api/voice/status").then(function (st) {
      S.status = st;
      syncMicButton();
    }).catch(function () {});
  }

  function highlightMic() {
    var btn = byId("btn-mic");
    if (!btn) return;
    btn.classList.remove("is-highlight");
    void btn.offsetWidth;
    btn.classList.add("is-highlight");
    setTimeout(function () { btn.classList.remove("is-highlight"); }, 3300);
  }

  function toggleFromMic() {
    if (S.status && S.status.enabled) {
      return saveConfig({ enabled: false }).then(function () {
        toast("음성 제어를 껐어요.");
        syncMicButton();
      });
    }
    openModeModal();
    return null;
  }

  function initMicButton() {
    var btn = byId("btn-mic");
    if (btn && !btn.getAttribute("data-voice-bound")) {
      btn.setAttribute("data-voice-bound", "1");
      btn.addEventListener("click", toggleFromMic);
      refreshMicStatus();
    }
    if (!S.micSyncTimer) {
      S.micSyncTimer = setInterval(function () {
        if (document.hidden) return;
        refreshMicStatus();
      }, 5000);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initMicButton);
  else initMicButton();

  window.BroccoliVoice = {
    render: render,
    reload: function () { loadStatus(true); },
    openEnableModal: function () { openModeModal(); },
    toggleFromMic: toggleFromMic,
    highlightMic: highlightMic,
    syncButton: syncMicButton,
    refreshStatus: refreshMicStatus
  };
})();
