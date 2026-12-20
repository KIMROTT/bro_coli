"""v0.7.0 파트 B — hangeul-gosu(MIT) 이식 · 한국형 스킬팩 3종 회귀 시험."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import hwpx_engine as E
from broccoli.core import skills as S
from broccoli.db.migrate import init_db

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "src" / "broccoli" / "skills_bundled"
NEW_SLUGS = ("expense-report", "korean-site-auth", "korean-business-tone")
SITES = ("네이버", "위택스", "정부24", "홈택스", "국민건강보험공단", "고용24",
         "대법원 인터넷등기소", "한국장학재단", "국민연금공단")


def _seeded_settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli-v070", host="127.0.0.1", port=8765, token="t",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=True)
    init_db(s.db_path)
    return s


def _run(script: Path, *args, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run([sys.executable, str(script), *[str(a) for a in args]],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=str(cwd or script.parent), env=env, timeout=180)


def _checker():
    path = ROOT / "scripts" / "check_skills_bundle.py"
    spec = importlib.util.spec_from_file_location("check_bundle_v070", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _ctx(s: Settings, work: Path):
    from broccoli.tools import ToolContext

    return ToolContext(settings=s, conn=None, allowed_folders=[str(work)],
                       skills_dir=str(S.skills_dir(s)))


def _call(name: str, args: dict, ctx):
    from broccoli.tools import get_tool

    return get_tool(name).handler(args, ctx)


def _all_text(res: dict) -> str:
    parts = [p.get("text", "") for p in res.get("paragraphs", []) if isinstance(p, dict)]
    for tbl in res.get("tables", []):
        for row in tbl.get("cells", []) or []:
            parts.extend(str(c) for c in row)
    return "\n".join(parts)


# ── 번들·매니페스트 ─────────────────────────────────────────
def test_v070_bundle_v8_manifest_gosu_and_new_skills():
    manifest = S.bundled_manifest()
    assert manifest["bundle_version"] == 8 and manifest["count"] == 43
    entries = {e["slug"]: e for e in manifest["skills"]}
    for slug in (*NEW_SLUGS, "hwpx-docs"):
        assert slug in entries, slug
    files = {f["path"] for f in entries["hwpx-docs"]["files"]}
    assert {"gosu/engine/gosu.py", "gosu/tools/fill_form.py", "gosu/tools/check_all.py",
            "gosu/tools/broccoli_create.py", "gosu/presets/formal.json", "gosu/LICENSE",
            "references/gosu.md"} <= files
    assert not (BUNDLED / "hwpx-docs" / "templates").exists()
    exp_files = {f["path"] for f in entries["expense-report"]["files"]}
    assert exp_files == {"scripts/make_expense_report.py", "scripts/make_expense_xlsx.py"}
    assert {f["path"] for f in entries["korean-site-auth"]["files"]} == {"references/korean-sites.md"}
    all_files = [f for e in manifest["skills"] for f in e["files"]]
    assert len(all_files) == 266
    assert sum(f["bytes"] for f in all_files) <= 7 * 1024 * 1024
    mod = _checker()
    assert mod.EXPECTED_COUNT == 43 and mod.EXPECTED_SUPPORT_FILES == 266
    errs, _warns, _ = mod.check_bundle(BUNDLED)
    assert errs == [], errs[:5]
    # 새 스킬 본문도 번들 검사기 품질 기준을 통과
    for slug in NEW_SLUGS:
        errors, stats = mod.check_main(BUNDLED / f"{slug}.md", slug)
        assert errors == [], errors
        assert stats["chars"] <= 7000 and stats["hangul_ratio"] >= 0.45


def test_v070_seed_copies_gosu_engine_and_new_skill_files(tmp_path):
    s = _seeded_settings(tmp_path)
    res = S.seed_bundled(s)
    assert res["copied"] == 43 and res["files_copied"] == 266
    skills_dir = S.skills_dir(s)
    for rel in (
        "hwpx-docs/gosu/engine/gosu.py",
        "hwpx-docs/gosu/engine/hwpx.py",
        "hwpx-docs/gosu/tools/fill_form.py",
        "hwpx-docs/gosu/tools/check_all.py",
        "hwpx-docs/gosu/tools/broccoli_create.py",
        "hwpx-docs/gosu/tools/utf8io.py",
        "hwpx-docs/gosu/presets/formal.json",
        "hwpx-docs/gosu/template/Contents/section0.xml",
        "hwpx-docs/gosu/samples/make_official.py",
        "hwpx-docs/gosu/samples/images/plan-cover.jpg",
        "hwpx-docs/gosu/LICENSE",
        "hwpx-docs/references/gosu.md",
        "expense-report/scripts/make_expense_report.py",
        "expense-report/scripts/make_expense_xlsx.py",
        "korean-site-auth/references/korean-sites.md",
    ):
        assert (skills_dir / rel).is_file(), rel
    for slug in NEW_SLUGS:
        assert (skills_dir / f"{slug}.md").is_file(), slug
    state = json.loads((skills_dir / S.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
    assert state["bundle_version"] == 8 and len(state["installed"]) == 43


# ── hangeul-gosu 이식: 시드 폴더에서 실행 ──────────────────
def test_v070_gosu_fill_form_and_check_all_run_from_seeded_dir(tmp_path):
    import hwpx

    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    gosu = S.skills_dir(s) / "hwpx-docs" / "gosu"
    work = tmp_path / "work"
    work.mkdir()
    # 회사 양식 모양의 작은 .hwpx
    form = work / "회사_신청서.hwpx"
    doc = hwpx.HwpxDocument.new()
    doc.add_paragraph("신청서")
    t = doc.add_table(3, 2)
    for r, row in enumerate([["성명", ""], ["소속", ""], ["붙임", ""]]):
        for c, val in enumerate(row):
            t.rows[r].cells[c].set_text(val)
    doc.save(str(form))
    # --map --json → 뼈대 확인
    mapped = _run(gosu / "tools" / "fill_form.py", form, "--map", "--json")
    assert mapped.returncode == 0, mapped.stderr
    skeleton = json.loads(mapped.stdout[mapped.stdout.index("{"):])
    assert {"성명", "소속"} <= set(skeleton["cells"])
    data = work / "data.json"
    data.write_text(json.dumps({"cells": {"성명": "홍길동", "소속": "총무과"}}, ensure_ascii=False),
                    encoding="utf-8")
    out = work / "신청서_채움.hwpx"
    filled = _run(gosu / "tools" / "fill_form.py", form, out, data)
    assert filled.returncode == 0, filled.stdout + filled.stderr
    assert out.is_file()
    rd = E.read_structure(out, include_text=True, tables="full")
    assert "홍길동" in _all_text(rd) and "총무과" in _all_text(rd)
    # gosu check_all --no-render 가 시드된 경로에서 동작한다
    chk = _run(gosu / "tools" / "check_all.py", out, "--no-render")
    assert chk.returncode == 0, chk.stdout + chk.stderr
    assert "고칠 것 0" in chk.stdout


def test_v070_hwpx_create_with_seeded_gosu_returns_check_summary(tmp_path):
    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    out = work / "공문.hwpx"
    res = _call("hwpx_create", {"output": str(out), "template": "gongmun",
                                "values": {"제목": "2027년 업무 계획 협조 요청", "수신": "각 부서장",
                                           "대항목1": "추진 개요", "붙임": "계획서 1부.",
                                           "발신명의": "브로콜리시장", "시행일": "제2026-9호  2026. 12. 19.(토)",
                                           "공개구분": "공개"}}, ctx)
    assert res["mode"] == "template" and res["engine"] == "hangeul-gosu"
    assert res["check"]["ok"] is True and res["check"]["fix"] == 0
    assert "고칠 것 0" in res["check"]["summary"]
    assert out.is_file()
    rd = _call("hwpx_read", {"path": str(out)}, ctx)
    assert "2027년 업무 계획 협조 요청" in rd["text"]
    chk = _call("hwpx_check", {"path": str(out), "doc_type": "공문"}, ctx)
    assert chk["pass"] is True, chk["issues"][:5]


# ── B2: 영수증 → 지출결의서 / 엑셀 품의서 ──────────────────
def _receipt() -> dict:
    return {
        "date": "2026-12-19", "department": "총무과", "requester": "홍길동",
        "vendor": "한글문구", "purpose": "사무용품 구입",
        "items": [
            {"name": "A4 용지", "qty": 2, "unit_price": 5000},
            {"name": "볼펜", "qty": 2, "unit_price": 1170},
        ],
        "amount": 12340, "note": "영수증 첨부",
    }


def test_v070_expense_report_hwpx_from_receipt_json_passes_check_all(tmp_path):
    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    gosu = S.skills_dir(s) / "hwpx-docs" / "gosu"
    script = S.skills_dir(s) / "expense-report" / "scripts" / "make_expense_report.py"
    work = tmp_path / "work"
    work.mkdir()
    src = work / "receipt.json"
    src.write_text(json.dumps(_receipt(), ensure_ascii=False), encoding="utf-8")
    out = work / "지출결의서_2026-12-19.hwpx"
    res = _run(script, src, out)
    assert res.returncode == 0, res.stdout + res.stderr
    assert out.is_file() and out.read_bytes()[:2] == b"PK"
    assert "12340" in res.stdout
    # 읽기·구조 검증
    rd = E.read_structure(out, include_text=True, tables="full")
    text = _all_text(rd)
    for needle in ("지출결의서", "한글문구", "A4 용지", "볼펜", "12,340", "2026. 12. 19.(토)", "홍길동"):
        assert needle in text, needle
    assert E.validate_file(out)["ok"] is True
    # gosu check_all --no-render: 고칠 것 0
    chk = _run(gosu / "tools" / "check_all.py", out, "--no-render")
    assert chk.returncode == 0, chk.stdout + chk.stderr
    assert "고칠 것 0" in chk.stdout
    # 원본 receipt.json 은 그대로
    assert json.loads(src.read_text(encoding="utf-8"))["amount"] == 12340


def test_v070_expense_xlsx_from_same_receipt(tmp_path):
    from openpyxl import load_workbook

    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    script = S.skills_dir(s) / "expense-report" / "scripts" / "make_expense_xlsx.py"
    work = tmp_path / "work"
    work.mkdir()
    src = work / "receipt.json"
    src.write_text(json.dumps(_receipt(), ensure_ascii=False), encoding="utf-8")
    out = work / "품의서_2026-12-19.xlsx"
    res = _run(script, src, out)
    assert res.returncode == 0, res.stdout + res.stderr
    assert out.is_file()
    wb = load_workbook(out)
    ws = wb["품의서"]
    values = [c.value for row in ws.iter_rows() for c in row if c.value is not None]
    assert "한글문구" in values and "A4 용지" in values and "볼펜" in values
    assert 12340 in values
    for needle in ("기안일", "기안부서", "기안자", "거래처", "지출 사유", "합계"):
        assert needle in values, needle
    for role in ("기안", "검토", "팀장", "승인"):
        assert role in values, role
    assert any("2026. 12. 19.(토)" == str(v) for v in values)


def test_v070_expense_report_requires_missing_values(tmp_path):
    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    script = S.skills_dir(s) / "expense-report" / "scripts" / "make_expense_report.py"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"items": [{"name": "A4 용지", "qty": 1, "unit_price": 1000}]},
                              ensure_ascii=False), encoding="utf-8")
    res = _run(script, bad, tmp_path / "out.hwpx")
    assert res.returncode != 0
    assert "빠진 값" in (res.stdout + res.stderr) or "거래처" in (res.stdout + res.stderr)
    assert not (tmp_path / "out.hwpx").exists()


def test_v070_expense_report_skill_content_and_seeded(tmp_path):
    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    text = (BUNDLED / "expense-report.md").read_text(encoding="utf-8")
    meta, body = S.parse_skill_text(text)
    assert meta["name"] == "expense-report" and meta["source"] == "builtin"
    for needle in ("## 준비물", "## 브로콜리 도구 이름", "fs_read", "shell_exec",
                   "skills/expense-report/scripts/make_expense_report.py",
                   "skills/expense-report/scripts/make_expense_xlsx.py",
                   "skills/hwpx-docs/gosu/tools/fill_form.py",
                   "skills/hwpx-docs/gosu/tools/check_all.py",
                   "지출결의서", "품의서", "check_all.py", "고칠 것 0",
                   "원본 덮어쓰기 금지", "ask_user"):
        assert needle in body, needle
    for trig in ("영수증", "지출결의서", "품의서", "엑셀 품의서"):
        assert trig in meta["triggers"]
    skills_dir = S.skills_dir(s)
    assert (skills_dir / "expense-report.md").is_file()
    assert (skills_dir / "expense-report" / "scripts" / "make_expense_report.py").is_file()
    assert (skills_dir / "expense-report" / "scripts" / "make_expense_xlsx.py").is_file()


# ── B3: 한국 사이트 본인인증 바통터치 ───────────────────────
def test_v070_korean_site_auth_skill_content_and_triggers(tmp_path):
    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    text = (BUNDLED / "korean-site-auth.md").read_text(encoding="utf-8")
    meta, body = S.parse_skill_text(text)
    assert meta["name"] == "korean-site-auth" and meta["source"] == "builtin"
    for site in SITES:
        assert site in body, site
    for needle in ("browser_takeover", "바통터치", "2단계 인증 대기", "로그인 버튼",
                   "browser_open", "browser_read", "browser_click", "browser_type",
                   "browser_login_request", "browser_fill_secret",
                   "쿠팡", "Akamai", "봇 차단", "shell_exec", "## 준비물", "## 브로콜리 도구 이름"):
        assert needle in body, needle
    assert "비밀번호" in body and "browser_type" in body
    for query in ("정부24 본인인증", "홈택스 로그인", "인터넷등기소"):
        assert any(t in query or query in t for t in meta["triggers"]), query
    ref = BUNDLED / "korean-site-auth" / "references" / "korean-sites.md"
    ref_text = ref.read_text(encoding="utf-8")
    for site in SITES:
        assert site in ref_text, site
    assert "Akamai" in ref_text and "쿠팡" in ref_text and "2026-12" in ref_text
    skills_dir = S.skills_dir(s)
    assert (skills_dir / "korean-site-auth.md").is_file()
    assert (skills_dir / "korean-site-auth" / "references" / "korean-sites.md").is_file()
    # 브라우저 도구 밖의 새 도구를 만들지 않았는지(본문에 없는 도구 이름이 없는지)
    assert "browser_exec" not in body


# ── B4: 비즈니스 메일·카톡 톤 ───────────────────────────────
def test_v070_korean_business_tone_matrix_and_content(tmp_path):
    s = _seeded_settings(tmp_path)
    S.seed_bundled(s)
    text = (BUNDLED / "korean-business-tone.md").read_text(encoding="utf-8")
    meta, body = S.parse_skill_text(text)
    assert meta["name"] == "korean-business-tone" and meta["source"] == "builtin"
    for needle in ("## 준비물", "## 브로콜리 도구 이름", "fs_read", "shell_exec", "ask_user",
                   "이메일", "제목", "첫인사", "본문", "맺음", "카톡",
                   "지어내지", "개인정보", "프라이버시", "상사", "교수님", "거래처", "고객센터", "지인",
                   "요청", "거절", "사과", "안부"):
        assert needle in body, needle
    parties = ("상사", "교수님", "거래처", "고객센터", "지인")
    purposes = ("요청", "거절", "사과", "안부")
    rows = []
    for line in body.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 4 and cells[0] in parties and cells[1] in purposes:
                rows.append(cells)
    got = {(r[0], r[1]) for r in rows}
    assert len(rows) == 20 and got == {(p, m) for p in parties for m in purposes}
    for row in rows:
        assert row[2] and "→" in row[3], row
    for trig in ("메일 톤", "비즈니스 메일", "카톡 톤", "거절 메일", "교수님 메일"):
        assert trig in meta["triggers"]
    skills_dir = S.skills_dir(s)
    assert (skills_dir / "korean-business-tone.md").is_file()
