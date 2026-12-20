"""v0.5.8 — Google AI Studio 신형 AQ. 인증 키 지원(마법사 감지·수동 검증·Vertex 판별·활성화 지연)."""

from __future__ import annotations

import json
from pathlib import Path

from broccoli.app import extract_gemini_key
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import registry
from broccoli.secrets.vault import Vault

AQ_KEY = "AQ." + "Ab8RN6" + "xY9_-" * 8 + "3uY2"      # 53자 — AI Studio 신형 인증 키 모양
AIZA_KEY = "AIza" + "A" * 35                          # 39자 — 예전 표준 키
UNAUTH = '{"error":{"status":"UNAUTHENTICATED","message":"API key not active yet"}}'
BLOCKED = '{"error":{"status":"PERMISSION_DENIED","details":[{"reason":"API_KEY_SERVICE_BLOCKED"}]}}'


def _point_gemini_to_fake(client, auth, fake_llm):
    r = client.put("/api/settings", headers=auth, json={"providers.gemini.base_url": fake_llm.openai_base})
    assert r.status_code == 200, r.text


# ── 1. 키 형식 ────────────────────────────────────────────────────────────
def test_key_patterns_accept_aiza_and_aq():
    assert len(AQ_KEY) == 53
    assert registry.GEMINI_API_KEY_RE.match(AIZA_KEY)
    assert registry.GEMINI_API_KEY_RE.match(AQ_KEY)
    assert registry.is_gemini_aq_key(AQ_KEY) and not registry.is_gemini_aq_key(AIZA_KEY)
    for bad in ("AQ.Ab8", "AQ.Ab8RN6…3uY2", "AQ." + "x" * 20, "FAQ.about-us page for details",
                AQ_KEY + "!", "AQ." + "x" * 130, "AIza" + "A" * 34):
        assert not registry.GEMINI_API_KEY_RE.match(bad), bad


def test_truncated_key_detection_gives_guidance():
    for bad in ("AQ.Ab8RN6…3uY2", "AQ.Ab8RN6", "AIza" + "A" * 20, "AQ.Ab8RN6...3uY2"):
        assert registry.looks_like_truncated_gemini_key(bad), bad
    for ok in (AQ_KEY, AIZA_KEY, "wrong-key-0000", ""):
        assert not registry.looks_like_truncated_gemini_key(ok), ok


def test_extract_gemini_key_accepts_aq_as_well():
    assert extract_gemini_key(AQ_KEY) == AQ_KEY
    assert extract_gemini_key("  " + AQ_KEY + "\n") == AQ_KEY
    assert extract_gemini_key("AQ.Ab8RN6…3uY2") == ""        # 목록의 줄임 표시는 키가 아니다
    assert extract_gemini_key(AQ_KEY + "!") == ""            # 허용 문자 밖
    assert extract_gemini_key("복사한 키: " + AQ_KEY) == ""  # 키 하나로만 이뤄진 경우만
    assert extract_gemini_key(AIZA_KEY) == AIZA_KEY


def test_wizard_and_help_copy_mention_aq_and_copy_key(client):
    wiz = client.get("/gemini_wizard.js").text
    assert r"AQ\.[0-9A-Za-z_\-]{42,120}" in wiz
    assert "AIza... 또는 AQ.... 로 시작하는 키를 붙여넣으세요" in wiz
    assert "AIza 또는 AQ.로 시작해요" in wiz
    assert "[Copy key]" in wiz
    assert "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요" in wiz
    assert "looksTruncated" in wiz and "TRUNCATED_MSG" in wiz and "res.truncated" in wiz
    help_js = client.get("/api_help.js").text
    assert "AIza 또는 AQ.로 시작" in help_js and "[Copy key]" in help_js
    assert "방금 만든 새 키는 활성화까지 최대 1분 걸릴 수 있어요" in help_js


# ── 2. 1분 시작 검증 ─────────────────────────────────────────────────────
def test_quick_setup_accepts_aq_key_and_records_studio_kind(client, auth, fake_llm, settings):
    fake_llm.models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    fake_llm.valid_keys.add(AQ_KEY)
    _point_gemini_to_fake(client, auth, fake_llm)
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": AQ_KEY}).json()
    assert body["ok"] is True and body["kind"] == "ok"
    assert body["key_kind"] == "studio"
    assert body["last4"] == AQ_KEY[-4:] and AQ_KEY not in json.dumps(body)
    assert body["primary"] == {"provider": "gemini", "model": "gemini-2.5-flash"}
    assert body["aux"] == {"provider": "gemini", "model": "gemini-2.5-flash-lite"}
    assert Vault(settings.data_dir / "vault.dat").get("provider.gemini.api_key") == AQ_KEY
    conn = connect(settings.db_path)
    try:
        assert repo.get_setting(conn, registry.GEMINI_KEY_KIND_SETTING) == "studio"
    finally:
        conn.close()


def test_quick_setup_rejects_truncated_key_before_network(client, auth, fake_llm, settings):
    _point_gemini_to_fake(client, auth, fake_llm)
    for bad in ("AQ.Ab8RN6…3uY2", "AQ.Ab8RN6JywhTw4HqaKz", "AIza" + "A" * 20):
        body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": bad}).json()
        assert body["ok"] is False and body["kind"] == "auth"
        assert "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요" in body["message"]
        assert "[Copy key]" in body["message"]
    assert fake_llm.requests == []          # 서버로 보내기 전에 걸러낸다
    assert not Vault(settings.data_dir / "vault.dat").has("provider.gemini.api_key")


def test_save_key_endpoint_rejects_truncated_gemini_key(client, auth):
    r = client.post("/api/providers/gemini/key", headers=auth, json={"api_key": "AQ.Ab8RN6…3uY2"})
    assert r.status_code == 422
    assert "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요" in r.json()["error"]["message"]
    r2 = client.post("/api/providers/gemini/key", headers=auth, json={"api_key": AQ_KEY})
    assert r2.status_code == 200 and r2.json()["ok"] is True
    assert r2.json()["last4"] == AQ_KEY[-4:] and AQ_KEY not in r2.text


def test_quick_setup_aq_401_retries_once_then_succeeds(client, auth, fake_llm, settings, monkeypatch):
    fake_llm.models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    fake_llm.valid_keys.add(AQ_KEY)
    fake_llm.fail_first = [(401, UNAUTH)]
    _point_gemini_to_fake(client, auth, fake_llm)
    monkeypatch.setattr(registry, "GEMINI_ACTIVATION_RETRY_DELAY_S", 0.0)
    monkeypatch.setattr(registry, "VERTEX_EXPRESS_BASE_URL", fake_llm.root)
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": AQ_KEY}).json()
    assert body["ok"] is True, body
    gets = [r for r in fake_llm.requests if r[0] == "GET" and r[1].startswith("/v1/models")]
    assert len(gets) == 2                   # 401 → 1회 자동 재시도
    probes = [r for r in fake_llm.requests if r[0] == "POST" and ":generateContent" in r[1]]
    assert len(probes) == 1                 # aiplatform 확인 → 403(Vertex 아님) → AI Studio 키로 계속


def test_quick_setup_aq_401_persistent_shows_activation_hint(client, auth, fake_llm, settings, monkeypatch):
    fake_llm.models = ["gemini-2.5-flash"]
    fake_llm.valid_keys.add(AQ_KEY)
    fake_llm.fail_first = [(401, UNAUTH), (401, UNAUTH)]
    _point_gemini_to_fake(client, auth, fake_llm)
    monkeypatch.setattr(registry, "GEMINI_ACTIVATION_RETRY_DELAY_S", 0.0)
    monkeypatch.setattr(registry, "VERTEX_EXPRESS_BASE_URL", fake_llm.root)
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": AQ_KEY}).json()
    assert body["ok"] is False and body["kind"] == "auth"
    assert "방금 만든 키는 활성화까지 최대 1분 걸릴 수 있습니다" in body["message"]
    gets = [r for r in fake_llm.requests if r[0] == "GET" and r[1].startswith("/v1/models")]
    assert len(gets) == 2                   # 딱 1회만 재시도
    assert not Vault(settings.data_dir / "vault.dat").has("provider.gemini.api_key")


def test_quick_setup_aiza_401_does_not_retry(client, auth, fake_llm, settings, monkeypatch):
    fake_llm.valid_keys.add(AIZA_KEY)
    fake_llm.fail_first = [(401, UNAUTH)]
    _point_gemini_to_fake(client, auth, fake_llm)
    monkeypatch.setattr(registry, "GEMINI_ACTIVATION_RETRY_DELAY_S", 0.0)
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": AIZA_KEY}).json()
    assert body["ok"] is False and body["kind"] == "auth"
    assert "API 키를 확인하지 못했어요" in body["message"]
    gets = [r for r in fake_llm.requests if r[0] == "GET" and r[1].startswith("/v1/models")]
    assert len(gets) == 1                   # 예전 표준 키는 재시도·aiplatform 확인 없음


def test_quick_setup_aq_vertex_only_key_is_detected_and_recorded(client, auth, fake_llm, settings, monkeypatch):
    fake_llm.models = ["gemini-2.5-flash"]
    fake_llm.fail = (403, BLOCKED)          # generativelanguage 쪽은 API_KEY_SERVICE_BLOCKED
    fake_llm.vertex_keys.add(AQ_KEY)        # aiplatform 프로브에서만 200
    _point_gemini_to_fake(client, auth, fake_llm)
    monkeypatch.setattr(registry, "VERTEX_EXPRESS_BASE_URL", fake_llm.root)
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": AQ_KEY}).json()
    assert body["ok"] is False and body["kind"] == "vertex_express"
    assert "Vertex" in body["message"] and AQ_KEY not in json.dumps(body)
    assert not Vault(settings.data_dir / "vault.dat").has("provider.gemini.api_key")
    conn = connect(settings.db_path)
    try:
        assert repo.get_setting(conn, registry.GEMINI_KEY_KIND_SETTING) == "vertex_express"
    finally:
        conn.close()
    probes = [r for r in fake_llm.requests if r[0] == "POST" and ":generateContent" in r[1]]
    assert len(probes) == 1
    assert "publishers/google/models/" in probes[0][1] and probes[0][1].endswith(":generateContent")


# ── 3. 보안: AQ. 키도 로그·기억에서 마스킹된다 ─────────────────────────────
def test_clipboard_bridge_reports_truncated_key_without_returning_text(monkeypatch):
    from broccoli import app as app_module
    box = {"text": "AQ.Ab8RN6…3uY2"}
    monkeypatch.setattr(app_module, "_read_windows_clipboard", lambda: box["text"])
    api = app_module._WindowApi()
    api.clipboard_watch_start("sess-aq")
    res = api.clipboard_probe("sess-aq")
    assert res == {"found": False, "active": True, "truncated": True}
    assert "3uY2" not in json.dumps(res)
    box["text"] = AQ_KEY
    assert api.clipboard_probe("sess-aq") == {"found": True, "active": True, "key": AQ_KEY}
    api.clipboard_watch_stop("sess-aq")


def test_aq_key_is_redacted_and_blocked_from_memory_and_leaky_urls():
    from broccoli.core import memory, policy
    from broccoli.secrets.redact import redact
    out = redact("request failed for key " + AQ_KEY + " end")
    assert AQ_KEY not in out and "[KEY]" in out
    assert any(p.search("api " + AQ_KEY) for p in memory._SENSITIVE)
    assert policy._SECRETISH_RE.search("https://example.com/?key=" + AQ_KEY)


# ── 4. 인앱 "API 발급 도우미" — 단계별 이미지 가이드 ───────────────────────
def test_api_help_gemini_tab_has_step_image_guide(client):
    help_js = client.get("/api_help.js").text
    assert "api-guide" in help_js and "paintGuide" in help_js
    assert "data-guide-step" in help_js and "data-guide-prev" in help_js and "data-guide-next" in help_js
    assert "화면 그대로 따라 하기" in help_js
    for i in range(1, 7):
        assert f"/assets/api-guide/gemini-step{i}.webp" in help_js, i
    # 가이드 본문은 Gemini 탭 안에 있어야 한다(다른 공급자 탭에는 없음)
    start = help_js.index("gemini: {")
    end = help_js.index("opengateway: {", start)
    gem = help_js[start:end]
    assert gem.count("/assets/api-guide/gemini-step") == 6
    assert help_js.count("/assets/api-guide/gemini-step") == 6


def test_wizard_step1_has_guide_button(client):
    wiz = client.get("/gemini_wizard.js").text
    assert "발급 가이드 보기" in wiz and "gq-guide" in wiz
    # v0.5.8: 전체 도움말이 아니라 Google AI Studio 6단계 이미지 가이드 전용 모달을 연다
    assert 'BroccoliApiHelp.openGuide("gemini")' in wiz
    help_js = client.get("/api_help.js").text
    assert "function openGuide(" in help_js and "api-guide-root" in help_js
    block = help_js[help_js.index("function openGuide("):help_js.index("function guideHtml(")]
    assert "guideHtml(" in block
    assert "api-help-intro" not in block and "data-help-tab" not in block
    # 2/3 키 확인 화면에도 [발급 가이드 보기] + [← 이전] 버튼이 함께 있다
    step2 = wiz[wiz.index("function step2Html()"):wiz.index("function step3Html()")]
    assert 'id="gq-guide-2"' in step2 and 'id="gq-prev-1"' in step2
    assert "Google AI Studio 다시 열기" in step2 and "발급 가이드 보기" in step2


# ── 5. E2E 실측에서 드러난 프로브 모델 버그( gemini-4-live 가 'mini' 키워드에 걸림 ) ──
def test_probe_model_for_gemini_never_picks_live_api_models():
    models = [{"id": "models/gemini-4-live"}, {"id": "models/gemini-3.8-live"},
              {"id": "models/gemini-4-neon"}, {"id": "models/gemini-3.8-flash"},
              {"id": "models/gemini-3.5-flash-lite"}, {"id": "models/gemini-2.5-flash"}]
    # 예전 _pick_probe_model 은 'geMINI' 의 'mini' 때문에 가장 짧은 gemini-4-live 를 골랐다
    assert registry._pick_probe_model(models) == "models/gemini-4-live"
    probe = registry._probe_model_for("gemini", models)
    assert probe == "gemini-3.5-flash-lite"
    assert "live" not in probe and "flash" in probe


def test_onboarding_two_column_cards_and_byok_guide(client):
    """v0.5.8: 시작 마법사 좌/우 2열 카드 · 우측 BYOK 업체 바로 선택 · 상단 발급 가이드 버튼."""
    onb = client.get("/onboarding.js").text
    assert "onb-grid" in onb and "onb-card-google" in onb and "onb-card-byok" in onb
    assert 'id="onb-manual-toggle"' not in onb          # 기존 하단 텍스트 링크 제거
    assert "이미 다른 AI 키가 있어요" in onb
    assert "data-onb-provider=\"" in onb
    for pid in ("openai", "anthropic", "opengateway", "custom", "local"):
        assert f'id: "{pid}"' in onb or f'id="{pid}"' in onb, pid
    for label in ("OpenAI", "Anthropic", "OpenGateway", "직접 입력(OpenAI 호환)", "내 PC(Ollama·LM Studio)"):
        assert label in onb, label
    assert "ob.manual = true" in onb
    assert "API가 뭔가요? · 발급 가이드" in onb and "openApiHelp(ob.provider)" in onb
    css = client.get("/style.css").text
    assert ".onb-grid" in css and "grid-template-columns: repeat(2, minmax(0, 1fr))" in css


def test_settings_version_syncs_with_app_version_and_health(client, auth):
    """v0.5.8 재발 방지: 설정 › 앱 정보의 현재 버전은 하드코딩이 아니라 서버 버전과 동기화된다."""
    from broccoli import __version__
    health = client.get("/api/health").json()
    snap = client.get("/api/settings", headers=auth).json()
    assert health["version"] == __version__
    assert snap["version"] == __version__
    web = Path(__file__).resolve().parent.parent / "src" / "broccoli" / "web"
    sjs = (web / "settings.js").read_text(encoding="utf-8")
    assert "var appVer = S.version" in sjs and "H.state.server.version" in sjs
    assert 'S.version || "0.5.4"' not in sjs and 'data.current || "0.5.4"' not in sjs
    assert "현재 버전 <strong id=\"m37-upd-current\">v' + H.esc(appVer)" in sjs
    index = (web / "index.html").read_text(encoding="utf-8")
    assert 'id="app-version"' in index and '<div class="side-foot">v' not in index
    app_js = (web / "app.js").read_text(encoding="utf-8")
    assert 'getElementById("app-version")' in app_js and "body.version" in app_js


def test_probe_model_for_other_providers_keeps_old_logic():
    models = [{"id": "gpt-4o-mini"}, {"id": "gpt-4o"}]
    assert registry._probe_model_for("openai", models) == "gpt-4o-mini"
