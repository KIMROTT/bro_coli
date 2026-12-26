"""상주 UI Automation 호스트 — PowerShell(UIAutomationClient) 프로세스 하나를 앱 수명 동안 유지한다(v0.9.0 Phase 2a).

- 기존 core/win_uia.py 는 호출할 때마다 PowerShell 을 새로 띄워 1회 0.6초가 걸렸다(실측).
  이 모듈은 한 번만 Add-Type 하고 표준 입출력(JSON Lines)으로 요청을 주고받아 조회를 빠르게 한다.
- 돌려주는 요소는 "동작 가능한 컨트롤" 중심이며, GetSupportedPatterns() 로 실제 동작 패턴
  (invoke / value / toggle / select / expand)을 알려 준다. 비밀번호 칸(IsPassword)의 값은 절대 싣지 않는다.
- 동작(invoke_element)은 스냅샷 토큰이 같은 동안에만 캐시된 요소를 사용한다(앞 창이 바뀌면 토큰이 바뀜).
- 표준 입출력 파이프만 사용한다(네트워크·포트 없음). 유휴 10분이면 스스로 종료한다.

이 모듈은 Windows 전용이며 다른 OS 에서는 항상 {"ok": False} 를 돌려준다(테스트는 fake 로 대체).
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
MAX_ELEMENTS = 320
MAX_TEXTS = 80
IDLE_STOP_S = 600.0
SNAPSHOT_TTL_S = 20.0

# 동작 가능한 컨트롤(클릭·입력 대상). Text 는 읽기·글자 찾기용(text_only=True)으로 따로 모은다.
ACTIONABLE_TYPES = (
    "button", "hyperlink", "edit", "combobox", "checkbox", "radiobutton", "listitem", "menuitem",
    "tabitem", "treeitem", "slider", "spinner", "dataitem", "splitbutton", "calendar",
)

_PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
try {
  [Console]::InputEncoding  = [System.Text.Encoding]::UTF8
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class BroccoliUiaWin32 {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}
"@

try { $null = [Console]::In.ReadLine() } catch {}
function Reply($obj) {
  try { Write-Output ($obj | ConvertTo-Json -Compress -Depth 6) } catch { Write-Output '{"ok":false,"error":"json"}' }
  try { [Console]::Out.Flush() } catch {}
}
function PatternNames($el) {
  $names = @()
  try {
    foreach ($p in $el.GetSupportedPatterns()) {
      $n = [string]$p.ProgrammaticName
      if ($n -like '*Invoke*') { $names += 'invoke' }
      elseif ($n -like '*Value*') { $names += 'value' }
      elseif ($n -like '*Toggle*') { $names += 'toggle' }
      elseif ($n -like '*SelectionItem*') { $names += 'select' }
      elseif ($n -like '*ExpandCollapse*') { $names += 'expand' }
      elseif ($n -like '*ScrollItem*') { $names += 'scroll' }
    }
  } catch {}
  return $names
}
$script:snap = @()
$script:token = ''
$script:snapAt = 0.0
$script:snapHwnd = 0

while ($true) {
  $line = $null
  try { $line = [Console]::In.ReadLine() } catch { break }
  if ($null -eq $line) { break }
  if ([string]::IsNullOrWhiteSpace($line)) { continue }
  $req = $null
  try { $req = $line | ConvertFrom-Json } catch { Reply @{ ok = $false; error = 'bad_json' }; continue }
  $op = [string]$req.op
  if ($op -eq 'quit') { Reply @{ ok = $true }; break }
  if ($op -eq 'ping') { Reply @{ ok = $true; pong = $true }; continue }

  if ($op -eq 'snapshot') {
    try {
      # 앞 창을 기준으로 읽는다(포커스가 없는 TopMost 창이나 전체화면 앱에서도 정확).
      $root = $null
      try {
        if ($req.hwnd -and [int]$req.hwnd -ne 0) {
          $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr][int]$req.hwnd)
        }
      } catch {}
      if ($null -eq $root) {
        try {
          $fgH = [BroccoliUiaWin32]::GetForegroundWindow()
          if ($fgH -ne [IntPtr]::Zero) { $root = [System.Windows.Automation.AutomationElement]::FromHandle($fgH) }
        } catch {}
      }
      if ($null -eq $root) {
        $focused = [System.Windows.Automation.AutomationElement]::FocusedElement
        if ($null -ne $focused) {
          $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
          $cur = $focused
          while ($null -ne $cur) {
            $p = $walker.GetParent($cur)
            if ($null -eq $p) { break }
            $cur = $p
            if ($null -ne $cur -and $cur.Current.NativeWindowHandle -ne 0) { break }
          }
          $root = $cur
        }
      }
      if ($null -eq $root) { $root = [System.Windows.Automation.AutomationElement]::RootElement }
      $wantTypes = @('Button','Hyperlink','Edit','ComboBox','CheckBox','RadioButton','ListItem','MenuItem',
                     'TabItem','TreeItem','Slider','Spinner','DataItem','SplitButton','Text','Pane')
      $conds = @()
      foreach ($t in $wantTypes) { $conds += (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::$t)) }
      $cond = New-Object System.Windows.Automation.OrCondition($conds)
      $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
      $list = New-Object System.Collections.ArrayList
      $texts = New-Object System.Collections.ArrayList
      $els = @()
      $panes = 0
      $winRect = $root.Current.BoundingRectangle
      $winArea = 0.0
      try { $winArea = [double]$winRect.Width * [double]$winRect.Height } catch {}
      foreach ($el in $all) {
        if ($els.Count -ge 120) { break }
        try {
          $name = [string]$el.Current.Name
          $ct = [string]$el.Current.ControlType.ProgrammaticName
          $short = $ct -replace '^ControlType\.', ''
          if ([string]::IsNullOrWhiteSpace($name) -and $short -ne 'Edit') { continue }
          $rect = $el.Current.BoundingRectangle
          if ($rect.IsEmpty -or $rect.Width -lt 2 -or $rect.Height -lt 2) { continue }
          if ($el.Current.IsOffscreen) { continue }
          $low = $short.ToLower()
          $isText = ($low -eq 'text')
          if ($isText -and $texts.Count -ge 40) { continue }
          $isPane = ($low -eq 'pane')
          if ($isPane) {
            # 구형 Win32/WinForms 컨트롤은 UIA 에서 Pane 으로 보인다(패턴 없음, 이름=버튼 글자).
            # 이름이 있고 창의 30% 이하인 작은 것만 남긴다(큰 패널·컨테이너 제외).
            if ([string]::IsNullOrWhiteSpace($name)) { continue }
            if ($panes -ge 40) { continue }
            $area = [double]$rect.Width * [double]$rect.Height
            if ($winArea -gt 0 -and $area -gt ($winArea * 0.3)) { continue }
            $panes++
          }
          $isPass = $false
          $val = ''
          if ($low -eq 'edit' -or $low -eq 'combobox') {
            try { $isPass = [bool]$el.Current.IsPassword } catch {}
            if (-not $isPass) {
              try {
                $vp = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
                if ($null -ne $vp) { $val = [string]$vp.Current.Value }
              } catch {}
            }
          }
          $pats = @()
          if (-not $isText -and -not $isPane) { $pats = PatternNames $el }
          $item = @{
            name = $name.Substring(0, [Math]::Min(200, $name.Length))
            control_type = $ct
            x = [int]$rect.X; y = [int]$rect.Y; w = [int]$rect.Width; h = [int]$rect.Height
            enabled = $true; focused = $false
            password = $isPass
            patterns = @($pats)
            value = ''
            automation_id = ''; cls = ''
            text_only = $isText
            index = $els.Count
          }
          if (-not $isPass -and $val) { $item.value = $val.Substring(0, [Math]::Min(300, $val.Length)) }
          $els += $item
          [void]$list.Add($el)
          if ($isText) { [void]$texts.Add($item) }
          if ($list.Count -ge 120) { break }
        } catch {}
      }
      $script:snap = $list
      $script:token = [guid]::NewGuid().ToString('N')
      $script:snapAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
      $script:snapHwnd = 0
      try { $script:snapHwnd = [int]$root.Current.NativeWindowHandle } catch {}
      Reply @{ ok = $true; token = $script:token; elements = @($els); count = $els.Count }
    } catch {
      Reply @{ ok = $false; error = 'snapshot_failed' }
    }
    continue
  }

  if ($op -eq 'invoke') {
    try {
      $tok = [string]$req.token
      $idx = [int]$req.index
      $action = [string]$req.action
      if ($tok -eq '' -or $tok -ne $script:token) { Reply @{ ok = $false; stale = $true }; continue }
      if ($idx -lt 0 -or $idx -ge $script:snap.Count) { Reply @{ ok = $false; stale = $true }; continue }
      $el = $script:snap[$idx]
      $item = $el.Current
      $lowType = ([string]$item.ControlType.ProgrammaticName).ToLower()
      $isPass = $false
      try { $isPass = [bool]$item.IsPassword } catch {}
      if (-not $item.IsEnabled) { Reply @{ ok = $false; error = 'disabled' }; continue }
      if ($action -eq 'invoke') {
        $p = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        if ($null -eq $p) { Reply @{ ok = $false; error = 'no_pattern' }; continue }
        $p.Invoke(); Reply @{ ok = $true; did = 'invoke' }; continue
      }
      if ($action -eq 'set_value') {
        if ($isPass) { Reply @{ ok = $false; error = 'password_field' }; continue }
        $p = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
        if ($null -eq $p) { Reply @{ ok = $false; error = 'no_pattern' }; continue }
        if ($p.Current.IsReadOnly) { Reply @{ ok = $false; error = 'readonly' }; continue }
        $p.SetValue([string]$req.value); Reply @{ ok = $true; did = 'set_value' }; continue
      }
      if ($action -eq 'toggle') {
        $p = $el.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
        if ($null -eq $p) { Reply @{ ok = $false; error = 'no_pattern' }; continue }
        $p.Toggle(); Reply @{ ok = $true; did = 'toggle' }; continue
      }
      if ($action -eq 'select') {
        $p = $el.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        if ($null -eq $p) { Reply @{ ok = $false; error = 'no_pattern' }; continue }
        $p.Select(); Reply @{ ok = $true; did = 'select' }; continue
      }
      if ($action -eq 'expand') {
        $p = $el.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
        if ($null -eq $p) { Reply @{ ok = $false; error = 'no_pattern' }; continue }
        $p.Expand(); Reply @{ ok = $true; did = 'expand' }; continue
      }
      Reply @{ ok = $false; error = 'unknown_action' }
    } catch {
      Reply @{ ok = $false; error = 'action_failed' }
    }
    continue
  }

  Reply @{ ok = $false; error = 'unknown_op' }
}
"""


def _decode_line(raw) -> dict:
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
    text = text.strip()
    if not text:
        return {"ok": False, "error": "empty"}
    try:
        data = json.loads(text)
    except ValueError:
        # PowerShell 이 앞에 경고를 섞어 보낸 경우 마지막 JSON 줄을 시도한다
        idx = text.rfind("{")
        if idx < 0:
            return {"ok": False, "error": "bad_json"}
        try:
            data = json.loads(text[idx:])
        except ValueError:
            return {"ok": False, "error": "bad_json"}
    return data if isinstance(data, dict) else {"ok": False, "error": "bad_json"}


class UiaHost:
    """상주 UIA PowerShell 프로세스를 감싼다. 실패하면 조용히 꺼지고 호출부는 기존 방식으로 폴백한다."""

    def __init__(self, *, popen=None, idle_stop_s: float = IDLE_STOP_S, now_fn=None,
                 snapshot_cache_s: float = 1.5):
        self._lock = threading.RLock()
        self._proc = None
        self._q: "queue.Queue" = queue.Queue()
        self._popen = popen or self._default_popen
        self._idle_stop_s = float(idle_stop_s or IDLE_STOP_S)
        self._now = now_fn or time.time
        self._last_used = 0.0
        self._idle_timer: threading.Timer | None = None
        self._reader: threading.Thread | None = None
        self._started_at = 0.0
        self.starts = 0
        self._cache_s = float(snapshot_cache_s or 0.0)
        self._cache: dict | None = None
        self._cache_at = 0.0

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
        if not IS_WINDOWS and self._popen is UiaHost._default_popen:
            return False
        try:
            proc = self._popen(self._args())
        except Exception:  # noqa: BLE001
            self._proc = None
            return False
        if proc is None:
            return False
        self._proc = proc
        self.starts += 1
        self._started_at = self._now()
        q = self._q = queue.Queue()

        def reader() -> None:
            try:
                stdin = getattr(proc, "stdin", None)
                if stdin is not None:
                    try:
                        stdin.write(b'{"op":"ping"}\n')
                        stdin.flush()
                    except Exception:  # noqa: BLE001
                        pass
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

        self._reader = threading.Thread(target=reader, daemon=True, name="broccoli-uia-host-reader")
        self._reader.start()
        return True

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

    def _stop_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._invalidate_cache()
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

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def request(self, payload: dict, *, timeout: float = 2.0) -> dict:
        """요청 하나를 보내고 응답 한 줄을 기다린다. 실패하면 {"ok": False} (예외 없음)."""
        with self._lock:
            if not self._alive_locked() and not self._start_locked():
                return {"ok": False, "error": "unavailable"}
            self._last_used = self._now()
            self._arm_idle_locked()
            proc = self._proc
            q = self._q
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            proc.stdin.write(raw)
            proc.stdin.flush()
        except Exception:  # noqa: BLE001
            with self._lock:
                self._stop_locked()
            return {"ok": False, "error": "write_failed"}
        deadline = time.monotonic() + max(0.05, float(timeout))
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                # 응답이 없는 요청 하나 때문에 계속 밀리지 않게 프로세스를 새로 띄운다
                with self._lock:
                    self._stop_locked()
                return {"ok": False, "error": "timeout"}
            try:
                line = q.get(timeout=min(left, 0.25))
            except queue.Empty:
                continue
            if line is None:
                with self._lock:
                    if self._proc is proc:
                        self._stop_locked()
                return {"ok": False, "error": "eof"}
            data = _decode_line(line)
            if payload.get("op") == "snapshot" and payload.get("_ping") and data.get("pong"):
                continue  # 시작 ping 응답은 건너뛴다
            return data

    def _invalidate_cache(self) -> None:
        self._cache = None
        self._cache_at = 0.0

    # ── 편의 함수 ──
    def snapshot(self, timeout: float = 2.0, *, fresh: bool = False, hwnd: int | None = None) -> dict:
        """요소 목록. 같은 화면을 1.5초 안에 다시 물으면 캐시를 쓴다(동작을 보내거나 fresh=True 면 새로 읽는다).

        hwnd: 특정 최상위 창을 직접 지정해 읽는다(기본은 앞 창). 지정하면 캐시를 건너뛰고 새로 읽는다.
        """
        if self._cache_s > 0 and not fresh and not hwnd:
            with self._lock:
                if self._cache is not None and (time.monotonic() - self._cache_at) <= self._cache_s:
                    return {"ok": True, "elements": [dict(e) for e in self._cache["elements"]],
                            "token": self._cache["token"], "snapshot_hwnd": self._cache["snapshot_hwnd"],
                            "cached": True}
        payload = {"op": "snapshot"}
        if hwnd:
            try:
                payload["hwnd"] = int(hwnd)
            except (TypeError, ValueError):
                pass
        data = self.request(payload, timeout=timeout)
        if not data.get("ok"):
            return {"ok": False, "elements": [], "token": "", "error": str(data.get("error") or "failed")}
        els = data.get("elements")
        if isinstance(els, dict):
            els = [els]
        out = []
        for i, el in enumerate(els if isinstance(els, list) else []):
            if not isinstance(el, dict) or not str(el.get("name") or "").strip() and not bool(el.get("password")):
                continue
            item = dict(el)
            item["_via"] = "uia_host"
            item["_token"] = str(data.get("token") or "")
            item["_index"] = int(item.get("index") if item.get("index") is not None else i)
            item["name"] = str(item.get("name") or "")[:200]
            item["control_type"] = str(item.get("control_type") or "")
            for k in ("x", "y", "w", "h"):
                try:
                    item[k] = int(item.get(k) or 0)
                except (TypeError, ValueError):
                    item[k] = 0
            if item.get("password"):
                item["value"] = ""
            else:
                item["value"] = str(item.get("value") or "")[:300]
            pats = item.get("patterns")
            item["patterns"] = [str(p) for p in (pats if isinstance(pats, list) else ([pats] if pats else []))]
            item["text_only"] = bool(item.get("text_only"))
            out.append(item)
        result = {"ok": True, "elements": out[:MAX_ELEMENTS], "token": str(data.get("token") or ""),
                  "snapshot_hwnd": int(data.get("snapshot_hwnd") or 0), "cached": False}
        if self._cache_s > 0:
            with self._lock:
                self._cache = {"elements": [dict(e) for e in result["elements"]], "token": result["token"],
                               "snapshot_hwnd": result["snapshot_hwnd"]}
                self._cache_at = time.monotonic()
        return result

    def invoke(self, token: str, index: int, action: str = "invoke", value: str = "", *, timeout: float = 2.0) -> dict:
        with self._lock:
            self._invalidate_cache()
        return self.request({"op": "invoke", "token": str(token or ""), "index": int(index),
                             "action": str(action or "invoke"), "value": str(value or "")}, timeout=timeout)


_shared: UiaHost | None = None
_shared_lock = threading.Lock()


def shared() -> UiaHost:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = UiaHost()
        return _shared


def reset_for_tests(host_obj: UiaHost | None = None) -> None:
    """테스트에서 가짜 호스트를 끼우거나 기본 호스트를 되돌린다."""
    global _shared
    with _shared_lock:
        old = _shared
        _shared = host_obj
    if old is not None and old is not host_obj:
        try:
            old.stop()
        except Exception:  # noqa: BLE001
            pass


def host_elements(timeout: float = 2.0) -> list[dict]:
    """상주 호스트에서 요소 목록을 받는다. 실패하면 빈 목록."""
    if not IS_WINDOWS:
        return []
    try:
        snap = shared().snapshot(timeout=timeout)
    except Exception:  # noqa: BLE001
        return []
    return list(snap.get("elements") or []) if snap.get("ok") else []


def invoke_element(token: str, index: int, action: str = "invoke", value: str = "", *,
                   timeout: float = 2.0) -> dict:
    if not IS_WINDOWS:
        return {"ok": False, "error": "unsupported"}
    try:
        return shared().invoke(token, index, action, value, timeout=timeout)
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "failed"}


__all__ = ["UiaHost", "IS_WINDOWS", "ACTIONABLE_TYPES", "SNAPSHOT_TTL_S", "MAX_ELEMENTS",
           "shared", "reset_for_tests", "host_elements", "invoke_element"]
