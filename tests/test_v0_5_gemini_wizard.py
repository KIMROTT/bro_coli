"""v0.5.0 — Google Gemini 무료 키 1분 시작 마법사 · 429 안내 · 클립보드/외부 열기 브리지."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fakes.fake_llm import VALID_KEY
from broccoli import app as app_module
from broccoli.app import _WindowApi, _url_allowed_for_open, extract_gemini_key
from broccoli.core import runner
from broccoli.db.connection import connect
from broccoli.llm import registry
from broccoli.secrets.vault import Vault

GEMINI_KEY = "AIza" + "A" * 35      # AI Studio 키 형식(39자)
HINT = "무료 호출 한도에 잠시 도달했어요. 약 1분 뒤 다시 시도하거나 설정에서 다른 키를 연결할 수 있어요."
WEB = Path(__file__).resolve().parent.parent / "src" / "broccoli" / "web"
TERMINAL = ("completed", "failed", "canceled")


def _wait(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in TERMINAL:
            return status
        time.sleep(0.03)
    return status


def _point_gemini_to_fake(client, auth, fake_llm):
    r = client.put("/api/settings", headers=auth, json={"providers.gemini.base_url": fake_llm.openai_base})
    assert r.status_code == 200, r.text


# ── 1. 공급자 순서 · 추천 배지 · 마법사 UI ─────────────────────────────
def test_gemini_is_first_provider(client, auth):
    body = client.get("/api/settings", headers=auth).json()
    ids = [p["id"] for p in body["providers"]]
    assert ids[0] == "gemini"
    assert ids == ["gemini", "anthropic", "openai", "opengateway", "custom", "local"]   # 기존 공급자는 그대로 선택 가능
    assert registry.PROVIDER_ORDER[0] == "gemini"


def test_ui_has_gemini_badges_and_wizard_assets(client):
    onb = client.get("/onboarding.js").text
    settings_js = client.get("/settings.js").text
    # 추천 배지·문구는 온보딩(Google 무료 시작 카드)과 설정 › AI 연결 양쪽에 있다
    for text in (onb, settings_js):
        assert "처음이면 이걸 추천해요" in text
        assert "카드 없이 무료 · 1분 완료" in text
        assert "provider-badge recommended" in text
    assert "Google 계정으로 무료 시작" in onb and "BroccoliGeminiWizard.open" in onb
    assert "Google Gemini로 1분 시작" in settings_js
    assert 'llm.provider"] || "gemini"' in settings_js
    wiz = client.get("/gemini_wizard.js").text
    assert "https://aistudio.google.com/apikey" in wiz
    assert "/api/providers/gemini/quick-setup" in wiz
    assert "Google AI Studio 열기" in wiz
    assert "구글 계정으로 로그인" in wiz and "[API 키 만들기] 클릭" in wiz and "[Copy key]" in wiz   # v0.5.8: 상세 창 전체 복사
    assert "clipboard_watch_start" in wiz and "clipboard_probe" in wiz and "clipboard_watch_stop" in wiz
    assert "이미 키가 있어요" in wiz and "직접 붙여넣기" in wiz
    assert "AIza[0-9A-Za-z_\\-]{35}" in wiz
    # 마법사가 열려 있는 동안에만 폴링하고, 닫을 때 감지를 멈춘다
    assert "pagehide" in wiz and "stopWatch" in wiz
    idx = client.get("/").text
    assert '<script src="/gemini_wizard.js' in idx
    assert idx.index('src="/gemini_wizard.js') < idx.index('src="/app.js')


# ── 2. 기본 Gemini 모델 자동 선택 규칙 ──────────────────────────────────
def test_pick_gemini_models_prefers_latest_flash_and_flash_lite():
    models = [
        {"id": "models/gemini-2.5-pro"},
        {"id": "gemini-2.5-flash"},
        {"id": "gemini-2.5-flash-lite"},
        {"id": "gemini-2.0-flash"},
        {"id": "gemini-2.0-flash-lite"},
        {"id": "gemini-2.5-flash-preview-05-20"},
        {"id": "gemini-2.5-flash-thinking-exp"},
        {"id": "text-embedding-004"},
    ]
    assert registry.pick_gemini_models(models) == {
        "primary": "gemini-2.5-flash", "aux": "gemini-2.5-flash-lite"}
    # 퇴역 표시는 제외하고 다음 후보
    picked = registry.pick_gemini_models([
        {"id": "gemini-3.0-flash", "extra": {"status": "retired"}},
        {"id": "gemini-2.5-flash"},
        {"id": "gemini-2.5-flash-lite"},
    ])
    assert picked == {"primary": "gemini-2.5-flash", "aux": "gemini-2.5-flash-lite"}
    # flash-lite 가 없으면 보조는 메인과 같게
    assert registry.pick_gemini_models([{"id": "gemini-2.5-flash"}]) == {
        "primary": "gemini-2.5-flash", "aux": "gemini-2.5-flash"}
    # flash 계열이 없으면 남는 채팅 모델 중 하나
    assert registry.pick_gemini_models([{"id": "gemini-2.5-pro"}])["primary"] == "gemini-2.5-pro"
    # 목록이 비면 최후 상수
    assert registry.pick_gemini_models([]) == {
        "primary": registry.GEMINI_FALLBACK_MODELS[0], "aux": registry.GEMINI_FALLBACK_MODELS[1]}


# ── 3. 1분 시작 원스텝 API ──────────────────────────────────────────────
def test_gemini_quick_setup_saves_key_sets_models_and_hides_key(client, auth, fake_llm, settings):
    fake_llm.models = ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite", "text-embedding-004"]
    _point_gemini_to_fake(client, auth, fake_llm)
    r = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": VALID_KEY})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["kind"] == "ok"
    assert body["primary"] == {"provider": "gemini", "model": "gemini-2.5-flash"}
    assert body["aux"] == {"provider": "gemini", "model": "gemini-2.5-flash-lite"}
    assert body["last4"] == VALID_KEY[-4:]
    assert VALID_KEY not in json.dumps(body)        # 키 원문은 응답에 없다

    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["llm.provider"] == "gemini"
    assert snap["settings"]["llm.primary_model"] == body["primary"]
    assert snap["settings"]["llm.aux_model"] == body["aux"]
    gem = [p for p in snap["providers"] if p["id"] == "gemini"][0]
    assert gem["has_key"] is True and gem["last4"] == VALID_KEY[-4:]
    assert VALID_KEY not in json.dumps(snap)

    # DPAPI 금고에만 암호문으로 저장
    vault = Vault(settings.data_dir / "vault.dat")
    assert vault.has("provider.gemini.api_key")
    assert VALID_KEY.encode() not in (settings.data_dir / "vault.dat").read_bytes()

    # 모델 캐시도 갱신돼 이후 폴백 체인이 바로 동작한다
    conn = connect(settings.db_path)
    try:
        cache = client.get("/api/providers/gemini/models", headers=auth).json()
        assert cache["cached"] is True
        ids = [m["id"] for m in cache["models"]]
        assert "gemini-2.5-flash" in ids
    finally:
        conn.close()


def test_gemini_quick_setup_auth_failure_leaves_vault_and_settings_untouched(client, auth, fake_llm, settings):
    _point_gemini_to_fake(client, auth, fake_llm)
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": "wrong-key-0000"}).json()
    assert body["ok"] is False and body["kind"] == "auth"
    assert "API 키를 확인하지 못했어요" in body["message"]
    vault = Vault(settings.data_dir / "vault.dat")
    assert not vault.has("provider.gemini.api_key")
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"].get("llm.primary_model") in (None, "", {})
    assert snap["settings"].get("llm.provider") != "gemini"

    short = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": "abc"}).json()
    assert short["ok"] is False and "짧" in short["message"]


def test_gemini_quick_setup_429_and_test_endpoint_use_friendly_message(client, auth, fake_llm, settings):
    _point_gemini_to_fake(client, auth, fake_llm)
    fake_llm.fail = (429, '{"error":{"message":"RESOURCE_EXHAUSTED: quota exceeded"}}')
    body = client.post("/api/providers/gemini/quick-setup", headers=auth, json={"api_key": VALID_KEY}).json()
    assert body["ok"] is False and body["kind"] == "rate_limit"
    assert body["message"] == HINT
    assert "RESOURCE_EXHAUSTED" not in body["message"]        # 날것의 에러를 보여 주지 않는다
    assert not Vault(settings.data_dir / "vault.dat").has("provider.gemini.api_key")

    client.post("/api/providers/gemini/key", headers=auth, json={"api_key": VALID_KEY})
    t = client.post("/api/providers/gemini/test", headers=auth).json()
    assert t["ok"] is False and t["kind"] == "rate_limit" and t["message"] == HINT
    assert registry.RATE_LIMIT_HINT == HINT


def test_chat_429_without_fallback_shows_friendly_message(client, auth, fake_llm, monkeypatch):
    monkeypatch.setattr(runner, "RETRY_DELAYS", (0.0, 0.0))
    client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "agent.api_max_retries": 0,
    })
    fake_llm.fail = (429, '{"error":{"message":"RESOURCE_EXHAUSTED"}}')
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "안녕"}).json()["run_id"]
    status = _wait(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "rate_limit"
    assert status["error"] == HINT


# ── 4. 키 형식 · 클립보드 브리지 · 외부 열기 브리지 ──────────────────────
def test_extract_gemini_key_accepts_only_single_aiza_key():
    assert len(GEMINI_KEY) == 39
    assert extract_gemini_key(GEMINI_KEY) == GEMINI_KEY
    assert extract_gemini_key("  " + GEMINI_KEY + "\n") == GEMINI_KEY
    assert extract_gemini_key("AIza" + "A" * 34) == ""            # 38자
    assert extract_gemini_key(GEMINI_KEY + "Z") == ""             # 40자
    assert extract_gemini_key("hello world") == ""
    assert extract_gemini_key("복사한 키: " + GEMINI_KEY) == ""   # 키 하나로만 이뤄진 경우만
    assert extract_gemini_key("AIza" + "!" * 35) == ""
    assert extract_gemini_key("") == ""


def test_clipboard_bridge_detects_only_while_wizard_open(monkeypatch):
    box = {"text": "다른 클립보드 내용 — 저장하면 안 됨"}
    monkeypatch.setattr(app_module, "_read_windows_clipboard", lambda: box["text"])
    api = _WindowApi()

    # 시작 전에는 활성 세션이 아니므로 아무것도 돌려주지 않는다
    assert api.clipboard_probe("sess-1") == {"found": False, "active": False}
    assert api.clipboard_watch_start("sess-1") == {"ok": True}
    # 일반 텍스트는 found False — 원문은 응답·내부 상태 어디에도 남지 않는다
    res = api.clipboard_probe("sess-1")
    assert res == {"found": False, "active": True}
    assert "다른 클립보드 내용" not in json.dumps(res)
    assert "다른 클립보드 내용" not in json.dumps(api.__dict__, default=str)
    # 다른 세션 id 로는 읽지 않는다
    assert api.clipboard_probe("sess-2") == {"found": False, "active": False}

    box["text"] = GEMINI_KEY
    res2 = api.clipboard_probe("sess-1")
    assert res2 == {"found": True, "active": True, "key": GEMINI_KEY}
    # 중단하면 즉시 감지 중단
    api.clipboard_watch_stop("sess-1")
    assert api.clipboard_probe("sess-1") == {"found": False, "active": False}

    # TTL(10초) 지나면 자동 종료
    api.clipboard_watch_start("sess-3")
    api._clip_until = 0.0
    assert api.clipboard_probe("sess-3") == {"found": False, "active": False}


def test_open_url_bridge_allows_only_ai_studio(monkeypatch):
    opened = []
    monkeypatch.setattr(app_module.webbrowser, "open", lambda url: opened.append(url) or True)
    assert _url_allowed_for_open("https://aistudio.google.com/apikey")
    assert _url_allowed_for_open("https://aistudio.google.com/app/apikey")
    assert not _url_allowed_for_open("https://example.com/")
    assert not _url_allowed_for_open("javascript:alert(1)")
    assert not _url_allowed_for_open("http://aistudio.google.com/apikey")
    assert not _url_allowed_for_open("https://aistudio.google.com/apikey https://evil.example")
    api = _WindowApi()
    assert api.open_url("https://evil.example/") == {"ok": False}
    assert api.open_url("https://aistudio.google.com/apikey") == {"ok": True}
    for _ in range(100):
        if opened:
            break
        time.sleep(0.01)
    assert opened == ["https://aistudio.google.com/apikey"]
