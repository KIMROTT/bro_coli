"""Anthropic 네이티브 어댑터 — POST /v1/messages, GET /v1/models (§4.1)."""

from __future__ import annotations

import json
from typing import Callable

import httpx

from ..secrets.pii import StreamRestorer, mask_messages, restore_text
from . import reasoning as reasoning_params
from .base import (ChatResult, ModelInfo, Provider, ProviderError, estimate_messages_tokens, estimate_tokens,
                   split_system_blocks)
from .http import shared_client
from .openai_compat import brief_raw

API_VERSION = "2023-06-01"
# v0.5.5: 1024 는 한국어 1,500자 이상 답변·스킬 생성 JSON 중간에서 잘려 '빈 응답 3회'를 만들었다 → 8192
DEFAULT_MAX_TOKENS = 8192


class AnthropicProvider(Provider):
    kind = "anthropic"

    def __init__(self, provider_id: str = "anthropic", display_name: str = "Anthropic",
                 base_url: str = "https://api.anthropic.com", api_key: str | None = None,
                 *, timeout: float = 60.0):
        self.id = provider_id
        self.display_name = display_name
        self.base_url = (base_url or "https://api.anthropic.com").rstrip("/")
        self.api_key = api_key
        self.local = False
        self.timeout = timeout

    def _headers(self, accept: str = "application/json") -> dict:
        return {
            "Content-Type": "application/json",
            "Accept": accept,
            "x-api-key": self.api_key or "",
            "anthropic-version": API_VERSION,
        }

    def _error(self, status: int, raw: str) -> ProviderError:
        low = (raw or "").lower()
        detail = brief_raw(raw)
        if status in (401, 403) or (status == 400 and ("x-api-key" in low or "authentication" in low or "api key" in low)):
            return ProviderError("Anthropic: API 키가 거부됐어요. 설정에서 키를 다시 확인해 주세요.", "auth", status)
        if status == 429:
            return ProviderError("Anthropic: 요청 한도를 넘었어요. 잠시 뒤에 다시 시도해 주세요.", "rate_limit", status)
        if status == 529 or status >= 500:
            return ProviderError(f"Anthropic: 서버가 일시적으로 붐비고 있어요(HTTP {status}).", "transient", status)
        return ProviderError(f"Anthropic: 요청이 거부됐어요(HTTP {status}). 설정과 입력값을 확인해 주세요.", "permanent", status,
                             detail=detail)

    def _open(self, method: str, path: str, body: dict | None = None, *, timeout: float | None = None,
              accept: str = "application/json", stream: bool = False) -> httpx.Response:
        """공유 keep-alive httpx 클라이언트로 요청한다(v0.5.5 Step 2)."""
        content = json.dumps(body).encode("utf-8") if body is not None else None
        req = shared_client().build_request(
            method, self.base_url + path, content=content, headers=self._headers(accept),
            timeout=timeout or self.timeout)
        try:
            resp = shared_client().send(req, stream=stream)
        except (httpx.HTTPError, OSError):
            raise ProviderError("Anthropic: 인터넷에 연결하지 못했어요. 연결을 확인한 뒤 다시 시도해 주세요.", "transient") from None
        if resp.status_code >= 400:
            try:
                raw = resp.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                raw = ""
            finally:
                resp.close()
            raise self._error(resp.status_code, raw)
        return resp

    def list_models(self) -> list[ModelInfo]:
        resp = self._open("GET", "/v1/models?limit=100", timeout=15)
        try:
            payload = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        finally:
            resp.close()
        out = []
        for item in payload.get("data") or []:
            if isinstance(item, dict) and item.get("id"):
                extra = {k: item[k] for k in ("display_name", "created_at") if k in item}
                out.append(ModelInfo(str(item["id"]), extra))
        return sorted(out, key=lambda m: m.id.lower())

    @staticmethod
    def _content_blocks(content):
        """공통 parts(text/image) → Anthropic 블록(text + image base64). str 은 그대로 str."""
        if not isinstance(content, list):
            return str(content or "")
        blocks: list[dict] = []
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                blocks.append({"type": "text", "text": str(part.get("text") or "")})
            elif part.get("type") == "image":
                blocks.append({"type": "image", "source": {
                    "type": "base64", "media_type": str(part.get("mime") or "image/png"),
                    "data": str(part.get("data") or "")}})
        return blocks

    @classmethod
    def _split_system(cls, messages: list[dict]) -> tuple[str, list[dict]]:
        system_parts = [str(m.get("content", "")) for m in messages if m.get("role") == "system"]
        conv = [
            {"role": m["role"], "content": cls._content_blocks(m.get("content"))}
            for m in messages if m.get("role") in ("user", "assistant")
        ]
        return "\n\n".join(p for p in system_parts if p), conv

    def abort(self) -> None:
        """진행 중인 HTTP 응답을 닫아 [중지] 시 스트림 읽기를 즉시 깨운다."""
        resp = getattr(self, "_active_resp", None)
        if resp is not None:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass

    def chat(self, model: str, messages: list[dict], *, stream: bool = False,
             on_token: Callable[[str], None] | None = None,
             max_tokens: int | None = None, timeout: float | None = None,
             reasoning: str | None = None, cancel_event=None, tools: list[dict] | None = None) -> ChatResult:
        # v0.7.0 A4: 시스템 블록을 나누기 전에 마스킹된 사본을 써서 본문 전체(시스템 포함)에
        # 원문 PII 가 나가지 않게 하고, cache_control 표식은 그대로 유지한다.
        masked_messages, pii_map = mask_messages(messages)
        system, conv = self._split_system(masked_messages)
        base_max = int(max_tokens or DEFAULT_MAX_TOKENS)
        levels = reasoning_params.ladder(reasoning) + [None] if reasoning else [None]
        orig_level = reasoning_params.normalize(reasoning)
        last_err: ProviderError | None = None
        for index, level in enumerate(levels):
            body: dict = {"model": model, "max_tokens": base_max, "messages": conv}
            if system:
                body["system"] = split_system_blocks(system)
            if level:
                reasoning_params.apply_anthropic(body, level, base_max)
            try:
                result = self._chat_once(body, model, masked_messages, stream=stream, on_token=on_token,
                                         timeout=timeout, cancel_event=cancel_event, pii_map=pii_map)
                if index > 0:
                    result.reasoning_dropped = True
                    if level:
                        result.notice = (f"이 모델은 '{reasoning_params.label(orig_level)}' 추론 강도를 지원하지 않아 "
                                         f"'{reasoning_params.label(level)}' 로 낮춰 실행했어요.")
                    else:
                        result.notice = (f"이 모델은 '{reasoning_params.label(orig_level)}' 추론 강도를 지원하지 않아 "
                                         "자동으로 생략했어요.")
                return result
            except ProviderError as exc:
                last_err = exc
                raw_text = f"{exc.message} {getattr(exc, 'detail', '')}"
                if level and reasoning_params.is_param_error(exc.status, raw_text) and index + 1 < len(levels):
                    continue
                raise
        raise last_err or ProviderError("Anthropic 호출에 실패했어요.", "permanent")

    def _chat_once(self, body: dict, model: str, messages: list[dict], *, stream: bool,
                   on_token: Callable[[str], None] | None = None,
                   timeout: float | None = None, cancel_event=None,
                   pii_map: dict[str, str] | None = None) -> ChatResult:
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderError("사용자가 중지했어요.", "canceled")
        if not stream:
            resp = self._open("POST", "/v1/messages", body, timeout=timeout)
            self._active_resp = resp
            status_code = int(getattr(resp, "status_code", 200) or 200)
            try:
                payload = json.loads(resp.read().decode("utf-8", "replace") or "{}")
            except httpx.HTTPError:
                if cancel_event is not None and cancel_event.is_set():
                    raise ProviderError("사용자가 중지했어요.", "canceled") from None
                raise ProviderError("Anthropic: 인터넷에 연결하지 못했어요. 연결을 확인한 뒤 다시 시도해 주세요.", "transient") from None
            finally:
                try:
                    resp.close()
                except Exception:  # noqa: BLE001
                    pass
                self._active_resp = None
            text = "".join(b.get("text", "") for b in payload.get("content") or [] if b.get("type") == "text")
            text = restore_text(text, pii_map or {})
            usage = payload.get("usage") or {}
            return ChatResult(
                text=text,
                prompt_tokens=int(usage.get("input_tokens") or estimate_messages_tokens(messages)),
                completion_tokens=int(usage.get("output_tokens") or estimate_tokens(text)),
                model=str(payload.get("model") or model),
                cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
                cache_write_tokens=int(usage.get("cache_creation_input_tokens") or 0),
                finish_reason=str(payload.get("stop_reason") or ""),
                response_chars=len(text or ""),
                http_status=status_code,
            )

        stream_body = dict(body)
        stream_body["stream"] = True
        parts: list[str] = []
        prompt_tokens = 0
        completion_tokens = 0
        final_model = model
        cache_read_tokens = 0
        cache_write_tokens = 0
        finish_reason = ""
        resp = self._open("POST", "/v1/messages", stream_body, timeout=timeout, accept="text/event-stream", stream=True)
        self._active_resp = resp
        status_code = int(getattr(resp, "status_code", 200) or 200)
        restorer = StreamRestorer(pii_map or {})
        try:
            for raw_line in resp.iter_lines():
                if cancel_event is not None and cancel_event.is_set():
                    raise ProviderError("사용자가 중지했어요.", "canceled")
                line = (raw_line or "").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except ValueError:
                    continue
                etype = event.get("type")
                if etype == "message_start":
                    msg = event.get("message") or {}
                    final_model = str(msg.get("model") or final_model)
                    start_usage = msg.get("usage") or {}
                    prompt_tokens = int(start_usage.get("input_tokens") or 0)
                    cache_read_tokens = int(start_usage.get("cache_read_input_tokens") or 0)
                    cache_write_tokens = int(start_usage.get("cache_creation_input_tokens") or 0)
                elif etype == "content_block_delta":
                    delta = event.get("delta") or {}
                    piece = delta.get("text")
                    if isinstance(piece, str) and piece:
                        parts.append(piece)
                        if on_token:
                            visible = restorer.feed(piece)
                            if visible:
                                on_token(visible)
                elif etype == "message_delta":
                    stop_reason = event.get("delta", {}).get("stop_reason") if isinstance(event.get("delta"), dict) else None
                    if stop_reason:
                        finish_reason = str(stop_reason)
                    delta_usage = event.get("usage") or {}
                    completion_tokens = int(delta_usage.get("output_tokens") or completion_tokens)
                    if delta_usage.get("cache_read_input_tokens") is not None:
                        cache_read_tokens = int(delta_usage.get("cache_read_input_tokens") or 0)
                    if delta_usage.get("cache_creation_input_tokens") is not None:
                        cache_write_tokens = int(delta_usage.get("cache_creation_input_tokens") or 0)
                elif etype == "error":
                    err = event.get("error") or {}
                    raise ProviderError(f"Anthropic: 스트리밍 오류 — {brief_raw(str(err.get('message') or err))}", "transient")
        except httpx.HTTPError as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise ProviderError("사용자가 중지했어요.", "canceled") from None
            raise ProviderError("Anthropic: 인터넷에 연결하지 못했어요. 연결을 확인한 뒤 다시 시도해 주세요.", "transient") from None
        finally:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass
            self._active_resp = None
        tail = restorer.flush()
        if tail and on_token:
            on_token(tail)
        text = restore_text("".join(parts), pii_map or {})
        return ChatResult(
            text=text,
            prompt_tokens=prompt_tokens or estimate_messages_tokens(messages),
            completion_tokens=completion_tokens or estimate_tokens(text),
            model=final_model,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
            finish_reason=finish_reason,
            response_chars=len(text or ""),
            http_status=status_code,
        )
