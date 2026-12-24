"""정적 화면(web/) 서빙과 뼈대 확인."""

from __future__ import annotations

import re
import struct

from conftest import TEST_TOKEN

STATIC_FILES = [
    "/motion.js",
    "/vault_ux.js",
    "/app.js",
    "/icons.js",
    "/chat.js",
    "/kb.js",
    "/skills.js",
    "/memory.js",
    "/settings.js",
    "/onboarding.js",
    "/voice.js",
    "/tokens.css",
    "/style.css",
]


def test_index_served_with_skeleton(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    for text in ["브로콜리", "콜리", "새 대화", "대화 목록", "스킬", "기억·성격", "설정"]:
        assert text in r.text, text


def test_static_files_served(client):
    for path in STATIC_FILES:
        r = client.get(path)
        assert r.status_code == 200, path
        assert TEST_TOKEN not in r.text, path


def test_web_ui_has_no_server_secret(client):
    # 화면 파일 어디에도 실행 토큰이 박혀 있지 않다(토큰은 URL로만 전달).
    for path in ["/"] + STATIC_FILES:
        assert TEST_TOKEN not in client.get(path).text, path


VENDOR_FILES = [
    "/vendor/phosphor/phosphor-sprite.svg",
]


def test_vendor_assets_served_locally(client):
    # 오프라인 앱이므로 외부 CDN이 아니라 저장소에 넣은 로컬 파일을 쓴다.
    for path in VENDOR_FILES:
        r = client.get(path)
        assert r.status_code == 200, path
        assert len(r.content) > 500, path

    html = client.get("/").text
    for needle in VENDOR_FILES:
        assert needle in html, needle
    assert "http://" not in html and "https://" not in html


def test_glass_only_in_stylesheet(client):
    # 유리는 기능 레이어의 CSS 표면에만 쓴다(콘텐츠 레이어 JS에는 유리 관련 코드가 없다).
    for path in ["/chat.js", "/kb.js", "/skills.js", "/memory.js", "/settings.js"]:
        text = client.get(path).text
        assert "glass" not in text, path
        assert "backdrop-filter" not in text, path


def test_tokens_live_in_tokens_css_only(client):
    # 디자인 토큰(색·폰트 크기·여백·둥글기·라이트/다크)은 tokens.css 한 파일에서만 정의한다.
    tokens = client.get("/tokens.css").text
    html = client.get("/").text
    assert html.index("/tokens.css") < html.index("/style.css")
    for needle in [
        "--font:", "--text-body:", "--sp-4:", "--r-md:", "--label:", "--bg-cell:",
        "--accent:", "--icon-md:", "--glass-fill:", "prefers-color-scheme: dark",
    ]:
        assert needle in tokens, needle

    style = client.get("/style.css").text
    assert ":root" not in style          # style.css 는 토큰을 정의하지 않는다
    # 색 상수를 style.css 에 직접 박지 않는다(전부 tokens.css 의 var(--…) 참조)
    assert "rgba(" not in style
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", style)


def test_icons_are_phosphor_svg_use(client):
    # 모든 아이콘은 Phosphor 아이콘 스프라이트(<use href="…phosphor-sprite.svg#ph-…">)만 쓴다.
    sprite = client.get("/vendor/phosphor/phosphor-sprite.svg").text
    for name in ["plus", "folder", "terminal-window", "sparkle", "user", "sliders-horizontal", "gauge", "info"]:
        assert f'id="ph-{name}"' in sprite, name

    index = client.get("/").text
    assert "phosphor-sprite.svg#ph-plus" in index
    # 손으로 그린 stroke 아이콘 잔재가 없다
    assert 'stroke="currentColor"' not in index
    assert "viewBox=\"0 0 24 24\"" not in index

    for path in ["/chat.js", "/kb.js", "/skills.js", "/memory.js", "/settings.js"]:
        text = client.get(path).text
        assert 'viewBox=' not in text, path          # 인라인 SVG 를 직접 쓰지 않는다
        assert "ph(" in text, path                   # icons.js 의 phIcon 헬퍼 사용
    icons_js = client.get("/icons.js").text
    assert "/vendor/phosphor/phosphor-sprite.svg" in icons_js
    assert "phIcon" in icons_js


def test_sidebar_usage_widget_and_detail(client):
    # v0.8.2: 사용량 위젯은 설정 > 고급, 모델 선택·생각 깊이는 채팅 화면 우측 상단에 있다.
    index = client.get("/").text
    dock = index[index.index('id="advanced-dock"'):]
    for needle in ['id="usage-widget"', 'id="usage-cost"', 'id="usage-fill"', "usage-bar"]:
        assert needle in dock, needle
    topbar = index[index.index('class="topbar"'):index.index("</header>")]
    assert 'id="model-picker"' in topbar and 'id="model-menu"' in topbar
    sidebar = index[index.index('class="sidebar"'):index.index("</aside>")]
    assert 'id="usage-widget"' not in sidebar and 'id="model-picker"' not in sidebar
    assert 'id="usage-model"' not in index
    assert 'id="server-status"' not in index and "로컬 서버 정상" not in index

    settings_js = client.get("/settings.js").text
    for needle in ["사용량 상세", "usage-detail", "usage-table", "by_model", "/api/usage"]:
        assert needle in settings_js, needle
    assert 'id: "advanced"' in settings_js and 'title: "고급"' in settings_js
    app_js = client.get("/app.js").text
    assert "/api/usage?range=" in app_js
    assert "openUsageDetail" in app_js


def test_windows_desktop_only_no_mobile_layout(client):
    # Windows 데스크톱 전용 — 모바일 레이아웃(좁은 화면 브레이크포인트·하단 탭 바)을 두지 않는다.
    index = client.get("/").text
    assert "tabbar" not in index and "tab-item" not in index
    style = client.get("/style.css").text
    assert "@media (max-width" not in style
    app_js = client.get("/app.js").text
    assert "tab-item" not in app_js


def test_character_images_removed_and_text_only(client):
    """M4-10: 브로콜리 캐릭터 이미지를 전부 제거하고 텍스트만 남긴다."""
    index = client.get("/").text
    assert "<title>브로콜리</title>" in index
    assert '<div class="brand-name">브로, 콜리</div>' in index
    # v0.7.2 브랜드 v1.1: 사이드바·스플래시에 새 앱 심볼만 이미지로 넣는다(캐릭터 이미지는 제거 유지)
    assert '<img class="brand-mark" src="/brand/broccoli-app-icon.svg' in index
    assert '<img class="splash-mark" src="/brand/broccoli-app-icon.svg' in index
    assert 'src="/assets/coli' not in index and "/assets/coli" not in index
    assert 'href="/assets/coli-64.png"' not in index

    chat = client.get("/chat.js").text
    assert "/assets/coli.png" not in chat and 'class="msg-avatar"' not in chat and "chat-mark" not in chat
    assert "영수증 정리·한글 문서" in chat  # 텍스트 안내는 유지

    onb = client.get("/onboarding.js").text
    assert "/assets/coli.png" not in onb

    # 캐릭터 이미지 파일 자체가 서빙되지 않는다
    assert client.get("/assets/coli.png").status_code == 404
    assert client.get("/assets/coli-64.png").status_code == 404

    style = client.get("/style.css").text
    for gone in (".brand-char", ".brand-slot", ".chat-mark", ".msg-avatar"):
        assert gone not in style, gone
    assert ".brand-name" in style and "text-align: left;" in style
    app_js = client.get("/app.js").text
    assert "brand-slot" not in app_js

    for path in ["/"] + STATIC_FILES:
        body = client.get(path).text
        assert "HERMES KR" not in body, path
        assert "/assets/coli" not in body, path


def test_new_ui_screens_wired(client):
    # 온보딩 4단계·승인 카드·질문 카드·스킬/기억/설정 화면이 실제 API 와 연결돼 있다.
    onboarding = client.get("/onboarding.js").text
    for needle in ["BroccoliOnboarding", "Google 계정으로 무료 시작", "이미 다른 API 키가 있어요", "나중에 할게요",
                   "/api/providers/", "/api/soul/preset", "onboarding_done", "skill_save_mode", "memory_save_mode",
                   '"ui.mode": "simple"', "읽기·정리는 바로", "새로 쓰거나 삭제·외부 전송은 먼저 확인해요",
                   'id="onb-next"', "modal-foot", "시작하기", "다음"]:
        assert needle in onboarding, needle
    chat = client.get("/chat.js").text
    for needle in ["EventSource", "/api/runs/", "/approvals", "/input", "approval-card", "question-card", "skill_saved", "skill_updated", "skill_suggested", "/events?token=",
                   "card-preview", "/rollback", "이번 작업 되돌리기"]:
        assert needle in chat, needle
    memory = client.get("/memory.js").text
    for needle in ["/api/memory", "/api/memory/items", "/api/soul", "/api/soul/preset", "/api/soul/reset", "MEMORY.md", "SOUL.md"]:
        assert needle in memory, needle
    skills = client.get("/skills.js").text
    for needle in ["/api/skills", "켜짐", "꺼짐", ".trash", "저장 안 됨", "새 스킬", "/versions", "/rollback", "버전 기록"]:
        assert needle in skills, needle
    settings = client.get("/settings.js").text
    for needle in ["/api/providers/", "연결 테스트", "llm.primary_model", "llm.fallback_model", "approval_mode", "allowed_folders", "web_fetch_allow_local", "setTheme", "/api/keys", "외부 API 키",
                   "llm.aux_model", "보조 모델"]:
        assert needle in settings, needle
    app = client.get("/app.js").text
    for needle in ["/api/onboarding", "/api/sessions", "loadSessions", "BroccoliOnboarding", "data-theme",
                   "openModelMenu", "pickModel", "updateModelPicker", "llm.primary_model"]:
        assert needle in app, needle
    index = client.get("/").text
    assert 'id="btn-stop"' in index and "/onboarding.js" in index
    assert "/kb.js" in index and 'data-view="kb"' in index and "내 자료" in index
    kb = client.get("/kb.js").text
    for needle in ["/api/kb/sources", "/api/kb/search", "kb-browse", "chooseFolder", "다시 색인", "건너뜀"]:
        assert needle in kb, needle
    # v0.5.4: 내 자료 화면의 의미 검색(임베딩) 고급 옵션은 설정 › 개발자 모드로 옮겼다
    assert "kb.embedding_enabled" not in kb and "kb-embed" not in kb
    assert "kb.embedding_enabled" in settings and "kb.embedding_model" in settings
    assert 'kb: \"내 자료\"' in app
    # 테마 수동 토글용 토큰(data-theme)과 4종 프리셋 이름이 화면·토큰에 있다
    tokens = client.get("/tokens.css").text
    assert ':root[data-theme="dark"]' in tokens and ':root[data-theme="light"]' in tokens


def test_fonts_bundled_with_licenses(client):
    # 종류: Paperlogy(OFL 1.1) 4굵기 = 본문·채팅 / NemoBandeut(OFL 1.1) = 메인 제목 전용 / PixelKkwakchan13 = 상태 표시
    for path, min_bytes in [("/fonts/Paperlogy-4Regular.ttf", 500_000), ("/fonts/Paperlogy-5Medium.ttf", 500_000),
                            ("/fonts/Paperlogy-6SemiBold.ttf", 500_000), ("/fonts/Paperlogy-7Bold.ttf", 500_000),
                            ("/fonts/NemoBandeut-Regular.ttf", 400_000), ("/fonts/PixelKkwakchan13.ttf", 500_000)]:
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.content[:4] in (b"\x00\x01\x00\x00", b"ttcf", b"OTTO"), path   # TTF 매직
        assert len(r.content) > min_bytes, path
    ofl = client.get("/fonts/OFL-Paperlogy.txt")
    assert ofl.status_code == 200 and "SIL Open Font License" in ofl.text
    nemo = client.get("/fonts/OFL-NemoBandeut.txt")
    assert nemo.status_code == 200 and "SIL Open Font License" in nemo.text and "Pear Type Foundry" in nemo.text
    tokens = client.get("/tokens.css").text
    assert "/fonts/NemoBandeut-Regular.ttf" in tokens
    assert '"Paperlogy"' in tokens and '"NemoBandeut"' in tokens and '"PixelKkwakchan13"' in tokens
    assert "REATIC" not in tokens   # 개인 사용 한정 글꼴 제거됨
    # 옛 개인 사용 한정 글꼴 파일·라이선스는 더 이상 제공하지 않는다
    assert client.get("/fonts/LICENSE-REATIC.txt").status_code == 404
    assert client.get("/fonts/REATIC-WideBold.ttf").status_code == 404
    assert "--font-title:" in tokens and "--chat-weight:" in tokens and "--font-pixel:" in tokens and "--text-pixel:" in tokens
    ofl_pixel = client.get("/fonts/OFL-PixelKkwakchan13.txt")
    assert ofl_pixel.status_code == 200 and "Open Font License" in ofl_pixel.text and "Hajin Yoon" in ofl_pixel.text
    style = client.get("/style.css").text
    assert "var(--font-title)" in style and "var(--chat-weight)" in style and "var(--font-pixel)" in style


def test_no_personal_folder_paths_or_old_brand_in_shipped_text(client):
    """화면·프롬프트·안내문서 어디에도 개인 폴더 주소(사용자 이름)나 옛 제품 이름이 남지 않는다."""
    from pathlib import Path as _Path

    private_handle = "RO" + "TT"  # 공개 소스에 개인 사용자 이름을 남기지 않으려고 조각으로 만든다
    for path in ["/", "/app.js", "/chat.js", "/kb.js", "/skills.js", "/memory.js", "/settings.js", "/onboarding.js"]:
        text = client.get(path).text
        assert private_handle not in text, path
        assert "HERMES KR" not in text, path

    repo = _Path(__file__).resolve().parents[1]
    for rel in ["src/broccoli/core/prompts.py", "README.md", "docs/PROGRESS.md"]:
        raw = (repo / rel).read_text(encoding="utf-8")
        # 공개 GitHub 저장소 소유자 이름(KIMROTT/bro_coli)은 공개 핸들이라 허용 — 그 밖의 개인 사용자 이름은 금지
        text = raw.replace("KIMROTT", "")
        assert private_handle not in text, rel
        assert ("Users\\" + private_handle) not in raw and ("Users/" + private_handle) not in raw, rel
        assert "HERMES KR" not in raw, rel


def test_model_picker_lives_in_composer(client):
    # v0.8.2: 모델 선택기는 채팅 화면 우측 상단으로 돌아왔다(DOM id 유지).
    index = client.get("/").text
    form = index[index.index('id="composer"') : index.index("</form>")]
    dock = index[index.index('id="advanced-dock"') :]
    assert 'id="model-picker"' not in form and 'id="model-menu"' not in form
    assert 'id="model-picker"' not in dock and 'id="model-menu"' not in dock
    topbar = index[index.index('class="topbar"') : index.index("</header>")]
    assert 'id="model-picker"' in topbar and 'id="model-menu"' in topbar
    sidebar = index[index.index('class="sidebar"') : index.index("</aside>")]
    assert "model-picker" not in sidebar and "usage-model" not in sidebar
    settings_js = client.get("/settings.js").text
    assert 'title: "고급"' in settings_js and 'id="advanced-section"' in settings_js


def test_m25_search_rename_export_backup_wired(client):
    # Ctrl+K 대화 검색 팔레트·이름 바꾸기·대화 내보내기·전체 백업/복원이 화면에 연결돼 있다.
    index = client.get("/").text
    for needle in ['id="search-modal"', 'id="search-input"', 'id="search-results"', 'id="btn-export-session"']:
        assert needle in index, needle
    app = client.get("/app.js").text
    for needle in ["bindSearch", "Ctrl+K", "/api/search?q=", "renameSession", "data-rename", "dblclick",
                   "/export", "downloadBlob", "ArrowDown", "role=\"option\""]:
        assert needle in app, needle
    settings = client.get("/settings.js").text
    for needle in ["/api/backup", "/api/backup/restore", "백업·복원", "전체 백업 저장", "백업에서 복원",
                   "다시 시작해 주세요", "스키마 v13"]:
        assert needle in settings, needle
    style = client.get("/style.css").text
    for needle in [".search-modal", ".search-item", ".topbar-export"]:
        assert needle in style, needle


def test_m28_mcp_settings_wired(client):
    # 설정 화면 'MCP 서버' — 서버 등록·연결 테스트·도구 켜기/승인 등급·삭제가 화면에 연결돼 있다.
    settings = client.get("/settings.js").text
    for needle in ["MCP 서버", "renderMcp", "/api/mcp/servers", "연결 테스트", "읽기 자동", "쓰기 승인",
                   "data-mcp-tool", "data-mcp-approval", "data-mcp-act", "기본 꺼짐", "/tools/"]:
        assert needle in settings, needle
    style = client.get("/style.css").text
    for needle in [".mcp-card", ".mcp-head", ".mcp-tool", ".mcp-tools"]:
        assert needle in style, needle


def test_scroll_edge_blur_top_and_bottom(client):
    """v0.5.1: 상단 툴바 스크롤 블러 복원(하단 입력 도크 블러와 같은 세기·거울상 구조) + 상태 알약은 여전히 없음."""
    style = client.get("/style.css").text
    index = client.get("/").text
    # 상단 툴바: 투명 겹침 레이어 + 경계선 없음
    topbar = style[style.index(".topbar {"):]
    topbar = topbar[:topbar.index("}")]
    assert "position: absolute;" in topbar and "background: transparent;" in topbar
    assert "border-bottom" not in topbar
    # ::before 베일: 툴바+페더 높이, 하단과 같은 blur/saturate, 위(진함)→아래(투명) 마스크
    veil = style[style.index(".topbar::before {"):]
    veil = veil[:veil.index("}")]
    assert "height: calc(var(--topbar-h) + var(--topbar-feather));" in veil
    assert "background: var(--topbar-veil);" in veil
    assert "backdrop-filter: blur(var(--topbar-blur)) saturate(1.1);" in veil
    assert "-webkit-mask-image: linear-gradient(to bottom, black 0, transparent 100%);" in veil
    assert "mask-image: linear-gradient(to bottom, black 0, transparent 100%);" in veil
    assert ".topbar::before { content: none" not in style
    assert ".topbar-blur { display: none !important; }" not in style
    # topbar-blur 띠(상단 고정·overflow hidden) + 3겹(1.0/0.6/0.3, 높이 topbar-h+48/+22/topbar-h → y=104px 에서 0)
    band = style[style.index(".topbar-blur {"):]
    band = band[:band.index("}")]
    assert "position: absolute;" in band and "top: 0;" in band and "pointer-events: none;" in band
    assert "height: var(--topbar-clear);" in band and "overflow: hidden;" in band
    for needle in [".topbar-blur i {", "blur(var(--tb-blur)) saturate(1.05)",
                   "linear-gradient(to bottom, black 0, transparent 100%)",
                   ".topbar-blur i:nth-child(1) { --tb-blur: calc(var(--topbar-blur) * 1.0); height: calc(var(--topbar-h) + 48px); }",
                   ".topbar-blur i:nth-child(2) { --tb-blur: calc(var(--topbar-blur) * 0.6); height: calc(var(--topbar-h) + 22px); }",
                   ".topbar-blur i:nth-child(3) { --tb-blur: calc(var(--topbar-blur) * 0.3); height: var(--topbar-h); }"]:
        assert needle in style, needle
    assert '<div class="topbar-blur" aria-hidden="true"><i></i><i></i><i></i></div>' in index
    assert index.index('class="topbar-blur"') < index.index('<header class="topbar">')   # 블러 띠가 툴바보다 아래 레이어
    # 미지원·투명도 축소 대체: 두 블러 모두 숨기고 베일을 불투명으로
    assert ".topbar-blur, .composer-blur { display: none; }" in style
    # 좌상단 중복 상태 알약은 여전히 없음
    chat = client.get("/chat.js").text
    assert "run-live-status" not in chat
    assert "live-dot" not in chat
    # 하단 입력 도크 블러는 유지 (같은 토큰·거울상 마스크)
    for needle in [".composer-blur {", ".composer-blur::before", ".composer-blur i {",
                   "linear-gradient(to top, black 0, black 34%, transparent 100%)",
                   "height: var(--bottom-dock-h); pointer-events: none; overflow: hidden;",
                   "padding: var(--topbar-clear) var(--sp-6) var(--bottom-clear);"]:
        assert needle in style, needle
    blob = style[style.index(".composer-blur {"):]
    blob = blob[:blob.index("}")]
    assert "position: absolute;" in blob and "bottom: 0;" in blob and "pointer-events: none;" in blob
    assert "height: var(--bottom-dock-h);" in blob and "overflow: hidden;" in blob
    app_js = client.get("/app.js").text
    assert 'composerBlur.hidden = name !== "chat"' in app_js
    assert 'querySelector(".composer-blur")' in app_js
    # v0.6.2(B5): 사용량 위젯은 설정 사용량 팝업을 바로 연다
    assert 'window.BroccoliSettings.openCategory("usage")' in app_js
    assert "openCategory: function (catId)" in client.get("/settings.js").text
    assert "view.scrollTop - 110;" not in app_js
    cron_js = client.get("/cron.js").text
    assert "el.scrollTop - 108)" in cron_js


def test_unslop_surface_spacing_and_copy_guards(client):
    # unslop: 그라디언트 월페이퍼·액센트 레일·과한 그림자·아이콘 토퍼·글리프 아이콘·용어 혼용을 다시 넣지 않는다.
    tokens = client.get("/tokens.css").text
    assert "radial-gradient" not in tokens
    style = client.get("/style.css").text
    assert "border-left: 4px" not in style
    for needle in [".ex-glyph", ".page-icon"]:
        assert needle not in style, needle
    # 유리는 툴바 스크롤 블러에만(사이드바·입력 도크는 표준 표면)
    sidebar = style[style.index(".sidebar {"):style.index(".brand {")]
    assert "backdrop-filter" not in sidebar
    composer = style[style.index(".composer {"):style.index(".composer textarea")]
    assert "backdrop-filter" not in composer
    # 그림자는 떠 있는 표면(모델 메뉴·검색 팝업·모달·컴포저·토스트)에만 남는다
    for sel in [".examples {", ".group {", ".usage-card {", ".panel {", ".card {"]:
        block = style[style.index(sel):style.index("}", style.index(sel))]
        assert "box-shadow" not in block, sel
    index = client.get("/").text
    assert "새 세션" not in index and "새 대화" in index
    for path in ["/app.js", "/chat.js", "/kb.js", "/memory.js", "/settings.js", "/skills.js"]:
        text = client.get(path).text
        assert "새 세션" not in text and "page-icon" not in text, path
    chat = client.get("/chat.js").text
    assert "무엇을 도와드릴까요" not in chat and "한국어 AI 에이전트" not in chat
    # [hidden] 은 display 규칙보다 우선(숨긴 빈 막대가 보이던 버그 방지)
    assert "[hidden] { display: none !important; }" in style


def test_m32_safety_settings_section_and_always_allow_ui(client):
    # M3-2: 설정 '안전·정리' 섹션 + 승인 카드의 [앞으로 항상 허용] 체크박스가 화면에 연결돼 있다.
    settings_js = client.get("/settings.js").text
    for needle in ["#safety-section", "renderSafety(root)", "paintSafety(root, snap)", "안전 설정 저장",
                   "사이트 차단 목록", "명령 금지 규칙", "다시 묻지 않기로 기억한 동작", "기억 상한(글자)", "기억 넛지 간격",
                   "오래된 대화 자동 정리", "보관 일수", "전화번호도 가리기", "웹 검색 캐시",
                   "security.website_blocklist", "approvals.deny", "command_allowlist",
                   "memory.memory_char_limit", "memory.nudge_interval", "sessions.auto_prune",
                   "sessions.retention_days", "security.redact_phone_numbers", "web.cache_enabled", "web.cache_ttl_minutes"]:
        assert needle in settings_js, needle
    # 설정 화면 섹션 순서: 백업·복원 다음, 지금 이 앱 앞
    at = settings_js.index('id="safety-section"')
    assert settings_js.index('id="backup-section"') < at < settings_js.rindex('group-label">지금 이 앱')
    # 새 함수는 로컬 H 별칭 없이 window.Broccoli 를 쓴다(settings.js 관례)
    safety_block = settings_js[settings_js.index("function renderSafety"):settings_js.index("window.BroccoliViews.settings")]
    assert "window.Broccoli" in safety_block and "data-allow-del" in safety_block

    chat_js = client.get("/chat.js").text
    assert 'data-act="always-allow"' in chat_js and "다음에도 묻지 않기" in chat_js
    assert "body.always_allow = true" in chat_js


def test_launch_splash_loops_typing_and_untyping_until_ready(client):
    """v0.2: 0초 스플래시부터 타이핑 → 언타이핑을 본 화면 준비가 끝날 때까지 반복한다."""
    index = client.get("/").text
    assert 'id="splash"' in index and 'id="splash-typed"' in index
    assert '<span class="splash-ghost">브로, 콜리</span>' in index
    assert index.index('id="splash"') < index.index('class="app"')
    style = client.get("/style.css").text
    assert ".splash {" in style and ".splash-title {" in style and ".splash.is-hidden" in style
    splash_css = style[style.index("/* ── 실행 로딩 화면"):]
    assert "font-family: var(--font-title)" in splash_css[splash_css.index(".splash-title {"):splash_css.index(".splash-title {")+500]
    app_js = client.get("/app.js").text
    for needle in ["function startSplash()", 'var text = "브로, 콜리"', "function typeCycle()", "function untypeCycle()",
                   "typeCycle();", "later(untypeStep, 60)", "later(typeCycle, 420)", "splash.classList.add(\"is-hidden\")"]:
        assert needle in app_js, needle
    # 타이핑 후 언타이핑(부분 문자열로 다시 줄어듦) → 다시 타이핑 루프
    seg = app_js[app_js.index("function startSplash()"):]
    assert "typed.textContent = text.slice(0, i)" in seg
    assert "typed.textContent = text.slice(0, Math.max(0, j))" in seg
    assert "sessionStorage" not in seg.split("return { ready")[0]


def test_top_band_is_seamless_across_sidebar_and_toolbar(client):
    """상단 바: 사이드바 상단 띠(--topbar-h)가 메인 툴바와 같은 색으로 이어지고, 세로선은 그 아래에서만 시작한다."""
    style = client.get("/style.css").text
    sidebar = style[style.index(".sidebar {"):style.index(".sidebar::after {")]
    assert "linear-gradient(to bottom, var(--content-bg) 0, var(--content-bg) var(--topbar-h), var(--bg-grouped) var(--topbar-h), var(--bg-grouped) 100%)" in sidebar
    assert "border-right: 0;" in sidebar and "border-right: 1px" not in sidebar
    assert "padding: 0 var(--sp-3) var(--sp-3);" in sidebar
    after = style[style.index(".sidebar::after {"):]
    after = after[:after.index("}")]
    assert "top: var(--topbar-h)" in after and "width: 1px" in after and "background: var(--hairline)" in after
    brand = style[style.index(".brand {"):style.index(".brand-text {")]
    assert "min-height: var(--topbar-h)" in brand and "height: var(--topbar-h)" in brand
    topbar = style[style.index(".topbar {"):]
    topbar = topbar[:topbar.index("}")]
    assert "background: transparent;" in topbar and "border-bottom" not in topbar
    # 블러 미지원·투명도 줄이기 폴백에서도 상단 띠가 이어진다(둘 다 --bg-cell 띠)
    assert style.count("linear-gradient(to bottom, var(--bg-cell) 0, var(--bg-cell) var(--topbar-h), var(--bg-grouped) var(--topbar-h), var(--bg-grouped) 100%)") == 2


def test_v080_settings_lazy_and_advanced_dock(client):
    """v0.8.0: 설정 > 고급으로 옮긴 메뉴·도구는 id 를 유지하고, settings.js 는 설정에 들어갈 때 지연 로드한다."""
    index = client.get("/").text
    assert 'src="/settings.js' not in index
    assert 'id="advanced-dock"' in index
    sidebar = index[index.index('class="sidebar"'):index.index("</aside>")]
    for view in ("kb", "skills", "memory", "cron"):
        assert f'data-view="{view}"' not in sidebar, view
    assert 'data-view="settings"' in sidebar
    dock = index[index.index('id="advanced-dock"'):]
    for view in ("kb", "skills", "memory", "cron"):
        assert f'data-view="{view}"' in dock, view
    app = client.get("/app.js").text
    assert "function loadSettingsScript()" in app and "settingsScriptPromise" in app
    assert "function restoreAdvancedDock()" in app
    show = app[app.index("function showView("):]
    assert "loadSettingsScript().then" in show
    usage = app[app.index("function openUsageDetail()"):app.index("/* pywebview")]
    assert "loadSettingsScript().then" in usage
    settings_js = client.get("/settings.js").text
    assert 'id: "advanced"' in settings_js and 'title: "고급"' in settings_js
    assert "advanced-dock" in settings_js
    assert "dock.hidden = false" in settings_js and "advDock.hidden = true" in settings_js


def test_v080_friendly_copy(client):
    """v0.8.0: 시작 카드·승인 카드·설정·온보딩 문구를 쉬운 말로 바꾸고 개발자 용어를 걷어낸다."""
    chat = client.get("/chat.js").text
    settings_js = client.get("/settings.js").text
    onb = client.get("/onboarding.js").text
    index = client.get("/").text
    for label in ("음성으로 내 PC 조작하기", "다운로드 폴더 정리해 줘",
                  "메일 초안 쓰고 보내 줘", "브라우저로 로그인해서 처리해 줘"):
        assert f'>{label}</button>' in chat, label
    assert "물어봐 줘" not in chat
    for gone in ("보조 판정으로 자동 승인", "고급 승인 옵션", "이 대화에서 자동 허용", "앞으로 항상 허용"):
        assert gone not in chat, gone
    assert "안전해서 바로 실행했어요" in chat
    assert "이번 한 번만 실행해요" in chat
    assert "다음에도 묻지 않기(고급)" in chat
    assert "분 안에 누르지 않으면 이 작업은 취소돼요" in chat
    assert "이 사이트는 이 대화 동안 다시 묻지 않기" in chat
    assert "이 폴더는 이 대화 동안 다시 묻지 않기" in chat
    assert "이 폴더도 맡겨 주실래요?" in chat and "이 폴더 맡기고 계속" in chat
    assert " 1회 승인" in chat and "uiMode" in chat
    assert "브라우저에서 직접 마무리해 주세요" in chat and "다 했어요 · 계속하기" in chat
    for gone in ("보조 판정", "승인 카드 만료 시간", "영구 허용 목록", "PC 브라우저 도우미"):
        assert gone not in settings_js, gone
    assert "언제 물어볼까요?" in settings_js and "확인을 기다리는 시간" in settings_js
    assert "다시 묻지 않기로 기억한 동작" in settings_js and "브라우저로 일하게 하기" in settings_js
    assert "알아서 하되 되돌리기 어려운 것만 확인(추천)" in settings_js
    assert "친근한 비서형(해요체)" in onb and "이미 다른 API 키가 있어요" in onb
    for gone in ("API가 뭔가요", "기본 비서체"):
        assert gone not in onb, gone
    assert "알아서 끝까지 모드" in index and "자율 목표 모드로" not in index
