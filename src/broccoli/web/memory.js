/* 기억·성격 화면 — 탭 2개: 장기 기억(MEMORY.md + 항목) / 말투·성격(SOUL.md + 프리셋 4종) (§7, §4.5). */
window.BroccoliViews = window.BroccoliViews || {};

(function () {
  "use strict";

  var KINDS = [["fact", "사실"], ["preference", "선호"], ["project", "진행 중"], ["contact", "연락처"], ["rule", "하지 말 것"]];
  var tab = "memory";
  var itemsCache = [];

  function kindLabel(kind) {
    for (var i = 0; i < KINDS.length; i += 1) if (KINDS[i][0] === kind) return KINDS[i][1];
    return kind || "기타";
  }

  window.BroccoliViews.memory = function renderMemoryView(root, param) {
    if (param === "memory" || param === "soul") tab = param;
    paint(root);
  };

  function paint(root) {
    var ph = window.phIcon || function () { return ""; };
    root.innerHTML = [
      '<div class="page wide">',
      '  <div class="page-head">',
            '    <h2 class="page-title">기억·성격</h2>',
      '  </div>',
      '  <p class="page-desc">오래 기억할 사실(MEMORY.md)과 말투·성격(SOUL.md)을 보고 고치는 곳입니다. 기억은 화면에서 직접 고치고 지울 수 있습니다.</p>',
      '  <div class="tabs" role="tablist">',
      '    <button class="tab' + (tab === "memory" ? " active" : "") + '" type="button" role="tab" data-tab="memory">' + ph("file-text") + ' 장기 기억</button>',
      '    <button class="tab' + (tab === "soul" ? " active" : "") + '" type="button" role="tab" data-tab="soul">' + ph("chat-teardrop-text") + ' 말투·성격</button>',
      '  </div>',
      '  <div id="mem-body"></div>',
      '</div>'
    ].join("\n");
    root.querySelectorAll("[data-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        tab = btn.getAttribute("data-tab");
        history.replaceState(null, "", location.pathname + location.search + "#/memory/" + tab);
        paint(root);
      });
    });
    if (tab === "memory") renderMemory(root); else renderSoul(root);
  }

  /* ── 장기 기억 ─────────────────────────────────────────── */
  function renderMemory(root) {
    var H = window.Broccoli;
    var ph = window.phIcon;
    var body = root.querySelector("#mem-body");
    body.innerHTML = [
      '<div class="group-label">장기 기억 (MEMORY.md)</div>',
      '<div class="panel">',
      '  <p class="field-hint" style="margin-bottom:8px">사람이 읽는 장기 기억 문서예요. 여기 적은 내용은 대화할 때마다 콜리에게 전달됩니다. 앞 1,500자까지 프롬프트에 들어가요.</p>',
      '  <div class="field"><textarea class="input code" id="mem-md" rows="8" spellcheck="false"></textarea>',
      '    <div class="field-row"><span class="meta-line" id="mem-md-count"></span><span style="flex:1"></span>',
      '    <button class="btn primary" id="mem-md-save" type="button">' + ph("floppy-disk") + ' 저장</button></div></div>',
      '</div>',
      '<div class="group-label">기억 항목</div>',
      '<div class="panel">',
      '  <div class="field-row" style="margin-bottom:10px; flex-wrap:wrap">',
      '    <select class="input" id="mem-kind" aria-label="기억 종류" style="max-width:140px">' +
        KINDS.map(function (k) { return '<option value="' + k[0] + '">' + k[1] + '</option>'; }).join("") + '</select>',
      '    <input class="input" id="mem-text" type="text" maxlength="200" placeholder="한 문장으로 기억할 내용 (예: 답변은 짧게)" style="flex:1 1 220px" />',
      '    <label class="meta-line"><input type="checkbox" id="mem-pin" /> 고정</label>',
      '    <button class="btn primary" id="mem-add" type="button">' + ph("plus") + ' 추가</button>',
      '  </div>',
      '  <div class="field-row" style="margin-bottom:8px">',
      '    <input class="input" id="mem-search" type="search" placeholder="기억 검색 (예: 파이썬)" />',
      '    <button class="btn" id="mem-search-btn" type="button">' + ph("search") + ' 검색</button>',
      '  </div>',
      '  <div class="mem-list" id="mem-items"><p class="empty-row">불러오는 중…</p></div>',
      '  <div class="field-row"><button class="btn" id="mem-export" type="button">' + ph("download-simple") + ' 전체 내보내기(MD)</button>',
      '    <span style="flex:1"></span>',
      '    <button class="btn danger" id="mem-clear" type="button">' + ph("trash") + ' 전체 삭제</button></div>',
      '</div>'
    ].join("\n");

    var mdEl = body.querySelector("#mem-md");
    var countEl = body.querySelector("#mem-md-count");
    function syncCount() {
      var n = mdEl.value.length;
      countEl.textContent = n.toLocaleString("ko-KR") + "자 · " + (n > 1500 ? "1,500자를 넘어 뒤쪽은 프롬프트에 안 들어가요" : "프롬프트에 전부 들어가요");
      countEl.className = "meta-line" + (n > 1500 ? " warn-text" : "");
    }

    H.api("/api/memory").then(function (res) {
      mdEl.value = res.content || "";
      syncCount();
    }).catch(function (err) { H.toast(err.message); });
    mdEl.addEventListener("input", syncCount);

    body.querySelector("#mem-md-save").addEventListener("click", function () {
      H.api("/api/memory", { method: "PUT", body: { content: mdEl.value } }).then(function () {
        syncCount();
        H.toast("장기 기억을 저장했어요. 다음 대화부터 바로 적용됩니다.");
      }).catch(function (err) { H.toast(err.message); });
    });

    function loadItems() {
      var q = (body.querySelector("#mem-search").value || "").trim();
      var path = "/api/memory/items" + (q ? "?query=" + encodeURIComponent(q) : "");
      H.api(path).then(function (res) {
        itemsCache = res.items || [];
        paintItems(body, itemsCache, q, loadItems);
      }).catch(function (err) { H.toast(err.message); });
    }
    loadItems();

    body.querySelector("#mem-search-btn").addEventListener("click", loadItems);
    body.querySelector("#mem-search").addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); loadItems(); }
    });

    body.querySelector("#mem-add").addEventListener("click", function () {
      var textEl = body.querySelector("#mem-text");
      var text = (textEl.value || "").trim();
      if (!text) { textEl.focus(); return; }
      H.api("/api/memory/items", {
        method: "POST",
        body: { kind: body.querySelector("#mem-kind").value, text: text, pinned: body.querySelector("#mem-pin").checked }
      }).then(function (res) {
        textEl.value = "";
        body.querySelector("#mem-pin").checked = false;
        H.toast(res && res.deduped ? "이미 비슷한 기억이 있어요(최신으로 갱신했어요)" : "기억에 추가했어요");
        loadItems();
      }).catch(function (err) { H.toast(err.message); });
    });

    body.querySelector("#mem-export").addEventListener("click", function () {
      H.apiFetch("/api/memory/export").then(function (res) {
        if (!res.ok) throw new Error("내보내지 못했어요");
        return res.blob();
      }).then(function (blob) {
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url; a.download = "MEMORY.md";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
        H.toast("MEMORY.md 로 내보냈어요");
      }).catch(function (err) { H.toast(err.message); });
    });

    body.querySelector("#mem-clear").addEventListener("click", async function () {
      if (!(await window.BroccoliModal.confirm("모든 기억 항목과 MEMORY.md 내용을 지울까요? 되돌릴 수 없어요.", { title: "기억 전체 삭제", confirmText: "모두 삭제" }))) return;
      H.api("/api/memory/clear", { method: "POST", body: {} }).then(function () {
        mdEl.value = "# 장기 기억\n";
        syncCount();
        H.toast("기억을 모두 지웠어요");
        loadItems();
      }).catch(function (err) { H.toast(err.message); });
    });
  }

  function paintItems(body, items, query, reload) {
    var H = window.Broccoli;
    var ph = window.phIcon;
    var box = body.querySelector("#mem-items");
    if (!items.length) {
      box.innerHTML = '<p class="empty-row">' + (query ? "검색 결과가 없어요." : "아직 저장된 기억 항목이 없어요. 위 입력칸에 직접 추가하거나 대화를 나누면 콜리가 오래 기억할 만한 것을 여기에 쌓아요.") + '</p>';
      return;
    }
    box.innerHTML = items.map(function (it) {
      return '<div class="mem-item' + (it.pinned ? " pinned" : "") + '" data-id="' + H.esc(it.id) + '">' +
        '<span class="kind-badge">' + H.esc(kindLabel(it.kind)) + '</span>' +
        '<span class="mem-text">' + H.esc(it.text) + '</span>' +
        '<button class="icon-btn" type="button" data-act="pin" title="' + (it.pinned ? "고정 해제" : "고정") + '" aria-label="고정 전환">' + ph("star") + '</button>' +
        '<button class="icon-btn" type="button" data-act="edit" title="수정" aria-label="수정">' + ph("pencil-simple") + '</button>' +
        '<button class="icon-btn" type="button" data-act="del" title="삭제" aria-label="삭제">' + ph("trash") + '</button>' +
        '</div>';
    }).join("");

    box.querySelectorAll(".mem-item").forEach(function (row) {
      var id = row.getAttribute("data-id");
      var item = items.filter(function (x) { return x.id === id; })[0] || {};
      row.querySelector('[data-act="pin"]').addEventListener("click", function () {
        H.api("/api/memory/items/" + encodeURIComponent(id), { method: "PATCH", body: { pinned: !item.pinned } })
          .then(reload).catch(function (err) { H.toast(err.message); });
      });
      row.querySelector('[data-act="edit"]').addEventListener("click", async function () {
        var next = await window.BroccoliModal.prompt("기억 내용을 고쳐 주세요 (200자 안)", item.text || "", { title: "기억 수정", label: "내용", maxLength: 200 });
        if (next === null || !next.trim() || next.trim() === item.text) return;
        H.api("/api/memory/items/" + encodeURIComponent(id), { method: "PATCH", body: { text: next.trim() } })
          .then(function () { H.toast("기억을 고쳤어요"); reload(); })
          .catch(function (err) { H.toast(err.message); });
      });
      row.querySelector('[data-act="del"]').addEventListener("click", async function () {
        if (!(await window.BroccoliModal.confirm("이 기억을 지울까요?", { title: "기억 삭제", confirmText: "삭제" }))) return;
        H.api("/api/memory/items/" + encodeURIComponent(id), { method: "DELETE" })
          .then(function () {
            H.toast("기억을 지웠어요");
            /* v0.6.0 파트 B: 삭제 성공 시 항목을 250ms 접은 뒤 목록 갱신(모션 축소 시 즉시 제거) */
            var collapse = window.BroccoliMotion && window.BroccoliMotion.collapse;
            if (collapse) collapse(row).then(function () { reload(); });
            else reload();
          })
          .catch(function (err) { H.toast(err.message); });
      });
    });
  }

  /* ── 말투·성격 (SOUL.md) ───────────────────────────────── */
  function renderSoul(root) {
    var H = window.Broccoli;
    var body = root.querySelector("#mem-body");
    body.innerHTML = '<div id="soul-panel"><div class="panel"><p class="meta-line">불러오는 중…</p></div></div>';
    H.api("/api/soul").then(function (st) { paintSoul(root, st); })
      .catch(function (err) {
        body.innerHTML = '<div class="panel"><p class="err-text">성격 문서를 불러오지 못했어요: ' + H.esc(err.message) + '</p></div>';
      });
  }

  function paintSoul(root, st) {
    var H = window.Broccoli;
    var ph = window.phIcon;
    var panel = root.querySelector("#soul-panel");
    panel.innerHTML = [
      '<div class="group-label">말투·성격 프리셋</div>',
      '<div class="panel">',
      '  <div class="preset-row">' + (st.presets || []).map(function (p) {
        return '<button class="preset-btn' + (p.id === st.preset ? " active" : "") + '" type="button" data-preset="' + H.esc(p.id) + '">' +
          '<span class="pre-name">' + H.esc(p.label) + '</span><span class="pre-desc">' + H.esc(p.description) + '</span></button>';
      }).join("") + '</div>',
      '  <p class="field-hint">프리셋을 고르면 SOUL.md 가 그 내용으로 덮어써져요(고친 내용이 있으면 먼저 물어봐요). 고른 뒤에는 자유롭게 고쳐도 돼요.</p>',
      '</div>',
      '<div class="group-label">SOUL.md 편집</div>',
      '<div class="panel">',
      '  <div class="split">',
      '    <div class="field"><label for="soul-editor">성격 글 내용</label><textarea class="input code" id="soul-editor" rows="16" spellcheck="false"></textarea></div>',
      '    <div class="field"><span class="field-label">미리보기</span><div class="preview" id="soul-preview"></div></div>',
      '  </div>',
      '  <div class="field-row"><span class="meta-line" id="soul-count"></span><span style="flex:1"></span>',
      '    <button class="btn" id="soul-reset" type="button">' + ph("arrow-counter-clockwise") + ' 기본값으로 되돌리기</button>',
      '    <button class="btn primary" id="soul-save" type="button">' + ph("floppy-disk") + ' 저장</button></div>',
      '  <p class="field-hint" style="margin-top:8px">저장 전에 알아 두세요: 여기 쓴 내용은 <strong>모든 대화</strong>에 들어갑니다. 안전 규칙(승인·도구 규칙)은 이 문서로 바꿀 수 없어요.</p>',
      '</div>'
    ].join("\n");

    var editor = panel.querySelector("#soul-editor");
    var preview = panel.querySelector("#soul-preview");
    var count = panel.querySelector("#soul-count");
    var warnAt = Number(st.warn_chars) || 2000;
    editor.value = st.content || "";
    function sync() {
      preview.innerHTML = H.md(editor.value);
      var n = editor.value.length;
      count.textContent = n.toLocaleString("ko-KR") + "자 · " + (n > warnAt ? "2,000자를 넘으면 요금이 더 들 수 있어요" : "권장 2,000자 이내");
      count.className = "meta-line" + (n > warnAt ? " warn-text" : "");
    }
    sync();
    editor.addEventListener("input", sync);

    panel.querySelector("#soul-save").addEventListener("click", function () {
      H.api("/api/soul", { method: "PUT", body: { content: editor.value } }).then(function (res) {
        H.toast("성격을 저장했어요. 다음 대화부터 바로 적용됩니다.");
        if (res && res.warn) H.toast("성격이 2,000자를 넘어요. 요금이 더 들 수 있어요");
      }).catch(function (err) { H.toast(err.message); });
    });

    panel.querySelector("#soul-reset").addEventListener("click", async function () {
      if (!(await window.BroccoliModal.confirm("지금 고른 프리셋의 원래 내용으로 되돌릴까요?", { title: "성격 되돌리기", confirmText: "되돌리기" }))) return;
      H.api("/api/soul/reset", { method: "POST", body: {} }).then(function (res) {
        if (!res || res.ok === false) { H.toast("되돌리지 못했어요"); return; }
        st.content = res.content; st.modified = false;
        paintSoul(root, st);
        H.toast("기본값으로 되돌렸어요");
      }).catch(function (err) { H.toast(err.message); });
    });

    panel.querySelectorAll("[data-preset]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var preset = btn.getAttribute("data-preset");
        async function apply(overwrite) {
          var res = await H.api("/api/soul/preset", { method: "POST", body: { preset: preset, overwrite: overwrite } });
          if (res && res.needs_confirm) {
              if (!(await window.BroccoliModal.confirm("지금 쓰는 성격 내용을 프리셋으로 덮어쓸까요?", { title: "성격 덮어쓰기", confirmText: "덮어쓰기" }))) return null;
              return apply(true);
          }
            if (!res || res.ok === false) return null;
            st.content = res.content; st.preset = res.preset; st.modified = false;
            paintSoul(root, st);
            H.toast("성격 프리셋을 적용했어요");
            return res;
        }
        apply(false).catch(function (err) { H.toast(err.message); });
      });
    });
  }
})();
