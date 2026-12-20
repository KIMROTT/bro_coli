"""수동 UI 확인용 가짜 OpenAI 호환 서버 (브로콜리 개발 도우미, 테스트 아님).

실행: uv run python scripts/fake_openai.py [--port 18901]
- GET  /v1/models            → fake/model-a, fake/model-b
- POST /v1/chat/completions  → __script 에 쌓인 응답을 순서대로. 비면 기본 respond JSON.
                               stream=true 면 OpenAI SSE 로 8글자씩 흘려보낸다(최종 답변 스트리밍 확인용, M3-3).
- POST /__script  {"script": ["...", ...]}  → 응답 대기열에 추가
- POST /__reset                              → 대기열 비우기
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_REPLY = json.dumps({"action": "respond", "text": "안녕하세요! 저는 콜리예요. 무엇을 도와드릴까요?"}, ensure_ascii=False)
LOCK = threading.Lock()
SCRIPT: list[str] = []
REQUESTS: list[dict] = []


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code: int, obj: dict):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            return {}

    def _send_sse(self, model: str, reply: str) -> None:
        """stream=true 요청용 — OpenAI 호환 SSE 로 reply 를 8글자씩 흘려보낸다."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            first = {"choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}], "model": model}
            self.wfile.write(f"data: {json.dumps(first, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.flush()
            for i in range(0, len(reply), 8):
                chunk = {"choices": [{"index": 0, "delta": {"content": reply[i:i + 8]}, "finish_reason": None}], "model": model}
                self.wfile.write(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.03)
            last = {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "model": model,
                    "usage": {"prompt_tokens": 120, "completion_tokens": 40}}
            self.wfile.write(f"data: {json.dumps(last, ensure_ascii=False)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        self.close_connection = True

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            return self._send(200, {"object": "list", "data": [
                {"id": "fake/model-a", "object": "model", "owned_by": "fake"},
                {"id": "fake/model-b", "object": "model", "owned_by": "fake"},
            ]})
        if self.path.startswith("/__requests"):
            with LOCK:
                return self._send(200, {"count": len(REQUESTS), "last": REQUESTS[-3:]})
        if self.path.startswith("/__health"):
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        body = self._body()
        if self.path.startswith("/__script"):
            items = body.get("script") or []
            with LOCK:
                SCRIPT.extend(str(x) for x in items)
                left = len(SCRIPT)
            return self._send(200, {"ok": True, "queued": left})
        if self.path.startswith("/__reset"):
            with LOCK:
                SCRIPT.clear(); REQUESTS.clear()
            return self._send(200, {"ok": True})
        if self.path.startswith("/v1/chat/completions"):
            model = body.get("model") or "fake/model-a"
            with LOCK:
                REQUESTS.append({"model": model, "messages": body.get("messages") or []})
                reply = SCRIPT.pop(0) if SCRIPT else DEFAULT_REPLY
            if body.get("stream"):
                return self._send_sse(model, reply)
            return self._send(200, {
                "id": "chatcmpl-fake", "object": "chat.completion", "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 40},
            })
        return self._send(404, {"error": "not found"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18901)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"fake openai on http://127.0.0.1:{args.port}/v1", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
