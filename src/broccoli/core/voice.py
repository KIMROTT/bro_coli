"""PTT 음성 제어 엔진.

- 무료 즉시 명령(freefall)과 AI Drive 실행을 연결한다.
- 녹음·전사·실행은 주입 가능(FakeRecorder/FakeSTT)해서 테스트가 실제 마이크·네트워크를 건드리지 않는다.
- 위험 명령 1초 확인, Esc 2회 정지, 사용자 입력 일시정지, 화면 전송 배지는 drive/overlay 모듈과 함께 동작한다.
"""

from __future__ import annotations

import queue
import threading
import time
from pathlib import Path

from ..db import repo
from ..db.connection import connect
from ..llm import fallback as llm_fallback
from ..llm import registry
from ..secrets.vault import Vault
from . import alarm as alarm_core
from . import command_bus as bus_core
from . import drive, freefall, overlay as overlay_core, presence, stt, win_hooks, win_input
from . import win_audio

VOICE_SESSION_TITLE = "음성 명령"
DRIVE_MAX_STEPS = 25
_active_drive_runs: dict[str, str] = {}
_active_drive_sessions: dict[str, str] = {}
_active_runs_lock = threading.Lock()
CONFIRM_SECONDS = 1.0
ALWAYS_CHUNK_SECONDS = 4.0
PREVIEW_INTERVAL_S = 0.5        # v0.9.0: 부분 인식 간격(대형 CUDA 기준, 실측 0.14초)
PREVIEW_MAX_SECONDS = 8.0       # 최근 8초 이하만 부분 인식
PREVIEW_CPU_INTERVAL_S = 1.5    # CPU 소형 모델: 자동 축소(간격 1.5초, 최근 3초)
PREVIEW_CPU_MAX_SECONDS = 3.0
ALWAYS_BLOCK_MAX_S = 30.0       # 상시 모드에서 한 발화 블록의 최대 길이
MIN_SPEECH_BYTES = int(win_audio.SAMPLE_RATE * 2 * win_audio.MIN_SPEECH_SECONDS)  # 0.25초
QUIET_MESSAGE = "소리가 작아요. 조금만 더 크게 말씀해 주세요."
SHORT_PRESS_MESSAGE = "버튼을 길게 누른 채로 말씀해 주세요."
THINKING_MESSAGE = overlay_core.THINKING_TEXT
TRANSCRIBE_TIMEOUT_S = 25.0   # v0.8.6: 전사가 이 시간을 넘으면 멈추고 안내한다(무한 멈춤 방지)
# v0.9.0: 단계별 말풍선 문구(경과 초는 overlay 가 자동으로 붙인다).
STAGE_TRANSCRIBING = "인식 중…"
STAGE_ROUTING = "할 일 정하는 중…"
STAGE_WORKING = "실행 중…"
STAGE_CHECKING = "화면 확인 중…"
PREEMPTED_MESSAGE = "새 명령으로 취소됐어요."
RECORD_DEADLINE_GRACE_S = 0.75   # 녹음 상한(30초) 뒤 자동 마무리까지 여유
# v0.9.0: 상시 모드 끝점 검출(무음이 이만큼 이어지면 발화가 끝난 것으로 본다)
ALWAYS_ENDPOINT_SILENCE_S = 0.6
ALWAYS_CHUNK_STEP_S = 0.25      # 상시 모드에서 마이크 조각을 모으는 단위


class Utterance:
    """PTT 한 번 누름에 해당하는 발화 상태. 공유 불리언 대신 발화마다 따로 들고 다닌다."""

    __slots__ = ("uid", "epoch", "job_id", "session_id", "stop_event", "recorder", "thread",
                 "result_box", "started_at", "deadline", "timer", "preview_stop", "preview_thread")

    def __init__(self, uid: int, epoch: int, recorder, *, max_seconds: float):
        self.uid = int(uid)
        self.epoch = int(epoch)
        self.job_id = ""
        self.session_id = ""
        self.stop_event = threading.Event()
        self.recorder = recorder
        self.thread: threading.Thread | None = None
        self.result_box: dict = {"pcm": b"", "error": None}
        self.started_at = time.monotonic()
        self.deadline = self.started_at + float(max_seconds)
        self.timer: threading.Timer | None = None
        self.preview_stop: threading.Event | None = None
        self.preview_thread: threading.Thread | None = None


# ── v0.9.0: 잡 상태 버스(설정별 1개) ─────────────────────────────────────────
_buses: dict[str, bus_core.CommandBus] = {}
_buses_lock = threading.Lock()
# 상태 API 가 런타임(훅)이 없을 때도 최근 엔진의 녹음 상태를 볼 수 있게 보관한다.
_last_engines: dict[str, object] = {}


def _remember_engine(settings, engine) -> None:
    try:
        _last_engines[_settings_key(settings)] = engine
    except Exception:  # noqa: BLE001
        pass


def _settings_key(settings) -> str:
    return str(getattr(settings, "data_dir", "") or "default")


_VOICE_LOG_LOCK = threading.Lock()
VOICE_LOG_MAX_BYTES = 512 * 1024


def voice_log_path(settings) -> Path:
    """단축키·음성 엔진 기록 파일(logs/voice.log)."""
    return Path(settings.logs_dir) / "voice.log"


def log_voice(settings, message: str) -> None:
    """단축키 등록·실패·콜백 오류를 파일에 남긴다. 기록 실패가 앱 동작을 막지 않는다."""
    try:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
        path = voice_log_path(settings)
        with _VOICE_LOG_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if path.exists() and path.stat().st_size > VOICE_LOG_MAX_BYTES:
                    old = path.with_name(path.name + ".1")
                    if old.exists():
                        old.unlink()
                    path.replace(old)
            except Exception:  # noqa: BLE001
                pass
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line)
    except Exception:  # noqa: BLE001
        pass


def _hook_status_fields(rt) -> dict:
    """UI·로그용 단축키 상태(실제로 등록된 단축키와 오류를 그대로 보여 준다)."""
    hook = getattr(rt, "hook", None) if rt is not None else None
    running = bool(getattr(hook, "running", False)) if hook is not None else False
    error = str(getattr(rt, "hook_error", "") or "") if rt is not None else ""
    if hook is not None and not running and not error:
        error = str(getattr(hook, "error", "") or "") or "전역 단축키 훅이 멈췄어요. 앱을 다시 시작해 주세요."
    matcher = getattr(hook, "matcher", None) if hook is not None else None
    return {
        "hook_running": running,
        "hook_error": error,
        "hook_warning": str(getattr(hook, "warning", "") or "") if hook is not None else "",
        "hook_hotkey": str(getattr(matcher, "raw", "") or "") if matcher is not None else "",
        "hook_events": int(getattr(hook, "down_count", 0) or 0) if hook is not None else 0,
        "hook_callback_errors": int(getattr(hook, "callback_errors", 0) or 0) if hook is not None else 0,
    }


def bus_for(settings) -> bus_core.CommandBus:
    key = _settings_key(settings)
    with _buses_lock:
        bus = _buses.get(key)
        if bus is None:
            bus = bus_core.CommandBus()
            _buses[key] = bus
        return bus


def reset_buses() -> None:
    with _buses_lock:
        buses = list(_buses.values())
        _buses.clear()
    _last_engines.clear()
    for bus in buses:
        try:
            bus.reset()
        except Exception:  # noqa: BLE001
            pass


def voice_error_message(kind: str, detail: str = "") -> str:
    """음성 실패 유형별 짧은 한국어 안내(마이크 / 시간 초과 / 모델·설정 / 인식 실패 구분)."""
    k = str(kind or "").strip().lower()
    if k == "timeout":
        return "음성 인식이 오래 걸려 멈췄어요. 다시 말씀해 주세요."
    if k == "mic_timeout":
        return "마이크 녹음이 끝나지 않아 멈췄어요. 다시 말씀해 주세요."
    if k == "mic":
        return "마이크를 열지 못했어요. 마이크 연결과 다른 앱이 쓰고 있는지 확인해 주세요."
    if k.startswith("model:"):
        sub = k.split(":", 2)[1] if ":" in k else ""
        if sub == "auth":
            return "음성 인식 설정에 문제가 있어요. 설정 › 음성 · PTT에서 인식 방식을 확인해 주세요."
        if sub == "permanent":
            return "음성 인식 모델이 준비되지 않았어요. 설정 › 음성 · PTT에서 설치 상태를 확인해 주세요."
        return "음성 인식을 하지 못했어요. 잠시 뒤 다시 말씀해 주세요."
    if k == "empty":
        return "인식이 안 됐어요. 다시 말씀해 주세요."
    return "음성 인식이 안 됐어요. 다시 말씀해 주세요."


class VoiceEngine:
    """녹음→전사→(규칙/레시피/AI) 실행 상태 기계(v0.9.0).

    - 발화마다 Utterance 를 따로 둔다(공유 불리언 래치 없음). 녹음 상한 타이머가 끝나면 자동으로 마무리한다.
    - 누름/뗌은 request_down()/request_up() 으로 한 줄 큐에 넣어 순서를 보장하고,
      키를 뗀 뒤의 전사·실행은 별도 스레드에서 진행해 다음 PTT 를 막지 않는다.
    - 단계(인식 중 / 할 일 정하는 중 / 실행 중)와 마감 시간은 CommandBus 가 들고, 말풍선·API·SSE 가 같은 값을 본다.
    """

    def __init__(self, settings, *, recorder_factory=None, transcribe_fn=None, input_kind_fn=None,
                 overlay_show=None, overlay_hold=None, overlay_hide=None, executor=None,
                 ai_starter=None, foreground_fn=None, auto_timers: bool = False, now_fn=None,
                 overlay_thinking=None, overlay_clear_badge=None, transcribe_timeout: float | None = None,
                 tts_speak=None, tts_stop=None, alarm_play=None, alarm_stop=None):
        self.settings = settings
        self.transcribe_timeout = float(transcribe_timeout if transcribe_timeout is not None else TRANSCRIBE_TIMEOUT_S)
        # v0.9.3: 음성 합성(TTS)을 제거하고 짧은 알람음 훅만 둔다(예전 인자 이름은 호환용).
        self.alarm_play = alarm_play or tts_speak
        self.alarm_stop = alarm_stop or tts_stop
        self.tts_speak = self.alarm_play
        self.tts_stop = self.alarm_stop
        self.recorder_factory = recorder_factory or (
            lambda: win_audio.WinRecorder(device_id=self._setting("voice.input_device", "")))
        self.transcribe_fn = transcribe_fn or self._default_transcribe
        self.input_kind_fn = input_kind_fn or (lambda: win_input.foreground_kind())
        self.foreground_fn = foreground_fn or (lambda: win_input.foreground_kind())
        self.overlay_show = overlay_show or overlay_core.show_text
        self.overlay_hold = overlay_hold or overlay_core.show_listening
        self.overlay_hide = overlay_hide or overlay_core.hide
        self._overlay_thinking_custom = overlay_thinking is not None
        self.overlay_thinking = overlay_thinking or overlay_core.show_thinking
        self.overlay_clear_badge = overlay_clear_badge or overlay_core.clear_badge
        self.executor = executor or drive.LocalExecutor()
        self._dispatch_session = ""
        self.ai_starter = ai_starter or (lambda text: start_ai_drive(
            settings, text, session_id=str(self._dispatch_session or "")))
        self.auto_timers = bool(auto_timers)
        self.now_fn = now_fn or time.time
        self.max_record_seconds = float(getattr(win_audio, "MAX_RECORD_SECONDS", 30.0) or 30.0)
        self._lock = threading.RLock()
        self._utt: Utterance | None = None
        self._uid = 0
        self._epoch = 0
        self._record_epoch = 0
        self._preview_last = ""
        self._preview_busy = False
        self.mode = "ptt"
        self._recorder = None
        self._stop_event = None
        self._record_thread = None
        self._record_pcm: bytes | None = None
        self._record_error: Exception | None = None
        self._preview_stop = None
        self._preview_thread = None
        self.last_action: dict | None = None
        self.pending_confirm: dict | None = None
        self._confirm_timer: threading.Timer | None = None
        self._always_stop: threading.Event | None = None
        self._always_thread: threading.Thread | None = None
        self._processing = False
        self._record_result: dict | None = None
        self.events: list[dict] = []
        # ── v0.9.0: 직렬 입력 큐 + 잡 상태 버스 ──
        self.bus = bus_for(settings)
        try:
            self.bus.set_working_limit(float(self._setting("voice.job_timeout_s", 120.0) or 120.0))
        except Exception:  # noqa: BLE001
            pass
        self.bus.set_on_timeout(self._on_job_timeout)
        self._intake_lock = threading.Lock()
        self._intake_q: "queue.Queue" = queue.Queue()
        self._intake_thread: threading.Thread | None = None
        self._finalize_threads: list[threading.Thread] = []
        _remember_engine(settings, self)

    # ── 설정 읽기 ──
    def _setting(self, key: str, default):
        try:
            conn = connect(self.settings.db_path)
            try:
                return repo.get_setting(conn, key, default)
            finally:
                conn.close()
        except Exception:  # noqa: BLE001
            return default

    def _default_transcribe(self, wav: bytes) -> str:
        conn = connect(self.settings.db_path)
        try:
            return stt.transcribe(self.settings, conn, wav)
        finally:
            conn.close()

    @property
    def recording(self) -> bool:
        with self._lock:
            return self._utt is not None

    # ── 표시 ──
    def _say(self, text: str) -> None:
        try:
            self.overlay_show(text)
        except Exception:  # noqa: BLE001
            pass

    def _alarm_enabled(self) -> bool:
        try:
            val = self._setting("voice.alarm_enabled", None)
            if val is None:
                val = self._setting("voice.tts_ack_enabled", True)
            if isinstance(val, str):
                return val.strip().lower() not in ("0", "false", "off", "no", "")
            return bool(val)
        except Exception:  # noqa: BLE001
            return True

    def _alarm(self, kind: str) -> None:
        """핵심 순간(완료·승인 필요·오류)에만 짧은 알람음을 울린다(말소리 없음)."""
        fn = self.alarm_play
        if fn is None or not self._alarm_enabled():
            return
        try:
            fn(str(kind or "done"))
        except Exception:  # noqa: BLE001
            pass

    # 예전 이름 호환
    def _tts_cut(self) -> None:
        """PTT 를 누르면 지금 울리는 알람음을 즉시 끊는다(barge-in)."""
        self._alarm_cut()

    def _alarm_cut(self) -> None:
        fn = self.alarm_stop
        if fn is None:
            return
        try:
            fn()
        except Exception:  # noqa: BLE001
            pass

    def _hold(self, text: str) -> None:
        try:
            self.overlay_hold(text)
        except Exception:  # noqa: BLE001
            pass

    def _thinking(self, text: str | None = None, ttl: float | None = None) -> None:
        msg = text or THINKING_MESSAGE
        try:
            if self._overlay_thinking_custom:
                try:
                    self.overlay_thinking(msg, ttl=ttl)
                except TypeError:
                    self.overlay_thinking(msg)
            else:
                overlay_core.show_thinking(msg, ttl=ttl)
        except Exception:  # noqa: BLE001
            pass

    def _update_thinking_text(self, text: str) -> None:
        """이미 떠 있는 단계 말풍선의 글자만 바꾼다(경과 초 유지)."""
        try:
            if self._overlay_thinking_custom:
                try:
                    self.overlay_thinking(text)
                except TypeError:
                    pass
            else:
                overlay_core.update_thinking(text)
        except Exception:  # noqa: BLE001
            pass

    def _clear_badge(self) -> None:
        try:
            self.overlay_clear_badge()
        except Exception:  # noqa: BLE001
            pass

    def _stage(self, job_id: str, stage: str, detail: str = "") -> None:
        """잡 단계를 옮기고 말풍선에 단계 문구를 띄운다(같은 단계·같은 설명이면 건너뛴다)."""
        if not job_id:
            return
        try:
            cur = self.bus.current() or {}
            if cur.get("id") == job_id and cur.get("stage") == stage and str(cur.get("detail") or "") == str(detail or ""):
                return
            self.bus.set_stage(job_id, stage, detail=detail)
        except Exception:  # noqa: BLE001
            pass
        if stage in (bus_core.TRANSCRIBING, bus_core.ROUTING, bus_core.WORKING, bus_core.ACKED):
            label = {bus_core.TRANSCRIBING: STAGE_TRANSCRIBING, bus_core.ROUTING: STAGE_ROUTING,
                     bus_core.WORKING: STAGE_WORKING, bus_core.ACKED: "알겠어요"}.get(stage, "")
            text = f"{label} {detail}".strip() if detail else label
            ttl = float(bus_core.STAGE_LIMIT_S.get(stage, 30.0)) + 3.0
            self._thinking(text, ttl=ttl)

    def _fresh_session_id(self) -> str:
        """지금 열려 있는 채팅 세션(있으면). PTT 누른 순간의 세션을 발화에 붙인다."""
        try:
            st = presence.snapshot()
            if st.get("fresh") and str(st.get("view") or "") == "chat":
                return str(st.get("session_id") or "")
        except Exception:  # noqa: BLE001
            pass
        return ""

    def _preempt_previous(self) -> None:
        """v0.8.3: 새 PTT 발화·새 명령이 들어오면 이전 음성/AI/Drive 작업을 즉시 취소한다."""
        with self._lock:
            old_rec_epoch = self._record_epoch
            self._epoch += 1
            self.pending_confirm = None
            if self._confirm_timer is not None:
                try:
                    self._confirm_timer.cancel()
                except Exception:  # noqa: BLE001
                    pass
                self._confirm_timer = None
        try:
            drive.release_pc_lock(f"mic:{id(self)}:{old_rec_epoch}")
        except Exception:  # noqa: BLE001
            pass
        try:
            cancel_active_drive(self.settings)
        except Exception:  # noqa: BLE001
            pass
        try:
            ctl = drive.controller_for(self.settings)
            if not ctl.owner_run_id or not drive.pc_lock_held_by(ctl.owner_run_id):
                ctl.end_drive_run()
        except Exception:  # noqa: BLE001
            pass
        self._clear_badge()
        try:
            overlay_core.set_hint("")
        except Exception:  # noqa: BLE001
            pass

    # ── 즉시 명령 / AI 전달 ──
    def dispatch_transcript(self, text: str, *, foreground: str | None = None,
                            now: float | None = None, confirm_danger: bool | None = None,
                            job_id: str | None = None, session_id: str | None = None) -> dict:
        text = str(text or "").strip()
        if not text:
            return {"route": "none", "message": "무슨 말인지 못 들었어요."}
        self._preempt_previous()
        if not job_id:
            sid = session_id if session_id is not None else self._fresh_session_id()
            job = self.bus.begin(kind="command", session_id=sid, text=text)
            job_id = str(job.get("id") or "")
        try:
            self.bus.set_detail(job_id, "")
            self._stage(job_id, bus_core.ROUTING)
        except Exception:  # noqa: BLE001
            pass
        fg = self.foreground_fn() if foreground is None else foreground
        t = self.now_fn() if now is None else float(now)
        if confirm_danger is None:
            confirm_danger = bool(self._setting("voice.confirm_danger", True))
        out = freefall.dispatch(text, foreground=fg, now=t, last=self.last_action, confirm_danger=confirm_danger)
        self.events.append({"kind": "dispatch", "text": text, "route": out.get("route"), "reason": out.get("reason")})
        if out.get("route") == "local":
            action = out["action"]
            if out.get("last"):
                self.last_action = out["last"]
            if out.get("confirm"):
                with self._lock:
                    if self._confirm_timer is not None:
                        self._confirm_timer.cancel()
                    token = object()
                    self.pending_confirm = {"action": action, "deadline": t + CONFIRM_SECONDS, "token": token}
                self._alarm("approval")
                self._say(out["message"])
                self._record_quick_turn(session_id, text, str(out.get("message") or ""))
                self.bus.finish(job_id, bus_core.DONE, message=str(out.get("message") or ""))
                if self.auto_timers:
                    timer = threading.Timer(CONFIRM_SECONDS, self._confirm_fire, args=(token,))
                    timer.daemon = True
                    self._confirm_timer = timer
                    timer.start()
                return {"route": "local", "confirm": True, "action": action, "message": out["message"]}
            result = self._execute(action)
            self._record_quick_turn(session_id, text, str(result))
            self.bus.finish(job_id, bus_core.DONE, message=str(result))
            return {"route": "local", "confirm": False, "action": action, "result": result, "message": result}
        # v0.9.0 Phase 3: 단골 앱 레시피(LLM 없음) — freefall 다음, AI 앞
        try:
            from . import recipes as recipes_pkg
            rec_call = recipes_pkg.match(text, foreground=fg)
        except Exception:  # noqa: BLE001 — 레시피 오류가 AI 경로를 막지 않는다
            rec_call = None
        if rec_call is not None:
            return self._run_recipe(rec_call, text, fg, session_id, job_id)
        # AI 전달
        if not bool(self._setting("voice.ai_fallback", True)):
            msg = out.get("message") or "목록에 없는 명령이에요."
            self._say(msg)
            self._record_quick_turn(session_id, text, msg)
            self.bus.finish(job_id, bus_core.FAILED, message=msg)
            return {"route": "ai", "reason": out.get("reason"), "message": out.get("message"), "started": False}
        self._stage(job_id, bus_core.WORKING, detail="시작하는 중")
        run_id = ""
        my_epoch = self._epoch
        self._dispatch_session = str(session_id if session_id is not None else self._fresh_session_id())
        try:
            run_id = str(self.ai_starter(text) or "")
            self.events.append({"kind": "ai_started", "run_id": run_id, "reason": out.get("reason")})
            if run_id:
                self.bus.attach_run(job_id, run_id)
                if self.auto_timers:
                    th = threading.Thread(target=follow_run, args=(self.settings, run_id),
                                          kwargs={"overlay_fn": self.overlay_show,
                                                  "thinking_fn": (lambda: self._update_working_overlay(run_id)),
                                                  "is_current": (lambda ep=my_epoch: self._epoch == ep)},
                                          daemon=True, name="broccoli-voice-follow")
                    th.start()
            else:
                msg = "실행을 시작하지 못했어요."
                self._record_quick_turn(self._dispatch_session, text, msg)
                self.bus.finish(job_id, bus_core.FAILED, message=msg)
        except Exception as exc:  # noqa: BLE001
            msg = f"AI 실행을 시작하지 못했어요: {exc}"
            self._say(msg)
            self._record_quick_turn(self._dispatch_session, text, msg)
            self.bus.finish(job_id, bus_core.FAILED, message=msg)
            return {"route": "ai", "reason": out.get("reason"), "started": False, "message": out.get("message")}
        return {"route": "ai", "reason": out.get("reason"), "started": bool(run_id), "run_id": run_id,
                "message": out.get("message")}

    def _run_recipe(self, call, text: str, fg: str, session_id: str | None, job_id: str) -> dict:
        """단골 앱 레시피 실행 결과를 말풍선·대화 기록·잡 상태에 반영한다."""
        from . import recipes as recipes_pkg
        self._stage(job_id, bus_core.WORKING, detail="실행 중")
        ctx = recipes_pkg.RecipeContext(settings=self.settings, foreground=str(fg or "other"),
                                        session_id=str(session_id or ""))
        res = recipes_pkg.execute(call, ctx)
        msg = str(res.message or ("했어요." if res.ok else "하지 못했어요."))
        self._alarm("done" if res.ok else "error")
        self._say(msg)
        self._record_quick_turn(session_id, text, msg, create=True)
        if res.ok:
            self.bus.finish(job_id, bus_core.DONE, message=msg)
        else:
            self.bus.finish(job_id, bus_core.FAILED, message=msg)
        self.events.append({"kind": "recipe", "recipe": call.recipe, "action": call.action,
                            "ok": bool(res.ok), "via": str(res.via or "")})
        return {"route": "recipe", "recipe": call.recipe, "action": call.action, "ok": bool(res.ok),
                "message": msg, "via": str(res.via or ""), "needs_confirm": bool(res.needs_confirm),
                "evidence": dict(res.evidence or {})}

    def _update_working_overlay(self, run_id: str) -> None:
        """진행 중인 실행의 단계 문구를 말풍선에 반영한다(경과 초는 유지)."""
        text = STAGE_WORKING
        try:
            snap = self.bus.snapshot() or {}
            if snap.get("run_id") == str(run_id) and snap.get("detail"):
                text = f"{STAGE_WORKING} {snap['detail']}"
        except Exception:  # noqa: BLE001
            pass
        self._update_thinking_text(text)

    def _record_quick_turn(self, session_id: str | None, text: str, answer: str, *, create: bool = False) -> None:
        """즉시 명령·실패 안내도 대화 기록에 남긴다(발화가 조용히 사라지지 않게).

        v0.9.3: 세션이 0개일 때 단순 즉시 명령은 새 대화를 만들지 않는다(create=True 는 레시피 기록용).
        """
        try:
            conn = connect(self.settings.db_path)
            try:
                sid = _ensure_voice_session(conn, str(session_id or ""), create=create)
                if not sid:
                    return
                repo.add_message(conn, sid, "user", str(text or ""))
                if answer:
                    repo.add_message(conn, sid, "assistant", str(answer))
            finally:
                conn.close()
        except Exception:  # noqa: BLE001 — 기록 실패가 명령 실행을 막지 않는다
            pass

    def _execute(self, action: dict) -> str:
        try:
            result = self.executor.execute(action)
        except Exception as exc:  # noqa: BLE001
            result = f"실행하지 못했어요: {exc}"
        self._say(result)
        return result

    def _confirm_fire(self, token) -> None:
        with self._lock:
            pending = self.pending_confirm
            if not pending or pending.get("token") is not token:
                return
            self.pending_confirm = None
            self._confirm_timer = None
            action = pending["action"]
        self._execute(action)

    def confirm_pending(self, *, force: bool = False) -> dict:
        """대기 중인 위험 명령을 지금 실행한다(테스트·자동타이머용)."""
        with self._lock:
            pending = self.pending_confirm
            if not pending:
                return {"ok": False}
            if not force and self.now_fn() < float(pending.get("deadline") or 0.0):
                return {"ok": False, "wait": True}
            self.pending_confirm = None
            if self._confirm_timer is not None:
                self._confirm_timer.cancel()
                self._confirm_timer = None
            action = pending["action"]
        result = self._execute(action)
        return {"ok": True, "result": result, "action": action}

    def cancel_pending(self) -> bool:
        with self._lock:
            had = self.pending_confirm is not None
            self.pending_confirm = None
            if self._confirm_timer is not None:
                self._confirm_timer.cancel()
                self._confirm_timer = None
        if had:
            self._say("취소했어요")
        return had

    # ── PTT 누름/뗌 직렬 처리 ──
    def _ensure_intake(self) -> None:
        with self._intake_lock:
            th = self._intake_thread
            if th is not None and th.is_alive():
                return
            th = threading.Thread(target=self._intake_loop, daemon=True, name=f"broccoli-voice-intake-{id(self)}")
            self._intake_thread = th
            th.start()

    def _intake_loop(self) -> None:
        while True:
            fn = self._intake_q.get()
            if fn is None:
                self._intake_q.task_done()
                return
            try:
                fn()
            except Exception:  # noqa: BLE001 — 한 이벤트 오류가 다음 발화를 막지 않는다
                pass
            finally:
                self._intake_q.task_done()

    def request_down(self) -> None:
        """훅에서 부르는 PTT 누름 접수(순서 보장)."""
        self._ensure_intake()
        self._intake_q.put(self.start_recording)

    def request_up(self) -> None:
        """훅에서 부르는 PTT 뗌 접수(녹음만 빨리 끝내고 전사·실행은 별도 스레드로)."""
        self._ensure_intake()
        self._intake_q.put(self._handle_up)

    def _handle_up(self) -> None:
        cap = self._capture_end(timeout=8.0)
        if cap is None:
            return
        self._start_finalize_thread(cap)

    def _start_finalize_thread(self, cap: dict) -> None:
        def work() -> None:
            try:
                self._finish_from_capture(cap)
            except Exception:  # noqa: BLE001
                self._finish_error("unknown", "unknown", "", job_id=cap.get("job_id") or "")
        th = threading.Thread(target=work, daemon=True, name="broccoli-voice-finalize")
        self._finalize_threads = [t for t in self._finalize_threads if t.is_alive()][-3:] + [th]
        th.start()

    # ── 녹음(PTT) ──
    def start_recording(self) -> bool:
        with self._lock:
            if self._utt is not None:
                return False
        # v0.9.0 Phase 4: PTT 를 누르면 지금 말하는 확인음을 즉시 끊는다(barge-in).
        self._tts_cut()
        # v0.8.3: 다시 PTT 를 누르면 진행 중인 이전 음성/AI/Drive 작업을 즉시 취소하고 새로 듣는다.
        self._preempt_previous()
        session_now = self._fresh_session_id()
        with self._lock:
            if self._utt is not None:
                return False
            self._uid += 1
            uid = self._uid
            epoch = self._epoch
            owner = f"mic:{id(self)}:{epoch}"
            try:
                drive.acquire_pc_lock(owner, kind="mic", force=True, scope="audio")
            except Exception:  # noqa: BLE001 — 락은 안내용이므로 마이크를 막지 않는다
                pass
            try:
                recorder = self.recorder_factory()
            except Exception as exc:  # noqa: BLE001
                try:
                    drive.release_pc_lock(owner)
                except Exception:  # noqa: BLE001
                    pass
                self._record_error = exc
                msg = voice_error_message("mic", str(getattr(exc, "message", "") or exc))
                self._say(msg)
                return False
            job = self.bus.begin(kind="ptt", session_id=session_now, text="")
            utt = Utterance(uid, epoch, recorder, max_seconds=self.max_record_seconds)
            utt.job_id = str(job.get("id") or "")
            utt.session_id = session_now
            self._utt = utt
            self._record_epoch = epoch
            self._recorder = recorder
            self._stop_event = utt.stop_event
            self._record_result = utt.result_box
            self._record_pcm = None
            self._record_error = None
            self._preview_last = ""
            self._preview_busy = False

        def work() -> None:
            try:
                pcm = recorder.record(utt.stop_event)
                utt.result_box["pcm"] = bytes(pcm or b"")
            except Exception as exc:  # noqa: BLE001
                utt.result_box["error"] = exc

        utt.thread = threading.Thread(target=work, daemon=True, name="broccoli-ptt-record")
        utt.thread.start()
        timer = threading.Timer(self.max_record_seconds + RECORD_DEADLINE_GRACE_S, self._on_utterance_deadline, args=(utt.uid,))
        timer.daemon = True
        utt.timer = timer
        timer.start()
        self._record_thread = utt.thread
        self._hold("듣는 중…")
        if self.auto_timers and bool(self._setting("voice.live_preview", True)):
            self._start_live_preview(utt)
        return True

    def _on_utterance_deadline(self, uid: int) -> None:
        """녹음 상한(30초)을 넘긴 발화를 자동으로 마무리한다(키 뗌을 놓쳐도 잠기지 않게)."""
        with self._lock:
            utt = self._utt
            if utt is None or utt.uid != int(uid):
                return
        th = threading.Thread(target=self.finish_recording, kwargs={"timeout": 2.0},
                              daemon=True, name="broccoli-voice-auto-finish")
        th.start()

    def _preview_plan(self) -> tuple[float, float] | None:
        """부분 인식 (간격, 최근 구간 초). None 이면 하지 않는다.

        - voice.live_preview_partial: auto(기본) | on | off
        - auto: 대형 CUDA 모델은 켬(0.5초 간격·최근 8초), CPU 소형 모델은 끔(자동 축소/기본 꺼짐).
        """
        mode = str(self._setting("voice.live_preview_partial", "auto") or "auto").strip().lower()
        if mode == "off":
            return None
        backend = str(self._setting("voice.stt_backend", "openai") or "openai").strip().lower()
        model = str(self._setting("voice.local_model", "small") or "small").strip().lower()
        cpu_small = backend == "local" and model != "large"
        if cpu_small:
            if mode != "on":
                return None
            return (PREVIEW_CPU_INTERVAL_S, PREVIEW_CPU_MAX_SECONDS)
        return (PREVIEW_INTERVAL_S, PREVIEW_MAX_SECONDS)

    def _start_live_preview(self, utt: Utterance | None = None) -> None:
        utt = utt or self._utt
        if utt is None:
            return
        plan = self._preview_plan()
        if plan is None:
            return
        interval, window_s = plan
        stop_ev = threading.Event()
        utt.preview_stop = stop_ev
        self._preview_stop = stop_ev
        max_bytes = max(6400, int(win_audio.SAMPLE_RATE * 2 * float(window_s)))

        def loop() -> None:
            while not stop_ev.wait(interval):
                if self._utt is not utt:
                    return
                snap = getattr(utt.recorder, "peek_pcm", None)
                if not callable(snap):
                    continue
                try:
                    partial = snap()
                except Exception:  # noqa: BLE001
                    continue
                if partial and len(partial) > max_bytes:
                    partial = partial[-max_bytes:]  # 최근 구간만(8초 이하)
                if not partial or len(partial) < 6400:  # 0.2초 미만
                    continue
                if win_audio.is_silent(partial):
                    continue  # v0.8.2: 무음 조각은 미리 인식하지 않는다(환각 방지)
                with self._lock:
                    if self._preview_busy or self._utt is not utt:
                        continue
                    self._preview_busy = True
                try:
                    wav = win_audio.pcm_to_wav(partial)
                    preview = stt.drop_hallucination(str(self.transcribe_fn(wav) or "").strip())
                    if preview and preview != self._preview_last and self._utt is utt:
                        self._preview_last = preview
                        try:
                            overlay_core.update_listening(preview + "…")
                        except Exception:  # noqa: BLE001
                            pass
                except Exception:  # noqa: BLE001
                    pass
                finally:
                    with self._lock:
                        self._preview_busy = False

        utt.preview_thread = threading.Thread(target=loop, daemon=True, name="broccoli-ptt-preview")
        utt.preview_thread.start()

    def _stop_preview_for(self, utt: Utterance | None) -> None:
        if utt is not None and utt.preview_stop is not None:
            try:
                utt.preview_stop.set()
            except Exception:  # noqa: BLE001
                pass
            utt.preview_stop = None
        if self._preview_stop is not None:
            try:
                self._preview_stop.set()
            except Exception:  # noqa: BLE001
                pass
            self._preview_stop = None

    def _stop_preview(self) -> None:
        self._stop_preview_for(self._utt)

    def _capture_end(self, timeout: float = 8.0) -> dict | None:
        """녹음을 끝내고 발화를 분리한다(전사·실행은 하지 않는다). 발화가 없으면 None."""
        with self._lock:
            utt = self._utt
            if utt is None:
                return None
            self._utt = None
            self._recorder = None
            self._stop_event = None
            self._record_thread = None
            self._record_result = None
            self._record_pcm = None
            self._record_error = None
        timer = utt.timer
        utt.timer = None
        if timer is not None:
            try:
                timer.cancel()
            except Exception:  # noqa: BLE001
                pass
        self._stop_preview_for(utt)
        utt.stop_event.set()
        try:
            if utt.recorder is not None and hasattr(utt.recorder, "stop"):
                utt.recorder.stop()
        except Exception:  # noqa: BLE001
            pass
        if utt.thread is not None:
            utt.thread.join(timeout)
        timed_out = bool(utt.thread is not None and utt.thread.is_alive())
        box = utt.result_box or {}
        pcm = box.get("pcm") or b""
        err = box.get("error")
        stale = self._epoch != utt.epoch
        if timed_out:
            with self._lock:
                if self._epoch == utt.epoch:
                    self._epoch += 1  # 늦게 도착하는 녹음 결과를 버린다
            stale = True
        return {"utt": utt, "pcm": pcm, "err": err, "timed_out": timed_out, "stale": stale,
                "job_id": utt.job_id, "epoch": utt.epoch}

    def finish_recording(self, *, timeout: float = 8.0) -> dict:
        """녹음을 멈추고 전사·실행까지 마친다(동기).

        v0.9.0: 어떤 실패(마이크·무음·시간 초과·모델 오류·무응답)에서도 즉시 상태를 풀고
        짧은 한국어 안내를 남긴 뒤 말풍선을 잡 상태에 맞춰 닫는다. 전사에는 시간 제한을 둔다.
        """
        cap = self._capture_end(timeout=timeout)
        if cap is None:
            return {"ok": False, "message": "듣고 있지 않아요."}
        return self._finish_from_capture(cap)

    def _finish_from_capture(self, cap: dict) -> dict:
        utt: Utterance = cap["utt"]
        job_id = str(cap.get("job_id") or "")
        pcm = cap.get("pcm") or b""

        def stale() -> bool:
            return self._epoch != utt.epoch

        try:
            if cap.get("stale") or stale():
                self.bus.finish(job_id, bus_core.CANCELED, message=PREEMPTED_MESSAGE)
                return {"ok": False, "error": "preempted", "canceled": True}
            record_timed_out = bool(cap.get("timed_out"))
            err = cap.get("err")
            if record_timed_out and err is None:
                return self._finish_error("mic_timeout", "mic_timeout", job_id=job_id)
            if err is not None:
                detail = getattr(err, "message", "") or str(err) or ""
                return self._finish_error("mic", "mic", detail, job_id=job_id)
            if not pcm or len(pcm) < MIN_SPEECH_BYTES:  # 0.25초 미만: 짧게 눌렀다 뗌
                self._say(SHORT_PRESS_MESSAGE)
                self.bus.finish(job_id, bus_core.DONE, message=SHORT_PRESS_MESSAGE)
                return {"ok": False, "error": "too_short", "message": SHORT_PRESS_MESSAGE}
            if win_audio.is_silent(pcm):
                # 시간은 충분하지만 소리 크기(RMS)가 작음 → 별도 문구(v0.8.3)
                self._say(QUIET_MESSAGE)
                self.bus.finish(job_id, bus_core.DONE, message=QUIET_MESSAGE)
                return {"ok": False, "error": "too_quiet", "skipped": "quiet", "message": QUIET_MESSAGE}
            wav = win_audio.pcm_to_wav(pcm)
            self._stage(job_id, bus_core.TRANSCRIBING)
            text, error_kind, detail = self._transcribe_with_timeout(wav)
            if stale():
                self.bus.finish(job_id, bus_core.CANCELED, message=PREEMPTED_MESSAGE)
                return {"ok": False, "error": "preempted", "canceled": True}
            if error_kind:
                return self._finish_error(error_kind, error_kind, detail, job_id=job_id)
            text = stt.drop_hallucination(str(text or "").strip())
            if not text:
                return self._finish_error("empty", "empty", job_id=job_id)
            result = self.dispatch_transcript(text, job_id=job_id, session_id=utt.session_id or None)
            result["text"] = text
            result["ok"] = True
            return result
        except Exception as exc:  # noqa: BLE001 — 어떤 예외에도 말풍선이 굳지 않게
            return self._finish_error("unknown", "unknown", str(exc), job_id=job_id)
        finally:
            try:
                drive.release_pc_lock(f"mic:{id(self)}:{utt.epoch}")
            except Exception:  # noqa: BLE001
                pass

    def _finish_error(self, error_kind: str, msg_kind: str, detail: str = "", *, job_id: str = "") -> dict:
        """실패 안내를 말풍선에 짧게 띄운다(자동 닫힘) + 잡 상태를 실패로 마감한다."""
        msg = voice_error_message(msg_kind, detail)
        self._alarm("error")
        try:
            self._say(msg)
        except Exception:  # noqa: BLE001
            pass
        self.events.append({"kind": "error", "error": error_kind})
        try:
            self.bus.finish(job_id, bus_core.FAILED, message=msg)
        except Exception:  # noqa: BLE001
            pass
        # 기존 호출부 호환: error 에는 사람이 읽는 안내 문구, error_kind 에는 유형 코드(mic/timeout/model:...)
        return {"ok": False, "error": msg, "error_kind": error_kind, "message": msg}

    def _transcribe_with_timeout(self, wav: bytes) -> tuple[str, str, str]:
        """(text, error_kind, detail). 제한 시간 안에 전사가 끝나지 않으면 timeout."""
        box: dict = {}

        def work() -> None:
            try:
                box["text"] = str(self.transcribe_fn(wav) or "")
            except Exception as exc:  # noqa: BLE001
                box["error"] = exc

        th = threading.Thread(target=work, daemon=True, name="broccoli-ptt-transcribe")
        th.start()
        th.join(max(0.0, float(self.transcribe_timeout)))
        if th.is_alive():
            return "", "timeout", ""
        if box.get("error") is not None:
            exc = box["error"]
            sub = str(getattr(exc, "kind", "") or "").strip().lower() or "error"
            detail = str(getattr(exc, "message", "") or exc)[:200]
            return "", "model:" + sub, detail
        return str(box.get("text") or ""), "", ""

    # ── 잡 워치독 콜백 ──
    def _on_job_timeout(self, job: dict) -> None:
        stage = str(job.get("stage") or "")
        job_id = str(job.get("id") or "")
        if stage == bus_core.LISTENING:
            # 녹음 상한 초과: 들은 만큼 마무리해 처리한다
            th = threading.Thread(target=self.finish_recording, kwargs={"timeout": 2.0},
                                  daemon=True, name="broccoli-voice-timeout-finish")
            th.start()
            return
        # 그 밖의 단계: 작업을 멈추고 상태·말풍선·락을 모두 푼다
        with self._lock:
            self._epoch += 1
            if self._confirm_timer is not None:
                try:
                    self._confirm_timer.cancel()
                except Exception:  # noqa: BLE001
                    pass
                self._confirm_timer = None
            self.pending_confirm = None
        utt = self._utt
        if utt is not None:
            try:
                utt.stop_event.set()
                if utt.recorder is not None and hasattr(utt.recorder, "stop"):
                    utt.recorder.stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            cancel_active_drive(self.settings)
        except Exception:  # noqa: BLE001
            pass
        try:
            drive.controller_for(self.settings).end_drive_run()
        except Exception:  # noqa: BLE001
            pass
        self.bus.finish(job_id, bus_core.FAILED, message=bus_core.JOB_TIMEOUT_MESSAGE)
        self._say(bus_core.JOB_TIMEOUT_MESSAGE)
        self._clear_badge()
        try:
            overlay_core.set_hint("")
        except Exception:  # noqa: BLE001
            pass

    def cancel_current(self, message: str = "멈췄어요") -> bool:
        """진행 중인 발화·전사·AI 작업을 모두 멈춘다(Esc·중지 버튼)."""
        had = False
        with self._lock:
            self._epoch += 1
            self.pending_confirm = None
            if self._confirm_timer is not None:
                try:
                    self._confirm_timer.cancel()
                except Exception:  # noqa: BLE001
                    pass
                self._confirm_timer = None
            utt = self._utt
            self._utt = None
        if utt is not None:
            had = True
            self._stop_preview_for(utt)
            utt.stop_event.set()
            try:
                if utt.recorder is not None and hasattr(utt.recorder, "stop"):
                    utt.recorder.stop()
            except Exception:  # noqa: BLE001
                pass
            try:
                drive.release_pc_lock(f"mic:{id(self)}:{utt.epoch}")
            except Exception:  # noqa: BLE001
                pass
        try:
            if cancel_active_drive(self.settings):
                had = True
        except Exception:  # noqa: BLE001
            pass
        job_id = self.bus.current_id()
        if job_id:
            snap = self.bus.current() or {}
            if snap.get("stage") in bus_core.ACTIVE_STAGES:
                had = True
                self.bus.finish(job_id, bus_core.CANCELED, message=message)
        if had:
            self._say(message)
        self._clear_badge()
        return had

    # ── 실시간 상시 모드 ──
    @staticmethod
    def _trim_leading_silence(pcm: bytes) -> bytes:
        """발화 앞의 무음을 0.1초 프레임 단위로 잘라 낸다(블록이 무음으로 길어질 때 전사 낭비 방지)."""
        frame = int(win_audio.SAMPLE_RATE * 2 * 0.1)
        if frame <= 0 or len(pcm) <= frame:
            return pcm
        i = 0
        while i + frame <= len(pcm) and win_audio.is_silent(pcm[i:i + frame]):
            i += frame
        return pcm[i:]

    def _always_block_once(self, recorder, stop_ev: threading.Event) -> dict:
        """v0.9.0 Phase 4: 상시 모드 한 발화 블록.

        녹음하는 동안 0.05초마다 peek 해서 **끝에 무음 0.6초**가 이어지면 그 자리에서 잘라 넘긴다.
        (v0.8.x: 4초 고정 청크 → 최대 4초 지연. 이제 끝점 지연은 0.6초+폴링 정도.)
        """
        block_stop = threading.Event()
        box: dict = {}

        def work() -> None:
            try:
                box["pcm"] = recorder.record(block_stop, max_seconds=ALWAYS_BLOCK_MAX_S)
            except Exception as exc:  # noqa: BLE001
                box["error"] = exc

        th = threading.Thread(target=work, daemon=True, name="broccoli-always-block")
        th.start()
        n_sil = max(2, int(win_audio.SAMPLE_RATE * 2 * ALWAYS_ENDPOINT_SILENCE_S))
        min_block = max(n_sil + MIN_SPEECH_BYTES, int(win_audio.SAMPLE_RATE * 2 * ALWAYS_CHUNK_STEP_S))
        body = b""
        try:
            while not stop_ev.is_set() and th.is_alive():
                peek = getattr(recorder, "peek_pcm", None)
                pcm = b""
                if callable(peek):
                    try:
                        pcm = bytes(peek() or b"")
                    except Exception:  # noqa: BLE001
                        pcm = b""
                if len(pcm) >= min_block and win_audio.is_silent(pcm[-n_sil:]):
                    body = pcm[:-n_sil]
                    break
                time.sleep(0.05)
        finally:
            block_stop.set()
            th.join(2.0)
        if stop_ev.is_set():
            return {"ok": False, "skipped": "stopped"}
        if box.get("error") is not None:
            raise box["error"]
        if not body:
            raw = bytes(box.get("pcm") or b"")
            if len(raw) > n_sil and win_audio.is_silent(raw[-n_sil:]):
                raw = raw[:-n_sil]
            body = raw
        body = self._trim_leading_silence(body)
        if not body or len(body) < MIN_SPEECH_BYTES or win_audio.is_silent(body):
            return {"ok": False, "skipped": "silence"}
        return self.process_always_chunk(body)

    def start_always_listening(self) -> bool:
        if self._always_thread is not None and self._always_thread.is_alive():
            return True
        stop_ev = threading.Event()
        self._always_stop = stop_ev

        def loop() -> None:
            while not stop_ev.is_set():
                try:
                    recorder = self.recorder_factory()
                    self._always_block_once(recorder, stop_ev)
                except Exception as exc:  # noqa: BLE001
                    self._say(getattr(exc, "message", "") or "마이크를 열지 못했어요.")
                    if stop_ev.wait(1.0):
                        return

        self._always_thread = threading.Thread(target=loop, daemon=True, name="broccoli-always-listen")
        self._always_thread.start()
        return True

    def process_always_chunk(self, pcm: bytes) -> dict:
        """상시 모드 한 조각: 무음이면 건너뛰고 아니면 전사·실행한다."""
        if not pcm:
            return {"ok": False, "skipped": "short"}
        if win_audio.is_silent(pcm):
            return {"ok": False, "skipped": "silence"}
        if len(pcm) < MIN_SPEECH_BYTES:
            return {"ok": False, "skipped": "short"}
        wav = win_audio.pcm_to_wav(pcm)
        raw, error_kind, detail = self._transcribe_with_timeout(wav)
        if error_kind:
            msg = voice_error_message(error_kind, detail)
            self._say(msg)
            return {"ok": False, "error": error_kind, "message": msg}
        text = stt.drop_hallucination(str(raw or "").strip())
        if not text:
            return {"ok": False, "error": "empty"}
        result = self.dispatch_transcript(text)
        result["text"] = text
        result["ok"] = True
        return result

    def process_always_audio(self, pcm: bytes) -> dict:
        """v0.9.0: 상시 모드에서 무음 0.6초가 이어지면 발화를 잘라 넘긴다(고정 4초 청크 지연 제거)."""
        if not pcm:
            return {"ok": False, "skipped": "short"}
        n_silence = int(win_audio.SAMPLE_RATE * 2 * ALWAYS_ENDPOINT_SILENCE_S)
        tail = pcm[-n_silence:] if len(pcm) > n_silence else b""
        if len(tail) < n_silence or not win_audio.is_silent(tail):
            return {"ok": False, "skipped": "not_ended"}
        body = pcm[:-n_silence] if len(pcm) > n_silence else b""
        if len(body) < MIN_SPEECH_BYTES or win_audio.is_silent(body):
            return {"ok": False, "skipped": "silence"}
        return self.process_always_chunk(body)

    def stop_always_listening(self) -> None:
        if self._always_stop is not None:
            self._always_stop.set()
            self._always_stop = None
        th = self._always_thread
        self._always_thread = None
        if th is not None and th.is_alive():
            th.join(1.5)

    def cancel_recording(self) -> None:
        self._stop_preview()
        with self._lock:
            utt = self._utt
            rec_epoch = utt.epoch if utt is not None else self._record_epoch
            if utt is not None:
                self._utt = None
                if utt.timer is not None:
                    try:
                        utt.timer.cancel()
                    except Exception:  # noqa: BLE001
                        pass
                    utt.timer = None
                utt.stop_event.set()
            self._record_pcm = None
            self._record_error = None
            self._recorder = None
            self._stop_event = None
            self._record_thread = None
            self._record_result = None
            self._epoch += 1
        if utt is not None:
            try:
                if utt.recorder is not None and hasattr(utt.recorder, "stop"):
                    utt.recorder.stop()
            except Exception:  # noqa: BLE001
                pass
        try:
            drive.release_pc_lock(f"mic:{id(self)}:{rec_epoch}")
        except Exception:  # noqa: BLE001
            pass
        try:
            cancel_active_drive(self.settings)
        except Exception:  # noqa: BLE001
            pass
        job_id = self.bus.current_id()
        try:
            self.bus.finish(job_id, bus_core.CANCELED, message="취소했어요")
        except Exception:  # noqa: BLE001
            pass
        self._clear_badge()
        try:
            self.overlay_hide()
        except Exception:  # noqa: BLE001
            pass



# ── AI Drive 실행 ────────────────────────────────────────────
def _live_session(conn, session_id: str) -> str:
    sid = str(session_id or "").strip()
    if not sid:
        return ""
    row = conn.execute("SELECT id FROM sessions WHERE id = ? AND archived = 0", (sid,)).fetchone()
    return str(row["id"]) if row is not None and row["id"] else ""


def _ensure_voice_session(conn, preferred_session_id: str = "", *, create: bool = True) -> str:
    """현재 열려 있는 채팅 세션이 있으면 그 세션을 쓰고, 없을 때만 새 대화를 만든다(v0.8.2).

    v0.9.3: create=False 면 세션이 0개일 때 세션을 새로 만들지 않는다(전역 단축키가 조용히 동작).
    """
    explicit = _live_session(conn, preferred_session_id)
    if explicit:
        return explicit
    try:
        st = presence.snapshot()
        if st.get("fresh") and str(st.get("view") or "") == "chat":
            current = _live_session(conn, str(st.get("session_id") or ""))
            if current:
                return current
    except Exception:  # noqa: BLE001
        pass
    row = conn.execute(
        "SELECT id FROM sessions WHERE title = ? AND archived = 0 ORDER BY updated_at DESC, rowid DESC LIMIT 1",
        (VOICE_SESSION_TITLE,),
    ).fetchone()
    if row is not None and row["id"]:
        return str(row["id"])
    if not create:
        return ""
    return str(repo.create_session(conn, VOICE_SESSION_TITLE)["id"])


def start_ai_drive(settings, text: str, *, start_thread: bool = True, session_id: str = "",
                   record_user: bool = True) -> str:
    """음성 인식문을 현재 채팅 세션(없으면 새 '음성 명령' 세션)의 Drive 실행으로 넘긴다.

    record_user=False: 호출한 쪽(dispatch_transcript)이 이미 user 메시지를 기록했을 때 중복 기록하지 않는다.
    """
    from . import runner  # 순환 import 방지

    conn = connect(settings.db_path)
    try:
        sid = _ensure_voice_session(conn, session_id)
        reasoning = str(repo.get_setting(conn, "llm.reasoning_level", "auto") or "auto")
        run = repo.create_run(conn, sid, text, max_steps=DRIVE_MAX_STEPS, reasoning_level=reasoning)
        if record_user:
            repo.add_message(conn, sid, "user", text, run_id=run["id"])
        repo.add_event(conn, run["id"], "drive_mode", {"source": "voice"})
        run_id = str(run["id"])
    finally:
        conn.close()
    key = str(getattr(settings, "data_dir", "") or "default")
    with _active_runs_lock:
        prev_run = str(_active_drive_runs.get(key) or "")
    if prev_run and prev_run != run_id:
        # v0.8.6 전역 단일 락: 다른 대화의 음성/화면 조작이 남아 있으면 멈추고 새 요청에 자리를 넘긴다.
        try:
            cancel_active_drive(settings)
        except Exception:  # noqa: BLE001
            pass
        try:
            overlay_core.show_text("다른 대화의 음성·화면 조작을 멈추고 이어서 할게요")
        except Exception:  # noqa: BLE001
            pass
    ctl = drive.controller_for(settings)
    try:
        try:
            drive.acquire_pc_lock(run_id, session_id=sid, kind="drive", force=True, scope="desktop")
        except Exception:  # noqa: BLE001
            pass
        ctl.owner_run_id = run_id
        ctl.start_drive_run()
        if start_thread:
            with _active_runs_lock:
                _active_drive_runs[key] = run_id
                _active_drive_sessions[key] = sid
            runner.start_run_thread(settings, run_id)
    except Exception:
        # v0.9.0: 시작에 실패하면 락·컨트롤러 상태를 곧바로 되돌린다(어중간한 점유가 남지 않게).
        with _active_runs_lock:
            if _active_drive_runs.get(key) == run_id:
                _active_drive_runs.pop(key, None)
                _active_drive_sessions.pop(key, None)
        try:
            if ctl.owner_run_id == run_id:
                ctl.end_drive_run()
                ctl.owner_run_id = ""
        except Exception:  # noqa: BLE001
            pass
        try:
            drive.release_pc_lock(run_id)
        except Exception:  # noqa: BLE001
            pass
        raise
    return run_id


def cancel_active_drive(settings) -> str:
    """진행 중인 음성 Drive 실행을 취소한다(Esc 2회 긴급 정지). 없으면 빈 문자열."""
    from . import runner  # 순환 import 방지
    key = str(getattr(settings, "data_dir", "") or "default")
    with _active_runs_lock:
        run_id = _active_drive_runs.pop(key, "")
        _active_drive_sessions.pop(key, None)
    if not run_id:
        return ""
    try:
        runner.request_cancel(run_id)
    except Exception:  # noqa: BLE001
        pass
    try:
        bus_for(settings).finish_for_run(run_id, bus_core.CANCELED, message="멈췄어요")
    except Exception:  # noqa: BLE001
        pass
    try:
        ctl = drive.controller_for(settings)
        if not ctl.owner_run_id or ctl.owner_run_id == run_id:
            ctl.end_drive_run()
            ctl.owner_run_id = ""
    except Exception:  # noqa: BLE001
        pass
    try:
        drive.release_pc_lock(run_id)
    except Exception:  # noqa: BLE001
        pass
    try:
        overlay_core.clear_badge()
        overlay_core.set_hint("")
    except Exception:  # noqa: BLE001
        pass
    return run_id


def renew_active_drive(settings, run_id: str) -> bool:
    """실행기가 단계를 진행할 때마다 점유권 만료를 연장한다."""
    return drive.renew_pc_lock(str(run_id or ""))


def _finalize_drive_run(settings, run_id: str, status: str, message: str = "") -> None:
    """run 이 끝났을 때 정리(멱등). 실행의 주인(runner 종료 콜백)과 감시자(follow_run)가 같이 불러도 안전하다."""
    key = str(getattr(settings, "data_dir", "") or "default")
    with _active_runs_lock:
        if _active_drive_runs.get(key) == run_id:
            _active_drive_runs.pop(key, None)
            _active_drive_sessions.pop(key, None)
    try:
        bus_for(settings).finish_for_run(run_id, status, message=message)
    except Exception:  # noqa: BLE001
        pass
    try:
        ctl = drive.controller_for(settings)
        if not ctl.owner_run_id or ctl.owner_run_id == run_id:
            ctl.end_drive_run()
            ctl.owner_run_id = ""
    except Exception:  # noqa: BLE001
        pass
    try:
        drive.release_pc_lock(run_id)
    except Exception:  # noqa: BLE001
        pass


def on_run_terminal(settings, run_id: str, status: str, message: str = "") -> None:
    """v0.9.0: runner 가 run 을 끝내는 finally 에서 호출 — 정리의 주인을 실행 쪽으로 옮긴다."""
    _finalize_drive_run(settings, run_id, status, message=message)


def follow_run(settings, run_id: str, *, overlay_fn=None, poll_s: float = 0.3, timeout_s: float = 180.0,
               sleep_fn=time.sleep, thinking_fn=None, is_current=None) -> str:
    """AI Drive 실행이 끝날 때까지 지켜보다가 마지막 결과를 말풍선에 보여 준다.

    v0.8.3: thinking_fn 이 있으면 진행 중에는 스피너를 유지하고, is_current 가 False 가 되면
    (새 PTT 로 선점됨) 오래된 답변을 덮어쓰지 않고 조용히 끝난다.
    v0.9.0: 정리(락·컨트롤러)는 runner 종료 콜백이 먼저 하고, 여기서는 같은 정리를 멱등하게 한 번 더 부른다.
    """
    say = overlay_fn or overlay_core.show_ai_text
    started = time.time()
    last_step = -1
    while time.time() - started < timeout_s:
        if is_current is not None and not is_current():
            return ""
        conn = connect(settings.db_path)
        try:
            run = repo.get_run(conn, run_id)
            if run is None:
                say("실행을 찾지 못했어요.")
                return ""
            status = str(run.get("status") or "")
            step_no = int(run.get("step_no") or 0)
            if step_no > last_step and status in ("running", "queued", "created"):
                last_step = step_no
                try:
                    bus_for(settings).progress_for_run(run_id, f"{step_no}단계" if step_no > 0 else "")
                    if thinking_fn is not None:
                        thinking_fn()
                    else:
                        say(f"실행 중… {step_no}단계" if step_no > 0 else "실행 중…")
                except Exception:  # noqa: BLE001
                    pass
            if status in repo.TERMINAL_RUN_STATUSES:
                if is_current is not None and not is_current():
                    return ""
                row = conn.execute(
                    "SELECT content FROM messages WHERE run_id = ? AND role = 'assistant' ORDER BY rowid DESC LIMIT 1",
                    (run_id,),
                ).fetchone()
                text = str(row["content"]).strip() if row and row["content"] else ""
                if not text:
                    text = "실패했어요: " + str(run.get("error") or "결과를 받지 못했어요.")
                text = " ".join(text.split())
                if len(text) > 160:
                    text = text[:157] + "…"
                try:
                    say(text)
                except Exception:  # noqa: BLE001
                    pass
                _finalize_drive_run(settings, run_id, status, message=text)
                return text
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
        sleep_fn(poll_s)
    if is_current is not None and not is_current():
        return ""
    say("시간이 오래 걸려요. 대화 화면에서 진행 상황을 확인해 주세요.")
    _finalize_drive_run(settings, run_id, "failed", message="시간이 오래 걸려요")
    return ""


# ── 실행 중 런타임(훅 연결) ────────────────────────────────────
class VoiceRuntime:
    """앱 서버가 켜져 있는 동안 전역 훅·상시 듣기를 관리한다."""

    def __init__(self, settings):
        self.settings = settings
        # v0.9.3: 짧은 알람음만 핵심 순간에 재생한다(음성 합성 없음, barge-in 지원).
        self.engine = VoiceEngine(settings, auto_timers=True,
                                  alarm_play=self._alarm_play, alarm_stop=self._alarm_stop)
        self.hook: win_hooks.HookThread | None = None
        self.hook_error = ""
        self._lock = threading.RLock()
        drive.set_overlay_sink(lambda text, badge=False: (overlay_core.show_badge(text) if badge
                                                           else overlay_core.show_text(text)))

    def _alarm_play(self, kind: str = "done") -> None:
        try:
            alarm_core.play(self.settings, kind)
        except Exception:  # noqa: BLE001
            pass

    def _alarm_stop(self) -> None:
        try:
            alarm_core.stop(self.settings)
        except Exception:  # noqa: BLE001
            pass

    # 예전 이름 호환
    def _tts_speak(self, text: str = "", kind: str = "done") -> None:
        del text
        self._alarm_play(kind)

    def _tts_stop(self) -> None:
        self._alarm_stop()

    def _read(self, key: str, default):
        conn = connect(self.settings.db_path)
        try:
            return repo.get_setting(conn, key, default)
        finally:
            conn.close()

    def _on_hook_error(self, message: str) -> None:
        """훅 처리/콜백 예외 — 조용히 삼키지 않고 상태와 파일 로그에 남긴다."""
        self.hook_error = f"단축키 처리 오류: {message}"
        log_voice(self.settings, f"hotkey 콜백 오류: {message}")

    def _on_hook_exit(self, reason: str) -> None:
        """시작에 성공한 훅이 예기치 않게 멈췄을 때."""
        self.hook_error = reason or "전역 단축키 훅이 예기치 않게 멈췄어요. 앱을 다시 시작해 주세요."
        log_voice(self.settings, f"hotkey 훅 중단: {self.hook_error}")

    def reload(self) -> dict:
        with self._lock:
            had_hook = self.hook is not None
            self.stop()
            enabled = bool(self._read("voice.ptt_enabled", False))
            if not enabled:
                if had_hook:
                    log_voice(self.settings, "hotkey 등록 해제(음성 제어 꺼짐)")
                self.hook_error = ""
                _notify_state(False)
                return self.status()
            mode = str(self._read("voice.mode", "ptt") or "ptt")
            hotkey = str(self._read("voice.hotkey", "") or "")
            check = win_hooks.validate_hotkey(hotkey)
            if not check.get("ok"):
                self.hook_error = str(check.get("message") or "단축키가 올바르지 않아요.")
                log_voice(self.settings, f"hotkey={hotkey!r} 등록 실패: {self.hook_error}")
                return self.status()
            self.engine.mode = "always" if mode == "always" else "ptt"

            def on_down():
                if self.engine.mode == "ptt":
                    # v0.9.0: 누름/뗌을 한 줄 큐로 보내 순서를 보장한다(스레드 경합으로 뗌이 먼저 처리되던 문제 제거).
                    self.engine.request_down()

            def on_up():
                if self.engine.mode == "ptt":
                    self.engine.request_up()

            def on_user_input():
                # v0.9.0: 듣는 중이거나 PTT 키 입력이면 Drive 를 일시정지시키지 않는다(선점이 취소를 맡는다).
                if self.engine.recording:
                    return
                # v0.9.3: 방금 앱이 보낸 SendInput 콜백이 늦게 와도 사용자 입력으로 오인하지 않는다.
                try:
                    if win_input.recent_self_input(0.5):
                        return
                except Exception:  # noqa: BLE001
                    pass
                ctl = drive.controller_for(self.settings)
                if ctl.drive_running:
                    ctl.note_user_input()

            def on_escape():
                ctl = drive.controller_for(self.settings)
                if ctl.drive_running and ctl.note_escape():
                    cancel_active_drive(self.settings)
                    self.engine.cancel_current("긴급 정지했어요")
                self.engine.cancel_pending()
                if self.engine.recording:
                    self.engine.cancel_recording()
                try:
                    overlay_core.clear_badge()
                except Exception:  # noqa: BLE001
                    pass

            self.hook = win_hooks.HookThread(hotkey, on_down=on_down, on_up=on_up,
                                             on_user_input=on_user_input, on_escape=on_escape,
                                             on_error=self._on_hook_error, on_exit=self._on_hook_exit)
            if not self.hook.start():
                failed = self.hook
                self.hook_error = failed.error or "전역 단축키 훅을 설치하지 못했어요."
                self.hook = None
                last_cb = str(getattr(failed, "last_callback_error", "") or "")
                extra = f" (마지막 콜백 오류: {last_cb})" if last_cb else ""
                log_voice(self.settings, f"hotkey={hotkey} 등록 실패: {self.hook_error}{extra}")
                return self.status()
            self.hook_error = ""
            warn = str(getattr(self.hook, "warning", "") or "")
            note = f" (주의: {warn})" if warn else ""
            log_voice(self.settings, f"hotkey={hotkey} 등록 완료(모드={mode}){note}")
            if self.engine.mode == "always":
                self.engine.start_always_listening()
            self._warm_local_large()
            _notify_state(True)
            return self.status()

    def _warm_local_large(self) -> None:
        """v0.8.4: PTT 활성·앱 시작 시 로컬 Large 가 선택돼 있으면 서버를 미리 예열한다."""
        try:
            conn = connect(self.settings.db_path)
            try:
                backend = stt.effective_stt_backend(self.settings, conn)
            finally:
                conn.close()
            if backend != "local":
                return
            if stt.selected_model(self.settings) != "large":
                return
            if not stt.whisper_model_installed(self.settings, "large"):
                return
            stt.warm_up_local_server(self.settings)
        except Exception:  # noqa: BLE001 — 예열 실패가 PTT 활성화를 막지 않는다
            pass

    def stop(self) -> None:
        with self._lock:
            if self.hook is not None:
                try:
                    self.hook.stop()
                except Exception:  # noqa: BLE001
                    pass
                self.hook = None
            try:
                self.engine.stop_always_listening()
            except Exception:  # noqa: BLE001
                pass
            self.engine.cancel_pending()
            if self.engine.recording:
                self.engine.cancel_recording()
            # v0.8.3: PTT를 끌 때 진행 중 Drive/음성 작업과 '화면 보는 중' 배지를 남기지 않는다.
            try:
                cancel_active_drive(self.settings)
            except Exception:  # noqa: BLE001
                pass
            try:
                drive.controller_for(self.settings).end_drive_run()
            except Exception:  # noqa: BLE001
                pass
            try:
                overlay_core.clear_badge()
                overlay_core.set_hint("")
                overlay_core.hide()
            except Exception:  # noqa: BLE001
                pass
            _notify_state(False)

    def status(self) -> dict:
        return voice_status(self.settings)


_runtimes: dict[str, VoiceRuntime] = {}
_runtime_lock = threading.Lock()
_state_listeners: list = []


def add_state_listener(fn) -> None:
    """PTT 켜짐/꺼짐이 바뀔 때 알림 받을 함수(트레이 아이콘 등)."""
    if fn not in _state_listeners:
        _state_listeners.append(fn)


def _notify_state(enabled: bool) -> None:
    for fn in list(_state_listeners):
        try:
            fn(bool(enabled))
        except Exception:  # noqa: BLE001
            pass


def runtime_for(settings) -> VoiceRuntime:
    key = str(getattr(settings, "data_dir", "") or "default")
    with _runtime_lock:
        rt = _runtimes.get(key)
        if rt is None:
            rt = VoiceRuntime(settings)
            _runtimes[key] = rt
        return rt


def reset_runtimes() -> None:
    with _runtime_lock:
        rts = list(_runtimes.values())
        _runtimes.clear()
    for rt in rts:
        try:
            rt.stop()
        except Exception:  # noqa: BLE001
            pass
    reset_buses()


def _alarm_status_safe(settings, enabled: bool) -> dict:
    try:
        info = dict(alarm_core.status(settings, enabled=enabled))
    except Exception:  # noqa: BLE001
        info = {"available": False, "enabled": bool(enabled)}
    info["enabled"] = bool(enabled)
    return info


def voice_status(settings) -> dict:
    conn = connect(settings.db_path)
    try:
        get = lambda k, d: repo.get_setting(conn, k, d)  # noqa: E731
        enabled = bool(get("voice.ptt_enabled", False))
        mode = str(get("voice.mode", "ptt") or "ptt")
        hotkey = str(get("voice.hotkey", "") or "")
        stt_backend = stt.effective_stt_backend(settings, conn)
        confirm_danger = bool(get("voice.confirm_danger", True))
        live_preview = bool(get("voice.live_preview", True))
        overlay_enabled = bool(get("voice.overlay_enabled", True))
        ai_fallback = bool(get("voice.ai_fallback", True))
        close_to_tray = bool(get("voice.close_to_tray", True))
        drive_enabled = bool(get("drive.enabled", True))
        input_device = str(get("voice.input_device", "") or "")
        fast_cfg = registry.drive_fast_target(conn)
        fast_ready = False
        if fast_cfg:
            try:
                fast_ready = bool(llm_fallback.target_registered(
                    conn, Vault(Path(settings.data_dir) / "vault.dat"), fast_cfg))
            except Exception:  # noqa: BLE001
                fast_ready = False
        live_preview_partial = str(get("voice.live_preview_partial", "auto") or "auto")
        alarm_raw = get("voice.alarm_enabled", None)
        if alarm_raw is None:
            alarm_raw = get("voice.tts_ack_enabled", True)
        tts_ack_enabled = bool(alarm_raw) if not isinstance(alarm_raw, str) else (
            alarm_raw.strip().lower() not in ("0", "false", "off", "no", ""))
        selected_local_model = str(get("voice.local_model", "small") or "small").strip().lower()
        if selected_local_model not in stt.LOCAL_MODELS:
            selected_local_model = "small"
    finally:
        conn.close()
    fast_note = "" if (not fast_cfg or fast_ready) else (
        "음성·화면 조작 전용 빠른 모델의 API 키가 없어 일반 대화 모델로 진행해요.")
    check = win_hooks.validate_hotkey(hotkey) if hotkey else {"ok": False, "display": "", "message": ""}
    # v0.9.0: 상태 조회 한 번에 SQLite 연결을 1개만 연다(CI 처럼 디스크가 느린 곳에서 100ms 넘던 원인).
    scan = stt.scan_stt(settings, selected=selected_local_model)
    install_info = stt.install_status(settings, selected=selected_local_model)
    ctl = drive.controller_for(settings)
    key = str(getattr(settings, "data_dir", "") or "default")
    with _runtime_lock:
        rt = _runtimes.get(key)
    with _active_runs_lock:
        active_run = str(_active_drive_runs.get(key) or "")
        active_sid = str(_active_drive_sessions.get(key) or "")
    engine_now = (rt.engine if rt is not None else _last_engines.get(key))
    try:
        recording_now = bool(engine_now.recording) if engine_now is not None else False
    except Exception:  # noqa: BLE001
        recording_now = False
    return {
        "enabled": enabled, "mode": mode, "hotkey": hotkey, "hotkey_valid": bool(check.get("ok")),
        "hotkey_display": str(check.get("display") or ""), "hotkey_message": str(check.get("message") or ""),
        "stt_backend": stt_backend, "confirm_danger": confirm_danger, "live_preview": live_preview,
        "live_preview_partial": live_preview_partial,
        "alarm_enabled": tts_ack_enabled, "tts_ack_enabled": tts_ack_enabled,
        "alarm": _alarm_status_safe(settings, tts_ack_enabled),
        "tts": _alarm_status_safe(settings, tts_ack_enabled),
        "overlay_enabled": overlay_enabled, "ai_fallback": ai_fallback, "close_to_tray": close_to_tray,
        "drive_enabled": drive_enabled, "input_device": input_device,
        "fast_model": fast_cfg, "fast_model_ready": fast_ready, "fast_model_note": fast_note,
        "openai_ready": bool(scan["openai_key"]), "openai_last4": scan["openai_last4"],
        "local_installed": bool(scan["local_installed"]), "local_ready": bool(scan["local_ready"]),
        "local_model": selected_local_model,
        "small_installed": bool(scan.get("small_installed")), "large_installed": bool(scan.get("large_installed")),
        "install": install_info,
        "recording": recording_now,
        **_hook_status_fields(rt),
        "drive_running": bool(ctl.drive_running), "badge": bool(ctl.badge),
        "active_drive": ({"run_id": active_run, "session_id": active_sid} if active_run else None),
        "pc_lock": drive.pc_lock_owner(),
        "job": bus_for(settings).snapshot(),
    }


__all__ = [
    "VoiceEngine", "VoiceRuntime", "runtime_for", "reset_runtimes", "voice_status", "add_state_listener",
    "cancel_active_drive", "on_run_terminal", "renew_active_drive", "bus_for", "reset_buses", "Utterance",
    "MIN_SPEECH_BYTES", "QUIET_MESSAGE", "SHORT_PRESS_MESSAGE", "THINKING_MESSAGE",
    "start_ai_drive", "follow_run", "VOICE_SESSION_TITLE", "DRIVE_MAX_STEPS",
]
