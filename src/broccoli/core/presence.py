"""UI 존재 표시 — 프론트가 알려 주는 '지금 보고 있는 화면·대화방 + 창 포커스' 상태(v0.5.3).

프로세스 메모리에만 둔다(DB 아님). 대화 화면은 포커스·화면 전환·대화방 전환 때와 10초 하트비트로
`POST /api/system/presence` 를 보내고, 백그라운드 알림(예약 작업 완료 등)은
`is_viewing(session_id)` 가 참이면 — 사용자가 그 대화방을 보고 있고 창이 포커스 상태이므로 —
불필요한 윈도우 토스트를 건너뛴다. 오래된 표시(TTL)는 '보고 있지 않음'으로 본다.
"""

from __future__ import annotations

import threading
import time

PRESENCE_TTL_S = 30.0

_lock = threading.Lock()
_state: dict = {"focused": False, "view": "", "session_id": "", "ts": 0.0}


def update(*, focused: bool, view: str = "", session_id: str = "", now: float | None = None) -> dict:
    """프론트가 보고한 상태를 저장한다(focused=창 포커스 && 화면 보임)."""
    with _lock:
        _state.update({
            "focused": bool(focused),
            "view": str(view or "")[:40],
            "session_id": str(session_id or "")[:120],
            "ts": float(now if now is not None else time.time()),
        })
        return dict(_state)


def reset() -> None:
    """테스트·창 닫힘 정리용 — '보고 있지 않음' 상태로 되돌린다."""
    with _lock:
        _state.update({"focused": False, "view": "", "session_id": "", "ts": 0.0})


def snapshot(now: float | None = None, ttl: float = PRESENCE_TTL_S) -> dict:
    with _lock:
        st = dict(_state)
    now_t = float(now if now is not None else time.time())
    st["fresh"] = bool(st.get("ts")) and (now_t - float(st.get("ts") or 0.0)) <= ttl
    return st


def is_viewing(session_id: str, *, now: float | None = None, ttl: float = PRESENCE_TTL_S) -> bool:
    """프론트가 '지금 이 대화방을 보고 있고 창이 포커스'라고 최근(ttl 이내) 알려 왔는지."""
    sid = str(session_id or "")
    if not sid:
        return False
    with _lock:
        st = dict(_state)
    now_t = float(now if now is not None else time.time())
    fresh = bool(st.get("ts")) and (now_t - float(st.get("ts") or 0.0)) <= ttl
    return bool(fresh and st.get("focused") and st.get("view") == "chat" and str(st.get("session_id") or "") == sid)


__all__ = ["PRESENCE_TTL_S", "update", "reset", "snapshot", "is_viewing"]
