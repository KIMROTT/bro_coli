"""PTT 음성 제어 엔진.

- 무료 즉시 명령(freefall)과 AI Drive 실행을 연결한다.
- 녹음·전사·실행은 주입 가능(FakeRecorder/FakeSTT)해서 테스트가 실제 마이크·네트워크를 건드리지 않는다.
- 위험 명령 1초 확인, Esc 2회 정지, 사용자 입력 일시정지, 화면 전송 배지는 drive/overlay 모듈과 함께 동작한다.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from ..db import repo
from ..db.connection import connect
from ..llm import fallback as llm_fallback
from ..llm import registry
from ..secrets.vault import Vault
from . import drive, freefall, overlay as overlay_core, presence, stt, win_hooks, win_input
from . import win_audio

VOICE_SESSION_TITLE = "음성 명령"
DRIVE_MAX_STEPS = 25
_active_drive_runs: dict[str, str] = {}
_active_drive_sessions: dict[str, str] = {}
_active_runs_lock = threading.Lock()
CONFIRM_SECONDS = 1.0
ALWAYS_CHUNK_SECONDS = 4.0
PREVIEW_INTERVAL_S = 1.0
MIN_SPEECH_BYTES = int(win_audio.SAMPLE_RATE * 2 * win_audio.MIN_SPEECH_SECONDS)  # 0.25초
QUIET_MESSAGE = "소리가 작아요. 조금만 더 크게 말씀해 주세요."
SHORT_PRESS_MESSAGE = "버튼을 길게 누른 채로 말씀해 주세요."
THINKING_MESSAGE = overlay_core.THINKING_TEXT
TRANSCRIBE_TIMEOUT_S = 25.0   # v0.8.6: 전사가 이 시간을 넘으면 멈추고 안내한다(무한 멈춤 방지)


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
    """녹음→전사→즉시 명령/AI 전달 상태 기계."""

    def __init__(self, settings, *, recorder_factory=None, transcribe_fn=None, input_kind_fn=None,
                 overlay_show=None, overlay_hold=None, overlay_hide=None, executor=None,
                 ai_starter=None, foreground_fn=None, auto_timers: bool = False, now_fn=None,
                 overlay_thinking=None, overlay_clear_badge=None, transcribe_timeout: float | None = None):
        self.settings = settings
        self.transcribe_timeout = float(transcribe_timeout if transcribe_timeout is not None else TRANSCRIBE_TIMEOUT_S)
        self.recorder_factory = recorder_factory or (
            lambda: win_audio.WinRecorder(device_id=self._setting("voice.input_device", "")))
        self.transcribe_fn = transcribe_fn or self._default_transcribe
        self.input_kind_fn = input_kind_fn or (lambda: win_input.foreground_kind())
        self.foreground_fn = foreground_fn or (lambda: win_input.foreground_kind())
        self.overlay_show = overlay_show or overlay_core.show_text
        self.overlay_hold = overlay_hold or overlay_core.show_listening
        self.overlay_hide = overlay_hide or overlay_core.hide
        self.overlay_thinking = overlay_thinking or overlay_core.show_thinking
        self.overlay_clear_badge = overlay_clear_badge or overlay_core.clear_badge
        self.executor = executor or drive.LocalExecutor()
        self.ai_starter = ai_starter or (lambda text: start_ai_drive(settings, text))
        self.auto_timers = bool(auto_timers)
        self.now_fn = now_fn or time.time
        self._lock = threading.RLock()
        self.recording = False
        self.mode = "ptt"
        self._recorder = None
        self._stop_event = None
        self._record_thread = None
        self._record_pcm: bytes | None = None
        self._record_error: Exception | None = None
        self._preview_stop = None
        self._preview_thread = None
        self._preview_last = ""
        self._preview_busy = False
        self.last_action: dict | None = None
        self.pending_confirm: dict | None = None
        self._confirm_timer: threading.Timer | None = None
        self._always_stop: threading.Event | None = None
        self._always_thread: threading.Thread | None = None
        self._processing = False
        self._epoch = 0
        self._record_epoch = 0
        self._record_result: dict | None = None
        self.events: list[dict] = []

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

    # ── 표시 ──
    def _say(self, text: str) -> None:
        try:
            self.overlay_show(text)
        except Exception:  # noqa: BLE001
            pass

    def _hold(self, text: str) -> None:
        try:
            self.overlay_hold(text)
        except Exception:  # noqa: BLE001
            pass

    def _thinking(self, text: str | None = None) -> None:
        try:
            self.overlay_thinking(text or THINKING_MESSAGE)
        except Exception:  # noqa: BLE001
            pass

    def _clear_badge(self) -> None:
        try:
            self.overlay_clear_badge()
        except Exception:  # noqa: BLE001
            pass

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
            drive.controller_for(self.settings).end_drive_run()
        except Exception:  # noqa: BLE001
            pass
        self._clear_badge()
        try:
            overlay_core.set_hint("")
        except Exception:  # noqa: BLE001
            pass

    # ── 즉시 명령 / AI 전달 ──
    def dispatch_transcript(self, text: str, *, foreground: str | None = None,
                            now: float | None = None, confirm_danger: bool | None = None) -> dict:
        text = str(text or "").strip()
        if not text:
            return {"route": "none", "message": "무슨 말인지 못 들었어요."}
        self._preempt_previous()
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
                self._say(out["message"])
                if self.auto_timers:
                    timer = threading.Timer(CONFIRM_SECONDS, self._confirm_fire, args=(token,))
                    timer.daemon = True
                    self._confirm_timer = timer
                    timer.start()
                return {"route": "local", "confirm": True, "action": action, "message": out["message"]}
            result = self._execute(action)
            return {"route": "local", "confirm": False, "action": action, "result": result, "message": result}
        # AI 전달
        if not bool(self._setting("voice.ai_fallback", True)):
            self._say(out.get("message") or "목록에 없는 명령이에요.")
            return {"route": "ai", "reason": out.get("reason"), "message": out.get("message"), "started": False}
        self._thinking()  # v0.8.3: 실제 답변이 올 때까지 '콜리가 생각 중이에요' + 스피너
        run_id = ""
        my_epoch = self._epoch
        try:
            run_id = str(self.ai_starter(text) or "")
            self.events.append({"kind": "ai_started", "run_id": run_id, "reason": out.get("reason")})
            if run_id and self.auto_timers:
                threading.Thread(target=follow_run, args=(self.settings, run_id),
                                 kwargs={"overlay_fn": self.overlay_show, "thinking_fn": self._thinking,
                                         "is_current": (lambda ep=my_epoch: self._epoch == ep)},
                                 daemon=True, name="broccoli-voice-follow").start()
        except Exception as exc:  # noqa: BLE001
            self._say(f"AI 실행을 시작하지 못했어요: {exc}")
            return {"route": "ai", "reason": out.get("reason"), "started": False, "message": out.get("message")}
        return {"route": "ai", "reason": out.get("reason"), "started": bool(run_id), "run_id": run_id,
                "message": out.get("message")}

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

    # ── 녹음(PTT) ──
    def start_recording(self) -> bool:
        with self._lock:
            if self.recording:
                return False
        # v0.8.3: 다시 PTT를 누르면 진행 중인 이전 음성/AI/Drive 작업을 즉시 취소하고 새로 듣는다.
        self._preempt_previous()
        with self._lock:
            self.recording = True
            self._record_epoch = self._epoch
            self._record_pcm = None
            self._record_error = None
            result_box = {"pcm": b"", "error": None, "epoch": self._epoch}
            self._record_result = result_box
            self._preview_last = ""
            self._preview_busy = False
            stop_event = threading.Event()
            self._stop_event = stop_event
            owner = f"mic:{id(self)}:{self._epoch}"
            try:
                drive.acquire_pc_lock(owner, kind="mic", force=True)
            except Exception:  # noqa: BLE001 — 락은 안내용이므로 마이크를 막지 않는다
                pass
            try:
                recorder = self.recorder_factory()
            except Exception as exc:  # noqa: BLE001
                self.recording = False
                self._record_error = exc
                result_box["error"] = exc
                try:
                    drive.release_pc_lock(owner)
                except Exception:  # noqa: BLE001
                    pass
                self._say(voice_error_message("mic", str(getattr(exc, "message", "") or exc)))
                return False
            self._recorder = recorder

        def work():
            try:
                pcm = recorder.record(stop_event)
                result_box["pcm"] = bytes(pcm or b"")
                with self._lock:
                    if self._record_result is result_box:
                        self._record_pcm = result_box["pcm"]
            except Exception as exc:  # noqa: BLE001
                result_box["error"] = exc
                with self._lock:
                    if self._record_result is result_box:
                        self._record_error = exc

        self._record_thread = threading.Thread(target=work, daemon=True, name="broccoli-ptt-record")
        self._record_thread.start()
        self._hold("듣는 중…")
        if self.auto_timers and bool(self._setting("voice.live_preview", True)):
            self._start_live_preview()
        return True

    def _start_live_preview(self) -> None:
        self._preview_stop = threading.Event()
        stop_ev = self._preview_stop

        def loop():
            while not stop_ev.wait(PREVIEW_INTERVAL_S):
                with self._lock:
                    pcm_len = len((self._record_pcm or b"")) if self._record_pcm else None
                if not self.recording:
                    return
                # 지금까지 모은 PCM 은 기록이 끝나야 받을 수 있으므로, 실시간 미리보기는
                # 녹음기에서 중간 스냅샷을 주는 경우에만 사용한다(없으면 '듣는 중…' 유지).
                snap = getattr(self._recorder, "peek_pcm", None)
                if not callable(snap):
                    continue
                try:
                    partial = snap()
                except Exception:  # noqa: BLE001
                    continue
                if not partial or len(partial) < 6400:  # 0.2초 미만
                    continue
                if win_audio.is_silent(partial):
                    continue  # v0.8.2: 무음 조각은 미리 인식하지 않는다(환각 방지)
                with self._lock:
                    if self._preview_busy:
                        continue
                    self._preview_busy = True
                try:
                    wav = win_audio.pcm_to_wav(partial)
                    preview = stt.drop_hallucination(str(self.transcribe_fn(wav) or "").strip())
                    if preview and preview != self._preview_last and self.recording:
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

        self._preview_thread = threading.Thread(target=loop, daemon=True, name="broccoli-ptt-preview")
        self._preview_thread.start()

    def _stop_preview(self) -> None:
        if self._preview_stop is not None:
            self._preview_stop.set()
            self._preview_stop = None

    def finish_recording(self, *, timeout: float = 8.0) -> dict:
        """녹음을 멈추고 전사·실행까지 마친다(동기).

        v0.8.6: 어떤 실패(마이크·무음·시간 초과·모델 오류·무응답)에서도 즉시 상태를 풀고
        짧은 한국어 안내를 남긴 뒤 말풍선을 자동으로 닫는다. 전사에는 시간 제한을 둔다.
        """
        with self._lock:
            if not self.recording:
                return {"ok": False, "message": "듣고 있지 않아요."}
            stop_event = self._stop_event
            thread = self._record_thread
            rec_epoch = self._record_epoch
            result_box = self._record_result
            recorder = self._recorder

        def stale() -> bool:
            return self._epoch != rec_epoch

        self._stop_preview()
        if stop_event is not None:
            stop_event.set()
        try:
            if recorder is not None and hasattr(recorder, "stop"):
                recorder.stop()
        except Exception:  # noqa: BLE001
            pass
        if thread is not None:
            thread.join(timeout)
        if stale():
            # 새 PTT 가 이미 새 녹음을 시작했으므로 공유 필드는 건드리지 않는다.
            return {"ok": False, "error": "preempted", "canceled": True}
        record_timed_out = bool(thread is not None and thread.is_alive())
        with self._lock:
            pcm = (result_box or {}).get("pcm") or self._record_pcm or b""
            err = (result_box or {}).get("error") if result_box is not None else self._record_error
            if self._record_result is result_box:
                self.recording = False
                self._record_pcm = None
                self._record_error = None
                self._recorder = None
                self._stop_event = None
                self._record_thread = None
                self._record_result = None
                if record_timed_out:
                    self._epoch += 1  # 늦게 도착하는 녹음 결과를 버린다
        try:
            if record_timed_out and err is None:
                return self._finish_error("mic_timeout", "mic_timeout")
            if err is not None:
                detail = getattr(err, "message", "") or str(err) or ""
                return self._finish_error("mic", "mic", detail)
            if not pcm or len(pcm) < MIN_SPEECH_BYTES:  # 0.25초 미만: 짧게 눌렀다 뗌
                self._say(SHORT_PRESS_MESSAGE)
                return {"ok": False, "error": "too_short", "message": SHORT_PRESS_MESSAGE}
            if win_audio.is_silent(pcm):
                # 시간은 충분하지만 소리 크기(RMS)가 작음 → 별도 문구(v0.8.3)
                self._say(QUIET_MESSAGE)
                return {"ok": False, "error": "too_quiet", "skipped": "quiet", "message": QUIET_MESSAGE}
            wav = win_audio.pcm_to_wav(pcm)
            text, error_kind, detail = self._transcribe_with_timeout(wav)
            if stale():
                return {"ok": False, "error": "preempted", "canceled": True}
            if error_kind:
                return self._finish_error(error_kind, error_kind, detail)
            text = stt.drop_hallucination(str(text or "").strip())
            if not text:
                return self._finish_error("empty", "empty")
            self._thinking()  # v0.8.3: 인식이 끝나면 작업·AI 실행 중 스피너 표시
            result = self.dispatch_transcript(text)
            result["text"] = text
            result["ok"] = True
            return result
        except Exception as exc:  # noqa: BLE001 — 어떤 예외에도 말풍선이 굳지 않게
            return self._finish_error("unknown", "unknown", str(exc))
        finally:
            try:
                drive.release_pc_lock(f"mic:{id(self)}:{rec_epoch}")
            except Exception:  # noqa: BLE001
                pass

    def _finish_error(self, error_kind: str, msg_kind: str, detail: str = "") -> dict:
        """실패 안내를 말풍선에 짧게 띄운다(assistant 말풍선이 파란 사용자 말풍선을 대체하고 TTL 뒤 닫힘)."""
        msg = voice_error_message(msg_kind, detail)
        try:
            self._say(msg)
        except Exception:  # noqa: BLE001
            pass
        self.events.append({"kind": "error", "error": error_kind})
        # 기존 호출부 호환: error 에는 사람이 읽는 안내 문구, error_kind 에는 유형 코드(mic/timeout/model:...)
        return {"ok": False, "error": msg, "error_kind": error_kind, "message": msg}

    def _transcribe_with_timeout(self, wav: bytes) -> tuple[str, str, str]:
        """(text, error_kind, detail). 제한 시간 안에 전사가 끝나지 않으면 timeout."""
        box: dict = {}

        def work():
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

    # ── 실시간 상시 모드 ──
    def start_always_listening(self) -> bool:
        if self._always_thread is not None and self._always_thread.is_alive():
            return True
        stop_ev = threading.Event()
        self._always_stop = stop_ev

        def loop():
            while not stop_ev.is_set():
                try:
                    recorder = self.recorder_factory()
                except Exception as exc:  # noqa: BLE001
                    self._say(getattr(exc, "message", "") or "마이크를 열지 못했어요.")
                    return
                chunk_stop = threading.Event()

                # stop_ev 를 chunk_stop 에 잇는다
                def wait_stop():
                    stop_ev.wait()
                    chunk_stop.set()
                threading.Thread(target=wait_stop, daemon=True).start()
                try:
                    pcm = recorder.record(chunk_stop, max_seconds=ALWAYS_CHUNK_SECONDS)
                    self.process_always_chunk(pcm)
                except Exception as exc:  # noqa: BLE001
                    self._say(getattr(exc, "message", "") or "마이크 녹음에 문제가 생겼어요.")
                    time.sleep(1.0)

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
        self._thinking()
        result = self.dispatch_transcript(text)
        result["text"] = text
        result["ok"] = True
        return result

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
        if self._stop_event is not None:
            self._stop_event.set()
        try:
            if self._recorder is not None and hasattr(self._recorder, "stop"):
                self._recorder.stop()
        except Exception:  # noqa: BLE001
            pass
        with self._lock:
            rec_epoch = self._record_epoch
            self.recording = False
            self._record_pcm = None
            self._record_error = None
            self._recorder = None
            self._stop_event = None
            self._record_thread = None
            self._record_result = None
            self._epoch += 1
        try:
            drive.release_pc_lock(f"mic:{id(self)}:{rec_epoch}")
        except Exception:  # noqa: BLE001
            pass
        try:
            cancel_active_drive(self.settings)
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


def _ensure_voice_session(conn, preferred_session_id: str = "") -> str:
    """현재 열려 있는 채팅 세션이 있으면 그 세션을 쓰고, 없을 때만 새 대화를 만든다(v0.8.2)."""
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
    return str(repo.create_session(conn, VOICE_SESSION_TITLE)["id"])


def start_ai_drive(settings, text: str, *, start_thread: bool = True, session_id: str = "") -> str:
    """음성 인식문을 현재 채팅 세션(없으면 새 '음성 명령' 세션)의 Drive 실행으로 넘긴다."""
    from . import runner  # 순환 import 방지

    conn = connect(settings.db_path)
    try:
        sid = _ensure_voice_session(conn, session_id)
        reasoning = str(repo.get_setting(conn, "llm.reasoning_level", "auto") or "auto")
        run = repo.create_run(conn, sid, text, max_steps=DRIVE_MAX_STEPS, reasoning_level=reasoning)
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
    try:
        drive.acquire_pc_lock(run_id, session_id=sid, kind="drive", force=True)
    except Exception:  # noqa: BLE001
        pass
    drive.controller_for(settings).start_drive_run()
    if start_thread:
        with _active_runs_lock:
            _active_drive_runs[key] = run_id
            _active_drive_sessions[key] = sid
        runner.start_run_thread(settings, run_id)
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
        drive.controller_for(settings).end_drive_run()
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


def follow_run(settings, run_id: str, *, overlay_fn=None, poll_s: float = 0.3, timeout_s: float = 180.0,
               sleep_fn=time.sleep, thinking_fn=None, is_current=None) -> str:
    """AI Drive 실행이 끝날 때까지 지켜보다가 마지막 결과를 말풍선에 보여 준다.

    v0.8.3: thinking_fn 이 있으면 진행 중에는 스피너를 유지하고, is_current 가 False 가 되면
    (새 PTT 로 선점됨) 오래된 답변을 덮어쓰지 않고 조용히 끝난다.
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
                key = str(getattr(settings, "data_dir", "") or "default")
                with _active_runs_lock:
                    if _active_drive_runs.get(key) == run_id:
                        _active_drive_runs.pop(key, None)
                        _active_drive_sessions.pop(key, None)
                drive.controller_for(settings).end_drive_run()
                drive.release_pc_lock(run_id)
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
    drive.controller_for(settings).end_drive_run()
    drive.release_pc_lock(run_id)
    return ""


# ── 실행 중 런타임(훅 연결) ────────────────────────────────────
class VoiceRuntime:
    """앱 서버가 켜져 있는 동안 전역 훅·상시 듣기를 관리한다."""

    def __init__(self, settings):
        self.settings = settings
        self.engine = VoiceEngine(settings, auto_timers=True)
        self.hook: win_hooks.HookThread | None = None
        self.hook_error = ""
        self._lock = threading.RLock()
        drive.set_overlay_sink(lambda text, badge=False: (overlay_core.show_badge(text) if badge
                                                           else overlay_core.show_text(text)))

    def _read(self, key: str, default):
        conn = connect(self.settings.db_path)
        try:
            return repo.get_setting(conn, key, default)
        finally:
            conn.close()

    def reload(self) -> dict:
        with self._lock:
            self.stop()
            enabled = bool(self._read("voice.ptt_enabled", False))
            if not enabled:
                _notify_state(False)
                return self.status()
            mode = str(self._read("voice.mode", "ptt") or "ptt")
            hotkey = str(self._read("voice.hotkey", "") or "")
            check = win_hooks.validate_hotkey(hotkey)
            if not check.get("ok"):
                self.hook_error = str(check.get("message") or "단축키가 올바르지 않아요.")
                return self.status()
            self.engine.mode = "always" if mode == "always" else "ptt"

            def on_down():
                if self.engine.mode == "ptt":
                    threading.Thread(target=self.engine.start_recording, daemon=True).start()

            def on_up():
                if self.engine.mode == "ptt":
                    threading.Thread(target=self.engine.finish_recording, daemon=True).start()

            def on_user_input():
                ctl = drive.controller_for(self.settings)
                if ctl.drive_running:
                    ctl.note_user_input()

            def on_escape():
                ctl = drive.controller_for(self.settings)
                if ctl.drive_running and ctl.note_escape():
                    cancel_active_drive(self.settings)
                self.engine.cancel_pending()
                if self.engine.recording:
                    self.engine.cancel_recording()
                try:
                    overlay_core.clear_badge()
                except Exception:  # noqa: BLE001
                    pass

            self.hook = win_hooks.HookThread(hotkey, on_down=on_down, on_up=on_up,
                                             on_user_input=on_user_input, on_escape=on_escape)
            if not self.hook.start():
                self.hook_error = self.hook.error or "전역 단축키를 켜지 못했어요."
                self.hook = None
                return self.status()
            self.hook_error = ""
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
    finally:
        conn.close()
    fast_note = "" if (not fast_cfg or fast_ready) else (
        "음성·화면 조작 전용 빠른 모델의 API 키가 없어 일반 대화 모델로 진행해요.")
    check = win_hooks.validate_hotkey(hotkey) if hotkey else {"ok": False, "display": "", "message": ""}
    scan = stt.scan_stt(settings)
    ctl = drive.controller_for(settings)
    key = str(getattr(settings, "data_dir", "") or "default")
    with _runtime_lock:
        rt = _runtimes.get(key)
    with _active_runs_lock:
        active_run = str(_active_drive_runs.get(key) or "")
        active_sid = str(_active_drive_sessions.get(key) or "")
    return {
        "enabled": enabled, "mode": mode, "hotkey": hotkey, "hotkey_valid": bool(check.get("ok")),
        "hotkey_display": str(check.get("display") or ""), "hotkey_message": str(check.get("message") or ""),
        "stt_backend": stt_backend, "confirm_danger": confirm_danger, "live_preview": live_preview,
        "overlay_enabled": overlay_enabled, "ai_fallback": ai_fallback, "close_to_tray": close_to_tray,
        "drive_enabled": drive_enabled, "input_device": input_device,
        "fast_model": fast_cfg, "fast_model_ready": fast_ready, "fast_model_note": fast_note,
        "openai_ready": bool(scan["openai_key"]), "openai_last4": scan["openai_last4"],
        "local_installed": bool(scan["local_installed"]), "local_ready": bool(scan["local_ready"]),
        "local_model": str(scan.get("local_model") or "small"),
        "small_installed": bool(scan.get("small_installed")), "large_installed": bool(scan.get("large_installed")),
        "install": stt.install_status(settings),
        "recording": bool(rt.engine.recording) if rt else False,
        "hook_running": bool(rt and rt.hook and rt.hook.running), "hook_error": (rt.hook_error if rt else ""),
        "drive_running": bool(ctl.drive_running), "badge": bool(ctl.badge),
        "active_drive": ({"run_id": active_run, "session_id": active_sid} if active_run else None),
        "pc_lock": drive.pc_lock_owner(),
    }


__all__ = [
    "VoiceEngine", "VoiceRuntime", "runtime_for", "reset_runtimes", "voice_status", "add_state_listener",
    "cancel_active_drive",
    "MIN_SPEECH_BYTES", "QUIET_MESSAGE", "SHORT_PRESS_MESSAGE", "THINKING_MESSAGE",
    "start_ai_drive", "follow_run", "VOICE_SESSION_TITLE", "DRIVE_MAX_STEPS",
]
