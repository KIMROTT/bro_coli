"""음성 명령 잡(job) 상태 기계 — 말하는 것과 일하는 것을 나눈다.

- VoiceEngine(발화 처리)이 잡 하나를 만들고 단계를 옮긴다: listening → transcribing → routing → working → done/failed/canceled.
- 단계마다 마감 시간이 있고, 넘으면 on_timeout 콜백으로 워치독이 회수한다(말풍선·락이 굳지 않게).
- API(/api/voice/status, /api/voice/events)와 말풍선은 snapshot()/subscribe() 만 본다.
- 외부 의존 없음(표준 라이브러리 + threading.Timer).
"""

from __future__ import annotations

import itertools
import threading
import time

IDLE = "idle"
LISTENING = "listening"
FINALIZING = "finalizing"
TRANSCRIBING = "transcribing"
ROUTING = "routing"
ACKED = "acked"
WORKING = "working"
DONE = "done"
FAILED = "failed"
CANCELED = "canceled"

ACTIVE_STAGES = (LISTENING, FINALIZING, TRANSCRIBING, ROUTING, ACKED, WORKING)
TERMINAL_STAGES = (DONE, FAILED, CANCELED)

# 단계별 최대 유지 시간(초). 넘기면 워치독이 on_timeout 을 부른다.
STAGE_LIMIT_S = {
    LISTENING: 33.0,      # 녹음 상한 30초 + 여유
    FINALIZING: 8.0,
    TRANSCRIBING: 12.0,   # 실측: large CUDA 0.15초, small CPU 1.2초
    ROUTING: 2.0,
    ACKED: 3.0,
    WORKING: 120.0,       # 잡 전체 상한(설정으로 조정 가능)
}
TERMINAL_KEEP_S = 4.0     # 완료/실패 상태를 상태 API 에 남겨 두는 시간

STAGE_LABEL = {
    IDLE: "",
    LISTENING: "듣는 중…",
    FINALIZING: "녹음 마무리 중…",
    TRANSCRIBING: "인식 중…",
    ROUTING: "할 일 정하는 중…",
    ACKED: "알겠어요",
    WORKING: "실행 중…",
    DONE: "완료",
    FAILED: "실패",
    CANCELED: "취소됨",
}

JOB_TIMEOUT_MESSAGE = "시간이 너무 오래 걸려 멈췄어요. 다시 말씀해 주세요."


class CommandBus:
    """한 번에 하나의 음성 잡만 추적한다(최신 발화가 이전 잡을 대신한다)."""

    def __init__(self, now_fn=None, on_timeout=None):
        self._lock = threading.RLock()
        self._now = now_fn or time.time
        self._on_timeout = on_timeout
        self._seq = itertools.count(1)
        self._job: dict | None = None
        self._revision = 0
        self._timer: threading.Timer | None = None
        self._subscribers: list = []
        self._working_limit = float(STAGE_LIMIT_S[WORKING])

    # ── 설정 ──
    def set_on_timeout(self, fn) -> None:
        with self._lock:
            self._on_timeout = fn

    def set_working_limit(self, seconds: float) -> None:
        try:
            value = float(seconds)
        except (TypeError, ValueError):
            return
        if value > 0:
            with self._lock:
                self._working_limit = max(5.0, min(value, 900.0))

    def subscribe(self, fn) -> callable:
        with self._lock:
            self._subscribers.append(fn)

        def _unsub() -> None:
            with self._lock:
                try:
                    self._subscribers.remove(fn)
                except ValueError:
                    pass
        return _unsub

    # ── 내부 ──
    def _limit_for(self, stage: str) -> float:
        if stage == WORKING:
            return self._working_limit
        return float(STAGE_LIMIT_S.get(stage, 30.0))

    def _notify_locked(self) -> list:
        snap = self.snapshot_locked()
        return [(fn, snap) for fn in list(self._subscribers)]

    def _fire(self, pairs) -> None:
        for fn, snap in pairs:
            try:
                fn(snap)
            except Exception:  # noqa: BLE001 — 구독자 오류가 잡을 막지 않는다
                pass

    def _disarm_locked(self) -> None:
        timer = self._timer
        self._timer = None
        if timer is not None:
            try:
                timer.cancel()
            except Exception:  # noqa: BLE001
                pass

    def _arm_locked(self, job_id: str, seq: int, stage: str) -> None:
        self._disarm_locked()
        if stage not in ACTIVE_STAGES:
            return
        delay = self._limit_for(stage) + 0.05
        timer = threading.Timer(delay, self._on_deadline, args=(job_id, seq))
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _on_deadline(self, job_id: str, seq: int) -> None:
        with self._lock:
            job = self._job
            if not job or job["id"] != job_id or job["seq"] != seq or job["stage"] not in ACTIVE_STAGES:
                return
            snapshot = dict(job)
            cb = self._on_timeout
        if cb is None:
            return
        try:
            cb(snapshot)
        except Exception:  # noqa: BLE001
            pass

    # ── 공개 ──
    def begin(self, *, kind: str = "ptt", session_id: str = "", text: str = "") -> dict:
        with self._lock:
            self._disarm_locked()
            now = float(self._now())
            job = {
                "id": f"j_{next(self._seq)}",
                "seq": 0,
                "kind": str(kind or "ptt"),
                "stage": LISTENING,
                "detail": "",
                "text": str(text or ""),
                "session_id": str(session_id or ""),
                "run_id": "",
                "outcome": "",
                "message": "",
                "started_at": now,
                "stage_started_at": now,
                "updated_at": now,
                "deadline_at": now + self._limit_for(LISTENING),
            }
            self._job = job
            self._revision += 1
            job["seq"] = self._revision
            job["revision"] = self._revision
            self._arm_locked(job["id"], job["seq"], LISTENING)
            pairs = self._notify_locked()
            out = dict(job)
        self._fire(pairs)
        return out

    def set_stage(self, job_id: str, stage: str, detail: str = "", *, text: str | None = None,
                  timeout_s: float | None = None) -> bool:
        with self._lock:
            job = self._job
            if not job or (job_id and job["id"] != job_id):
                return False
            if job["stage"] in TERMINAL_STAGES:
                return False
            now = float(self._now())
            job["stage"] = stage
            job["detail"] = str(detail or "")
            job["stage_started_at"] = now
            job["updated_at"] = now
            if text is not None:
                job["text"] = str(text)
            limit = float(timeout_s) if timeout_s else self._limit_for(stage)
            job["deadline_at"] = now + limit
            self._revision += 1
            job["seq"] = self._revision
            job["revision"] = self._revision
            if stage in ACTIVE_STAGES and timeout_s:
                self._disarm_locked()
                timer = threading.Timer(limit + 0.05, self._on_deadline, args=(job["id"], job["seq"]))
                timer.daemon = True
                self._timer = timer
                timer.start()
            else:
                self._arm_locked(job["id"], job["seq"], stage)
            pairs = self._notify_locked()
            out = dict(job)
        self._fire(pairs)
        return bool(out)

    def set_detail(self, job_id: str, detail: str) -> bool:
        with self._lock:
            job = self._job
            if not job or (job_id and job["id"] != job_id) or job["stage"] in TERMINAL_STAGES:
                return False
            detail = str(detail or "")
            if job["detail"] == detail:
                return False
            job["detail"] = detail
            job["updated_at"] = float(self._now())
            self._revision += 1
            job["revision"] = self._revision  # seq 는 유지: 마감 타이머를 깨지 않는다
            pairs = self._notify_locked()
            out = dict(job)
        self._fire(pairs)
        return bool(out)

    def attach_run(self, job_id: str, run_id: str) -> bool:
        with self._lock:
            job = self._job
            if not job or (job_id and job["id"] != job_id):
                return False
            job["run_id"] = str(run_id or "")
            job["updated_at"] = float(self._now())
            self._revision += 1
            job["revision"] = self._revision
            pairs = self._notify_locked()
            out = dict(job)
        self._fire(pairs)
        return bool(out)

    def progress_for_run(self, run_id: str, detail: str) -> bool:
        """실행기(runner)가 단계 진행을 알려 줄 때 호출. 잡이 그 run 이고 working 이면 detail 갱신."""
        rid = str(run_id or "")
        if not rid:
            return False
        with self._lock:
            job = self._job
            if not job or job.get("run_id") != rid or job["stage"] in TERMINAL_STAGES:
                return False
            job_id = job["id"]
        return self.set_detail(job_id, detail)

    def finish_for_run(self, run_id: str, status: str, message: str = "") -> bool:
        rid = str(run_id or "")
        if not rid:
            return False
        with self._lock:
            job = self._job
            if not job or job.get("run_id") != rid or job["stage"] in TERMINAL_STAGES:
                return False
            job_id = job["id"]
        stage = DONE if status in ("completed", "done", "ok") else (
            CANCELED if status in ("canceled", "cancelled", "user_cancel") else FAILED)
        return self.finish(job_id, stage, message=message)

    def finish(self, job_id: str, status: str = DONE, *, message: str = "", detail: str = "") -> bool:
        with self._lock:
            job = self._job
            if not job or (job_id and job["id"] != job_id):
                return False
            now = float(self._now())
            stage = status if status in TERMINAL_STAGES else FAILED
            job["stage"] = stage
            job["outcome"] = stage
            job["message"] = str(message or "")
            if detail:
                job["detail"] = str(detail)
            job["stage_started_at"] = now
            job["updated_at"] = now
            job["deadline_at"] = now + TERMINAL_KEEP_S
            self._revision += 1
            job["seq"] = self._revision
            job["revision"] = self._revision
            self._disarm_locked()
            if stage in TERMINAL_STAGES:
                timer = threading.Timer(TERMINAL_KEEP_S, self._clear_terminal, args=(job["id"], job["seq"]))
                timer.daemon = True
                self._timer = timer
                timer.start()
            pairs = self._notify_locked()
            out = dict(job)
        self._fire(pairs)
        return bool(out)

    def _clear_terminal(self, job_id: str, seq: int) -> None:
        with self._lock:
            job = self._job
            if not job or job["id"] != job_id or job["seq"] != seq or job["stage"] not in TERMINAL_STAGES:
                return
            self._job = None
            self._timer = None
            self._revision += 1
            pairs = self._notify_locked()
        self._fire(pairs)

    def reset(self) -> None:
        """테스트·런타임 정리용 — 잡과 타이머를 모두 비운다."""
        with self._lock:
            self._disarm_locked()
            self._job = None
            self._revision += 1
            pairs = self._notify_locked()
        self._fire(pairs)

    def snapshot_locked(self) -> dict | None:
        job = self._job
        if not job:
            return None
        now = float(self._now())
        out = dict(job)
        out["elapsed_ms"] = int(max(0.0, (now - float(job.get("started_at") or now)) * 1000))
        out["stage_elapsed_ms"] = int(max(0.0, (now - float(job.get("stage_started_at") or now)) * 1000))
        out["remaining_ms"] = int(max(0.0, (float(job.get("deadline_at") or now) - now) * 1000))
        out["revision"] = self._revision
        out["label"] = STAGE_LABEL.get(job.get("stage") or IDLE, "")
        return out

    def snapshot(self) -> dict | None:
        with self._lock:
            return self.snapshot_locked()

    def current(self) -> dict | None:
        with self._lock:
            return dict(self._job) if self._job else None

    def current_id(self) -> str:
        with self._lock:
            return str(self._job["id"]) if self._job else ""


__all__ = [
    "CommandBus", "IDLE", "LISTENING", "FINALIZING", "TRANSCRIBING", "ROUTING", "ACKED", "WORKING",
    "DONE", "FAILED", "CANCELED", "ACTIVE_STAGES", "TERMINAL_STAGES", "STAGE_LIMIT_S", "STAGE_LABEL",
    "JOB_TIMEOUT_MESSAGE", "TERMINAL_KEEP_S",
]
