"""M3-11: 표시 개선(S7 — 도구 이름·시각·토큰/비용) + 타이핑 지연 연출(B8) 설정·API·UI 가드."""

from __future__ import annotations

import json
import time

from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm import registry


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def test_display_and_human_delay_setting_defaults_and_validation(client, auth):
    # 기본값(키가 없을 때)은 UI 가 처리 — 서버는 저장·검증만 한다
    r = client.put("/api/settings", headers=auth, json={
        "human_delay.enabled": True, "human_delay.min_ms": 600, "human_delay.max_ms": 1800,
        "display.timestamps": True, "display.friendly_tool_labels": False, "display.show_cost": True,
    })
    assert r.status_code == 200, r.text
    s = r.json()["settings"]
    assert s["human_delay.enabled"] is True and s["human_delay.min_ms"] == 600 and s["human_delay.max_ms"] == 1800
    assert s["display.timestamps"] is True and s["display.friendly_tool_labels"] is False and s["display.show_cost"] is True

    # 타입·범위 검증
    for payload in (
        {"human_delay.enabled": "yes"},
        {"display.timestamps": 1},
        {"display.show_cost": "on"},
        {"human_delay.min_ms": -1},
        {"human_delay.max_ms": 8001},
        {"human_delay.min_ms": 3000, "human_delay.max_ms": 500},          # 최소 > 최대
        {"human_delay.min_ms": 2000},                                     # 기존 max 1800 보다 큼
        {"human_delay.max_ms": 500},                                      # 기존 min 600 보다 작음
    ):
        bad = client.put("/api/settings", headers=auth, json=payload)
        assert bad.status_code == 422, (payload, bad.status_code, bad.text)

    # 서버 정상값 유지
    snap = client.get("/api/settings", headers=auth).json()["settings"]
    assert snap["human_delay.min_ms"] == 600 and snap["human_delay.max_ms"] == 1800

    # 둘 다 함께 보내면 정상 저장
    r2 = client.put("/api/settings", headers=auth, json={"human_delay.min_ms": 1200, "human_delay.max_ms": 2000})
    assert r2.status_code == 200 and r2.json()["settings"]["human_delay.min_ms"] == 1200


def test_messages_and_run_expose_usage_and_created_at(client, settings, auth, fake_llm):
    assert client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }).status_code == 200
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, registry.cache_ref("custom"), {
            "models": [{"id": "fake/model-a", "extra": {"pricing": {"prompt": "0.0001", "completion": "0.0002"}}}],
        })
    finally:
        conn.close()

    fake_llm.script = [_plan("respond", text="완료했어요.")]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "인사"}).json()["run_id"]
    deadline = time.time() + 8
    while time.time() < deadline:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st["status"] in ("completed", "failed", "canceled"):
            break
        time.sleep(0.04)
    assert st["status"] == "completed", st
    # 실행 상태 응답에 usage (토큰·비용) — S7 답변 아래 표시용
    assert st["usage"]["prompt_tokens"] == 11 and st["usage"]["completion_tokens"] == 7
    assert st["usage"]["cost_usd"] == 0.0025 and st["usage"]["calls"] >= 1

    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assistant = [m for m in msgs if m["role"] == "assistant"][-1]
    assert assistant["created_at"]                      # 말풍선 시각 표시용
    assert assistant["usage"]["prompt_tokens"] == 11 and assistant["usage"]["cost_usd"] == 0.0025
    user = [m for m in msgs if m["role"] == "user"][-1]
    assert user["created_at"] and user["usage"] is None


def test_m311_ui_wiring_guards(client):
    chat = client.get("/chat.js").text
    for needle in ["displayCfg", "TOOL_LABELS", "파일 읽기", "폴더 보기", "명령 실행", "toolLabel(", "fmtTime",
                   "msg-time", "msg-cost", "msg-user-wrap", "fmtUsageShort", "attachRunUsage",
                   "humanDelayMs", "clearHumanPending", "humanPending", "human_delay.enabled",
                   "human_delay.min_ms", "display.timestamps", "display.friendly_tool_labels",
                   "display.show_cost"]:
        assert needle in chat, needle
    settings = client.get("/settings.js").text
    for needle in ["화면 표시", "set-display-timestamps", "set-friendly-tools", "set-display-cost",
                   "타이핑 지연 연출", "set-human-delay", "set-delay-min", "set-delay-max", "set-delay-save",
                   "human_delay.min_ms", "human_delay.max_ms", "display.timestamps", "display.show_cost"]:
        assert needle in settings, needle
    style = client.get("/style.css").text
    for sel in [".msg-time", ".msg-cost", ".msg-user-wrap", ".msg-user-wrap .bubble"]:
        assert sel in style, sel
