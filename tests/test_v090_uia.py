"""v0.9.0 Phase 2a 회귀 테스트 — 상주 UIA 호스트 프로토콜·캐시·비밀번호 칸 가림·라우팅 사다리·좌표 없는 Invoke."""

from __future__ import annotations

import io
import json
import threading

import pytest
from PIL import Image

from broccoli.core import drive, overlay, ui_route, uia_host, win_uia


@pytest.fixture(autouse=True)
def _clean():
    overlay.reset_for_tests()
    drive.release_pc_lock()
    drive.reset_controllers()
    yield
    uia_host.reset_for_tests(None)
    overlay.reset_for_tests()
    drive.release_pc_lock()
    drive.reset_controllers()


class FakeProc:
    """표준 입출력만 흉내 내는 가짜 PowerShell 프로세스(미리 정한 응답 줄을 차례로 돌려준다)."""

    def __init__(self, lines=None):
        self.stdout = io.BytesIO(b"".join((json.dumps(x, ensure_ascii=False) + "\n").encode("utf-8") for x in (lines or [])))
        self.stdin = io.BytesIO()
        self.returncode = None
        self.terminated = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = 0

    def wait(self, timeout=None):
        self.returncode = 0 if self.returncode is None else self.returncode
        return 0

    def kill(self):
        self.returncode = -9


def _sent(proc) -> list[dict]:
    raw = proc.stdin.getvalue().decode("utf-8", "replace")
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def _element(name, ctype="ControlType.Button", x=10, y=20, w=80, h=30, **kw) -> dict:
    el = {"name": name, "control_type": ctype, "x": x, "y": y, "w": w, "h": h, "enabled": True,
          "focused": False, "password": False, "patterns": [], "value": "", "text_only": False}
    el.update(kw)
    return el


def test_uia_host_snapshot_parses_elements_masks_password_and_caches():
    raw = [
        _element("저장", patterns=["invoke"], index=0),
        _element("비밀번호", "ControlType.Edit", y=60, w=200, password=True, patterns=["value"], value="1234", index=1),
        _element("", "ControlType.Edit", y=100, w=200, patterns=[], value="이름없음 값", index=2),
    ]
    proc = FakeProc([
        {"ok": True, "token": "T1", "elements": raw, "snapshot_hwnd": 77},
        {"ok": True, "did": "invoke"},
        {"ok": True, "token": "T2", "elements": [_element("저장", index=0)], "snapshot_hwnd": 78},
    ])
    args_seen = []
    host = uia_host.UiaHost(popen=lambda args: args_seen.append(args) or proc, snapshot_cache_s=5.0)
    snap = host.snapshot(timeout=1.0)
    assert snap["ok"] is True
    assert args_seen and args_seen[0][0] == "powershell"  # 한 번만 프로세스를 띄운다
    assert len(snap["elements"]) == 2  # 이름도 값도 없는 빈 항목은 버림
    btn, pw = snap["elements"]
    assert btn["patterns"] == ["invoke"] and btn["_via"] == "uia_host"
    assert btn["_token"] == "T1" and btn["_index"] == 0
    assert pw["password"] is True and pw["value"] == ""          # 비밀번호 칸 값 미수집
    sent = _sent(proc)
    assert sent[0]["op"] == "ping" and len(sent) == 2 and sent[1]["op"] == "snapshot"  # 시작 핸드셰이크 1줄 + 조회 1줄

    # 같은 화면 재조회는 캐시 사용(요청을 보내지 않는다)
    snap2 = host.snapshot(timeout=1.0)
    assert snap2.get("cached") is True and snap2["token"] == "T1" and len(_sent(proc)) == 2

    # 동작을 보내면 요청 전송 + 캐시 무효화 + 다음 조회는 새 스냅샷
    res = host.invoke("T1", 0, "invoke")
    assert res["ok"] is True and res["did"] == "invoke"
    assert _sent(proc)[-1] == {"op": "invoke", "token": "T1", "index": 0, "action": "invoke", "value": ""}
    snap3 = host.snapshot(timeout=1.0)
    assert snap3.get("cached") is False and snap3["token"] == "T2"
    assert len(args_seen) == 1
    host.stop()


def test_uia_host_timeout_and_eof_report_failure():
    class BlockingOut:
        def __init__(self):
            self.ev = threading.Event()

        def readline(self):
            self.ev.wait(5.0)
            return b""

    proc = FakeProc()
    proc.stdout = BlockingOut()
    host = uia_host.UiaHost(popen=lambda args: proc, snapshot_cache_s=0.0)
    res = host.snapshot(timeout=0.2)
    assert res["ok"] is False and res["error"] == "timeout" and res["elements"] == []
    assert proc.terminated is True and host._proc is None

    eof_proc = FakeProc([])
    host2 = uia_host.UiaHost(popen=lambda args: eof_proc, snapshot_cache_s=0.0)
    res2 = host2.snapshot(timeout=1.0)
    assert res2["ok"] is False and res2["error"] in ("eof", "empty")
    assert eof_proc.terminated is True


def test_ui_route_filters_containers_and_picks_smallest_match():
    els = [
        {"name": "저장 - 메모장", "control_type": "ControlType.Window", "x": 0, "y": 0, "w": 800, "h": 600,
         "patterns": [], "_token": "T", "_index": 0, "_via": "uia_host"},
        {"name": "저장", "control_type": "ControlType.Text", "x": 5, "y": 5, "w": 300, "h": 30,
         "patterns": [], "_token": "T", "_index": 1, "_via": "uia_host"},
        {"name": "저장", "control_type": "ControlType.Button", "x": 100, "y": 200, "w": 80, "h": 30,
         "patterns": ["invoke"], "_token": "T", "_index": 2, "_via": "uia_host"},
    ]
    hits = ui_route.match_elements("저장", els)
    assert [h["_index"] for h in hits] == [2, 1]  # 창(컨테이너) 제외, 작은 면적 우선
    assert ui_route.pick_action(hits[0]) == "invoke"
    assert ui_route.pick_action(hits[1]) == ""
    assert ui_route.match_elements("저장", [{"name": "비밀번호", "control_type": "ControlType.Edit",
                                              "password": True, "value": "1234", "x": 0, "y": 0, "w": 10, "h": 10}]) == []

    assert ui_route.strategy_for(web=True, dom_ready=True, recipe_ready=True) == [
        "dom", "recipe", "shortcut", "uia", "coords"]
    assert ui_route.strategy_for(web=True, dom_ready=False, recipe_ready=False) == ["shortcut", "uia", "coords"]
    assert ui_route.strategy_for(web=False, recipe_ready=True) == ["recipe", "uia", "shortcut", "coords"]
    assert ui_route.strategy_for(web=False, uia_ready=False) == ["shortcut", "coords"]


class _FakeHost:
    def __init__(self, elements=None):
        self.elements = elements if elements is not None else [
            _element("저장", patterns=["invoke"], _token="T9", _via="uia_host", _index=4),
            _element("저장 안 함", x=200, y=200, w=90, h=30, patterns=["invoke"], _token="T9", _via="uia_host", _index=5),
        ]
        self.invoked = []
        self.stopped = 0

    def snapshot(self, timeout=1.5, fresh=False):
        return {"ok": True, "token": "T9", "elements": [dict(e) for e in self.elements]}

    def invoke(self, token, index, action="invoke", value="", timeout=2.0):
        self.invoked.append((token, index, action, value))
        return {"ok": True, "did": action}

    def stop(self):
        self.stopped += 1


def test_uia_find_and_act_use_persistent_host():
    fh = _FakeHost()
    uia_host.reset_for_tests(fh)
    r = ui_route.uia_find("저장")
    assert r["found"] is True and r["action"] == "invoke"
    assert r["token"] == "T9" and r["index"] == 4  # '저장' 정확/작은 면적 우선(저장 안 함은 fuzzy 후보)
    res = ui_route.uia_act(r)
    assert res["ok"] is True and fh.invoked == [("T9", 4, "invoke", "")]
    # 동작 패턴이 없으면 좌표 클릭으로 넘기라고 알려 준다
    r2 = dict(r, action="", patterns=[])
    assert ui_route.uia_act(r2) == {"ok": False, "error": "no_pattern"}
    # 호스트가 꺼져 있으면 fail-safe
    uia_host.reset_for_tests(_FakeHost([]))
    assert ui_route.uia_find("없는것")["found"] is False


class _Backend:
    def __init__(self):
        self.clicks = []
        self.keys = []

    def screen_rect(self):
        return (0, 0, 320, 240)

    def foreground_info(self):
        return {"process": "notepad.exe", "title": "제목 없음 - 메모장"}

    def mouse_click(self, **kw):
        self.clicks.append(kw)

    def send_keys(self, tokens, repeat=1):
        self.keys.append((tokens, repeat))


def _ctl(backend=None):
    backend = backend or _Backend()
    ctl = drive.DriveController(backend=backend, capture=lambda target="screen": Image.new("RGB", (320, 240), (9, 9, 9)),
                                screen_size_fn=lambda: (0, 0, 320, 240))
    ctl.start_drive_run()
    ctl.take_screenshot()
    return ctl, backend


def test_drive_find_uses_uia_invoke_without_coordinate_click(monkeypatch, settings):
    ctl, backend = _ctl()
    # 좌표보다 먼저: 상주 UIA 요소(동작 패턴 포함)
    from broccoli.core import uia_host as uh
    fh = _FakeHost([_element("저장", x=100, y=120, patterns=["invoke"], _token="TZ", _via="uia_host", _index=7)])
    uh.reset_for_tests(fh)
    ctl.uia_elements_fn = lambda timeout=1.5: uh.shared().snapshot(timeout)["elements"]
    res = ctl.find_text("저장", click=True)
    assert res["found"] and res["clicked"] is True
    assert res["method"] == "uia_invoke" and res["via"] == "uia_host" and res["patterns"] == ["invoke"]
    assert fh.invoked == [("TZ", 7, "invoke", "")]  # 좌표 클릭 없이 UIA InvokePattern 으로 실행
    assert backend.clicks == []
    ctl.end_drive_run()


def test_drive_find_falls_back_to_click_when_no_pattern_or_invoke_fails(monkeypatch):
    # ① 동작 패턴이 없는 요소(글자만 있는 Text 등) → 기존 좌표 클릭
    ctl, backend = _ctl()
    ctl.uia_elements_fn = lambda timeout=0: [_element("저장", "ControlType.Text", x=100, y=120, w=80, h=30, patterns=[])]
    res = ctl.find_text("저장", click=True)
    assert res["clicked"] and res["method"] == "click" and len(backend.clicks) == 1
    ctl.end_drive_run()

    # ② 패턴은 있지만 Invoke 가 실패(stale 등) → 좌표 클릭으로 폴백
    ctl2, backend2 = _ctl()
    ctl2.uia_elements_fn = lambda timeout=0: [_element("저장", x=100, y=120, w=80, h=30, patterns=["invoke"],
                                                        _via="uia_host", _token="OLD", _index=1)]
    monkeypatch.setattr(win_uia, "host_invoke", lambda *a, **k: {"ok": False, "stale": True})
    res2 = ctl2.find_text("저장", click=True)
    assert res2["clicked"] and res2["method"] == "click" and len(backend2.clicks) == 1
    ctl2.end_drive_run()


def test_drive_find_refuses_uia_invoke_in_terminal_foreground():
    ctl, backend = _ctl()
    ctl.foreground_fn = lambda: {"process": "powershell.exe", "title": "Windows PowerShell"}
    ctl.uia_elements_fn = lambda timeout=0: [_element("저장", patterns=["invoke"], _via="uia_host", _token="T", _index=0)]
    with pytest.raises(drive.DriveGuardError):
        ctl.find_text("저장", click=True)  # H-1: 터미널 앞 창에서는 UIA Invoke 도 거부(좌표 클릭도 없음)
    assert backend.clicks == []
    ctl.end_drive_run()


def test_drive_find_matches_edit_value_and_skips_container_types():
    ctl, _backend = _ctl()
    ctl.uia_elements_fn = lambda timeout=0: [
        _element("YouTube - 검색: 빅헤드", "ControlType.Window", x=0, y=0, w=900, h=600),
        _element("", "ControlType.Edit", x=100, y=10, w=400, h=30, value="youtube.com/results?search_query=빅헤드"),
        _element("검색", "ControlType.Button", x=520, y=10, w=60, h=30, patterns=["invoke"]),
    ]
    res = ctl.find_text("빅헤드")
    assert res["found"] and res["matched"].startswith("youtube.com") and res["control_type"].endswith("Edit")
    ctl.end_drive_run()
