"""v0.7.4 회귀 테스트 — 영수증 한글 OCR(EXIF 회전·언어팩·인코딩·전처리)과 Gmail 보내기 버튼 매칭."""

from __future__ import annotations

import io
import json

import pytest

from broccoli.core import browser as B
from broccoli.core import ocr
from broccoli.tools import ToolError, get_tool
from broccoli.tools import browser as TB


# ── 영수증 한글 OCR ─────────────────────────────────────────────
def _sample_image(size=(900, 500)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle([10, 10, 110, 60], fill=(0, 0, 0))
    return im


def test_prepare_image_applies_exif_orientation_and_contrast():
    from PIL import Image
    im = _sample_image()
    # 휴대폰 세로 사진처럼: 저장 픽셀은 옆으로 누워 있고 EXIF Orientation=6(시계 90도 회전)
    stored = im.rotate(90, expand=True)
    exif = stored.getexif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    stored.save(buf, format="JPEG", quality=90, exif=exif)

    prepared, suffix = ocr.prepare_image(buf.getvalue(), ".jpg")
    assert suffix == ".png"
    out = Image.open(io.BytesIO(prepared))
    assert out.size == (1800, 1000) and out.mode == "L"   # 회전 복원(900x500) + 2배 확대 + 회색
    # 회전이 풀려 검은 상자가 다시 왼쪽 위에 온다
    assert out.getpixel((60, 60)) < 80
    assert out.getpixel((1700, 900)) > 200


def test_prepare_image_flattens_transparency_on_white():
    from PIL import Image
    im = Image.new("RGBA", (1200, 600), (0, 0, 0, 0))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    prepared, suffix = ocr.prepare_image(buf.getvalue(), ".png")
    assert suffix == ".png"
    out = Image.open(io.BytesIO(prepared))
    assert out.size == (1200, 600) and out.getpixel((600, 300)) > 240


def test_prepare_image_keeps_already_normal_image_bytes():
    from PIL import Image
    im = Image.new("RGB", (1200, 700), (255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=85)
    raw = buf.getvalue()
    assert ocr.prepare_image(raw, ".jpg") == (raw, ".jpg")


def test_image_to_text_prepares_image_before_windows_ocr(monkeypatch):
    seen = {}

    def fake_prepare(raw, suffix=".png"):
        seen["prepared_input"] = (raw, suffix)
        return b"PREPARED-PNG", ".png"

    def fake_run(script, args, *, timeout):
        path = args[0]
        seen["suffix"] = path.rsplit(".", 1)[-1]
        with open(path, "rb") as fh:
            seen["bytes"] = fh.read()
        return "가평주유소 합계 273,000원"

    monkeypatch.setattr(ocr, "available", lambda: "windows")
    monkeypatch.setattr(ocr, "prepare_image", fake_prepare)
    monkeypatch.setattr(ocr, "_run_winrt", fake_run)
    assert ocr.image_to_text(b"RAW-JPEG", ".jpg") == "가평주유소 합계 273,000원"
    assert seen["prepared_input"] == (b"RAW-JPEG", ".jpg")
    assert seen["bytes"] == b"PREPARED-PNG" and seen["suffix"] == "png"


def test_winrt_uses_korean_language_pack_and_utf8_fallback_decode():
    assert "ko($|-)" in ocr._WINRT_PROBE_PS
    assert "ko($|-)" in ocr._WINRT_IMAGE_PS and "ko($|-)" in ocr._WINRT_PDF_PS
    assert "TryCreateFromUserProfileLanguages" not in ocr._WINRT_IMAGE_PS
    assert "TryCreateFromUserProfileLanguages" not in ocr._WINRT_PDF_PS
    # PowerShell 이 CP949 로 내보낸 경우에도 한글이 깨지지 않는다
    raw = json.dumps({"text": "가평주유소 합계 273,000원"}, ensure_ascii=False).encode("cp949")
    assert ocr._parse_json_line(raw) == {"text": "가평주유소 합계 273,000원"}
    assert ocr._decode_output("문자열") == "문자열"


def test_fs_read_image_passes_raw_bytes_to_ocr(settings, tmp_path, monkeypatch):
    from broccoli.tools import fs as fs_tools
    img = tmp_path / "영수증.jpg"
    img.write_bytes(b"\xff\xd8\xff\xe0FAKE")
    seen = {}

    def fake_image_to_text(raw, suffix=".png", **kw):
        seen["raw"], seen["suffix"] = raw, suffix
        return "가평주유소 273,000원"

    monkeypatch.setattr(fs_tools.ocr, "config_from", lambda conn: {"enabled": True, "max_pages": 20})
    monkeypatch.setattr(fs_tools.ocr, "image_to_text", fake_image_to_text)
    from broccoli.tools import ToolContext
    ctx = ToolContext(allowed_folders=[str(tmp_path)])
    out = get_tool("fs_read").handler({"path": str(img)}, ctx)
    assert out["ocr"] is True and "273,000원" in out["text"]
    assert seen == {"raw": b"\xff\xd8\xff\xe0FAKE", "suffix": ".jpg"}


# ── Gmail 보내기 버튼 클릭 매칭 ─────────────────────────────────────
def test_click_matching_strips_bidi_control_characters_in_labels_and_text():
    els = [
        {"ref": "e1", "tag": "div", "role": "button",
         "text": "\u202a보내기\u202c\u200f",
         "label": "\u200e보내기 (Ctrl+Enter)\u202b",
         "placeholder": "", "href": ""},
        {"ref": "e2", "tag": "button", "role": "", "text": "취소", "label": "", "placeholder": "", "href": ""},
    ]
    idx, el = TB.find_target(els, None, "보내기")
    assert idx == 0 and el["ref"] == "e1"
    # 모델이 건넨 글자에 제어 문자가 섞여도 같은 요소를 찾는다
    idx2, _ = TB.find_target(els, None, "\u202a보내기\u202c\u200e")
    assert idx2 == 0
    # exact 매칭도 제어 문자를 지운 값끼리 비교한다
    idx3, _ = TB.find_target(els, None, "\u202a보내기\u202c", exact=True)
    assert idx3 == 0


def test_snapshot_script_cleans_control_chars_and_reads_data_tooltip():
    js = B.SNAPSHOT_SCRIPT
    assert r"/[\u200e\u200f\u202a-\u202e]/g" in js
    assert "function clean(value)" in js
    assert "el.getAttribute('aria-label') || el.getAttribute('data-tooltip')" in js or \
           "el.getAttribute('aria-label') || el.getAttribute('data-tooltip') ||" in js
    # 보내기 버튼 우선 수집부도 정리된 글자로 판별한다
    send_part = js[js.index("sendSel"):js.index("querySelectorAll(sel)")]
    assert "clean(" in send_part


def test_click_tool_error_mentions_candidates_without_control_chars():
    els = [{"ref": "e1", "tag": "button", "role": "", "text": "\u202a저장\u202c", "label": "", "placeholder": "", "href": ""}]
    with pytest.raises(ToolError) as excinfo:
        TB.find_target(els, None, "삭제")
    assert "「삭제」" in str(excinfo.value)
