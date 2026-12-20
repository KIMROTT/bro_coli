/* 내 자료(지식 베이스) 화면 — 폴더 등록·색인 상태·검색 미리보기·뜻 찾기 설정 (§18, M2). */
window.BroccoliViews = window.BroccoliViews || {};

(function () {
  "use strict";

  var pollTimer = null;
  var STATUS_LABEL = { idle: "대기 중", indexing: "색인 중…", ready: "준비됨", error: "오류" };

  window.BroccoliViews.kb = function renderKbView(root) {
    var ph = window.phIcon || function () { return ""; };
    root.innerHTML = [
      '<div class="page wide">',
      '  <div class="page-head kb-head">',
      '    <h2 class="page-title">내 자료</h2>',
      '    <button class="btn primary kb-add-top" id="kb-add-top" type="button" data-kb-add-top>' + ph("plus") + ' 자료 폴더 추가</button>',
      '  </div>',
      '  <p class="page-desc">내 PC의 PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX 폴더를 등록해 두면 질문할 때 관련 문단을 출처와 함께 찾아 답변 재료로 씁니다. 원본 파일은 제자리에 두고, 색인만 이 PC의 데이터 폴더에 저장해요.</p>',
      '  <p class="field-hint">ℹ️ 여기서 등록한 폴더는 파일 도구의 <b>허용 폴더</b> 설정과 별개로, 사용자가 직접 고른 폴더를 읽어 색인하는 의도된 기능이에요(브로콜리 데이터 폴더는 등록할 수 없어요). 자동으로 읽히길 원치 않는 폴더는 등록하지 마세요.</p>',
      '  <div class="group-label">자료 폴더 추가</div>',
      '  <div class="panel kb-add-panel">',
      '    <div class="field-row kb-add-row">',
      '      <input class="input" id="kb-path" type="text" placeholder="폴더 경로 — [폴더 찾기]로 고르거나 직접 입력" />',
      '      <button class="btn" id="kb-browse" type="button">' + ph("folder") + ' 폴더 찾기</button>',
      '    </div>',
      '    <div class="field-row kb-add-row" style="margin-top:8px">',
      '      <input class="input" id="kb-alias" type="text" maxlength="60" placeholder="이름(선택)" />',
      '      <button class="btn primary kb-add-btn" id="kb-add" type="button">' + ph("plus") + ' 자료 폴더 추가</button>',
      '    </div>',
      '    <p class="field-hint">PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX 만 색인합니다. 빈 파일, 50MB 초과 파일(한글 문서는 30MB 초과), 숨김 폴더(.git·node_modules 등)와 글자층이 없는 스캔 PDF(OCR 불가 시)·손상된 오피스 문서는 건너뛰거나 오류로 남기고 사유를 아래에 표시해요. 폴더를 추가하면 바로 백그라운드에서 색인을 시작합니다.</p>',
      '  </div>',
      '  <div class="group-label">등록한 폴더</div>',
      '  <div id="kb-sources"><p class="empty-row">불러오는 중…</p></div>',
      '  <div class="group-label">내 자료에서 검색해 보기</div>',
      '  <div class="panel">',
      '    <div class="field-row">',
      '      <input class="input" id="kb-q" type="search" maxlength="200" placeholder="검색어 (예: 마케팅 예산)" style="flex:1" />',
      '      <button class="btn primary" id="kb-search" type="button">' + ph("search") + ' 검색</button>',
      '    </div>',
      '    <div id="kb-results"></div>',
      '  </div>',
      '  <p class="field-hint" style="margin-top:10px">뜻으로 찾기 같은 고급 옵션은 설정 › 개발자 모드의 ‘내 자료 뜻으로 찾기’에서 바꿀 수 있어요.</p>',
      '</div>'
    ].join("\n");

    var H = window.Broccoli;
    var sourcesEl = root.querySelector("#kb-sources");
    var resultsEl = root.querySelector("#kb-results");
    var pathEl = root.querySelector("#kb-path");

    function statusBadge(source) {
      var cls = source.status === "ready" ? "ok-text" : (source.status === "error" ? "err-text" : "warn-text");
      return '<span class="kind-badge ' + cls + '">' + (STATUS_LABEL[source.status] || source.status) + '</span>';
    }

    function paintSources(res) {
      var sources = res.sources || [];
      if (!sources.length) {
        sourcesEl.innerHTML = '<div class="panel kb-empty"><p class="empty-row">아직 등록한 폴더가 없어요. [폴더 찾기]로 폴더를 고르거나 아래 버튼으로 자료 폴더를 추가해 보세요.</p>' +
          '<button class="btn primary kb-empty-add" type="button" data-kb-add-top>' + ph("plus") + ' 자료 폴더 추가</button></div>';
        return;
      }
      sourcesEl.innerHTML = sources.map(function (s) {
        var stats = "문서 " + s.doc_count + " · 문단 " + s.chunk_count + " · 건너뜀 " + s.skipped_count + " · 오류 " + s.error_count;
        var when = s.last_indexed_at ? " · 마지막 색인 " + H.esc(H.fmtDateTime(s.last_indexed_at)) : "";
        var issues = "";
        if (s.issues && s.issues.length) {
          issues = '<details style="margin-top:6px"><summary class="meta-line">건너뜀·오류 파일 ' + s.issues.length + '개 보기</summary><div class="mem-list">' +
            s.issues.map(function (it) {
              return '<div class="mem-item"><span class="kind-badge">' + (it.status === "error" ? "오류" : "건너뜀") + '</span> ' +
                '<span class="mem-text">' + H.esc(it.rel_path) + '</span> <span class="meta-line">' + H.esc(it.error || "") + '</span></div>';
            }).join("") + '</div></details>';
        }
        var err = s.error ? '<p class="err-text small">' + H.esc(s.error) + '</p>' : "";
        return '<div class="panel kb-source" data-id="' + H.esc(s.id) + '">' +
          '<div class="kb-source-head">' +
          '  <div class="kb-source-title-row">' + statusBadge(s) + '<strong class="kb-source-name">' + H.esc(s.alias) + '</strong></div>' +
          '  <div class="kb-source-actions">' +
          '    <button class="btn" type="button" data-act="reindex">' + window.phIcon("arrows-clockwise") + ' 다시 색인</button>' +
          '    <button class="btn danger" type="button" data-act="delete">' + window.phIcon("trash") + ' 제거</button>' +
          '  </div>' +
          '</div>' +
          '<div class="kb-source-path meta-line" title="' + H.esc(s.path) + '">' + H.esc(s.path) + '</div>' +
          '<div class="kb-source-stats meta-line">' + stats + when + '</div>' + err + issues + '</div>';
      }).join("");
    }

    function loadSources() {
      if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
      if (!document.body.contains(sourcesEl)) return;
      H.api("/api/kb/sources").then(function (res) {
        if (!document.body.contains(sourcesEl)) return;
        paintSources(res);
        var indexing = (res.sources || []).some(function (s) { return s.status === "indexing"; });
        if (indexing) pollTimer = setTimeout(loadSources, 1200);
      }).catch(function (err) {
        sourcesEl.innerHTML = '<div class="panel"><p class="err-text">' + H.esc(err.message) + '</p></div>';
      });
    }

    sourcesEl.addEventListener("click", function (e) {
      var addTop = e.target.closest ? e.target.closest("[data-kb-add-top]") : null;
      if (addTop) { chooseAndAdd(); return; }
      var btn = e.target.closest ? e.target.closest("button[data-act]") : null;
      if (!btn) return;
      var panel = btn.closest(".kb-source");
      var id = panel ? panel.getAttribute("data-id") : "";
      if (!id) return;
      var act = btn.getAttribute("data-act");
      if (act === "reindex") {
        H.api("/api/kb/sources/" + encodeURIComponent(id) + "/reindex", { method: "POST" }).then(function () {
          H.toast("다시 색인을 시작했어요.");
          loadSources();
        }).catch(function (err) { H.toast(err.message); });
      } else if (act === "delete") {
        H.api("/api/kb/sources/" + encodeURIComponent(id), { method: "DELETE" }).then(function () {
          H.toast("폴더를 제거했어요. 색인한 내용도 함께 지워졌습니다(원본 파일은 그대로).");
          /* v0.6.0 파트 B: 소스 패널을 250ms 접은 뒤 목록 갱신(모션 축소 시 즉시 제거) */
          var collapse = window.BroccoliMotion && window.BroccoliMotion.collapse;
          if (collapse && panel) collapse(panel).then(function () { loadSources(); });
          else loadSources();
        }).catch(function (err) { H.toast(err.message); });
      }
    });

    /* v0.5.4: 윈도우 폴더 선택 창으로 경로를 고른다(직접 입력도 그대로 가능). */
    root.querySelector("#kb-browse").addEventListener("click", function () {
      var start = (pathEl.value || "").trim();
      if (typeof H.chooseFolder !== "function") { H.toast("앱 창에서만 폴더 선택 창을 열 수 있어요 — 경로를 직접 입력해 주세요."); return; }
      H.chooseFolder(start).then(function (res) {
        if (res && res.ok && res.path) { pathEl.value = res.path; pathEl.focus(); return; }
        if (res && res.unavailable) H.toast("앱 창에서만 폴더 선택 창을 열 수 있어요 — 경로를 직접 입력해 주세요.");
      });
    });

    function addFolder(path, alias) {
      path = (path || "").trim();
      alias = (alias || "").trim();
      if (!path) { H.toast("폴더 경로를 입력해 주세요."); return; }
      H.api("/api/kb/sources", { method: "POST", body: alias ? { path: path, alias: alias } : { path: path } }).then(function () {
        pathEl.value = "";
        root.querySelector("#kb-alias").value = "";
        H.toast("폴더를 추가했어요. 색인을 시작합니다.");
        loadSources();
      }).catch(function (err) { H.toast(err.message); });
    }

    /* v0.7.0 C2: 상단·빈 상태의 [자료 폴더 추가] — 폴더를 고르면 바로 등록한다 */
    function chooseAndAdd() {
      var aliasEl = root.querySelector("#kb-alias");
      var start = (pathEl.value || "").trim();
      if (typeof H.chooseFolder !== "function") {
        H.toast("앱 창에서만 폴더 선택 창을 열 수 있어요 — 경로를 직접 입력해 주세요.");
        pathEl.focus();
        return;
      }
      H.chooseFolder(start).then(function (res) {
        if (res && res.ok && res.path) {
          pathEl.value = res.path;
          addFolder(res.path, aliasEl ? aliasEl.value : "");
          return;
        }
        if (res && res.unavailable) {
          H.toast("앱 창에서만 폴더 선택 창을 열 수 있어요 — 경로를 직접 입력해 주세요.");
          pathEl.focus();
        }
      });
    }

    root.querySelector("#kb-add").addEventListener("click", function () {
      addFolder(pathEl.value, root.querySelector("#kb-alias").value);
    });
    root.querySelectorAll("[data-kb-add-top]").forEach(function (btn) {
      if (btn.closest && btn.closest("#kb-sources")) return;  /* 빈 상태 버튼은 아래 위임 핸들러가 처리 */
      btn.addEventListener("click", chooseAndAdd);
    });

    function paintResults(res) {
      var hits = res.hits || [];
      if (!hits.length) {
        resultsEl.innerHTML = '<p class="empty-row">관련 문단을 찾지 못했어요. 다른 낱말로 다시 검색하거나, 위 [폴더 찾기]로 자료 폴더를 먼저 등록해 보세요.</p>';
        return;
      }
      resultsEl.innerHTML = '<p class="meta-line" style="margin:8px 0 6px">' + hits.length + '개 문단 · ' +
        (res.mode === "hybrid" ? "단어 + 뜻으로 찾기" : "단어로 찾기") + ' · 후보 ' + res.total_candidates + '개</p>' +
        hits.map(function (h) {
          var head = h.heading ? ' · ' + H.esc(h.heading) : "";
          return '<div class="panel" style="margin-bottom:8px">' +
            '<div class="field-row" style="flex-wrap:wrap"><strong class="kb-hit-title">' + H.esc(h.rel_path) + '</strong>' +
            '<span class="kind-badge">문단 ' + h.chunk_no + '</span>' +
            '<span class="meta-line" style="flex:1">' + head + ' · 점수 ' + Number(h.score).toFixed(4) + '</span></div>' +
            '<p style="margin:6px 0 0; white-space:pre-wrap">' + H.esc(h.text) + '</p></div>';
        }).join("");
    }

    function runSearch() {
      var q = (root.querySelector("#kb-q").value || "").trim();
      if (!q) { H.toast("검색어를 입력해 주세요."); return; }
      resultsEl.innerHTML = '<p class="empty-row">찾는 중…</p>';
      H.api("/api/kb/search?q=" + encodeURIComponent(q) + "&top_k=4").then(paintResults).catch(function (err) {
        resultsEl.innerHTML = '<p class="err-text">' + H.esc(err.message) + '</p>';
      });
    }

    root.querySelector("#kb-search").addEventListener("click", runSearch);
    root.querySelector("#kb-q").addEventListener("keydown", function (e) { if (e.key === "Enter") runSearch(); });

    loadSources();
  };
})();
