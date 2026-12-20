"""스캔 문서·이미지 글자 추출(OCR) — v0.5.0 확장 1차 (파트 B).

- 백엔드 우선순위: ① Windows 내장 OCR(WinRT, PowerShell 스크립트 — 번들 0) ② 선택 설치된 `rapidocr`(있으면)
  ③ 없으면 제공하지 않음(조용히 기존 동작 유지). 새 pip 의존성은 추가하지 않는다.
- 실패·타임아웃·백엔드 없음은 예외를 올리지 않고 빈 문자열을 돌려준다.
- 결과는 첨부 `text_content`·KB 문단으로 저장된다(첨부 원문 텍스트와 같은 등급 — 별도 마스킹 없음).
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .docs_text import normalize_text

DEFAULT_MAX_PAGES = 20
MAX_PAGES_LIMIT = 100
IMAGE_TIMEOUT_S = 20.0
PDF_TIMEOUT_S = 120.0

_UNSET = object()
_backend_cache: object = _UNSET

_WINRT_PROBE_PS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
  $null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
  $count = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages).Count
  @{ ok = ($count -gt 0) } | ConvertTo-Json -Compress
} catch {
  @{ ok = $false } | ConvertTo-Json -Compress
}
"""

_WINRT_IMAGE_PS = r"""
param([Parameter(Mandatory=$true)][string]$Path)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
  $null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
  $null = [Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
  $null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
  $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($op, $type) {
    $task = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    $task.Wait(-1) | Out-Null
    $task.Result
  }
  $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
  $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bitmap = Await ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
  $ko = $langs | Where-Object { $_.LanguageTag -like 'ko*' } | Select-Object -First 1
  $engine = $null
  if ($ko) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($ko) }
  if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
  $text = ''
  if ($engine) {
    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @()
    foreach ($line in $result.Lines) { $lines += (($line.Words | ForEach-Object { $_.Text }) -join ' ') }
    $text = $lines -join "`n"
  }
  $stream.Dispose()
  @{ text = $text } | ConvertTo-Json -Compress
} catch {
  @{ text = '' } | ConvertTo-Json -Compress
}
"""

_WINRT_PDF_PS = r"""
param([Parameter(Mandatory=$true)][string]$Path, [int]$MaxPages = 20)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
  $null = [Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
  $null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
  $null = [Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
  $null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
  $null = [Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
  $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  $asTaskAction = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
  function Await($op, $type) {
    $task = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
    $task.Wait(-1) | Out-Null
    $task.Result
  }
  function AwaitAction($op) {
    $task = $asTaskAction.Invoke($null, @($op))
    $task.Wait(-1) | Out-Null
  }
  $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
  $ko = $langs | Where-Object { $_.LanguageTag -like 'ko*' } | Select-Object -First 1
  $engine = $null
  if ($ko) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($ko) }
  if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
  $texts = @()
  if ($engine) {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
    $pdf = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
    $count = [Math]::Min([int]$pdf.PageCount, [Math]::Max(1, $MaxPages))
    for ($i = 0; $i -lt $count; $i++) {
      $page = $pdf.GetPage($i)
      $mem = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
      try {
        AwaitAction ($page.RenderToStreamAsync($mem))
        $mem.Seek(0)
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($mem)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Await ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $lines = @()
        foreach ($line in $result.Lines) { $lines += (($line.Words | ForEach-Object { $_.Text }) -join ' ') }
        $pageText = ($lines -join "`n").Trim()
        if ($pageText) { $texts += $pageText }
      } finally {
        $mem.Dispose()
      }
    }
  }
  @{ text = ($texts -join "`n`n") } | ConvertTo-Json -Compress
} catch {
  @{ text = '' } | ConvertTo-Json -Compress
}
"""


# ── 백엔드 판정 ─────────────────────────────────────────────
def reset_cache() -> None:
    """백엔드 판정 캐시를 비운다(테스트·진단용)."""
    global _backend_cache
    _backend_cache = _UNSET


def _powershell_exe() -> str | None:
    for name in ("powershell.exe", "powershell", "pwsh", "pwsh.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _winrt_ocr_ready(timeout: float = 10.0) -> bool:
    """WinRT OCR 형식이 로드되고 인식 언어가 하나 이상 있는지 PowerShell 로 확인."""
    exe = _powershell_exe()
    if exe is None:
        return False
    try:
        with tempfile.TemporaryDirectory(prefix="brococr-") as td:
            ps1 = Path(td) / "probe.ps1"
            ps1.write_text(_WINRT_PROBE_PS, encoding="utf-8-sig")
            proc = subprocess.run(
                [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            data = _parse_json_line(proc.stdout)
            return bool(data.get("ok"))
    except Exception:  # noqa: BLE001
        return False


def _windows_available() -> bool:
    if sys.platform != "win32":
        return False
    if _powershell_exe() is None:
        return False
    return _winrt_ocr_ready()


def _rapidocr_available() -> bool:
    try:
        return importlib.util.find_spec("rapidocr") is not None
    except (ImportError, ValueError):
        return False


def _detect_backend() -> str | None:
    """① Windows 내장 OCR ② rapidocr ③ 없음."""
    if _windows_available():
        return "windows"
    if _rapidocr_available():
        return "rapidocr"
    return None


def available() -> str | None:
    """사용 가능한 OCR 백엔드 이름('windows' | 'rapidocr' | None) — 한 번 판정하면 캐시한다."""
    global _backend_cache
    if _backend_cache is _UNSET:
        try:
            _backend_cache = _detect_backend()
        except Exception:  # noqa: BLE001
            _backend_cache = None
    return _backend_cache  # type: ignore[return-value]


# ── 설정 ───────────────────────────────────────────────────
def _as_bool(value, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(value)


def config_from(conn) -> dict:
    """`ocr.enabled`(기본 true) · `ocr.max_pages`(기본 20, 1~100) — DB 가 없으면 기본값."""
    enabled, max_pages = True, DEFAULT_MAX_PAGES
    if conn is not None:
        try:
            from ..db import repo
            enabled = _as_bool(repo.get_setting(conn, "ocr.enabled", True), True)
            raw = repo.get_setting(conn, "ocr.max_pages", DEFAULT_MAX_PAGES)
            if not isinstance(raw, bool):
                try:
                    max_pages = int(raw)
                except (TypeError, ValueError):
                    max_pages = DEFAULT_MAX_PAGES
        except Exception:  # noqa: BLE001 — 설정을 못 읽으면 기본값으로 계속
            enabled, max_pages = True, DEFAULT_MAX_PAGES
    return {"enabled": enabled, "max_pages": max(1, min(int(max_pages), MAX_PAGES_LIMIT))}


# ── PowerShell 실행 ─────────────────────────────────────────
def _parse_json_line(raw: bytes | str | None) -> dict:
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
    for line in reversed([ln.strip() for ln in text.splitlines() if ln.strip()]):
        try:
            data = json.loads(line)
            return data if isinstance(data, dict) else {}
        except ValueError:
            continue
    return {}


def _run_winrt(script: str, args: list[str], *, timeout: float) -> str:
    """WinRT PowerShell 스크립트 실행 → 결과 텍스트(실패·타임아웃은 "")."""
    if sys.platform != "win32":
        return ""
    exe = _powershell_exe()
    if exe is None:
        return ""
    try:
        with tempfile.TemporaryDirectory(prefix="brococr-") as td:
            ps1 = Path(td) / "ocr.ps1"
            ps1.write_text(script, encoding="utf-8-sig")   # Windows PowerShell 5.1 한글 주석·경로 대비 BOM
            proc = subprocess.run(
                [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps1), *args],
                capture_output=True, timeout=float(timeout),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            data = _parse_json_line(proc.stdout)
            return normalize_text(str(data.get("text") or ""))
    except Exception:  # noqa: BLE001 — 타임아웃·실행 실패 포함
        return ""


# ── rapidocr(선택 설치) ─────────────────────────────────────
def _rapidocr_engine():
    from rapidocr import RapidOCR  # type: ignore[import-not-found]
    return RapidOCR()


def _rapidocr_join(result) -> str:
    """RapidOCR 결과(튜플/리스트)에서 인식 문장만 뽑는다."""
    lines: list[str] = []
    try:
        items = result[0] if isinstance(result, (tuple, list)) and result and isinstance(result[0], (list, tuple)) else result
        for item in items or []:
            if isinstance(item, (list, tuple)):
                if len(item) >= 3 and isinstance(item[1], str) and item[2] is not None:
                    lines.append(item[1])
                elif len(item) >= 2 and isinstance(item[1], str) and isinstance(item[0], (list, tuple)) is False:
                    lines.append(item[1])
    except Exception:  # noqa: BLE001
        return ""
    return normalize_text("\n".join(x.strip() for x in lines if str(x).strip()))


def _rapidocr_image(path: Path) -> str:
    try:
        out = _rapidocr_engine()(str(path))
    except Exception:  # noqa: BLE001
        return ""
    return _rapidocr_join(out)


def _rapidocr_pdf(path: Path, max_pages: int, timeout: float) -> str:
    try:
        import pypdfium2 as pdfium  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001 — PDF 렌더러가 없으면 OCR 미제공
        return ""
    started = time.monotonic()
    texts: list[str] = []
    try:
        engine = _rapidocr_engine()
        doc = pdfium.PdfDocument(str(path))
        try:
            total = min(len(doc), max(1, int(max_pages)))
            for index in range(total):
                if time.monotonic() - started > float(timeout):
                    break
                page = doc[index]
                try:
                    bitmap = page.render(scale=2.0)
                    pil_image = bitmap.to_pil()
                    tmp = Path(tempfile.mkdtemp(prefix="brococr-")) / f"page{index}.png"
                    try:
                        pil_image.save(tmp)
                        text = _rapidocr_join(engine(str(tmp)))
                    finally:
                        try:
                            tmp.unlink()
                            tmp.parent.rmdir()
                        except OSError:
                            pass
                    if text:
                        texts.append(text)
                finally:
                    try:
                        page.close()
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            try:
                doc.close()
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        return ""
    return normalize_text("\n\n".join(texts))


# ── 공개 API ────────────────────────────────────────────────
def _safe_suffix(suffix: str) -> str:
    text = str(suffix or ".png").strip().lower()
    if not text.startswith("."):
        text = "." + text
    allowed = "." + "".join(ch for ch in text[1:] if ch.isalnum())
    return allowed if len(allowed) > 1 else ".png"


def image_to_text(raw: bytes, suffix: str = ".png", *, timeout: float = IMAGE_TIMEOUT_S) -> str:
    """이미지 바이트 → 글자(실패·미가용 → ""). 임시 파일에 원본을 쓰고 지운다."""
    if not raw:
        return ""
    backend = available()
    if backend is None:
        return ""
    tmpdir = tempfile.mkdtemp(prefix="brococr-")
    try:
        image_path = Path(tmpdir) / ("input" + _safe_suffix(suffix))
        image_path.write_bytes(raw)
        resolved = str(image_path.resolve())   # WinRT 는 백슬래시 절대 경로만 받는다
        if backend == "windows":
            return _run_winrt(_WINRT_IMAGE_PS, [resolved], timeout=timeout)
        return _rapidocr_image(image_path)
    except Exception:  # noqa: BLE001
        return ""
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def pdf_to_text(path: Path | str, *, max_pages: int = DEFAULT_MAX_PAGES, timeout: float = PDF_TIMEOUT_S) -> str:
    """글자층이 없는 PDF → 앞 max_pages 쪽을 렌더해 글자 추출(실패·미가용 → "")."""
    pdf_path = Path(path)
    if not pdf_path.is_file():
        return ""
    backend = available()
    if backend is None:
        return ""
    pages = max(1, min(int(max_pages or DEFAULT_MAX_PAGES), MAX_PAGES_LIMIT))
    try:
        if backend == "windows":
            return _run_winrt(_WINRT_PDF_PS, [str(pdf_path.resolve()), str(pages)], timeout=timeout)
        return _rapidocr_pdf(pdf_path, pages, timeout)
    except Exception:  # noqa: BLE001
        return ""


__all__ = [
    "DEFAULT_MAX_PAGES", "MAX_PAGES_LIMIT", "IMAGE_TIMEOUT_S", "PDF_TIMEOUT_S",
    "available", "reset_cache", "config_from", "image_to_text", "pdf_to_text",
]
