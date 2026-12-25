"""LLM 공급자 공통 인터페이스(§4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

# 오류 분류(§4.1 고정 매핑): transient | rate_limit | auth | permanent | policy
ERROR_KINDS = ("transient", "rate_limit", "auth", "permanent", "policy")


class ProviderError(Exception):
    """공급자 호출 오류. kind 로 재시도·폴백·인계를 결정한다.

    v0.6.2 B8: 사용자·로그에 보이는 message 에는 공급자 raw 응답을 넣지 않고,
    내부 판정(추론 파라미터·이미지 미지원 감지)용 원문은 detail 에만 둔다.
    """

    def __init__(self, message: str, kind: str = "permanent", status: int | None = None,
                 retry_after: float | None = None, detail: str = ""):
        super().__init__(message)
        self.message = message
        self.kind = kind if kind in ERROR_KINDS else "permanent"
        self.status = status
        self.retry_after = retry_after
        self.detail = detail or ""

    def __str__(self) -> str:
        return self.message


# 이미지 1장의 토큰 어림 — 실제 과금은 공급자 usage 를 따른다(추정·예산 계산용).
IMAGE_TOKEN_ESTIMATE = 1100
# v0.5.5: 시스템 프롬프트의 정적 영역(캐시 대상)과 동적 영역(매 스텝 변화)을 가르는 표식.
# prompts.build_system_prompt 가 정적 영역 뒤에 이 표식을 넣고, Anthropic 어댑터가 이 지점에서
# system 블록을 둘로 나눠 정적 블록에만 cache_control(ephemeral)을 붙인다.
# v0.6.4: 동적 꼬리(장기 기억·조건부 규칙·관련 스킬 후보·대화 요약 등)의 첫 제목으로 자연스럽게 읽히도록 바꿈.
SYSTEM_DYNAMIC_MARKER = "\n\n## 참고 정보\n"


def split_system_blocks(system: str) -> list[dict]:
    """시스템 문자열 → Anthropic system 블록 배열. 정적 영역에만 cache_control 을 붙인다."""
    text = str(system or "")
    if not text:
        return []
    index = text.rfind(SYSTEM_DYNAMIC_MARKER)
    if index > 0:
        static_part = text[:index]
        dynamic_part = text[index + 2:]  # 앞의 "\\n\\n" 제거
        blocks: list[dict] = []
        if static_part.strip():
            blocks.append({"type": "text", "text": static_part,
                           "cache_control": {"type": "ephemeral"}})
        if dynamic_part.strip():
            blocks.append({"type": "text", "text": dynamic_part})
        return blocks
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


@dataclass
class ChatResult:
    text: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""
    # M3-7: 추론 강도 파라미터를 낮추거나 생략했을 때 사용자에게 알릴 문구
    notice: str = ""
    reasoning_dropped: bool = False
    # v0.5.5: 프롬프트 캐시 계측(Anthropic usage 의 cache_read_input_tokens / cache_creation_input_tokens)
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    # v0.8.4: 빈 응답 원인 진단용 — 공급자가 준 종료 사유·응답 길이·HTTP 상태
    finish_reason: str = ""
    response_chars: int = 0
    http_status: int = 0

    def __post_init__(self) -> None:
        if not self.response_chars:
            self.response_chars = len(self.text or "")


@dataclass
class ModelInfo:
    id: str
    extra: dict = field(default_factory=dict)


class Provider:
    """공급자 어댑터의 약속. 대화는 messages=[{role, content}] (system 포함) 로 받는다."""

    id: str = ""
    kind: str = "openai_compat"
    display_name: str = ""
    base_url: str = ""
    api_key: str | None = None
    local: bool = False

    def list_models(self) -> list[ModelInfo]:
        raise NotImplementedError

    def chat(self, model: str, messages: list[dict], *, stream: bool = False,
             on_token: Callable[[str], None] | None = None,
             max_tokens: int | None = None, timeout: float | None = None,
             reasoning: str | None = None, tools: list[dict] | None = None) -> ChatResult:
        raise NotImplementedError


def estimate_tokens(text: str) -> int:
    """토큰 수를 모를 때 쓰는 거친 어림(한국어·영어 혼합 기준 글자수/3)."""
    if not text:
        return 0
    return max(1, len(text) // 3)


def estimate_content_tokens(content) -> int:
    """content 가 parts 리스트면 텍스트는 글자수/3, 이미지는 장당 IMAGE_TOKEN_ESTIMATE 로 센다."""
    if isinstance(content, list):
        total = 0
        images = 0
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                total += estimate_tokens(str(part.get("text") or ""))
            elif part.get("type") == "image":
                images += 1
            elif isinstance(part.get("text"), str):
                total += estimate_tokens(part["text"])
        return total + images * IMAGE_TOKEN_ESTIMATE
    return estimate_tokens(str(content or ""))


def estimate_messages_tokens(messages: list[dict]) -> int:
    return sum(estimate_content_tokens(m.get("content", "")) for m in messages)
