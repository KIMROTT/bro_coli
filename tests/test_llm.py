"""LLM 어댑터 두 종(OpenAI 호환·Anthropic) — 가짜 서버로 네트워크 없이 검증."""

from __future__ import annotations

import pytest

from fakes.fake_llm import VALID_KEY
from broccoli.llm.anthropic import AnthropicProvider
from broccoli.llm.base import ProviderError
from broccoli.llm.openai_compat import OpenAICompatProvider, error_kind_for_status


def test_error_kind_mapping_fixed():
    # 401/403 → auth, Gemini 400(키 오류 문구) → auth, 429 → rate_limit, 5xx → transient, 그 외 4xx → permanent
    assert error_kind_for_status(401, "") == "auth"
    assert error_kind_for_status(403, "") == "auth"
    gemini = '{"error":{"status":"INVALID_ARGUMENT","message":"Please pass a valid API key"}}'
    assert error_kind_for_status(400, gemini) == "auth"
    assert error_kind_for_status(400, '{"error":{"message":"bad request"}}') == "permanent"
    assert error_kind_for_status(429, "") == "rate_limit"
    assert error_kind_for_status(500, "") == "transient"
    assert error_kind_for_status(503, "") == "transient"
    assert error_kind_for_status(404, "") == "permanent"


def test_openai_compat_list_models_chat_and_stream(fake_llm):
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, VALID_KEY)
    assert [m.id for m in p.list_models()] == ["fake/model-a", "fake/model-b"]

    res = p.chat("fake/model-a", [{"role": "user", "content": "안녕"}])
    assert res.text == "안녕하세요, 저는 콜리예요."
    assert (res.prompt_tokens, res.completion_tokens) == (11, 7) and res.model == "fake/model-a"

    parts: list[str] = []
    res2 = p.chat("fake/model-a", [{"role": "user", "content": "안녕"}], stream=True, on_token=parts.append)
    assert res2.text == "안녕하세요, 저는 콜리예요." == "".join(parts)
    assert (res2.prompt_tokens, res2.completion_tokens) == (11, 7)

    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert [c["stream"] for c in calls] == [False, True]


def test_openai_compat_error_mapping_and_no_key_leak(fake_llm):
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, "sk-wrong-key-000000")
    with pytest.raises(ProviderError) as e:
        p.list_models()
    assert e.value.kind == "auth" and "API 키가 거부됐어요" in e.value.message
    assert "sk-wrong-key-000000" not in e.value.message

    fake_llm.fail = (429, '{"error":{"message":"rate limit"}}')
    with pytest.raises(ProviderError) as e2:
        p.chat("m", [{"role": "user", "content": "hi"}])
    assert e2.value.kind == "rate_limit"

    fake_llm.fail = (500, '{"error":{"message":"boom"}}')
    with pytest.raises(ProviderError) as e3:
        p.chat("m", [{"role": "user", "content": "hi"}])
    assert e3.value.kind == "transient"

    fake_llm.fail = (400, '{"error":{"status":"INVALID_ARGUMENT","message":"Please pass a valid API key"}}')
    with pytest.raises(ProviderError) as e4:
        p.chat("m", [{"role": "user", "content": "hi"}])
    assert e4.value.kind == "auth"

    fake_llm.fail = (404, '{"error":{"message":"model not found"}}')
    with pytest.raises(ProviderError) as e5:
        p.chat("m", [{"role": "user", "content": "hi"}])
    assert e5.value.kind == "permanent" and "404" in e5.value.message
    # v0.6.2 B8: 공급자 raw 응답 JSON 은 사용자 메시지에 넣지 않는다
    assert "model not found" not in e5.value.message and "{" not in e5.value.message


def test_network_error_is_transient():
    p = OpenAICompatProvider("local", "내 PC", "http://127.0.0.1:9/v1", "x", local=True)  # 아무도 듣지 않는 포트
    with pytest.raises(ProviderError) as e:
        p.list_models()
    assert e.value.kind == "transient" and "로컬 AI 서버" in e.value.message


def test_anthropic_native_chat_stream_and_system_split(fake_llm):
    p = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    assert [m.id for m in p.list_models()] == ["fake/model-a", "fake/model-b"]

    messages = [{"role": "system", "content": "시스템 지시"}, {"role": "user", "content": "안녕"}]
    res = p.chat("claude-fake", messages)
    assert res.text == "안녕하세요, 저는 콜리예요."
    assert (res.prompt_tokens, res.completion_tokens) == (13, 9)

    parts: list[str] = []
    res2 = p.chat("claude-fake", messages, stream=True, on_token=parts.append)
    assert res2.text == "".join(parts) == "안녕하세요, 저는 콜리예요."
    assert (res2.prompt_tokens, res2.completion_tokens) == (13, 9)

    bodies = [b for (m, path, b) in fake_llm.requests if path == "/v1/messages"]
    assert bodies and isinstance(bodies[0].get("system"), list)
    first = bodies[0]["system"][0]
    assert first["type"] == "text" and "시스템 지시" in first["text"]
    assert first["cache_control"] == {"type": "ephemeral"}
    assert all(m["role"] != "system" for m in bodies[0]["messages"])


def test_anthropic_error_mapping(fake_llm):
    p = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, "bad-key-00000000")
    with pytest.raises(ProviderError) as e:
        p.list_models()
    assert e.value.kind == "auth" and "Anthropic" in e.value.message
