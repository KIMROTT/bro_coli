"""M3-7 UI 가드 — 컴포저 도구(추론 슬라이더·첨부·자율 목표) · 말풍선 첨부 · 설정 섹션 · 아이콘."""


def test_composer_tools_and_attach_ui_present(client):
    index = client.get("/").text
    for needle in ['id="composer-tools"', 'id="btn-reasoning"', 'id="reasoning-pop"', 'id="reasoning-range"',
                   'id="reasoning-note"', 'id="btn-attach"', 'id="file-input"',
                   'id="btn-goal"', 'id="attach-chips"', 'id="goal-status"', 'id="goal-modal"',
                   'id="goal-enable"', 'id="goal-cancel"', 'id="goal-modal-turns"', 'id="goal-modal-minutes"',
                   'id="goal-modal-budget"', 'id="nav-update-dot"', 'ph-plus', 'ph-target', 'ph-gauge']:
        assert needle in index, needle
    # v0.8.2: 모델 선택·생각 깊이는 채팅 화면 우측 상단, 알아서 끝까지 모드는 설정 > 고급(id 유지).
    form = index[index.index('id="composer"'):index.index("</form>")]
    topbar = index[index.index('class="topbar"'):index.index("</header>")]
    menu = topbar[topbar.index('id="chat-more-menu"'):]
    dock = index[index.index('id="advanced-dock"'):]
    assert 'id="file-input"' in form and 'id="attach-chips"' in form
    assert 'id="model-picker"' not in form and 'id="model-menu"' not in form
    assert 'id="composer-reasoning"' not in form and 'id="btn-reasoning"' not in form
    assert 'id="composer-model"' in topbar and 'id="model-picker"' in topbar and 'id="model-menu"' in topbar
    assert 'id="composer-reasoning"' in topbar and 'id="btn-reasoning"' in topbar
    assert 'id="reasoning-pop"' in topbar and 'id="reasoning-range"' in topbar and 'id="reasoning-note"' in topbar
    assert topbar.index('id="composer-model"') < topbar.index('id="composer-reasoning"')
    assert topbar.index('id="model-picker"') < topbar.index('id="btn-reasoning"')
    assert 'id="btn-goal"' in dock and 'id="btn-goal"' not in menu
    assert 'id="btn-export-session"' in menu
    assert 'id="btn-chat-more"' in topbar
    assert "추론: 자동" not in index and "생각 깊이" in index
    # 첨부 버튼은 클립이 아니라 + 모양
    attach = index[index.index('id="btn-attach"'):]
    attach = attach[:attach.index("</button>")]
    assert "ph-plus" in attach and "ph-paperclip" not in attach
    assert 'id="goal-modal"' not in form
    assert 'multiple hidden' in form
    assert "image/png,image/jpeg,image/webp,image/gif" in form and ".pdf,.docx,.xlsx,.pptx" in form
    # 툴바 새 대화 '+' (리퀴드 글래스 버튼) 제거 — 사이드바 '새 대화'만 남는다
    assert 'topbar-action-slot' not in index and "toolbar-glass-btn" not in index


def test_chat_js_image_file_goal_wiring(client):
    chat = client.get("/chat.js").text
    for needle in ["/api/attachments", "resizeImageFile", "embed_target_bytes", "createElement(\"canvas\")",
                   "image/webp", "image/png", "addFiles", "renderChips", "startUpload", "att-grid", "att-files",
                   "lightbox", "attachmentBlobUrl", "downloadAttachment", "clipboardData", "dragover", "drop",
                   "goal_mode", "attachment_ids", "reasoning:", "\"llm.reasoning_level\"", "goal-modal",
                   "openGoalModal", "goalStatus" if False else "goal-status", "startGoalStatus", "stopGoalStatus",
                   "자율 목표 · ", "턴 · ", "이미지 입력이 꺼져 있어요", "이미지를 볼 수 없어요", "최대 "] :
        assert needle in chat, needle
    assert "REASONING_LEVELS = [\"auto\", \"low\", \"medium\", \"high\", \"ultra\", \"max\"]" in chat
    assert "Reasoning" not in chat  # 외부 라이브러리 흉내 없이 자체 구현
    assert "backdrop-filter" not in chat and "glass" not in chat


def test_style_css_composer_tool_and_attachment_classes(client):
    style = client.get("/style.css").text
    for sel in [".composer-tools", ".tool-chip", ".tool-chip.active", ".tool-chip.icon-only", ".reasoning-pop",
                ".reasoning-ticks", ".reasoning-note", ".range", ".attach-chips", ".attach-chip", ".attach-thumb",
                ".attach-meta", ".attach-x", ".goal-status", ".att-grid", ".att-img", ".att-files", ".att-file",
                ".lightbox", ".goal-modal", ".goal-box", ".goal-list", ".nav-dot", ".m37-grid", ".m37-field",
                ".local-detect", ".local-server", ".upd-result", ".goal-chip", ".goal-chip.active",
                ".composer-model", ".tool-chip.has-level", ".composer > .tool-chip", ".cost-warn"]:
        assert sel in style, sel
    # v0.6.3: 생각 깊이 팝오버는 입력창의 모델 선택 옆 컨테이너 안에서 위로 열린다
    assert ".chat-more-menu" in style and ".more-item" in style
    assert ".composer-reasoning" in style and ".reasoning-chip" in style
    pop = style[style.index(".reasoning-pop {"):]
    pop = pop[:pop.index("}")]
    assert "position: absolute" in pop and "bottom: calc(100% + 10px)" in pop
    chips = style[style.index(".attach-chips {"):]
    chips = chips[:chips.index("}")]
    assert "position: absolute" in chips and "bottom: calc(100% + 8px)" in chips
    thumb = style[style.index(".attach-thumb {"):]
    thumb = thumb[:thumb.index("}")]
    assert "width: 36px" in thumb and "height: 36px" in thumb


def test_settings_m37_sections_wired(client):
    settings = client.get("/settings.js").text
    for needle in ['id="m37-section"', 'id="m37b-section"', "paintM37(root, snap)", "paintM37b(root, snap)",
                   "이미지·파일 첨부", "이미지 입력 모드", "자율 목표 모드", "내 PC (로컬 LLM) 자동 감지",
                   "앱 정보 · 업데이트", "m37-attach-save", "m37-goal-save", "m37-local-probe",
                   "m37-upd-run", "m37-upd-save", "m37-upd-copy", "local-server", "data-local-use",
                   "/api/local/probe", "/api/local/use", "/api/updates", "/api/updates/check",
                   "vision.embed_target_bytes", "attachments.max_images", "attachments.max_file_mb",
                   "goals.max_turns", "goals.max_minutes", "local_runtime.detect_ports", "updates.repo",
                   "스키마 v13", "이 서버 사용", "복사", "m37-goal-warn", "API 요금 주의",
                   "최대 턴 수", "최대 제한 시간", "자율 목표 모드 — 최대 턴 수 · 최대 제한 시간",
                   "이번 달 사용 한도 없음" if False else "이번 달 사용", "refreshTools"]:
        assert needle in settings, needle
    # 섹션 순서: 백업 < 안전 < m37 섹션들 < 지금 이 앱
    order = [settings.index('id="backup-section"'), settings.index('id="safety-section"'),
             settings.index('id="m37-section"'), settings.index('id="m37b-section"'),
             settings.rindex('group-label">지금 이 앱')]
    assert order == sorted(order), order


def test_app_js_update_badge_and_tool_refresh(client):
    app = client.get("/app.js").text
    for needle in ["loadUpdateBadge", "/api/updates", "nav-update-dot", "BroccoliChat.refreshTools"]:
        assert needle in app, needle


def test_phosphor_sprite_has_new_icons(client):
    sprite = client.get("/vendor/phosphor/phosphor-sprite.svg").text
    for name in ("image", "paperclip", "target"):
        assert f'id="ph-{name}"' in sprite, name
        assert f'<symbol id="ph-{name}" viewBox="0 0 256 256">' in sprite
