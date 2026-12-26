"""v0.9.0 Phase 0~1 회귀 테스트 — PTT 래치·훅 뗌 처리·검증 다중 근거·정리 책임·잡 상태/워치독·비블로킹 API.

실제 마이크·키보드·LLM 없이 재현 가능한 것만 다룬다(실기기 실측은 릴리즈 검증 기록에 남긴다).
"""

from __future__ import annotations

import json
import socket
import struct
import threading
import time

import pytest
from PIL import Image

from broccoli.api.app import create_app
from broccoli.core import command_bus as bus_core
from broccoli.core import drive, overlay, runner, voice, win_hooks
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import ToolContext, ToolError
from broccoli.tools import drive as drive_tools


@pytest.fixture(autouse=True)
def _clean_state():
    drive.release_pc_lock()
    overlay.reset_for_tests()
    voice.reset_buses()
    voice.presence.reset()
    yield
    drive.release_pc_lock()
    drive.reset_controllers()
    overlay.reset_for_tests()
    voice.reset_buses()
    voice.presence.reset()


def make_pcm(seconds: float = 0.5, amp: int = 2000) -> bytes:
    n = int(16000 * seconds)
    return struct.pack("<" + "h" * n, *([amp, -amp] * (n // 2)))


class Recorder:
    """stop_event 를 기다렸다가 pcm 을 돌려주는 가짜 녹음기."""

    def __init__(self, pcm: bytes | None = None, error: Exception | None = None, delay: float = 0.0):
        self.pcm = make_pcm() if pcm is None else pcm
        self.error = error
        self.delay = delay
        self.stopped = False

    def record(self, stop_event, max_seconds: float = 30.0) -> bytes:
        stop_event.wait(self.delay if self.delay else 30.0)
        if self.error is not None:
            raise self.error
        return self.pcm

    def stop(self) -> None:
        self.stopped = True


class Executor:
    def __init__(self):
        self.calls = []

    def execute(self, action):
        self.calls.append(action)
        return action.get("result") or "실행했습니다"


def make_engine(settings, *, text="아래로 내려", recorder=None, transcribe=None, **kw):
    shown = []
    thinking = []
    holds = []
    ex = Executor()
    rec = recorder or Recorder()
    engine = voice.VoiceEngine(
        settings,
        recorder_factory=(kw.pop("recorder_factory", None) or (lambda: rec)),
        transcribe_fn=(transcribe or (lambda wav: text)),
        foreground_fn=(lambda: "other"),
        overlay_show=lambda t: shown.append(t),
        overlay_hold=lambda t: holds.append(t),
        overlay_hide=lambda: holds.append("<hide>"),
        overlay_thinking=(kw.pop("overlay_thinking", None) or (lambda t, ttl=None: thinking.append(t))),
        overlay_clear_badge=lambda: None,
        executor=ex,
        ai_starter=kw.pop("ai_starter", lambda t: "run_fake"),
        auto_timers=kw.pop("auto_timers", False),
        **kw,
    )
    return engine, ex, shown, thinking, holds, rec


def wait_until(pred, timeout=3.0, step=0.01):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(step)
    return bool(pred())


# ── 1. 훅: 수식키를 먼저 떼도 PTT 가 끝난다 · 핫키 입력은 사용자 개입으로 보지 않는다 ──
def _hook(events, hotkey="shift+q"):
    return win_hooks.HookThread(
        hotkey,
        on_down=lambda: events.append("down"),
        on_up=lambda: events.append("up"),
        on_user_input=lambda: events.append("user"),
        on_escape=lambda: events.append("esc"),
    )


def test_hotkey_release_after_modifier_released_still_ends_ptt():
    ev = []
    h = _hook(ev)
    h._on_key(0x10, False, mods=set(), now=10.0)              # Shift 누름
    h._on_key(ord("Q"), False, mods={"shift"}, now=10.02)     # Shift+Q → PTT 시작
    h._on_key(0x10, True, mods=set(), now=10.6)               # Shift 를 먼저 뗌
    h._on_key(ord("Q"), True, mods=set(), now=10.65)          # Q 를 나중에 뗌(수식키 없음)
    assert ev == ["down", "up"], ev
    assert h._down is False


def test_hotkey_mouse_button_release_pairs_without_modifiers():
    ev = []
    h = _hook(ev, "mouse:x1")
    h._on_mouse(0x020B, button="x1", now=1.0)
    h._on_mouse(0x020C, button="x1", now=1.4)
    assert ev == ["down", "up"]
    # 핫키가 아닌 마우스 클릭은 사용자 개입으로 남는다
    h._on_mouse(0x0201, button="", now=1.5)
    assert ev == ["down", "up", "user"]


def test_hotkey_stale_down_resets_and_ptt_works_again():
    ev = []
    h = _hook(ev)
    h._on_key(ord("Q"), False, mods={"shift"}, now=100.0)     # down
    assert ev == ["down"]
    # 뗌 이벤트를 영영 못 받은 상황: 32초 뒤 새 누름은 자동 해제 후 다시 시작된다
    h._on_key(ord("Q"), False, mods={"shift"}, now=100.0 + win_hooks.DOWN_MAX_S + 1.0)
    assert ev == ["down", "down"]
    h._on_key(ord("Q"), True, mods=set(), now=200.0)
    assert ev == ["down", "down", "up"] and h._down is False


def test_ptt_hotkey_press_is_not_reported_as_user_input():
    ev = []
    h = _hook(ev)
    h._on_key(0x10, False, mods=set(), now=1.0)               # Shift: 수식키 단독 → 무시
    h._on_key(ord("Q"), False, mods={"shift"}, now=1.01)      # Q down: 핫키 → down 만
    h._on_key(ord("W"), False, mods={"shift"}, now=1.2)       # 다른 키 입력은 사용자 개입
    h._on_key(ord("Q"), True, mods=set(), now=1.5)
    assert ev == ["down", "user", "up"], ev


# ── 2. PTT 상태 기계: 뗌-선행 경합·상한 자동 마무리·200회 스트레스 ───────────────
def test_up_before_down_race_is_serialized_and_never_sticks(settings):
    engine, ex, _shown, _th, _holds, _rec = make_engine(settings)
    engine.request_down()
    engine.request_up()          # 같은 순간에 뗌이 먼저 큐에 들어와도 순서 보장
    engine._intake_q.join()
    assert wait_until(lambda: ex.calls and (engine.bus.snapshot() or {}).get("stage") == bus_core.DONE, 3.0), \
        "발화가 처리되지 않음"
    assert ex.calls[-1]["id"] == "scroll_down"
    assert engine.recording is False
    job = engine.bus.snapshot()
    assert job is None or job["stage"] in bus_core.TERMINAL_STAGES


def test_recording_cap_auto_finishes_and_clears_latch(settings, monkeypatch):
    monkeypatch.setattr(voice, "RECORD_DEADLINE_GRACE_S", 0.02)
    rec = Recorder()
    engine, ex, _shown, _th, _holds, _rec = make_engine(settings, recorder=rec)
    engine.max_record_seconds = 0.05
    assert engine.start_recording() is True
    assert engine.recording is True
    # 키를 떼는 이벤트를 못 받았다고 가정: 상한 타이머가 대신 마무리한다
    assert wait_until(lambda: ex.calls and engine.recording is False
                      and (engine.bus.snapshot() or {}).get("stage") == bus_core.DONE, 3.0), "상한 자동 마무리 실패"
    assert rec.stopped is True
    job = engine.bus.snapshot()
    assert job is not None and job["stage"] == bus_core.DONE
    # 곧바로 다음 발화 가능
    assert engine.start_recording() is True
    assert engine.finish_recording()["ok"] is True


def test_200_random_ptt_sequences_never_lock(settings):
    import random

    rng = random.Random(20261226)
    engine, ex, _shown, _th, _holds, _rec = make_engine(settings)
    t_stress = time.perf_counter()
    done = 0
    for i in range(200):
        mode = rng.choice(("direct", "direct", "queued"))
        if mode == "direct":
            assert engine.start_recording() is True
            if rng.random() < 0.3:
                time.sleep(rng.random() * 0.004)
            res = engine.finish_recording()
            assert res.get("ok") is True, (i, res)
            done += 1
        else:
            engine.request_down()
            engine.request_up()
            engine._intake_q.join()
            assert wait_until(lambda: len(ex.calls) > done, 3.0), f"{i}번째 발화가 멈춤"
            done = len(ex.calls)
        assert engine.recording is False, f"{i}번째 뒤 recording 이 남음"
    print(f"[v090] random PTT 200회: 처리 {done}회, 잠김 0회, elapsed={time.perf_counter() - t_stress:.2f}s")
    assert done == 200
    assert len(ex.calls) == 200


def test_forced_errors_release_state_within_deadline(settings, monkeypatch):
    # ① 마이크 열기 실패
    def bad_factory():
        raise RuntimeError("마이크를 찾지 못했어요.")

    engine = voice.VoiceEngine(settings, recorder_factory=bad_factory, transcribe_fn=lambda w: "x",
                               overlay_show=lambda t: None, overlay_hold=lambda t: None, auto_timers=False)
    assert engine.start_recording() is False and engine.recording is False

    # ② 전사 예외
    def boom(wav):
        raise RuntimeError("모델 오류")

    eng2, _ex2, _s2, _t2, _h2, _r2 = make_engine(settings, transcribe=boom)
    eng2.start_recording()
    r2 = eng2.finish_recording()
    assert r2["ok"] is False and eng2.recording is False
    assert eng2.bus.snapshot()["stage"] == bus_core.FAILED

    # ③ 전사 무응답(타임아웃)
    def slow(wav):
        time.sleep(1.0)
        return "늦음"

    eng3, _ex3, _s3, _t3, _h3, _r3 = make_engine(settings, transcribe=slow, transcribe_timeout=0.05)
    t0 = time.time()
    eng3.start_recording()
    r3 = eng3.finish_recording()
    assert r3["error_kind"] == "timeout" and time.time() - t0 < 1.0
    assert eng3.recording is False
    assert eng3.bus.snapshot()["stage"] == bus_core.FAILED
    # 오류 뒤 바로 다시 발화할 수 있다
    eng3.transcribe_fn = lambda w: "아래로 내려"
    eng3.start_recording()
    assert eng3.finish_recording()["ok"] is True


# ── 3. PTT 중 Drive 취소: 일시정지(paused)가 아니라 선점 취소로 끝난다 ──────────────
def test_ptt_during_drive_cancels_instead_of_pausing(settings, monkeypatch):
    started, canceled = [], []
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: started.append(rid) or None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: canceled.append(rid) or True)
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "현재 대화")
    finally:
        conn.close()
    rid = voice.start_ai_drive(settings, "이전 작업", session_id=sess["id"])
    ctl = drive.controller_for(settings)
    assert ctl.drive_running is True and ctl.owner_run_id == rid

    engine, ex, _shown, _th, _holds, _rec = make_engine(settings)
    events = []
    hook = win_hooks.HookThread(
        "shift+q",
        on_down=lambda: (events.append("down"), engine.request_down()),
        on_up=lambda: (events.append("up"), engine.request_up()),
        on_user_input=(lambda: ctl.note_user_input() if ctl.drive_running and not engine.recording else None),
    )
    hook._on_key(0x10, False, mods=set(), now=1.0)
    hook._on_key(ord("Q"), False, mods={"shift"}, now=1.01)
    engine._intake_q.join()
    # 키 입력만으로 Drive 가 paused 되지 않는다(핫키는 사용자 개입이 아니다)
    assert ctl.paused is False
    assert canceled == [rid], canceled
    assert ctl.drive_running is False
    assert engine.recording is True
    hook._on_key(ord("Q"), True, mods=set(), now=1.3)   # Shift 먼저 뗀 뒤 Q 뗌
    assert wait_until(lambda: ex.calls, 3.0)
    assert ex.calls[-1]["id"] == "scroll_down"
    assert ctl.paused is False


# ── 4. drive_verify 다중 근거: 제목만으로 판단 불가(null) ──────────────────────────
def _ctl(fg=None, elements=None):
    backend = type("B", (), {"screen_rect": lambda self: (0, 0, 800, 600)})()
    ctl = drive.DriveController(backend=backend, capture=lambda t: Image.new("RGB", (64, 36), (9, 9, 9)),
                                now_fn=lambda: 100.0)
    ctl.foreground_fn = (lambda: fg) if fg else (lambda: {"process": "chrome.exe", "title": ""})
    if elements is not None:
        ctl.uia_elements_fn = lambda timeout=0: elements
    return ctl


def test_verify_title_only_unknown_is_null_not_failure():
    # 실제 제보 상황: 요청한 영상은 열렸지만 창 제목이 'YouTube - Chrome' 뿐인 경우
    ctl = _ctl({"process": "chrome.exe", "title": "YouTube - Chrome"})
    out = ctl.verify_target("한상현")
    assert out["matched"] is None and out["stopped"] is False and out["attempt"] == 0
    assert "확인할 수 없" in out["message"]
    # null 을 여러 번 불러도 stopped 되지 않는다(헛클릭 정지는 확정 오조작일 때만)
    assert ctl.verify_target("한상현")["matched"] is None
    assert ctl.stopped is False


def test_verify_evidence_text_turns_unknown_into_match():
    ctl = _ctl({"process": "chrome.exe", "title": "YouTube - Chrome"},
               elements=[{"name": "한상현 - YouTube", "control_type": "ControlType.Text", "x": 1, "y": 1, "w": 10, "h": 10}])
    out = ctl.verify_target("한상현")
    assert out["matched"] is True and out["via"] == "text"


def test_verify_content_title_mismatch_is_false_and_stops_after_two():
    ctl = _ctl({"process": "msedge.exe", "title": "빅헤드 - YouTube - Microsoft Edge"})
    first = ctl.verify_target("세계는 요지경 40:17")
    assert first["matched"] is False and first["stopped"] is False and first["attempt"] == 1
    second = ctl.verify_target("세계는 요지경 40:17")
    assert second["matched"] is False and second["stopped"] is True and second["attempt"] == 2
    assert "멈췄어요" in second["message"]


def test_verify_uses_url_when_available():
    ctl = _ctl({"process": "chrome.exe", "title": "YouTube - Chrome",
                "url": "https://www.youtube.com/watch?v=Bq3UK2akljg&t=446"})
    out = ctl.verify_target("youtube.com/watch")
    assert out["matched"] is True and out["via"] == "url"


# ── 5. 정리 책임 이전: runner 종료 콜백이 점유·컨트롤러를 푼다 ────────────────────────
def test_run_terminal_releases_lease_and_controller(settings, monkeypatch):
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: None)
    rid = voice.start_ai_drive(settings, "테스트 작업", session_id="")
    ctl = drive.controller_for(settings)
    assert drive.pc_lock_owner()["owner"] == rid and ctl.drive_running is True
    # 새 작업이 아닌 경우(다른 run 이 소유)에는 old run 종료로 새 작업을 건드리지 않는다
    voice.on_run_terminal(settings, "r_other", "completed")
    assert drive.pc_lock_owner()["owner"] == rid and ctl.drive_running is True
    voice.on_run_terminal(settings, rid, "canceled", message="사용자가 응답을 중지했어요.")
    assert drive.pc_lock_owner() == {}
    assert ctl.drive_running is False and ctl.owner_run_id == ""


def test_job_timeout_watchdog_releases_everything(settings, monkeypatch):
    called = []
    monkeypatch.setattr(voice, "cancel_active_drive", lambda s: called.append(s) or "")
    engine, _ex, shown, _th, _holds, _rec = make_engine(settings)
    engine.bus.set_on_timeout(engine._on_job_timeout)
    job = engine.bus.begin(kind="ptt", session_id="", text="")
    # 작업 단계로 옮기고 아주 짧은 마감을 건다
    engine.bus.set_stage(job["id"], bus_core.WORKING, detail="테스트", timeout_s=0.05)
    assert wait_until(lambda: engine.bus.snapshot()["stage"] == bus_core.FAILED, 2.0)
    assert engine.bus.snapshot()["message"] == bus_core.JOB_TIMEOUT_MESSAGE
    assert called, "워치독이 실행 취소를 부르지 않음"
    assert any("오래 걸려" in s for s in shown)
    assert overlay.snapshot()["thinking"]["visible"] is False


def test_stage_texts_and_overlay_ttl_are_bounded():
    assert overlay.THINKING_BUBBLE_TTL_S <= 30.0  # 200초 매달림 제거
    st = overlay.OverlayState()
    st.show_thinking("실행 중… 2단계", now=0.0, ttl=5.0)
    snap = st.snapshot(4.0)
    assert snap["thinking"]["visible"] is True and snap["thinking"]["text"] == "실행 중… 2단계"
    assert snap["thinking"]["elapsed_s"] == 4
    assert st.snapshot(5.1)["thinking"]["visible"] is False
    st.show_thinking("인식 중…", now=10.0, ttl=20.0)
    st.update_thinking("할 일 정하는 중…", now=11.0)
    s2 = st.snapshot(12.0)
    assert s2["thinking"]["text"] == "할 일 정하는 중…" and s2["thinking"]["elapsed_s"] == 2


# ── 6. 모든 발화가 DB·대화 기록에 남는다 ───────────────────────────────────────────
def test_every_utterance_is_recorded_in_chat(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "열린 대화")
    finally:
        conn.close()
    voice.presence.update(focused=True, view="chat", session_id=sess["id"], now=time.time())
    engine, _ex, _shown, _th, _holds, _rec = make_engine(settings, text="아래로 내려")
    assert engine.start_recording()
    engine.finish_recording()
    conn = connect(settings.db_path)
    try:
        msgs = repo.list_messages(conn, sess["id"])
    finally:
        conn.close()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[0]["content"] == "아래로 내려" and "스크롤" in msgs[1]["content"]

    # AI 로 넘어가는 발화도 실행과 함께 대화 기록에 남는다(기본 ai_starter 경로)
    started, canceled = [], []
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: started.append(rid) or None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: canceled.append(rid) or True)
    try:
        engine2, _ex2, _shown2, _th2, _holds2, _rec2 = make_engine(settings, text="유튜브에서 찾아줘", ai_starter=None)
        assert engine2.start_recording()
        res = engine2.finish_recording()
        assert res["route"] == "ai" and res["started"] is True, res
        conn = connect(settings.db_path)
        try:
            msgs = repo.list_messages(conn, sess["id"])
            run = repo.get_run(conn, res["run_id"])
        finally:
            conn.close()
        assert msgs[-1]["role"] == "user" and msgs[-1]["content"] == "유튜브에서 찾아줘"
        assert msgs[-1]["run_id"] == res["run_id"] and run["session_id"] == sess["id"]
        assert started == [res["run_id"]]
    finally:
        monkeypatch.undo()


# ── 7. API: 블로킹 핸들러 해소 + 전사 중 상태 조회 100ms 이내 + SSE ───────────────────
def test_voice_routes_are_sync_handlers():
    import inspect

    from broccoli.api import routes_voice

    src = inspect.getsource(routes_voice)
    # 상태·설정·전송·PTT 핸들러는 동기(def) → FastAPI 스레드풀에서 실행된다. SSE 만 async.
    for name in ("get_voice_status", "put_voice_config", "post_voice_dispatch", "post_voice_ptt",
                 "post_voice_confirm", "post_stt_test"):
        assert f"    def {name}(" in src, name
    assert "async def voice_events" in src


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_status_stays_fast_while_transcribing(settings):
    import uvicorn
    import httpx

    gate = threading.Event()

    def slow_transcribe(wav):
        gate.wait(3.0)
        return "아래로 내려"

    # 런타임을 먼저 만든 뒤 엔진을 가짜로 바꿔 끼운다(실제 마이크·Whisper 없이)
    rt = voice.runtime_for(settings)
    engine, ex, _shown, _th, _holds, _rec = make_engine(settings, transcribe=slow_transcribe, auto_timers=True)
    rt.engine = engine
    assert engine.start_recording() is True

    port = _free_port()
    app = create_app(settings)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", access_log=False)
    server = uvicorn.Server(config)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    assert wait_until(lambda: server.started, 5.0), "임시 서버가 뜨지 않음"
    base = f"http://127.0.0.1:{port}"
    headers = {"Authorization": f"Bearer {settings.token}"}
    try:
        # v0.9.0 CI 안정화: 첫 HTTP 요청·FastAPI 스레드풀 기동 비용을 빼고 "전사 중" 지연만 잰다.
        warm = httpx.get(base + "/api/voice/status", headers=headers, timeout=5.0)
        assert warm.status_code == 200
        t_h = time.perf_counter()
        assert httpx.get(base + "/api/health", headers=headers, timeout=5.0).status_code == 200
        health_ms = (time.perf_counter() - t_h) * 1000.0  # HTTP 기본 비용(핸들러 없음) 진단용
        up_result = {}

        def call_up():
            try:
                r = httpx.post(base + "/api/voice/ptt", headers=headers, json={"action": "up"}, timeout=10.0)
                up_result["status"] = r.status_code
            except Exception as exc:  # noqa: BLE001
                up_result["error"] = str(exc)

        up_thread = threading.Thread(target=call_up)
        up_thread.start()
        time.sleep(0.25)  # 전사가 진행 중인 시점
        samples: list[float] = []
        r = None
        for _ in range(3):
            t0 = time.perf_counter()
            r = httpx.get(base + "/api/voice/status", headers=headers, timeout=2.0)
            samples.append((time.perf_counter() - t0) * 1000.0)
            assert r.status_code == 200
        elapsed_ms = sorted(samples)[len(samples) // 2]  # 중앙값(CI 러너 지터 완화)
        # v0.9.1 CI 실측: GitHub Windows 러너는 HTTP 왕복 자체가 /api/health 기준 144ms 다.
        # 요구사항("전사 중 상태 조회 100ms 이내")의 본질은 핸들러가 전사에 막히지 않는 것이므로
        # (1) HTTP 없이 핸들러를 직접 불러 100ms 미만인지 (2) HTTP 왕복이 기준값 대비 100ms 이상 늘지 않는지로 본다.
        # HTTP 기준값이 빠른 환경(50ms 미만, 일반 PC)에서는 HTTP 왕복도 그대로 100ms 미만을 요구한다.
        direct: list[float] = []
        for _ in range(3):
            t0 = time.perf_counter()
            voice.voice_status(settings)
            direct.append((time.perf_counter() - t0) * 1000.0)
        direct_ms = sorted(direct)[len(direct) // 2]
        print(f"[v090] 전사 중 /api/voice/status 3회(ms)={[round(x, 1) for x in samples]}, "
              f"median={elapsed_ms:.1f}ms, job={r.json()['job']['stage']}, http 기준(/api/health)={health_ms:.1f}ms, "
              f"핸들러 직접 호출 3회(ms)={[round(x, 1) for x in direct]}, median={direct_ms:.1f}ms")
        assert direct_ms < 100.0, f"전사 중 voice_status 직접 호출 중앙값이 {direct_ms:.1f}ms (샘플 {direct})"
        if health_ms >= 50.0:  # HTTP 왕복 자체가 느린 CI 러너
            extra = elapsed_ms - health_ms
            assert extra < 100.0, f"HTTP 기준값({health_ms:.1f}ms)보다 상태 조회가 {extra:.1f}ms 더 걸림 (샘플 {samples})"
        else:
            assert elapsed_ms < 100.0, f"전사 중 상태 조회 중앙값이 {elapsed_ms:.1f}ms 로 느림 (샘플 {samples})"
        job = r.json()["job"]
        assert job["stage"] == bus_core.TRANSCRIBING
        # SSE 토큰은 쿼리로도 허용된다(EventSource 용)
        with httpx.stream("GET", base + f"/api/voice/events?token={settings.token}", timeout=3.0) as sr:
            assert sr.status_code == 200
            first = next(sr.iter_lines())
            assert first == "event: job"
        gate.set()
        up_thread.join(5.0)
        assert up_result.get("status") == 200, up_result
        assert ex.calls and ex.calls[-1]["id"] == "scroll_down"
    finally:
        gate.set()
        server.should_exit = True
        th.join(3.0)


def test_voice_events_require_auth(client):
    assert client.get("/api/voice/events").status_code == 401


# ── 8. 잡 상태 API + LeaseManager ────────────────────────────────────────────────
def test_status_includes_job_and_lease_has_ttl(settings, client, auth):
    engine, _ex, _shown, _th, _holds, _rec = make_engine(settings)
    engine.start_recording()
    r = client.get("/api/voice/status", headers=auth)
    data = r.json()
    assert data["recording"] is True
    assert data["job"]["stage"] == bus_core.LISTENING
    assert data["pc_lock"]["owner"].startswith("mic:")
    assert data["pc_lock"]["expires_at"] > data["pc_lock"]["since"]
    engine.finish_recording()
    data2 = client.get("/api/voice/status", headers=auth).json()
    assert data2["job"]["stage"] == bus_core.DONE and data2["recording"] is False


def test_lease_expires_and_renews():
    now = {"t": 1000.0}
    mgr = drive._LeaseManager(now_fn=lambda: now["t"])
    lease = mgr.acquire("run_a", session_id="s1", kind="drive", scope="desktop", ttl=30.0)
    assert mgr.held_by("run_a") and lease["owner"] == "run_a"
    now["t"] += 29.0
    assert mgr.held_by("run_a") is True
    assert mgr.renew("run_a", ttl=30.0) is True
    now["t"] += 29.0
    assert mgr.held_by("run_a") is True          # 연장됐으므로 아직 유효
    now["t"] += 2.0
    assert mgr.owner() == {}                      # 갱신 없이 TTL 초과 → 회수
    mgr.acquire("run_b", ttl=10.0)
    with pytest.raises(drive._LeaseBusyError):
        mgr.acquire("run_c", ttl=10.0)
    mgr.acquire("run_c", force=True, ttl=10.0)
    assert mgr.owner()["owner"] == "run_c"


def test_drive_tool_owner_check_respects_lease(settings, monkeypatch):
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: True)
    rid = voice.start_ai_drive(settings, "작업", session_id="")
    ctl = drive.controller_for(settings)
    with pytest.raises(ToolError):
        drive_tools._check_pc_owner(ToolContext(settings=settings, conn=None, run_id="other"), ctl)
    drive_tools._check_pc_owner(ToolContext(settings=settings, conn=None, run_id=rid), ctl)
    # 도구 호출이 소유자이면 만료가 연장된다
    before = drive.pc_lock_owner()["expires_at"]
    time.sleep(0.01)
    drive.renew_pc_lock(rid)
    assert drive.pc_lock_owner()["expires_at"] >= before


# ── 9. v0.9.0 실측 시나리오(자동): Shift 먼저 떼기 20/20 · PTT 중 Drive 취소 1초 이내 ──
def test_shift_first_release_twenty_times_all_finalize(settings):
    engine, ex, _shown, _th, _holds, _rec = make_engine(settings, auto_timers=True)
    hook = win_hooks.HookThread("shift+q", on_down=engine.request_down, on_up=engine.request_up,
                                on_user_input=lambda: None)
    t0 = time.perf_counter()
    for i in range(20):
        hook._on_key(0x10, False, mods=set(), now=10.0 + i)
        hook._on_key(ord("Q"), False, mods={"shift"}, now=10.01 + i)
        assert wait_until(lambda: engine.recording, 2.0), f"{i}번째 누름이 시작되지 않음"
        if i % 2:
            time.sleep(0.02)  # 누르고 있는 시간을 조금씩 다르게
        hook._on_key(0x10, True, mods=set(), now=10.2 + i)       # Shift 를 먼저 뗌
        hook._on_key(ord("Q"), True, mods=set(), now=10.21 + i)  # Q 를 나중에 뗌
        assert wait_until(lambda n=i: len(ex.calls) == n + 1 and engine.recording is False, 3.0), \
            f"{i}번째 뗌이 처리되지 않음(호출 {len(ex.calls)})"
    elapsed = time.perf_counter() - t0
    print(f"[v090] Shift-먼저-떼기 20/20 정상, elapsed={elapsed:.2f}s")
    assert len(ex.calls) == 20 and ex.calls[-1]["id"] == "scroll_down"
    assert engine.recording is False and hook._down is False
    assert elapsed < 10.0, elapsed


def test_ptt_cancels_active_drive_within_one_second(settings, monkeypatch):
    started, canceled = [], []
    monkeypatch.setattr(runner, "start_run_thread", lambda s, rid: started.append(rid) or None)
    monkeypatch.setattr(runner, "request_cancel", lambda rid: canceled.append(rid) or True)
    times = []
    for i in range(5):
        rid = voice.start_ai_drive(settings, f"작업 {i}", session_id="")
        ctl = drive.controller_for(settings)
        assert ctl.drive_running is True and drive.pc_lock_owner()["owner"] == rid
        engine, ex, _shown, _th, _holds, _rec = make_engine(settings, text="아래로 내려")
        t0 = time.perf_counter()
        engine.request_down()
        engine._intake_q.join()
        elapsed = time.perf_counter() - t0
        times.append(elapsed)
        assert canceled and canceled[-1] == rid, canceled
        assert ctl.drive_running is False, "취소 뒤 Drive 상태가 남음"
        # 녹음 중에는 마이크가 점유자다(음성 선점)
        assert str(drive.pc_lock_owner().get("owner") or "").startswith("mic:")
        assert engine.recording is True
        engine.request_up()
        engine._intake_q.join()
        assert wait_until(lambda: len(ex.calls) == 1 and engine.recording is False, 2.0), \
            f"{i}: recording={engine.recording} calls={len(ex.calls)} job={(engine.bus.snapshot() or {}).get('stage')} " \
            f"shown={_shown} events={engine.events[-3:]}"
    print(f"[v090] PTT 중 Drive 취소 5회(ms): {[round(t * 1000, 1) for t in times]}")
    assert drive.pc_lock_owner() == {}, f"발화가 끝났는데 점유가 남음: {drive.pc_lock_owner()}"
    assert max(times) < 1.0, f"취소가 1초를 넘음: {times}"
