"""테스트용 가짜 브라우저(CDP WebSocket 서버) — 실제 Edge 없이 브라우저 도구를 결정적으로 검증한다 (M5-2).

두 가지로 쓴다:
1) 자식 프로세스: `python fake_browser.py --user-data-dir=<프로필>` — BrowserManager 가 실제 프로세스처럼 띄운다.
   `<프로필>/DevToolsActivePort` 에 포트를 쓰고, 프로필의 부모 폴더(`browser/`)에 `fake_state.json`(실행 인자·이동·클릭 기록)을 남긴다.
2) 단위 테스트: `FakeCDPServer(profile_dir)` 를 같은 프로세스에서 띄워 `core.cdp.CDPClient` 를 직접 시험한다.

페이지 내용은 `<browser 폴더>/fake_page.json` 에서 매번 새로 읽는다(테스트가 중간에 바꿀 수 있다):
{
  "pages": {"https://example.com/": {"title": "...", "text": "...", "els": [{"ref": "e1", ...}]}},
  "default": {"title": "", "text": "", "els": []},
  "rect": {"ok": true, "x": 120, "y": 240, "w": 80, "h": 24, "hit": true},
  "on_click_navigate": null or "https://...",
  "fill_result": {"ok": true, "tag": "input", "type": "text"},
  "png_b64": null or "<base64 PNG>"
}
도구의 고정 스크립트는 주석 표식(/*BROCCOLI_SNAPSHOT*/ · /*BROCCOLI_RECT:N*/ · /*BROCCOLI_FILL*/)으로 구분한다.
"""

from __future__ import annotations

import base64
import json
import re
import socketserver
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from broccoli.core.cdp import accept_key, decode_frame, encode_frame  # noqa: E402

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
PNG_1PX_B64 = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
RECT_RE = re.compile(r"/\*BROCCOLI_RECT:(\d+)\*/")


def _server_frame(payload: bytes, opcode: int = 0x1) -> bytes:
    length = len(payload)
    first = 0x80 | opcode
    if length < 126:
        head = bytes([first, length])
    elif length < 65536:
        head = bytes([first, 126]) + length.to_bytes(2, "big")
    else:
        head = bytes([first, 127]) + length.to_bytes(8, "big")
    return head + payload


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:  # noqa: C901 — 작은 프로토콜 처리
        srv: "FakeCDPServer" = self.server  # type: ignore[assignment]
        conn = self.request
        conn.settimeout(5)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buf += chunk
            if len(buf) > 65536:
                return
        head, _, rest = buf.partition(b"\r\n\r\n")
        lines = head.decode("latin-1", "replace").split("\r\n")
        key = ""
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                if k.strip().lower() == "sec-websocket-key":
                    key = v.strip()
        if not key:
            conn.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
            return
        resp = ("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_key(key)}\r\n\r\n")
        conn.sendall(resp.encode("ascii"))
        conn.settimeout(None)
        srv.add_conn(conn)
        data = bytearray(rest)
        try:
            while True:
                frame = decode_frame(bytes(data), 0)
                if frame is None:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data.extend(chunk)
                    continue
                opcode, _fin, payload, nxt = frame
                del data[:nxt]
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    srv.send_raw(conn, _server_frame(payload, opcode=0xA))
                    continue
                if opcode != 0x1:
                    continue
                try:
                    msg = json.loads(payload.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(msg, dict):
                    srv.dispatch(msg)
        except OSError:
            pass
        finally:
            srv.remove_conn(conn)


class FakeCDPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, user_data_dir: Path | str, launch_argv: list[str] | None = None):
        self.user_dir = Path(user_data_dir)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.work_dir = self.user_dir.parent
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conns: list = []
        self.url = "about:blank"
        self.title = ""
        self.text = ""
        self.elements: list = []
        argv = list(launch_argv or [])
        state_path = self.work_dir / "fake_state.json"
        state: dict = {}
        try:
            if state_path.is_file():
                state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        state.setdefault("launches", [])
        state.setdefault("navigations", [])
        state.setdefault("clicks", [])
        state.setdefault("keys", [])
        state.setdefault("fills", [])
        state.setdefault("dialogs", [])
        state.setdefault("closed", 0)
        state["launches"].append({"argv": argv, "headless": any(a.startswith("--headless") for a in argv)})
        self.state = state
        super().__init__(("127.0.0.1", 0), _Handler)
        self.port = self.server_address[1]
        self.write_state()
        try:
            (self.user_dir / "DevToolsActivePort").write_text(
                f"{self.port}\n/devtools/browser/fake-browser-{id(self)}\n", encoding="utf-8")
        except OSError:
            pass

    # ── 상태 파일 ──────────────────────────────────────────
    def write_state(self) -> None:
        with self.lock:
            self.state["url"] = self.url
            try:
                (self.work_dir / "fake_state.json").write_text(
                    json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass

    def read_page_cfg(self) -> dict:
        path = self.work_dir / "fake_page.json"
        try:
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except (OSError, ValueError):
            pass
        return {}

    def page_for(self, url: str) -> dict:
        cfg = self.read_page_cfg()
        pages = cfg.get("pages") if isinstance(cfg.get("pages"), dict) else {}
        page = pages.get(url)
        if not isinstance(page, dict):
            page = cfg.get("default") if isinstance(cfg.get("default"), dict) else {}
        return {
            "title": str(page.get("title") or ""),
            "text": str(page.get("text") or ""),
            "els": page.get("els") if isinstance(page.get("els"), list) else [],
        }

    # ── 연결 관리 ─────────────────────────────────────────
    def add_conn(self, conn) -> None:
        with self.lock:
            self.conns.append(conn)

    def remove_conn(self, conn) -> None:
        with self.lock:
            if conn in self.conns:
                self.conns.remove(conn)

    def send_raw(self, conn, raw: bytes) -> None:
        try:
            conn.sendall(raw)
        except OSError:
            pass

    def emit(self, method: str, params: dict) -> None:
        raw = _server_frame(json.dumps({"method": method, "params": params, "sessionId": "S1"},
                                       ensure_ascii=False).encode("utf-8"))
        with self.lock:
            targets = list(self.conns)
        for conn in targets:
            self.send_raw(conn, raw)

    def reply(self, msg_id, result: dict | None = None, error: dict | None = None) -> None:
        obj: dict = {"id": msg_id}
        if error is not None:
            obj["error"] = error
        else:
            obj["result"] = result or {}
        raw = _server_frame(json.dumps(obj, ensure_ascii=False).encode("utf-8"))
        with self.lock:
            targets = list(self.conns)
        for conn in targets:
            self.send_raw(conn, raw)

    # ── 명령 처리 ─────────────────────────────────────────
    def _navigate(self, url: str) -> None:
        page = self.page_for(url)
        with self.lock:
            prev = self.url
            self.url = url
            self.title = page["title"]
            self.text = page["text"]
            self.elements = list(page["els"])
            self.state["navigations"].append(url)
            # v0.5.2 P1: 실제 브라우저처럼 다른 페이지로 이동하면 비밀번호 입력칸 값이 비워진다
            if url != prev:
                self.state["secret_present"] = False
            self.write_state()
        self.emit("Network.requestWillBeSent", {"type": "Document", "request": {"url": url}, "frameId": "F1"})
        self.emit("Page.frameNavigated", {"frame": {"id": "F1", "url": url}})
        self.emit("Page.loadEventFired", {"timestamp": time.time()})

    def dispatch(self, msg: dict) -> None:
        mid = msg.get("id")
        method = str(msg.get("method") or "")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        after = None
        if method == "Browser.close":
            with self.lock:
                self.state["closed"] = int(self.state.get("closed") or 0) + 1
                self.write_state()
            self.reply(mid, {})
            threading.Timer(0.05, self.shutdown).start()
            return
        if method in ("Page.enable", "Runtime.enable", "Network.enable", "Browser.setDownloadBehavior",
                      "Page.setDownloadBehavior", "Page.stopLoading", "Page.handleJavaScriptDialog",
                      "Target.setDiscoverTargets"):
            if method == "Page.handleJavaScriptDialog":
                with self.lock:
                    self.state["dialogs"].append(dict(params))
                    self.write_state()
            self.reply(mid, {})
            return
        if method == "Storage.getCookies":
            with self.lock:
                cookies = [dict(c) for c in self.state.get("cookies", [])]
            self.reply(mid, {"cookies": cookies})
            return
        if method == "Storage.setCookies":
            items = params.get("cookies") if isinstance(params.get("cookies"), list) else []
            with self.lock:
                have = self.state.setdefault("cookies", [])
                for c in items:
                    if not isinstance(c, dict):
                        continue
                    key = (c.get("name"), c.get("domain"), c.get("path"))
                    for i, old in enumerate(have):
                        if (old.get("name"), old.get("domain"), old.get("path")) == key:
                            have[i] = dict(c)
                            break
                    else:
                        have.append(dict(c))
                self.state.setdefault("set_cookies_calls", []).append(len(items))
                self.write_state()
            self.reply(mid, {})
            return
        if method == "Target.getTargets":
            self.reply(mid, {"targetInfos": [{"targetId": "T1", "type": "page", "url": self.url,
                                              "title": self.title, "attached": False}]})
            return
        if method == "Target.createTarget":
            self.reply(mid, {"targetId": "T1"})
            return
        if method == "Target.attachToTarget":
            self.reply(mid, {"sessionId": "S1"})
            return
        if method == "Test.sleep":
            time.sleep(float(params.get("seconds") or 0.3))
            self.reply(mid, {})
            return
        if method == "Page.navigate":
            url = str(params.get("url") or "")
            self.reply(mid, {"frameId": "F1"})
            self._navigate(url)
            return
        if method == "Page.getLayoutMetrics":
            self.reply(mid, {"cssContentSize": {"width": 1280, "height": 900},
                             "layoutViewport": {"clientWidth": 1280, "clientHeight": 900}})
            return
        if method == "Page.captureScreenshot":
            cfg = self.read_page_cfg()
            data = str(cfg.get("png_b64") or PNG_1PX_B64)
            if params.get("format") == "jpeg":
                data = str(cfg.get("jpeg_b64") or PNG_1PX_B64)
            self.reply(mid, {"data": data})
            return
        if method == "Runtime.evaluate":
            expr = str(params.get("expression") or "")
            value = ""
            if "BROCCOLI_SNAPSHOT" in expr:
                with self.lock:
                    snap = {"ok": True, "url": self.url, "title": self.title, "text": self.text,
                            "els": self.elements}
                value = json.dumps(snap, ensure_ascii=False)
            elif "BROCCOLI_RECT" in expr:
                match = RECT_RE.search(expr)
                idx = int(match.group(1)) if match else -1
                cfg = self.read_page_cfg()
                rect = cfg.get("rect") if isinstance(cfg.get("rect"), dict) else {}
                with self.lock:
                    count = len(self.elements)
                if idx < 0 or idx >= count or rect.get("ok") is False:
                    value = json.dumps({"ok": False, "err": "no_el"})
                else:
                    value = json.dumps({"ok": True, "x": rect.get("x", 120), "y": rect.get("y", 240),
                                        "w": rect.get("w", 80), "h": rect.get("h", 24),
                                        "hit": rect.get("hit", True)}, ensure_ascii=False)
            elif "BROCCOLI_FILL" in expr:
                cfg = self.read_page_cfg()
                with self.lock:
                    self.state["fills"].append(expr)
                    self.write_state()
                res = cfg.get("fill_result") if isinstance(cfg.get("fill_result"), dict) else None
                value = json.dumps(res or {"ok": True, "tag": "input", "type": "text"}, ensure_ascii=False)
            elif "BROCCOLI_SECRET_FOCUS" in expr:
                kind = "password" if '"password"' in expr else "username"
                cfg = self.read_page_cfg()
                res = cfg.get("secret_focus_result") if isinstance(cfg.get("secret_focus_result"), dict) else None
                with self.lock:
                    self.state.setdefault("secret_focus", []).append(kind)
                    self.write_state()
                value = json.dumps(res or {"ok": True, "tag": "input", "type": kind}, ensure_ascii=False)
            elif "BROCCOLI_SECRET_PRESENT" in expr:
                with self.lock:
                    present = bool(self.state.get("secret_present"))
                value = "1" if present else "0"
            self.reply(mid, {"result": {"type": "string", "value": value}})
            return
        if method == "Input.dispatchMouseEvent":
            with self.lock:
                self.state["clicks"].append({"type": params.get("type"), "x": params.get("x"),
                                             "y": params.get("y")})
                self.write_state()
            self.reply(mid, {})
            if params.get("type") == "mouseReleased":
                cfg = self.read_page_cfg()
                target = cfg.get("on_click_navigate")
                if isinstance(target, str) and target:
                    self._navigate(target)
            return
        if method == "Input.insertText":
            import hashlib
            text = str(params.get("text") or "")
            with self.lock:
                kind = (self.state.get("secret_focus") or ["password"])[-1]
                self.state.setdefault("secret_inputs", []).append(
                    {"len": len(text), "sha": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
                     "kind": kind})
                if kind == "password":
                    self.state["secret_present"] = True   # 비밀번호 칸에 값이 남은 상태로 흉내
                self.write_state()
            self.reply(mid, {})
            return
        if method == "Input.dispatchKeyEvent":
            with self.lock:
                self.state["keys"].append({"type": params.get("type"), "key": params.get("key")})
                self.write_state()
            self.reply(mid, {})
            return
        self.reply(mid, error={"code": -32601, "message": f"fake browser: unknown method {method}"})


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    user_dir = ""
    for item in argv:
        if item.startswith("--user-data-dir="):
            user_dir = item.split("=", 1)[1].strip('"')
    if not user_dir:
        print("fake_browser: --user-data-dir=<프로필 폴더> 필요", file=sys.stderr)
        return 2
    server = FakeCDPServer(Path(user_dir), launch_argv=argv)
    try:
        server.serve_forever(poll_interval=0.05)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
