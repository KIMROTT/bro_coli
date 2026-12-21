"""한글(.hwpx) 공문서·양식 도구 5종 (M5-3) — 한컴오피스 없이 100% 백그라운드(순수 파이썬).

읽기(자동 허용): hwpx_read(구조·표·마커 분석) · hwpx_check(제출 전 검수)
쓰기(승인 카드 1장): hwpx_fill(양식 채워 새 파일) · hwpx_create(새 문서 생성) · hwpx_convert(.hwp→.hwpx 사본)

- 모든 경로는 fs.resolve_path 로 허용 폴더 안에서만 다룬다(템플릿은 데이터 폴더 skills/ 읽기 루트).
- 원본 덮어쓰기 금지: output == 원본이면 거부, 이미 있는 파일은 `이름 (1).hwpx` 번호를 붙인다.
- 엔진(core/hwpx_engine.py)의 실제 작업은 같은 폴더 임시 파일 → 구조 검증 → 원자 교체.
- 값 원문·문서 본문은 결과·로그에 남기지 않는다(길이·건수만). PII 검사 문맥은 엔진 규칙이 마스킹한다.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from ..core import hwpx_engine, hwpx_rules
from ..db import repo
from . import fs
from .base import ToolContext, ToolError, ToolSpec, register

TOOL_NAMES = ("hwpx_read", "hwpx_check", "hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense", "hwpx_expense_batch")
READ_TOOL_NAMES = ("hwpx_read", "hwpx_check")
WRITE_TOOL_NAMES = ("hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense", "hwpx_expense_batch")
TEMPLATE_NAMES = ("gongmun", "report", "plan", "minutes")
TEMPLATE_LABELS = {"gongmun": "공문서(기안·시행문)", "report": "보고서", "plan": "계획서", "minutes": "회의록"}
CHECK_NAMES = ("structure", "official", "hierarchy", "weekday", "amount", "residue", "pii", "blank")
MAX_ISSUES = 100
MAX_OUTPUT_NAME = 120
MAX_EXPENSE_BATCH = 20


# ── 도우미 ──────────────────────────────────────────────────
def _to_tool_error(exc: hwpx_engine.HwpxError) -> ToolError:
    kind = exc.kind if exc.kind in ("transient", "policy", "permanent") else "permanent"
    return ToolError(exc.message, kind)


def _unique_output(path: Path) -> Path:
    """이미 있는 파일은 덮어쓰지 않고 `이름 (1).ext`, `이름 (2).ext` … 첫 빈 번호를 쓴다."""
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for n in range(1, 1000):
        cand = path.with_name(f"{stem} ({n}){suffix}")
        if not cand.exists():
            return cand
    raise ToolError(f"같은 이름의 파일이 너무 많아요: {path.name[:60]}")


def _created_by_this_run(ctx: ToolContext, path: Path) -> bool:
    """이번 실행(run)에서 hwpx_* 쓰기 도구가 새로 만든 파일인지 — 사용자가 준 원본과 구분한다."""
    if not getattr(ctx, "conn", None) or not getattr(ctx, "run_id", ""):
        return False
    try:
        want = os.path.normcase(str(Path(path).resolve()))
    except OSError:
        return False
    try:
        calls = repo.list_tool_calls(ctx.conn, ctx.run_id)
    except Exception:  # noqa: BLE001
        return False
    for call in calls:
        if call.get("status") != "succeeded" or call.get("tool") not in WRITE_TOOL_NAMES:
            continue
        out = call.get("output")
        if not isinstance(out, dict):
            out_json = call.get("output_json")
            if isinstance(out_json, str):
                try:
                    out = json.loads(out_json)
                except ValueError:
                    out = None
        if not isinstance(out, dict):
            continue
        raw = out.get("output") or out.get("path")
        if not raw:
            continue
        try:
            if os.path.normcase(str(Path(str(raw)).resolve())) == want:
                return True
        except OSError:
            continue
    return False


def _prepare_output(ctx: ToolContext, raw_output, source: Path | None) -> tuple[Path, Path]:
    """출력 경로 검증 → (사용자가 적은 경로, 실제 저장할 경로).

    - 사용자가 준 원본(source)은 덮어쓰지 않는다.
    - 이번 실행에서 자기가 새로 만든 초안(target)은 수정 시 같은 경로를 덮어쓴다(번호 사본 양산 방지).
    - 그 밖에 이미 있는 파일은 `이름 (1).hwpx` 번호를 붙인다.
    """
    raw = str(raw_output or "").strip()
    if not raw:
        raise ToolError("저장할 파일 경로(output)를 적어 주세요.")
    try:
        target = fs.resolve_path(ctx, raw, write=True)
    except ToolError:
        raise
    if target.exists() and target.is_dir():
        raise ToolError(f"폴더에는 저장할 수 없어요 — 파일 이름을 붙여 주세요: {target.name}", "permanent")
    own_draft = target.exists() and _created_by_this_run(ctx, target)
    if source is not None and target == source and not own_draft:
        raise ToolError("원본 파일에 덮어쓸 수 없어요 — 다른 이름(output)으로 저장해 주세요.", "policy")
    final = target if own_draft else _unique_output(target)
    try:
        final.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ToolError(f"저장할 폴더를 만들지 못했어요: {exc}", "permanent") from None
    return target, final


def _gosu_dir(ctx: ToolContext):
    """시드된 기본 스킬의 hangeul-gosu 엔진 폴더(없으면 엔진이 번들 기본 위치로 넘어간다)."""
    base = getattr(ctx, "skills_dir", "")
    if not base:
        return None
    cand = Path(base) / "hwpx-docs" / "gosu"
    if (cand / "tools" / "broccoli_create.py").is_file() and (cand / "engine" / "gosu.py").is_file():
        return cand
    return None


def _resolve_template(ctx: ToolContext, raw) -> tuple[Path | None, str | None]:
    """표준 템플릿 이름(gongmun|report|plan|minutes) 또는 템플릿 .hwpx 경로."""
    name_or_path = str(raw or "").strip()
    if not name_or_path:
        raise ToolError(f"template 을 적어 주세요 — 표준 템플릿: {', '.join(TEMPLATE_NAMES)}")
    looks_like_path = any(sep in name_or_path for sep in ("/", "\\")) or name_or_path.lower().endswith(".hwpx")
    if not looks_like_path:
        if name_or_path not in TEMPLATE_NAMES:
            raise ToolError(f"모르는 표준 템플릿 '{name_or_path}' 이에요 — 쓸 수 있는 템플릿: {', '.join(TEMPLATE_NAMES)}")
        return None, name_or_path
    tpl = fs.resolve_path(ctx, name_or_path, must_exist=True)
    if not tpl.is_file():
        raise ToolError(f"템플릿 파일이 아니에요: {tpl.name}", "permanent")
    return tpl, None


def _validate_values(values) -> dict:
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ToolError("values 는 {라벨 또는 마커: 값} 형태의 JSON 객체여야 해요.")
    if len(values) > 200:
        raise ToolError("values 는 한 번에 200개까지 넣을 수 있어요.")
    return values


def _validate_cells(cells) -> list:
    if cells is None:
        return []
    if not isinstance(cells, list):
        raise ToolError("cells 는 [{table,row,col,value}] 배열이어야 해요.")
    if len(cells) > 200:
        raise ToolError("cells 는 한 번에 200칸까지 넣을 수 있어요.")
    return cells


def _parse_plan(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except ValueError:
            raise ToolError("plan 은 JSON 객체여야 해요(document_plan.v1).") from None
        if isinstance(data, dict):
            return data
    raise ToolError("plan 은 hwpx.document_plan.v1 JSON 객체여야 해요.")


def _expense_items(data: dict) -> list[dict]:
    items = data.get("items") or data.get("항목") or data.get("품목") or []
    if isinstance(items, dict):
        items = [items]
    return [it for it in items if isinstance(it, dict)] if isinstance(items, list) else []


def _item_amount(it: dict) -> int | None:
    amt = it.get("amount") or it.get("금액")
    if amt in (None, ""):
        try:
            amt = int(float(str(it.get("qty") or it.get("수량") or 1))) * int(
                float(str(it.get("unit_price") or it.get("단가") or 0).replace(",", "")))
        except (TypeError, ValueError):
            return None
    try:
        return int(float(str(amt).replace(",", "").replace("원", "").strip()))
    except (TypeError, ValueError):
        return None


def _expense_problems(data: dict) -> list[str]:
    """v0.8.0: 승인 카드 전에 확인할 지출 내역 문제 — 품목 이름·거래처·합계==항목합."""
    problems: list[str] = []
    vendor = str(data.get("vendor") or data.get("거래처") or data.get("상호") or "").strip()
    if not vendor:
        problems.append("거래처(vendor)가 비어 있어요.")
    items = _expense_items(data)
    if not items:
        problems.append("품목(items)이 비어 있어요.")
    item_total = 0
    any_amount = False
    for idx, it in enumerate(items, 1):
        name = str(it.get("name") or it.get("품목") or it.get("품목명") or "").strip()
        if not name:
            problems.append(f"{idx}번째 품목 이름(name)이 비어 있어요.")
        amt = _item_amount(it)
        if amt is None:
            problems.append(f"품목 '{name or idx}'의 금액을 계산할 수 없어요.")
        else:
            item_total += amt
            any_amount = True
    raw_total = data.get("amount")
    if raw_total in (None, ""):
        raw_total = data.get("합계")
    if raw_total in (None, ""):
        raw_total = data.get("금액")
    if raw_total not in (None, ""):
        try:
            declared = int(float(str(raw_total).replace(",", "").replace("원", "").strip()))
        except (TypeError, ValueError):
            problems.append("합계 금액을 숫자로 읽을 수 없어요.")
        else:
            if any_amount and declared != item_total:
                problems.append(f"합계 금액이 항목 합계와 달라요(합계 {declared:,}원 ≠ 항목 합 {item_total:,}원).")
    return problems


def _validate_expense_docs(args: dict) -> list[dict]:
    """hwpx_expense_batch 의 docs=[{output, format, data}] 검증 — 최대 20건."""
    docs = (args or {}).get("docs")
    if not isinstance(docs, list) or not docs:
        raise ToolError("docs 는 [{output, format, data}] 배열(1~20건)이어야 해요.")
    if len(docs) > MAX_EXPENSE_BATCH:
        raise ToolError(f"한 번에 만들 수 있는 지출 문서는 최대 {MAX_EXPENSE_BATCH}건이에요.")
    out: list[dict] = []
    for idx, doc in enumerate(docs, 1):
        if not isinstance(doc, dict):
            raise ToolError(f"{idx}번째 항목은 {{output, format, data}} 객체여야 해요.")
        output = str(doc.get("output") or "").strip()
        if not output:
            raise ToolError(f"{idx}번째 문서의 저장할 파일 경로(output)가 비어 있어요.")
        fmt = str(doc.get("format") or "").strip().lower()
        if not fmt:
            fmt = "xlsx" if output.lower().endswith(".xlsx") else "hwpx"
        if fmt not in hwpx_engine.EXPENSE_FORMATS:
            raise ToolError(f"{idx}번째 문서의 format 은 'hwpx' 또는 'xlsx' 중 하나여야 해요.")
        data = _parse_expense_data(doc)
        out.append({"output": output, "format": fmt, "data": data})
    return out


# ── 승인 전 사전 검증(v0.8.0) ────────────────────────────────
def _precheck_fill(args: dict, ctx: ToolContext) -> None:
    source = fs.resolve_path(ctx, str(args.get("path") or ""), must_exist=True)
    if source.is_dir():
        raise ToolError("폴더가 아니라 한글 문서(.hwpx) 양식 파일 경로를 주세요.")
    _validate_values(args.get("values"))
    _validate_cells(args.get("cells"))
    target = fs.resolve_path(ctx, str(args.get("output") or ""), write=True)
    if target.exists() and target.is_dir():
        raise ToolError(f"폴더에는 저장할 수 없어요 — 파일 이름을 붙여 주세요: {target.name}", "permanent")
    if target == source and not _created_by_this_run(ctx, source):
        raise ToolError("원본 파일에 덮어쓸 수 없어요 — 다른 이름(output)으로 저장해 주세요.", "policy")


def _precheck_create(args: dict, ctx: ToolContext) -> None:
    mode_keys = [k for k in ("template", "markdown", "plan") if args.get(k) not in (None, "")]
    if len(mode_keys) != 1:
        raise ToolError("template(표준 템플릿)·markdown(Markdown 원고)·plan(document_plan) 중 "
                        "정확히 하나만 지정해 주세요.")
    mode = mode_keys[0]
    if mode == "template":
        _resolve_template(ctx, args.get("template"))
        _validate_values(args.get("values"))
    elif mode == "markdown":
        if not str(args.get("markdown") or "").strip():
            raise ToolError("markdown 원고가 비어 있어요.")
    else:
        _parse_plan(args.get("plan"))
    target = fs.resolve_path(ctx, str(args.get("output") or ""), write=True)
    if target.exists() and target.is_dir():
        raise ToolError(f"폴더에는 저장할 수 없어요 — 파일 이름을 붙여 주세요: {target.name}", "permanent")


def _precheck_expense(args: dict, ctx: ToolContext) -> None:
    out = str(args.get("output") or "").strip()
    if not out:
        raise ToolError("저장할 파일 경로(output)를 적어 주세요.")
    fmt = str(args.get("format") or "").strip().lower()
    if not fmt:
        fmt = "xlsx" if out.lower().endswith(".xlsx") else "hwpx"
    if fmt not in hwpx_engine.EXPENSE_FORMATS:
        raise ToolError("format 은 'hwpx' 또는 'xlsx' 중 하나여야 해요.")
    fs.resolve_path(ctx, out, write=True)
    data = _parse_expense_data(args)
    problems = _expense_problems(data)
    if problems:
        raise ToolError("지출 문서를 만들기 전에 확인이 필요해요: " + " ".join(problems))
    warnings = _expense_ocr_warnings(data, ctx)
    if warnings:
        raise ToolError(" ".join(warnings))


def _precheck_expense_batch(args: dict, ctx: ToolContext) -> None:
    docs = _validate_expense_docs(args)
    for idx, doc in enumerate(docs, 1):
        try:
            _precheck_expense(doc, ctx)
        except ToolError as exc:
            raise ToolError(f"{idx}번째 문서: {exc.message}", exc.error_class) from None


def _precheck_dispatch(args: dict, ctx: ToolContext) -> None:
    """docs 가 있으면 묶음, 아니면 단건 지출 문서로 검사(공용 핸들러)."""
    if isinstance((args or {}).get("docs"), list):
        _precheck_expense_batch(args, ctx)
    else:
        _precheck_expense(args, ctx)


def _hwpx_expense_batch(args: dict, ctx: ToolContext) -> dict:
    """여러 장의 영수증 지출 문서를 한 번의 승인 카드(1장)로 만든다 — 최대 20건."""
    docs = _validate_expense_docs(args)
    results: list[dict] = []
    for doc in docs:
        res = _hwpx_expense({"output": doc["output"], "format": doc["format"], "data": doc["data"]}, ctx)
        results.append({
            "output": res.get("output"), "requested_output": res.get("requested_output"),
            "format": res.get("format"), "vendor": res.get("vendor"), "total": res.get("total"),
            "items": res.get("items"), "ok": res.get("ok"), "check": res.get("check"),
            **({"ocr_warnings": res.get("ocr_warnings")} if res.get("ocr_warnings") else {}),
        })
    return {"ok": True, "count": len(results), "docs": results,
            "outputs": [r["output"] for r in results if r.get("output")],
            "total": sum(int(r.get("total") or 0) for r in results)}


# ── 도구 핸들러 ─────────────────────────────────────────────
def _hwpx_read(args: dict, ctx: ToolContext) -> dict:
    path = fs.resolve_path(ctx, args.get("path", ""), must_exist=True)
    if path.is_dir():
        raise ToolError("폴더가 아니라 한글 문서(.hwpx) 파일 경로를 주세요.")
    try:
        res = hwpx_engine.read_structure(
            path,
            include_text=bool(args.get("include_text", True)),
            max_chars=int(args.get("max_chars") or 6000),
            tables=str(args.get("tables") or "summary"),
        )
    except hwpx_engine.HwpxError as exc:
        raise _to_tool_error(exc) from None
    if res.get("converted_from") == "hwp":
        res["note"] = "구형 한글 문서(.hwp)를 임시로 변환해 읽었어요 — 원본은 그대로예요. 양식으로 채우려면 한글에서 .hwpx로 저장해 주세요."
    return res


def _hwpx_fill(args: dict, ctx: ToolContext) -> dict:
    source = fs.resolve_path(ctx, args.get("path", ""), must_exist=True)
    if source.is_dir():
        raise ToolError("폴더가 아니라 한글 문서(.hwpx) 양식 파일 경로를 주세요.")
    values = _validate_values(args.get("values"))
    cells = _validate_cells(args.get("cells"))
    own_source = _created_by_this_run(ctx, source)
    target, final = _prepare_output(ctx, args.get("output"), source)
    own_target_before = final.exists() and _created_by_this_run(ctx, final)
    in_place = (final == source)
    work_out = final
    if in_place:
        # 이번 실행에서 만든 초안을 같은 경로에서 수정 — 엔진은 source==output 을 거부하므로 임시 저장 후 원자 교체
        work_out = final.with_name(f".{final.stem}.__broccoli_edit__.hwpx")
    try:
        res = hwpx_engine.fill(source, work_out, values, cells,
                               allow_partial=bool(args.get("allow_partial", False)),
                               allow_fuzzy=bool(args.get("allow_fuzzy", True)))
        if in_place and res.get("output"):
            if not work_out.exists():
                raise ToolError("수정한 초안 파일을 저장하지 못했어요.", "permanent")
            try:
                os.replace(work_out, final)
            except OSError as exc:
                raise ToolError(f"초안 파일을 저장하지 못했어요: {exc}", "permanent") from None
            res["output"] = str(final)
    except hwpx_engine.HwpxError as exc:
        raise _to_tool_error(exc) from None
    finally:
        if in_place and work_out.exists():
            try:
                work_out.unlink()
            except OSError:
                pass
    res["requested_output"] = str(target)
    res["output"] = str(final) if res.get("output") else None
    res["renamed"] = bool(final != target)
    if res.get("output") and own_target_before:
        res["overwrote_draft"] = True
    # 초안을 다른 이름의 최종본으로 다시 저장했으면 중간 초안은 정리한다(결과 목록엔 최종 1개만)
    if res.get("output") and own_source and not in_place and source != final:
        try:
            source.unlink()
            res["removed_intermediate"] = [str(source)]
        except OSError:
            pass
    if res.get("blocked"):
        res.setdefault("note", "채우지 못한 칸이 있어 저장하지 않았어요. unresolved 를 확인해 주세요.")
    return res


def _hwpx_create(args: dict, ctx: ToolContext) -> dict:
    mode_keys = [k for k in ("template", "markdown", "plan") if args.get(k) not in (None, "")]
    if len(mode_keys) != 1:
        raise ToolError("template(표준 템플릿)·markdown(Markdown 원고)·plan(document_plan) 중 "
                        "정확히 하나만 지정해 주세요.")
    mode = mode_keys[0]
    tpl, tname = (None, None)
    if mode == "template":
        tpl, tname = _resolve_template(ctx, args.get("template"))
    target, final = _prepare_output(ctx, args.get("output"), tpl)
    own_target_before = final.exists() and _created_by_this_run(ctx, final)
    try:
        if mode == "template":
            values = _validate_values(args.get("values"))
            if tname is not None:
                # 표준 템플릿 4종 — hangeul-gosu 엔진으로 새 문서를 짠다
                res = hwpx_engine.create_from_template(tname, values, final, gosu_dir=_gosu_dir(ctx))
                res["mode"] = "template"
                res["template"] = tname
                res["template_label"] = TEMPLATE_LABELS.get(tname, tname)
            else:
                assert tpl is not None
                cells = _validate_cells(args.get("cells"))
                res = hwpx_engine.fill(tpl, final, values, cells,
                                       allow_partial=bool(args.get("allow_partial", False)),
                                       allow_fuzzy=bool(args.get("allow_fuzzy", True)))
                res["mode"] = "template"
                res["template"] = tpl.name
                res["template_label"] = TEMPLATE_LABELS.get(tpl.stem, tpl.stem)
        elif mode == "markdown":
            res = hwpx_engine.create_from_markdown(str(args.get("markdown") or ""), final,
                                                   style=str(args.get("style") or "report"),
                                                   gosu_dir=_gosu_dir(ctx))
        else:
            res = hwpx_engine.create_from_plan(_parse_plan(args.get("plan")), final,
                                               gosu_dir=_gosu_dir(ctx))
    except hwpx_engine.HwpxError as exc:
        raise _to_tool_error(exc) from None
    res["requested_output"] = str(target)
    res["output"] = str(final) if res.get("output") else None
    res["renamed"] = bool(final != target)
    if res.get("output") and own_target_before:
        res["overwrote_draft"] = True
    return res


def _hwpx_check(args: dict, ctx: ToolContext) -> dict:
    path = fs.resolve_path(ctx, args.get("path", ""), must_exist=True)
    if path.is_dir():
        raise ToolError("폴더가 아니라 한글 문서(.hwpx) 파일 경로를 주세요.")
    raw_checks = args.get("checks")
    if raw_checks is None:
        checks = list(CHECK_NAMES)
    elif isinstance(raw_checks, str):
        checks = [c.strip() for c in raw_checks.split(",") if c.strip()]
    elif isinstance(raw_checks, list):
        checks = [str(c).strip() for c in raw_checks if str(c).strip()]
    else:
        raise ToolError("checks 는 문자열 배열이어야 해요.")
    unknown = [c for c in checks if c not in CHECK_NAMES]
    if unknown:
        raise ToolError(f"알 수 없는 검사 '{unknown[0]}' — 쓸 수 있는 checks: {', '.join(CHECK_NAMES)}")
    if not checks:
        raise ToolError(f"검사 항목(checks)이 비어 있어요 — 쓸 수 있는 checks: {', '.join(CHECK_NAMES)}")
    doc_type_raw = args.get("doc_type")
    doc_type = str(doc_type_raw).strip() if doc_type_raw not in (None, "") else None
    gongmun = str(doc_type or "").strip().lower() in ("공문", "공문서", "official", "official_notice")

    issues: list[dict] = []
    converted_from: str | None = None
    stats: dict = {}
    try:
        items, empties, data = hwpx_engine.check_items(path)
        converted_from = data.get("converted_from")
        stats = {"paragraphs": sum(1 for t in data["paragraphs"] if t), "tables": len(data["tables"]),
                 "markers": [m["key"] for m in data["markers"]]}
        rule_checks: list[str] = []
        for name in CHECK_NAMES:
            if name not in checks:
                continue
            if name == "structure":
                issues.extend(hwpx_engine.validate_file(path)["issues"])
            elif name == "official":
                official_issues, _meta = hwpx_engine.official_check(path, doc_type)
                issues.extend(official_issues)
            else:
                rule_checks.append(name)
        if rule_checks:
            issues.extend(hwpx_rules.run_text_checks(items, empty_cells=empties, gongmun=gongmun, checks=rule_checks))
    except hwpx_engine.HwpxError as exc:
        raise _to_tool_error(exc) from None

    errors = sum(1 for i in issues if i.get("severity") == "error")
    warnings = sum(1 for i in issues if i.get("severity") == "warning")
    truncated = len(issues) > MAX_ISSUES
    by_check: dict[str, int] = {}
    for i in issues:
        by_check[i.get("check", "")] = by_check.get(i.get("check", ""), 0) + 1
    out = {
        "file": str(path),
        "kind": "hwpx",
        "converted_from": converted_from,
        "pass": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "checks_run": [c for c in CHECK_NAMES if c in checks],
        "doc_type": doc_type,
        "issues": issues[:MAX_ISSUES],
        "issues_truncated": truncated,
        "summary": {"paragraphs": stats.get("paragraphs", 0), "tables": stats.get("tables", 0),
                    "markers": stats.get("markers", []), "by_check": by_check},
    }
    if converted_from == "hwp":
        out["note"] = "구형 한글 문서(.hwp)를 임시로 변환해 검사했어요 — 원본은 그대로예요."
    return out


def _hwpx_convert(args: dict, ctx: ToolContext) -> dict:
    source = fs.resolve_path(ctx, args.get("path", ""), must_exist=True)
    if source.is_dir():
        raise ToolError("폴더가 아니라 구형 한글 문서(.hwp) 파일 경로를 주세요.")
    target, final = _prepare_output(ctx, args.get("output"), source)
    own_target_before = final.exists() and _created_by_this_run(ctx, final)
    try:
        res = hwpx_engine.convert_hwp(source, final)
    except hwpx_engine.HwpxError as exc:
        raise _to_tool_error(exc) from None
    res["requested_output"] = str(target)
    res["output"] = str(final)
    res["renamed"] = bool(final != target)
    if own_target_before:
        res["overwrote_draft"] = True
    return res


def _parse_expense_data(args: dict) -> dict:
    data = args.get("data")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            raise ToolError("data 는 JSON 객체여야 해요.") from None
    if not isinstance(data, dict):
        raise ToolError('data(지출 내역 JSON 객체)가 필요해요. 예: {"date":"2026-12-19","vendor":"GS25",'
                        '"items":[{"name":"생수","qty":1,"unit_price":1000}]}')
    return data


def _ocr_match_norm(value) -> str:
    """OCR 원문 대조용 글자 정리 — 공백·흔한 문장부호·방향 제어 문자를 지운다."""
    s = re.sub(r"[\s\u200e\u200f\u202a-\u202e]", "", str(value or "")).casefold()
    return re.sub(r"[·•,.:;()\[\]{}'\"~/\-_]", "", s)


def _date_digits(value) -> str:
    raw = str(value or "")
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", raw)
    if m:
        return f"{int(m.group(1)):04d}{int(m.group(2)):02d}{int(m.group(3)):02d}"
    digits = re.sub(r"\D", "", raw)
    return digits if len(digits) >= 6 else ""


def _expense_total_amount(data: dict) -> int | None:
    raw = data.get("amount") or data.get("합계") or data.get("금액")
    if raw not in (None, ""):
        try:
            return int(float(str(raw).replace(",", "").replace("원", "").strip()))
        except (TypeError, ValueError):
            pass
    items = data.get("items") or data.get("항목") or data.get("품목") or []
    if isinstance(items, dict):
        items = [items]
    total = 0
    found = False
    if isinstance(items, list):
        for it in items:
            if not isinstance(it, dict):
                continue
            amt = it.get("amount") or it.get("금액")
            if amt in (None, ""):
                try:
                    amt = int(float(str(it.get("qty") or it.get("수량") or 1))) * int(
                        float(str(it.get("unit_price") or it.get("단가") or 0).replace(",", "")))
                except (TypeError, ValueError):
                    amt = 0
            try:
                total += int(float(str(amt).replace(",", "").replace("원", "").strip()))
                found = True
            except (TypeError, ValueError):
                pass
    return total if found else None


def _expense_ocr_source(ctx: ToolContext) -> str:
    """이번 실행·대화에서 읽은 이미지 OCR 원문을 모은다(없으면 빈 문자열)."""
    conn = getattr(ctx, "conn", None)
    if conn is None:
        return ""
    texts: list[str] = []
    try:
        if getattr(ctx, "run_id", ""):
            for call in repo.list_tool_calls(conn, ctx.run_id):
                if call.get("tool") != "fs_read" or call.get("status") != "succeeded":
                    continue
                out = call.get("output")
                if isinstance(out, dict) and out.get("kind") == "image" and out.get("ocr") and out.get("text"):
                    texts.append(str(out.get("text") or ""))
        session_id = str(getattr(ctx, "session_id", "") or "")
        if session_id:
            for att in repo.list_attachments(conn, session_id):
                if att.get("kind") == "image" and att.get("text_content"):
                    texts.append(str(att.get("text_content") or ""))
            for call in repo.list_session_tool_calls(conn, session_id, tools=("fs_read",), limit=10):
                out = call.get("output")
                if isinstance(out, dict) and out.get("kind") == "image" and out.get("ocr") and out.get("text"):
                    texts.append(str(out.get("text") or ""))
    except Exception:  # noqa: BLE001 — OCR 원문 확인 실패가 지출 문서 생성을 막지 않게
        return ""
    return "\n".join(texts)


def _expense_ocr_warnings(data: dict, ctx: ToolContext) -> list[str]:
    """hwpx_expense 로 넘긴 거래처·날짜·금액·주소가 OCR 원문에 없으면 경고를 돌려준다."""
    ocr_text = _expense_ocr_source(ctx)
    if not ocr_text.strip():
        return []
    norm_ocr = _ocr_match_norm(ocr_text)
    ocr_digits = re.sub(r"\D", "", ocr_text)
    missing: list[str] = []
    vendor = str(data.get("vendor") or data.get("거래처") or data.get("상호") or "").strip()
    if vendor and _ocr_match_norm(vendor) not in norm_ocr:
        missing.append(f"거래처 '{vendor[:40]}'")
    date = str(data.get("date") or data.get("날짜") or "").strip()
    date_digits = _date_digits(date)
    if date_digits and date_digits not in ocr_digits:
        missing.append(f"날짜 '{date}'")
    total = _expense_total_amount(data)
    if total and str(total) not in ocr_digits:
        missing.append(f"금액 {total:,}원")
    address = str(data.get("address") or data.get("주소") or "").strip()
    if address and _ocr_match_norm(address) not in norm_ocr:
        missing.append(f"주소 '{address[:50]}'")
    if not missing:
        return []
    return ["OCR 원문에서 확인되지 않음: " + ", ".join(missing) +
            ". 다른 영수증 값이거나 지어낸 값일 수 있으니 [판독 불가]로 비우거나 사용자에게 다시 확인하세요."]


def _hwpx_expense(args: dict, ctx: ToolContext) -> dict:
    """영수증·거래 내역 JSON → 지출결의서(.hwpx) 또는 엑셀 품의서(.xlsx). 외부 파이썬 없이 같은 프로세스에서 만든다."""
    data = _parse_expense_data(args)
    raw_out = str(args.get("output") or "").strip()
    if not raw_out:
        raise ToolError("저장할 파일 경로(output)를 적어 주세요.")
    fmt = str(args.get("format") or "").strip().lower()
    if not fmt:
        fmt = "xlsx" if raw_out.lower().endswith(".xlsx") else "hwpx"
    if fmt not in hwpx_engine.EXPENSE_FORMATS:
        raise ToolError("format 은 'hwpx' 또는 'xlsx' 중 하나여야 해요.")
    target, final = _prepare_output(ctx, raw_out, None)
    want = ".hwpx" if fmt == "hwpx" else ".xlsx"
    if final.suffix.lower() != want:
        final = _unique_output(final.with_suffix(want))
    own_target_before = final.exists() and _created_by_this_run(ctx, final)
    try:
        res = hwpx_engine.create_expense(data, final, fmt, gosu_dir=_gosu_dir(ctx))
    except hwpx_engine.HwpxError as exc:
        raise _to_tool_error(exc) from None
    res["requested_output"] = str(target)
    res["output"] = str(final)
    res["renamed"] = bool(final != target)
    warnings = _expense_ocr_warnings(data, ctx)
    if warnings:
        res["ocr_warnings"] = warnings
    if own_target_before:
        res["overwrote_draft"] = True
    return res


# ── 미리보기(승인 카드) ──────────────────────────────────────
def _preview_fill(args: dict, ctx: ToolContext) -> str:
    src_raw = str(args.get("path") or "")
    out_raw = str(args.get("output") or "")
    try:
        source = fs.resolve_path(ctx, src_raw, must_exist=True)
        target, final = _prepare_output(ctx, out_raw, source)
    except ToolError as exc:
        return f"한글 양식 채우기: {Path(src_raw).name[:40]} → {Path(out_raw).name[:40]}\n- {exc.message}"
    except Exception:  # noqa: BLE001
        return f"한글 양식 채우기: {src_raw[:40]} → {out_raw[:40]}"
    try:
        values = _validate_values(args.get("values"))
        cells = _validate_cells(args.get("cells"))
        info = hwpx_engine.preview_fill(source, values, cells, allow_fuzzy=bool(args.get("allow_fuzzy", True)))
    except Exception as exc:  # noqa: BLE001 — 미리보기 실패는 요약으로 대신
        return f"한글 양식 채우기: {source.name} → {final.name}\n- {str(exc)[:160]}"
    lines = [f"한글 양식 채우기: {source.name} → {final.name}"]
    total = info["fields"]
    un = info["unresolved"]
    lines.append(f"- 채울 칸 {total}개 중 {info['resolved']}칸 확인 · 미채움 {len(un)}칸")
    if un:
        names = ", ".join(str(u.get("key") or u.get("label") or "")[:20] for u in un[:6])
        more = f" 외 {len(un) - 6}개" if len(un) > 6 else ""
        if args.get("allow_partial"):
            lines.append(f"- 미채움 칸은 비워 두고 저장해요: {names}{more}")
        else:
            lines.append(f"- 미채움 칸이 있어 이대로는 저장하지 않아요: {names}{more}")
    if final != target:
        lines.append(f"- 같은 이름이 있어 '{final.name}' 로 저장해요(덮어쓰지 않음)")
    lines.append("- 원본 파일은 그대로 두고 새 파일로 저장해요.")
    return "\n".join(lines)[:2000]


def _preview_create(args: dict, ctx: ToolContext) -> str:
    try:
        target, final = _prepare_output(ctx, args.get("output"), None)
    except Exception:  # noqa: BLE001
        return f"한글 문서 만들기: {str(args.get('output') or '')[:50]}"
    if args.get("template") not in (None, ""):
        try:
            tpl, tname = _resolve_template(ctx, args.get("template"))
            if tname is not None:
                vals = _validate_values(args.get("values"))
                label = TEMPLATE_LABELS.get(tname, tname)
                lines = [f"새 한글 문서(표준 템플릿 '{tname}' — {label}) → {final.name}",
                         f"- hangeul-gosu 엔진으로 만들어요 · 입력 값 {len(vals)}개"]
            else:
                info = hwpx_engine.preview_fill(tpl, _validate_values(args.get("values")), [],
                                                allow_fuzzy=bool(args.get("allow_fuzzy", True)))
                label = TEMPLATE_LABELS.get(tpl.stem, tpl.stem)
                lines = [f"새 한글 문서(템플릿 파일 '{tpl.name}' — {label}) → {final.name}",
                         f"- 채울 칸 {info['fields']}개 중 {info['resolved']}칸 확인 · 미채움 {len(info['unresolved'])}칸"]
                if info["unresolved"]:
                    names = ", ".join(str(u.get("key") or u.get("label") or "")[:20] for u in info["unresolved"][:6])
                    if args.get("allow_partial"):
                        lines.append(f"- 미채움 칸은 비워 두고 저장해요: {names}")
                    else:
                        lines.append(f"- 미채움 칸이 있어 이대로는 저장하지 않아요: {names}")
        except Exception as exc:  # noqa: BLE001
            lines = [f"새 한글 문서(표준 템플릿) → {final.name}", f"- 템플릿 확인 실패: {str(exc)[:120]}"]
        if final != target:
            lines.append(f"- 같은 이름이 있어 '{final.name}' 로 저장해요(덮어쓰지 않음)")
        return "\n".join(lines)[:2000]
    if args.get("markdown") not in (None, ""):
        md = str(args.get("markdown") or "")
        style = str(args.get("style") or "report")
        lines = [f"새 한글 문서(Markdown 원고 → {'보고서 서식' if style == 'report' else '기본 서식'}) → {final.name}",
                 f"- 원고 {len(md):,}자" + (f" · 첫 줄: {md.strip().splitlines()[0][:40]}" if md.strip() else "")]
        if final != target:
            lines.append(f"- 같은 이름이 있어 '{final.name}' 로 저장해요(덮어쓰지 않음)")
        return "\n".join(lines)[:2000]
    raw_plan = args.get("plan")
    try:
        plan = _parse_plan(raw_plan)
        blocks = plan.get("blocks") if isinstance(plan.get("blocks"), list) else []
        title = str(plan.get("title") or "")[:60]
        doc_type = (plan.get("metadata") or {}).get("document_type") if isinstance(plan.get("metadata"), dict) else None
        lines = [f"새 한글 문서(document_plan{' · ' + str(doc_type) if doc_type else ''}) → {final.name}",
                 f"- 제목: {title or '(없음)'} · 블록 {len(blocks)}개"]
    except Exception as exc:  # noqa: BLE001
        lines = [f"새 한글 문서(document_plan) → {final.name}", f"- plan 확인 실패: {str(exc)[:120]}"]
    if final != target:
        lines.append(f"- 같은 이름이 있어 '{final.name}' 로 저장해요(덮어쓰지 않음)")
    return "\n".join(lines)[:2000]


def _preview_convert(args: dict, ctx: ToolContext) -> str:
    src_raw = str(args.get("path") or "")
    out_raw = str(args.get("output") or "")
    try:
        source = fs.resolve_path(ctx, src_raw, must_exist=True)
    except Exception:  # noqa: BLE001
        return f"HWP 변환: {src_raw[:40]} → {out_raw[:40]}"
    try:
        target, final = _prepare_output(ctx, out_raw, source)
    except ToolError as exc:
        return f"구형 한글 문서(.hwp) 변환(실험적): {source.name} → {Path(out_raw).name[:60]}\n- {exc.message}"
    lines = [f"구형 한글 문서(.hwp) 변환(실험적): {source.name} → {final.name}",
             "- 일부 서식·개체가 달라질 수 있어요(원본 파일은 그대로 두고 사본만 저장)."]
    if final != target:
        lines.append(f"- 같은 이름이 있어 '{final.name}' 로 저장해요(덮어쓰지 않음)")
    return "\n".join(lines)[:2000]


def _preview_expense(args: dict, ctx: ToolContext) -> str:
    """지출결의서·품의서 생성 승인 카드 미리보기 — 거래처·품목 수·합계만 짧게 보여 준다."""
    label = "엑셀 품의서(.xlsx)" if str(args.get("format") or "").lower() == "xlsx" else "지출결의서(.hwpx)"
    out_raw = str(args.get("output") or "(경로 없음)")
    lines = [f"{label} 만들기 → {Path(out_raw).name[:60]}"]
    try:
        data = _parse_expense_data(args)
        vendor = str(data.get("vendor") or data.get("거래처") or data.get("상호") or "").strip()
        items = data.get("items") or data.get("항목") or data.get("품목") or []
        if isinstance(items, dict):
            items = [items]
        items = [it for it in items if isinstance(it, dict)] if isinstance(items, list) else []
        total = data.get("amount") or data.get("합계") or data.get("금액")
        if total in (None, ""):
            tot = 0
            for it in items:
                amt = it.get("amount") or it.get("금액")
                if amt in (None, ""):
                    try:
                        amt = int(it.get("qty") or it.get("수량") or 1) * int(str(it.get("unit_price") or it.get("단가") or 0).replace(",", ""))
                    except (TypeError, ValueError):
                        amt = 0
                try:
                    tot += int(str(amt).replace(",", "").replace("원", ""))
                except (TypeError, ValueError):
                    pass
            total = tot
        bits = []
        if vendor:
            bits.append(f"거래처 {vendor[:30]}")
        if items:
            bits.append(f"품목 {len(items)}개")
        try:
            bits.append(f"합계 {int(str(total).replace(',', '')):,}원")
        except (TypeError, ValueError):
            pass
        if bits:
            lines.append("- " + " · ".join(bits))
        for warning in _expense_ocr_warnings(data, ctx):
            lines.append("- 주의: " + warning)
        lines.append("- 브로콜리 안에서 바로 만들어요(파이썬 설치·pip 불필요). 원본은 그대로 둬요.")
    except Exception as exc:  # noqa: BLE001 — 미리보기 실패는 안내 문구로 대신
        lines.append(f"- 입력 확인 필요: {str(exc)[:120]}")
    return "\n".join(lines)[:2000]


def _preview_expense_batch(args: dict, ctx: ToolContext) -> str:
    """v0.8.0: 지출 문서 묶음 승인 카드 미리보기 — 표 1장(파일명·거래처·금액·합계·총 N건)."""
    try:
        docs = _validate_expense_docs(args)
    except ToolError as exc:
        return f"지출 문서 묶음 만들기\n- {exc.message}"[:2000]
    lines = [f"지출 문서 {len(docs)}건 만들기 (승인 카드 1장)",
             "| # | 파일명 | 거래처 | 금액 | 합계 |",
             "|---|---|---|---|---|"]
    grand = 0
    for idx, doc in enumerate(docs, 1):
        data = doc["data"]
        vendor = str(data.get("vendor") or data.get("거래처") or data.get("상호") or "").strip()
        total = int(_expense_total_amount(data) or 0)
        grand += total
        lines.append(f"| {idx} | {Path(doc['output']).name[:40]} | {vendor[:30] or '-'} | {total:,}원 | {grand:,}원 |")
    lines.append(f"- 총 {len(docs)}건 · 전체 합계 {grand:,}원")
    lines.append("- 영수증 여러 장은 이 카드 한 장으로 한 번에 확인받아요.")
    lines.append("- 브로콜리 안에서 바로 만들어요(파이썬 설치·pip 불필요). 원본은 그대로 둬요.")
    return "\n".join(lines)[:2000]


# ── 등록 ────────────────────────────────────────────────────
def _register() -> None:
    register(ToolSpec(
        name="hwpx_read",
        description="한글(.hwpx) 문서를 읽기 전용으로 분석한다 — 문단 목록, 표 목록(행·열·머리행·셀 요약·빈칸 좌표), "
                    "{{마커}} 목록, 본문 텍스트. 양식을 채우기 전에 어떤 칸·라벨·마커가 있는지 확인할 때 먼저 쓴다. "
                    "구형 .hwp 도 임시 변환해 읽어 준다(원본 불변). 승인 불필요.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "include_text": {"type": "boolean"},
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000},
            "tables": {"type": "string", "enum": ["summary", "full"]},
        }, "required": ["path"]},
        side_effect="read", handler=_hwpx_read,
        summarize=lambda a: f"한글 문서 읽기: {str(a.get('path') or '')[:60]}",
    ))
    register(ToolSpec(
        name="hwpx_check",
        description="한글(.hwpx) 문서를 저장·제출하기 전에 기계 검수한다 — 구조 무결성(structure), 공문 표기 lint(official: "
                    "번호 위계·끝.·붙임·날짜/금액 표기), 행안부 글머리 위계 □>○>-(hierarchy), 날짜·요일 실제 달력 대조(weekday), "
                    "금액 한글 병기(amount), 잔존 마커 {{}}·○○○·(예시)(residue), 개인정보 주민번호·휴대전화·이메일(pii), "
                    "빈칸(blank). doc_type='공문' 이면 수신·발신명의·시행·공개구분·끝. 구조 누락을 error 로 잡는다. 승인 불필요.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "checks": {"type": "array"},
            "doc_type": {"type": "string", "maxLength": 20},
        }, "required": ["path"]},
        side_effect="read", handler=_hwpx_check,
        summarize=lambda a: f"문서 검수: {str(a.get('path') or '')[:60]}",
    ))
    register(ToolSpec(
        name="hwpx_fill",
        description="한글(.hwpx) 양식의 빈칸·표를 값으로 채워 '새 파일'로 저장한다(원본 파일은 그대로 — 서식·폰트·표 유지). "
                    "values={라벨 또는 {{마커}}: 값} 은 표 라벨 자동 매칭·{{마커}} 자동 지정, cells=[{table,row,col,value}] 는 "
                    "좌표 직접 지정. 미채움 칸이 1개라도 있으면 저장하지 않고 unresolved 를 돌려준다(allow_partial=true 면 "
                    "해결분만 저장). 사용자가 준 원본은 덮어쓰지 않지만, 이번 실행에서 자기가 만든 초안은 같은 output 으로 "
                    "다시 저장하면 덮어쓴다(번호 사본을 만들지 않는다). 그 밖의 기존 파일은 '이름 (1).hwpx' 로 번호를 붙인다. 승인 카드 1장.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "output": {"type": "string", "minLength": 1, "maxLength": 500},
            "values": {"type": "object"},
            "cells": {"type": "array"},
            "allow_partial": {"type": "boolean"},
            "allow_fuzzy": {"type": "boolean"},
        }, "required": ["path", "output"]},
        side_effect="write", handler=_hwpx_fill, idempotent=False, preview=_preview_fill,
        precheck=_precheck_fill,
        summarize=lambda a: (f"한글 양식 채우기: {str(a.get('path') or '')[-40:]} → "
                             f"{str(a.get('output') or '')[-40:]}"),
    ))
    register(ToolSpec(
        name="hwpx_create",
        description="한글(.hwpx) 새 문서를 만든다 — 정확히 한 가지 방식만: ① template=표준 템플릿 이름"
                    "(gongmun 공문서기안·시행문 / report 보고서 / plan 계획서 / minutes 회의록 — hangeul-gosu 엔진으로 생성) "
                    "또는 템플릿 .hwpx 경로 + values={마커: 값} ② markdown=Markdown 원고(+style report|plain) "
                    "③ plan=document_plan.v1 JSON (metadata.document_type='공문' 이면 두문·결문 자동). "
                    "표준 템플릿은 제목 계열 필수 값이 없으면 blocked 로 멈춘다. 이번 실행에서 자기가 만든 초안을 고칠 때는 "
                    "같은 output 경로를 그대로 써서 덮어쓰고(새 이름·번호 사본 금지), 사용자가 준 원본은 덮어쓰지 않는다. "
                    "그 밖의 기존 파일은 번호를 붙인다. 승인 카드 1장.",
        input_schema={"type": "object", "properties": {
            "output": {"type": "string", "minLength": 1, "maxLength": 500},
            "template": {"type": "string", "maxLength": 300},
            "values": {"type": "object"},
            "cells": {"type": "array"},
            "markdown": {"type": "string", "maxLength": 60000},
            "style": {"type": "string", "enum": ["report", "plain"]},
            "plan": {"type": "object"},
            "allow_partial": {"type": "boolean"},
            "allow_fuzzy": {"type": "boolean"},
        }, "required": ["output"]},
        side_effect="write", handler=_hwpx_create, idempotent=False, preview=_preview_create,
        precheck=_precheck_create,
        summarize=lambda a: (f"한글 문서 만들기({next((k for k in ('template', 'markdown', 'plan') if a.get(k) not in (None, '')), '?')}): "
                             f"{str(a.get('output') or '')[-50:]}"),
    ))
    register(ToolSpec(
        name="hwpx_convert",
        description="구형 한글 문서(.hwp)를 .hwpx 사본으로 변환한다(실험적 — 일부 서식·개체가 달라질 수 있음, 원본은 그대로). "
                    "읽기만 필요하면 hwpx_read 를 쓴다(임시 변환 읽기는 자동·무승인). .hwpx 입력이면 오류. 승인 카드 1장.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "output": {"type": "string", "minLength": 1, "maxLength": 500},
        }, "required": ["path", "output"]},
        side_effect="write", handler=_hwpx_convert, idempotent=False, preview=_preview_convert,
        summarize=lambda a: f"HWP 변환: {str(a.get('path') or '')[-40:]} → {str(a.get('output') or '')[-40:]}",
    ))
    register(ToolSpec(
        name="hwpx_expense",
        description="영수증·거래 내역 JSON(data)으로 지출결의서(.hwpx) 또는 엑셀 품의서(.xlsx)를 새 파일로 만든다. "
                    "data={date, department, requester, vendor, purpose, note, items:[{name, qty, unit_price, amount}], amount} "
                    "(한글 키 날짜·거래처·품목·수량·단가·금액도 됨). format='hwpx'|'xlsx'(생략하면 output 확장자로 정함). "
                    "브로콜리 안에서 바로 만들어 파이썬 설치·pip·외부 실행이 필요 없다. 만든 .hwpx 는 자동 검수 결과(check)를 함께 돌려주고, "
                    ".xlsx 는 합계 칸을 다시 열어 확인한다. 이번 실행에서 자기가 만든 초안은 같은 output 으로 덮어쓰고, "
                    "그 밖의 기존 파일은 번호를 붙인다. 승인 카드 1장.",
        input_schema={"type": "object", "properties": {
            "output": {"type": "string", "minLength": 1, "maxLength": 500},
            "format": {"type": "string", "enum": ["hwpx", "xlsx"]},
            "data": {"type": "object"},
        }, "required": ["output", "data"]},
        side_effect="write", handler=_hwpx_expense, idempotent=False, preview=_preview_expense,
        precheck=_precheck_expense,
        summarize=lambda a: (f"지출 문서 만들기({'xlsx' if str(a.get('format') or '').lower() == 'xlsx' else 'hwpx'}): "
                             f"{str(a.get('output') or '')[-50:]}"),
    ))
    register(ToolSpec(
        name="hwpx_expense_batch",
        description="영수증·거래 내역 여러 건으로 지출결의서(.hwpx)·엑셀 품의서(.xlsx)를 한 번에 만든다 — "
                    "docs=[{output, format, data}, ...] 최대 20건, 승인 카드 1장. 각 doc의 data 형식은 hwpx_expense와 같다. "
                    "품목 이름·거래처·합계(항목 합)가 맞지 않거나 OCR 원문과 다른 값이면 만들지 않는다.",
        input_schema={"type": "object", "properties": {
            "docs": {"type": "array"},
        }, "required": ["docs"]},
        side_effect="write", handler=_hwpx_expense_batch, idempotent=False, preview=_preview_expense_batch,
        precheck=_precheck_expense_batch,
        summarize=lambda a: f"지출 문서 묶음 만들기: {len(a.get('docs') or []) if isinstance(a.get('docs'), list) else 0}건",
    ))


_register()

__all__ = [
    "TOOL_NAMES", "READ_TOOL_NAMES", "WRITE_TOOL_NAMES", "TEMPLATE_NAMES", "TEMPLATE_LABELS", "CHECK_NAMES",
    "MAX_EXPENSE_BATCH",
]
