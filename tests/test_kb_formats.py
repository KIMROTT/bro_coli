"""v0.5.0 확장 1차(A) — 내 자료(KB) 입력 형식 확장: DOCX·XLSX·PPTX·HTML·CSV·HWPX + 기존 PDF·MD·TXT."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from broccoli.core import attachments, docs_text, hwpx_engine, kb
from broccoli.db.connection import connect


# ── 픽스처(테스트 안에서 직접 생성) ─────────────────────────
def make_docx(*paragraphs: str) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = '<?xml version="1.0" encoding="UTF-8"?><w:document><w:body>' + body + "</w:body></w:document>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def make_xlsx(rows: list[list[str]]) -> bytes:
    shared: list[str] = []
    index: dict[str, int] = {}
    sheet_rows = []
    for row in rows:
        cells = []
        for value in row:
            if value not in index:
                index[value] = len(shared)
                shared.append(value)
            cells.append(f'<c t="s"><v>{index[value]}</v></c>')
        sheet_rows.append("<row>" + "".join(cells) + "</row>")
    sst = "".join(f"<si><t>{s}</t></si>" for s in shared)
    sheet = ('<?xml version="1.0" encoding="UTF-8"?><worksheet><sheetData>' + "".join(sheet_rows)
             + "</sheetData></worksheet>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", f"<sst>{sst}</sst>")
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def make_pptx(*paragraphs: str) -> bytes:
    body = "".join(f"<a:p><a:r><a:t>{p}</a:t></a:r></a:p>" for p in paragraphs)
    xml = '<?xml version="1.0" encoding="UTF-8"?><p:sld><p:cSld><p:spTree><p:sp><p:txBody>' + body + "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ppt/slides/slide1.xml", xml)
    return buf.getvalue()


def make_hwpx(tmp_path: Path, name: str, markdown: str) -> Path:
    target = tmp_path / name
    hwpx_engine.create_from_markdown(markdown, target, style="plain")
    return target


# ── 1. 공용 추출기 ──────────────────────────────────────────
def test_docs_text_extracts_new_formats():
    assert "계약서 본문입니다" in docs_text.extract_office_text(make_docx("계약서 본문입니다"), "docx")
    xlsx = docs_text.extract_office_text(make_xlsx([["항목", "금액"], ["광고비", "4200"]]), "xlsx")
    assert "[시트 1]" in xlsx and "항목\t금액" in xlsx and "광고비\t4200" in xlsx
    assert "발표 슬라이드 제목" in docs_text.extract_office_text(make_pptx("발표 슬라이드 제목"), "pptx")

    html_raw = ("<html><head><title>숨김제목</title><style>.x{color:red}</style></head><body>"
                "<h1>회의 안내</h1><p>첫째 문단</p><script>var secret = '스크립트내용';</script>"
                "<div>둘째 문단</div></body></html>").encode("utf-8")
    html_text = docs_text.extract_html_text(html_raw)
    assert "회의 안내" in html_text and "첫째 문단" in html_text and "둘째 문단" in html_text
    assert "스크립트내용" not in html_text and "color:red" not in html_text
    assert "회의 안내\n" in html_text or "\n회의 안내" in html_text   # 블록 태그에서 줄바꿈

    csv_raw = "이름,부서\n김콜리,개발팀\n".encode("cp949")
    csv_text = docs_text.extract_csv_text(csv_raw)
    assert csv_text.splitlines()[0] == "이름,부서" and "김콜리,개발팀" in csv_text
    assert docs_text.extract_csv_text(b"\xef\xbb\xbfa,b\n1,2\n").startswith("a,b")


def test_docs_text_hwpx_combines_paragraphs_and_tables(tmp_path: Path):
    path = make_hwpx(tmp_path, "표문서.hwpx", "# 분기 보고\n\n첫 문단 내용입니다.\n\n| 항목 | 금액 |\n| --- | --- |\n| 광고비 | 4200 |\n")
    text = docs_text.extract_hwpx_text(path)
    assert "첫 문단 내용입니다." in text
    assert "항목\t금액" in text and "광고비\t4200" in text     # 표는 행 단위 · 셀 탭 구분
    assert text.index("첫 문단 내용입니다.") < text.index("항목\t금액")   # 문단 → 표 순서


def test_docs_text_strict_errors_are_korean_messages(tmp_path: Path):
    # 손상 zip
    with pytest.raises(docs_text.DocsTextError) as e1:
        docs_text.extract_office_text(b"PK\x03\x04 broken zip bytes", "docx")
    assert "손상" in str(e1.value)
    # 필수 멤버 없음
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/other.xml", "<x/>")
    with pytest.raises(docs_text.DocsTextError) as e2:
        docs_text.extract_office_text(buf.getvalue(), "docx")
    assert "word/document.xml" in str(e2.value)
    # 암호 zip(flag bit 0) — 로컬 헤더와 중앙 디렉터리 헤더 모두에 비트를 세운다
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as zf:
        zf.writestr("word/document.xml", "<w:p><w:r><w:t>x</w:t></w:r></w:p>")
    raw = bytearray(buf2.getvalue())
    raw[6] |= 0x1                                           # 로컬 파일 헤더 flag
    cd = raw.find(b"PK\x01\x02")                            # 중앙 디렉터리 헤더 flag(오프셋 8)
    assert cd > 0
    raw[cd + 8] |= 0x1
    with pytest.raises(docs_text.DocsTextError) as e3:
        docs_text.extract_office_text(bytes(raw), "docx")
    assert "암호" in str(e3.value)
    # 지원하지 않는 형식
    with pytest.raises(docs_text.DocsTextError):
        docs_text.extract_office_text(b"x", "hwp")


def test_attachments_lenient_mode_keeps_regression():
    raw = make_docx("안녕하세요 첨부 본문")
    assert "안녕하세요" in attachments._docx_text(raw)
    assert attachments._docx_text(b"PK\x03\x04 broken") == ""            # 손상 zip → 예외 없이 ""
    assert attachments.extract_text("docx", b"not a zip", 1000) == ("", False)
    assert attachments.extract_text("xlsx", make_xlsx([["셀값"]])[0:0] or b"broken", 1000) == ("", False)
    text, truncated = attachments.extract_text("pptx", make_pptx("슬라이드 본문"), 1000)
    assert "슬라이드 본문" in text and truncated is False


# ── 2. KB 색인 + 검색(혼합 폴더) ────────────────────────────
def test_kb_indexes_and_searches_all_new_formats(tmp_path: Path, settings):
    folder = tmp_path / "혼합자료"
    folder.mkdir()
    (folder / "계약서.docx").write_bytes(make_docx("계약서고유어 조항에 따라 대금을 지급합니다."))
    (folder / "예산.xlsx").write_bytes(make_xlsx([["항목", "금액"], ["스프레드시트고유어", "4200"]]))
    (folder / "발표.pptx").write_bytes(make_pptx("프레젠테이션고유어 슬라이드 내용입니다."))
    (folder / "안내.html").write_text("<html><body><h1>공지</h1><p>웹페이지고유어 안내문입니다.</p>"
                                       "<script>무시할스크립트</script></body></html>", encoding="utf-8")
    (folder / "명단.csv").write_text("이름,비고\n김콜리,시에스브이고유어\n", encoding="utf-8")
    make_hwpx(folder, "보고서.hwpx", "# 보고\n\n한글문서고유어 내용이 들어 있습니다.\n")
    (folder / "메모.md").write_text("# 메모\n\n마크다운고유어 기록입니다.\n", encoding="utf-8")
    (folder / "평문.txt").write_text("텍스트고유어 파일 내용입니다.\n", encoding="utf-8")

    conn = connect(settings.db_path)
    try:
        source = kb.add_source(settings, conn, str(folder))
        kb.index_source(settings, source["id"], embedder=None)
        rows = {r["rel_path"]: dict(r) for r in conn.execute(
            "SELECT rel_path, ext, status, error FROM knowledge_docs WHERE source_id = ?", (source["id"],)).fetchall()}
        assert len(rows) == 8, rows
        for rel, row in rows.items():
            assert row["status"] == "ok", (rel, row)
        expect = {
            "계약서.docx": "계약서고유어", "예산.xlsx": "스프레드시트고유어", "발표.pptx": "프레젠테이션고유어",
            "안내.html": "웹페이지고유어", "명단.csv": "시에스브이고유어", "보고서.hwpx": "한글문서고유어",
            "메모.md": "마크다운고유어", "평문.txt": "텍스트고유어",
        }
        for rel, token in expect.items():
            res = kb.search(conn, token)
            hits = res["hits"]
            assert hits and hits[0]["rel_path"] == rel, (rel, token, hits[:2])
        assert kb.search(conn, "무시할스크립트")["hits"] == []     # html script 내용은 색인하지 않는다
    finally:
        conn.close()


def test_kb_skip_and_error_reasons_are_korean(tmp_path: Path, settings):
    folder = tmp_path / "오류자료"
    folder.mkdir()
    (folder / "손상.docx").write_bytes(b"PK\x03\x04 this is not a real zip")
    (folder / "빈문서.docx").write_bytes(make_docx(""))
    (folder / "빈웹.html").write_bytes(b"<html><body><script>only()</script></body></html>")
    (folder / "빈표.csv").write_bytes(b"   \n")
    # 빈 hwpx: 한글 엔진이 만들어 주는 최소 문서를 빈 본문으로 흉내(내용 없는 hwpx zip)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("mimetype", "application/hwp+zip")
        zf.writestr("Contents/content.hpf", "<hpf/>")
    (folder / "빈한글.hwpx").write_bytes(buf.getvalue())
    (folder / "레거시.hwp").write_bytes(b"hwp legacy binary")
    (folder / "정상.txt").write_text("정상텍스트고유어 파일입니다.\n", encoding="utf-8")

    conn = connect(settings.db_path)
    try:
        source = kb.add_source(settings, conn, str(folder))
        result = kb.index_source(settings, source["id"], embedder=None)
        assert result["status"] == "ready"
        rows = {r["rel_path"]: dict(r) for r in conn.execute(
            "SELECT rel_path, status, error FROM knowledge_docs WHERE source_id = ?", (source["id"],)).fetchall()}
        assert set(rows) == {"손상.docx", "빈문서.docx", "빈웹.html", "빈표.csv", "빈한글.hwpx", "정상.txt"}   # .hwp 구형은 범위 밖
        assert rows["손상.docx"]["status"] == "error" and "손상" in rows["손상.docx"]["error"]
        assert rows["빈문서.docx"]["status"] == "skipped" and rows["빈문서.docx"]["error"] == "빈 문서(글자 없음)"
        assert rows["빈웹.html"]["status"] == "skipped" and rows["빈웹.html"]["error"] == "빈 문서(글자 없음)"
        assert rows["빈표.csv"]["status"] == "skipped" and rows["빈표.csv"]["error"] == "빈 문서(내용 없음)"
        assert rows["빈한글.hwpx"]["status"] in ("error", "skipped") and rows["빈한글.hwpx"]["error"]
        assert rows["정상.txt"]["status"] == "ok"
    finally:
        conn.close()


def test_kb_ui_mentions_new_formats(client):
    js = client.get("/kb.js").text
    assert "PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX" in js
    assert "글자층이 없는 스캔 PDF(OCR 불가 시)" in js and "손상된 오피스 문서" in js
    assert "PDF·MD·TXT 만 색인합니다" not in js
    assert "PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX" in kb.__doc__.splitlines()[2]


def test_v11_to_v12_migration_widens_kb_ext_and_keeps_chunks(tmp_path: Path):
    """v0.5.0: v11 DB 업그레이드 — 새 ext 허용, 기존 문서·문단 보존, 백업 생성(v0.6.4: 현재 스키마 13)."""
    from broccoli.config import SCHEMA_VERSION
    from broccoli.db.migrate import current_version, init_db

    db = tmp_path / "data" / "broccoli.db"
    assert init_db(db) == SCHEMA_VERSION == 13
    conn = connect(db)
    try:
        # v11 상태로 되돌린다: knowledge_docs 를 좁은 CHECK 표로 교체 + 버전 11
        now = "2026-12-17T00:00:00+09:00"
        conn.execute("INSERT INTO knowledge_sources(id,path,alias,status,created_at) VALUES('s1',?,?, 'ready', ?)",
                     (str(tmp_path), "자료", now))
        conn.execute("DELETE FROM knowledge_chunks")
        conn.execute("DELETE FROM knowledge_docs")
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("DROP TABLE knowledge_docs")
        conn.execute("""CREATE TABLE knowledge_docs (
            id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES knowledge_sources(id) ON DELETE CASCADE,
            rel_path TEXT NOT NULL, title TEXT,
            ext TEXT NOT NULL CHECK (ext IN ('pdf','md','txt')),
            size_bytes INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, content_hash TEXT,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','skipped','error')),
            error TEXT, indexed_at TEXT NOT NULL, UNIQUE (source_id, rel_path))""")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("INSERT INTO knowledge_docs(id,source_id,rel_path,title,ext,size_bytes,mtime_ns,chunk_count,status,indexed_at) "
                     "VALUES('d1','s1','기존.md','기존','md',10,1,1,'ok',?)", (now,))
        conn.execute("INSERT INTO knowledge_chunks(doc_id,chunk_no,heading,text,char_count) VALUES('d1',1,NULL,'기존 문단입니다',8)")
        conn.execute("UPDATE schema_version SET version = 11")
    finally:
        conn.close()

    assert init_db(db) == SCHEMA_VERSION
    assert list(db.parent.glob("broccoli.db.bak-*")), "v11→최신 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        assert current_version(conn) == SCHEMA_VERSION
        assert conn.execute("SELECT COUNT(*) FROM knowledge_docs WHERE id='d1'").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM knowledge_chunks WHERE doc_id='d1'").fetchone()[0] == 1   # CASCADE 로 지워지지 않음
        # 새 ext 가 이제 들어간다
        conn.execute("INSERT INTO knowledge_docs(id,source_id,rel_path,title,ext,size_bytes,mtime_ns,chunk_count,status,indexed_at) "
                     "VALUES('d2','s1','새.docx','새','docx',10,1,0,'ok',?)", (now,))
        assert conn.execute("SELECT ext FROM knowledge_docs WHERE id='d2'").fetchone()[0] == "docx"
        # 외래키는 다시 켜져 있다
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert init_db(db) == SCHEMA_VERSION   # 멱등
    finally:
        conn.close()
