"""오피스·웹 문서 텍스트 추출 공용 모듈 (v0.5.0 확장 1차).

- 첨부(`core/attachments.py`)와 내 자료(`core/kb.py`)가 함께 쓴다. 새 의존성 없음(표준 라이브러리만).
- DOCX/XLSX/PPTX: zipfile + XML 정규식 파서. 엄격 모드(`extract_office_text`)는 손상 zip·필수 멤버 없음·
  암호 zip·zip 예산 초과를 `DocsTextError`(한국어 메시지)로 올린다. 관대 모드(`_docx_text` 등)는 예외 대신 "".
- HTML: `html.parser` 로 script/style 내용을 빼고 블록 태그에서 줄바꿈.
- CSV: utf-8-sig → utf-8 → cp949 순 디코드(행 구분 줄바꿈 유지).
- HWPX: 번들 kordoc(`hwpx_engine.extract`)의 문단과 표(행 단위, 셀 탭 구분)를 합친다.
"""

from __future__ import annotations

import html
import io
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path

MAX_OFFICE_MEMBERS = 5000
MAX_OFFICE_MEMBER_BYTES = 20 * 1024 * 1024
MAX_OFFICE_TOTAL_BYTES = 100 * 1024 * 1024

ERR_CORRUPT = "손상되었거나 오피스 문서가 아닌 파일이에요(zip 구조를 읽지 못했어요)."
ERR_ENCRYPTED = "암호가 걸린 오피스 문서는 읽을 수 없어요."
ERR_TOO_BIG = "오피스 문서 구조가 너무 커서(항목·압축 해제 크기 상한 초과) 읽지 않았어요."


class DocsTextError(ValueError):
    """문서 텍스트를 읽지 못했을 때 — 한국어 사유 메시지."""


# ── 공통 도우미 ─────────────────────────────────────────────
def normalize_text(text: str) -> str:
    text = html.unescape(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# 예전 이름 호환(첨부 모듈이 그대로 재사용)
_normalize_text = normalize_text


def strip_xml_tags(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment or ""))


_strip_xml_tags = strip_xml_tags


def decode_text_bytes(raw: bytes) -> str:
    """BOM utf-8-sig → utf-8 → cp949 순으로 디코드(마지막은 대체 문자 허용)."""
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


# ── 오피스(zip + XML) ───────────────────────────────────────
def _check_zip_budget(zf: zipfile.ZipFile, *, max_members: int | None = None,
                      max_member_bytes: int | None = None,
                      max_total_bytes: int | None = None) -> None:
    """DOCX/XLSX/PPTX zip bomb 방어 — 압축 해제 선언 크기·항목 수 상한."""
    members_limit = MAX_OFFICE_MEMBERS if max_members is None else int(max_members)
    member_limit = MAX_OFFICE_MEMBER_BYTES if max_member_bytes is None else int(max_member_bytes)
    total_limit = MAX_OFFICE_TOTAL_BYTES if max_total_bytes is None else int(max_total_bytes)
    infos = zf.infolist()
    if len(infos) > members_limit:
        raise ValueError("office zip members too many")
    total = 0
    for info in infos:
        if info.flag_bits & 0x1:
            raise ValueError("encrypted office zip")
        size = int(info.file_size or 0)
        if size > member_limit:
            raise ValueError("office xml member too large")
        total += max(0, size)
        if total > total_limit:
            raise ValueError("office xml uncompressed total too large")


def _zip_text(zf: zipfile.ZipFile, name: str, *, max_member_bytes: int | None = None) -> str:
    limit = MAX_OFFICE_MEMBER_BYTES if max_member_bytes is None else int(max_member_bytes)
    info = zf.getinfo(name)
    if int(info.file_size or 0) > limit:
        raise ValueError("office xml member too large")
    return zf.read(name).decode("utf-8", "replace")


def _open_zip(raw: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocsTextError(ERR_CORRUPT) from exc


def _budget_or_raise(zf: zipfile.ZipFile, *, max_members: int | None, max_member_bytes: int | None,
                     max_total_bytes: int | None) -> None:
    try:
        _check_zip_budget(zf, max_members=max_members, max_member_bytes=max_member_bytes,
                          max_total_bytes=max_total_bytes)
    except ValueError as exc:
        raise DocsTextError(ERR_ENCRYPTED if "encrypted" in str(exc) else ERR_TOO_BIG) from exc


def _docx_strict(raw: bytes, *, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    with _open_zip(raw) as zf:
        _budget_or_raise(zf, max_members=max_members, max_member_bytes=max_member_bytes,
                         max_total_bytes=max_total_bytes)
        if "word/document.xml" not in zf.namelist():
            raise DocsTextError("DOCX 안에 본문(word/document.xml)이 없어요.")
        xml = _zip_text(zf, "word/document.xml", max_member_bytes=max_member_bytes)
    paragraphs = []
    for para in re.split(r"</w:p>", xml):
        if para.lstrip().startswith("<?xml") and "<w:t" not in para:
            continue
        text = "".join(strip_xml_tags(m) for m in re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", para, flags=re.S))
        if text.strip():
            paragraphs.append(text)
    return "\n".join(paragraphs)


def _xlsx_strict(raw: bytes, *, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    with _open_zip(raw) as zf:
        _budget_or_raise(zf, max_members=max_members, max_member_bytes=max_member_bytes,
                         max_total_bytes=max_total_bytes)
        names = zf.namelist()
        if not any(n.startswith("xl/") for n in names):
            raise DocsTextError("XLSX 안에 시트(xl/) 구조가 없어요.")
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            sxml = _zip_text(zf, "xl/sharedStrings.xml", max_member_bytes=max_member_bytes)
            for si in re.findall(r"<si>(.*?)</si>", sxml, flags=re.S):
                shared.append("".join(strip_xml_tags(m) for m in re.findall(r"<t(?:\s[^>]*)?>(.*?)</t>", si, flags=re.S)))
        sheets = sorted((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                        key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        out: list[str] = []
        for no, name in enumerate(sheets, start=1):
            xml = _zip_text(zf, name, max_member_bytes=max_member_bytes)
            rows_out: list[str] = []
            for row in re.findall(r"<row(?:\s[^>]*)?>(.*?)</row>", xml, flags=re.S):
                cells: list[str] = []
                for cell in re.findall(r"<c(\s[^>]*)?>(.*?)</c>", row, flags=re.S):
                    attrs, inner = cell[0] or "", cell[1]
                    v = re.search(r"<v(?:\s[^>]*)?>(.*?)</v>", inner, flags=re.S)
                    raw_v = strip_xml_tags(v.group(1)) if v else ""
                    if 't="s"' in attrs and raw_v.isdigit() and int(raw_v) < len(shared):
                        cells.append(shared[int(raw_v)])
                    elif 't="inlineStr"' in attrs:
                        cells.append("".join(strip_xml_tags(t) for t in re.findall(r"<t(?:\s[^>]*)?>(.*?)</t>", inner, flags=re.S)))
                    else:
                        cells.append(raw_v)
                if any(c.strip() for c in cells):
                    rows_out.append("\t".join(cells).rstrip())
            if rows_out:
                out.append(f"[시트 {no}]\n" + "\n".join(rows_out))
        return "\n\n".join(out)


def _pptx_strict(raw: bytes, *, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    with _open_zip(raw) as zf:
        _budget_or_raise(zf, max_members=max_members, max_member_bytes=max_member_bytes,
                         max_total_bytes=max_total_bytes)
        names = zf.namelist()
        slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                        key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        if not slides:
            raise DocsTextError("PPTX 안에 슬라이드가 없어요.")
        out: list[str] = []
        for no, name in enumerate(slides, start=1):
            xml = _zip_text(zf, name, max_member_bytes=max_member_bytes)
            paras: list[str] = []
            for para in re.split(r"</a:p>", xml):
                text = " ".join(strip_xml_tags(m) for m in re.findall(r"<a:t(?:\s[^>]*)?>(.*?)</a:t>", para, flags=re.S))
                if text.strip():
                    paras.append(text)
            if paras:
                out.append(f"[슬라이드 {no}]\n" + "\n".join(paras))
        return "\n\n".join(out)


_OFFICE_STRICT = {"docx": _docx_strict, "xlsx": _xlsx_strict, "pptx": _pptx_strict}


def extract_office_text(raw: bytes, ext: str) -> str:
    """DOCX/XLSX/PPTX 본문 텍스트(엄격 모드). 손상·암호·예산 초과·필수 멤버 없음 → DocsTextError."""
    key = str(ext or "").lower().lstrip(".")
    fn = _OFFICE_STRICT.get(key)
    if fn is None:
        raise DocsTextError("지원하지 않는 오피스 형식이에요.")
    return fn(raw)


# 관대 모드(첨부 호환): 실패하면 빈 문자열. 예산 상한은 인자로 덮어쓸 수 있다(기존 테스트 호환).
def _lenient(fn, raw: bytes, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    try:
        return fn(raw, max_members=max_members, max_member_bytes=max_member_bytes, max_total_bytes=max_total_bytes)
    except (DocsTextError, KeyError, zipfile.BadZipFile, OSError, ValueError):
        return ""


def docx_text(raw: bytes, *, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    return _lenient(_docx_strict, raw, max_members, max_member_bytes, max_total_bytes)


def xlsx_text(raw: bytes, *, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    return _lenient(_xlsx_strict, raw, max_members, max_member_bytes, max_total_bytes)


def pptx_text(raw: bytes, *, max_members=None, max_member_bytes=None, max_total_bytes=None) -> str:
    return _lenient(_pptx_strict, raw, max_members, max_member_bytes, max_total_bytes)


# ── HTML ────────────────────────────────────────────────────
_HTML_SKIP = frozenset({"script", "style", "noscript", "template", "svg"})
_HTML_BLOCK = frozenset({
    "p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article", "header", "footer", "aside",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "hr", "main", "nav", "dt", "dd", "figure",
})


class _HtmlTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = str(tag or "").lower()
        if tag in _HTML_SKIP:
            self._skip += 1
            return
        if tag in _HTML_BLOCK:
            self._parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if str(tag or "").lower() in _HTML_BLOCK:
            self._parts.append("\n")

    def handle_endtag(self, tag):
        tag = str(tag or "").lower()
        if tag in _HTML_SKIP:
            self._skip = max(0, self._skip - 1)
            return
        if tag in _HTML_BLOCK:
            self._parts.append("\n")
        elif tag in ("td", "th"):
            self._parts.append("\t")

    def handle_data(self, data):
        if self._skip == 0 and data:
            self._parts.append(data)

    def text(self) -> str:
        return normalize_text("".join(self._parts))


def extract_html_text(raw: bytes) -> str:
    """HTML 본문 텍스트 — script/style 제거, 블록 태그에서 줄바꿈."""
    parser = _HtmlTextParser()
    try:
        parser.feed(decode_text_bytes(raw))
        parser.close()
    except Exception:  # noqa: BLE001 — 깨진 HTML 도 읽을 수 있는 만큼만
        pass
    return parser.text()


# ── CSV ─────────────────────────────────────────────────────
def extract_csv_text(raw: bytes) -> str:
    """CSV 텍스트 — utf-8-sig → utf-8 → cp949 순 디코드, 행 구분(줄바꿈) 유지."""
    text = decode_text_bytes(raw).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ── HWPX (번들 kordoc) ──────────────────────────────────────
def extract_hwpx_text(path: Path | str) -> str:
    """HWPX 문단과 표(행 단위, 셀 탭 구분)를 합친 텍스트. 실패하면 DocsTextError."""
    from . import hwpx_engine

    try:
        data = hwpx_engine.extract(Path(path))
    except hwpx_engine.HwpxError as exc:
        raise DocsTextError(str(exc)) from None
    except Exception as exc:  # noqa: BLE001 — 예상 못 한 워커 오류도 사유로 남긴다
        raise DocsTextError(f"한글 문서를 읽지 못했어요: {exc}") from None
    parts: list[str] = []
    for paragraph in data.get("paragraphs") or []:
        text = str(paragraph or "").strip()
        if text:
            parts.append(text)
    for rows in data.get("tables") or []:
        for row in rows or []:
            cells = [" ".join(str(cell or "").split()) for cell in (row or [])]
            line = "\t".join(cells).rstrip()
            if line.strip():
                parts.append(line)
    return normalize_text("\n".join(parts))


__all__ = [
    "DocsTextError", "MAX_OFFICE_MEMBERS", "MAX_OFFICE_MEMBER_BYTES", "MAX_OFFICE_TOTAL_BYTES",
    "normalize_text", "strip_xml_tags", "decode_text_bytes",
    "extract_office_text", "extract_html_text", "extract_csv_text", "extract_hwpx_text",
    "docx_text", "xlsx_text", "pptx_text",
]
