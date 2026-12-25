"""OpenAI 호환 어댑터 — OpenAI·Gemini 호환·OpenGateway·커스텀·Ollama·LM Studio (§4.1).

- POST {base}/chat/completions (stream=true 면 SSE), GET {base}/models.
- 오류 매핑(고정): 401/403 → auth, Gemini 400(키 오류 문구) → auth, 429 → rate_limit,
  5xx·타임아웃·연결실패 → transient, 그 외 4xx → permanent.
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Callable

import httpx

from ..secrets.pii import StreamRestorer, mask_messages, restore_text
from ..secrets.redact import redact
from . import reasoning as reasoning_params
from .base import ChatResult, ModelInfo, Provider, ProviderError, estimate_messages_tokens, estimate_tokens
from .http import shared_client

_KIND_AUTH_400 = ("api key", "api_key", "invalid_argument", "invalid argument", "permission")


def _is_local_url(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")


def error_kind_for_status(status: int, raw: str) -> str:
    low = (raw or "").lower()
    if status in (401, 403):
        return "auth"
    if status == 400 and any(k in low for k in _KIND_AUTH_400):
        return "auth"  # Gemini 는 잘못된 키에 HTTP 400 INVALID_ARGUMENT("Please pass a valid API key")
    if status == 429:
        return "rate_limit"
    if status >= 500:
        return "transient"
    return "permanent"


def brief_raw(raw: str, limit: int = 160) -> str:
    text = " ".join((raw or "").split())
    return redact(text)[:limit]


class OpenAICompatProvider(Provider):
    kind = "openai_compat"

    def __init__(self, provider_id: str, display_name: str, base_url: str,
                 api_key: str | None = None, *, local: bool = False, timeout: float = 30.0):
        self.id = provider_id
        self.display_name = display_name
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.local = local
        self.timeout = timeout

    # ── HTTP 도우미 ──────────────────────────────────────
    def _headers(self, accept: str = "application/json") -> dict:
        headers = {"Content-Type": "application/json", "Accept": accept}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _request(self, method: str, path: str, body: dict | None = None, *, timeout: float | None = None,
                 accept: str = "application/json", stream: bool = False) -> httpx.Response:
        """공유 keep-alive 클라이언트로 요청 — 4xx/5xx 는 _http_error 로, 연결 실패는 transient 로 매핑."""
        url = self.base_url + path
        content = json.dumps(body).encode("utf-8") if body is not None else None
        req = shared_client().build_request(
            method, url, content=content, headers=self._headers(accept), timeout=timeout or self.timeout)
        try:
            resp = shared_client().send(req, stream=stream)
        except (httpx.HTTPError, OSError) as exc:
            raise ProviderError(self._network_message(exc), "transient") from None
        if resp.status_code >= 400:
            try:
                raw = resp.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                raw = ""
            finally:
                resp.close()
            raise self._http_error(resp.status_code, raw)
        return resp

    def _open(self, method: str, path: str, body: dict | None = None, *, timeout: float | None = None,
              accept: str = "application/json", stream: bool = False):
        """호환용 별칭 — keep-alive 클라이언트로 요청한다."""
        return self._request(method, path, body, timeout=timeout, accept=accept, stream=stream)

    def _network_message(self, exc: object) -> str:
        if self.local or _is_local_url(self.base_url):
            return f"{self.display_name}: 로컬 AI 서버에 연결하지 못했어요. 서버가 켜져 있는지, 주소가 맞는지 확인해 주세요."
        return f"{self.display_name}: 인터넷에 연결하지 못했어요. 연결을 확인한 뒤 다시 시도해 주세요."

    def _http_error(self, status: int, raw: str) -> ProviderError:
        kind = error_kind_for_status(status, raw)
        detail = brief_raw(raw)
        if kind == "auth":
            msg = f"{self.display_name}: API 키가 거부됐어요. 설정에서 키를 다시 확인해 주세요."
        elif kind == "rate_limit":
            msg = f"{self.display_name}: 요청 한도를 넘었어요. 잠시 뒤에 다시 시도해 주세요."
        elif kind == "transient":
            msg = f"{self.display_name}: 공급자 서버에 일시적인 문제가 있어요(HTTP {status})."
        else:
            # v0.6.2 B8: 공급자 raw 응답 JSON 은 사용자 메시지에 붙이지 않는다(고정 한국어 안내만).
            # 원문은 내부 판정용 detail 에만 보관한다.
            msg = f"{self.display_name}: 요청이 거부됐어요(HTTP {status}). 설정과 입력값을 확인해 주세요."
        return ProviderError(msg, kind, status, detail=detail)

    # ── 모델 목록 ────────────────────────────────────────
    def list_models(self) -> list[ModelInfo]:
        resp = self._open("GET", "/models", timeout=15)
        try:
            payload = json.loads(resp.read().decode("utf-8", "replace") or "{}")
        finally:
            resp.close()
        items = payload.get("data") if isinstance(payload, dict) else payload
        found: dict[str, dict] = {}
        for item in items or []:
            if isinstance(item, dict) and item.get("id"):
                extra = {k: item[k] for k in ("context_length", "owned_by", "pricing", "name", "modalities", "status") if k in item}
                found[str(item["id"])] = extra
        return [ModelInfo(model_id, found[model_id]) for model_id in sorted(found, key=str.lower)]

    # ── 대화 ────────────────────────────────────────────
    @staticmethod
    def wire_messages(messages: list[dict]) -> list[dict]:
        """공통 parts(text/image) → OpenAI content 파트(text + image_url data URL)로 바꾼다."""
        out: list[dict] = []
        for m in messages:
            content = m.get("content")
            if isinstance(content, list):
                parts: list[dict] = []
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    if part.get("type") == "text":
                        parts.append({"type": "text", "text": str(part.get("text") or "")})
                    elif part.get("type") == "image":
                        mime = str(part.get("mime") or "image/png")
                        parts.append({"type": "image_url",
                                      "image_url": {"url": f"data:{mime};base64,{part.get('data') or ''}"}})
                item = {k: v for k, v in m.items() if k != "content"}
                item["content"] = parts
                out.append(item)
            else:
                out.append(m)
        return out

    def _post_stream(self, body: dict, timeout: float | None):
        return self._request("POST", "/chat/completions", body, timeout=timeout,
                             accept="text/event-stream", stream=True)

    def abort(self) -> None:
        """진행 중인 HTTP 응답을 닫아 [중지] 시 스트림 읽기를 즉시 깨운다."""
        resp = getattr(self, "_active_resp", None)
        if resp is not None:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _cache_tokens(usage: dict) -> tuple[int, int]:
        """v0.6.4: 응답 usage 에서 프롬프트 캐시 적중(read)·기록(write) 토큰을 꺼낸다.

        - OpenGateway/OpenAI: usage.prompt_tokens_details.cached_tokens
        - DeepSeek: usage.prompt_cache_hit_tokens
        - Gemini(OpenAI 호환·네이티브): usage.cachedContentTokenCount 또는 usage.usageMetadata.cachedContentTokenCount
        - Anthropic 호환 게이트웨이: usage.cache_read_input_tokens / cache_creation_input_tokens
        """
        if not isinstance(usage, dict):
            return 0, 0
        details = usage.get("prompt_tokens_details")
        details = details if isinstance(details, dict) else {}
        meta = usage.get("usageMetadata")
        meta = meta if isinstance(meta, dict) else {}

        def pick(keys) -> int:
            for src in (details, usage, meta):
                for key in keys:
                    if key in src and src.get(key) is not None:
                        try:
                            return max(0, int(src.get(key) or 0))
                        except (TypeError, ValueError):
                            continue
            return 0

        read = pick(("cached_tokens", "cachedTokens", "prompt_cache_hit_tokens",
                     "cachedContentTokenCount", "cache_read_input_tokens"))
        write = 0
        for src in (details, usage, meta):
            for key in ("cache_creation_tokens", "cache_write_tokens", "cache_creation_input_tokens"):
                if key in src and src.get(key) is not None:
                    try:
                        write = max(0, int(src.get(key) or 0))
                    except (TypeError, ValueError):
                        write = 0
                    break
            if write:
                break
        return read, write

    def chat(self, model: str, messages: list[dict], *, stream: bool = False,
             on_token: Callable[[str], None] | None = None,
             max_tokens: int | None = None, timeout: float | None = None,
             reasoning: str | None = None, cancel_event=None, tools: list[dict] | None = None) -> ChatResult:
        # v0.7.0 A4: 외부로 나가는 본문에는 한국형 PII 를 토큰으로 바꿔 보내고,
        # 응답은 이 호출 동안만 메모리에 남는 매핑으로 로컬에서 되돌린다.
        masked_messages, pii_map = mask_messages(messages)
        wire = self.wire_messages(masked_messages)
        levels = reasoning_params.ladder(reasoning) + [None] if reasoning else [None]
        orig_level = reasoning_params.normalize(reasoning)
        last_err: ProviderError | None = None
        for index, level in enumerate(levels):
            body: dict = {"model": model, "messages": wire, "stream": bool(stream)}
            if stream:
                # v0.6.2 T6: 스트리밍에서도 usage(토큰 수)를 받는다.
                body["stream_options"] = {"include_usage": True}
            if tools:  # v0.4.0: 요약 복구 호출은 tools=[] 로 보내 도구 정의 없이 요청한다
                body["tools"] = tools
            if max_tokens:
                body["max_tokens"] = int(max_tokens)
            if level:
                reasoning_params.apply_openai(body, level)
            try:
                if cancel_event is not None and cancel_event.is_set():
                    raise ProviderError("사용자가 중지했어요.", "canceled")
                if not stream:
                    resp = self._open("POST", "/chat/completions", body, timeout=timeout)
                    self._active_resp = resp
                    try:
                        payload = json.loads(resp.read().decode("utf-8", "replace") or "{}")
                    except httpx.HTTPError as exc:
                        if cancel_event is not None and cancel_event.is_set():
                            raise ProviderError("사용자가 중지했어요.", "canceled") from None
                        raise ProviderError(self._network_message(exc), "transient") from None
                    finally:
                        try:
                            resp.close()
                        except Exception:  # noqa: BLE001
                            pass
                        self._active_resp = None
                    result = self._parse_completion(payload, model, masked_messages,
                                                     status=int(getattr(resp, "status_code", 200) or 200))
                    result.text = restore_text(result.text, pii_map)
                    result.response_chars = len(result.text or "")
                else:
                    resp = self._post_stream(body, timeout)
                    self._active_resp = resp
                    parts: list[str] = []
                    usage: dict = {}
                    final_model = model
                    finish_reason = ""
                    restorer = StreamRestorer(pii_map)
                    status_code = int(getattr(resp, "status_code", 200) or 200)
                    try:
                        for raw_line in resp.iter_lines():
                            if cancel_event is not None and cancel_event.is_set():
                                raise ProviderError("사용자가 중지했어요.", "canceled")
                            line = (raw_line or "").strip()
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if data == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data)
                            except ValueError:
                                continue
                            if chunk.get("model"):
                                final_model = str(chunk["model"])
                            if isinstance(chunk.get("usage"), dict):
                                usage = chunk["usage"]
                            for choice in chunk.get("choices") or []:
                                if choice.get("finish_reason"):
                                    finish_reason = str(choice.get("finish_reason"))
                                delta = choice.get("delta") or {}
                                piece = delta.get("content")
                                if isinstance(piece, str) and piece:
                                    parts.append(piece)
                                    if on_token:
                                        visible = restorer.feed(piece)
                                        if visible:
                                            on_token(visible)
                    except httpx.HTTPError as exc:
                        if cancel_event is not None and cancel_event.is_set():
                            raise ProviderError("사용자가 중지했어요.", "canceled") from None
                        raise ProviderError(self._network_message(exc), "transient") from None
                    finally:
                        try:
                            resp.close()
                        except Exception:  # noqa: BLE001
                            pass
                        self._active_resp = None
                    tail = restorer.flush()
                    if tail and on_token:
                        on_token(tail)
                    text = restore_text("".join(parts), pii_map)
                    cache_read, cache_write = self._cache_tokens(usage)
                    result = ChatResult(
                        text=text,
                        prompt_tokens=int(usage.get("prompt_tokens") or estimate_messages_tokens(masked_messages)),
                        completion_tokens=int(usage.get("completion_tokens") or estimate_tokens(text)),
                        model=final_model,
                        cache_read_tokens=cache_read,
                        cache_write_tokens=cache_write,
                        finish_reason=finish_reason,
                        response_chars=len(text or ""),
                        http_status=status_code,
                    )
                if index > 0:
                    # 요청한 레벨이 거부되어 낮췄거나(level) 아예 생략했거나(level None)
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
        raise last_err or ProviderError("AI 호출에 실패했어요.", "permanent")

    @staticmethod
    def _parse_completion(payload: dict, model: str, messages: list[dict], status: int = 200) -> ChatResult:
        choices = payload.get("choices") or []
        text = ""
        finish_reason = ""
        if choices:
            finish_reason = str(choices[0].get("finish_reason") or "")
            message = choices[0].get("message") or {}
            content = message.get("content")
            if isinstance(content, list):  # 일부 공급자는 조각 리스트로 준다
                text = "".join(p.get("text", "") for p in content if isinstance(p, dict))
            elif isinstance(content, str):
                text = content
        usage = payload.get("usage") or {}
        cache_read, cache_write = OpenAICompatProvider._cache_tokens(usage)
        return ChatResult(
            text=text,
            prompt_tokens=int(usage.get("prompt_tokens") or estimate_messages_tokens(messages)),
            completion_tokens=int(usage.get("completion_tokens") or estimate_tokens(text)),
            model=str(payload.get("model") or model),
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
            finish_reason=finish_reason,
            response_chars=len(text or ""),
            http_status=int(status or 0),
        )
