"""내장 PC 사양 조회 도구 system_info — 읽기 전용·무승인.

"내 PC 사양이 뭐지" 같은 질문에 shell_exec 대신 이 도구로 OS·CPU·RAM·GPU·디스크를 돌려준다.
부작용이 없고, 실패한 항목은 unknown 으로 표시한다.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from .base import ToolContext, ToolSpec, register

TOOL_NAMES = ("system_info",)


def _ps_json(script: str, timeout: float = 8.0):
    """PowerShell CIM 조회(읽기 전용) — 실패하면 None."""
    if os.name != "nt":
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=flags,
        )
        if cp.returncode != 0 or not (cp.stdout or "").strip():
            return None
        return json.loads(cp.stdout)
    except Exception:  # noqa: BLE001
        return None


def _windows_info() -> dict:
    data: dict = {}
    cpu = _ps_json("Get-CimInstance Win32_Processor | Select-Object -First 1 Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json -Compress")
    if isinstance(cpu, list):
        cpu = cpu[0] if cpu else {}
    if isinstance(cpu, dict):
        data["cpu"] = {
            "model": str(cpu.get("Name") or "").strip(),
            "cores": cpu.get("NumberOfCores"),
            "logical_processors": cpu.get("NumberOfLogicalProcessors"),
        }
    cs = _ps_json("Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory,Manufacturer,Model | ConvertTo-Json -Compress")
    if isinstance(cs, dict):
        total = cs.get("TotalPhysicalMemory")
        if isinstance(total, (int, float)):
            data["ram_total_bytes"] = int(total)
        data["manufacturer"] = str(cs.get("Manufacturer") or "").strip()
        data["model"] = str(cs.get("Model") or "").strip()
    osinfo = _ps_json("Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber | ConvertTo-Json -Compress")
    if isinstance(osinfo, dict):
        data["os_name"] = str(osinfo.get("Caption") or "").strip()
        data["os_version"] = str(osinfo.get("Version") or "").strip()
        data["os_build"] = str(osinfo.get("BuildNumber") or "").strip()
    gpu = _ps_json("Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM | ConvertTo-Json -Compress")
    if gpu:
        gpus = gpu if isinstance(gpu, list) else [gpu]
        data["gpus"] = [
            {"name": str(g.get("Name") or "").strip(), "vram_bytes": int(g.get("AdapterRAM") or 0)}
            for g in gpus if isinstance(g, dict) and str(g.get("Name") or "").strip()
        ]
    disks = _ps_json("Get-CimInstance Win32_LogicalDisk -Filter \"DriveType=3\" | Select-Object DeviceID,VolumeName,Size,FreeSpace | ConvertTo-Json -Compress")
    if disks:
        items = disks if isinstance(disks, list) else [disks]
        data["disks"] = [
            {"drive": str(d.get("DeviceID") or ""),
             "label": str(d.get("VolumeName") or ""),
             "total_bytes": int(d.get("Size") or 0),
             "free_bytes": int(d.get("FreeSpace") or 0)}
            for d in items if isinstance(d, dict) and d.get("DeviceID")
        ]
    return data


def _system_info(args: dict, _ctx: ToolContext) -> dict:
    info: dict = {
        "hostname": "",
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "processor": platform.processor() or "",
        "python": platform.python_version(),
        "app_version": "",
        "disks_fallback": [],
    }
    try:
        info["hostname"] = socket.gethostname()
    except OSError:
        pass
    try:
        from .. import __version__ as app_version
        info["app_version"] = str(app_version)
    except Exception:  # noqa: BLE001
        pass
    try:
        info["cpu_count_logical"] = os.cpu_count() or 0
    except Exception:  # noqa: BLE001
        pass
    try:
        if hasattr(os, "sysconf"):
            pages = int(os.sysconf("SC_PHYS_PAGES"))
            page_size = int(os.sysconf("SC_PAGE_SIZE"))
            info["ram_total_bytes"] = pages * page_size
    except Exception:  # noqa: BLE001
        pass
    if os.name == "nt":
        info.update({k: v for k, v in _windows_info().items() if v not in (None, "", [], {})})
    # 디스크 폴백(Windows CIM 실패 시에도 최소한 드라이브 여유는 보여 준다)
    if not info.get("disks"):
        drives: list[dict] = []
        roots = ["C:\\"] if os.name == "nt" else ["/"]
        if os.name == "nt":
            try:
                import string
                roots = [f"{ch}:\\" for ch in string.ascii_uppercase if Path(f"{ch}:\\").exists()]
            except Exception:  # noqa: BLE001
                pass
        for root in roots:
            try:
                usage = shutil.disk_usage(root)
                drives.append({"drive": root, "label": "", "total_bytes": int(usage.total),
                               "free_bytes": int(usage.free)})
            except OSError:
                continue
        info["disks_fallback"] = drives
    # 사람이 읽기 좋은 요약 문장
    parts = [f"{info.get('os_name') or info.get('os')} {info.get('os_release') or ''}".strip()]
    cpu = info.get("cpu") if isinstance(info.get("cpu"), dict) else {}
    if cpu.get("model"):
        parts.append(f"CPU {cpu['model']} ({cpu.get('cores') or '?'}코어/{cpu.get('logical_processors') or info.get('cpu_count_logical') or '?'}스레드)")
    ram = info.get("ram_total_bytes")
    if isinstance(ram, (int, float)) and ram > 0:
        parts.append(f"RAM {ram / (1024 ** 3):.1f}GB")
    gpus = info.get("gpus")
    if isinstance(gpus, list) and gpus:
        parts.append("GPU " + ", ".join(str(g.get("name") or "") for g in gpus if isinstance(g, dict)))
    info["summary"] = " · ".join(p for p in parts if p)
    return info


def _register() -> None:
    register(ToolSpec(
        name="system_info",
        description="이 PC의 OS·CPU·RAM·GPU·디스크 사양을 읽는다(읽기 전용, 승인 불필요). "
                    "'내 PC 사양이 뭐지' 같은 질문은 shell_exec 대신 이 도구를 쓴다.",
        input_schema={"type": "object", "properties": {}, "required": []},
        side_effect="read", handler=_system_info, idempotent=True,
        summarize=lambda _a: "내 PC 사양 조회",
    ))


_register()

__all__ = ["TOOL_NAMES"]
