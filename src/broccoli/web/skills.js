/* 스킬 화면 — 목록(정렬·검색·켜짐/꺼짐) + 편집기(글 편집/미리보기·저장·삭제→.trash) (§6.5). */
window.BroccoliViews = window.BroccoliViews || {};

(function () {
  "use strict";

  var state = { items: [], sort: "recent", query: "", selected: null, draft: null, dirty: false, isNew: false };

  function H() { return window.Broccoli; }
  function ph(name) { return window.phIcon ? window.phIcon(name) : ""; }

  window.BroccoliViews.skills = function renderSkills(root, param) {
    state.selected = param || null;
    state.isNew = false;
    state.draft = null;
    state.dirty = false;
    root.innerHTML = [
      '<div class="page xwide">',
      '  <div class="page-head">',
            '    <h2 class="page-title">스킬</h2>',
      '    <span class="pill" id="skills-count">0</span>',
      '  </div>',
      '  <p class="page-desc">대화하면서 배운 작업 방법이 글로 정리되어 스킬 폴더(data/skills)에 쌓이는 곳이에요. 필요할 때만 콜리가 읽어 쓰므로 대화가 길어져도 AI 사용량을 아낍니다.</p>',
      '  <div class="skills-layout">',
      '    <div>',
      '      <div class="skill-toolbar">',
      '        <button class="btn primary" id="skill-new" type="button">' + ph("plus") + ' 새 스킬</button>',
      '        <select class="input" id="skill-sort" aria-label="정렬 기준">',
      '          <option value="recent">최근 사용</option><option value="name">이름</option><option value="use">사용 횟수</option>',
      '        </select>',
      '      </div>',
      '      <div class="field-row" style="margin-bottom:10px">',
      '        <input class="input" id="skill-search" type="search" placeholder="스킬 검색 (이름·설명)" aria-label="스킬 검색" />',
      '      </div>',
      '      <div class="skill-dup-note" id="skill-dup-note" hidden></div>',
      '      <div class="skill-list" id="skill-list"><p class="empty-row">불러오는 중…</p></div>',
      '    </div>',
      '    <div id="skill-editor"></div>',
      '  </div>',
      '</div>'
    ].join("\n");

    root.querySelector("#skill-new").addEventListener("click", async function () {
      if (state.dirty && !(await window.BroccoliModal.confirm("저장하지 않은 변경이 있어요. 버리고 새 스킬을 만들까요?", { title: "새 스킬", confirmText: "버리고 만들기" }))) return;
      state.isNew = true; state.selected = null; state.dirty = false;
      state.draft = { slug: "", name: "", description: "", triggers: [], body: "## 언제 쓰나\n\n## 절차\n1. ", enabled: true, source: "user", version: 1, use_count: 0 };
      history.replaceState(null, "", location.pathname + location.search + "#/skills");
      paintList(root);
      paintEditor(root);
      var nameInput = root.querySelector("#sk-name");
      if (nameInput) nameInput.focus();
    });
    root.querySelector("#skill-sort").addEventListener("change", function (e) {
      state.sort = e.target.value;
      loadList(root);
    });
    root.querySelector("#skill-search").addEventListener("input", function (e) {
      state.query = e.target.value.trim().toLowerCase();
      paintList(root);
    });
    loadList(root);
  };

  function loadList(root) {
    H().api("/api/skills?sort=" + encodeURIComponent(state.sort)).then(function (res) {
      state.items = (res && res.skills) || [];
      paintList(root);
      var count = root.querySelector("#skills-count");
      if (count) count.textContent = state.items.length + "개";
      if (state.selected && !state.isNew) {
        openSkill(root, state.selected, true);
      } else if (!state.draft) {
        paintEditor(root);
      }
    }).catch(function (err) {
      var list = root.querySelector("#skill-list");
      if (list) list.innerHTML = '<p class="empty-row err-text">불러오지 못했어요: ' + H().esc(err.message) + '</p>';
    });
  }

  function skillNameKey(name) {
    return String(name || "").toLowerCase().replace(/\s+/g, "").replace(/[^0-9a-z가-힣]/g, "");
  }

  /* v0.6.2(F5): 비슷한 이름·중복 스킬을 찾아 정리 안내를 띄운다. */
  function similarSkillSummary(items) {
    var keys = [];
    var seen = {};
    (items || []).forEach(function (it) {
      var k = skillNameKey(it.name || it.slug);
      if (!k || seen[k]) return;
      seen[k] = true;
      keys.push(k);
    });
    var pairs = 0;
    for (var i = 0; i < keys.length; i += 1) {
      for (var j = i + 1; j < keys.length; j += 1) {
        var a = keys[i], b = keys[j];
        if (a === b || (a.length >= 2 && b.length >= 2 && (a.indexOf(b) >= 0 || b.indexOf(a) >= 0))) pairs += 1;
      }
    }
    var dupNames = Object.keys((items || []).reduce(function (acc, it) {
      var k = skillNameKey(it.name || it.slug);
      if (k) { acc[k] = (acc[k] || 0) + 1; }
      return acc;
    }, {})).filter(function (k) { return (items || []).filter(function (it) { return skillNameKey(it.name || it.slug) === k; }).length > 1; });
    /* 같은 이름이 여러 개면 한 쌍으로 센다 */
    dupNames.forEach(function (k) {
      var list = (items || []).filter(function (it) { return skillNameKey(it.name || it.slug) === k; });
      pairs += list.length - 1;
    });
    return pairs;
  }

  function paintDupNote(root, items) {
    var note = root.querySelector("#skill-dup-note");
    if (!note) return;
    var pairs = similarSkillSummary(items);
    if (!pairs) { note.hidden = true; note.innerHTML = ""; return; }
    note.hidden = false;
    note.innerHTML = H().esc("비슷한 이름의 스킬이 " + pairs + "쌍 있어요. 같은 일을 하는 스킬은 하나만 남기고 나머지는 꺼 두거나 [삭제]해서 정리해 보세요.");
  }

  function paintList(root) {
    var list = root.querySelector("#skill-list");
    if (!list) return;
    paintDupNote(root, state.items);
    var items = state.items.filter(function (it) {
      if (!state.query) return true;
      return ((it.name || "") + " " + (it.description || "") + " " + (it.slug || "")).toLowerCase().indexOf(state.query) >= 0;
    });
    if (!items.length) {
      list.innerHTML = '<p class="empty-row">' + (state.query ? "검색 결과가 없어요." : "아직 스킬이 없어요. 대화에서 여러 단계(도구 3회 이상)의 작업이 끝까지 성공하면 콜리가 스킬로 정리해요. [새 스킬]로 직접 만들 수도 있어요.") + '</p>';
      return;
    }
    function rowHtml(it) {
      var active = (!state.isNew && it.slug === state.selected) ? " active" : "";
      var off = it.enabled ? "" : " off";
      var kindBadge = it.external ? '<span class="badge user">외부 · 읽기 전용</span>'
        : (it.source === "builtin" ? '<span class="badge builtin">기본</span>'
          : '<span class="badge ' + (it.source === "auto" ? "auto" : "user") + '">' + (it.source === "auto" ? "자동" : "직접") + '</span>');
      return '<button class="skill-item' + active + off + '" type="button" data-slug="' + H().esc(it.slug) + '">' +
        '<span class="skill-name">' + H().esc(it.name) + '</span>' +
        '<span class="skill-desc">' + H().esc(it.description) + '</span>' +
        '<span class="skill-meta">' +
        '<span class="badge ' + (it.enabled ? "on" : "") + '">' + (it.enabled ? "켜짐" : "꺼짐") + '</span>' +
        kindBadge +
        (it.status === "stale" ? '<span class="badge stale">오래 안 씀</span>' : '') +
        '<span>v' + (it.version || 1) + '</span><span>사용 ' + (it.use_count || 0) + '회</span>' +
        '</span></button>';
    }
    var mine = items.filter(function (it) { return it.source !== "builtin"; });
    var builtins = items.filter(function (it) { return it.source === "builtin"; });
    var html = mine.map(rowHtml).join("");
    if (builtins.length) {
      html += '<details class="skill-builtin-section"><summary>기본 스킬 ' + builtins.length + '개 · 브로콜리 기본 번들 (편집·되돌리기 가능)</summary>' +
        builtins.map(rowHtml).join("") + '</details>';
    }
    list.innerHTML = html;
    list.querySelectorAll(".skill-item").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var slug = btn.getAttribute("data-slug");
        if (!state.isNew && slug === state.selected && !state.dirty) return;
        if (state.dirty && !(await window.BroccoliModal.confirm("저장하지 않은 변경이 있어요. 버리고 다른 스킬을 열까요?", { title: "다른 스킬 열기", confirmText: "버리고 열기" }))) return;
        openSkill(root, slug, false);
      });
    });
  }

  function openSkill(root, slug, initial) {
    H().api("/api/skills/" + encodeURIComponent(slug)).then(function (item) {
      if (!item || item.error) throw new Error((item && item.error.message) || "스킬을 찾을 수 없어요");
      state.selected = slug; state.isNew = false; state.dirty = false;
      state.draft = item;
      history.replaceState(null, "", location.pathname + location.search + "#/skills/" + encodeURIComponent(slug));
      paintList(root);
      paintEditor(root);
    }).catch(function (err) {
      H().toast(err.message);
      state.selected = null; state.draft = null;
      paintList(root);
      paintEditor(root);
    });
  }

  function paintEditor(root) {
    var box = root.querySelector("#skill-editor");
    if (!box) return;
    var d = state.draft;
    if (!d) {
      box.innerHTML = '<div class="panel"><div class="skill-empty">' + ph("sparkle") +
        '<p>왼쪽에서 스킬을 고르거나 <strong>[+ 새 스킬]</strong>을 눌러 직접 만들어 보세요.</p>' +
        '<p class="meta-line">스킬 파일은 데이터 폴더의 <span class="mono">skills/</span> 폴더에 글 파일(.md)로 저장돼요.</p></div></div>';
      return;
    }
    var triggersText = (d.triggers || []).join(", ");
    var ro = !!d.read_only;  // M3-4 D6: 외부 스킬 폴더 — 보기만 가능(수정·삭제·켜기 버튼 없음)
    box.innerHTML = [
      '<div class="panel">',
      '  <div class="editor-bar">',
      '    <strong id="sk-title"></strong>',
      '    <span class="dirty-dot" id="sk-dirty" hidden>저장 안 됨</span>',
      '    <span class="spacer"></span>',
      (state.isNew || ro ? "" : '<button class="btn small" id="sk-versions-btn" type="button">' + ph("clock") + ' 버전 기록</button>'),
      (state.isNew || ro ? "" : '<button class="btn small" id="sk-toggle" type="button"></button>'),
      ((!state.isNew && !ro && d.source === "builtin") ? '<button class="btn small" id="sk-reset" type="button">' + ph("arrow-counter-clockwise") + ' 기본값으로</button>' : ""),
      (state.isNew || ro || d.source === "builtin" ? "" : '<button class="btn small danger" id="sk-delete" type="button">' + ph("trash") + ' 삭제</button>'),
      (ro ? "" : '<button class="btn small primary" id="sk-save" type="button">' + ph("floppy-disk") + ' 저장</button>'),
      '  </div>',
      '  <div class="field"><label for="sk-name">이름</label><input class="input" id="sk-name" type="text" maxlength="60" /></div>',
      '  <div class="field"><label for="sk-desc">설명 (한 줄): 콜리가 스킬을 고를 때 이 한 줄을 봐요</label><input class="input" id="sk-desc" type="text" maxlength="200" /></div>',
      '  <div class="field"><label for="sk-triggers">트리거 (쉼표로 구분 — 스킬을 찾을 때 쓰는 단어)</label><input class="input" id="sk-triggers" type="text" /></div>',
      '  <div class="split">',
      '    <div class="field"><label for="sk-body">본문 (## 언제 쓰나 / ## 절차 / ## 주의)</label><textarea class="input code" id="sk-body" rows="16" spellcheck="false"></textarea></div>',
      '    <div class="field"><span class="field-label">미리보기</span><div class="preview" id="sk-preview"></div></div>',
      '  </div>',
      '  <p class="meta-line" id="sk-meta"></p>',
      '  <div id="sk-versions" hidden style="margin-top:10px"></div>',
      '</div>'
    ].join("\n");

    var nameEl = box.querySelector("#sk-name");
    var descEl = box.querySelector("#sk-desc");
    var trigEl = box.querySelector("#sk-triggers");
    var bodyEl = box.querySelector("#sk-body");
    var preview = box.querySelector("#sk-preview");
    var title = box.querySelector("#sk-title");
    var dirtyEl = box.querySelector("#sk-dirty");
    var meta = box.querySelector("#sk-meta");
    var toggleBtn = box.querySelector("#sk-toggle");

    nameEl.value = d.name || "";
    descEl.value = d.description || "";
    trigEl.value = triggersText;
    bodyEl.value = d.body || "";
    if (ro) {
      [nameEl, descEl, trigEl, bodyEl].forEach(function (el) { el.readOnly = true; });
    }

    function readTriggers() {
      return trigEl.value.split(",").map(function (s) { return s.trim(); }).filter(function (s) { return s.length > 0; });
    }
    function syncPreview() { preview.innerHTML = H().md(bodyEl.value); }
    function syncMeta() {
      title.textContent = nameEl.value.trim() || (state.isNew ? "새 스킬" : (d.slug || "스킬"));
      meta.textContent = state.isNew ? "아직 저장되지 않은 새 스킬이에요." :
        ro ? ("외부 스킬 폴더 · 읽기 전용 · 식별 이름: " + d.slug + " · 경로: " + (d.path || "") + " · " + (d.source === "auto" ? "자동 생성" : "직접 만듦"))
        : ("식별 이름: " + d.slug + " · v" + (d.version || 1) + " · 사용 " + (d.use_count || 0) + "회 · 만든 날 " + (d.created || "없음") + " · 최근 고침 " + (d.updated || "없음") + " · " + (d.source === "builtin" ? "기본 스킬 (브로콜리 기본 번들 · 편집 가능)" : (d.source === "auto" ? "대화에서 자동 생성" : "직접 만듦")));
      if (toggleBtn) {
        toggleBtn.textContent = d.enabled ? "켜짐 (끄기)" : "꺼짐 (켜기)";
      }
      dirtyEl.hidden = !state.dirty;
    }
    function collect() {
      state.draft = Object.assign({}, state.draft, {
        name: nameEl.value, description: descEl.value, triggers: readTriggers(), body: bodyEl.value
      });
    }
    syncPreview(); syncMeta();

    function onEditInput(el) {
      if (ro) return;
      state.dirty = true;
      if (el === bodyEl) syncPreview();
      syncMeta();
    }
    [nameEl, descEl, trigEl, bodyEl].forEach(function (el) {
      el.addEventListener("input", function () { onEditInput(el); });
    });

    var saveBtn = box.querySelector("#sk-save");
    if (saveBtn) saveBtn.addEventListener("click", function (e) {
      var btn = e.currentTarget;
      collect();
      var payload = { name: state.draft.name, description: state.draft.description, body: state.draft.body, triggers: state.draft.triggers };
      var request = state.isNew
        ? H().api("/api/skills", { method: "POST", body: payload })
        : H().api("/api/skills/" + encodeURIComponent(state.selected), { method: "PUT", body: payload });
      btn.disabled = true;
      request.then(function (res) {
        var item = (res && res.skill) || res;
        state.isNew = false; state.dirty = false;
        state.selected = item.slug; state.draft = item;
        history.replaceState(null, "", location.pathname + location.search + "#/skills/" + encodeURIComponent(item.slug));
        H().toast("스킬을 저장했어요");
        paintEditor(root);
        return loadList(root);
      }).catch(function (err) {
        btn.disabled = false;
        H().toast(err.message);
      });
    });

    if (toggleBtn) toggleBtn.addEventListener("click", function () {
      H().api("/api/skills/" + encodeURIComponent(state.selected), { method: "PATCH", body: { enabled: !state.draft.enabled } })
        .then(function (res) {
          var item = (res && res.skill) || state.draft;
          state.draft = Object.assign({}, state.draft, item);
          H().toast(item.enabled ? "스킬을 켰어요" : "스킬을 껐어요. 콜리가 스킬을 고를 때 목록에서 빠져요");
          paintEditor(root);
          return loadList(root);
        }).catch(function (err) { H().toast(err.message); });
    });

    var verBtn = box.querySelector("#sk-versions-btn");
    var verBox = box.querySelector("#sk-versions");
    function paintVersions(list, currentVersion) {
      if (!list.length) {
        verBox.innerHTML = '<p class="meta-line">아직 버전 기록이 없어요. 기록은 다음 저장부터 쌓입니다.</p>';
        return;
      }
      verBox.innerHTML = '<div class="group-label" style="margin-top:4px">버전 기록 (최신 순, 최근 10개 보관)</div>' +
        list.map(function (v) {
          var active = Number(v.version) === Number(currentVersion) ? ' <span class="kind-badge">지금</span>' : "";
          return '<div class="panel" style="margin-bottom:8px" data-ver="' + v.version + '">' +
            '<div class="field-row" style="flex-wrap:wrap"><strong>v' + v.version + '</strong>' + active +
            '<span class="meta-line" style="flex:1">' + H().esc((v.created_at || "").replace("T", " ").slice(0, 16)) + ' · ' + v.chars + '자 · ' + H().esc(v.name || "") + '</span>' +
            '<button class="btn small" type="button" data-ver-view="' + v.version + '">미리보기</button>' +
            (active ? "" : '<button class="btn small primary" type="button" data-ver-restore="' + v.version + '">이 버전으로 되돌리기</button>') +
            '</div><pre class="card-preview" hidden></pre></div>';
        }).join("");
      verBox.querySelectorAll("[data-ver-view]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var panel = btn.closest("[data-ver]");
          var v = Number(btn.getAttribute("data-ver-view"));
          var item = list.filter(function (x) { return Number(x.version) === v; })[0];
          var pre = panel.querySelector("pre.card-preview");
          if (!pre || !item) return;
          pre.textContent = item.body || "";
          pre.hidden = !pre.hidden;
        });
      });
      verBox.querySelectorAll("[data-ver-restore]").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var v = Number(btn.getAttribute("data-ver-restore"));
          if (!(await window.BroccoliModal.confirm("v" + v + " 내용으로 되돌릴까요? 지금 내용은 기록에 남고, 되돌린 내용이 새 버전으로 저장돼요.", { title: "버전 되돌리기", confirmText: "되돌리기" }))) return;
          btn.disabled = true;
          H().api("/api/skills/" + encodeURIComponent(state.selected) + "/rollback", { method: "POST", body: { version: v } })
            .then(function (res) {
              var item = (res && res.skill) || null;
              if (item) { state.draft = item; state.dirty = false; }
              H().toast(res && res.changed ? ("v" + v + " 내용으로 되돌렸어요 (새 버전 v" + (item ? item.version : "?") + ")") : "이미 그 버전과 내용이 같아요");
              paintEditor(root);
              return loadList(root);
            }).catch(function (err) { btn.disabled = false; H().toast(err.message); });
        });
      });
    }
    if (verBtn) verBtn.addEventListener("click", function () {
      if (!verBox.hidden) { verBox.hidden = true; return; }
      verBox.hidden = false;
      verBox.innerHTML = '<p class="meta-line">불러오는 중…</p>';
      H().api("/api/skills/" + encodeURIComponent(state.selected) + "/versions").then(function (res) {
        paintVersions((res && res.versions) || [], res ? res.current_version : null);
      }).catch(function (err) {
        verBox.innerHTML = '<p class="err-text">' + H().esc(err.message) + '</p>';
      });
    });

    var resetBtn = box.querySelector("#sk-reset");
    if (resetBtn) resetBtn.addEventListener("click", async function () {
      if (!(await window.BroccoliModal.confirm("기본 스킬을 처음 모습으로 되돌릴까요? 직접 고친 내용은 사라져요.", { title: "기본 스킬 초기화", confirmText: "초기화" }))) return;
      resetBtn.disabled = true;
      H().api("/api/skills/" + encodeURIComponent(state.selected) + "/reset", { method: "POST", body: {} })
        .then(function (res) {
          var item = (res && res.skill) || null;
          if (item) { state.draft = item; state.dirty = false; }
          H().toast("기본값으로 되돌렸어요");
          paintEditor(root);
          return loadList(root);
        }).catch(function (err) { resetBtn.disabled = false; H().toast(err.message); });
    });

    var delBtn = box.querySelector("#sk-delete");
    if (delBtn) delBtn.addEventListener("click", async function () {
      if (!(await window.BroccoliModal.confirm("이 스킬을 지울까요? skills/.trash 로 옮겨져요.", { title: "스킬 삭제", confirmText: "삭제" }))) return;
      H().api("/api/skills/" + encodeURIComponent(state.selected), { method: "DELETE" }).then(function () {
        H().toast("스킬을 .trash 로 옮겼어요");
        var slug = state.selected;
        state.selected = null; state.draft = null; state.isNew = false; state.dirty = false;
        history.replaceState(null, "", location.pathname + location.search + "#/skills");
        /* v0.6.0 파트 B: 목록의 스킬 행을 250ms 접은 뒤 편집기·목록 갱신(모션 축소 시 즉시 제거) */
        var row = null;
        var rows = root.querySelectorAll("#skill-list .skill-item");
        for (var i = 0; i < rows.length; i += 1) {
          if (rows[i].getAttribute("data-slug") === slug) { row = rows[i]; break; }
        }
        var after = function () { paintEditor(root); return loadList(root); };
        if (row && window.BroccoliMotion && window.BroccoliMotion.collapse) {
          window.BroccoliMotion.collapse(row).then(after);
        } else {
          after();
        }
      }).catch(function (err) { H().toast(err.message); });
    });
  }
})();
