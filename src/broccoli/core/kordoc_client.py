"""kordoc 내장 번들(노드 워커) 클라이언트.

- `build/kordoc-bundle`(개발) 또는 PyInstaller `_internal/kordoc`(배포)의 `node.exe`와
  `kordoc_broccoli.mjs`를 JSON-line 워커로 지연 기동한다.
- 시스템 Node.js/PATH/네트워크에 의존하지 않는다(`KORDOC_OFFLINE=1`).
- 워커는 앱 프로세스당 하나를 재사용하고, 종료 시 atexit 로 정리한다.
"""

from __future__ import annotations

import atexit
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

BUNDLE_ENV = "BROCCOLI_KORDOC_BUNDLE"
NODE_ENV = "BROCCOLI_KORDOC_NODE"
DEFAULT_TIMEOUT = 30.0


class KordocWorkerError(Exception):
    """kordoc 워커 오류. kind: permanent | transient"""

    def __init__(self, message: str, kind: str = "permanent"):
        super().__init__(message)
        self.message = str(message)
        self.kind = kind


def _candidate_bundle_dirs() -> list[Path]:
    cands: list[Path] = []
    env = os.environ.get(BUNDLE_ENV, "").strip()
    if env:
        cands.append(Path(env))
    # 개발 모드: 저장소/build/kordoc-bundle (이 파일은 src/broccoli/core/)
    here = Path(__file__).resolve()
    for parent in here.parents:
        c = parent / "build" / "kordoc-bundle"
        if c.is_dir():
            cands.append(c)
            break
    # 배포 모드: PyInstaller onedir → _internal/kordoc
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        cands.append(Path(meipass) / "kordoc")
    exe_dir = Path(sys.executable).resolve().parent
    cands.append(exe_dir / "_internal" / "kordoc")
    cands.append(exe_dir / "kordoc")
    return cands


def find_bundle_dir() -> Path | None:
    for cand in _candidate_bundle_dirs():
        try:
            if (cand / "kordoc_broccoli.mjs").is_file():
                return cand
        except OSError:
            continue
    return None


def _node_executable(bundle: Path) -> str | None:
    env = os.environ.get(NODE_ENV, "").strip()
    if env and Path(env).is_file():
        return env
    bundled = bundle / "node.exe"
    if bundled.is_file():
        return str(bundled)
    # 개발 환경 폴백(배포 번들에는 항상 node.exe 가 포함된다)
    if not getattr(sys, "frozen", False):
        import shutil
        found = shutil.which("node.exe") or shutil.which("node")
        if found:
            return found
    return None


class KordocWorker:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._reader: threading.Thread | None = None
        self._next_id = 0
        self._bundle: Path | None = None

    # ── 프로세스 관리 ────────────────────────────────────────
    def _start(self) -> None:
        bundle = find_bundle_dir()
        if bundle is None:
            raise KordocWorkerError(
                "한글 문서 엔진(kordoc 번들)을 찾지 못했어요. 설치 파일을 다시 실행해 주세요.", "permanent")
        node = _node_executable(bundle)
        if not node:
            raise KordocWorkerError(
                "한글 문서 엔진(node.exe)을 찾지 못했어요. 설치 파일을 다시 실행해 주세요.", "permanent")
        entry = bundle / "kordoc_broccoli.mjs"
        env = os.environ.copy()
        env["KORDOC_OFFLINE"] = "1"
        env["BROCCOLI_KORDOC"] = "1"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            proc = subprocess.Popen(
                [node, str(entry)],
                cwd=str(bundle),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=flags,
            )
        except OSError as exc:
            raise KordocWorkerError(f"한글 문서 엔진을 시작하지 못했어요: {exc}", "transient") from None
        self._proc = proc
        self._bundle = bundle
        self._lines = queue.Queue()
        lines: queue.Queue[str | None] = self._lines

        def _pump() -> None:
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    lines.put(line)
            except Exception:  # noqa: BLE001
                pass
            finally:
                lines.put(None)

        th = threading.Thread(target=_pump, name="kordoc-stdout", daemon=True)
        th.start()
        self._reader = th

    def _kill_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except Exception:  # noqa: BLE001
                pass
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.5)
                except Exception:  # noqa: BLE001
                    try:
                        proc.kill()
                    except Exception:  # noqa: BLE001
                        pass

    def close(self) -> None:
        with self._lock:
            self._kill_locked()

    def _ensure_started(self) -> None:
        if self._proc is None or self._proc.poll() is not None:
            self._kill_locked()
            self._start()

    # ── 요청 ────────────────────────────────────────────────
    def request(self, op: str, payload: dict | None = None, *, timeout: float = DEFAULT_TIMEOUT) -> dict:
        with self._lock:
            last_err: Exception | None = None
            for attempt in range(2):
                try:
                    self._ensure_started()
                    assert self._proc is not None and self._proc.stdin is not None
                    self._next_id += 1
                    req_id = self._next_id
                    body = {"id": req_id, "op": op, "payload": payload or {}}
                    try:
                        self._proc.stdin.write(json.dumps(body, ensure_ascii=False) + "\n")
                        self._proc.stdin.flush()
                    except Exception as exc:  # noqa: BLE001
                        raise KordocWorkerError(f"한글 문서 엔진에 요청하지 못했어요: {exc}", "transient") from None
                    deadline = timeout
                    while True:
                        try:
                            line = self._lines.get(timeout=deadline)
                        except queue.Empty:
                            self._kill_locked()
                            raise KordocWorkerError("한글 문서 처리 시간이 너무 오래 걸려요(시간 초과).", "transient") from None
                        if line is None:
                            self._kill_locked()
                            raise KordocWorkerError("한글 문서 엔진이 예기치 않게 종료됐어요.", "transient")
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            msg = json.loads(line)
                        except ValueError:
                            continue
                        if msg.get("id") != req_id:
                            continue
                        if msg.get("ok"):
                            return msg.get("result") or {}
                        raise KordocWorkerError(str(msg.get("error") or "한글 문서 처리에 실패했어요."), "permanent")
                except KordocWorkerError as exc:
                    last_err = exc
                    self._kill_locked()
                    if exc.kind == "transient" and attempt == 0:
                        continue
                    raise
                except Exception as exc:  # noqa: BLE001
                    last_err = KordocWorkerError(str(exc), "transient")
                    self._kill_locked()
                    if attempt == 0:
                        continue
                    raise last_err from None
            raise KordocWorkerError(str(last_err or "한글 문서 처리에 실패했어요."), "permanent")


_worker: KordocWorker | None = None
_worker_lock = threading.Lock()


def worker() -> KordocWorker:
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = KordocWorker()
        return _worker


def request(op: str, payload: dict | None = None, *, timeout: float = DEFAULT_TIMEOUT) -> dict:
    return worker().request(op, payload, timeout=timeout)


def shutdown() -> None:
    global _worker
    with _worker_lock:
        w = _worker
        _worker = None
    if w is not None:
        try:
            w.close()
        except Exception:  # noqa: BLE001
            pass


atexit.register(shutdown)

__all__ = ["KordocWorkerError", "KordocWorker", "worker", "request", "shutdown", "find_bundle_dir"]
