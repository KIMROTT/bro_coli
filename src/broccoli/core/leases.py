"""PC 점유(리스) 관리 — 마이크·화면 조작은 PC에 하나뿐이라는 규칙을 한 곳에서 관리한다.

- v0.9.0: 기존 drive._pc_lock(딕셔너리 + RLock)을 대신한다.
- 리스에는 소유자(owner=run_id 또는 mic 토큰), 스코프(audio/desktop/web), 만료 시각이 있고
  작업이 도구를 실행할 때마다 renew() 로 연장한다. 오래 갱신이 없으면 sweep() 이 회수한다.
- 사용자 발화(마이크)는 항상 force=True 로 선점한다. 다른 대화의 도구는 소유자가 아니면 막힌다.
"""

from __future__ import annotations

import threading
import time

DEFAULT_TTL_S = 180.0
TTL_BY_SCOPE = {"audio": 45.0, "desktop": 180.0, "web": 90.0}
BUSY_MESSAGE = "다른 대화에서 음성/화면 조작 중이에요. 그 작업을 멈추거나 끝낸 뒤에 다시 시도해 주세요."


class LeaseBusyError(RuntimeError):
    """다른 소유자가 PC 점유권을 잡고 있을 때."""

    def __init__(self, message: str = BUSY_MESSAGE, owner: dict | None = None):
        super().__init__(message)
        self.message = message
        self.owner = dict(owner or {})


class LeaseManager:
    """단일 PC 점유권. 한 번에 하나의 리스만 살아 있다."""

    def __init__(self, now_fn=None):
        self._lock = threading.RLock()
        self._lease: dict | None = None
        self._revision = 0
        self._now = now_fn or time.monotonic

    # ── 내부 ──
    def _ttl_for(self, scope: str, ttl: float | None) -> float:
        if ttl is not None:
            try:
                return max(1.0, min(float(ttl), 3600.0))
            except (TypeError, ValueError):
                pass
        return float(TTL_BY_SCOPE.get(str(scope or "desktop"), DEFAULT_TTL_S))

    def _sweep_locked(self) -> dict | None:
        lease = self._lease
        if lease and float(lease.get("expires_at") or 0.0) <= float(self._now()):
            self._lease = None
            self._revision += 1
            return dict(lease)
        return None

    # ── 공개 API ──
    def acquire(self, owner: str, *, session_id: str = "", kind: str = "drive",
                scope: str = "desktop", force: bool = False, ttl: float | None = None) -> dict:
        token = str(owner or "").strip()
        if not token:
            raise ValueError("owner is required")
        with self._lock:
            self._sweep_locked()
            cur = dict(self._lease) if self._lease else {}
            if cur and cur.get("owner") != token and not force:
                raise LeaseBusyError(BUSY_MESSAGE, cur)
            now = float(self._now())
            ttl_s = self._ttl_for(scope, ttl)
            lease = {
                "owner": token,
                "session_id": str(session_id or ""),
                "kind": str(kind or ""),
                "scope": str(scope or "desktop"),
                "since": cur.get("since", now) if cur.get("owner") == token else now,
                "updated_at": now,
                "ttl": ttl_s,
                "expires_at": now + ttl_s,
            }
            self._revision += 1
            lease["revision"] = self._revision
            self._lease = lease
            return dict(lease)

    def release(self, owner: str | None = None) -> None:
        with self._lock:
            if owner is None or not self._lease or self._lease.get("owner") == str(owner):
                if self._lease is not None or owner is None:
                    self._lease = None
                    self._revision += 1

    def owner(self) -> dict:
        with self._lock:
            self._sweep_locked()
            return dict(self._lease or {})

    def held_by(self, owner: str) -> bool:
        with self._lock:
            self._sweep_locked()
            return bool(self._lease) and self._lease.get("owner") == str(owner)

    def renew(self, owner: str, ttl: float | None = None) -> bool:
        with self._lock:
            self._sweep_locked()
            lease = self._lease
            if not lease or lease.get("owner") != str(owner):
                return False
            now = float(self._now())
            ttl_s = self._ttl_for(str(lease.get("scope") or "desktop"), ttl)
            lease["updated_at"] = now
            lease["ttl"] = ttl_s
            lease["expires_at"] = now + ttl_s
            return True

    def sweep(self) -> dict | None:
        with self._lock:
            return self._sweep_locked()

    def snapshot(self) -> dict:
        with self._lock:
            self._sweep_locked()
            return dict(self._lease) if self._lease else {}


__all__ = ["LeaseManager", "LeaseBusyError", "BUSY_MESSAGE", "DEFAULT_TTL_S", "TTL_BY_SCOPE"]
