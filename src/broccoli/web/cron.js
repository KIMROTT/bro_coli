/* 예약 화면 — 예약 목록·등록/편집 폼·일시정지/재개·즉시 실행·최근 실행 기록·공통 설정 (M3-5). */
window.BroccoliViews = window.BroccoliViews || {};

(function () {
  "use strict";

  var state = {
    jobs: [], settings: {}, timezone: "Asia/Seoul", unread: 0, scheduler: {},
    formOpen: false, editing: null, runsJobId: null, runs: [], detailId: null, detail: null
  };

  var FREQ_OPTIONS = [["hour", "매시"], ["day", "매일"], ["week", "매주"], ["month", "매월"]];
  var WEEKDAYS = [[1, "월"], [2, "화"], [3, "수"], [4, "목"], [5, "금"], [6, "토"], [0, "일"]];
  var STATUS_LABEL = {
    running: "실행 중", queued: "대기", completed: "완료", failed: "실패", canceled: "취소됨", skipped: "건너뜀"
  };
  var SKIP_LABEL = {
    missed: "놓친 예약 (앱이 꺼져 있었음)", overlap: "이전 실행이 아직 진행 중", busy: "다른 예약이 실행 중",
    budget: "월 사용 한도 초과", interrupted: "앱이 꺼져 실행이 중단됨"
  };
  var TRIGGER_LABEL = { schedule: "정시", manual: "즉시", catch_up: "놓친 것 보완" };

  function H() { return window.Broccoli; }
  function ph(name) { return window.phIcon ? window.phIcon(name) : ""; }
  function esc(text) { return H().esc(text == null ? "" : String(text)); }

  function pauseLabel(job) {
    return job && job.pause_reason === "failures" ? "실패로 일시정지" : "일시정지";
  }

  function statusBadge(status, job) {
    var cls = "badge";
    if (status === "completed") cls += " on";
    else if (status === "failed") cls += " user";
    else if (status === "skipped" || status === "canceled") cls += " stale";
    var label = STATUS_LABEL[status] || status || "—";
    if (job && !job.enabled) label = "일시정지";
    else if (job && job.paused) label = pauseLabel(job);
    return '<span class="' + cls + '">' + esc(label) + '</span>';
  }

  window.BroccoliViews.cron = function renderCron(root) {
    root.innerHTML = [
      '<div class="page wide">',
      '  <div class="page-head">',
      '    <h2 class="page-title">예약</h2>',
      '    <span class="pill" id="cron-count">0</span>',
      '    <span class="spacer"></span>',
      '    <button class="btn primary" id="cron-new" type="button">' + ph("plus") + ' 새 예약</button>',
      '  </div>',
      '  <p class="page-desc" id="cron-note">브로콜리가 켜져 있을 때만 실행돼요. 예약은 사용자가 직접 만들고, 결과는 각 예약의 전용 대화와 아래 기록에 남아요.</p>',
      '  <div id="cron-form"></div>',
      '  <div id="cron-jobs"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>',
      '  <div id="cron-runs-section" hidden></div>',
      '  <div id="cron-common"></div>',
      '</div>'
    ].join("\n");
    root.querySelector("#cron-new").addEventListener("click", function () { openForm(root, null); });
    load(root);
  };

  function load(root) {
    return H().api("/api/cron").then(function (res) {
      state.jobs = (res && res.jobs) || [];
      state.settings = (res && res.settings) || {};
      state.timezone = (res && res.timezone) || "Asia/Seoul";
      state.unread = (res && res.unread) || 0;
      state.scheduler = (res && res.scheduler) || {};
      var count = root.querySelector("#cron-count");
      if (count) count.textContent = state.jobs.length + "개";
      var note = root.querySelector("#cron-note");
      if (note) note.textContent = "브로콜리가 켜져 있을 때만 실행돼요 · 시간대 " + state.timezone + " (설정에서 변경) · 예약은 사용자가 직접 만들어요.";
      if (state.unread > 0) {
        H().api("/api/cron/seen", { method: "POST", body: {} }).then(function () {
          state.unread = 0;
          if (typeof H().loadCronBadge === "function") H().loadCronBadge();
        }).catch(function () {});
      } else if (typeof H().loadCronBadge === "function") {
        H().loadCronBadge();
      }
      paintJobs(root);
      paintCommon(root);
      if (window.__broccoliFocusJob) {
        var focusId = String(window.__broccoliFocusJob);
        window.__broccoliFocusJob = null;
        var target = root.querySelector('.cron-card[data-job="' + focusId.replace(/"/g, '\\"') + '"]');
        if (target) {
          target.classList.add("focus-flash");
          try { target.scrollIntoView({ block: "center" }); } catch (err) { /* ignore */ }
          setTimeout(function () { target.classList.remove("focus-flash"); }, 3200);
        }
      }
      if (state.runsJobId) loadRuns(root, state.runsJobId);
    }).catch(function (err) {
      var box = root.querySelector("#cron-jobs");
      if (box) box.innerHTML = '<div class="panel"><p class="err-text">불러오지 못했어요: ' + esc(err.message) + '</p></div>';
    });
  }

  function paintJobs(root) {
    var box = root.querySelector("#cron-jobs");
    if (!box) return;
    if (!state.jobs.length) {
      box.innerHTML = '<div class="panel"><div class="skill-empty">' + ph("clock") +
        '<p>아직 예약 작업이 없어요. <strong>[+ 새 예약]</strong>으로 매일 아침 요약 같은 일을 맡겨 보세요.</p>' +
        '<p class="meta-line">예: 매일 09:00 · "어제 대화를 5줄로 요약해 줘" (읽기 전용)</p></div></div>';
      return;
    }
    box.innerHTML = state.jobs.map(function (job) {
      var jid = esc(job.id);
      var stateBadge = job.is_running
        ? '<span class="badge on">실행 중</span>'
        : (job.paused ? '<span class="badge' + (job.pause_reason === "failures" ? " user" : "") + '">' + pauseLabel(job) + '</span>'
          : (job.enabled ? '<span class="badge on">켜짐</span>' : '<span class="badge">일시정지</span>'));
      var lastLine = job.last_status
        ? ('최근 실행: ' + esc(STATUS_LABEL[job.last_status] || job.last_status) + (job.last_run_local ? ' · ' + esc(job.last_run_local) : ''))
        : '아직 실행한 적이 없어요';
      var modeBadge = job.mode === "autonomy"
        ? '<span class="badge user" title="자율 모드 — 쓰기·셸 도구를 승인 없이 씁니다. 삭제·보호 파일 수정은 거부돼요">자율</span>'
        : '<span class="badge">읽기 전용</span>';
      return '<div class="panel cron-card" data-job="' + jid + '">' +
        '<div class="cron-head">' +
        '  <strong class="cron-title">' + esc(job.name) + '</strong>' + stateBadge + modeBadge +
        (job.consecutive_failures > 0 ? '<span class="badge stale">연속 실패 ' + Number(job.consecutive_failures) + '회</span>' : '') +
        '</div>' +
        '<p class="cron-sched">' + esc(job.preview || job.describe || job.schedule) +
        ' · 다음 실행: <strong>' + esc(job.next_run_local || "없음") + '</strong></p>' +
        '<p class="meta-line"><span class="mono">' + esc(job.schedule) + '</span> · ' + lastLine + ' · 최대 ' + Number(job.max_steps) + '단계 · ' +
        (Number(job.max_budget_seconds) > 0 ? Number(job.max_budget_seconds) + '초' : "전역 시간 예산") + '</p>' +
        '<div class="cron-actions">' +
        '  <button class="btn small primary" type="button" data-act="run">' + ph("play") + ' 지금 실행</button>' +
        '  <button class="btn small" type="button" data-act="toggle">' + (job.enabled ? "일시정지" : "재개") + '</button>' +
        '  <button class="btn small" type="button" data-act="runs">최근 기록</button>' +
        '  <button class="btn small" type="button" data-act="open"' + (job.session_id ? "" : " disabled") + '>대화 열기</button>' +
        '  <button class="btn small" type="button" data-act="edit">편집</button>' +
        '  <button class="btn small danger" type="button" data-act="delete">' + ph("trash") + ' 삭제</button>' +
        '</div></div>';
    }).join("\n");
    box.querySelectorAll(".cron-card").forEach(function (card) {
      var jobId = card.getAttribute("data-job");
      var job = state.jobs.filter(function (j) { return j.id === jobId; })[0];
      if (!job) return;
      card.querySelectorAll("[data-act]").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var act = btn.getAttribute("data-act");
          if (act === "edit") openForm(root, job);
          else if (act === "runs") { state.runsJobId = job.id; state.detailId = null; loadRuns(root, job.id); }
          else if (act === "open") { if (job.session_id) H().showView("chat", job.session_id); }
          else if (act === "toggle") {
            H().api("/api/cron/" + encodeURIComponent(job.id), { method: "PATCH", body: { enabled: !job.enabled } })
              .then(function (res) {
                var updated = res && res.job;
                H().toast(updated && updated.enabled ? "예약을 다시 켰어요 — 다음 실행: " + (updated.next_run_local || "") : "예약을 일시정지했어요");
                return load(root);
              }).catch(function (err) { H().toast(err.message); });
          } else if (act === "run") {
            btn.disabled = true;
            H().api("/api/cron/" + encodeURIComponent(job.id) + "/run", { method: "POST", body: {} })
              .then(function () {
                H().toast("지금 실행을 시작했어요 — 결과는 아래 [최근 기록]에 쌓여요");
                state.runsJobId = job.id;
                return load(root);
              }).catch(function (err) { btn.disabled = false; H().toast(err.message); });
          } else if (act === "delete") {
            if (!(await window.BroccoliModal.confirm("예약 '" + job.name + "'을(를) 지울까요? 실행 기록도 함께 사라지고, 대화는 남아요.", { title: "예약 삭제", confirmText: "삭제" }))) return;
            H().api("/api/cron/" + encodeURIComponent(job.id), { method: "DELETE" })
              .then(function () {
                H().toast("예약을 지웠어요");
                if (state.runsJobId === job.id) { state.runsJobId = null; var sec = root.querySelector("#cron-runs-section"); if (sec) sec.hidden = true; }
                /* v0.6.0 파트 B: 예약 카드를 250ms 접은 뒤 목록 갱신(모션 축소 시 즉시 제거) */
                var collapse = window.BroccoliMotion && window.BroccoliMotion.collapse;
                if (collapse) collapse(card).then(function () { return load(root); });
                else return load(root);
              }).catch(function (err) { H().toast(err.message); });
          }
        });
      });
    });
  }

  /* ── 등록/편집 폼 — 쉬운 시간 선택기(매시/매일/매주/매월) + 한국어 미리보기 + 세부 설정 접기 ── */
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function hourLabel(h) {
    var period = h < 12 ? "오전" : "오후";
    var h12 = h % 12; if (h12 === 0) h12 = 12;
    return period + " " + h12 + "시";
  }
  function rangeList(from, to) { var out = []; for (var i = from; i <= to; i++) out.push(i); return out; }

  /* 간단한 cron 식이면 선택기 상태로 되돌린다 — 아니면 null(직접 입력) */
  function parseCronToPicker(expr) {
    var f = String(expr || "").trim().split(/\s+/);
    if (f.length !== 5) return null;
    var min = f[0], hour = f[1], dom = f[2], mon = f[3], dow = f[4];
    if (!/^\d+$/.test(min) || mon !== "*") return null;
    var m = Number(min); if (m < 0 || m > 59) return null;
    if (!/^\d+$/.test(hour)) {
      if (hour === "*" && dom === "*" && dow === "*") return { freq: "hour", minute: m, hour: 9, dows: [1], dom: 1 };
      return null;
    }
    var h = Number(hour); if (h < 0 || h > 23) return null;
    if (dom === "*" && dow === "*") return { freq: "day", minute: m, hour: h, dows: [1], dom: 1 };
    if (dom === "*" && /^[0-7](,[0-7])*$/.test(dow)) {
      var seen = {}, list = [];
      dow.split(",").forEach(function (d) { var v = Number(d) % 7; if (!seen[v]) { seen[v] = true; list.push(v); } });
      if (list.length) return { freq: "week", minute: m, hour: h, dows: list, dom: 1 };
    }
    if (dow === "*" && /^\d+$/.test(dom)) {
      var d = Number(dom); if (d >= 1 && d <= 31) return { freq: "month", minute: m, hour: h, dows: [1], dom: d };
    }
    return null;
  }

  function buildCron(st) {
    if (st.freq === "hour") return st.minute + " * * * *";
    if (st.freq === "week") {
      var ds = st.dows.slice().sort(function (a, b) { return (a === 0 ? 7 : a) - (b === 0 ? 7 : b); });
      return st.minute + " " + st.hour + " * * " + ds.join(",");
    }
    if (st.freq === "month") return st.minute + " " + st.hour + " " + st.dom + " * *";
    return st.minute + " " + st.hour + " * * *";
  }

  /* M4-5: 일반 모드에서는 쉬운 예약 선택기만, 개발자 모드에서는 고급 cron 식·세부 설정을 펼쳐 보여 준다. */
  function isDevMode() {
    var H = window.Broccoli || {};
    if (typeof H.uiMode === "function") return H.uiMode() === "developer";
    var snap = H.state && H.state.settings;
    return !!(snap && snap.settings && snap.settings["ui.mode"] === "developer");
  }

  function openForm(root, job) {
    state.formOpen = true;
    state.editing = job ? job.id : null;
    var box = root.querySelector("#cron-form");
    if (!box) return;
    var s = state.settings || {};
    var d = {
      name: job ? job.name : "", prompt: job ? job.prompt : "", schedule: job ? job.schedule : "0 9 * * *",
      mode: job ? job.mode : (s.default_mode || "readonly"),
      max_steps: job ? job.max_steps : (s.default_max_steps != null ? s.default_max_steps : 6),
      max_budget_seconds: job ? job.max_budget_seconds : (s.default_max_budget_seconds != null ? s.default_max_budget_seconds : 180)
    };
    var parsed = parseCronToPicker(d.schedule);
    var picked = parsed || { freq: "day", minute: 0, hour: 9, dows: [1], dom: 1 };
    function options(list, cur, fmt) {
      return list.map(function (v) {
        return '<option value="' + v + '"' + (v === cur ? " selected" : "") + ">" + esc(fmt(v)) + "</option>";
      }).join("");
    }
    var hourOpts = options(rangeList(0, 23), picked.hour, hourLabel);
    var minOpts = options(rangeList(0, 59), picked.minute, function (v) { return pad2(v) + "분"; });
    var domOpts = options(rangeList(1, 31), picked.dom, function (v) { return v + "일"; });
    var dowBoxes = WEEKDAYS.map(function (w) {
      return '<label class="dow-chip"><input type="checkbox" data-dow="' + w[0] + '"' +
        (picked.dows.indexOf(w[0]) >= 0 ? " checked" : "") + ' /><span>' + w[1] + "</span></label>";
    }).join("");
    var freqBtns = FREQ_OPTIONS.map(function (o) {
      return '<button type="button" class="' + (picked.freq === o[0] ? "active" : "") + '" data-freq="' + o[0] + '">' + o[1] + "</button>";
    }).join("");

    box.innerHTML = [
      '<div class="panel cron-form">',
      '<div class="cron-head"><strong>' + (job ? "예약 편집" : "새 예약") + '</strong><span class="spacer"></span>' +
      '<span class="meta-line">시간대: ' + esc(state.timezone) + "</span></div>",
      '<div class="field"><label for="cron-f-name">이름</label><input class="input" id="cron-f-name" type="text" maxlength="60" placeholder="예: 아침 요약" /></div>',
      '<div class="field"><label for="cron-f-prompt">시킬 일 <span class="field-soft">— 콜리에게 시킬 내용</span></label>' +
      '<textarea class="input" id="cron-f-prompt" rows="4" placeholder="예: 어제 나눈 대화를 5줄로 요약해 줘."></textarea></div>',
      '<div class="field"><span class="field-label" id="cron-f-when-label">언제 실행할지</span>',
      '  <div class="cron-builder" role="group" aria-labelledby="cron-f-when-label">',
      '    <div class="seg cron-freq" id="cron-f-freq" role="group" aria-label="반복 주기">' + freqBtns + "</div>",
      '    <div class="cron-row">',
      '      <label class="cron-pick" id="cron-pick-hour"><span>시</span><select class="input" id="cron-f-hour">' + hourOpts + "</select></label>",
      '      <label class="cron-pick"><span>분</span><select class="input" id="cron-f-minute">' + minOpts + "</select></label>",
      '      <label class="cron-pick" id="cron-pick-dom"><span>날짜</span><select class="input" id="cron-f-dom">' + domOpts + "</select></label>",
      "    </div>",
      '    <div class="dow-list" id="cron-f-dows" role="group" aria-label="요일">' + dowBoxes + "</div>",
      '    <p class="cron-preview" id="cron-f-preview" role="status" aria-live="polite"></p>',
      '    <details class="cron-advanced" id="cron-f-advanced" data-mode="dev"><summary>직접 입력(고급)</summary>',
      '      <p class="field-hint" style="margin-bottom:6px">cron 식(분 시 일 월 요일)을 직접 쓰고 싶을 때만 여세요. 여기 값을 바꾸면 위 선택 대신 이 식이 저장돼요.</p>',
      '      <input class="input mono" id="cron-f-schedule" type="text" spellcheck="false" placeholder="0 9 * * *" aria-label="cron 식" />',
      '      <p class="field-hint" id="cron-f-custom-note" hidden>직접 입력한 cron 식이 저장돼요 — 위 선택을 바꾸면 이 값이 다시 채워져요.</p>',
      "    </details>",
      "  </div></div>",
      '<details class="cron-advanced cron-details" id="cron-f-details" data-mode="dev"><summary>세부 설정 (기본값 권장)</summary>',
      '  <div class="field"><label for="cron-f-mode">실행 모드</label><select class="input" id="cron-f-mode">',
      '    <option value="readonly">읽기 전용 (파일 쓰기·삭제·터미널 도구 거부)</option>',
      '    <option value="autonomy">자율 (파일 쓰기·터미널 도구를 승인 없이 실행)</option>',
      "  </select>",
      '  <p class="field-hint" id="cron-f-warn" hidden>자율 모드에서도 파일 삭제·보호 파일(MEMORY.md·SOUL.md 등) 수정·승인이 필요한 도구는 예약 실행에서 거부돼요. 질문이 필요하면 실행이 멈춰요.</p></div>',
      '  <div class="field-row" style="flex-wrap:wrap">',
      '    <div class="field" style="flex:1 1 180px"><label for="cron-f-steps">최대 단계 (1~20)</label><input class="input" id="cron-f-steps" type="number" min="1" max="20" step="1" /></div>',
      '    <div class="field" style="flex:1 1 220px"><label for="cron-f-budget">최대 실행 시간(초, 0=전역)</label><input class="input" id="cron-f-budget" type="number" min="0" max="3600" step="30" /></div>',
      "  </div>",
      "</details>",
      '<div class="field-row" style="flex-wrap:wrap; margin-top:4px">',
      '  <button class="btn primary" type="button" id="cron-f-save">' + ph("floppy-disk") + " 저장</button>",
      '  <button class="btn" type="button" id="cron-f-cancel">취소</button>',
      '  <span class="meta-line" id="cron-f-msg" role="status"></span>',
      "</div></div>"
    ].join("\n");

    var devMode = isDevMode();
    var advEl = box.querySelector("#cron-f-advanced");
    var detEl = box.querySelector("#cron-f-details");
    if (advEl) { advEl.hidden = !devMode; advEl.open = devMode; }
    if (detEl) { detEl.hidden = !devMode; detEl.open = devMode; }
    box.querySelector("#cron-f-name").value = d.name;
    box.querySelector("#cron-f-prompt").value = d.prompt;
    box.querySelector("#cron-f-mode").value = d.mode;
    box.querySelector("#cron-f-steps").value = d.max_steps;
    box.querySelector("#cron-f-budget").value = d.max_budget_seconds;
    var warn = box.querySelector("#cron-f-warn");
    var modeSel = box.querySelector("#cron-f-mode");
    function syncWarn() { if (warn) warn.hidden = modeSel.value !== "autonomy"; }
    syncWarn();
    modeSel.addEventListener("change", syncWarn);

    var schedInput = box.querySelector("#cron-f-schedule");
    var previewEl = box.querySelector("#cron-f-preview");
    var customNote = box.querySelector("#cron-f-custom-note");
    var hourWrap = box.querySelector("#cron-pick-hour");
    var domWrap = box.querySelector("#cron-pick-dom");
    var dowWrap = box.querySelector("#cron-f-dows");
    var st = { freq: picked.freq, minute: picked.minute, hour: picked.hour, dows: picked.dows.slice(), dom: picked.dom };
    var previewTimer = null, previewSeq = 0;
    schedInput.value = d.schedule;
    if (!parsed) {
      box.querySelector("#cron-f-advanced").open = true;
      customNote.hidden = false;
    }

    function showPickerForFreq() {
      hourWrap.hidden = st.freq === "hour";
      domWrap.hidden = st.freq !== "month";
      dowWrap.hidden = st.freq !== "week";
    }

    function requestPreview() {
      clearTimeout(previewTimer);
      var expr = schedInput.value.trim();
      var seq = ++previewSeq;
      if (!expr) {
        previewEl.className = "cron-preview";
        previewEl.textContent = "요일을 하나 이상 골라 주세요.";
        return;
      }
      if (!previewEl.textContent) {
        previewEl.className = "cron-preview";
        previewEl.textContent = "미리보기를 확인하는 중…";
      }
      previewTimer = setTimeout(function () {
        H().api("/api/cron/preview", { method: "POST", body: { schedule: expr } }).then(function (res) {
          if (seq !== previewSeq) return;
          previewEl.className = "cron-preview ok";
          previewEl.textContent = (res.preview || res.describe || expr) +
            (res.next_run_local ? " · 다음 실행: " + res.next_run_local : "");
        }).catch(function (err) {
          if (seq !== previewSeq) return;
          previewEl.className = "cron-preview err-text";
          previewEl.textContent = err.message || "스케줄을 확인하지 못했어요.";
        });
      }, 160);
    }

    function syncFromPicker() {
      st.minute = Number(box.querySelector("#cron-f-minute").value);
      st.hour = Number(box.querySelector("#cron-f-hour").value);
      st.dom = Number(box.querySelector("#cron-f-dom").value);
      var dows = [];
      box.querySelectorAll("[data-dow]").forEach(function (cb) { if (cb.checked) dows.push(Number(cb.getAttribute("data-dow"))); });
      st.dows = dows;
      customNote.hidden = true;
      if (st.freq === "week" && !dows.length) schedInput.value = "";
      else schedInput.value = buildCron(st);
      requestPreview();
    }

    box.querySelectorAll("#cron-f-freq button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        box.querySelectorAll("#cron-f-freq button").forEach(function (b) { b.classList.toggle("active", b === btn); });
        st.freq = btn.getAttribute("data-freq");
        showPickerForFreq();
        syncFromPicker();
      });
    });
    ["#cron-f-hour", "#cron-f-minute", "#cron-f-dom"].forEach(function (sel) {
      box.querySelector(sel).addEventListener("change", syncFromPicker);
    });
    box.querySelectorAll("[data-dow]").forEach(function (cb) { cb.addEventListener("change", syncFromPicker); });
    schedInput.addEventListener("input", function () { customNote.hidden = false; requestPreview(); });
    showPickerForFreq();
    requestPreview();

    box.querySelector("#cron-f-cancel").addEventListener("click", function () { closeForm(root); });
    box.querySelector("#cron-f-save").addEventListener("click", function () {
      var btn = box.querySelector("#cron-f-save");
      var msg = box.querySelector("#cron-f-msg");
      var schedule = schedInput.value.trim();
      if (!schedule) {
        if (msg) { msg.textContent = "요일을 하나 이상 골라 주세요."; msg.className = "meta-line err-text"; }
        return;
      }
      var payload = {
        name: box.querySelector("#cron-f-name").value.trim(),
        prompt: box.querySelector("#cron-f-prompt").value.trim(),
        schedule: schedule,
        mode: modeSel.value,
        max_steps: Number(box.querySelector("#cron-f-steps").value || 6),
        max_budget_seconds: Number(box.querySelector("#cron-f-budget").value || 0)
      };
      btn.disabled = true;
      var req = state.editing
        ? H().api("/api/cron/" + encodeURIComponent(state.editing), { method: "PUT", body: payload })
        : H().api("/api/cron", { method: "POST", body: payload });
      req.then(function (res) {
        var saved = res && res.job;
        H().toast(state.editing ? "예약을 저장했어요" : "예약을 만들었어요 — 다음 실행: " + (saved && saved.next_run_local ? saved.next_run_local : "?"));
        closeForm(root);
        return load(root);
      }).catch(function (err) {
        btn.disabled = false;
        if (msg) { msg.textContent = err.message; msg.className = "meta-line err-text"; }
        H().toast(err.message);
      });
    });
    box.scrollIntoView({ block: "nearest" });
    var nameEl = box.querySelector("#cron-f-name");
    if (nameEl) nameEl.focus();
  }

  function closeForm(root) {
    state.formOpen = false;
    state.editing = null;
    var box = root.querySelector("#cron-form");
    if (box) box.innerHTML = "";
  }

  /* ── 최근 실행 기록 ───────────────────────────────────── */
  /* 본문은 창(window)이 아니라 안쪽 스크롤 영역이 굴러간다 — 영역 맨 위로 맞추고 겹침 툴바+블러 띠 높이만큼 되돌린다 */
  function scrollToSection(sec) {
    if (!sec || !sec.scrollIntoView) return;
    sec.scrollIntoView({ block: "start" });
    var el = sec.parentElement;
    while (el && el !== document.body) {
      if (el.scrollHeight > el.clientHeight + 4) { el.scrollTop = Math.max(0, el.scrollTop - 108); return; }
      el = el.parentElement;
    }
  }

  function loadRuns(root, jobId) {
    var sec = root.querySelector("#cron-runs-section");
    if (!sec) return;
    var job = state.jobs.filter(function (j) { return j.id === jobId; })[0];
    sec.hidden = false;
    sec.innerHTML = '<div class="panel"><p class="meta-line">실행 기록을 불러오는 중…</p></div>';
    H().api("/api/cron/" + encodeURIComponent(jobId) + "/runs?limit=20").then(function (res) {
      state.runsJobId = jobId;
      state.runs = (res && res.runs) || [];
      paintRuns(root, job);
      scrollToSection(sec);
    }).catch(function (err) {
      sec.innerHTML = '<div class="panel"><p class="err-text">' + esc(err.message) + '</p></div>';
    });
  }

  function paintRuns(root, job) {
    var sec = root.querySelector("#cron-runs-section");
    if (!sec) return;
    var title = job ? "최근 실행 기록 — " + esc(job.name) : "최근 실행 기록";
    var html = '<div class="group-label">' + title + '</div><div class="panel">';
    if (!state.runs.length) {
      html += '<p class="meta-line">아직 실행 기록이 없어요. [지금 실행]을 눌러 바로 한 번 돌려 볼 수 있어요.</p>';
    } else {
      html += state.runs.map(function (r) {
        var rid = esc(r.id);
        var when = r.finished_local || r.started_local || r.scheduled_local || "";
        var skip = r.skip_reason ? ("사유: " + esc(SKIP_LABEL[r.skip_reason] || r.skip_reason)) : "";
        var summary = r.status === "skipped" ? skip : ((r.result_text || "").replace(/\s+/g, " ").slice(0, 140) || skip || "");
        var open = state.detailId === r.id && state.detail ? true : false;
        return '<div class="cron-run-row" data-run="' + rid + '">' +
          '<div class="cron-run-main">' +
          '  <span class="badge">' + esc(TRIGGER_LABEL[r.trigger] || r.trigger) + '</span> ' +
          statusBadge(r.status) + ' <span class="meta-line">' + esc(when) + '</span>' +
          '  <div class="cron-run-text">' + esc(summary) + '</div>' +
          '</div>' +
          '<div class="cron-actions">' +
          '  <button class="btn small" type="button" data-run-detail="' + rid + '">' + (open ? "접기" : "자세히") + '</button>' +
          (r.run_id ? '  <button class="btn small" type="button" data-run-open="' + rid + '">대화 열기</button>' : '') +
          '</div>' +
          (open ? '<pre class="card-preview cron-run-detail">' + esc(detailText(state.detail)) + '</pre>' : '') +
          '</div>';
      }).join("\n");
    }
    html += '</div>';
    sec.innerHTML = html;
    sec.querySelectorAll("[data-run-detail]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var rid = btn.getAttribute("data-run-detail");
        if (state.detailId === rid) { state.detailId = null; state.detail = null; paintRuns(root, job); return; }
        btn.disabled = true;
        H().api("/api/cron/runs/" + encodeURIComponent(rid)).then(function (detail) {
          state.detailId = rid;
          state.detail = detail;
          paintRuns(root, job);
        }).catch(function (err) { btn.disabled = false; H().toast(err.message); });
      });
    });
    sec.querySelectorAll("[data-run-open]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var rid = btn.getAttribute("data-run-open");
        var row = state.runs.filter(function (x) { return x.id === rid; })[0];
        if (!row || !row.run_id) return;
        var target = state.jobs.filter(function (j) { return j.id === state.runsJobId; })[0];
        if (target && target.session_id) H().showView("chat", target.session_id);
      });
    });
  }

  function detailText(d) {
    if (!d) return "";
    var lines = [];
    lines.push("상태: " + (STATUS_LABEL[d.status] || d.status) + " · 실행 방식: " + (TRIGGER_LABEL[d.trigger] || d.trigger));
    lines.push("예정: " + (d.scheduled_local || "—") + " · 시작: " + (d.started_local || "—") + " · 끝: " + (d.finished_local || "—"));
    if (d.skip_reason) lines.push("건너뜀 사유: " + (SKIP_LABEL[d.skip_reason] || d.skip_reason));
    lines.push("");
    lines.push(d.result_text || "(결과 텍스트 없음)");
    var calls = d.tool_calls || [];
    if (calls.length) {
      lines.push("");
      lines.push("도구 호출 " + calls.length + "건:");
      calls.forEach(function (c) {
        lines.push("  #" + c.step_no + " " + c.tool + " [" + c.status + "]" + (c.summary ? " " + c.summary : ""));
      });
    }
    return lines.join("\n");
  }

  /* ── 공통 설정 ────────────────────────────────────────── */
  function paintCommon(root) {
    var box = root.querySelector("#cron-common");
    if (!box) return;
    var s = state.settings || {};
    box.innerHTML = '<details class="panel cron-common" data-mode="dev"><summary>예약 공통 설정</summary>' +
      '<div class="field"><label class="card-check"><input type="checkbox" id="cron-s-enabled" /> 예약 실행 켜기 (끄면 어떤 예약도 실행되지 않아요)</label></div>' +
      '<div class="field-row" style="flex-wrap:wrap; align-items:flex-end">' +
      '<div class="field" style="flex:0 1 220px"><label for="cron-s-missed">앱이 꺼져 있던 동안 놓친 예약</label>' +
      '<select class="input" id="cron-s-missed"><option value="once">켜진 직후 1회 보완 (유예 안)</option><option value="skip">항상 건너뛰기</option></select></div>' +
      '<div class="field" style="flex:0 1 150px"><label for="cron-s-grace">보완 유예(시간)</label><input class="input" id="cron-s-grace" type="number" min="1" max="168" step="1" /></div>' +
      '<div class="field" style="flex:0 1 130px"><label for="cron-s-parallel">동시 실행 수</label><input class="input" id="cron-s-parallel" type="number" min="1" max="5" step="1" /></div>' +
      '<div class="field" style="flex:0 1 150px"><label for="cron-s-fail">연속 실패 시 정지(0=끔)</label><input class="input" id="cron-s-fail" type="number" min="0" max="20" step="1" /></div>' +
      '<div class="field" style="flex:0 1 150px"><label for="cron-s-keep">실행 기록 보관(개)</label><input class="input" id="cron-s-keep" type="number" min="5" max="200" step="5" /></div>' +
      '</div>' +
      '<div class="field"><label class="card-check"><input type="checkbox" id="cron-s-budget" /> 이번 달 사용 한도(budget.monthly_cap_krw)를 넘으면 예약을 건너뛰기</label></div>' +
      '<div class="field-row" style="flex-wrap:wrap; align-items:flex-end">' +
      '<div class="field" style="flex:0 1 180px"><label for="cron-s-mode">새 예약 기본 모드</label>' +
      '<select class="input" id="cron-s-mode"><option value="readonly">읽기 전용</option><option value="autonomy">자율</option></select></div>' +
      '<div class="field" style="flex:0 1 130px"><label for="cron-s-steps">기본 최대 단계</label><input class="input" id="cron-s-steps" type="number" min="1" max="20" step="1" /></div>' +
      '<div class="field" style="flex:0 1 160px"><label for="cron-s-budget-sec">기본 실행 시간(초)</label><input class="input" id="cron-s-budget-sec" type="number" min="0" max="3600" step="30" /></div>' +
      '</div>' +
      '<div class="field-row" style="flex-wrap:wrap; margin-top:4px">' +
      '<button class="btn" type="button" id="cron-s-save">공통 설정 저장</button>' +
      '<span class="meta-line" id="cron-s-msg" role="status"></span>' +
      '</div></details>';

    var commonEl = box.querySelector(".cron-common");
    var commonDev = isDevMode();
    if (commonEl) { commonEl.hidden = !commonDev; commonEl.open = commonDev; }
    box.querySelector("#cron-s-enabled").checked = s.enabled !== false;
    box.querySelector("#cron-s-missed").value = s.missed_policy === "skip" ? "skip" : "once";
    box.querySelector("#cron-s-grace").value = s.missed_grace_hours != null ? s.missed_grace_hours : 24;
    box.querySelector("#cron-s-parallel").value = s.max_parallel_jobs != null ? s.max_parallel_jobs : 1;
    box.querySelector("#cron-s-fail").value = s.failure_pause_after != null ? s.failure_pause_after : 3;
    box.querySelector("#cron-s-keep").value = s.output_retention != null ? s.output_retention : 50;
    box.querySelector("#cron-s-budget").checked = s.skip_when_over_budget !== false;
    box.querySelector("#cron-s-mode").value = s.default_mode === "autonomy" ? "autonomy" : "readonly";
    box.querySelector("#cron-s-steps").value = s.default_max_steps != null ? s.default_max_steps : 6;
    box.querySelector("#cron-s-budget-sec").value = s.default_max_budget_seconds != null ? s.default_max_budget_seconds : 180;

    box.querySelector("#cron-s-save").addEventListener("click", function () {
      var msg = box.querySelector("#cron-s-msg");
      var body = {
        "cron.enabled": !!box.querySelector("#cron-s-enabled").checked,
        "cron.missed_policy": box.querySelector("#cron-s-missed").value,
        "cron.missed_grace_hours": Number(box.querySelector("#cron-s-grace").value || 24),
        "cron.max_parallel_jobs": Number(box.querySelector("#cron-s-parallel").value || 1),
        "cron.failure_pause_after": Number(box.querySelector("#cron-s-fail").value || 0),
        "cron.output_retention": Number(box.querySelector("#cron-s-keep").value || 50),
        "cron.skip_when_over_budget": !!box.querySelector("#cron-s-budget").checked,
        "cron.default_mode": box.querySelector("#cron-s-mode").value,
        "cron.default_max_steps": Number(box.querySelector("#cron-s-steps").value || 6),
        "cron.default_max_budget_seconds": Number(box.querySelector("#cron-s-budget-sec").value || 0)
      };
      H().api("/api/settings", { method: "PUT", body: body }).then(function (res) {
        var s2 = (res && res.settings) || {};
        H().toast("예약 공통 설정을 저장했어요");
        if (msg) { msg.textContent = "저장했어요."; msg.className = "meta-line ok-text"; }
        state.settings = {
          enabled: s2["cron.enabled"] !== false, missed_policy: s2["cron.missed_policy"] || "once",
          missed_grace_hours: s2["cron.missed_grace_hours"], max_parallel_jobs: s2["cron.max_parallel_jobs"],
          default_mode: s2["cron.default_mode"] || "readonly", default_max_steps: s2["cron.default_max_steps"],
          default_max_budget_seconds: s2["cron.default_max_budget_seconds"],
          skip_when_over_budget: s2["cron.skip_when_over_budget"] !== false,
          failure_pause_after: s2["cron.failure_pause_after"], output_retention: s2["cron.output_retention"]
        };
      }).catch(function (err) {
        if (msg) { msg.textContent = err.message; msg.className = "meta-line err-text"; }
        H().toast(err.message);
      });
    });
  }
})();
