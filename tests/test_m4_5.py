"""M4-5: 일반/개발자 모드(ui.mode·118키 분류·고급 폼) + API 입력 ? 도움말 팝업(온보딩·설정 공통)."""

from __future__ import annotations

import io
import json
import re
import sqlite3
import zipfile
from pathlib import Path

from broccoli.api import routes_settings
from broccoli.core import backup
from broccoli.llm import registry

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "broccoli" / "web"
PLAN = ROOT / "docs" / "plan-m4-5.md"

GENERAL_KEYS = {
    "llm.provider", "llm.primary_model", "soul_preset", "theme",
    "display.bell_on_complete", "display.bell_volume",
    "approval_mode", "allowed_folders", "budget.monthly_cap_krw",
    "security.redact_phone_numbers", "command_allowlist",
    "browser.enabled",  # M5-2: PC 브라우저 도우미
}
# 기존 화면에 컨트롤이 없어 M4-5 개발자 고급 값 폼으로 여는 42키 + 내부 상태(onboarding_done)
DEV_EXTRA_KEYS = {
    "agent.api_max_retries", "agent.budget_warning_ratio", "agent.clarify_timeout",
    "agent.empty_response_guard", "agent.execution_guidance", "agent.max_steps", "agent.max_verify_nudges",
    "agent.parallel_tool_call_guidance", "agent.run_budget_seconds", "agent.task_completion_guidance",
    "agent.tool_use_enforcement", "agent.verify_on_stop",
    "auxiliary.approval_judge", "auxiliary.compression", "auxiliary.reflection", "auxiliary.title",
    "compression.max_attempts", "compression.min_tail_user_messages", "compression.protect_first_n",
    "curator.archive_after_days", "curator.archive_ttl_days", "curator.backup.enabled", "curator.backup.keep",
    "curator.enabled", "curator.interval_hours", "curator.min_idle_hours", "curator.stale_after_days",
    "logging.backup_count", "logging.level", "logging.max_size_mb",
    "sessions.min_interval_hours",
    "streaming.buffer_threshold", "streaming.edit_interval", "streaming.enabled",
    "tool_loop_guardrails.hard_stop_after.exact_failure",
    "tool_loop_guardrails.hard_stop_after.idempotent_no_progress",
    "tool_loop_guardrails.hard_stop_after.same_tool_failure",
    "tool_loop_guardrails.loop_caps.max_web_searches",
    "tool_loop_guardrails.warn_after.exact_failure",
    "tool_loop_guardrails.warn_after.idempotent_no_progress",
    "tool_loop_guardrails.warn_after.same_tool_failure",
    "tool_output.max_chars", "tool_output.max_line_chars", "tool_output.max_lines",
    "onboarding_done",
}


# ── 1. ui.mode 설정 (기본 일반 모드 · 검증 · 보존 · 백업) ─────────────
def test_m45_ui_mode_default_validation_and_preserve(client, auth):
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["ui.mode"] == "simple"  # 기본값은 일반 사용자 모드
    r = client.put("/api/settings", headers=auth, json={"ui.mode": "developer", "theme": "dark", "approval_mode": "autonomy"})
    assert r.status_code == 200, r.text
    assert r.json()["settings"]["ui.mode"] == "developer"
    assert r.json()["settings"]["theme"] == "dark" and r.json()["settings"]["approval_mode"] == "yolo"  # autonomy → yolo 정규화
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["ui.mode"] == "developer"
    for bad in ("admin", "Simple", "", None, 1, True):
        r = client.put("/api/settings", headers=auth, json={"ui.mode": bad})
        assert r.status_code == 422, (bad, r.text)
    # 일반 모드로 되돌려도 다른 키 값은 그대로 보존된다
    r = client.put("/api/settings", headers=auth, json={"ui.mode": "simple"})
    assert r.status_code == 200 and r.json()["settings"]["ui.mode"] == "simple"
    assert r.json()["settings"]["theme"] == "dark" and r.json()["settings"]["approval_mode"] == "yolo"


def test_m45_setting_key_partition_is_121(client, auth):
    full = (set(routes_settings.USER_SETTING_KEYS) | set(routes_settings.LIST_SETTING_KEYS)
            | set(routes_settings.NUMBER_SETTING_KEYS) | set(routes_settings.BOOL_SETTING_KEYS))
    # v0.5.0 신규 키(동일 키 자동 폴백 체인 + OCR)는 M4-5 121키 표와 별도로 센다
    v050_keys = {"llm.auto_fallback", "llm.auto_fallback_order", "ocr.enabled", "ocr.max_pages"}
    # v0.5.4 신규 키(기본 브라우저 선택 — 일반 화면)도 121키 표와 별도로 센다
    v054_keys = {"browser.default_browser"}
    # v0.8.1 신규 키(사이드바 바로가기·PTT 음성 제어·Drive)도 M4-5 표와 별도로 센다
    v081_keys = {"ui.sidebar_shortcuts", "voice.ptt_enabled", "voice.mode", "voice.hotkey", "voice.stt_backend",
                 "voice.live_preview", "voice.confirm_danger", "voice.overlay_enabled", "voice.ai_fallback",
                 "voice.close_to_tray", "drive.enabled"}
    v082_keys = {"voice.input_device"}
    v084_keys = {"voice.local_model", "drive.fast_model"}
    # v0.9.0 신규 키(부분 인식 미리 보기 모드 · 짧은 확인음)
    v090_keys = {"voice.live_preview_partial", "voice.tts_ack_enabled"}
    # v0.9.3 신규 키(작은 알람음)
    v093_keys = {"voice.alarm_enabled"}
    assert (v050_keys <= full and v054_keys <= full and v081_keys <= full and v082_keys <= full
            and v084_keys <= full and v090_keys <= full and v093_keys <= full)
    _old = v050_keys | v054_keys | v081_keys | v082_keys | v084_keys | v090_keys | v093_keys
    assert len(full) == 144 and len(full - _old) == 122
    allk = full - _old
    assert len(allk) == 122 and "ui.mode" in allk
    detail = allk - {"ui.mode"}
    assert len(detail) == 121
    assert GENERAL_KEYS <= detail
    plan_rows = [l for l in PLAN.read_text(encoding="utf-8").splitlines() if re.match(r"^\|\s*\d+\s*\|", l)]
    assert len(plan_rows) == 121
    general_rows = [l for l in plan_rows if "**일반**" in l]
    dev_rows = [l for l in plan_rows if "| 개발자 |" in l]
    assert len(general_rows) == 12 and len(dev_rows) == 109
    plan_keys = set()
    for line in plan_rows:
        m = re.search(r"`([^`]+)`", line.split("|")[3])
        assert m, line
        plan_keys.add(m.group(1))
    assert plan_keys == detail
    assert {re.search(r"`([^`]+)`", l.split("|")[3]).group(1) for l in general_rows} == GENERAL_KEYS


def test_m45_ui_mode_is_included_in_full_backup(client, auth, settings, tmp_path):
    assert client.put("/api/settings", headers=auth, json={"ui.mode": "developer"}).status_code == 200
    buf, _manifest = backup.build_backup_bytes(settings)
    zf = zipfile.ZipFile(io.BytesIO(buf))
    db_bytes = zf.read(backup.DB_MEMBER)
    db_file = tmp_path / "backup_check.db"
    db_file.write_bytes(db_bytes)
    conn = sqlite3.connect(db_file)
    try:
        row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'ui.mode'").fetchone()
    finally:
        conn.close()
    assert row is not None and json.loads(row[0]) == "developer"


# ── 2. 설정 UI 정적 검증 (모드 토글·분류·개발자 고급 폼) ──────────────
def test_m45_settings_js_mode_wiring_and_all_dev_extra_keys(client):
    js = client.get("/settings.js").text
    for needle in [
        'id="set-dev-mode"', 'role="switch"', 'ui-mode-title', 'ui-mode-desc', 'function applyUiMode',
        'function setUiMode', 'function currentUiMode', 'body: { "ui.mode": mode }',
        'data-mode="dev"', 'function renderDevExtra', 'id="dev-extra-section"',
        'function renderSimpleSoul', 'id="simple-soul-section"', 'data-simple-soul',
        'id="ai-help-btn"', 'H.openApiHelp(def.id)', '? API 키 도움말',
    ]:
        assert needle in js, needle
    # 42개 기본 UI 없던 키 + 내부 상태를 개발자 고급 값 폼이 모두 다룬다
    for key in sorted(DEV_EXTRA_KEYS):
        assert f'key: "{key}"' in js, key
    assert len(DEV_EXTRA_KEYS) == 45
    # 일반 모드에서 숨길 영역 래퍼
    for wrap in ['id="keys-section" data-mode="dev"', 'id="mcp-section" data-mode="dev"',
                 'id="m34-section" data-mode="dev"', 'id="m37-section" data-mode="dev"',
                 'id="m37b-section" data-mode="dev"', 'class="group" data-mode="dev"']:
        assert wrap in js, wrap
    # 일반 모드 유지 항목: 알림음·테마·승인 모드·허용 폴더·백업·빠른 프롬프트
    for keep in ['id="set-bell-on"', 'seg("theme"', 'seg("approval_mode"', 'id="set-folder"',
                 'id="backup-section"', 'id="quick-commands-section"', 'id="set-phone-mask"', 'id="set-allow-list"']:
        assert keep in js, keep
    # 동작 섹션: 자주 쓰는 항목은 일반 모드로 승격, 나머지는 data-mode="dev" 로 숨긴다
    for keep_field in ['id="set-ttl"', '스킬 저장 방식', '기억 저장 방식', 'id="set-folder"']:
        assert keep_field in js, keep_field
    for promoted in ['id="set-ttl"', '스킬 저장 방식', '기억 저장 방식']:
        at = js.index(promoted)
        assert 'data-mode="dev"' not in js[max(0, at - 120):at], promoted
    for dev_field in ['id="set-display-timestamps"', 'id="set-paste-collapse"', 'id="set-human-delay"', 'id="set-allow-local"']:
        assert dev_field in js, dev_field
    assert js.count('data-mode="dev"') >= 15


def test_m45_cron_js_hides_advanced_in_simple_and_opens_in_developer():
    js = (WEB / "cron.js").read_text(encoding="utf-8")
    assert "function isDevMode()" in js and 'uiMode() === "developer"' in js
    assert 'id="cron-f-advanced" data-mode="dev"' in js
    assert 'id="cron-f-details" data-mode="dev"' in js
    assert 'class="panel cron-common" data-mode="dev"' in js
    assert "advEl.hidden = !devMode; advEl.open = devMode;" in js
    assert "detEl.hidden = !devMode; detEl.open = devMode;" in js
    assert "commonEl.hidden = !commonDev; commonEl.open = commonDev;" in js
    assert "isDevMode()" in js


# ── 3. API ? 도움말 팝업 (공통 모달·공급자별 내용) ─────────────────────
def test_m45_api_help_covers_all_providers_with_official_links_and_cautions():
    text = (WEB / "api_help.js").read_text(encoding="utf-8")
    for pid in registry.PROVIDER_ORDER:
        assert f'      {pid}: {{' in text, pid
        assert f'"{pid}"' in text
        start = text.index(f'      {pid}: {{')
        nxt = len(text)
        for other in registry.PROVIDER_ORDER:
            if other == pid:
                continue
            pos = text.find(f'      {other}: {{', start + 1)
            if pos != -1:
                nxt = min(nxt, pos)
        block = text[start:nxt]
        assert "name:" in block and "tagline:" in block and "steps:" in block and "cautions:" in block, pid
        if pid == "local":
            assert "API 키" in block and "사용료" in block and "https://ollama.com/download" in block and "https://lmstudio.ai" in block
        elif pid == "custom":
            assert "OpenAI 호환" in block and "서버 주소" in block
        else:
            assert "https://" in block and "links:" in block, pid
    assert "var TAB_ORDER = [\"gemini\", \"openai\", \"anthropic\", \"opengateway\", \"custom\", \"local\"]" in text
    for needle in [
        "API 키가 뭔가요?", "브로콜리는 무료 앱이에요", "쓴 만큼", "이 PC에만 암호화 저장", "API 키는 나만의 개인 열쇠",
        "로컬 모델은 키도 요금도 없어요", "키 발급·연결 방법", "공식 주소", "충전·한도 주의사항",
        "role=\"tablist\"", "aria-modal=\"true\"", "rel=\"noopener noreferrer\"", "data-help-copy",
        "window.Broccoli.openApiHelp = open", "window.BroccoliApiHelp",
    ]:
        assert needle in text, needle
    # 공식 주소(확인일 2026-12-16): https만 사용, 옛 외부 경로/추정 경로 없음
    urls = re.findall(r'https?://[^\s"\'<>]+', text)
    external = [u for u in urls if not u.startswith(("http://127.0.0.1", "http://localhost"))]
    assert external and all(u.startswith("https://") for u in external), [u for u in external if not u.startswith("https://")]
    for expected in ["https://platform.openai.com/api-keys", "https://platform.claude.com/keys/api-keys",
                     "https://aistudio.google.com/app/apikey", "https://opengateway.ai/",
                     "https://opengateway.ai/docs", "https://apis.opengateway.ai/v1"]:
        assert expected in text, expected
    for forbidden in ("AppData\\Local\\hermes", "AppData/Local/hermes", "~/.hermes", "HERMES_HOME"):
        assert forbidden not in text, forbidden
    # U2: 어려운 용어(DPAPI·429·revoke·rate limit)를 화면 문구에서 뺀다
    for gone in ("DPAPI", "revoke", "rate limit", "HTTP 429", "한도 초과(429)"):
        assert gone not in text, gone
    # 팝업은 네트워크 호출 없이 정적 데이터만 쓴다(외부 이동은 사용자가 링크를 눌렀을 때만)
    assert "fetch(" not in text and "XMLHttpRequest" not in text
    assert "api_key" not in text.lower()  # 키 값을 읽거나 요구하지 않는다


def test_m45_api_help_is_wired_into_onboarding_and_settings(client):
    idx = client.get("/").text
    assert '<script src="/api_help.js' in idx
    assert idx.index('src="/app.js') < idx.index('src="/api_help.js')
    onb = client.get("/onboarding.js").text
    # 온보딩은 중복 ? API 도움말 버튼을 없애고 일반 모드 안내 박스의 [친절한 설명 보기] 하나로 통일
    assert 'id="onb-api-help"' not in onb
    assert 'id="onb-api-guide-open"' in onb and "openApiHelp(ob.provider)" in onb
    settings_js = client.get("/settings.js").text
    assert 'id="ai-help-btn"' in settings_js and "openApiHelp(def.id)" in settings_js
    app_js = client.get("/app.js").text
    assert "function uiMode()" in app_js and "uiMode: uiMode" in app_js
    css = client.get("/style.css").text
    for cls in (".mode-bar", ".dev-switch", ".api-help-modal", ".api-help-tabs", ".api-help-link-row"):
        assert cls in css, cls
