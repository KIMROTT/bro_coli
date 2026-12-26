"""Windows UI Automation 으로 화면의 글자 요소를 찾는다 (Drive 1순위 폴백).

PowerShell(UIAutomationClient)을 숨김 창으로 한 번 실행해 앞 창의 보이는 요소(이름·종류·화면 좌표)를
JSON 으로 받는다. 새 파이썬 패키지를 쓰지 않는다. 테스트에서는 find_elements 를 직접 바꿔 끼운다.
"""

from __future__ import annotations

import json
import subprocess
import sys

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
MAX_ELEMENTS = 400
QUERY_TIMEOUT_S = 5.0

_PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
try {
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  Add-Type -AssemblyName UIAutomationClient
  Add-Type -AssemblyName UIAutomationTypes
  $focused = [System.Windows.Automation.AutomationElement]::FocusedElement
  $root = [System.Windows.Automation.AutomationElement]::RootElement
  if ($null -ne $focused) {
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
    $cur = $focused
    while ($null -ne $cur) {
      $p = $walker.GetParent($cur)
      if ($null -eq $p) { break }
      if ($p.Current.ControlType.ProgrammaticName -eq 'ControlType.Pane' -and $p.Current.NativeWindowHandle -eq 0) {
        $cur = $p; continue
      }
      $cur = $p
      if ($null -ne $cur -and $cur.Current.NativeWindowHandle -ne 0) { break }
    }
    if ($null -ne $cur) { $root = $cur }
  }
  $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $list = New-Object System.Collections.ArrayList
  foreach ($el in $all) {
    if ($list.Count -ge 400) { break }
    try {
      $name = [string]$el.Current.Name
      if ([string]::IsNullOrWhiteSpace($name)) { continue }
      $rect = $el.Current.BoundingRectangle
      if ($rect.IsEmpty -or $rect.Width -lt 2 -or $rect.Height -lt 2) { continue }
      if ($el.Current.IsOffscreen) { continue }
      if ([string]$el.Current.ControlType.ProgrammaticName -eq 'ControlType.Window') { continue }
      [void]$list.Add([pscustomobject]@{
        name = $name
        control_type = [string]$el.Current.ControlType.ProgrammaticName
        x = [int]$rect.X; y = [int]$rect.Y; w = [int]$rect.Width; h = [int]$rect.Height
        enabled = [bool]$el.Current.IsEnabled
      })
    } catch {}
  }
  ConvertTo-Json -InputObject @($list) -Compress -Depth 3
} catch { Write-Output '[]' }
"""


def _host_elements(timeout: float) -> list[dict]:
    """v0.9.0: 상주 UIA 호스트 우선. 처음 뜰 때는 프로세스 시작이 필요해 시간을 넉넉히 준다."""
    try:
        from . import uia_host
    except Exception:  # noqa: BLE001
        return []
    try:
        host = uia_host.shared()
    except Exception:  # noqa: BLE001
        return []
    warm = bool(getattr(host, "starts", 0))
    wait = float(timeout) if warm else max(float(timeout), 3.0)
    try:
        snap = host.snapshot(timeout=wait)
    except Exception:  # noqa: BLE001
        return []
    if not snap.get("ok"):
        return []
    return [el for el in (snap.get("elements") or []) if isinstance(el, dict)]


def host_invoke(token: str, index: int, action: str = "invoke", value: str = "") -> dict:
    """상주 UIA 호스트의 스냅샷 요소에 동작(Invoke/SetValue/Toggle/Select)을 보낸다(호출부가 H-1 가드를 먼저 거친다)."""
    try:
        from . import uia_host
        return uia_host.invoke_element(token, index, action=action, value=value, timeout=2.0)
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "failed"}


def _legacy_elements(timeout: float) -> list[dict]:
    """v0.8.6 방식(호출마다 PowerShell 실행) — 상주 호스트가 실패했을 때만 쓴다."""
    if sys.platform != "win32":
        return []
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", _PS_SCRIPT],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, shell=False,
            creationflags=CREATE_NO_WINDOW)
        raw = (res.stdout or b"").decode("utf-8", "replace").strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        out: list[dict] = []
        for el in data if isinstance(data, list) else []:
            if not isinstance(el, dict) or not str(el.get("name") or "").strip():
                continue
            try:
                x, y, w, h = int(el.get("x") or 0), int(el.get("y") or 0), int(el.get("w") or 0), int(el.get("h") or 0)
            except (TypeError, ValueError):
                continue
            if w < 2 or h < 2:
                continue
            out.append({"name": str(el.get("name") or "")[:200],
                        "control_type": str(el.get("control_type") or ""),
                        "x": x, "y": y, "w": w, "h": h, "enabled": bool(el.get("enabled", True))})
        return out[:MAX_ELEMENTS]
    except Exception:  # noqa: BLE001 — UIA 조회 실패는 좌표 폴백으로 넘어가게 한다
        return []


def list_elements(timeout: float = QUERY_TIMEOUT_S) -> list[dict]:
    """지금 앞 창에서 보이는 UIA 요소 목록. 상주 호스트 → 실패 시 기존 일회성 스크립트 순서."""
    if sys.platform != "win32":
        return []
    els = _host_elements(timeout)
    if els:
        return els[:MAX_ELEMENTS]
    return _legacy_elements(timeout)


def find_elements(text: str, *, exact: bool = False, timeout: float = QUERY_TIMEOUT_S) -> list[dict]:
    """앞 창 요소 중 이름이 text 와 (부분)일치하는 것 — 호출부가 유사 매칭까지 거른다."""
    want = str(text or "").strip().casefold()
    if not want:
        return []
    out = []
    for el in list_elements(timeout=timeout):
        name = str(el.get("name") or "").strip().casefold()
        if not name:
            continue
        if (name == want) if exact else (want in name):
            out.append(el)
    return out


__all__ = ["MAX_ELEMENTS", "QUERY_TIMEOUT_S", "list_elements", "find_elements", "host_invoke"]
