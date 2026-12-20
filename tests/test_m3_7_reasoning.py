"""M3-7 추론 강도 — 6단계 레벨 매핑 · Anthropic thinking · OpenAI reasoning_effort · 자동 강하/생략 · runner 연동."""

from __future__ import annotations

import json

from broccoli.core import prompts
from broccoli.db.connection import connect
from broccoli.llm import reasoning
from broccoli.llm.anthropic import AnthropicProvider
from broccoli.llm.base import ChatResult, estimate_content_tokens, estimate_messages_tokens
from broccoli.llm.openai_compat import OpenAICompatProvider
from broccoli.llm import registry
from fakes.fake_llm import VALID_KEY
from m37_helpers import db_rows, plan, post_message, setup_provider, wait_run


def test_levels_labels_and_normalize():
    assert reasoning.LEVELS == ("auto", "low", "medium", "high", "ultra", "max")
    assert [reasoning.label(lv) for lv in reasoning.LEVELS] == ["자동", "낮음", "보통", "높음", "울트라", "맥스"]
    assert reasoning.normalize("high") == "high"
    assert reasoning.normalize("nope") == "auto"
    assert reasoning.normalize(None) == "auto"
    assert reasoning.ladder("auto") == []
    assert reasoning.ladder("high") == ["high", "medium"]
    assert reasoning.ladder("max") == ["max", "ultra"]
    assert reasoning.ladder("ultra") == ["ultra", "high"]


def test_apply_openai_mapping_all_levels():
    expected = {"low": "low", "medium": "medium", "high": "high", "ultra": "xhigh", "max": "max"}
    for lv, value in expected.items():
        body = {}
        assert reasoning.apply_openai(body, lv) == value
        assert body["reasoning_effort"] == value
    body = {}
    assert reasoning.apply_openai(body, "auto") is None
    assert body == {}


def test_apply_anthropic_budget_and_max_tokens():
    budgets = {"low": 1024, "medium": 2048, "high": 4096, "ultra": 8192, "max": 16384}
    for lv, budget in budgets.items():
        body = {"max_tokens": 1024}
        assert reasoning.apply_anthropic(body, lv, 1024) == budget
        assert body["thinking"] == {"type": "enabled", "budget_tokens": budget}
        assert body["max_tokens"] == budget + reasoning.ANTHROPIC_MAX_TOKENS_PAD
    body = {"max_tokens": 1024}
    assert reasoning.apply_anthropic(body, "auto", 1024) is None
    assert "thinking" not in body and body["max_tokens"] == 1024


def test_supports_hint_by_model_name():
    assert reasoning.supports_hint("opengateway", "anthropic/claude-sonnet-5") is True
    assert reasoning.supports_hint("anthropic", "claude-3-5-sonnet") is False
    assert reasoning.supports_hint("openai", "gpt-5-nano") is True
    assert reasoning.supports_hint("openai", "gpt-4.1-mini") is False
    assert reasoning.supports_hint("opengateway", "deepseek/deepseek-r1") is True
    assert reasoning.supports_hint("opengateway", "google/gemini-2.5-flash") is True
    assert reasoning.supports_hint("custom", "fake/model-a") is None


def test_openai_adapter_sends_reasoning_effort_and_auto_omits(fake_llm):
    fake_llm.reply_chunks = ["{\"action\":\"respond\",\"text\":\"ok\"}"]
    provider = OpenAICompatProvider("custom", "가짜", fake_llm.openai_base, VALID_KEY)
    result = provider.chat("fake/model-a", [{"role": "user", "content": "안녕"}], reasoning="high")
    assert isinstance(result, ChatResult) and result.reasoning_dropped is False
    body = [r for r in fake_llm.requests if r[0] == "POST"][-1][2]
    assert body["reasoning_effort"] == "high"
    provider.chat("fake/model-a", [{"role": "user", "content": "안녕"}], reasoning="auto")
    body = [r for r in fake_llm.requests if r[0] == "POST"][-1][2]
    assert "reasoning_effort" not in body


def test_openai_adapter_downgrades_once_on_param_error(fake_llm):
    fake_llm.fail_next = [(400, json.dumps({"error": {"message": "Unsupported reasoning_effort value: xhigh"}}))]
    provider = OpenAICompatProvider("custom", "가짜", fake_llm.openai_base, VALID_KEY)
    result = provider.chat("fake/model-a", [{"role": "user", "content": "안녕"}], reasoning="ultra")
    assert result.reasoning_dropped is True
    assert "낮춰 실행했어요" in result.notice and "울트라" in result.notice and "높음" in result.notice
    posts = [r[2] for r in fake_llm.requests if r[0] == "POST"]
    assert [p.get("reasoning_effort") for p in posts] == ["xhigh", "high"]


def test_openai_adapter_drops_reasoning_after_two_param_errors(fake_llm):
    fake_llm.fail_next = [(400, json.dumps({"error": {"message": "unknown field reasoning_effort"}})),
                          (400, json.dumps({"error": {"message": "unknown field reasoning_effort"}}))]
    provider = OpenAICompatProvider("custom", "가짜", fake_llm.openai_base, VALID_KEY)
    result = provider.chat("fake/model-a", [{"role": "user", "content": "안녕"}], reasoning="max")
    assert result.reasoning_dropped is True
    assert "자동으로 생략했어요" in result.notice
    posts = [r[2] for r in fake_llm.requests if r[0] == "POST"]
    assert [p.get("reasoning_effort") for p in posts] == ["max", "xhigh", None]


def test_openai_adapter_does_not_retry_unrelated_400(fake_llm):
    fake_llm.fail_next = [(400, json.dumps({"error": {"message": "model not found"}}))]
    provider = OpenAICompatProvider("custom", "가짜", fake_llm.openai_base, VALID_KEY)
    try:
        provider.chat("fake/model-a", [{"role": "user", "content": "안녕"}], reasoning="high")
        raise AssertionError("400 이 올라와야 한다")
    except Exception as exc:  # ProviderError
        assert "400" in str(exc)
    posts = [r[2] for r in fake_llm.requests if r[0] == "POST"]
    assert len(posts) == 1


def test_anthropic_adapter_sends_thinking_budget(fake_llm):
    fake_llm.reply_chunks = ["thinking done"]
    provider = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    result = provider.chat("claude-sonnet-5", [{"role": "user", "content": "안녕"}], reasoning="high")
    assert result.text == "thinking done"
    body = [r for r in fake_llm.requests if r[0] == "POST"][-1][2]
    assert body["thinking"] == {"type": "enabled", "budget_tokens": 4096}
    assert body["max_tokens"] >= 4096 + reasoning.ANTHROPIC_MAX_TOKENS_PAD
    provider.chat("claude-sonnet-5", [{"role": "user", "content": "안녕"}], reasoning="auto")
    body = [r for r in fake_llm.requests if r[0] == "POST"][-1][2]
    from broccoli.llm import anthropic as anthropic_mod
    assert "thinking" not in body and body["max_tokens"] == anthropic_mod.DEFAULT_MAX_TOKENS == 8192


def test_anthropic_adapter_drops_thinking_on_param_errors(fake_llm):
    fake_llm.fail_next = [(400, json.dumps({"error": {"message": "thinking is not supported for this model"}})),
                          (400, json.dumps({"error": {"message": "thinking is not supported for this model"}}))]
    provider = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    result = provider.chat("claude-3-5-sonnet", [{"role": "user", "content": "안녕"}], reasoning="high")
    assert result.reasoning_dropped is True and "생략" in result.notice
    posts = [r[2] for r in fake_llm.requests if r[0] == "POST"]
    assert [p.get("thinking", {}).get("budget_tokens") for p in posts] == [4096, 2048, None]


def test_content_parts_token_estimate():
    parts = [{"type": "text", "text": "가" * 30}, {"type": "image", "mime": "image/png", "data": "AAAA"}]
    assert estimate_content_tokens(parts) == 10 + 1100
    assert estimate_messages_tokens([{"role": "user", "content": "abc"}]) == 1
    assert estimate_messages_tokens([{"role": "user", "content": parts}]) == 1110


def test_runner_passes_reasoning_level_to_provider_and_stores_it(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("respond", text="완료")]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = post_message(client, auth, sid, content="추론 테스트", reasoning="high")
    assert r.status_code == 200, r.text
    status = wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "completed", status
    posts = [req[2] for req in fake_llm.requests if req[0] == "POST" and req[1] == "/v1/chat/completions"]
    assert posts[-1]["reasoning_effort"] == "high"
    run = db_rows(settings, "SELECT reasoning_level, goal_mode FROM runs WHERE id = ?", (r.json()["run_id"],))[0]
    assert run["reasoning_level"] == "high" and run["goal_mode"] == 0
    # 응답 body reasoning 이 잘못되면 422
    bad = post_message(client, auth, sid, content="x", reasoning="turbo")
    assert bad.status_code == 422
    assert "추론 강도" in bad.json()["error"]["message"]


def test_runner_drops_unsupported_reasoning_and_remembers_model(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.fail_next = [(400, json.dumps({"error": {"message": "unknown field reasoning_effort"}})),
                          (400, json.dumps({"error": {"message": "unknown field reasoning_effort"}}))]
    fake_llm.script = [plan("respond", text="생략하고 완료")]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = post_message(client, auth, sid, content="추론 실패 테스트", reasoning="max")
    status = wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "completed", status
    notices = [json.loads(e["payload_json"])["text"] for e in
               db_rows(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'notice'", (r.json()["run_id"],))]
    assert any("자동으로 생략했어요" in text for text in notices), notices
    conn = connect(settings.db_path)
    try:
        assert "custom/fake/model-a" in registry.reasoning_unsupported_models(conn)
    finally:
        conn.close()
    # 두 번째 메시지 — 이미 지원 안 됨으로 기억했으므로 파라미터 없이 바로 호출(400 재시도 없음)
    before = len([req for req in fake_llm.requests if req[0] == "POST"])
    fake_llm.script = [plan("respond", text="두 번째")]
    r2 = post_message(client, auth, sid, content="다시", reasoning="max")
    status2 = wait_run(client, auth, r2.json()["run_id"])
    assert status2["status"] == "completed", status2
    new_posts = [req[2] for req in fake_llm.requests if req[0] == "POST"][before:]
    assert len(new_posts) == 1 and "reasoning_effort" not in new_posts[0]


def test_composer_reasoning_support_reflects_model_and_cache(client, auth, settings):
    setup_provider(client, auth, None or type("F", (), {"openai_base": "http://127.0.0.1:9/v1"})()) if False else None
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "opengateway",
        "llm.primary_model": {"provider": "opengateway", "model": "anthropic/claude-sonnet-5"},
        "llm.reasoning_level": "high",
    })
    assert r.status_code == 200, r.text
    comp = r.json()["composer"]["reasoning"]
    assert comp["level"] == "high" and comp["support"] == "supported"
    conn = connect(settings.db_path)
    try:
        registry.mark_reasoning_unsupported(conn, "opengateway", "anthropic/claude-sonnet-5")
    finally:
        conn.close()
    comp2 = client.get("/api/settings", headers=auth).json()["composer"]["reasoning"]
    assert comp2["support"] == "unsupported" and "생략" in comp2["note"]
    # 모델 이름 힌트로 미지원 판단(gpt-4 계열)
    r3 = client.put("/api/settings", headers=auth, json={"llm.primary_model": {"provider": "opengateway", "model": "openai/gpt-4.1-mini"}})
    assert r3.json()["composer"]["reasoning"]["support"] == "unsupported"
    # enum 검증
    bad = client.put("/api/settings", headers=auth, json={"llm.reasoning_level": "turbo"})
    assert bad.status_code == 422
    ok = client.put("/api/settings", headers=auth, json={"llm.reasoning_level": "auto"})
    assert ok.status_code == 200 and ok.json()["composer"]["reasoning"]["level"] == "auto"


def test_prompt_image_guide_only_when_images():
    with_img = prompts.build_system_prompt(has_images=True)
    without = prompts.build_system_prompt()
    assert "## 첨부 이미지·파일" in with_img and "fs_read 같은 도구를 부르지 않는다" in with_img
    assert "## 첨부 이미지·파일" not in without
    note = prompts.goal_mode_note(remaining_turns=7, remaining_minutes=12, used_pct=12.5, cap_krw=10000,
                                  max_turns=20, max_minutes=30)
    assert "## 자율 목표 모드" in note and "남은 턴: 7/20" in note and "12.5%" in note and "₩10,000" in note
