"""최소 Chrome DevTools Protocol(CDP) 클라이언트 — 표준 라이브러리만 (M5-2).

Chromium 계열 브라우저(Edge/Chrome)는 `--remote-debugging-port=0` 으로 실행하면
`<프로필>/DevToolsActivePort` 파일 첫 줄에 포트, 둘째 줄에 브라우저 WebSocket 경로를 쓴다.
이 모듈은 그 경로에 붙는 최소 WebSocket(RFC 6455) 클라이언트와 CDP 요청/응답 래퍼다.

- 마스킹(클라이언트→서버), 126/127 확장 길이, 프래그먼트(continuation) 이어붙이기, ping→pong 처리.
- `send(method, params, session_id, timeout)` → `result` dict. 응답 사이에 도착한 이벤트(`id` 없음)는
  내부 큐에 쌓이고 `next_event(timeout)` 로 꺼낸다.
- 외부 패키지 의존성 없음(EXE 크기 변화 없음).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import time
from collections import deque

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME_BYTES = 64 * 1024 * 1024


class CDPError(Exception):
    """CDP 통신 오류(연결 끊김·타임아웃·프로토콜 오류·메서드 오류)."""


def accept_key(key: str) -> str:
    """Sec-WebSocket-Key → Sec-WebSocket-Accept (서버·클라이언트 공용)."""
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii"), usedforsecurity=False).digest()).decode("ascii")


def encode_frame(payload: bytes, opcode: int = 0x1, *, mask: bool = True) -> bytes:
    """클라이언트 프레임 만들기(마스킹 필수)."""
    first = 0x80 | (opcode & 0x0F)
    length = len(payload)
    if length < 126:
        head = bytes([first, (0x80 if mask else 0) | length])
    elif length < 65536:
        head = bytes([first, (0x80 if mask else 0) | 126]) + struct.pack(">H", length)
    else:
        head = bytes([first, (0x80 if mask else 0) | 127]) + struct.pack(">Q", length)
    if not mask:
        return head + payload
    key = os.urandom(4)
    masked = bytes(b ^ key[i % 4] for i, b in enumerate(payload))
    return head + key + masked


def decode_frame(data: bytes, offset: int = 0) -> tuple[int, bool, bytes, int] | None:
    """버퍼에서 프레임 하나를 꺼낸다 → (opcode, fin, payload, next_offset) 또는 아직 부족하면 None."""
    if len(data) - offset < 2:
        return None
    b1, b2 = data[offset], data[offset + 1]
    fin = bool(b1 & 0x80)
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    pos = offset + 2
    if length == 126:
        if len(data) - pos < 2:
            return None
        length = struct.unpack(">H", data[pos:pos + 2])[0]
        pos += 2
    elif length == 127:
        if len(data) - pos < 8:
            return None
        length = struct.unpack(">Q", data[pos:pos + 8])[0]
        pos += 8
    if length > MAX_FRAME_BYTES:
        raise CDPError("CDP 프레임이 너무 커요.")
    mask_key = b""
    if masked:
        if len(data) - pos < 4:
            return None
        mask_key = bytes(data[pos:pos + 4])
        pos += 4
    if len(data) - pos < length:
        return None
    payload = bytes(data[pos:pos + length])
    pos += length
    if masked:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    return opcode, fin, payload, pos


class CDPClient:
    """CDP WebSocket 클라이언트(동기). 한 번에 한 스레드가 쓰는 것을 전제로 한다."""

    def __init__(self, host: str, port: int, path: str):
        self.host = host
        self.port = int(port)
        self.path = path
        self._sock: socket.socket | None = None
        self._buf = bytearray()
        self._next_id = 0
        self._events: deque = deque()
        self._cv = threading.Condition()
        self._lock = threading.RLock()
        self._closed = False
        self._frag_opcode: int | None = None
        self._frag = bytearray()

    # ── 연결 ───────────────────────────────────────────────
    def connect(self, timeout: float = 5.0) -> "CDPClient":
        sock = socket.create_connection((self.host, self.port), timeout=timeout)
        try:
            sock.settimeout(timeout)
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            request = (f"GET {self.path} HTTP/1.1\r\n"
                       f"Host: {self.host}:{self.port}\r\n"
                       "Upgrade: websocket\r\n"
                       "Connection: Upgrade\r\n"
                       f"Sec-WebSocket-Key: {key}\r\n"
                       "Sec-WebSocket-Version: 13\r\n\r\n")
            sock.sendall(request.encode("ascii"))
            head = b""
            deadline = time.monotonic() + timeout
            while b"\r\n\r\n" not in head:
                if time.monotonic() > deadline:
                    raise CDPError("CDP WebSocket 핸드셰이크 시간이 초과됐어요.")
                chunk = sock.recv(4096)
                if not chunk:
                    raise CDPError("CDP WebSocket 핸드셰이크 중 연결이 끊겼어요.")
                head += chunk
                if len(head) > 65536:
                    raise CDPError("CDP WebSocket 핸드셰이크 응답이 너무 커요.")
            header, _, rest = head.partition(b"\r\n\r\n")
            lines = header.decode("latin-1", "replace").split("\r\n")
            if not lines or " 101" not in lines[0]:
                raise CDPError(f"CDP WebSocket 업그레이드가 거부됐어요: {lines[0] if lines else ''}")
            headers: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            if headers.get("sec-websocket-accept") != accept_key(key):
                raise CDPError("CDP WebSocket 핸드셰이크 응답이 올바르지 않아요.")
        except Exception:
            try:
                sock.close()
            except OSError:
                pass
            raise
        self._sock = sock
        self._buf = bytearray(rest)
        self._closed = False
        self._frag_opcode = None
        self._frag = bytearray()
        return self

    def close(self, timeout: float = 2.0) -> None:
        sock, self._sock = self._sock, None
        self._closed = True
        if sock is None:
            return
        try:
            sock.settimeout(timeout)
            sock.sendall(encode_frame(b"", opcode=0x8))
        except OSError:
            pass
        try:
            sock.close()
        except OSError:
            pass

    @property
    def closed(self) -> bool:
        return self._closed or self._sock is None

    # ── 저수준 수신 ───────────────────────────────────────
    def _fill(self, deadline: float) -> bool:
        """소켓에서 조금 더 읽는다. 기한이 다 되면 False(그 전까지는 socket.timeout 이어도 계속 기다린다)."""
        if self._sock is None:
            raise CDPError("CDP 연결이 닫혀 있어요.")
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            try:
                self._sock.settimeout(max(0.01, min(remaining, 0.5)))
                chunk = self._sock.recv(65536)
            except socket.timeout:
                continue
            except OSError as exc:
                raise CDPError(f"CDP 연결이 끊겼어요: {exc}") from None
            if not chunk:
                raise CDPError("CDP 연결이 상대에 의해 닫혔어요.")
            self._buf.extend(chunk)
            return True

    def _send_control(self, opcode: int, payload: bytes = b"") -> None:
        if self._sock is None:
            return
        try:
            self._sock.sendall(encode_frame(payload, opcode=opcode))
        except OSError:
            pass

    def _read_message(self, deadline: float) -> str | None:
        """텍스트 메시지 하나를 조립해 돌려준다. 시간이 다 되면 None."""
        while True:
            frame = decode_frame(bytes(self._buf), 0)
            if frame is None:
                if not self._fill(deadline):
                    return None
                continue
            opcode, fin, payload, nxt = frame
            del self._buf[:nxt]
            if opcode == 0x8:  # close
                raise CDPError("CDP 연결이 상대에 의해 닫혔어요.")
            if opcode == 0x9:  # ping → pong
                self._send_control(0xA, payload)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode in (0x1, 0x2):
                if fin:
                    return payload.decode("utf-8", "replace")
                self._frag_opcode = opcode
                self._frag = bytearray(payload)
                continue
            if opcode == 0x0:  # continuation
                if self._frag_opcode is None:
                    raise CDPError("CDP 프레임 조각이 순서 없이 왔어요.")
                self._frag.extend(payload)
                if len(self._frag) > MAX_FRAME_BYTES:
                    raise CDPError("CDP 메시지가 너무 커요.")
                if fin:
                    text = self._frag.decode("utf-8", "replace")
                    self._frag_opcode = None
                    self._frag = bytearray()
                    return text
                continue

    # ── 공개 API ──────────────────────────────────────────
    def send(self, method: str, params: dict | None = None, *, session_id: str | None = None,
             timeout: float = 15.0) -> dict:
        """CDP 명령 하나를 보내고 결과(result)를 돌려준다. 그 사이 들어온 이벤트는 큐에 쌓인다."""
        with self._lock:
            if self._sock is None:
                raise CDPError("CDP 연결이 닫혀 있어요.")
            self._next_id += 1
            msg_id = self._next_id
            payload: dict = {"id": msg_id, "method": method, "params": params or {}}
            if session_id:
                payload["sessionId"] = session_id
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            try:
                self._sock.sendall(encode_frame(data, opcode=0x1))
            except OSError as exc:
                raise CDPError(f"CDP 명령을 보내지 못했어요: {exc}") from None
            deadline = time.monotonic() + max(0.05, timeout)
            while True:
                text = self._read_message(deadline)
                if text is None:
                    raise CDPError(f"CDP 응답 시간이 초과됐어요({method}).")
                try:
                    reply = json.loads(text)
                except ValueError:
                    continue
                if not isinstance(reply, dict):
                    continue
                if reply.get("id") == msg_id:
                    if "error" in reply and isinstance(reply["error"], dict):
                        err = reply["error"]
                        raise CDPError(f"CDP 오류({method}): {err.get('message') or err}")
                    result = reply.get("result")
                    return result if isinstance(result, dict) else {}
                if "id" not in reply and reply.get("method"):
                    with self._cv:
                        self._events.append((str(reply.get("method")), reply.get("params") or {},
                                             reply.get("sessionId")))
                        self._cv.notify_all()

    def next_event(self, timeout: float = 0.2) -> tuple[str, dict, str | None] | None:
        """이벤트 하나를 기다린다 → (method, params, session_id) 또는 시간 초과 None."""
        with self._lock:
            with self._cv:
                if self._events:
                    return self._events.popleft()
            if self._sock is None:
                time.sleep(min(timeout, 0.05))
                return None
            deadline = time.monotonic() + max(0.0, timeout)
            text = self._read_message(deadline)
            if text is None:
                return None
            try:
                reply = json.loads(text)
            except ValueError:
                return None
            if isinstance(reply, dict) and "id" not in reply and reply.get("method"):
                return str(reply.get("method")), reply.get("params") or {}, reply.get("sessionId")
            return None


__all__ = ["CDPClient", "CDPError", "accept_key", "encode_frame", "decode_frame", "WS_GUID"]
