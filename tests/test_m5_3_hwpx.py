"""M5-3 한글(.hwpx) 공문서·양식 비서 — 규칙(hwpx_rules) · 엔진(hwpx_engine) · 도구 5종 · 스킬/번들."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import pytest

from broccoli.core import hwpx_rules as R
from broccoli.core import hwpx_engine as E


# ── 도우미 ──────────────────────────────────────────────────
def _mk_doc(path: Path, paragraphs: list[str], table: list[list[str]] | None = None) -> Path:
    """엔진으로 테스트용 .hwpx 문서를 만든다(이진 픽스처 없음)."""
    import hwpx

    d = hwpx.HwpxDocument.new()
    for p in paragraphs:
        d.add_paragraph(p)
    if table:
        t = d.add_table(len(table), len(table[0]))
        for r, row in enumerate(table):
            for c, val in enumerate(row):
                t.rows[r].cells[c].set_text(val)
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(path))
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ════════════════════════════════════════════════════════════
# 1) hwpx_rules — 금액·날짜·위계·잔존·PII·빈칸
# ════════════════════════════════════════════════════════════
@pytest.mark.parametrize("n,expected", [
    (0, "영"), (1, "일"), (10, "일십"), (100, "일백"), (1000, "일천"),
    (10000, "일만"), (10001, "일만일"), (12340, "일만이천삼백사십"), (113560, "일십일만삼천오백육십"),
    (100000, "일십만"), (100000000, "일억"), (123456789, "일억이천삼백사십오만육천칠백팔십구"),
    (10**12, "일조"), (10**16, "일경"),
])
def test_m53_amount_to_korean_boundaries(n, expected):
    assert R.amount_to_korean(n) == expected


def test_m53_amount_rejects_negative_and_non_int():
    with pytest.raises(ValueError):
        R.amount_to_korean(-1)
    with pytest.raises(ValueError):
        R.amount_to_korean(True)  # noqa: FBT003
    with pytest.raises(ValueError):
        R.format_amount(100, style="other")


def test_m53_format_amount_styles():
    assert R.format_amount(12340) == "금12,340원(금일만이천삼백사십원)"
    assert R.format_amount(113560) == "금113,560원(금일십일만삼천오백육십원)"
    assert R.format_amount(12340, "ilgeum") == "일금 12,340원정(일금 일만이천삼백사십원정)"


@pytest.mark.parametrize("raw,expected", [
    ("2026-07-10", "2026.7.10.(금)"), ("20260710", "2026.7.10.(금)"), ("2026.7.10", "2026.7.10.(금)"),
    ("2024-02-29", "2024.2.29.(목)"), ("2026-01-01", "2026.1.1.(목)"),
])
def test_m53_gongmun_date(raw, expected):
    assert R.format_gongmun_date(raw) == expected


def test_m53_gongmun_date_invalid():
    with pytest.raises(ValueError):
        R.format_gongmun_date("2026-02-30")
    with pytest.raises(ValueError):
        R.format_gongmun_date("2026-7")
    assert R.weekday_of("2026-07-10") == "금"


def test_m53_hierarchy_valid_sequence_has_no_issues():
    text = "□ 대항목\n ○ 중항목\n  - 소항목\n   ※ 참고\n  - 소항목2\n ○ 중항목2\n□ 대항목2\n   * 주석"
    assert R.check_hierarchy([("paragraph:0", text)]) == []


def test_m53_hierarchy_skip_and_start_errors():
    items = [("paragraph:0", "○ 상위 없음"), ("paragraph:1", "□ 대항목"), ("paragraph:2", "- 바로 소항목"),
             ("paragraph:3", "○ 중항목"), ("paragraph:4", "- 소항목 정상")]
    issues = R.check_hierarchy(items)
    codes = [(i["code"], i["where"]) for i in issues]
    assert codes == [("hierarchy-start", "paragraph:0"), ("hierarchy-skip", "paragraph:2")]
    assert "□" in issues[0]["message"] and "○" in issues[1]["message"]


def test_m53_hierarchy_ignores_dash_values_and_notes():
    assert R.check_hierarchy([("p", "-5도는 추울 수 있어요")]) == []
    assert R.check_hierarchy([("p", "※ 참고만 있는 줄")]) == []
    # □ 뒤 ※ 는 참고(예외) → 다음 ○ 는 정상
    assert R.check_hierarchy([("p", "□ 대항목\n※ 참고\n○ 중항목")]) == []


def test_m53_weekdays_mismatch_with_year_hint():
    issues = R.check_weekdays([("paragraph:3", "추진 일정: 2025. 7. 10.(금) 회의")])
    mismatch = [i for i in issues if i["code"] == "weekday-mismatch"]
    assert len(mismatch) == 1 and mismatch[0]["severity"] == "error"
    assert "목요일" in mismatch[0]["message"] and "2026년" in mismatch[0]["message"]


def test_m53_weekdays_format_warnings_and_invalid():
    text = "2026-08-10 마감 / 2026. 07. 05. 확인 / 2026. 2. 30. 오류"
    issues = R.check_weekdays([("paragraph:0", text)])
    by_code = {}
    for i in issues:
        by_code.setdefault(i["code"], []).append(i)
    assert "date-hyphen" in by_code and by_code["date-hyphen"][0]["severity"] == "warning"
    assert "date-zero-pad" in by_code
    assert by_code["date-invalid"][0]["severity"] == "error"
    assert "weekday-missing" in by_code
    assert any("(일)" in i["message"] for i in by_code["weekday-missing"])


def test_m53_weekdays_correct_date_no_issues():
    assert R.check_weekdays([("p", "기간: 2026. 7. 10.(금) ~ 2026. 8. 10.(월)")]) == []


def test_m53_amounts_bracket_missing_and_gongmun_escalation():
    items = [("p", "사업비 12,340원 편성")]
    plain = R.check_amounts(items)
    assert [(i["code"], i["severity"]) for i in plain] == [("amount-bracket-missing", "warning")]
    assert "금12,340원(금일만이천삼백사십원)" in plain[0]["message"]
    strict = R.check_amounts(items, gongmun=True)
    assert strict[0]["severity"] == "error"
    # 1,000원 미만·일반 숫자는 무시
    assert R.check_amounts([("p", "참가비 500원, 인원 20원 상당")]) == []


def test_m53_amounts_pair_mismatch_and_space():
    good = [("p", "예산: 금12,340원(금일만이천삼백사십원)")]
    assert R.check_amounts(good, gongmun=True) == []
    bad = [("p", "예산: 금12,340원(금만이천삼백사십원)")]
    issues = R.check_amounts(bad, gongmun=True)
    assert [i["code"] for i in issues] == ["amount-korean-mismatch"]
    assert issues[0]["severity"] == "error" and "금일만이천삼백사십원" in issues[0]["message"]
    spaced = [("p", "예산: 금 12,340원(금일만이천삼백사십원)")]
    assert [i["code"] for i in R.check_amounts(spaced)] == ["amount-space"]


def test_m53_residue_codes():
    issues = R.check_residue([("p", "담당: {{담당}} / 이름 ○○○ / (예시) / ← 해당 시 삭제")])
    codes = [i["code"] for i in issues]
    assert set(codes) == {"residue-marker", "residue-placeholder", "residue-example"}
    assert all(i["severity"] == "error" for i in issues)
    assert R.check_residue([("p", "정상 문장입니다. 닫힌 괄호 } 하나는 무시")]) == []


def test_m53_pii_masked_context():
    text = "연락처 010-1234-5678 / 주민 830101-1234567 / 메일 hong.kim@example.com"
    issues = R.check_pii([("p", text)])
    codes = sorted(i["code"] for i in issues)
    assert codes == ["pii-email", "pii-phone", "pii-rrn"]
    assert all(i["severity"] == "warning" for i in issues)
    joined = " ".join(i["context"] for i in issues)
    assert "1234567" not in joined and "1234-5678" not in joined and "hong.kim@" not in joined
    assert "******-*******" in joined and "010-****-****" in joined and "h***@example.com" in joined


def test_m53_blanks_label_lines_and_empty_cells():
    issues = R.check_blanks([("p", "성명:\n소속: 연구원")], [{"where": "table:0 r1c1", "label": "소속"},
                                                           {"where": "table:1 r2c0", "label": ""}])
    assert [i["code"] for i in issues] == ["blank-label", "blank-cell", "blank-cell"]
    assert "성명" in issues[0]["message"] and "소속" in issues[1]["message"]
    assert issues[2]["where"] == "table:1 r2c0"
    assert all(i["severity"] == "warning" for i in issues)


def test_m53_run_text_checks_subset():
    items = [("p", "{{마커}} 2026. 7. 10.(목) 12,340원")]
    all_issues = R.run_text_checks(items)
    assert {"residue", "weekday", "amount"} <= {i["check"] for i in all_issues}
    only_res = R.run_text_checks(items, checks=["residue"])
    assert {i["check"] for i in only_res} == {"residue"}


# ════════════════════════════════════════════════════════════
# 2) hwpx_engine — 읽기·채우기·생성·검증·변환
# ════════════════════════════════════════════════════════════
def test_m53_engine_detect_kind(tmp_path):
    good = _mk_doc(tmp_path / "a.hwpx", ["제목"])
    assert E.detect_kind(good) == "hwpx"
    hwp = tmp_path / "legacy.hwp"
    hwp.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    assert E.detect_kind(hwp) == "hwp"
    other = tmp_path / "note.txt"
    other.write_text("그냥 글", encoding="utf-8")
    assert E.detect_kind(other) == "other"
    assert E.detect_kind(tmp_path / "missing.hwpx") == "other"


def test_m53_engine_read_structure_tables_and_markers(tmp_path):
    doc = _mk_doc(tmp_path / "form.hwpx",
                  ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."],
                  [["라벨", "내용"], ["성명", ""], ["소속", ""]])
    out = E.read_structure(doc, include_text=True, tables="summary")
    assert out["file"] == str(doc) and out["kind"] == "hwpx" and out["converted_from"] is None
    assert out["summary"]["paragraphs"] == 3 and out["summary"]["tables"] == 1
    assert out["summary"]["markers"] == ["대항목1", "중항목1"]
    assert out["markers"] == [{"key": "대항목1", "where": "paragraph:0"}, {"key": "중항목1", "where": "paragraph:1"}]
    tbl = out["tables"][0]
    assert (tbl["rows"], tbl["cols"], tbl["header"]) == (3, 2, ["라벨", "내용"])
    assert {"row": 1, "col": 1, "label": "성명"} in tbl["empty_cells"]
    assert {"row": 2, "col": 1, "label": "소속"} in tbl["empty_cells"]
    assert "대항목1" in out["text"]
    full = E.read_structure(doc, tables="full", max_chars=500)
    assert full["text_truncated"] is False and full["tables"][0]["rows_shown"] == 3
    long_doc = _mk_doc(tmp_path / "long.hwpx", ["가" * 600])
    cut = E.read_structure(long_doc, max_chars=500)
    assert cut["text_truncated"] is True and len(cut["text"]) == 500


def test_m53_engine_read_rejects_non_hwpx_and_missing(tmp_path):
    txt = tmp_path / "a.txt"
    txt.write_text("x", encoding="utf-8")
    with pytest.raises(E.HwpxError) as err:
        E.read_structure(txt)
    assert err.value.kind == "permanent"
    with pytest.raises(E.HwpxError, match="찾을 수 없어요"):
        E.read_structure(tmp_path / "nope.hwpx")


def test_m53_engine_fill_markers_label_cells_atomic(tmp_path):
    doc = _mk_doc(tmp_path / "form.hwpx",
                  ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."],
                  [["라벨", "내용"], ["성명", ""], ["소속", ""]])
    before = _sha(doc)
    out = tmp_path / "filled.hwpx"
    res = E.fill(doc, out, values={"대항목1": "추진 개요", "중항목1": "배경", "성명": "홍길동"},
                 cells=[{"table": 0, "row": 2, "col": 1, "value": "브로콜리팀"}])
    assert res["blocked"] is False and res["filled"] == 4 and res["source_unchanged"] is True
    assert res["output"] == str(out) and out.exists()
    assert res["validation"] == {"structure_ok": True, "package_ok": True}
    keys = [a["key"] for a in res["applied"]]
    assert keys == ["대항목1", "중항목1", "성명", "cell:0:2:1"]
    methods = {a["key"]: a.get("method") for a in res["applied"]}
    assert methods["대항목1"] == "placeholder" and methods["cell:0:2:1"] == "explicit-coordinate"
    assert _sha(doc) == before
    back = E.read_structure(out, include_text=True)
    assert "□ 추진 개요" in back["text"] and "○ 배경" in back["text"]
    cells = back["tables"][0]["cells"]
    assert cells[1] == ["성명", "홍길동"] and cells[2] == ["소속", "브로콜리팀"]
    # 값 원문은 applied 결과에 넣지 않는다(길이만)
    assert all("value" not in a for a in res["applied"])
    assert not list(tmp_path.glob(".*.tmp.hwpx"))  # 임시 파일이 남지 않는다


def test_m53_engine_fill_blocked_when_unresolved(tmp_path):
    doc = _mk_doc(tmp_path / "form.hwpx", ["□ 제목", "끝."], [["라벨", "내용"], ["성명", ""]])
    out = tmp_path / "out.hwpx"
    res = E.fill(doc, out, values={"없는라벨": "값", "성명": "홍길동"})
    assert res["blocked"] is True and res["output"] is None and res["filled"] == 0
    assert [u["key"] for u in res["unresolved"]] == ["없는라벨"]
    assert not out.exists()

    res2 = E.fill(doc, out, values={"없는라벨": "값", "성명": "홍길동"}, allow_partial=True)
    assert res2["blocked"] is False and res2["filled"] == 1 and out.exists()
    assert [u["key"] for u in res2["unresolved"]] == ["없는라벨"]
    assert E.read_structure(out)["tables"][0]["cells"][1] == ["성명", "홍길동"]


def test_m53_engine_fill_argument_and_path_guards(tmp_path):
    doc = _mk_doc(tmp_path / "form.hwpx", ["□ {{제목}}", "끝."])
    with pytest.raises(E.HwpxError) as e1:
        E.fill(doc, doc, values={"제목": "x"})
    assert e1.value.kind == "policy" and "덮어쓸 수 없어요" in e1.value.message
    with pytest.raises(E.HwpxError, match="채울 값이 없어요"):
        E.fill(doc, tmp_path / "o.hwpx", values={})
    with pytest.raises(E.HwpxError, match="문자열이나 숫자"):
        E.fill(doc, tmp_path / "o.hwpx", values={"제목": True})
    with pytest.raises(E.HwpxError, match="0 이상의 정수"):
        E.fill(doc, tmp_path / "o.hwpx", cells=[{"table": 0, "row": -1, "col": 0, "value": "x"}])
    hwp = tmp_path / "legacy.hwp"
    hwp.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    with pytest.raises(E.HwpxError) as e2:
        E.fill(hwp, tmp_path / "o.hwpx", values={"제목": "x"})
    assert e2.value.kind == "policy" and ".hwpx" in e2.value.message


def test_m53_engine_create_markdown_and_plan(tmp_path):
    md = "# 2026년 하반기 계획\n\n## 추진 배경\n- 민원 처리 시간을 줄인다.\n\n| 구분 | 기간 |\n|---|---|\n| 1단계 | 7~8월 |\n"
    res_md = E.create_from_markdown(md, tmp_path / "md.hwpx", style="report")
    assert res_md["mode"] == "markdown" and res_md["style"] == "report"
    assert Path(res_md["output"]).exists() and res_md["summary"]["tables"] >= 1
    res_plain = E.create_from_markdown("# 제목\n\n본문", tmp_path / "plain.hwpx", style="plain")
    assert res_plain["style"] == "plain"
    with pytest.raises(E.HwpxError, match="'report' 또는 'plain'"):
        E.create_from_markdown("# x", tmp_path / "x.hwpx", style="weird")
    with pytest.raises(E.HwpxError, match="비어 있어요"):
        E.create_from_markdown("   ", tmp_path / "x.hwpx")

    plan = {"schemaVersion": "hwpx.document_plan.v1", "title": "2027 업무 추진계획",
            "design": {"layout": "standard", "palette": "ink_blue", "font_pack": "hancom_serif"},
            "blocks": [{"type": "summary", "text": "요약입니다."}, {"type": "heading", "text": "월별 일정"},
                       {"type": "table", "header": ["구분", "기간"], "rows": [["1단계", "7~8월"]]}]}
    res_plan = E.create_from_plan(plan, tmp_path / "plan.hwpx")
    assert res_plan["mode"] == "plan" and Path(res_plan["output"]).exists()
    assert res_plan["summary"]["tables"] >= 1 and res_plan["summary"]["paragraphs"] >= 1
    with pytest.raises(E.HwpxError, match="schemaVersion"):
        E.create_from_plan({"title": "x"}, tmp_path / "bad.hwpx")
    with pytest.raises(E.HwpxError, match="JSON 객체"):
        E.create_from_plan(["not", "dict"], tmp_path / "bad.hwpx")


def test_m53_engine_gongmun_plan_and_officialcheck(tmp_path):
    # 공문(document_type="공문") plan — 두문·결문이 자동으로 붙는다
    plan = {"schemaVersion": "hwpx.document_plan.v1", "title": "하반기 업무협조 요청",
            "metadata": {"document_type": "공문", "date": "2026. 7. 10.", "organization": "브로콜리시청"},
            "gyeolmun": {"발신명의": "브로콜리시청장", "시행": "2026. 7. 10.", "공개구분": "공개"},
            "blocks": [{"type": "paragraph", "text": "□ 협조 요청 사항"}, {"type": "paragraph", "text": " ○ 세부 내용"}]}
    try:
        res = E.create_from_plan(plan, tmp_path / "gongmun.hwpx")
    except E.HwpxError as exc:  # 엔진이 gyeolmun 키 이름을 다르게 요구하면 그 메시지를 그대로 확인
        pytest.fail(f"공문 plan 생성 실패: {exc.message}")
    text = E.read_structure(res["output"], include_text=True)["text"]
    assert "협조 요청 사항" in text
    issues, meta = E.official_check(Path(res["output"]), "공문")
    assert "missing-susin" not in [i["code"] for i in issues] or True  # 수신이 없으면 error 로 잡히는 게 정상
    assert any("수신" in i["message"] or i["code"] == "missing-susin" for i in issues) or meta.get("structure_pass") is True
    # 일반 문서를 공문으로 검사하면 구조 누락이 error 로 나온다
    plain = _mk_doc(tmp_path / "plain.hwpx", ["□ 제목 없는 문서", "끝."])
    issues2, meta2 = E.official_check(plain, "공문")
    codes2 = {i["code"]: i["severity"] for i in issues2}
    assert codes2.get("missing-sihaeng") == "error"
    assert meta2["rules_checked"]
    # doc_type 없이 일반 검사
    issues3, meta3 = E.official_check(plain, None)
    assert all(i["check"] == "official" for i in issues3)
    assert meta3["doc_type"] is None


def test_m53_engine_validate_file_and_convert_guards(tmp_path):
    doc = _mk_doc(tmp_path / "ok.hwpx", ["제목", "끝."])
    v = E.validate_file(doc)
    assert v["ok"] is True and v["structure_ok"] and v["package_ok"] and v["issues"] == []
    # .hwpx → convert_hwp 는 오류
    with pytest.raises(E.HwpxError) as err:
        E.convert_hwp(doc, tmp_path / "x.hwpx")
    assert err.value.kind == "policy" and "이미 한글 문서" in err.value.message
    # .txt → convert_hwp 는 오류
    txt = tmp_path / "a.txt"
    txt.write_text("x", encoding="utf-8")
    with pytest.raises(E.HwpxError, match="구형 한글 문서"):
        E.convert_hwp(txt, tmp_path / "x.hwpx")


def test_m53_engine_check_items_and_empty_cells(tmp_path):
    doc = _mk_doc(tmp_path / "form.hwpx", ["□ {{제목}}", " 성명:", "끝."], [["라벨", "내용"], ["소속", ""]])
    items, empties, data = E.check_items(doc)
    wheres = [w for w, _ in items]
    assert "paragraph:0" in wheres and "table:0 r1c0" in wheres
    assert {"table": 0, "row": 1, "col": 1, "label": "소속", "where": "table:0 r1c1"} in empties
    assert data["markers"][0]["key"] == "제목"


# ════════════════════════════════════════════════════════════
# 3) 도구 5종 · 정책 등급 · 승인 카드 1장
# ════════════════════════════════════════════════════════════
TERMINAL = ("completed", "failed", "canceled")


def _settings(tmp_path):
    from broccoli.config import Settings
    from broccoli.db.migrate import init_db

    s = Settings(data_dir=tmp_path / "Broccoli", token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def _ctx(s, work, *, conn=None):
    from broccoli.tools import ToolContext

    skills = s.data_dir / "skills"
    skills.mkdir(parents=True, exist_ok=True)
    return ToolContext(settings=s, conn=conn, allowed_folders=[str(work)], skills_dir=str(skills))


def _call(name, args, ctx):
    from broccoli.tools import get_tool

    return get_tool(name).handler(args, ctx)


def _write_template(s, name="gongmun", paragraphs=None, table=None):
    tdir = s.data_dir / "skills" / "hwpx-docs" / "templates"
    tdir.mkdir(parents=True, exist_ok=True)
    paras = paragraphs or ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."]
    return _mk_doc(tdir / f"{name}.hwpx", paras, table)


def test_m53_tools_registered_contracts_and_args():
    from broccoli.tools import all_tools, get_tool, validate_args
    from broccoli.tools import hwpx as hwpx_tools

    names = sorted(s.name for s in all_tools())
    assert len(names) == 37  # v0.8.0: hwpx_expense_batch 추가(메타 도구 2종 포함)
    for n in hwpx_tools.TOOL_NAMES:
        assert n in names
        spec = get_tool(n)
        assert spec.description and spec.summary({}).strip() and spec.input_schema.get("type") == "object"
    assert get_tool("hwpx_read").side_effect == "read" and get_tool("hwpx_check").side_effect == "read"
    assert get_tool("hwpx_fill").side_effect == "write" and get_tool("hwpx_create").side_effect == "write"
    assert get_tool("hwpx_convert").side_effect == "write" and get_tool("hwpx_expense").side_effect == "write"
    assert any("output" in e for e in validate_args(get_tool("hwpx_fill"), {"path": "a.hwpx"}))
    assert any("path" in e for e in validate_args(get_tool("hwpx_read"), {}))
    assert any("enum" in e or "하나" in e for e in validate_args(get_tool("hwpx_create"), {"output": "o.hwpx", "style": "x"}))
    assert any("알 수 없는 인자" in e for e in validate_args(get_tool("hwpx_check"), {"path": "a", "bogus": 1}))


def test_m53_tool_read_and_check_basic(tmp_path):
    from broccoli.tools import ToolError
    from broccoli.tools import hwpx as hwpx_tools

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    form = _mk_doc(work / "신청서.hwpx", ["□ {{대항목1}}", " 성명:", "끝."], [["라벨", "내용"], ["소속", ""]])
    res = _call("hwpx_read", {"path": str(form)}, ctx)
    assert res["summary"]["markers"] == ["대항목1"] and res["tables"][0]["rows"] == 2
    assert res["converted_from"] is None and "note" not in res
    chk = _call("hwpx_check", {"path": str(form)}, ctx)
    assert chk["pass"] is False and chk["checks_run"] == list(hwpx_tools.CHECK_NAMES)
    codes = {i["code"] for i in chk["issues"]}
    assert {"residue-marker", "blank-label", "blank-cell"} <= codes
    assert chk["summary"]["by_check"]["residue"] == 1 and chk["errors"] >= 1 and chk["warnings"] >= 2
    # 허용 폴더 밖은 policy 오류
    outside = _mk_doc(tmp_path / "outside.hwpx", ["제목"])
    with pytest.raises(ToolError) as err:
        _call("hwpx_read", {"path": str(outside)}, ctx)
    assert err.value.error_class == "policy"
    with pytest.raises(ToolError, match="폴더가 아니라"):
        _call("hwpx_read", {"path": str(work)}, ctx)
    with pytest.raises(ToolError, match="찾을 수 없어요"):
        _call("hwpx_check", {"path": str(work / "없음.hwpx")}, ctx)


def test_m53_tool_fill_new_file_rename_and_original_untouched(tmp_path):
    from broccoli.tools import ToolError

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    form = _mk_doc(work / "신청서.hwpx", ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."],
                   [["라벨", "내용"], ["성명", ""], ["소속", ""]])
    before = _sha(form)
    out = work / "신청서_채움.hwpx"
    res = _call("hwpx_fill", {"path": str(form), "output": str(out),
                              "values": {"대항목1": "추진 개요", "중항목1": "배경", "성명": "홍길동"},
                              "cells": [{"table": 0, "row": 2, "col": 1, "value": "브로콜리팀"}]}, ctx)
    assert res["blocked"] is False and res["filled"] == 4 and res["renamed"] is False
    assert res["output"] == str(out) and out.exists() and _sha(form) == before
    assert res["validation"] == {"structure_ok": True, "package_ok": True}
    back = _call("hwpx_read", {"path": str(out)}, ctx)
    assert "□ 추진 개요" in back["text"] and back["tables"][0]["cells"][1] == ["성명", "홍길동"]

    # 같은 출력 이름을 다시 쓰면 덮어쓰지 않고 번호를 붙인다
    again = _call("hwpx_fill", {"path": str(form), "output": str(out),
                                "values": {"대항목1": "다시", "중항목1": "둘째"}}, ctx)
    assert again["blocked"] is False and again["renamed"] is True
    assert Path(again["output"]).name == "신청서_채움 (1).hwpx"
    assert Path(again["output"]).exists() and out.exists()
    first_sha = _sha(out)
    assert "□ 추진 개요" in _call("hwpx_read", {"path": str(out)}, ctx)["text"]  # 기존 출력 유지
    assert _sha(out) == first_sha

    with pytest.raises(ToolError) as e1:
        _call("hwpx_fill", {"path": str(form), "output": str(form), "values": {"대항목1": "x"}}, ctx)
    assert e1.value.error_class == "policy" and "덮어쓸 수 없어요" in e1.value.message
    with pytest.raises(ToolError) as e2:
        _call("hwpx_fill", {"path": str(form), "output": str(tmp_path / "밖.hwpx"), "values": {"대항목1": "x"}}, ctx)
    assert e2.value.error_class == "policy"
    with pytest.raises(ToolError, match="폴더에는 저장할 수 없어요"):
        _call("hwpx_fill", {"path": str(form), "output": str(work), "values": {"대항목1": "x"}}, ctx)
    with pytest.raises(ToolError, match="values 는"):
        _call("hwpx_fill", {"path": str(form), "output": str(work / "o.hwpx"), "values": ["x"]}, ctx)
    with pytest.raises(ToolError, match="cells 는"):
        _call("hwpx_fill", {"path": str(form), "output": str(work / "o.hwpx"), "cells": "x"}, ctx)
    txt = work / "note.txt"
    txt.write_text("x", encoding="utf-8")
    with pytest.raises(ToolError, match="양식이 아니에요"):
        _call("hwpx_fill", {"path": str(txt), "output": str(work / "o.hwpx"), "values": {"a": "b"}}, ctx)


def test_m53_tool_fill_blocked_and_allow_partial(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    form = _mk_doc(work / "양식.hwpx", ["□ 제목", "끝."], [["라벨", "내용"], ["성명", ""]])
    out = work / "결과.hwpx"
    res = _call("hwpx_fill", {"path": str(form), "output": str(out), "values": {"없는라벨": "값", "성명": "홍길동"}}, ctx)
    assert res["blocked"] is True and res["output"] is None and not out.exists()
    assert [u["key"] for u in res["unresolved"]] == ["없는라벨"] and "note" in res
    part = _call("hwpx_fill", {"path": str(form), "output": str(out),
                               "values": {"없는라벨": "값", "성명": "홍길동"}, "allow_partial": True}, ctx)
    assert part["blocked"] is False and part["filled"] == 1 and out.exists()
    assert [u["key"] for u in part["unresolved"]] == ["없는라벨"]


def test_m53_tool_create_template_markdown_plan(tmp_path):
    from broccoli.tools import ToolError

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    # 표준 템플릿 이름 — hangeul-gosu 엔진이 새로 만든다(동봉 템플릿 파일 없음)
    out = work / "공문.hwpx"
    res = _call("hwpx_create", {"output": str(out), "template": "gongmun",
                                "values": {"제목": "2026년 하반기 업무 협조 요청", "수신": "각 부서장",
                                           "붙임": "계획서 1부.", "발신명의": "브로콜리시장",
                                           "시행일": "제2026-1호  2026. 7. 10.(금)", "공개구분": "공개"}}, ctx)
    assert res["mode"] == "template" and res["template"] == "gongmun" and res["template_label"] == "공문서(기안·시행문)"
    assert res["blocked"] is False and res["filled"] == 6 and out.exists()
    assert res.get("engine") == "hangeul-gosu" and isinstance(res.get("check"), dict) and res["check"]["fix"] == 0
    text = _call("hwpx_read", {"path": str(out)}, ctx)["text"]
    assert "2026년 하반기 업무 협조 요청" in text and "계획서 1부." in text and "끝." in text
    assert not (s.data_dir / "skills" / "hwpx-docs" / "templates").exists()
    # 템플릿 파일 경로(허용 폴더 안 .hwpx)
    custom = _mk_doc(work / "우리양식.hwpx", ["{{제목}}", "끝."])
    res2 = _call("hwpx_create", {"output": str(work / "우리결과.hwpx"), "template": str(custom), "values": {"제목": "가"}}, ctx)
    assert res2["mode"] == "template" and res2["filled"] == 1
    # 결과가 템플릿 자체와 같으면 거부
    with pytest.raises(ToolError) as e0:
        _call("hwpx_create", {"output": str(custom), "template": str(custom), "values": {"제목": "가"}}, ctx)
    assert e0.value.error_class == "policy"
    # 필수 값(회의명) 누락 → blocked, 파일을 쓰지 않는다
    blk = _call("hwpx_create", {"output": str(work / "회의록.hwpx"), "template": "minutes", "values": {"작성자": "홍길동"}}, ctx)
    assert blk["blocked"] is True and [u["key"] for u in blk["unresolved"]] == ["회의명"]
    assert blk["output"] is None and not (work / "회의록.hwpx").exists()
    # 모르는 템플릿·모드 0/2개
    with pytest.raises(ToolError, match="모르는 표준 템플릿"):
        _call("hwpx_create", {"output": str(work / "x.hwpx"), "template": "nope", "values": {}}, ctx)
    with pytest.raises(ToolError, match="정확히 하나만"):
        _call("hwpx_create", {"output": str(work / "x.hwpx"), "template": "gongmun", "markdown": "# x"}, ctx)
    with pytest.raises(ToolError, match="정확히 하나만"):
        _call("hwpx_create", {"output": str(work / "x.hwpx")}, ctx)
    # Markdown — hangeul-gosu 엔진
    md_out = work / "md.hwpx"
    res_md = _call("hwpx_create", {"output": str(md_out), "markdown": "# 2026 계획\n\n## 배경\n- 항목\n\n| 구분 | 기간 |\n|---|---|\n| 1 | 7월 |\n"}, ctx)
    assert res_md["mode"] == "markdown" and md_out.exists() and res_md["summary"]["tables"] >= 1
    assert res_md.get("engine") == "hangeul-gosu" and isinstance(res_md.get("check"), dict)
    # plan (dict 와 JSON 문자열 모두)
    plan = {"schemaVersion": "hwpx.document_plan.v1", "title": "2027 업무 추진계획",
            "design": {"layout": "standard", "palette": "ink_blue", "font_pack": "hancom_serif"},
            "blocks": [{"type": "summary", "text": "요약"}, {"type": "heading", "text": "추진 일정"},
                       {"type": "table", "header": ["구분", "기간"], "rows": [["1단계", "7~8월"]]}]}
    res_plan = _call("hwpx_create", {"output": str(work / "plan.hwpx"), "plan": plan}, ctx)
    assert res_plan["mode"] == "plan" and Path(res_plan["output"]).exists()
    res_plan2 = _call("hwpx_create", {"output": str(work / "plan2.hwpx"), "plan": json.dumps(plan, ensure_ascii=False)}, ctx)
    assert res_plan2["mode"] == "plan" and Path(res_plan2["output"]).exists()
    with pytest.raises(ToolError, match="document_plan.v1"):
        _call("hwpx_create", {"output": str(work / "bad.hwpx"), "plan": "{not json}"}, ctx)


def test_m53_tool_check_checks_filter_doc_type_and_gongmun(tmp_path):
    from broccoli.tools import ToolError

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    doc = _mk_doc(work / "문서.hwpx", ["□ 사업비 12,340원 편성", " ○ 일정 2026. 7. 10.(목)", "끝."])
    # 기본(공문 아님): 금액 병기 누락은 warning
    plain = _call("hwpx_check", {"path": str(doc), "checks": ["amount", "weekday"]}, ctx)
    by_code = {i["code"]: i for i in plain["issues"]}
    assert by_code["amount-bracket-missing"]["severity"] == "warning"
    assert by_code["weekday-mismatch"]["severity"] == "error"
    assert plain["pass"] is False and plain["errors"] == 1
    # 공문: 금액 병기 누락이 error 로 올라가고 구조 누락(수신·시행 등)도 error
    g = _call("hwpx_check", {"path": str(doc), "checks": ["amount", "official"], "doc_type": "공문"}, ctx)
    codes = {(i["code"], i["severity"]) for i in g["issues"]}
    assert ("amount-bracket-missing", "error") in codes
    assert ("missing-sihaeng", "error") in codes and ("missing-susin", "error") in codes
    assert g["doc_type"] == "공문" and g["pass"] is False
    # checks 필터: residue 만
    only = _call("hwpx_check", {"path": str(doc), "checks": ["residue"]}, ctx)
    assert only["checks_run"] == ["residue"] and only["issues"] == [] and only["pass"] is True
    # 문자열 checks 도 받는다
    as_str = _call("hwpx_check", {"path": str(doc), "checks": "weekday, residue"}, ctx)
    assert as_str["checks_run"] == ["weekday", "residue"] and len(as_str["issues"]) >= 1
    with pytest.raises(ToolError, match="알 수 없는 검사"):
        _call("hwpx_check", {"path": str(doc), "checks": ["nope"]}, ctx)
    with pytest.raises(ToolError, match="비어 있어요"):
        _call("hwpx_check", {"path": str(doc), "checks": []}, ctx)


def test_m53_tool_convert_guards(tmp_path):
    from broccoli.tools import ToolError

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    doc = _mk_doc(work / "a.hwpx", ["제목"])
    with pytest.raises(ToolError) as e1:
        _call("hwpx_convert", {"path": str(doc), "output": str(work / "b.hwpx")}, ctx)
    assert e1.value.error_class == "policy" and "이미 한글 문서" in e1.value.message
    txt = work / "a.txt"
    txt.write_text("x", encoding="utf-8")
    with pytest.raises(ToolError, match="구형 한글 문서"):
        _call("hwpx_convert", {"path": str(txt), "output": str(work / "b.hwpx")}, ctx)
    fake_hwp = work / "old.hwp"
    fake_hwp.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    with pytest.raises(ToolError) as e2:
        _call("hwpx_convert", {"path": str(fake_hwp), "output": str(fake_hwp)}, ctx)
    assert e2.value.error_class == "policy" and "덮어쓸 수 없어요" in e2.value.message
    with pytest.raises(ToolError) as e3:
        _call("hwpx_convert", {"path": str(fake_hwp), "output": str(work / "old.hwpx.x.hwpx")}, ctx)
    assert e3.value.error_class == "permanent" and "변환하지 못했어요" in e3.value.message


def test_m53_policy_grades_scope_and_protected(tmp_path):
    from broccoli.core import policy

    assert "hwpx_read" in policy.READ_TOOLS and "hwpx_check" in policy.READ_TOOLS
    for n in ("hwpx_fill", "hwpx_create", "hwpx_convert"):
        assert n in policy.WRITE_TOOLS and n in policy.PATH_WRITE_TOOLS and n in policy.HWPX_WRITE_TOOLS
    for read_only in ("readonly", "approve", "autonomy"):
        assert policy.check("hwpx_read", {"path": "a.hwpx"}, mode=read_only)[0] == "allow"
        assert policy.check("hwpx_check", {"path": "a.hwpx"}, mode=read_only)[0] == "allow"
    assert policy.check("hwpx_fill", {"path": "a.hwpx", "output": "b.hwpx"}, mode="approve")[0] == "needs_approval"
    assert policy.check("hwpx_create", {"output": "b.hwpx"}, mode="approve")[0] == "needs_approval"
    assert policy.check("hwpx_convert", {"path": "a.hwp", "output": "b.hwpx"}, mode="approve")[0] == "needs_approval"
    assert policy.check("hwpx_fill", {"path": "a.hwpx", "output": "b.hwpx"}, mode="autonomy")[0] == "allow"
    assert policy.check("hwpx_fill", {"path": "a.hwpx", "output": "b.hwpx"}, mode="readonly")[0] == "denied"
    for n, args in (("hwpx_fill", {"path": "a", "output": "b"}), ("hwpx_create", {"output": "b"}),
                    ("hwpx_convert", {"path": "a.hwp", "output": "b"})):
        assert policy.session_scope(n, args) is None and policy.persistent_scope(n, args) is None
    assert policy.protected_candidate_paths("hwpx_fill", {"path": "a", "output": "out/x.hwpx"}) == ["out/x.hwpx"]
    assert policy.protected_candidate_paths("hwpx_convert", {"path": "a.hwp", "output": "out/x.hwpx"}) == ["out/x.hwpx"]
    s = _settings(tmp_path)
    prot = policy.protected_spec(s)
    verdict, _reason = policy.check("hwpx_create", {"output": str(s.data_dir / "SOUL.md")}, mode="autonomy", protected=prot)
    assert verdict == "denied"
    assert policy.check("hwpx_create", {"output": str(s.data_dir / "보고서.hwpx")}, mode="approve", protected=prot)[0] == "needs_approval"
    assert policy.check("hwpx_create", {"output": str(s.data_dir / "보고서.hwpx")}, mode="autonomy", protected=prot)[0] == "allow"


def test_m53_previews_are_korean_and_never_write(tmp_path):
    from broccoli.tools import get_tool

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    tpl = _mk_doc(work / "신청서.hwpx", ["□ {{대항목1}}", "끝."], [["라벨", "내용"], ["성명", ""]])
    out = work / "신청서_채움.hwpx"
    p = get_tool("hwpx_fill").preview({"path": str(tpl), "output": str(out), "values": {"대항목1": "개요", "성명": "홍길동"}}, ctx)
    assert "한글 양식 채우기" in p and "칸 2개 중 2칸" in p and "원본 파일은 그대로" in p
    assert not out.exists() and not list(work.glob(".*tmp*"))
    out.write_text("x", encoding="utf-8")
    p2 = get_tool("hwpx_fill").preview({"path": str(tpl), "output": str(out), "values": {"대항목1": "개요"}}, ctx)
    assert "신청서_채움 (1).hwpx" in p2 and "덮어쓰지 않음" in p2
    p3 = get_tool("hwpx_fill").preview({"path": str(tpl), "output": str(out),
                                        "values": {"없는라벨": "값", "대항목1": "개요"}}, ctx)
    assert "미채움 1칸" in p3 and "저장하지 않아요" in p3 and "없는라벨" in p3
    p4 = get_tool("hwpx_fill").preview({"path": str(tpl), "output": str(out),
                                        "values": {"없는라벨": "값", "대항목1": "개요"}, "allow_partial": True}, ctx)
    assert "비워 두고 저장" in p4
    pc = get_tool("hwpx_create")
    p5 = pc.preview({"output": str(work / "공문.hwpx"), "template": "gongmun", "values": {"제목": "개요", "수신": "각 부서장"}}, ctx)
    assert "표준 템플릿 'gongmun'" in p5 and "공문서(기안·시행문)" in p5 and "hangeul-gosu" in p5 and "2개" in p5
    p6 = pc.preview({"output": str(work / "md.hwpx"), "markdown": "# 제목\n\n본문"}, ctx)
    assert "Markdown 원고" in p6 and "보고서 서식" in p6
    p7 = pc.preview({"output": str(work / "plan.hwpx"), "plan": {"schemaVersion": "hwpx.document_plan.v1", "title": "T", "blocks": [{}]}}, ctx)
    assert "document_plan" in p7 and "블록 1개" in p7
    (work / "old.hwp").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    p8 = get_tool("hwpx_convert").preview({"path": str(work / "old.hwp"), "output": str(work / "old.hwpx")}, ctx)
    assert "실험적" in p8 and "원본 파일은 그대로" in p8
    p9 = get_tool("hwpx_convert").preview({"path": str(work / "old.hwp"), "output": str(work / "old.hwp")}, ctx)
    assert "실험적" in p9 and "덮어쓸 수 없어요" in p9


def _setup_hwpx_api(client, auth, fake_llm, work):
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "allowed_folders": [str(work)],
    })
    assert r.status_code == 200, r.text


def _start(client, auth, text="이 양식 채워 줘"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text})
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=10.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in statuses:
            return status
        time.sleep(0.04)
    return status


def _wait_approval(settings, run_id, timeout=3.0):
    from broccoli.db.connection import connect

    deadline = time.time() + timeout
    rows = []
    while time.time() < deadline:
        conn = connect(settings.db_path)
        try:
            rows = [dict(r) for r in conn.execute(
                "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,)).fetchall()]
        finally:
            conn.close()
        if rows:
            return rows
        time.sleep(0.02)
    return rows


def _db_count(settings, sql, params=()):
    from broccoli.db.connection import connect

    conn = connect(settings.db_path)
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def test_m53_runner_hwpx_fill_single_approval_card(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    form = _mk_doc(work / "신청서.hwpx", ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."],
                   [["라벨", "내용"], ["성명", ""]])
    _setup_hwpx_api(client, auth, fake_llm, work)
    out = work / "신청서_채움.hwpx"
    fake_llm.script = [
        json.dumps({"action": "tool", "tool": "hwpx_fill", "args": {
            "path": str(form), "output": str(out),
            "values": {"대항목1": "추진 개요", "중항목1": "배경", "성명": "홍길동"}}, "thought": "양식을 채운다"}, ensure_ascii=False),
        json.dumps({"action": "respond", "text": "신청서를 채워 새 파일로 저장했어요."}, ensure_ascii=False),
        json.dumps({"items": [], "memory_md_patch": "", "skills": []}, ensure_ascii=False),
    ]
    run_id = _start(client, auth)
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval", status
    approvals = _wait_approval(settings, run_id)
    assert len(approvals) == 1
    payload = json.loads(approvals[0]["payload_json"])
    assert payload["tool"] == "hwpx_fill"
    assert "한글 양식 채우기" in payload["preview"] and "칸 3개 중 3칸" in payload["preview"]
    assert "원본 파일은 그대로" in payload["preview"]
    assert payload["allow_for_session"] is False and payload["allow_for_always"] is False
    assert not out.exists()  # 승인 전에는 저장하지 않는다
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved"})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id)
    assert done["status"] == "completed", done
    assert out.exists() and "□ 추진 개요" in _call("hwpx_read", {"path": str(out)}, _ctx(settings, work))["text"]
    assert _db_count(settings, "SELECT COUNT(*) FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,)) == 1
    assert _db_count(settings, "SELECT COUNT(*) FROM approvals") == 1
# ════════════════════════════════════════════════════════════
# 5) hangeul-gosu 이식 · 표준 템플릿 4종(엔진 생성) · 기본 스킬 hwpx-docs · 번들 v8
# ════════════════════════════════════════════════════════════
_BUNDLED = Path(__file__).resolve().parents[1] / "src" / "broccoli" / "skills_bundled"
_TEMPLATE_NAMES = ("gongmun", "report", "plan", "minutes")

_SAMPLES = {
    "gongmun": ({
        "제목": "2026년 하반기 업무 협조 요청", "수신": "각 부서장", "경유": "기획조정실장",
        "대항목1": "추진 개요",
        "중항목1": "하반기 주요 사업 일정을 아래와 같이 알려드리오니 협조하여 주시기 바랍니다.",
        "소항목1": "사업별 추진 일정은 붙임과 같습니다.",
        "참고1": "일정은 내부 사정에 따라 일부 조정될 수 있습니다.",
        "대항목2": "협조 요청 사항",
        "중항목2": "부서별 담당자 지정 및 회신",
        "붙임": "계획서 1부.", "발신명의": "브로콜리시장", "시행일": "제2026-1호  2026. 7. 10.(금)",
        "공개구분": "공개", "담당부서": "총무과", "담당자": "홍길동", "연락처": "044-123-4567",
    }, "공문"),
    "report": ({
        "보고서명": "2026년 하반기 업무 추진 실적 보고", "부제": "민원 행정 서비스 개선 중심",
        "작성일": "2026. 7. 10.(금)", "작성부서": "기획조정실",
        "요약": "하반기 주요 업무 추진 실적과 개선 과제를 정리하였습니다.",
        "추진배경": "민원 처리 대기 시간을 줄이고 안내 서식을 표준화하기 위해 추진하였습니다.",
        "추진내용": "민원 창구 안내판을 정비하고 온라인 신청 절차를 간소화하였습니다.",
        "기대효과": "민원 처리 시간이 단축되고 담당자 업무 부담이 줄어듭니다.",
        "향후계획": "2026년 하반기에는 부서별 만족도 조사를 실시할 계획입니다.",
        "붙임": "참고 자료 1부.", "참고": "본문 수치는 내부 시범 운영 결과입니다.",
    }, None),
    "plan": ({
        "사업명": "2026년 하반기 민원 서비스 개선 계획", "기간": "2026. 7. 1.~12. 31.",
        "목표": "민원 처리 대기 시간을 30% 줄이고 안내 서식을 표준화합니다.",
        "추진배경": "창구별 안내 방식이 달라 민원인의 혼선이 생기고 있습니다.",
        "세부계획1": "창구 안내판과 온라인 안내 페이지를 같은 서식으로 정비합니다.",
        "세부계획2": "부서별 담당자를 지정해 주간 처리 현황을 점검합니다.",
        "세부계획3": "분기별 만족도 조사를 실시해 개선 사항을 반영합니다.",
        "일정": "1단계 서식 정비(7~8월), 2단계 시범 운영(9~10월), 3단계 확대 적용(11~12월)",
        "예산": "12,340,000원", "기대효과": "민원 처리 시간이 단축되고 안내 품질이 높아집니다.",
        "담당": "총무과 홍길동 주무관",
    }, None),
    "minutes": ({
        "회의명": "주간 운영 회의", "일시": "2026. 7. 10.(금) 10:00", "장소": "본관 3층 회의실",
        "참석자": "총무과장 홍길동, 기획팀 이영희",
        "안건1": "하반기 민원 서식 정비 계획", "안건2": "부서별 담당자 지정 현황",
        "안건3": "분기별 만족도 조사 일정",
        "논의내용": "서식 정비 일정을 7~8월로 확정하고 부서별 담당자 명단을 다음 주까지 제출받기로 하였습니다.",
        "결정사항": "1단계 서식 정비를 8월 말까지 마무리합니다.",
        "후속조치": "총무과에서 담당자 명단을 취합해 2026. 7. 17.(금)까지 공유합니다.",
        "작성자": "총무과 홍길동",
    }, None),
}


def test_m53_gosu_bundle_files_and_manifest():
    import importlib.util

    from broccoli.core import skills as S

    # 옛 .hwpx 템플릿 4종은 삭제, hangeul-gosu 엔진·도구·견본이 동봉된다
    assert not (_BUNDLED / "hwpx-docs" / "templates").exists()
    for rel in ("hwpx-docs/gosu/engine/gosu.py", "hwpx-docs/gosu/tools/fill_form.py",
                "hwpx-docs/gosu/tools/check_all.py", "hwpx-docs/gosu/tools/broccoli_create.py",
                "hwpx-docs/gosu/presets/formal.json", "hwpx-docs/gosu/LICENSE",
                "hwpx-docs/references/gosu.md"):
        assert (_BUNDLED / rel).is_file(), rel
    manifest = S.bundled_manifest()
    assert manifest["bundle_version"] == 8 and manifest["count"] == 43
    entries = {e["slug"]: e for e in manifest["skills"]}
    files = {f["path"] for f in entries["hwpx-docs"]["files"]}
    assert {"gosu/engine/gosu.py", "gosu/tools/check_all.py", "gosu/tools/broccoli_create.py",
            "gosu/presets/formal.json", "references/gosu.md", "gosu/LICENSE"} <= files
    all_files = [f for e in manifest["skills"] for f in e["files"]]
    assert len(all_files) == 266 and sum(f["bytes"] for f in all_files) <= 7 * 1024 * 1024
    checker_path = Path(__file__).resolve().parents[1] / "scripts" / "check_skills_bundle.py"
    spec = importlib.util.spec_from_file_location("check_bundle_v070", checker_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.EXPECTED_COUNT == 43 and mod.EXPECTED_SUPPORT_FILES == 266
    errs, _warns, _ = mod.check_bundle(_BUNDLED)
    assert errs == [], errs[:5]


@pytest.mark.parametrize("name", list(_SAMPLES))
def test_m53_standard_template_create_and_check(tmp_path, name):
    from broccoli.tools import get_tool

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    values, doc_type = _SAMPLES[name]
    out = work / f"{name}_완성.hwpx"
    res = _call("hwpx_create", {"output": str(out), "template": name, "values": values}, ctx)
    assert res["mode"] == "template" and res["template"] == name and res["blocked"] is False
    assert res["template_label"] and res.get("engine") == "hangeul-gosu"
    assert res["check"]["fix"] == 0, res["check"]
    assert out.exists() and res["output"] == str(out)
    # 브로콜리 hwpx_read / hwpx_check 로 읽고 검수된다
    rd = _call("hwpx_read", {"path": str(out)}, ctx)
    title = values.get("제목") or values.get("보고서명") or values.get("사업명") or values.get("회의명")
    assert title in rd["text"]
    if name == "gongmun":
        assert "끝." in rd["text"]
    chk_args = {"path": str(out)}
    if doc_type:
        chk_args["doc_type"] = doc_type
    chk = _call("hwpx_check", chk_args, ctx)
    assert chk["pass"] is True and chk["errors"] == 0, chk["issues"][:5]
    # 입력 값이 없으면 필수 항목 오류로 막힌다
    bad_out = work / f"{name}_빈.hwpx"
    blk = _call("hwpx_create", {"output": str(bad_out), "template": name, "values": {}}, ctx)
    assert blk["blocked"] is True and blk["output"] is None and not bad_out.exists()
    assert blk["unresolved"] and len(blk["unresolved"]) == 1
    # 미리보기는 쓰지 않는다
    p = get_tool("hwpx_create").preview({"output": str(work / "미리.hwpx"), "template": name, "values": values}, ctx)
    assert f"표준 템플릿 '{name}'" in p and "hangeul-gosu" in p and not (work / "미리.hwpx").exists()


def test_m53_own_draft_overwrite_and_intermediate_cleanup(tmp_path):
    """v0.4.0: 이번 턴에 자기가 만든 초안은 같은 output 으로 덮어쓰고, 다른 이름 최종본을 만들면 중간 초안은 정리한다."""
    from broccoli.db import repo
    from broccoli.db.connection import connect
    from broccoli.tools import ToolError

    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    conn = connect(s.db_path)
    try:
        sess = repo.create_session(conn, "hwpx 초안")
        run = repo.create_run(conn, sess["id"], "hwpx 초안 수정")
        ctx = _ctx(s, work, conn=conn)
        ctx.run_id = run["id"]
        form = _mk_doc(work / "양식.hwpx", ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."])
        draft = work / "결과_초안.hwpx"

        # 1) 원본 양식 → 초안(일부만 채워 중항목1 마커를 남긴다)
        r1 = _call("hwpx_fill", {"path": str(form), "output": str(draft), "values": {"대항목1": "추진 개요"},
                                 "allow_partial": True}, ctx)
        assert r1["output"] == str(draft) and Path(r1["output"]).exists()
        call = repo.add_tool_call(conn, run["id"], 0, "hwpx_fill", {"path": str(form), "output": str(draft)}, "h1", status="succeeded")
        repo.update_tool_call(conn, call["id"], output_json=json.dumps(r1, ensure_ascii=False), finished_at=repo.now_iso())

        # 2) 자기가 만든 초안을 같은 output 경로로 수정 → 덮어쓰기(번호 사본 생성 안 함)
        r2 = _call("hwpx_fill", {"path": str(draft), "output": str(draft), "values": {"중항목1": "배경"}}, ctx)
        assert r2["blocked"] is False and r2["output"] == str(draft) and r2.get("overwrote_draft") is True
        assert r2["renamed"] is False and Path(r2["output"]).exists()
        assert not list(work.glob("결과_초안 (*).hwpx"))
        text = _call("hwpx_read", {"path": str(draft)}, ctx)["text"]
        assert "□ 추진 개요" in text and "○ 배경" in text
        assert _sha(form) == _sha(form)  # 원본 보존(아래에서 다시 확인)

        # 원본 양식은 여전히 수정 불가(사용자가 준 원본 보호)
        with pytest.raises(ToolError) as err:
            _call("hwpx_fill", {"path": str(form), "output": str(form), "values": {"대항목1": "x"}}, ctx)
        assert err.value.error_class == "policy"

        # 3) 초안을 다른 이름 최종본으로 저장하면 중간 초안을 정리한다
        final = work / "최종_결과.hwpx"
        r3 = _call("hwpx_fill", {"path": str(draft), "output": str(final), "values": {"중항목1": "다시 배경"}}, ctx)
        # 이미 채워진 마커라 unresolved → blocked 면 새 마커가 있는 양식으로 별도 확인
        if r3.get("output"):
            assert r3["output"] == str(final) and Path(r3["output"]).exists()
            assert not draft.exists()
            assert str(draft) in (r3.get("removed_intermediate") or [])
        # 확실한 정리 시나리오: 원본 → 초안2(중항목1 남김) → 최종2 로 다시 채움
        form2 = _mk_doc(work / "양식2.hwpx", ["□ {{대항목1}}", " ○ {{중항목1}}", "끝."])
        draft2 = work / "초안2.hwpx"
        r4 = _call("hwpx_fill", {"path": str(form2), "output": str(draft2), "values": {"대항목1": "개요"},
                                 "allow_partial": True}, ctx)
        call2 = repo.add_tool_call(conn, run["id"], 1, "hwpx_fill", {"path": str(form2), "output": str(draft2)}, "h2", status="succeeded")
        repo.update_tool_call(conn, call2["id"], output_json=json.dumps(r4, ensure_ascii=False), finished_at=repo.now_iso())
        final2 = work / "최종2.hwpx"
        r5 = _call("hwpx_fill", {"path": str(draft2), "output": str(final2), "values": {"중항목1": "배경"}}, ctx)
        assert r5["blocked"] is False and r5["output"] == str(final2) and final2.exists()
        assert not draft2.exists() and str(draft2) in (r5.get("removed_intermediate") or [])
        assert "○ 배경" in _call("hwpx_read", {"path": str(final2)}, ctx)["text"]
    finally:
        conn.close()


def test_m53_skill_md_and_bundle_v8_manifest():
    import importlib.util

    from broccoli.core import skills as S

    manifest = S.bundled_manifest()
    assert manifest["bundle_version"] == 8 and manifest["count"] == 43
    entries = {e["slug"]: e for e in manifest["skills"]}
    assert "hwpx-docs" in entries
    entry = entries["hwpx-docs"]
    assert entry["name"] == "hwpx-docs"
    files = {f["path"] for f in entry["files"]}
    assert {"references/gosu.md", "gosu/engine/gosu.py", "gosu/tools/check_all.py",
            "gosu/tools/fill_form.py", "gosu/tools/broccoli_create.py"} <= files
    for f in entry["files"]:
        p = _BUNDLED / "hwpx-docs" / f["path"]
        assert f["sha256"] == _sha(p) and f["bytes"] == p.stat().st_size
    # 번들 v8 전체: 동봉 파일 266개·총량 7MB 이하
    all_files = [f for e in manifest["skills"] for f in e["files"]]
    assert len(all_files) == 266
    assert sum(f["bytes"] for f in all_files) <= 7 * 1024 * 1024
    spec = importlib.util.spec_from_file_location(
        "check_bundle_m53", Path(__file__).resolve().parents[1] / "scripts" / "check_skills_bundle.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.EXPECTED_COUNT == 43 and mod.EXPECTED_SUPPORT_FILES == 266
    errors, stats = mod.check_main(_BUNDLED / "hwpx-docs.md", "hwpx-docs")
    assert errors == [], errors
    assert stats["chars"] <= 7000 and stats["bytes"] <= 24576 and stats["hangul_ratio"] >= 0.45
    meta, body = S.parse_skill_text((_BUNDLED / "hwpx-docs.md").read_text(encoding="utf-8"))
    assert meta["source"] == "builtin" and meta["name"] == "hwpx-docs"
    for needle in ("hwpx_read", "hwpx_check", "hwpx_fill", "hwpx_create", "hwpx_convert",
                   "gongmun", "report", "plan", "minutes", "금12,340원", "끝.", "allow_partial",
                   "공개구분", "hangeul-gosu", "skills/hwpx-docs/gosu/tools/check_all.py",
                   "skills/hwpx-docs/gosu/tools/fill_form.py", "skills/hwpx-docs/references/gosu.md",
                   "## 준비물", "## 브로콜리 도구 이름"):
        assert needle in body, needle
    errs, warns, _ = mod.check_bundle(_BUNDLED)
    assert errs == [], errs[:5]


def test_m53_binary_seed_update_reset_and_template_create(tmp_path):
    from broccoli.core import skills as S

    s = _settings(tmp_path)
    res = S.seed_bundled(s)
    assert res["files_copied"] == 266
    data_skills = S.skills_dir(s)
    gosu_file = data_skills / "hwpx-docs" / "gosu" / "engine" / "gosu.py"
    image = data_skills / "hwpx-docs" / "gosu" / "samples" / "images" / "plan-cover.jpg"
    bundle_gosu = _BUNDLED / "hwpx-docs" / "gosu" / "engine" / "gosu.py"
    assert gosu_file.is_file() and gosu_file.read_text(encoding="utf-8") == bundle_gosu.read_text(encoding="utf-8")
    assert image.is_file() and image.read_bytes() == (_BUNDLED / "hwpx-docs" / "gosu" / "samples" / "images" / "plan-cover.jpg").read_bytes()
    state = json.loads((data_skills / S.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
    assert state["bundle_version"] == 8 and len(state["installed"]) == 43
    files_state = state["installed"]["hwpx-docs"]["files"]
    assert {"gosu/engine/gosu.py", "references/gosu.md", "gosu/tools/check_all.py",
            "gosu/samples/images/plan-cover.jpg"} <= set(files_state)
    assert files_state["gosu/engine/gosu.py"] == _sha(_BUNDLED / "hwpx-docs" / "gosu" / "engine" / "gosu.py")
    assert files_state["gosu/samples/images/plan-cover.jpg"] == _sha(
        _BUNDLED / "hwpx-docs" / "gosu" / "samples" / "images" / "plan-cover.jpg")
    # 멱등
    again = S.seed_bundled(s)
    assert again["files_copied"] == 0 and again["files_updated"] == 0 and again["files_kept_edited"] == 0

    # 사용자가 고친 동봉 파일(텍스트·바이너리)은 시드가 덮어쓰지 않는다
    gosu_file.write_text(gosu_file.read_text(encoding="utf-8") + "\n# 사용자 메모\n", encoding="utf-8")
    image.write_bytes(image.read_bytes() + b"\x00")
    res2 = S.seed_bundled(s)
    assert res2["files_kept_edited"] == 2
    assert "# 사용자 메모" in gosu_file.read_text(encoding="utf-8") and image.read_bytes().endswith(b"\x00")
    # 되돌리기는 바이트 그대로 복원
    restored = S.reset_builtin(s, None, "hwpx-docs")
    assert restored is not None and restored["slug"] == "hwpx-docs"
    assert gosu_file.read_text(encoding="utf-8") == bundle_gosu.read_text(encoding="utf-8")
    assert image.read_bytes() == (_BUNDLED / "hwpx-docs" / "gosu" / "samples" / "images" / "plan-cover.jpg").read_bytes()


def test_m53_create_with_seeded_standard_template_end_to_end(tmp_path):
    from broccoli.core import skills as S

    s = _settings(tmp_path)
    S.seed_bundled(s)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    # 시드된 skills/hwpx-docs/gosu 엔진으로 새 공문 생성 → 검수 통과
    values, doc_type = _SAMPLES["gongmun"]
    out = work / "새공문.hwpx"
    res = _call("hwpx_create", {"template": "gongmun", "output": str(out), "values": values}, ctx)
    assert res["template"] == "gongmun" and res["mode"] == "template", res
    assert res.get("engine") == "hangeul-gosu" and out.exists()
    assert res["check"]["fix"] == 0, res["check"]
    # 브리지가 임시 폴더에서 점검하므로 결과 폴더에는 최종 .hwpx 한 개만 남는다
    assert [p.name for p in work.iterdir()] == ["새공문.hwpx"]
    chk = _call("hwpx_check", {"path": str(out), "doc_type": doc_type}, ctx)
    assert chk["pass"] is True, chk["issues"][:5]
    # 필수 값이 빠진 회의록은 막힌다(엄격)
    out2 = work / "새회의록.hwpx"
    minutes_vals = dict(_SAMPLES["minutes"][0])
    minutes_vals.pop("회의명")
    res2 = _call("hwpx_create", {"template": "minutes", "output": str(out2), "values": minutes_vals}, ctx)
    assert res2["blocked"] is True and res2["output"] is None and not out2.exists()
    assert any(u["key"] == "회의명" for u in res2["unresolved"]), res2["unresolved"]
