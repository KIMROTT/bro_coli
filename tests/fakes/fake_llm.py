"""가짜 LLM 공급자 — 127.0.0.1 의 임시 포트에서 OpenAI 호환 + Anthropic 형식을 흉내 낸다."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VALID_KEY = "sk-test-0123" + "456789abcdef"


class FakeLLM:
    def __init__(self) -> None:
        self.requests: list[tuple] = []
        self.fail: tuple[int, str] | None = None       # 모든 요청에 이 오류를 돌려준다
        self.fail_models: set[str] | None = None       # 이 모델 요청에만 500 을 돌려준다
        self.model_errors: dict[str, tuple[int, str]] = {}   # v0.5.0: 모델별 상태·본문 지정(429/503 등)
        self.reply_chunks = ["안녕하세요, ", "저는 콜리예요."]
        self.script: list[str] = []          # 채워 두면 비스트리밍 응답을 순서대로 돌려준다(플래너 테스트용)
        self.fail_next: list[tuple[int, str]] = []   # 다음 POST 요청부터 순서대로 돌려줄 오류(재시도 테스트용)
        self.fail_first: list[tuple[int, str]] = []  # v0.5.8: 다음 요청(GET·POST 모두)부터 순서대로 돌려줄 오류
        self.valid_keys: set[str] = set()            # v0.5.8: VALID_KEY 외에 인증을 통과시킬 키(AQ. 키 테스트용)
        self.vertex_keys: set[str] = set()           # v0.5.8: aiplatform :generateContent 프로브에서 200 을 줄 키
        self.models = ["fake/model-a", "fake/model-b"]
        self.finish_reason = "stop"
        self.chat_calls = 0
        self.delay = 0.0                      # 응답 전 지연(초) — 시간 예산 테스트용
        self.cache_read_tokens = 0            # v0.5.5: Anthropic usage 캐시 계측 테스트용
        self.cache_write_tokens = 0
        self.openai_cache_read = 0            # v0.6.4: OpenAI 호환 usage.prompt_tokens_details.cached_tokens
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # noqa: D401 - 조용히
                pass

            def _send(self, code: int, obj=None, text: str | None = None, ctype: str = "application/json"):
                data = (text if text is not None else json.dumps(obj, ensure_ascii=False)).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _auth_ok(self) -> bool:
                header = self.headers.get("Authorization", "")
                key = self.headers.get("x-api-key", "")
                extra = tuple(f"Bearer {k}" for k in fake.valid_keys)
                return (header in (f"Bearer {VALID_KEY}", "Bearer local", "Bearer custom") or key == VALID_KEY
                        or header in extra)

            def _start_sse(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True

            def _write_sse(self, payload: str):
                self.wfile.write(payload.encode("utf-8"))
                self.wfile.flush()

            def do_GET(self):
                fake.requests.append(("GET", self.path, None))
                if fake.fail_first:
                    status, text = fake.fail_first.pop(0)
                    return self._send(status, text=text)
                if fake.fail:
                    status, body = fake.fail
                    return self._send(status, text=body)
                if not self._auth_ok():
                    return self._send(401, {"error": {"message": "Invalid API key sk-test-leak-000000"}})
                if self.path.startswith("/v1/models"):
                    return self._send(200, {"object": "list", "data": [{"id": m, "owned_by": "fake"} for m in fake.models]})
                self._send(404, {"error": {"message": "not found"}})

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    body = {}
                model = str(body.get("model") or "")
                fake.requests.append(("POST", self.path, body))
                if ":generateContent" in self.path:
                    # v0.5.8: aiplatform(Vertex Express) 프로브 — x-goog-api-key 만 인정
                    given = self.headers.get("x-goog-api-key", "")
                    if given and given in fake.vertex_keys:
                        return self._send(200, {"candidates": [{"content": {"parts": [{"text": "pong"}]}}]})
                    return self._send(403, {"error": {"code": 403, "status": "PERMISSION_DENIED",
                                                       "message": "Requests to this API are blocked.",
                                                       "details": [{"reason": "API_KEY_SERVICE_BLOCKED"}]}})
                if fake.fail_first:
                    status, text = fake.fail_first.pop(0)
                    return self._send(status, text=text)
                if fake.fail_next:  # 재시도 테스트: 앞의 N번만 실패하고 그다음은 정상 응답
                    status, text = fake.fail_next.pop(0)
                    return self._send(status, text=text)
                if fake.fail:  # 오류 주입이 인증 검사보다 먼저다(키가 틀려도 원하는 오류를 돌려준다)
                    status, text = fake.fail
                    return self._send(status, text=text)
                if not self._auth_ok():
                    return self._send(401, {"error": {"message": "Invalid API key"}})
                if fake.model_errors and model in fake.model_errors:
                    status, text = fake.model_errors[model]
                    return self._send(status, text=text)
                if fake.fail_models and model in fake.fail_models:
                    return self._send(500, {"error": {"message": "temporary boom"}})
                if fake.delay:
                    time.sleep(fake.delay)

                if self.path == "/v1/chat/completions":
                    fake.chat_calls += 1
                    if body.get("stream"):
                        self._start_sse()
                        chunks = [{"choices": [{"delta": {"role": "assistant"}}], "model": model}]
                        if fake.script:   # 스크립트가 있으면 스트리밍도 그것을 4글자씩 잘라 흘려보낸다(부분 JSON 스트리밍 테스트)
                            text = fake.next_reply()
                            pieces = [text[i:i + 4] for i in range(0, len(text), 4)] or [""]
                        else:
                            pieces = list(fake.reply_chunks)
                        chunks += [{"choices": [{"delta": {"content": c}}], "model": model} for c in pieces]
                        chunks.append({"choices": [{"delta": {}, "finish_reason": fake.finish_reason}], "model": model})
                        chunks.append({"choices": [], "model": model, "usage": {
                            "prompt_tokens": 11, "completion_tokens": 7,
                            "prompt_tokens_details": {"cached_tokens": fake.openai_cache_read}}})
                        for chunk in chunks:
                            self._write_sse(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n")
                        self._write_sse("data: [DONE]\n\n")
                        return
                    return self._send(200, {
                        "model": model,
                        "choices": [{"message": {"role": "assistant", "content": fake.next_reply()},
                                     "finish_reason": fake.finish_reason}],
                        "usage": {"prompt_tokens": 11, "completion_tokens": 7,
                                  "prompt_tokens_details": {"cached_tokens": fake.openai_cache_read}},
                    })

                if self.path == "/v1/messages":
                    fake.chat_calls += 1
                    if body.get("stream"):
                        self._start_sse()
                        events = [("message_start", {"type": "message_start", "message": {"model": model, "usage": {
                            "input_tokens": 13, "cache_read_input_tokens": fake.cache_read_tokens,
                            "cache_creation_input_tokens": fake.cache_write_tokens}}})]
                        if fake.script:
                            text = fake.next_reply()
                            pieces = [text[i:i + 4] for i in range(0, len(text), 4)] or [""]
                        else:
                            pieces = list(fake.reply_chunks)
                        events += [("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": c}}) for c in pieces]
                        events += [("message_delta", {"type": "message_delta", "usage": {"output_tokens": 9}}), ("message_stop", {"type": "message_stop"})]
                        for name, event in events:
                            self._write_sse(f"event: {name}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n")
                        return
                    return self._send(200, {
                        "model": model,
                        "content": [{"type": "text", "text": fake.next_reply()}],
                        "usage": {"input_tokens": 13, "output_tokens": 9,
                                  "cache_read_input_tokens": fake.cache_read_tokens,
                                  "cache_creation_input_tokens": fake.cache_write_tokens},
                    })
                self._send(404, {"error": {"message": "not found"}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def next_reply(self) -> str:
        if self.script:
            return self.script.pop(0)
        return "".join(self.reply_chunks)

    @property
    def root(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def openai_base(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
