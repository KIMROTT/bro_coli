"""v0.7.5 회귀 테스트 — 업데이트 버전 캐시, 좌우 2장 OCR 분리·환각 가드, Gmail 보내기 첫 클릭."""

from __future__ import annotations

import io
import json
from datetime import datetime

import pytest

from broccoli import __version__
from broccoli.config import APP_VERSION
from broccoli.core import ocr, prompts, updates
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import ToolContext, ToolError, get_tool
from broccoli.tools import browser as TB
from broccoli.tools import fs as fs_tools


# ── 1. 설정 › 앱 정보 업데이트 버전 캐시 ───────────────────────────
def test_config_version_uses_single_source():
    assert APP_VERSION == __version__
    assert updates.APP_VERSION == __version__


def test_update_cache_from_old_app_version_is_recomputed(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, updates.LAST_CHECK_KEY, {
            "repo": updates.DEFAULT_REPO, "app_version": "0.7.3",
            "checked_at": datetime.now(repo.KST).isoformat(timespec="seconds"),
            "latest": APP_VERSION, "has_update": True,
            "url": "https://github.com/KIMROTT/bro_coli/releases/tag/v" + APP_VERSION,
            "name": "v" + APP_VERSION, "published_at": "", "notes": "", "error": "", "asset": None,
        })
        st = updates.status(conn)
        assert st["current"] == APP_VERSION
        assert st["latest"] == APP_VERSION and st["has_update"] is False
        cached = repo.get_setting(conn, updates.LAST_CHECK_KEY)
        assert cached["app_version"] == APP_VERSION and cached["has_update"] is False
        # 현재 버전이 또 바뀐 경우에도 캐시를 재계산한다
        monkeypatch.setattr(updates, "APP_VERSION", "9.9.9")
        monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": (_ for _ in ()).throw(AssertionError("network")))
        st2 = updates.check(conn, force=False)   # 최신 캐시 재사용, 네트워크 호출 없음
        assert st2["current"] == "9.9.9" and st2["has_update"] is False
        cached2 = repo.get_setting(conn, updates.LAST_CHECK_KEY)
        assert cached2["app_version"] == "9.9.9" and cached2["has_update"] is False
    finally:
        conn.close()


def test_update_check_records_current_app_version(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": {
            "tag_name": "99.0.0", "html_url": "u", "name": "v99.0.0", "published_at": "", "body": "",
            "assets": [],
        })
        st = updates.check(conn, force=True)
        assert st["current"] == APP_VERSION and st["has_update"] is True
        cached = repo.get_setting(conn, updates.LAST_CHECK_KEY)
        assert cached["app_version"] == APP_VERSION
    finally:
        conn.close()


# ── 2. 좌우 2장 영수증 분리 · OCR 품질 · 환각 가드 ──────────────────
def _two_receipts_png() -> bytes:
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (800, 600), (30, 30, 30))
    draw = ImageDraw.Draw(im)
    draw.rectangle([30, 30, 360, 570], fill=(250, 250, 250))
    draw.rectangle([440, 30, 770, 570], fill=(250, 250, 250))
    draw.rectangle([90, 120, 300, 135], fill=(0, 0, 0))
    draw.rectangle([500, 120, 710, 135], fill=(0, 0, 0))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_split_side_by_side_detects_two_receipts_and_ignores_single():
    parts = ocr.split_side_by_side(_two_receipts_png())
    assert parts is not None and len(parts) == 2
    from PIL import Image
    left = Image.open(io.BytesIO(parts[0]))
    right = Image.open(io.BytesIO(parts[1]))
    assert 330 <= left.width <= 420 and 330 <= right.width <= 470
    single = Image.new("RGB", (800, 600), (250, 250, 250))
    buf = io.BytesIO()
    single.save(buf, format="PNG")
    assert ocr.split_side_by_side(buf.getvalue()) is None


def test_image_to_text_runs_ocr_per_region_with_labels(monkeypatch):
    raw = _two_receipts_png()
    monkeypatch.setattr(ocr, "available", lambda: "windows")
    monkeypatch.setattr(ocr, "prepare_image", lambda b, suffix=".png": (b, ".png"))
    calls = []

    def fake_run(script, args, *, timeout):
        calls.append(args[0])
        from PIL import Image
        im = Image.open(args[0])
        # 첫 번째 호출은 왼쪽(가평주유소), 두 번째 호출은 빈 결과(판독 불가)
        return "가평주유소 2025-09-01 89,000원" if len(calls) == 1 else ""
    monkeypatch.setattr(ocr, "_run_winrt", fake_run)
    text = ocr.image_to_text(raw, ".png")
    assert len(calls) == 2
    assert text.startswith("[왼쪽 영수증]\n가평주유소")
    assert "[오른쪽 영수증]\n[판독 불가]" in text


def test_text_quality_flags_garbled_ocr_but_accepts_clean_receipt():
    clean = "가평주유소\n합계 273,000원\n2025-09-01 승인번호 12345"
    assert ocr.text_quality(clean) == "ok"
    assert ocr.text_quality("") == "empty"
    garbled = "가꿈수유소f춘전발탕)\nA|업자飇 100결:•3524| 1킨)03!•584石149\n七十넣팀\\;, ,740295% 송인년 7民일결5 鬱들A卜"
    assert ocr.text_quality(garbled) == "low"


def test_fs_read_reports_ocr_quality_regions_and_guard_note(tmp_path, monkeypatch):
    img = tmp_path / "D영수증샘플.jpg"
    img.write_bytes(b"\xff\xd8\xff\xe0FAKE")
    split_text = "[왼쪽 영수증]\n가평주유소 89,000원\n\n[오른쪽 영수증]\n[판독 불가]"
    monkeypatch.setattr(fs_tools.ocr, "config_from", lambda conn: {"enabled": True, "max_pages": 20})
    monkeypatch.setattr(fs_tools.ocr, "image_to_text", lambda raw, suffix=".png", **kw: split_text)
    from broccoli.tools import ToolContext
    ctx = ToolContext(allowed_folders=[str(tmp_path)])
    out = get_tool("fs_read").handler({"path": str(img)}, ctx)
    assert out["ocr_regions"] == 2 and out["ocr_quality"] == "ok"
    assert "2장을 나눠" in out["note"] and "[판독 불가]" in out["note"]
    # 깨진 글자만 돌아오면 신뢰도 낮음으로 표시하고 지어내지 말라고 안내한다
    monkeypatch.setattr(fs_tools.ocr, "image_to_text",
                        lambda raw, suffix=".png", **kw: "가꿈수유소f춘전발탕) A|업자飇 100결:•3524| 鬱들A卜")
    out2 = get_tool("fs_read").handler({"path": str(img)}, ctx)
    assert out2["ocr_quality"] == "low"
    assert "신뢰도 낮음" in out2["note"] and "[판독 불가]" in out2["note"]


def test_image_attachment_low_quality_gets_guard_warning(settings, monkeypatch):
    from broccoli.core import attachments
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (255, 255, 255)).save(buf, format="PNG")
    monkeypatch.setattr(ocr, "image_to_text",
                        lambda raw, suffix=".png", **kw: "가꿈수유소f춘전발탕) A|업자飇 100결:•3524| 鬱들A卜")
    conn = connect(settings.db_path)
    try:
        meta = attachments.save_upload(settings, conn, buf.getvalue(), "receipt.png")
        row = conn.execute("SELECT text_content, chars FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
        assert "[OCR 신뢰도 낮음" in row["text_content"] and "[판독 불가]" in row["text_content"]
        assert row["chars"] == len(row["text_content"])
    finally:
        conn.close()


def test_prompt_and_skill_guard_side_by_side_and_unreadable_receipts():
    assert "[왼쪽 영수증]" in prompts.HARD_RULES_HWP and "[판독 불가]" in prompts.HARD_RULES_HWP
    assert "복사" in prompts.HARD_RULES_HWP and "ocr_quality" in prompts.HARD_RULES_HWP
    assert "[판독 불가]" in prompts.IMAGE_GUIDE
    from broccoli.core.skills import bundled_manifest
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    skill = (root / "src" / "broccoli" / "skills_bundled" / "expense-report.md").read_text(encoding="utf-8")
    assert "version: 4" in skill
    for needle in ("여러 장이면 따로", "[판독 불가]", "ocr_quality", "복사하지"):
        assert needle in skill
    entry = next(e for e in bundled_manifest()["skills"] if e["slug"] == "expense-report")
    assert entry["sha256"]


# ── 3. Gmail 보내기 첫 클릭: 정확히 같은 이름 우선 ──────────────────
def test_click_prefers_exact_name_over_longer_partial_match():
    els = [
        {"ref": "e4", "tag": "div", "role": "button", "text": "\u202a보내기\u202c",
         "label": "\u202a보내기\u202c(Ctrl+Enter)", "placeholder": "", "href": ""},
        {"ref": "e5", "tag": "div", "role": "button", "text": "보내기 옵션 더보기",
         "label": "보내기 옵션 더보기", "placeholder": "", "href": ""},
    ]
    idx, el = TB.find_target(els, None, "보내기")
    assert idx == 0 and el["ref"] == "e4"
    # 둘 다 정확히 같은 이름이면 여전히 애매함 오류
    dup = [
        {"ref": "e1", "tag": "button", "role": "", "text": "저장", "label": "", "placeholder": "", "href": ""},
        {"ref": "e2", "tag": "button", "role": "", "text": "저장", "label": "", "placeholder": "", "href": ""},
    ]
    with pytest.raises(ToolError, match="2개"):
        TB.find_target(dup, None, "저장")


# ── 4. 추가 보강: 저해상도 안내 · hwpx_expense OCR 대조 · 클릭 안전장치 ─────
def test_low_resolution_detection_and_fs_read_notice(tmp_path, monkeypatch):
    from PIL import Image
    small = io.BytesIO()
    Image.new("RGB", (400, 500), (255, 255, 255)).save(small, format="PNG")
    small_raw = small.getvalue()
    big = io.BytesIO()
    Image.new("RGB", (1400, 900), (255, 255, 255)).save(big, format="PNG")
    assert ocr.is_low_resolution(small_raw) is True
    assert ocr.is_low_resolution(big.getvalue()) is False
    assert ocr.image_long_side(small_raw) == 500
    assert ocr.is_low_resolution(b"not an image") is False

    img = tmp_path / "작은영수증.png"
    img.write_bytes(small_raw)
    monkeypatch.setattr(fs_tools.ocr, "config_from", lambda conn: {"enabled": True, "max_pages": 20})
    monkeypatch.setattr(fs_tools.ocr, "image_to_text", lambda raw, suffix=".png", **kw: "가평주유소 89000")
    from broccoli.tools import ToolContext
    ctx = ToolContext(allowed_folders=[str(tmp_path)])
    out = get_tool("fs_read").handler({"path": str(img)}, ctx)
    assert out["ocr_low_resolution"] is True
    assert "글자가 작아 판독이 어려울 수 있어요. 영수증을 가까이서 따로 찍어 보내 주시면 더 정확해요." in out["note"]


def test_low_resolution_notice_on_attachment_and_llm_content(settings, monkeypatch):
    from broccoli.core import attachments
    from PIL import Image
    small = io.BytesIO()
    Image.new("RGB", (500, 400), (255, 255, 255)).save(small, format="PNG")
    monkeypatch.setattr(ocr, "image_to_text", lambda raw, suffix=".png", **kw: "가평주유소 89,000원")
    conn = connect(settings.db_path)
    try:
        meta = attachments.save_upload(settings, conn, small.getvalue(), "영수증.png")
        assert meta.get("notice") == ocr.LOW_RES_MESSAGE
        msg = attachments.build_content(settings, {"content": "영수증 봐줘"}, [{
            "id": meta["id"], "kind": "image", "filename": "영수증.png", "mime": "image/png",
            "bytes": meta["bytes"], "width": meta["width"], "height": meta["height"],
            "chars": meta["chars"], "text_content": "가평주유소 89,000원",
        }], include_images=False)
        assert "저해상도 안내" in msg and ocr.LOW_RES_MESSAGE in msg
        # 큰 이미지는 안내를 붙이지 않는다
        big = io.BytesIO()
        Image.new("RGB", (1400, 900), (255, 255, 255)).save(big, format="PNG")
        meta2 = attachments.save_upload(settings, conn, big.getvalue(), "큰영수증.png")
        assert "notice" not in meta2
    finally:
        conn.close()


def test_hwpx_expense_warns_when_values_missing_from_ocr_source(settings, tmp_path, monkeypatch):
    from broccoli.core import hwpx_engine
    from broccoli.tools import ToolContext
    from broccoli.tools import hwpx as hwpx_tools
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "영수증 정리")
        run = repo.create_run(conn, sess["id"], "영수증으로 지출결의서 만들어 줘")
        call = repo.add_tool_call(conn, run["id"], 1, "fs_read",
                                  {"path": str(tmp_path / "D영수증샘플.jpg")}, "h1")
        repo.update_tool_call(conn, call["id"], status="succeeded", output_json=json.dumps({
            "kind": "image", "ocr": True,
            "text": "[왼쪽 영수증]\n가평주유소(춘천방향) 2025-09-01 89,000원\n\n[오른쪽 영수증]\n[판독 불가]",
        }, ensure_ascii=False))
        monkeypatch.setattr(hwpx_engine, "create_expense", lambda data, final, fmt, gosu_dir=None: {
            "output": str(final), "format": fmt, "ok": True, "total": int(data.get("amount") or 0),
            "items": len(data.get("items") or []), "vendor": str(data.get("vendor") or ""),
            "source_unchanged": True, "check": {"ok": True},
        })
        ctx = ToolContext(settings=settings, conn=conn, run_id=run["id"], session_id=sess["id"],
                          allowed_folders=[str(tmp_path)])
        data = {"date": "2025-12-19", "vendor": "서울시 강서구 강서로47길", "amount": 89000,
                "items": [{"name": "주유", "qty": 1, "unit_price": 89000}]}
        prev = get_tool("hwpx_expense").preview({"output": str(tmp_path / "out.hwpx"), "data": data}, ctx)
        assert "주의" in prev and "거래처" in prev and "날짜" in prev
        res = get_tool("hwpx_expense").handler({"output": str(tmp_path / "out.hwpx"), "data": data}, ctx)
        warnings = res.get("ocr_warnings") or []
        assert warnings and "거래처" in warnings[0] and "날짜" in warnings[0]
        assert "금액" not in warnings[0]          # 89,000원은 OCR 원문에 있음
        # OCR 원문과 맞는 값이면 경고가 없다
        good = {"date": "2025-09-01", "vendor": "가평주유소", "amount": 89000,
                "items": [{"name": "주유", "qty": 1, "unit_price": 89000}]}
        res2 = get_tool("hwpx_expense").handler({"output": str(tmp_path / "out2.hwpx"), "data": good}, ctx)
        assert "ocr_warnings" not in res2
    finally:
        conn.close()


def test_click_filter_excludes_disabled_and_covered_candidates():
    els = [
        {"ref": "e1", "tag": "button", "role": "", "text": "저장", "label": "", "placeholder": "",
         "href": "", "disabled": True},
        {"ref": "e2", "tag": "button", "role": "", "text": "저장", "label": "", "placeholder": "",
         "href": "", "covered": True},
        {"ref": "e3", "tag": "button", "role": "", "text": "저장", "label": "", "placeholder": "",
         "href": "", "disabled": False, "covered": False},
    ]
    idx, el = TB.find_target(els, None, "저장")
    assert idx == 2 and el["ref"] == "e3"
    unusable = [els[0], els[1]]
    with pytest.raises(ToolError, match="비활성화"):
        TB.find_target(unusable, None, "저장")


def test_snapshot_marks_covered_and_aria_disabled():
    js = TB_core_snapshot()
    assert "covered" in js and "elementFromPoint" in js
    assert "aria-disabled" in js and "covered: covered" in js


def TB_core_snapshot():
    from broccoli.core import browser as core_browser
    return core_browser.SNAPSHOT_SCRIPT


def test_last_unchanged_click_detection_helpers(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "b")
        run = repo.create_run(conn, sess["id"], "g")
        ctx = ToolContext(settings=settings, conn=conn, run_id=run["id"])
        assert TB._last_unchanged_click(ctx, "https://example.com/") == {}
        call = repo.add_tool_call(conn, run["id"], 1, "browser_click", {"text": "저장"}, "h1")
        repo.update_tool_call(conn, call["id"], status="succeeded", output_json=json.dumps({
            "clicked": {"ref": "e3", "text": "저장", "tag": "button", "href": ""},
            "changed": False, "url": "https://example.com/",
        }, ensure_ascii=False))
        prev = TB._last_unchanged_click(ctx, "https://example.com/")
        assert prev.get("ref") == "e3" and prev.get("text") == "저장"
        assert TB._last_unchanged_click(ctx, "https://example.com/other") == {}
        assert TB._same_clicked_el({"ref": "e3", "text": "다른글자"}, prev) is True
        assert TB._same_clicked_el({"ref": "e9", "text": "저장", "tag": "button", "href": ""}, prev) is True
        assert TB._same_clicked_el({"ref": "e9", "text": "취소", "tag": "button", "href": ""}, prev) is False
    finally:
        conn.close()
