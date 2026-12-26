"""짧은 확인음 TTS(v0.9.0 Phase 4) — Windows SAPI(System.Speech) 상주 워커.

- PowerShell 프로세스 1개를 앱 수명 동안 유지하며 JSON Lines 로 {"op":"say"/"stop"/"ping"} 를 주고받는다.
- 말하기는 비동기(SpeakAsync)라 응답이 바로 돌아오고, PTT 를 누르면 stop() 으로 즉시 끊는다(barge-in).
- 한국어 음성(Heami 우선, 없으면 설치된 한국어 음성)을 고른다. 음성이 없으면 조용히 비활성 상태가 된다.
- 기본은 꺼짐(설정 voice.tts_ack_enabled=False). 고정된 짧은 확인 문장만 읽으며 개인정보·메일 본문은 읽지 않는다.
- 표준 입출력 파이프만 사용한다(네트워크 없음). 유휴 5분이면 워커를 종료한다.
"""

from __future__ import annotations

import json
import queue
import re
import subprocess
import sys
import threading
import time

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
MAX_TEXT_CHARS = 80
IDLE_STOP_S = 300.0
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")

_PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
try {
  [Console]::InputEncoding  = [System.Text.Encoding]::UTF8
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}
try {
  Add-Type -AssemblyName System.Speech
  $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
} catch {
  Write-Output '{"ok":false,"error":"no_sapi"}'
  [Console]::Out.Flush()
  exit 0
}
try {
  $voices = @($synth.GetInstalledVoices() | Where-Object { $_.Enabled })
  $ko = @($voices | Where-Object { $_.VoiceInfo.Culture.Name -like 'ko*' })
  $pick = $ko | Where-Object { $_.VoiceInfo.Name -like '*Heami*' } | Select-Object -First 1
  if ($null -eq $pick) { $pick = $ko | Select-Object -First 1 }
  if ($null -ne $pick) { $synth.SelectVoice($pick.VoiceInfo.Name) }
} catch {}
$synth.Rate = 1
$synth.Volume = 100
Write-Output ('{"ok":true,"ready":true,"voice":"' + [string]$synth.Voice.Name + '","count":' + @($synth.GetInstalledVoices()).Count + '}')
[Console]::Out.Flush()
function Esc([string]$s) { if ($null -eq $s) { return '' }; return $s.Replace('\','\\').Replace('"','\"').Replace("`r",' ').Replace("`n",' ') }
while ($true) {
  $line = $null
  try { $line = [Console]::In.ReadLine() } catch { break }
  if ($null -eq $line) { break }
  if ([string]::IsNullOrWhiteSpace($line)) { continue }
  $req = $null
  try { $req = $line | ConvertFrom-Json } catch { Write-Output '{"ok":false,"error":"bad_json"}'; [Console]::Out.Flush(); continue }
  $op = [string]$req.op
  if ($op -eq 'quit') { try { $synth.SpeakAsyncCancelAll() } catch {}; Write-Output '{"ok":true}'; [Console]::Out.Flush(); break }
  if ($op -eq 'stop') {
    try { $synth.SpeakAsyncCancelAll() } catch {}
    Write-Output '{"ok":true,"stopped":true}'
  } elseif ($op -eq 'ping') {
    Write-Output ('{"ok":true,"voice":"' + (Esc ([string]$synth.Voice.Name)) + '","speaking":' + $(if ($synth.State -eq 'Speaking') { 'true' } else { 'false' }) + '}')
  } elseif ($op -eq 'say') {
    $text = [string]$req.text
    if ([string]::IsNullOrWhiteSpace($text)) { Write-Output '{"ok":false,"error":"empty"}' }
    else {
      try {
        if ($null -ne $req.rate) { $synth.Rate = [Math]::Max(-10, [Math]::Min(10, [int]$req.rate)) }
        if ($null -ne $req.volume) { $synth.Volume = [Math]::Max(0, [Math]::Min(100, [int]$req.volume)) }
        $synth.SpeakAsyncCancelAll()
        $p = $synth.SpeakAsync($text)
        Write-Output ('{"ok":true,"voice":"' + (Esc ([string]$synth.Voice.Name)) + '"}')
      } catch {
        Write-Output '{"ok":false,"error":"speak_failed"}'
      }
    }
  } else {
    Write-Output '{"ok":false,"error":"unknown_op"}'
  }
  try { [Console]::Out.Flush() } catch {}
}
"""


def sanitize_text(text, *, max_chars: int = MAX_TEXT_CHARS) -> str:
    """읽어 줄 문장 정리: 줄바꿈·제어문자 제거, 공백 정리, 길이 제한."""
    raw = _CONTROL_RE.sub(" ", str(text or ""))
    raw = " ".join(raw.split())
    if len(raw) > max_chars:
        raw = raw[: max(0, max_chars - 1)].rstrip() + "…"
    return raw


def _decode_line(raw) -> dict:
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
    text = text.strip()
    if not text:
        return {"ok": False, "error": "empty"}
    try:
        data = json.loads(text)
    except ValueError:
        idx = text.rfind("{")
        if idx < 0:
            return {"ok": False, "error": "bad_json"}
        try:
            data = json.loads(text[idx:])
        except ValueError:
            return {"ok": False, "error": "bad_json"}
    return data if isinstance(data, dict) else {"ok": False, "error": "bad_json"}


class TtsWorker:
    """SAPI 상주 PowerShell 프로세스. 실패하면 조용히 비활성(ok=False)으로 남는다."""

    def __init__(self, *, popen=None, now_fn=None, idle_stop_s: float = IDLE_STOP_S):
        self._lock = threading.RLock()
        self._proc = None
        self._q: "queue.Queue" = queue.Queue()
        self._popen = popen or self._default_popen
        self._now = now_fn or time.time
        self._idle_stop_s = float(idle_stop_s or IDLE_STOP_S)
        self._last_used = 0.0
        self._idle_timer: threading.Timer | None = None
        self._ready: bool | None = None
        self._voice = ""
        self._unavailable = False

    def _default_popen(self, args: list[str]):
        return subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            shell=False, creationflags=CREATE_NO_WINDOW, bufsize=0)

    def _args(self) -> list[str]:
        return ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS_SCRIPT]

    def _alive_locked(self) -> bool:
        proc = self._proc
        return proc is not None and getattr(proc, "poll", lambda: None)() is None

    def _start_locked(self) -> bool:
        if self._unavailable:
            return False
        if not IS_WINDOWS and self._popen is TtsWorker._default_popen:
            self._unavailable = True
            return False
        try:
            proc = self._popen(self._args())
        except Exception:  # noqa: BLE001
            self._unavailable = True
            return False
        if proc is None:
            self._unavailable = True
            return False
        self._proc = proc
        self._ready = None
        q = self._q = queue.Queue()

        def reader() -> None:
            try:
                out = getattr(proc, "stdout", None)
                while out is not None:
                    line = out.readline()
                    if not line:
                        break
                    q.put(line)
            except Exception:  # noqa: BLE001
                pass
            finally:
                q.put(None)

        threading.Thread(target=reader, daemon=True, name="broccoli-tts-reader").start()
        # 첫 줄은 준비 인사({"ok":true,"ready":true,"voice":...}) — 준비될 때까지 기다린다.
        first = self._read_line_locked(4.0)
        if first is None:
            self._stop_locked()
            self._unavailable = True
            return False
        if not first.get("ok"):
            # SAPI 없음
            self._unavailable = True
            self._stop_locked()
            return False
        self._ready = True
        self._voice = str(first.get("voice") or "")
        return True

    def _read_line_locked(self, timeout: float) -> dict | None:
        deadline = time.monotonic() + max(0.05, float(timeout))
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                line = self._q.get(timeout=min(left, 0.2))
            except queue.Empty:
                continue
            if line is None:
                return None
            data = _decode_line(line)
            if data.get("ok"):
                if data.get("voice"):
                    self._voice = str(data.get("voice") or "")
                return data
            # 오류 응답은 한 번만 돌려준다
            return data

    def _stop_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if self._idle_timer is not None:
            try:
                self._idle_timer.cancel()
            except Exception:  # noqa: BLE001
                pass
            self._idle_timer = None
        if proc is None:
            return
        try:
            stdin = getattr(proc, "stdin", None)
            if stdin is not None:
                stdin.write(b'{"op":"quit"}\n')
                stdin.flush()
        except Exception:  # noqa: BLE001
            pass
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1.5)
                except Exception:  # noqa: BLE001
                    proc.kill()
        except Exception:  # noqa: BLE001
            pass

    def _arm_idle_locked(self) -> None:
        if self._idle_timer is not None:
            try:
                self._idle_timer.cancel()
            except Exception:  # noqa: BLE001
                pass
        if self._idle_stop_s <= 0:
            return
        timer = threading.Timer(self._idle_stop_s, self._idle_check)
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _idle_check(self) -> None:
        with self._lock:
            if self._proc is not None and (self._now() - self._last_used) >= self._idle_stop_s:
                self._stop_locked()

    def _request(self, payload: dict, *, timeout: float = 1.5) -> dict:
        with self._lock:
            if not self._alive_locked() and not self._start_locked():
                return {"ok": False, "error": "unavailable"}
            self._last_used = self._now()
            self._arm_idle_locked()
            proc = self._proc
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            proc.stdin.write(raw)
            proc.stdin.flush()
        except Exception:  # noqa: BLE001
            with self._lock:
                self._stop_locked()
            return {"ok": False, "error": "write_failed"}
        with self._lock:
            data = self._read_line_locked(timeout)
        if data is None:
            with self._lock:
                self._stop_locked()
            return {"ok": False, "error": "timeout"}
        return data

    # ── 공개 ──
    def speak(self, text, *, rate: int = 1, volume: int = 100) -> bool:
        body = sanitize_text(text)
        if not body:
            return False
        res = self._request({"op": "say", "text": body, "rate": int(rate), "volume": int(volume)})
        return bool(res.get("ok"))

    def stop(self) -> None:
        """지금 말하는 소리를 즉시 끊는다(barge-in). 워커가 없으면 아무것도 하지 않는다."""
        with self._lock:
            if not self._alive_locked():
                return
        try:
            self._request({"op": "stop"}, timeout=1.0)
        except Exception:  # noqa: BLE001
            pass

    def ping(self) -> dict:
        return self._request({"op": "ping"}, timeout=1.5 if self._alive_locked() else 4.0)

    def close(self) -> None:
        with self._lock:
            self._stop_locked()

    def status(self) -> dict:
        with self._lock:
            started = self._alive_locked()
            return {"available": bool(IS_WINDOWS and not self._unavailable), "started": started,
                    "voice": self._voice, "idle_stop_s": self._idle_stop_s}


# ── 설정별 워커 ────────────────────────────────────────────────────────────────
_workers: dict[str, TtsWorker] = {}
_workers_lock = threading.Lock()
_factory = None


def _key(settings) -> str:
    return str(getattr(settings, "data_dir", "") or "")


def set_factory_for_tests(fn=None) -> None:
    global _factory
    with _workers_lock:
        for w in _workers.values():
            try:
                w.close()
            except Exception:  # noqa: BLE001
                pass
        _workers.clear()
    _factory = fn


def worker_for(settings) -> TtsWorker:
    key = _key(settings)
    with _workers_lock:
        w = _workers.get(key)
        if w is None:
            w = _factory() if callable(_factory) else TtsWorker()
            _workers[key] = w
        return w


def tts_enabled(settings) -> bool:
    try:
        from ..db import repo
        from ..db.connection import connect
        conn = connect(settings.db_path)
        try:
            return bool(repo.get_setting(conn, "voice.tts_ack_enabled", False))
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return False


def speak(settings, text, *, rate: int = 1) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        return worker_for(settings).speak(text, rate=rate)
    except Exception:  # noqa: BLE001
        return False


def stop(settings) -> None:
    try:
        with _workers_lock:
            w = _workers.get(_key(settings))
        if w is not None:
            w.stop()
    except Exception:  # noqa: BLE001
        pass


def status(settings, *, enabled: bool | None = None) -> dict:
    """워커 상태. enabled 를 넘기면 설정을 다시 읽지 않는다(호출부가 이미 읽은 값을 재사용)."""
    try:
        with _workers_lock:
            w = _workers.get(_key(settings))
        base = w.status() if w is not None else {"available": bool(IS_WINDOWS), "started": False, "voice": ""}
    except Exception:  # noqa: BLE001
        base = {"available": bool(IS_WINDOWS), "started": False, "voice": ""}
    base["enabled"] = bool(tts_enabled(settings)) if enabled is None else bool(enabled)
    return base


def reset_for_tests() -> None:
    set_factory_for_tests(None)


__all__ = ["TtsWorker", "IS_WINDOWS", "MAX_TEXT_CHARS", "sanitize_text", "tts_enabled", "speak", "stop",
           "status", "worker_for", "set_factory_for_tests", "reset_for_tests"]
