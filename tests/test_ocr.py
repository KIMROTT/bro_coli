"""v0.5.0 확장 1차(파트 B) — OCR(이미지·스캔 PDF 글자 추출): 백엔드 판정·첨부·KB 연동·설정.

실제 PowerShell·WinRT 는 부르지 않는다(백엔드 함수 monkeypatch). 실제 동작 확인은 수동 검증(PROGRESS 기록).
"""

from __future__ import annotations

import io
import zipfile

import pytest

from broccoli.core import attachments, kb, ocr
from broccoli.db.connection import connect
from broccoli.secrets.vault import Vault

# conftest 의 autouse 픽스처가 ocr.available 을 '백엔드 없음'으로 바꾸므로, 판정 테스트용 원본을 미리 잡아 둔다.
_REAL_AVAILABLE = ocr.available


def make_pdf(text: str) -> bytes:
    """글자층이 있는 최소 1페이지 PDF(ASCII 전용). text="" 면 글자층 없는 스캔 PDF 흉내."""
    stream = ("BT /F1 12 Tf 72 720 Td (" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj ET\n")
    content = stream.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(out)


def tiny_png() -> bytes:
    """1x1 PNG 바이트(매직바이트 sniff 용)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w"):
        pass
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


# ── 1. 백엔드 판정 ──────────────────────────────────────────────
def test_backend_detection_prefers_windows_then_rapidocr_then_none(monkeypatch):
    # Windows: win32 + powershell 존재 + WinRT OCR 언어 확인
    monkeypatch.setattr(ocr.sys, "platform", "win32")
    monkeypatch.setattr(ocr, "_powershell_exe", lambda: "powershell.exe")
    monkeypatch.setattr(ocr, "_winrt_ocr_ready", lambda timeout=10.0: True)
    monkeypatch.setattr(ocr, "_rapidocr_available", lambda: True)
    assert ocr._detect_backend() == "windows"

    # WinRT 확인 실패 → rapidocr 가 있으면 rapidocr
    monkeypatch.setattr(ocr, "_winrt_ocr_ready", lambda timeout=10.0: False)
    assert ocr._detect_backend() == "rapidocr"

    # Windows 가 아니면(플랫폼) rapidocr 만 본다
    monkeypatch.setattr(ocr.sys, "platform", "linux")
    monkeypatch.setattr(ocr, "_rapidocr_available", lambda: False)
    assert ocr._detect_backend() is None
    monkeypatch.setattr(ocr, "_rapidocr_available", lambda: True)
    assert ocr._detect_backend() == "rapidocr"


def test_available_caches_result(monkeypatch):
    monkeypatch.setattr(ocr, "available", _REAL_AVAILABLE)
    ocr.reset_cache()
    calls = {"n": 0}

    def fake_detect():
        calls["n"] += 1
        return "windows"

    monkeypatch.setattr(ocr, "_detect_backend", fake_detect)
    assert ocr.available() == "windows"
    assert ocr.available() == "windows"
    assert calls["n"] == 1            # 캐시 — 한 번만 판정
    ocr.reset_cache()
    assert ocr.available() == "windows" and calls["n"] == 2
    ocr.reset_cache()


# ── 2. 이미지 첨부 OCR ───────────────────────────────────────────
def test_image_attachment_gets_ocr_text(settings, monkeypatch):
    monkeypatch.setattr(ocr, "image_to_text", lambda raw, suffix=".png", timeout=20.0: "영수증 합계 4200원\n승인번호 1234")
    conn = connect(settings.db_path)
    try:
        meta = attachments.save_upload(settings, conn, tiny_png(), "receipt.png")
        assert meta["kind"] == "image" and meta["chars"] > 0
        row = conn.execute("SELECT text_content, chars, truncated FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
        assert "영수증 합계 4200원" in row["text_content"] and row["chars"] == len(row["text_content"])
        assert row["truncated"] == 0
    finally:
        conn.close()


def test_image_attachment_without_backend_keeps_text_content_none(settings):
    conn = connect(settings.db_path)
    try:
        meta = attachments.save_upload(settings, conn, tiny_png(), "photo.png")
        row = conn.execute("SELECT text_content, chars FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
        assert row["text_content"] is None and row["chars"] == 0      # conftest 기본: OCR 백엔드 없음
        assert meta["kind"] == "image"
    finally:
        conn.close()


def test_image_ocr_respects_max_file_chars_and_disable(settings, monkeypatch):
    calls = {"n": 0}

    def fake_ocr(raw, suffix=".png", timeout=20.0):
        calls["n"] += 1
        return "가" * 50

    monkeypatch.setattr(ocr, "image_to_text", fake_ocr)
    conn = connect(settings.db_path)
    try:
        client_meta = attachments.save_upload(settings, conn, tiny_png(), "long.png")
        row = conn.execute("SELECT text_content, chars, truncated FROM attachments WHERE id = ?", (client_meta["id"],)).fetchone()
        assert row["text_content"] == "가" * 50 and row["chars"] == 50 and row["truncated"] == 0
        # 글자 수 상한(attachments.max_file_chars)으로 자른다
        from broccoli.db import repo
        repo.set_setting(conn, "attachments.max_file_chars", 2000)  # 최소값
        # (상한을 작게 강제하기 위해 limits 를 monkeypatch)
        real_limits = attachments.limits
        monkeypatch.setattr(attachments, "limits", lambda c: {**real_limits(c), "max_file_chars": 10})
        meta2 = attachments.save_upload(settings, conn, tiny_png(), "long2.png")
        row2 = conn.execute("SELECT text_content, chars, truncated FROM attachments WHERE id = ?", (meta2["id"],)).fetchone()
        assert row2["text_content"] == "가" * 10 and row2["chars"] == 10 and row2["truncated"] == 1
        # ocr.enabled=false → OCR 함수를 부르지 않는다
        before = calls["n"]
        repo.set_setting(conn, "ocr.enabled", False)
        meta3 = attachments.save_upload(settings, conn, tiny_png(), "off.png")
        row3 = conn.execute("SELECT text_content FROM attachments WHERE id = ?", (meta3["id"],)).fetchone()
        assert calls["n"] == before and row3["text_content"] is None
    finally:
        conn.close()


# ── 3. 스캔 PDF 첨부 OCR ─────────────────────────────────────────
def test_scanned_pdf_attachment_uses_ocr_and_no_notice(settings, monkeypatch):
    seen = {}

    def fake_pdf_ocr(path, *, max_pages=20, timeout=120.0):
        seen["max_pages"] = max_pages
        seen["name"] = str(path)
        return "스캔 문서 본문: 계약 금액 4200만원"

    monkeypatch.setattr(ocr, "pdf_to_text", fake_pdf_ocr)
    conn = connect(settings.db_path)
    try:
        from broccoli.db import repo
        repo.set_setting(conn, "ocr.max_pages", 7)
        raw = make_pdf("")            # 글자층 없는 스캔 PDF 흉내
        assert attachments._pdf_text(raw) == ""
        meta = attachments.save_upload(settings, conn, raw, "scan.pdf")
        row = conn.execute("SELECT text_content, chars FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
        assert "4200만원" in row["text_content"] and row["chars"] > 0
        assert "notice" not in meta              # OCR 성공 → 안내 없음
        assert seen["max_pages"] == 7            # ocr.max_pages 가 pdf_to_text 인자로 전달된다
        assert seen["name"].lower().endswith(".pdf")
    finally:
        conn.close()


def test_scanned_pdf_attachment_keeps_notice_when_ocr_finds_nothing(settings, monkeypatch):
    monkeypatch.setattr(ocr, "pdf_to_text", lambda path, *, max_pages=20, timeout=120.0: "")
    conn = connect(settings.db_path)
    try:
        raw = make_pdf("")
        meta = attachments.save_upload(settings, conn, raw, "scan.pdf")
        row = conn.execute("SELECT text_content, chars FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
        assert row["text_content"] == "" and row["chars"] == 0
        assert "PDF 에서 글자를 찾지 못했어요" in meta.get("notice", "")
    finally:
        conn.close()


def test_pdf_with_text_layer_does_not_call_ocr(settings, monkeypatch):
    called = {"n": 0}

    def fake_pdf_ocr(path, *, max_pages=20, timeout=120.0):
        called["n"] += 1
        return "OCR 이 부르면 안 됨"

    monkeypatch.setattr(ocr, "pdf_to_text", fake_pdf_ocr)
    conn = connect(settings.db_path)
    try:
        raw = make_pdf("Quarterly budget report total 4200 USD for marketing")
        meta = attachments.save_upload(settings, conn, raw, "textlayer.pdf")
        row = conn.execute("SELECT text_content FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
        assert "Quarterly budget" in row["text_content"] and called["n"] == 0
    finally:
        conn.close()


# ── 4. KB 스캔 PDF OCR ──────────────────────────────────────────
def test_kb_scanned_pdf_uses_ocr_and_search_finds_it(tmp_path, settings, monkeypatch):
    folder = tmp_path / "스캔자료"
    folder.mkdir()
    (folder / "스캔.pdf").write_bytes(make_pdf(""))
    monkeypatch.setattr(ocr, "pdf_to_text", lambda path, *, max_pages=20, timeout=120.0: "한글스캔고유어 스캔 문서 내용입니다.")
    conn = connect(settings.db_path)
    try:
        source = kb.add_source(settings, conn, str(folder))
        kb.index_source(settings, source["id"], embedder=None)
        row = conn.execute("SELECT status, error FROM knowledge_docs WHERE rel_path = '스캔.pdf'").fetchone()
        assert row["status"] == "ok", dict(row)
        hits = kb.search(conn, "한글스캔고유어")["hits"]
        assert hits and hits[0]["rel_path"] == "스캔.pdf"
    finally:
        conn.close()


def test_kb_scanned_pdf_without_ocr_text_keeps_skip_reason(tmp_path, settings, monkeypatch):
    folder = tmp_path / "스캔자료2"
    folder.mkdir()
    (folder / "스캔.pdf").write_bytes(make_pdf(""))
    monkeypatch.setattr(ocr, "pdf_to_text", lambda path, *, max_pages=20, timeout=120.0: "")
    conn = connect(settings.db_path)
    try:
        source = kb.add_source(settings, conn, str(folder))
        kb.index_source(settings, source["id"], embedder=None)
        row = conn.execute("SELECT status, error FROM knowledge_docs WHERE rel_path = '스캔.pdf'").fetchone()
        assert row["status"] == "skipped" and row["error"] == "이미지 PDF(글자층 없음)"
    finally:
        conn.close()


def test_kb_ocr_disabled_or_max_pages_passed(tmp_path, settings, monkeypatch):
    folder = tmp_path / "스캔자료3"
    folder.mkdir()
    (folder / "스캔.pdf").write_bytes(make_pdf(""))
    calls = []

    def fake_pdf_ocr(path, *, max_pages=20, timeout=120.0):
        calls.append(max_pages)
        return "꺼짐확인용 텍스트입니다."

    monkeypatch.setattr(ocr, "pdf_to_text", fake_pdf_ocr)
    conn = connect(settings.db_path)
    try:
        source = kb.add_source(settings, conn, str(folder))
        kb.index_source(settings, source["id"], embedder=None)
        assert calls == [20]                     # 기본 max_pages 20
        # ocr.enabled=false → OCR 함수를 부르지 않고 skipped 사유 유지
        from broccoli.db import repo
        repo.set_setting(conn, "ocr.enabled", False)
        repo.set_setting(conn, "ocr.max_pages", 5)
        conn.execute("DELETE FROM knowledge_docs")   # 강제 재색인
        kb.index_source(settings, source["id"], embedder=None)
        assert calls == [20]                     # 늘지 않음
        row = conn.execute("SELECT status, error FROM knowledge_docs WHERE rel_path = '스캔.pdf'").fetchone()
        assert row["status"] == "skipped" and row["error"] == "이미지 PDF(글자층 없음)"
        # 다시 켜면 max_pages=5 가 전달된다
        repo.set_setting(conn, "ocr.enabled", True)
        conn.execute("DELETE FROM knowledge_docs")
        kb.index_source(settings, source["id"], embedder=None)
        assert calls == [20, 5]
    finally:
        conn.close()


# ── 5. 스크립트·설정 ────────────────────────────────────────────
def test_winrt_scripts_and_runner_static_checks():
    assert "Windows.Media.Ocr" in ocr._WINRT_IMAGE_PS and "Windows.Media.Ocr" in ocr._WINRT_PDF_PS
    assert "Windows.Data.Pdf" in ocr._WINRT_PDF_PS and "LoadFromFileAsync" in ocr._WINRT_PDF_PS
    assert "RenderToStreamAsync" in ocr._WINRT_PDF_PS
    assert "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8" in ocr._WINRT_IMAGE_PS
    assert "AvailableRecognizerLanguages" in ocr._WINRT_PROBE_PS
    import inspect
    src = inspect.getsource(ocr._run_winrt)
    assert "CREATE_NO_WINDOW" in src and "timeout=" in src and "-NonInteractive" in src
    assert 'PDDocument' not in ocr._WINRT_PDF_PS   # PDFBox 같은 외부 도구를 쓰지 않는다
    assert ocr.IMAGE_TIMEOUT_S == 20.0 and ocr.PDF_TIMEOUT_S == 120.0
    assert ocr.MAX_PAGES_LIMIT == 100


def test_ocr_functions_never_raise_and_return_empty_on_failure(monkeypatch):
    # 백엔드 없음(conftest 기본값) → 조용히 ""
    assert ocr.image_to_text(tiny_png(), ".png") == ""
    assert ocr.pdf_to_text("nope.pdf") == ""
    # _parse_json_line 견고성
    assert ocr._parse_json_line(b'garbage\n{"text": "ok"}\n') == {"text": "ok"}
    assert ocr._parse_json_line(b"") == {}
    assert ocr._parse_json_line(b"not json") == {}
    # 빠진 경로·빈 바이트도 예외 없음
    assert ocr.image_to_text(b"", ".png") == ""
    assert ocr.pdf_to_text("") == ""


def test_ocr_settings_api_and_ui(client, auth, settings):
    assert ocr.config_from(None) == {"enabled": True, "max_pages": 20}
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"].get("ocr.enabled") is None and snap["settings"].get("ocr.max_pages") is None   # 기본값은 저장 전
    r = client.put("/api/settings", headers=auth, json={"ocr.enabled": False, "ocr.max_pages": 12})
    assert r.status_code == 200, r.text
    assert r.json()["settings"]["ocr.enabled"] is False and r.json()["settings"]["ocr.max_pages"] == 12
    got = client.get("/api/settings", headers=auth).json()["settings"]
    assert got["ocr.enabled"] is False and got["ocr.max_pages"] == 12
    for bad in (0, 101, -1, "abc", True, 1.5):
        assert client.put("/api/settings", headers=auth, json={"ocr.max_pages": bad}).status_code == 422, bad
    for bad in ("yes", 1, None):
        assert client.put("/api/settings", headers=auth, json={"ocr.enabled": bad}).status_code == 422, bad
    conn = connect(settings.db_path)
    try:
        assert ocr.config_from(conn) == {"enabled": False, "max_pages": 12}
    finally:
        conn.close()
    js = client.get("/settings.js").text
    assert "이미지·스캔 PDF 글자 추출(OCR)" in js and "OCR 최대 페이지" in js
    assert '"ocr.enabled"' in js and '"ocr.max_pages"' in js
