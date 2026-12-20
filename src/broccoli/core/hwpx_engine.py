"""한글(.hwpx) 문서 엔진 래퍼 (M5-3 → v0.2 kordoc A안) — 내장 kordoc 노드 워커를 감싼다.

- HWPX/HWP 읽기·검수·양식 채우기·문서 생성·HWP→HWPX 변환을 kordoc(고정 4.25.93, HWP/HWPX 번들)으로 처리한다.
- 엔진 예외는 한국어 `HwpxError(kind: policy|permanent|transient)` 로 정규화한다.
- 저장은 같은 폴더 `.tmp.hwpx` → 구조 검증 → `os.replace` 원자 처리(실패 시 원본·기존 파일 미변경).
- 읽기·검수는 `.hwp`(매직 D0CF11E0)면 임시 폴더에서 변환해 읽기만 한다(디스크에 남기지 않음).
- 값 원문은 결과에 넣지 않는다(길이만).
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Any, Iterator, Sequence

from . import kordoc_client
from .embedded_python import gosu_module_guard

WORKSPACE_ENV = "HWPX_AUTOMATION_WORKSPACE_ROOTS"  # 호환용 상수
MAX_FILE_BYTES = 30 * 1024 * 1024
MARKER_RE = re.compile(r"\{\{\s*([^{}\n]{1,40}?)\s*\}\}")
_SUMMARY_CELL_CHARS = 40
_SUMMARY_PARAGRAPH_CHARS = 300
_SUMMARY_ROWS = 30
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ue000-\uf8ff]")


class HwpxError(Exception):
    """한글 문서 처리 오류. kind: policy | permanent | transient"""

    def __init__(self, message: str, kind: str = "permanent"):
        super().__init__(message)
        self.message = str(message)
        self.kind = kind


# ── 파일 종류·공통 ──────────────────────────────────────────
def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_kind(path: Path | str) -> str:
    """'hwpx' | 'hwp' | 'other' — 매직 바이트·ZIP 구조로 판별한다."""
    p = Path(path)
    try:
        with open(p, "rb") as fh:
            head = fh.read(8)
    except OSError:
        return "other"
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "hwp"
    if head[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(p) as zf:
                names = set(zf.namelist())
                if "mimetype" in names:
                    try:
                        mime = zf.read("mimetype").decode("ascii", "ignore").strip().lower()
                    except Exception:  # noqa: BLE001
                        mime = ""
                    if "hwp" in mime:
                        return "hwpx"
                if any(n.startswith("Contents/") for n in names) and "version.xml" in names:
                    return "hwpx"
        except Exception:  # noqa: BLE001
            return "other"
    return "other"


def _require_file(path: Path | str, *, what: str = "문서") -> None:
    path = Path(path)
    if not path.exists():
        raise HwpxError(f"{what}를 찾을 수 없어요: {path.name or path}", "permanent")
    if not path.is_file():
        raise HwpxError(f"{what}가 파일이 아니에요: {path.name or path}", "permanent")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise HwpxError(f"{what}를 확인하지 못했어요: {exc}", "permanent") from None
    if size > MAX_FILE_BYTES:
        raise HwpxError(f"{what}가 너무 커요({size // (1024 * 1024)}MB — 최대 30MB).", "permanent")


def _clean_text(value: Any) -> str:
    s = str(value if value is not None else "")
    s = s.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
    s = _CONTROL_RE.sub("", s)
    return s.strip(chr(10))


@contextlib.contextmanager
def _workspace(*paths: Any) -> Iterator[None]:
    """옛 엔진 호환용 no-op 컨텍스트(경로 제한은 도구 계층 fs.resolve_path 가 담당)."""
    yield


def _engine_error(exc: Exception, prefix: str = "한글 문서를 처리하지 못했어요") -> HwpxError:
    if isinstance(exc, HwpxError):
        return exc
    msg = str(exc).strip().replace(chr(10), " ")
    low = msg.lower()
    kind = getattr(exc, "kind", None)
    if "outside the authorized" in low or "workspace" in low:
        kind = "policy"
    if kind not in ("policy", "permanent", "transient"):
        kind = "permanent"
    if kind == "policy":
        return HwpxError(f"{prefix}: 허용된 작업 폴더 밖의 경로예요.", "policy")
    if isinstance(exc, FileNotFoundError):
        return HwpxError(f"{prefix}: 파일을 찾을 수 없어요.", "permanent")
    if msg.startswith(prefix):
        return HwpxError(msg[:500], kind)
    return HwpxError(f"{prefix}: {msg[:300] or type(exc).__name__}", kind)


def _request(op: str, payload: dict | None = None, *, timeout: float = 30.0, prefix: str = "한글 문서를 처리하지 못했어요") -> dict:
    try:
        return kordoc_client.request(op, payload, timeout=timeout)
    except kordoc_client.KordocWorkerError as exc:
        raise _engine_error(exc, prefix) from None


def shutdown() -> None:
    """앱 종료 시 kordoc 워커 정리."""
    try:
        kordoc_client.shutdown()
    except Exception:  # noqa: BLE001
        pass


# ── 구조 추출 ───────────────────────────────────────────────
def _inspect(src: Path) -> dict:
    res = _request("inspect", {"path": str(src)}, timeout=45.0, prefix="한글 문서를 열지 못했어요")
    paragraphs = [_clean_text(t) for t in (res.get("paragraphs") or [])]
    tables: list[list[list[str]]] = []
    for grid in res.get("tables") or []:
        rows: list[list[str]] = []
        for row in grid or []:
            rows.append([_clean_text(c) for c in (row or [])])
        tables.append(rows)
    return {"paragraphs": paragraphs, "tables": tables, "clickhere": res.get("clickhere") or [],
            "warnings": res.get("warnings") or []}


def _extract_data(src: Path) -> dict:
    raw = _inspect(src)
    paragraphs: list[str] = raw["paragraphs"]
    tables: list[list[list[str]]] = raw["tables"]
    markers: list[dict] = []
    seen: set[str] = set()
    for i, text in enumerate(paragraphs):
        for m in MARKER_RE.finditer(text):
            key = m.group(1).strip()
            if key and key not in seen:
                seen.add(key)
                markers.append({"key": key, "where": f"paragraph:{i}"})
    for ti, rows in enumerate(tables):
        for ri, row in enumerate(rows):
            for ci, cell in enumerate(row):
                for m in MARKER_RE.finditer(cell):
                    key = m.group(1).strip()
                    if key and key not in seen:
                        seen.add(key)
                        markers.append({"key": key, "where": f"table:{ti} r{ri}c{ci}"})
    # 누름틀(CLICK_HERE) — 아직 채워지지 않은 필드만 마커로 노출한다(표준 템플릿 호환)
    for f in raw["clickhere"]:
        key = str(f.get("name") or "").strip()
        val = str(f.get("value") or "").strip()
        if key and not val and key not in seen:
            seen.add(key)
            markers.append({"key": key, "where": "clickhere"})
    chars = sum(len(t) for t in paragraphs) + sum(len(c) for rows in tables for row in rows for c in row)
    return {"paragraphs": paragraphs, "tables": tables, "markers": markers, "chars": chars,
            "warnings": raw["warnings"]}


def _rmtree_quiet(path: Path) -> None:
    import shutil

    try:
        shutil.rmtree(path, ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass


@contextlib.contextmanager
def _as_hwpx(path: Path) -> Iterator[tuple[Path, str | None]]:
    """hwpx 면 그대로, hwp 면 임시 폴더에서 변환한 hwpx 경로를 준다 → (경로, converted_from)."""
    kind = detect_kind(path)
    if kind == "hwpx":
        yield path, None
        return
    if kind == "hwp":
        tmp = Path(tempfile.mkdtemp(prefix="broccoli-hwp-"))
        try:
            target = tmp / "converted.hwpx"
            try:
                _request("convert_hwp", {"path": str(path), "output_path": str(target)}, timeout=120.0,
                         prefix="구형 한글 문서(.hwp)를 변환하지 못했어요")
            except HwpxError:
                raise
            if not target.exists():
                raise HwpxError("구형 한글 문서(.hwp)를 변환하지 못했어요.", "permanent")
            yield target, "hwp"
        finally:
            _rmtree_quiet(tmp)
        return
    raise HwpxError("한글 문서(.hwpx)가 아니에요 — 확장자와 파일 내용을 확인해 주세요.", "permanent")


def extract(path: Path | str) -> dict:
    """문서 구조를 통째로 추출(문단·표 전체 텍스트·마커) — 내부용."""
    path = Path(path)
    _require_file(path)
    with _as_hwpx(path) as (src, converted):
        data = _extract_data(src)
    data["kind"] = "hwpx"
    data["converted_from"] = converted
    return data


def _empty_cells(tables: Sequence[Sequence[Sequence[str]]]) -> list[dict]:
    out: list[dict] = []
    for ti, rows in enumerate(tables):
        nrows = len(rows)
        for ri, row in enumerate(rows):
            for ci, cell in enumerate(row):
                if cell.strip():
                    continue
                if nrows >= 2:
                    if ri == 0:
                        continue  # 머리행은 빈칸으로 치지 않는다
                else:
                    if ci == 0:
                        continue  # 한 줄짜리 표의 첫 칸은 라벨 자리
                label = ""
                if ci > 0 and ri < nrows:
                    left = rows[ri][ci - 1].strip()
                    if left and len(left) <= 20 and "{{" not in left:
                        label = left
                if not label and ri > 0 and ci < len(rows[ri - 1]):
                    up = rows[ri - 1][ci].strip()
                    if up and len(up) <= 20 and "{{" not in up:
                        label = up
                out.append({"table": ti, "row": ri, "col": ci, "label": label,
                            "where": f"table:{ti} r{ri}c{ci}"})
    return out


def read_structure(path: Path | str, *, include_text: bool = True, max_chars: int = 6000, tables: str = "summary") -> dict:
    """hwpx_read 도구의 본체 — 구조 요약·표 목록·마커·텍스트."""
    path = Path(path)
    _require_file(path)
    mode = "full" if str(tables or "").lower() == "full" else "summary"
    data = extract(path)
    paragraphs_full: list[str] = data["paragraphs"]
    tables_full: list[list[list[str]]] = data["tables"]
    limit = max(500, min(int(max_chars or 6000), 12000))

    paras_out: list[dict] = []
    for i, text in enumerate(paragraphs_full):
        if not text:
            continue
        short = text if len(text) <= _SUMMARY_PARAGRAPH_CHARS else text[:_SUMMARY_PARAGRAPH_CHARS - 1] + "…"
        paras_out.append({"i": i, "text": short})

    tables_out: list[dict] = []
    for ti, rows in enumerate(tables_full):
        shown = rows if mode == "full" else rows[:_SUMMARY_ROWS]
        cells_out: list[list[str]] = []
        for row in shown:
            if mode == "full":
                cells_out.append(list(row))
            else:
                cells_out.append([(c if len(c) <= _SUMMARY_CELL_CHARS else c[:_SUMMARY_CELL_CHARS - 1] + "…") for c in row])
        cols = max((len(r) for r in rows), default=0)
        empties = _empty_cells([rows])
        tables_out.append({
            "index": ti,
            "rows": len(rows),
            "cols": cols,
            "rows_shown": len(shown),
            "truncated": len(shown) < len(rows),
            "header": rows[0] if len(rows) >= 2 else [],
            "cells": cells_out,
            "empty_cells": [{"row": e["row"], "col": e["col"], "label": e["label"]} for e in empties],
        })

    text_join = "\n".join(t for t in paragraphs_full if t)
    out: dict = {
        "file": str(path),
        "kind": "hwpx",
        "converted_from": data.get("converted_from"),
        "summary": {
            "paragraphs": sum(1 for t in paragraphs_full if t),
            "tables": len(tables_full),
            "chars": int(data["chars"]),
            "markers": [m["key"] for m in data["markers"]],
        },
        "markers": data["markers"],
        "tables": tables_out,
        "paragraphs": paras_out,
    }
    if include_text:
        out["text"] = text_join[:limit]
        out["text_truncated"] = len(text_join) > limit
    return out


# ── 저장 도우미 ─────────────────────────────────────────────
def _tmp_target(output: Path) -> Path:
    return output.parent / f".{output.stem[:40]}.{secrets.token_hex(4)}.tmp.hwpx"


def _validate_written(path: Path) -> dict:
    """방금 쓴 hwpx 를 구조·패키지 검증 → {"structure_ok", "package_ok", "issues"}."""
    issues: list[str] = []
    try:
        res = _request("validate", {"path": str(path)}, timeout=30.0, prefix="한글 문서 구조를 검사하지 못했어요")
        ok = bool(res.get("ok"))
        bad = [str(x)[:200] for x in (res.get("issues") or [])]
        if not ok:
            issues.extend(bad[:10] or ["한글 문서 구조 검증 실패"])
        return {"structure_ok": ok, "package_ok": ok, "issues": issues}
    except HwpxError as exc:
        return {"structure_ok": False, "package_ok": False, "issues": [exc.message[:200]]}


def _publish(tmp: Path, output: Path, *, what: str) -> dict:
    """임시 파일을 검증하고 output 으로 원자 교체한다. 실패 시 임시 파일 삭제·예외."""
    try:
        check = _validate_written(tmp)
        if not (check["structure_ok"] and check["package_ok"]):
            raise HwpxError(f"{what} 결과가 한글 문서 구조 검증을 통과하지 못했어요: "
                            + "; ".join(check["issues"][:3]), "permanent")
        try:
            os.replace(tmp, output)
        except OSError as exc:
            raise HwpxError(f"{what} 결과를 저장하지 못했어요: {exc}", "permanent") from None
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"structure_ok": True, "package_ok": True, "issues": []}


# ── 양식 채우기 ─────────────────────────────────────────────
def _value_text(value: Any, key: str) -> str:
    if isinstance(value, str):
        return value[:5000]
    if isinstance(value, bool):
        raise HwpxError(f"'{key}' 값은 문자열이나 숫자여야 해요(참/거짓은 지원하지 않아요).", "permanent")
    if isinstance(value, (int, float)):
        return str(value)
    raise HwpxError(f"'{key}' 값은 문자열이나 숫자여야 해요.", "permanent")


def _normalize_values(values: dict | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw_key, val in (values or {}).items():
        key = str(raw_key).strip()
        if not key:
            continue
        if key in out:
            raise HwpxError(f"같은 키 '{key}' 가 중복됐어요.", "permanent")
        out[key] = _value_text(val, key)
    return out


def _normalize_cells(cells: Sequence[dict] | None, values: dict[str, str]) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set(values)
    for i, cell in enumerate(cells or []):
        if not isinstance(cell, dict):
            raise HwpxError(f"cells[{i}] 는 {{table,row,col,value}} 객체여야 해요.", "permanent")
        for k in ("table", "row", "col"):
            if not isinstance(cell.get(k), int) or isinstance(cell.get(k), bool) or cell.get(k) < 0:
                raise HwpxError(f"cells[{i}].{k} 는 0 이상의 정수여야 해요.", "permanent")
        if "value" not in cell or cell.get("value") is None:
            raise HwpxError(f"cells[{i}].value 가 없어요.", "permanent")
        key = str(cell.get("key") or f"cell:{cell['table']}:{cell['row']}:{cell['col']}")
        if key in seen:
            raise HwpxError(f"같은 키 '{key}' 가 중복됐어요.", "permanent")
        seen.add(key)
        out.append({"key": key, "table": int(cell["table"]), "row": int(cell["row"]), "col": int(cell["col"]),
                    "value": _value_text(cell.get("value"), key)})
    return out


def _mapping_row(m: dict, resolved: bool, values: dict[str, str] | None = None,
                 cells: list[dict] | None = None) -> dict:
    """엔진 매핑 결과를 공개용 행으로 정리(값 원문 제외)."""
    key = str(m.get("key") or m.get("label") or "")
    row: dict = {"key": key, "kind": str(m.get("kind") or "")}
    if m.get("label"):
        row["label"] = str(m.get("label"))
    if resolved:
        val = m.get("value")
        if val is None:
            if values and key in values:
                val = values[key]
            else:
                for c in cells or []:
                    if c.get("key") == key:
                        val = c.get("value")
                        break
        row["value_len"] = len(str(val)) if val is not None else int(m.get("value_len") or 0)
        if m.get("method"):
            row["method"] = str(m.get("method"))
        if m.get("confidence"):
            row["confidence"] = str(m.get("confidence"))
        cell = m.get("cell")
        if isinstance(cell, list) and len(cell) == 3:
            row["cell"] = cell
        elif m.get("kind") == "cell" and isinstance(m.get("table_index"), int):
            row["cell"] = [m.get("table_index"), m.get("row"), m.get("col")]
    else:
        if m.get("reason"):
            row["reason"] = str(m.get("reason"))
    return row


def _missing_markers(data: dict, values: dict[str, str]) -> list[dict]:
    supplied = set(values)
    return [{"key": m["key"], "kind": "placeholder", "label": m["key"], "reason": "값이 없어 채우지 못했어요"}
            for m in data.get("markers") or [] if str(m.get("key") or "") not in supplied]


def _worker_fill(payload: dict, *, timeout: float = 60.0) -> dict:
    return _request("fill", payload, timeout=timeout, prefix="양식 값을 채우지 못했어요")


def fill(source: Path | str, output: Path | str, values: dict | None = None, cells: Sequence[dict] | None = None, *,
         allow_partial: bool = False, allow_fuzzy: bool = True) -> dict:
    """양식(hwpx)에 값을 채워 새 파일(output)로 저장한다. 원본(source)은 그대로 둔다.

    - 누름틀(CLICK_HERE) · `{{키}}` 마커 · 표 라벨/빈칸 자동 매칭, `cells` 는 좌표 명시.
    - 미해결 칸이 있으면 기본은 저장하지 않고 blocked 로 돌려준다(allow_partial=True 면 해결분만 저장).
    """
    source, output = Path(source), Path(output)
    _require_file(source, what="양식")
    kind = detect_kind(source)
    if kind == "hwp":
        raise HwpxError("구형 한글 문서(.hwp)는 양식으로 바로 채울 수 없어요. 한글에서 '다른 이름으로 저장 → "
                        "한글 문서(*.hwpx)'로 저장한 뒤 다시 시도해 주세요. 읽기만 하려면 hwpx_read 를 쓰세요.", "policy")
    if kind != "hwpx":
        raise HwpxError("한글 문서(.hwpx) 양식이 아니에요 — 파일을 확인해 주세요.", "permanent")
    if Path(source).resolve() == Path(output).resolve():
        raise HwpxError("원본 파일에 덮어쓸 수 없어요 — 다른 이름(output)으로 저장해 주세요.", "policy")
    data = extract(source)
    vals = _normalize_values(values)
    norm_cells = _normalize_cells(cells, vals)
    if not vals and not norm_cells:
        raise HwpxError("채울 값이 없어요 — values 또는 cells 를 적어 주세요.", "permanent")
    missing_markers = _missing_markers(data, vals)

    before = sha256_file(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp_target(output)
    try:
        res = _worker_fill({"path": str(source), "output_path": str(tmp), "values": vals, "cells": norm_cells,
                            "allow_fuzzy": bool(allow_fuzzy)})
        applied = [_mapping_row(m, True, vals, norm_cells) for m in (res.get("applied") or [])]
        unresolved = [_mapping_row(m, False) for m in (res.get("unresolved") or [])] + [
            _mapping_row(m, False) for m in missing_markers]
        if unresolved:
            if not allow_partial:
                return {"output": None, "blocked": True, "filled": 0, "applied": [], "resolved": applied,
                        "unresolved": unresolved, "validation": None, "source_unchanged": True,
                        "reason": f"채우지 못한 칸이 {len(unresolved)}개 있어 저장하지 않았어요 — 값을 확인하거나 "
                                  f"cells 로 위치를 직접 지정해 주세요."}
            if not applied:
                return {"output": None, "blocked": True, "filled": 0, "applied": [], "resolved": [],
                        "unresolved": unresolved, "validation": None, "source_unchanged": True,
                        "reason": "채울 수 있는 칸이 하나도 없어 저장하지 않았어요."}
        if not tmp.exists():
            raise HwpxError("엔진이 결과 파일을 만들지 않았어요.", "permanent")
        check = _validate_written(tmp)
        if not (check["structure_ok"] and check["package_ok"]):
            raise HwpxError("채운 문서가 한글 문서 구조 검증을 통과하지 못해 저장하지 않았어요.", "permanent")
        after = sha256_file(source)
        if after != before:
            raise HwpxError("원본 파일이 바뀌어 작업을 취소했어요 — 원본을 확인해 주세요.", "policy")
        try:
            os.replace(tmp, output)
        except OSError as exc:
            raise HwpxError(f"결과를 저장하지 못했어요: {exc}", "permanent") from None
        return {"output": str(output), "blocked": False, "filled": len(applied), "applied": applied,
                "resolved": applied, "unresolved": unresolved,
                "validation": {"structure_ok": True, "package_ok": True}, "source_unchanged": True}
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def preview_fill(source: Path | str, values: dict | None = None, cells: Sequence[dict] | None = None, *,
                 allow_fuzzy: bool = True) -> dict:
    """채우기 미리보기(승인 카드용) — 분석만 하고 아무것도 쓰지 않는다."""
    source = Path(source)
    _require_file(source, what="양식")
    if detect_kind(source) != "hwpx":
        raise HwpxError("한글 문서(.hwpx) 양식이 아니에요.", "permanent")
    data = extract(source)
    vals = _normalize_values(values)
    norm_cells = _normalize_cells(cells, vals)
    missing_markers = _missing_markers(data, vals)
    if not vals and not norm_cells and not missing_markers:
        return {"fields": 0, "resolved": 0, "unresolved": []}
    res = _worker_fill({"path": str(source), "values": vals, "cells": norm_cells,
                        "allow_fuzzy": bool(allow_fuzzy)})
    applied = [_mapping_row(m, True, vals, norm_cells) for m in (res.get("applied") or [])]
    unresolved = [_mapping_row(m, False) for m in (res.get("unresolved") or [])]
    unresolved_keys = {u["key"] for u in unresolved}
    for mm in missing_markers:
        if mm["key"] not in unresolved_keys:
            unresolved.append(_mapping_row(mm, False))
            unresolved_keys.add(mm["key"])
    fields = len(vals) + len(norm_cells) + len(missing_markers)
    return {"fields": fields, "resolved": len(applied), "unresolved": unresolved}


# ── 새 문서 생성 (v0.7.0: hangeul-gosu 엔진) ─────────────────
GOSU_TEMPLATE_NAMES = ("gongmun", "report", "plan", "minutes")


def gosu_dir_path(gosu_dir: Path | str | None = None) -> Path:
    """hangeul-gosu 엔진 폴더 — 시드된 skills/hwpx-docs/gosu 또는 번들 기본 위치."""
    candidates: list[Path] = []
    if gosu_dir:
        candidates.append(Path(gosu_dir))
    candidates.append(Path(__file__).resolve().parents[1] / "skills_bundled" / "hwpx-docs" / "gosu")
    for cand in candidates:
        if (cand / "tools" / "broccoli_create.py").is_file() and (cand / "engine" / "gosu.py").is_file():
            return cand
    raise HwpxError("hangeul-gosu 엔진을 찾을 수 없어요 — 기본 스킬 hwpx-docs 가 설치되어 있는지 확인해 주세요.",
                    "permanent")


def _run_gosu_create(mode: str, payload: dict, output: Path, *, gosu_dir: Path | str | None = None,
                     timeout: float = 120.0) -> dict:
    """broccoli_create.py 다리를 sys.executable 로 실행해 .hwpx 를 만든다(오프라인)."""
    gosu = gosu_dir_path(gosu_dir)
    bridge = gosu / "tools" / "broccoli_create.py"
    work = Path(tempfile.mkdtemp(prefix="broccoli-gosu-"))
    req_path, res_path = work / "request.json", work / "result.json"
    try:
        req = dict(payload)
        req["mode"] = mode
        req["output"] = str(output)
        req_path.write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
        env = os.environ.copy()
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        if getattr(sys, "frozen", False):
            # v0.7.0: 동결 EXE 에는 별도 python.exe 가 없으므로(sys.executable=Broccoli.exe) 다리를
            # 같은 프로세스에서 실행한다. 점검(check_all)은 서브프로세스가 필요해 건너뛴다.
            import runpy
            old_argv = sys.argv
            try:
                sys.argv = [str(bridge), str(req_path), str(res_path)]
                runpy.run_path(str(bridge), run_name="__main__")
            except SystemExit as exc:
                if exc.code not in (0, None):
                    raise HwpxError("한글 문서를 만들지 못했어요: 엔진이 오류로 끝났어요.", "permanent") from None
            finally:
                sys.argv = old_argv
        else:
            try:
                proc = subprocess.run([sys.executable, str(bridge), str(req_path), str(res_path)],
                                      capture_output=True, text=True, encoding="utf-8", errors="replace",
                                      timeout=timeout, env=env, cwd=str(gosu))
            except subprocess.TimeoutExpired:
                raise HwpxError("한글 문서를 만드는 데 시간이 너무 오래 걸려요.", "transient") from None
            except OSError as exc:
                raise HwpxError(f"hangeul-gosu 엔진을 실행하지 못했어요: {exc}", "permanent") from None
        if not res_path.exists():
            out_text = "" if getattr(sys, "frozen", False) else (proc.stderr or "") + (proc.stdout or "")
            detail = out_text.strip().replace("\n", " ")[:200]
            raise HwpxError(f"한글 문서를 만들지 못했어요: {detail or '엔진 응답 없음'}", "permanent")
        try:
            res = json.loads(res_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise HwpxError(f"한글 문서를 만들지 못했어요: {exc}", "permanent") from None
        if not isinstance(res, dict):
            raise HwpxError("한글 문서를 만들지 못했어요.", "permanent")
        return res
    finally:
        _rmtree_quiet(work)


def create_from_markdown(markdown: str, output: Path | str, style: str = "report", *,
                         gosu_dir: Path | str | None = None) -> dict:
    output = Path(output)
    md = str(markdown or "")
    if not md.strip():
        raise HwpxError("Markdown 원고(markdown)가 비어 있어요.", "permanent")
    if len(md) > 60_000:
        raise HwpxError("Markdown 원고가 너무 길어요(최대 60,000자).", "permanent")
    style = str(style or "report").strip().lower()
    if style not in ("report", "plain"):
        raise HwpxError("style 은 'report' 또는 'plain' 중 하나여야 해요.", "permanent")
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp_target(output)
    try:
        res = _run_gosu_create("markdown", {"markdown": md, "style": style}, tmp, gosu_dir=gosu_dir)
        if not res.get("ok"):
            raise HwpxError(str(res.get("error") or "Markdown 원고로 한글 문서를 만들지 못했어요.")[:400],
                            "permanent")
        if not tmp.exists():
            raise HwpxError("한글 문서를 만들지 못했어요.", "permanent")
        _publish(tmp, output, what="새 문서")
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    info = read_structure(output, include_text=False)
    return {"output": str(output), "mode": "markdown", "style": style, "filled": 0,
            "validation": {"structure_ok": True, "package_ok": True}, "source_unchanged": True,
            "summary": info["summary"], "engine": "hangeul-gosu", "check": res.get("check")}


def _plan_to_markdown(plan: dict) -> tuple[str, str]:
    """document_plan.v1 → (Markdown, style). 기존 입력 계약은 유지하고 kordoc 생성기가 렌더한다."""
    meta = plan.get("metadata") if isinstance(plan.get("metadata"), dict) else {}
    title = str(plan.get("title") or "").strip()
    lines: list[str] = []
    if title:
        lines.append(f"# {title}")
    for key in ("subtitle", "date", "organization", "author"):
        val = meta.get(key)
        if val not in (None, ""):
            lines.append(str(val))
    for block in plan.get("blocks") or []:
        if not isinstance(block, dict):
            continue
        btype = str(block.get("type") or "paragraph").strip().lower()
        text = block.get("text")
        if text is None:
            text = block.get("content")
        if btype == "heading":
            t = str(text or "").strip()
            if t:
                level = block.get("level")
                hashes = "##"
                if isinstance(level, int):
                    hashes = "#" * max(1, min(level, 6))
                lines.append(f"{hashes} {t}")
        elif btype == "table":
            header = [str(c).replace("|", "\\|").replace("\n", " ") for c in (block.get("header") or [])]
            rows = block.get("rows") or []
            if header:
                lines.append("| " + " | ".join(header) + " |")
                lines.append("| " + " | ".join("---" for _ in header) + " |")
                for row in rows:
                    cells = [str(c).replace("|", "\\|").replace("\n", " ") for c in (row or [])]
                    while len(cells) < len(header):
                        cells.append("")
                    lines.append("| " + " | ".join(cells[:len(header)]) + " |")
        elif btype in ("list", "bullets"):
            items = block.get("items") if isinstance(block.get("items"), list) else []
            for it in items:
                lines.append(f"- {it}")
            if text not in (None, ""):
                lines.append(str(text))
        else:
            if text not in (None, ""):
                lines.append(str(text))
    doc_type = str(meta.get("document_type") or plan.get("document_type") or "").strip()
    gongmun = doc_type.lower() in ("공문", "공문서", "official", "official_notice")
    if gongmun:
        gm = plan.get("gyeolmun") if isinstance(plan.get("gyeolmun"), dict) else {}
        for label, key in (("수신", "수신"), ("발신명의", "발신명의"), ("시행", "시행"), ("공개구분", "공개구분")):
            val = gm.get(key) or meta.get(key) or plan.get(key) or ""
            if str(val).strip():
                lines.append(f"{label}: {val}")
        joined = "\n".join(lines)
        if "끝." not in joined:
            lines.append("끝.")
        return ("\n\n".join(lines) + "\n"), "official"
    return ("\n\n".join(lines) + "\n"), "plan"


def create_from_plan(plan: Any, output: Path | str, *, gosu_dir: Path | str | None = None) -> dict:
    output = Path(output)
    if not isinstance(plan, dict):
        raise HwpxError("plan 은 document_plan.v1 JSON 객체여야 해요.", "permanent")
    if str(plan.get("schemaVersion") or "").strip() != "hwpx.document_plan.v1":
        raise HwpxError("plan.schemaVersion 은 'hwpx.document_plan.v1' 이어야 해요.", "permanent")
    output.parent.mkdir(parents=True, exist_ok=True)
    md, style = _plan_to_markdown(plan)
    gosu_style = "plain" if style == "official" else "report"
    tmp = _tmp_target(output)
    try:
        res = _run_gosu_create("markdown", {"markdown": md, "style": gosu_style}, tmp, gosu_dir=gosu_dir)
        if not res.get("ok"):
            raise HwpxError(str(res.get("error") or "plan 으로 한글 문서를 만들지 못했어요.")[:400],
                            "permanent")
        if not tmp.exists():
            raise HwpxError("한글 문서를 만들지 못했어요.", "permanent")
        _publish(tmp, output, what="새 문서")
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    info = read_structure(output, include_text=False)
    return {"output": str(output), "mode": "plan", "style": None, "filled": 0,
            "validation": {"structure_ok": True, "package_ok": True}, "source_unchanged": True,
            "summary": info["summary"], "engine": "hangeul-gosu", "check": res.get("check")}


def create_from_template(name: str, values: dict | None, output: Path | str, *,
                         gosu_dir: Path | str | None = None) -> dict:
    """표준 템플릿 이름(gongmun|report|plan|minutes)으로 hangeul-gosu 엔진 문서를 새로 만든다.

    필수 값이 빠지면 파일을 쓰지 않고 blocked=True + unresolved 를 돌려준다.
    """
    name = str(name or "").strip()
    if name not in GOSU_TEMPLATE_NAMES:
        raise HwpxError(f"모르는 표준 템플릿 '{name}' 이에요 — 쓸 수 있는 템플릿: {', '.join(GOSU_TEMPLATE_NAMES)}",
                        "permanent")
    output = Path(output)
    vals = _normalize_values(values) if values else {}
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp_target(output)
    try:
        res = _run_gosu_create("template", {"template": name, "values": vals}, tmp, gosu_dir=gosu_dir)
        if res.get("blocked"):
            return {"output": None, "blocked": True, "filled": 0, "mode": "template", "template": name,
                    "applied": [], "resolved": [], "unresolved": res.get("unresolved") or [],
                    "validation": None, "source_unchanged": True,
                    "reason": str(res.get("reason") or "필수 값이 없어 문서를 만들지 않았어요.")}
        if not res.get("ok"):
            raise HwpxError(str(res.get("error") or "한글 문서를 만들지 못했어요.")[:400], "permanent")
        if not tmp.exists():
            raise HwpxError("한글 문서를 만들지 못했어요.", "permanent")
        _publish(tmp, output, what="새 문서")
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    info = read_structure(output, include_text=False)
    return {"output": str(output), "blocked": False, "filled": len(vals), "mode": "template",
            "template": name, "validation": {"structure_ok": True, "package_ok": True},
            "source_unchanged": True, "summary": info["summary"], "engine": "hangeul-gosu",
            "check": res.get("check")}


# ── 검수·변환 ───────────────────────────────────────────────
def check_items(path: Path | str) -> tuple[list[tuple[str, str]], list[dict], dict]:
    """검수용 항목: (where, text) 문단·셀 목록, 빈 칸 목록, 추출 데이터."""
    path = Path(path)
    data = extract(path)
    items: list[tuple[str, str]] = []
    for i, text in enumerate(data["paragraphs"]):
        if text:
            items.append((f"paragraph:{i}", text))
    for ti, rows in enumerate(data["tables"]):
        for ri, row in enumerate(rows):
            for ci, cell in enumerate(row):
                if cell:
                    items.append((f"table:{ti} r{ri}c{ci}", cell))
    # 아직 채워지지 않은 누름틀은 잔존 마커로 검수되도록 대응 항목을 추가한다
    for m in data["markers"]:
        if m.get("where") == "clickhere":
            items.append((f"clickhere:{m['key']}", "{{" + str(m["key"]) + "}}"))
    empties = _empty_cells(data["tables"])
    return items, empties, data


def _doc_type_is_gongmun(doc_type: str | None) -> bool:
    return str(doc_type or "").strip().lower() in ("공문", "공문서", "official", "official_notice")


def official_check(path: Path | str, doc_type: str | None = None) -> tuple[list[dict], dict]:
    """공문 표기 검수 — 자체 구조 규칙 + kordoc lint 를 합쳐 이슈·메타를 돌려준다."""
    path = Path(path)
    _require_file(path)
    gongmun = _doc_type_is_gongmun(doc_type)
    issues: list[dict] = []
    rules_checked: list[str] = []
    with _as_hwpx(path) as (src, _converted):
        data = _extract_data(src)
    texts = [t for t in data["paragraphs"] if t]
    for rows in data["tables"]:
        for row in rows:
            texts.extend(c for c in row if c)
    all_text = "\n".join(texts)

    def _add(code: str, message: str, severity: str = "error", context: str = "", where: str = "") -> None:
        issues.append({"check": "official", "code": code, "severity": severity, "message": message,
                       "context": context[:80], "where": where})

    structure_pass = True
    if gongmun:
        required = (
            ("missing-susin", "susin", "수신", r"수신"),
            ("missing-sihaeng", "sihaeng", "시행", r"시행"),
            ("missing-gonggaegubun", "gonggaegubun", "공개구분", r"공개구분"),
            ("missing-end", "end", "끝.", r"끝\."),
        )
        for code, rkey, label, pattern in required:
            rules_checked.append(rkey)
            if not re.search(pattern, all_text):
                structure_pass = False
                _add(code, f"공문서에 '{label}' 표기가 없어요.")
    # kordoc 공문/문체 lint — 실패해도 구조 검수는 계속. 조언은 warning 으로 통합한다.
    try:
        lint_res = _request("lint", {"markdown": all_text, "preset": "official" if gongmun else None},
                            timeout=30.0, prefix="공문 표기 검사를 하지 못했어요")
        for f in lint_res.get("findings") or []:
            code = str(f.get("code") or "kordoc-lint")
            if code not in rules_checked:
                rules_checked.append(code)
            msg = str(f.get("message") or code)
            ctx = str(f.get("excerpt") or f.get("text") or f.get("context") or "")[:80]
            where = f"line:{f.get('line')}" if f.get("line") is not None else ""
            _add(code, msg, "warning", ctx, where)
    except HwpxError:
        pass
    if not rules_checked:
        rules_checked = ["official"]
    errors = any(i["severity"] == "error" for i in issues)
    meta: dict = {"rules_checked": rules_checked, "doc_type": doc_type,
                  "structure_pass": structure_pass, "pass": not errors}
    return issues, meta


def validate_file(path: Path | str) -> dict:
    """structure 검사용 — 구조·패키지 검증 결과(.hwp 면 임시 변환본을 검사)."""
    path = Path(path)
    _require_file(path)
    with _as_hwpx(path) as (src, _converted):
        chk = _validate_written(src)
    issues = [{"check": "structure", "code": "structure-invalid", "severity": "error",
               "message": str(m)[:300], "context": "", "where": ""} for m in chk["issues"]]
    return {"ok": bool(chk["structure_ok"] and chk["package_ok"]),
            "structure_ok": chk["structure_ok"], "package_ok": chk["package_ok"], "issues": issues}


def convert_hwp(source: Path | str, output: Path | str) -> dict:
    """.hwp → .hwpx 사본 변환. 원본은 그대로 둔다."""
    source, output = Path(source), Path(output)
    _require_file(source, what="원본")
    kind = detect_kind(source)
    if kind == "hwpx":
        raise HwpxError("이미 한글 문서(.hwpx)예요 — 변환이 필요 없어요.", "policy")
    if kind != "hwp":
        raise HwpxError("구형 한글 문서(.hwp)가 아니에요 — 파일을 확인해 주세요.", "permanent")
    if Path(source).resolve() == Path(output).resolve():
        raise HwpxError("원본 파일에 덮어쓸 수 없어요 — 다른 이름(output)으로 저장해 주세요.", "policy")
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp_target(output)
    try:
        _request("convert_hwp", {"path": str(source), "output_path": str(tmp)}, timeout=120.0,
                 prefix="구형 한글 문서(.hwp)를 변환하지 못했어요")
        if not tmp.exists():
            raise HwpxError("구형 한글 문서(.hwp)를 변환하지 못했어요.", "permanent")
        _publish(tmp, output, what="변환")
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    info = read_structure(output, include_text=False)
    return {"output": str(output), "mode": "convert", "filled": 0,
            "validation": {"structure_ok": True, "package_ok": True}, "source_unchanged": True,
            "summary": info["summary"],
            "note": "구형 한글 문서를 변환했어요. 일부 서식·개체가 달라질 수 있으니 한글에서 열어 확인해 주세요."}


# ── 지출결의서(.hwpx)·엑셀 품의서(.xlsx) — v0.7.1: 같은 프로세스 안에서 생성 ──────
EXPENSE_FORMATS = ("hwpx", "xlsx")
_EXPENSE_LOCK = threading.RLock()


def expense_scripts_dir(gosu_dir: Path | str | None = None) -> Path:
    """expense-report 스킬 스크립트 폴더 — 시드된 skills/expense-report/scripts 또는 번들 기본 위치."""
    cands: list[Path] = []
    if gosu_dir:
        g = Path(gosu_dir)
        if len(g.parents) >= 2:
            cands.append(g.parents[1] / "expense-report" / "scripts")
    cands.append(Path(__file__).resolve().parents[1] / "skills_bundled" / "expense-report" / "scripts")
    for cand in cands:
        if (cand / "make_expense_report.py").is_file():
            return cand
    raise HwpxError("지출결의서 스크립트를 찾을 수 없어요 — 기본 스킬 expense-report 가 설치되어 있는지 확인해 주세요.",
                    "permanent")


def _load_expense_module(mod_name: str, path: Path):
    """스크립트 파일을 모듈로 불러온다(같은 프로세스 — 외부 파이썬·pip 불필요)."""
    if not path.is_file():
        raise HwpxError(f"지출결의서 스크립트가 없어요: {path.name}", "permanent")
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    if spec is None or spec.loader is None:
        raise HwpxError(f"지출결의서 스크립트를 불러오지 못했어요: {path.name}", "permanent")
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    return module


def run_gosu_check(path: Path | str, *, gosu_dir: Path | str | None = None, timeout: float = 120.0) -> dict:
    """hangeul-gosu check_all.py --no-render 를 돌려 요약(fix/look)만 돌려준다.

    소스 실행에서는 서브프로세스, 동결 EXE 에서는 같은 프로세스(runpy)에서 돌린다.
    """
    gosu = gosu_dir_path(gosu_dir)
    script = gosu / "tools" / "check_all.py"
    if getattr(sys, "frozen", False):
        import runpy
        buf = io.StringIO()
        old_argv = list(sys.argv)
        old_path = list(sys.path)
        try:
            sys.argv = [str(script), str(path), "--no-render"]
            sys.path.insert(0, str(script.parent))  # 동결 EXE: runpy 는 스크립트 폴더를 sys.path 에 넣지 않는다
            with gosu_module_guard(script, engine_dir=gosu / "engine"), \
                    contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                try:
                    runpy.run_path(str(script), run_name="__main__")
                except SystemExit:
                    pass
        except Exception as exc:  # noqa: BLE001 — 점검은 부가 정보다
            return {"ok": False, "fix": None, "look": None, "note": f"점검을 돌리지 못했어요: {str(exc)[:120]}"}
        finally:
            sys.argv = old_argv
            sys.path[:] = old_path
        out = buf.getvalue()
    else:
        env = os.environ.copy()
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        try:
            proc = subprocess.run([sys.executable, str(script), str(path), "--no-render"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout, env=env, cwd=str(gosu))
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        except Exception as exc:  # noqa: BLE001 — 점검은 부가 정보다
            return {"ok": False, "fix": None, "look": None, "note": f"점검을 돌리지 못했어요: {str(exc)[:120]}"}
    m = re.search(r"고칠 것\s+(\d+)\s*·\s*살펴볼 것\s+(\d+)", out)
    if not m:
        return {"ok": False, "fix": None, "look": None, "note": "점검 요약을 읽지 못했어요"}
    fix, look = int(m.group(1)), int(m.group(2))
    return {"ok": fix == 0, "fix": fix, "look": look, "summary": f"고칠 것 {fix} · 살펴볼 것 {look}"}


def create_expense(data: dict, output: Path | str, fmt: str = "hwpx", *,
                   gosu_dir: Path | str | None = None) -> dict:
    """영수증·거래 내역 JSON(data)으로 지출결의서(.hwpx) 또는 엑셀 품의서(.xlsx)를 만든다.

    - 외부 python.exe·pip 없이 브로콜리 프로세스 안에서 스킬 스크립트의 build() 를 실행한다.
    - .hwpx 는 만든 뒤 gosu check_all.py --no-render 로 점검 요약(check)을 함께 돌려준다.
    """
    output = Path(output)
    fmt = str(fmt or "").strip().lower()
    if fmt not in EXPENSE_FORMATS:
        raise HwpxError("format 은 'hwpx' 또는 'xlsx' 중 하나여야 해요.", "permanent")
    if not isinstance(data, dict):
        raise HwpxError("data 는 지출 내역 JSON 객체여야 해요.", "permanent")
    scripts = expense_scripts_dir(gosu_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp_target(output)
    try:
        with _EXPENSE_LOCK:
            saved_path = list(sys.path)
            engine_dir = gosu_dir_path(gosu_dir) / "engine"
            try:
                sys.path.insert(0, str(scripts))
                with gosu_module_guard(scripts / "make_expense_report.py", engine_dir=engine_dir):
                    report = _load_expense_module("make_expense_report", scripts / "make_expense_report.py")
                    if fmt == "hwpx":
                        res = report.build(data, str(tmp))
                    else:
                        xlsx = _load_expense_module("make_expense_xlsx", scripts / "make_expense_xlsx.py")
                        res = xlsx.build(data, str(tmp))
            except SystemExit as exc:
                msg = str(exc.code) if exc.code not in (None, 0) else "지출 문서를 만들지 못했어요."
                raise HwpxError(msg[:400], "permanent") from None
            except HwpxError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise HwpxError(f"지출 문서를 만들지 못했어요: {str(exc)[:200]}", "permanent") from None
            finally:
                sys.path[:] = saved_path
        if not tmp.exists():
            raise HwpxError("지출 문서를 만들지 못했어요.", "permanent")
        if fmt == "hwpx":
            _publish(tmp, output, what="지출결의서")
        else:
            os.replace(tmp, output)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    out = {"output": str(output), "format": fmt, "ok": True,
           "total": int(res.get("total") or 0), "items": int(res.get("items") or 0) or 1,
           "vendor": str(res.get("vendor") or ""), "source_unchanged": True}
    if fmt == "hwpx":
        # 점검은 임시 사본에서 돌려 사용자 폴더에 .check.txt 같은 곁파일을 남기지 않는다.
        check_dir = Path(tempfile.mkdtemp(prefix="expense-check-"))
        try:
            chk_path = check_dir / output.name
            shutil.copyfile(output, chk_path)
            out["check"] = run_gosu_check(chk_path, gosu_dir=gosu_dir)
        finally:
            shutil.rmtree(check_dir, ignore_errors=True)
        out["engine"] = "hangeul-gosu"
        try:
            out["summary"] = read_structure(output, include_text=False)["summary"]
        except HwpxError:
            pass
    else:
        out["check"] = _verify_xlsx(output, int(res.get("total") or 0))
    return out


def _verify_xlsx(path: Path, total: int) -> dict:
    """만든 .xlsx 를 다시 열어 합계 칸이 항목 합과 같은지 확인한다(openpyxl, 같은 프로세스)."""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True)
        ws = wb.active
        found_total = None
        for row in ws.iter_rows(values_only=True):
            if row and any(str(c or "").strip() == "합계" for c in row):
                nums = [c for c in row if isinstance(c, (int, float))]
                if nums:
                    found_total = int(nums[-1])
        wb.close()
        ok = found_total == int(total)
        return {"ok": ok, "fix": 0 if ok else 1, "look": 0,
                "summary": "합계 확인" if ok else "합계 칸을 확인하지 못했어요",
                "sheet": ws.title, "total": found_total}
    except Exception as exc:  # noqa: BLE001 — 확인 실패가 생성 자체를 막지 않는다
        return {"ok": False, "fix": None, "look": None, "note": f"엑셀 파일을 다시 읽지 못했어요: {str(exc)[:120]}"}


__all__ = [
    "HwpxError", "WORKSPACE_ENV", "MAX_FILE_BYTES", "MARKER_RE",
    "sha256_file", "detect_kind", "extract", "read_structure", "fill", "preview_fill",
    "create_from_markdown", "create_from_plan", "create_from_template", "gosu_dir_path",
    "GOSU_TEMPLATE_NAMES", "check_items", "official_check",
    "validate_file", "convert_hwp", "shutdown",
    "EXPENSE_FORMATS", "expense_scripts_dir", "run_gosu_check", "create_expense",
]
