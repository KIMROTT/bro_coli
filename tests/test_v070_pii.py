"""v0.7.0 A4 — 한국형 PII 마스킹·복원(외부 LLM 전송 직전 토큰화, 응답 후 로컬 복원)."""

from __future__ import annotations

import logging

from fakes.fake_llm import VALID_KEY
from broccoli.llm.anthropic import AnthropicProvider
from broccoli.llm.openai_compat import OpenAICompatProvider
from broccoli.secrets import pii
from broccoli.secrets.pii import StreamRestorer, mask_messages, mask_text, restore_text


# ── 패턴 ──────────────────────────────────────────────────
def test_rrn_hyphen_and_labeled_compact():
    masked, mapping = mask_text("주민등록번호 900101-1234567 입니다")
    assert masked == "주민등록번호 [PII_RRN_1] 입니다"
    assert mapping == {"[PII_RRN_1]": "900101-1234567"}
    assert restore_text(masked, mapping) == "주민등록번호 900101-1234567 입니다"

    # 하이픈 없는 13자리는 라벨 문맥이 있을 때만 마스킹한다
    m2, mp2 = mask_text("RRN 9001011234567")
    assert m2 == "RRN [PII_RRN_1]" and mp2["[PII_RRN_1]"] == "9001011234567"
    m3, mp3 = mask_text("일련번호 9001011234567")
    assert m3 == "일련번호 9001011234567" and mp3 == {}


def test_phone_formats():
    text = "010-1234-5678 / 01012345678 / +82 10-1234-5678 / 02-123-4567 / 031-1234-5678"
    masked, mapping = mask_text(text)
    assert masked == "[PII_PHONE_1] / [PII_PHONE_2] / [PII_PHONE_3] / [PII_PHONE_4] / [PII_PHONE_5]"
    assert mapping["[PII_PHONE_1]"] == "010-1234-5678"
    assert mapping["[PII_PHONE_2]"] == "01012345678"
    assert mapping["[PII_PHONE_3]"] == "+82 10-1234-5678"
    assert restore_text(masked, mapping) == text


def test_card_and_account():
    text = "카드 4111-1111-1111-1111 계좌 110-123-456789"
    masked, mapping = mask_text(text)
    assert masked == "카드 [PII_CARD_1] 계좌 [PII_ACCOUNT_1]"
    assert mapping == {"[PII_CARD_1]": "4111-1111-1111-1111", "[PII_ACCOUNT_1]": "110-123-456789"}
    assert restore_text(masked, mapping) == text

    # 계좌번호는 문맥 없이도 하이픈 형식이면 마스킹
    m2, mp2 = mask_text("110-123-456789")
    assert m2 == "[PII_ACCOUNT_1]" and mp2["[PII_ACCOUNT_1]"] == "110-123-456789"

    # 붙여쓴 카드·계좌는 라벨 문맥일 때만
    m3, mp3 = mask_text("카드번호 4111111111111111")
    assert m3 == "카드번호 [PII_CARD_1]" and mp3["[PII_CARD_1]"] == "4111111111111111"
    m4, mp4 = mask_text("계좌번호: 110123456789")
    assert m4 == "계좌번호: [PII_ACCOUNT_1]" and mp4["[PII_ACCOUNT_1]"] == "110123456789"


def test_non_pii_numbers_untouched():
    text = "날짜 2026-12-19 금액 53,111,513원 1,234,000원 버전 0.6.4 제2026-1호 010 파일 123456"
    masked, mapping = mask_text(text)
    assert masked == text
    assert mapping == {}


def test_multiple_same_kind_increments_and_restores_exactly():
    text = "010-1111-2222 와 010-3333-4444, 주민 900101-1234567 와 910202-2345678"
    masked, mapping = mask_text(text)
    assert masked == "[PII_PHONE_1] 와 [PII_PHONE_2], 주민 [PII_RRN_1] 와 [PII_RRN_2]"
    assert restore_text(masked, mapping) == text


# ── 메시지 마스킹 ─────────────────────────────────────────
def test_mask_messages_deep_copy_parts_and_roles():
    messages = [
        {"role": "system", "content": "고객 전화 010-1234-5678 [KEY]"},
        {"role": "user", "content": [{"type": "text", "text": "내 계좌 110-123-456789"},
                                      {"type": "image", "mime": "image/png", "data": "AAAA"}]},
        {"role": "user", "content": "다시 010-9999-8888"},
        {"role": "tool", "content": [{"type": "text", "text": "카드 4111-1111-1111-1111"}]},
        {"role": "assistant", "content": "", "extra": {"text": "주민 900101-1234567"}},
    ]
    import copy

    original = copy.deepcopy(messages)
    masked, mapping = mask_messages(messages)

    # 원본 불변
    assert messages == original
    assert masked is not messages

    assert masked[0]["content"] == "고객 전화 [PII_PHONE_1] [KEY]"
    assert masked[1]["content"][0]["text"] == "내 계좌 [PII_ACCOUNT_1]"
    assert masked[1]["content"][1] == {"type": "image", "mime": "image/png", "data": "AAAA"}
    assert masked[2]["content"] == "다시 [PII_PHONE_2]"
    assert masked[3]["content"][0]["text"] == "카드 [PII_CARD_1]"
    assert masked[4]["extra"]["text"] == "주민 [PII_RRN_1]"
    assert mapping == {
        "[PII_PHONE_1]": "010-1234-5678",
        "[PII_ACCOUNT_1]": "110-123-456789",
        "[PII_PHONE_2]": "010-9999-8888",
        "[PII_CARD_1]": "4111-1111-1111-1111",
        "[PII_RRN_1]": "900101-1234567",
    }


# ── 스트림 복원기 ─────────────────────────────────────────
def test_stream_restorer_split_tokens_and_flush():
    mapping = {"[PII_PHONE_1]": "010-1234-5678"}
    restorer = StreamRestorer(mapping)
    chunks = ["연락처는 ", "[PI", "I_PHO", "NE_1", "] 입니다", " [PII_PHONE_1"]
    out = "".join(restorer.feed(chunk) for chunk in chunks)
    out += restorer.flush()
    assert out == "연락처는 010-1234-5678 입니다 [PII_PHONE_1"

    # 매핑이 없으면 그대로 통과
    passthrough = StreamRestorer({})
    assert passthrough.feed("[PII_PHONE_1]") == "[PII_PHONE_1]"
    assert passthrough.flush() == ""


# ── 공급자 통합 ───────────────────────────────────────────
def test_openai_compat_masks_request_and_restores_response(fake_llm):
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, VALID_KEY)
    messages = [
        {"role": "system", "content": "고객 전화 010-1234-5678 건 안내"},
        {"role": "user", "content": "주민번호 900101-1234567, 계좌 110-123-456789 확인해줘"},
    ]
    fake_llm.script = ["[PII_PHONE_1] 로 연락드릴게요. [PII_RRN_1] / [PII_ACCOUNT_1]"]
    res = p.chat("fake/model-a", messages)

    assert res.text == "010-1234-5678 로 연락드릴게요. 900101-1234567 / 110-123-456789"
    body = [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"][-1]
    sent = str(body)
    for raw in ("010-1234-5678", "900101-1234567", "110-123-456789"):
        assert raw not in sent
    assert "[PII_PHONE_1]" in sent and "[PII_RRN_1]" in sent and "[PII_ACCOUNT_1]" in sent
    # 원본 메시지는 그대로
    assert messages[1]["content"] == "주민번호 900101-1234567, 계좌 110-123-456789 확인해줘"


def test_openai_compat_stream_restores_split_tokens(fake_llm):
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, VALID_KEY)
    messages = [{"role": "user", "content": "내 번호 010-1234-5678"}]
    # fake_llm 은 script 를 4글자씩 잘라 스트리밍하므로 토큰이 여러 청크로 쪼개진다
    fake_llm.script = ["번호는 [PII_PHONE_1] 입니다"]
    parts: list[str] = []
    res = p.chat("fake/model-a", messages, stream=True, on_token=parts.append)

    restored = "번호는 010-1234-5678 입니다"
    assert res.text == restored
    assert "".join(parts) == restored
    body = [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"][-1]
    assert "010-1234-5678" not in str(body)
    assert "[PII_PHONE_1]" in str(body)


def test_anthropic_masks_system_and_restores(fake_llm):
    p = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    marker = "\n\n## 참고 정보\n"
    messages = [
        {"role": "system", "content": "고객 전화 010-1234-5678 안내" + marker + "계좌 110-123-456789 참고"},
        {"role": "user", "content": [{"type": "text", "text": "카드 4111-1111-1111-1111 확인"}]},
    ]
    fake_llm.script = ["[PII_CARD_1] 확인됨, [PII_ACCOUNT_1]"]
    res = p.chat("claude-fake", messages)
    assert res.text == "4111-1111-1111-1111 확인됨, 110-123-456789"

    body = [b for (_m, path, b) in fake_llm.requests if path == "/v1/messages"][-1]
    sent = str(body)
    for raw in ("010-1234-5678", "110-123-456789", "4111-1111-1111-1111"):
        assert raw not in sent
    assert "[PII_PHONE_1]" in sent and "[PII_ACCOUNT_1]" in sent and "[PII_CARD_1]" in sent
    # 시스템 블록의 cache_control 표식 유지
    assert isinstance(body["system"], list)
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}

    fake_llm.script = ["카드 [PII_CARD_1] 확인"]
    parts: list[str] = []
    res2 = p.chat("claude-fake", messages, stream=True, on_token=parts.append)
    assert res2.text == "카드 4111-1111-1111-1111 확인"
    assert "".join(parts) == res2.text
    body2 = [b for (_m, path, b) in fake_llm.requests if path == "/v1/messages"][-1]
    assert "4111-1111-1111-1111" not in str(body2)


def test_mapping_not_persisted_or_logged(fake_llm, tmp_path, caplog):
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, VALID_KEY)
    fake_llm.script = ["[PII_PHONE_1] 확인"]
    caplog.set_level(logging.DEBUG)
    res = p.chat("fake/model-a", [{"role": "user", "content": "전화 010-1234-5678"}])
    assert res.text == "010-1234-5678 확인"

    # 로그·예외·전역 어디에도 원문 매핑이 남지 않는다
    assert "010-1234-5678" not in caplog.text
    assert list(tmp_path.iterdir()) == []
    for name, value in vars(pii).items():
        if name.startswith("__"):
            continue
        assert "010-1234-5678" not in repr(value), name
