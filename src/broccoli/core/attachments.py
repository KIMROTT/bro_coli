"""첨부(이미지·파일) — 업로드 검증·저장·텍스트 추출·LLM 메시지 주입 (M3-7).

- 이미지: PNG/JPEG/WebP/GIF(매직바이트로 확인), 장당 10MB, 메시지당 최대 N장. 모델에는 실제 이미지 파트로 보낸다.
- 파일: 텍스트/코드(UTF-8→CP949) · PDF(pypdf) · DOCX/XLSX/PPTX(내장 zipfile+XML) 에서 글자를 뽑아 텍스트로 붙인다.
- 원본은 `<데이터 폴더>/attachments/<att_id>.<ext>` 에 두고 메타는 DB `attachments` 테이블에 남긴다.
- 업로드 직후에는 session_id·message_id 가 NULL 이고, 메시지 전송 때 바인딩한다(미전송 업로드는 24시간 뒤 정리).
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from ..db import repo
from . import docs_text, ocr

IMAGE_MIMES = ("image/png", "image/jpeg", "image/webp", "image/gif")
IMAGE_MAX_BYTES = 10 * 1024 * 1024
IMAGE_LONG_SIDE = 1568
PENDING_TTL_HOURS = 24
TOTAL_TEXT_MAX = 40000

EXT_BY_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif",
               "application/pdf": "pdf",
               "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
               "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
               # v0.5.5: 한글(.hwpx) 첨부 — kordoc 으로 본문·표 텍스트를 추출한다
               "application/vnd.hancom.hwpx": "hwpx",
               "application/x-hwp": "hwp"}
HWPX_MIME = "application/vnd.hancom.hwpx"
HWP_MIME = "application/x-hwp"
OFFICE_MIMES = {v: k for k, v in EXT_BY_MIME.items() if k.startswith("application/") and k != "application/pdf"}
_HWP_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_UNSUPPORTED_MSG = "이 파일은 내용을 읽을 수 없어요 — 지원: 텍스트/코드, PDF, DOCX, XLSX, PPTX, HWPX, 이미지"

TEXT_EXTS = frozenset({
    "md", "markdown", "txt", "csv", "tsv", "json", "jsonl", "yaml", "yml", "xml", "html", "htm", "css", "scss",
    "js", "jsx", "ts", "tsx", "py", "java", "kt", "c", "h", "cpp", "hpp", "cs", "go", "rs", "rb", "php", "sh", "bash",
    "ps1", "bat", "cmd", "sql", "log", "ini", "toml", "cfg", "conf", "env", "gitignore", "dockerfile", "makefile",
    "vue", "svelte", "lua", "r", "swift", "dart", "gradle", "properties", "rst", "tex", "srt", "vtt",
})
BINARY_EXTS = frozenset({
    "zip", "7z", "rar", "tar", "gz", "bz2", "xz", "exe", "dll", "msi", "so", "dylib", "bin", "dat", "iso", "img",
    "mp3", "wav", "flac", "ogg", "m4a", "mp4", "mkv", "avi", "mov", "wmv", "webm", "ttf", "otf", "woff", "woff2",
    "psd", "ai", "db", "sqlite", "pyc", "class", "jar", "apk", "dmg", "pkg", "svg",
})
DEFAULT_MAX_FILE_MB = 20
DEFAULT_MAX_FILE_CHARS = 20000


class AttachmentError(Exception):
    """업로드 검증 실패(한국어 메시지)."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.message = message
        self.status = status


def _int_setting(conn, key: str, default: int, lo: int, hi: int) -> int:
    value = repo.get_setting(conn, key, default)
    if isinstance(value, bool) or value is None or value == "":
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))


def limits(conn) -> dict:
    """첨부 관련 설정값(범위 보정 포함)."""
    return {
        "max_images": _int_setting(conn, "attachments.max_images", 4, 1, 8),
        "max_files": _int_setting(conn, "attachments.max_files", 5, 0, 10),
        "max_file_mb": _int_setting(conn, "attachments.max_file_mb", DEFAULT_MAX_FILE_MB, 1, 100),
        "max_file_chars": _int_setting(conn, "attachments.max_file_chars", DEFAULT_MAX_FILE_CHARS, 2000, 100000),
        "replay_images": _int_setting(conn, "vision.replay_recent_images", 1, 1, 10),
        "embed_target_bytes": _int_setting(conn, "vision.embed_target_bytes", 262144, 65536, 1048576),
        "image_mode": str(repo.get_setting(conn, "agent.image_input_mode", "auto") or "auto"),
    }


def attachments_dir(settings) -> Path:
    return Path(settings.data_dir) / "attachments"


def sanitize_filename(name: str) -> str:
    raw = str(name or "").replace("\\", "/").split("/")[-1]
    raw = "".join(ch for ch in raw if ord(ch) >= 32)
    raw = raw.strip().strip(".").strip()
    return raw[:120] or "첨부파일"


def _ext(filename: str) -> str:
    suffix = Path(filename or "").suffix.lower().lstrip(".")
    return suffix if re.fullmatch(r"[a-z0-9]{1,8}", suffix) else ""


# ── 이미지 판별 ──────────────────────────────────────────────
def sniff_image(raw: bytes) -> str | None:
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def image_size(raw: bytes) -> tuple[int, int]:
    """헤더만 보고 (가로, 세로) — 실패하면 (0, 0)."""
    try:
        mime = sniff_image(raw)
        if mime == "image/png" and len(raw) >= 24:
            return int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
        if mime == "image/gif" and len(raw) >= 10:
            return int.from_bytes(raw[6:8], "little"), int.from_bytes(raw[8:10], "little")
        if mime == "image/jpeg":
            i = 2
            n = len(raw)
            while i + 9 < n:
                if raw[i] != 0xFF:
                    i += 1
                    continue
                marker = raw[i + 1]
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg_len = int.from_bytes(raw[i + 2:i + 4], "big")
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h = int.from_bytes(raw[i + 5:i + 7], "big")
                    w = int.from_bytes(raw[i + 7:i + 9], "big")
                    return w, h
                i += 2 + max(2, seg_len)
            return 0, 0
        if mime == "image/webp" and len(raw) >= 30:
            fourcc = raw[12:16]
            if fourcc == b"VP8 ":
                return int.from_bytes(raw[26:28], "little") & 0x3FFF, int.from_bytes(raw[28:30], "little") & 0x3FFF
            if fourcc == b"VP8L":
                bits = int.from_bytes(raw[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if fourcc == b"VP8X":
                w = int.from_bytes(raw[24:27], "little") + 1
                h = int.from_bytes(raw[27:30], "little") + 1
                return w, h
    except (IndexError, ValueError):
        pass
    return 0, 0


# ── 분류 ────────────────────────────────────────────────────
def _decode_text(raw: bytes) -> str | None:
    if b"\x00" in raw[:4096]:
        return None
    for enc in ("utf-8-sig", "utf-8", "cp949"):
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        sample = text[:4000]
        if not sample.strip():
            return text
        ctrl = sum(1 for ch in sample if ord(ch) < 32 and ch not in "\n\r\t")
        if ctrl / max(1, len(sample)) < 0.02:
            return text
    return None


def _zip_names(raw: bytes) -> list[str]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            return zf.namelist()
    except (zipfile.BadZipFile, OSError):
        return []


def classify(raw: bytes, filename: str) -> tuple[str, str, str]:
    """(kind, mime, subtype) — subtype: image | text | pdf | docx | xlsx | pptx | hwpx | hwp. 못 읽으면 AttachmentError."""
    if not raw:
        raise AttachmentError("파일이 비어 있어요.")
    img = sniff_image(raw)
    if img:
        return "image", img, "image"
    ext = _ext(filename)
    if ext in ("png", "jpg", "jpeg", "webp", "gif", "bmp", "ico", "tif", "tiff"):
        raise AttachmentError("이미지 파일 내용이 형식과 맞지 않아요.")
    if raw[:5] == b"%PDF-":
        return "file", "application/pdf", "pdf"
    if ext == "pdf":
        raise AttachmentError("PDF 파일 내용이 형식과 맞지 않아요.")
    if raw[:8] == _HWP_MAGIC and ext == "hwp":
        # 구형 한글 문서(.hwp) — kordoc 이 임시 변환해 읽을 수 있다. 수정 작업은 .hwpx 저장 안내.
        return "file", HWP_MIME, "hwp"
    if raw[:4] == b"PK\x03\x04":
        names = _zip_names(raw)
        if "word/document.xml" in names:
            return "file", EXT_BY_MIME["application/vnd.openxmlformats-officedocument.wordprocessingml.document"], "docx"
        if any(n.startswith("xl/") for n in names):
            return "file", EXT_BY_MIME["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"], "xlsx"
        if any(n.startswith("ppt/") for n in names):
            return "file", EXT_BY_MIME["application/vnd.openxmlformats-officedocument.presentationml.presentation"], "pptx"
        if "Contents/content.hpf" in names or (any(n.startswith("Contents/section") for n in names) and "version.xml" in names):
            return "file", HWPX_MIME, "hwpx"
        raise AttachmentError(_UNSUPPORTED_MSG)
    if ext == "hwpx":
        raise AttachmentError("한글 문서(.hwpx) 파일 내용이 형식과 맞지 않아요.")
    if ext == "hwp":
        raise AttachmentError("구형 한글 문서(.hwp) 파일 내용이 형식과 맞지 않아요 — 한글에서 [다른 이름으로 저장 → 한글 문서(*.hwpx)]로 저장한 뒤 다시 첨부해 주세요.")
    if ext in ("docx", "xlsx", "pptx"):
        raise AttachmentError("문서 파일 내용이 형식과 맞지 않아요.")
    if ext in BINARY_EXTS and ext not in TEXT_EXTS:
        raise AttachmentError(_UNSUPPORTED_MSG)
    text = _decode_text(raw)
    if text is not None and (ext in TEXT_EXTS or ext == "" or ext not in BINARY_EXTS):
        return "file", "text/plain", "text"
    raise AttachmentError(_UNSUPPORTED_MSG)


# ── 텍스트 추출 ──────────────────────────────────────────────
# v0.5.0: 오피스 파서는 core/docs_text.py 로 옮겼다(내 자료 KB 와 공용). 여기서는 기존 이름을 유지한다.
from . import docs_text  # noqa: E402

_normalize_text = docs_text.normalize_text
_strip_xml_tags = docs_text.strip_xml_tags

MAX_OFFICE_MEMBERS = docs_text.MAX_OFFICE_MEMBERS
MAX_OFFICE_MEMBER_BYTES = docs_text.MAX_OFFICE_MEMBER_BYTES
MAX_OFFICE_TOTAL_BYTES = docs_text.MAX_OFFICE_TOTAL_BYTES


def _check_zip_budget(zf: zipfile.ZipFile) -> None:
    docs_text._check_zip_budget(zf, max_members=MAX_OFFICE_MEMBERS, max_member_bytes=MAX_OFFICE_MEMBER_BYTES,
                                max_total_bytes=MAX_OFFICE_TOTAL_BYTES)


def _zip_text(zf: zipfile.ZipFile, name: str) -> str:
    return docs_text._zip_text(zf, name, max_member_bytes=MAX_OFFICE_MEMBER_BYTES)


def _docx_text(raw: bytes) -> str:
    return docs_text.docx_text(raw, max_members=MAX_OFFICE_MEMBERS, max_member_bytes=MAX_OFFICE_MEMBER_BYTES,
                               max_total_bytes=MAX_OFFICE_TOTAL_BYTES)


def _xlsx_text(raw: bytes) -> str:
    return docs_text.xlsx_text(raw, max_members=MAX_OFFICE_MEMBERS, max_member_bytes=MAX_OFFICE_MEMBER_BYTES,
                               max_total_bytes=MAX_OFFICE_TOTAL_BYTES)


def _pptx_text(raw: bytes) -> str:
    return docs_text.pptx_text(raw, max_members=MAX_OFFICE_MEMBERS, max_member_bytes=MAX_OFFICE_MEMBER_BYTES,
                               max_total_bytes=MAX_OFFICE_TOTAL_BYTES)


def _pdf_text(raw: bytes) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        pages = []
        for index, page in enumerate(reader.pages[:300]):
            try:
                pages.append(str(page.extract_text() or ""))
            except Exception:  # noqa: BLE001 — 페이지 하나가 깨져도 나머지는 살린다
                pages.append("")
        return "\n\n".join(p for p in pages if p.strip())
    except Exception:  # noqa: BLE001
        return ""


OCR_PDF_MIN_CHARS = 40   # PDF 글자층이 이보다 짧으면 스캔 PDF 로 보고 OCR 을 시도한다


def hwpx_text(raw: bytes, suffix: str = ".hwpx") -> str:
    """v0.5.5: 한글 문서(.hwpx) 바이트 → kordoc(hwpx_engine)으로 문단·표 텍스트 추출.

    구형 .hwp 는 엔진이 임시 폴더에서 변환해 읽는다(원본·디스크에 남기지 않음). 실패하면 "".
    """
    if not raw:
        return ""
    from . import hwpx_engine

    tmpdir = tempfile.mkdtemp(prefix="brocatt-")
    try:
        path = Path(tmpdir) / ("input" + suffix)
        path.write_bytes(raw)
        data = hwpx_engine.extract(path)
    except Exception:  # noqa: BLE001 — kordoc/엔진 오류로 업로드 자체를 막지 않는다
        return ""
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    lines: list[str] = []
    for para in data.get("paragraphs") or []:
        text = str(para or "").strip()
        if text:
            lines.append(text)
    for index, rows in enumerate(data.get("tables") or [], 1):
        table_lines: list[str] = []
        for row in rows:
            cells = [" ".join(str(cell or "").split()) for cell in row]
            if any(cells):
                table_lines.append(" | ".join(cells))
        if table_lines:
            lines.append(f"[표 {index}]")
            lines.extend(table_lines)
    return "\n".join(lines)


def _pdf_ocr_text(raw: bytes, max_pages: int) -> str:
    """PDF 바이트 → 임시 파일에 쓰고 OCR(실패·미가용 → "")."""
    if not raw:
        return ""
    tmpdir = tempfile.mkdtemp(prefix="brococr-")
    try:
        path = Path(tmpdir) / "input.pdf"
        path.write_bytes(raw)
        return ocr.pdf_to_text(path, max_pages=max_pages)
    except Exception:  # noqa: BLE001
        return ""
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def extract_text(subtype: str, raw: bytes, max_chars: int, *, allow_ocr: bool = False,
                 ocr_max_pages: int = ocr.DEFAULT_MAX_PAGES) -> tuple[str, bool]:
    """(텍스트, 잘렸는지). allow_ocr=True 면 글자층이 없는 PDF 에서 OCR 을 시도한다(기본 False — 기존 호환)."""
    if subtype == "text":
        text = _decode_text(raw) or ""
    elif subtype == "pdf":
        text = _pdf_text(raw)
        if allow_ocr and len(_normalize_text(text)) < OCR_PDF_MIN_CHARS:
            ocr_text = _pdf_ocr_text(raw, ocr_max_pages)
            if ocr_text:
                text = (text + "\n\n" + ocr_text) if text.strip() else ocr_text
    elif subtype == "docx":
        text = _docx_text(raw)
    elif subtype == "xlsx":
        text = _xlsx_text(raw)
    elif subtype == "pptx":
        text = _pptx_text(raw)
    elif subtype == "hwpx":
        text = hwpx_text(raw, ".hwpx")
    elif subtype == "hwp":
        text = hwpx_text(raw, ".hwp")
    else:
        text = ""
    text = _normalize_text(text)
    truncated = len(text) > max_chars
    return (text[:max_chars] if truncated else text), truncated


# ── 저장·조회·삭제 ───────────────────────────────────────────
def file_path(settings, att: dict) -> Path | None:
    """첨부 파일 경로(있으면). 저장 경로에 원본 파일명은 쓰지 않는다."""
    att_id = str(att.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_]+", att_id):
        return None
    folder = attachments_dir(settings)
    for candidate in folder.glob(f"{att_id}.*"):
        if candidate.is_file():
            return candidate
    return None


def _ext_for(att: dict) -> str:
    mime = str(att.get("mime") or "")
    if mime in EXT_BY_MIME:
        return EXT_BY_MIME[mime]
    ext = _ext(att.get("filename") or "")
    return ext or "bin"


def stored_name(att: dict) -> str:
    """저장 파일 이름(`<att_id>.<ext>`) — 내보내기 zip 안에서도 같은 이름을 쓴다."""
    return f"{att['id']}.{_ext_for(att)}"


def public_meta(att: dict) -> dict:
    """화면·응답용(내용 텍스트 제외)."""
    return {"id": att["id"], "kind": att["kind"], "filename": att.get("filename") or "",
            "mime": att.get("mime") or "", "bytes": int(att.get("bytes") or 0),
            "width": int(att.get("width") or 0), "height": int(att.get("height") or 0),
            "chars": int(att.get("chars") or 0), "truncated": bool(att.get("truncated")),
            "url": f"/api/attachments/{att['id']}"}


def save_upload(settings, conn, raw: bytes, filename: str) -> dict:
    """업로드 바이트를 검증·저장하고 첨부 메타(+notice)를 돌려준다."""
    cfg = limits(conn)
    fname = sanitize_filename(filename)
    kind, mime, subtype = classify(raw, fname)
    ocr_cfg = ocr.config_from(conn)
    if kind == "image":
        if len(raw) > IMAGE_MAX_BYTES:
            raise AttachmentError("이미지는 장당 최대 10MB 까지 올릴 수 있어요.")
        width, height = image_size(raw)
        text_content, chars, truncated = None, 0, False
        # v0.5.0: OCR 백엔드가 있고 켜져 있으면 이미지 글자를 뽑아 text_content 로 저장(비전 파트는 그대로 유지)
        if ocr_cfg["enabled"]:
            ocr_text = ocr.image_to_text(raw, suffix="." + EXT_BY_MIME.get(mime, "png"))
            if ocr_text:
                # v0.7.5: 깨진 OCR 이면 모델이 값을 지어내지 않도록 신뢰도 경고를 본문에 붙인다
                if ocr.text_quality(ocr_text) == "low":
                    ocr_text += ("\n[OCR 신뢰도 낮음: 글자가 깨졌을 수 있음. 읽지 못한 거래처·주소·날짜·금액은 "
                                 "추측하지 말고 [판독 불가]로 두고 사용자에게 확인]")
                truncated = len(ocr_text) > cfg["max_file_chars"]
                text_content = ocr_text[:cfg["max_file_chars"]] if truncated else ocr_text
                chars = len(text_content)
    else:
        if len(raw) > cfg["max_file_mb"] * 1024 * 1024:
            raise AttachmentError(f"파일이 너무 커요 — 최대 {cfg['max_file_mb']}MB 까지 올릴 수 있어요.")
        text_content, truncated = extract_text(subtype, raw, cfg["max_file_chars"],
                                               allow_ocr=bool(ocr_cfg["enabled"]), ocr_max_pages=ocr_cfg["max_pages"])
        width, height = 0, 0
        chars = len(text_content or "")
    att_id = repo.new_id("att")
    att = {"id": att_id, "kind": kind, "filename": fname, "mime": mime, "bytes": len(raw),
           "width": width, "height": height, "truncated": truncated}
    folder = attachments_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{att_id}.{_ext_for(att)}"
    tmp = folder / f"{target.name}.uploading"
    try:
        tmp.write_bytes(raw)
        os.replace(tmp, target)
        stored = repo.add_attachment(
            conn, att_id=att_id, kind=kind, filename=fname, mime=mime, nbytes=len(raw), width=width, height=height,
            sha256=hashlib.sha256(raw).hexdigest(), text_content=text_content, chars=chars, truncated=truncated)
    except Exception:
        # 파일 저장과 DB 기록이 어긋나면 고아 파일을 남기지 않는다
        try:
            if tmp.exists():
                tmp.unlink()
            if target.exists():
                target.unlink()
        except OSError:
            pass
        raise
    meta = public_meta(stored)
    notice = ""
    if subtype == "pdf" and chars == 0:
        notice = "PDF 에서 글자를 찾지 못했어요 — 스캔 PDF 라면 이미지로 첨부해 주세요."
    elif kind == "image" and 0 < max(width, height) < ocr.LOW_RES_LONG_SIDE:
        notice = ocr.LOW_RES_MESSAGE
    elif subtype == "hwp":
        if chars:
            notice = ("구형 한글 문서(.hwp)를 임시로 변환해 내용을 읽었어요. 원본을 고치거나 양식으로 채우려면 "
                      "한글에서 [다른 이름으로 저장 → 한글 문서(*.hwpx)]로 저장한 뒤 다시 첨부해 주세요.")
        else:
            notice = ("구형 한글 문서(.hwp)에서 글자를 읽지 못했어요 — 한글에서 "
                      "[다른 이름으로 저장 → 한글 문서(*.hwpx)]로 저장한 뒤 다시 첨부해 주세요.")
    elif subtype == "hwpx" and chars == 0:
        notice = "한글 문서(.hwpx)에서 글자를 찾지 못했어요 — 스캔 이미지가 들어 있으면 이미지로 첨부해 주세요."
    if notice:
        meta["notice"] = notice
    return meta


def delete_files(settings, atts: list[dict]) -> int:
    count = 0
    for att in atts or []:
        path = file_path(settings, att)
        if path is not None:
            try:
                path.unlink()
                count += 1
            except OSError:
                pass
    return count


def cleanup(settings, conn) -> dict:
    """시작 때 정리 — ① 24시간 지난 미전송 업로드 ② DB 없는 고아 파일 ③ 파일 없는 깨진 행."""
    cutoff = (datetime.now(repo.KST) - timedelta(hours=PENDING_TTL_HOURS)).isoformat(timespec="seconds")
    expired = repo.pending_attachments_before(conn, cutoff)
    removed_files = delete_files(settings, expired)
    removed_rows = repo.delete_attachment_rows(conn, [a["id"] for a in expired]) if expired else 0
    known = {a["id"]: a for a in repo.all_attachment_rows(conn)}
    folder = attachments_dir(settings)
    orphan_files = 0
    if folder.is_dir():
        for path in folder.iterdir():
            if path.is_file() and path.stem not in known:
                try:
                    path.unlink()
                    orphan_files += 1
                except OSError:
                    pass
    broken_ids = [att_id for att_id, att in known.items() if file_path(settings, att) is None]
    if broken_ids:
        removed_rows += repo.delete_attachment_rows(conn, broken_ids)
    return {"expired": len(expired), "removed_rows": removed_rows,
            "removed_files": removed_files + orphan_files}


# ── LLM 메시지 조립 ─────────────────────────────────────────
def _size_text(nbytes: int) -> str:
    if nbytes >= 1024 * 1024:
        return f"{nbytes / (1024 * 1024):.1f}MB"
    if nbytes >= 1024:
        return f"{nbytes / 1024:.1f}KB"
    return f"{nbytes}B"


def attachment_reference(atts: list[dict]) -> str:
    """첨부 원문을 다시 보내지 않을 때의 짧은 참조 문구(v0.6.2 T3)."""
    files = [a for a in atts if a.get("kind") == "file"]
    images = [a for a in atts if a.get("kind") == "image"]
    if files and images:
        label = f"첨부 {len(files) + len(images)}개(파일 {len(files)}개·이미지 {len(images)}장, 앞서 제공된 내용 참조)"
    elif files:
        label = f"첨부 파일 {len(files)}개(앞서 제공된 내용 참조)"
    else:
        label = f"첨부 이미지 {len(images)}장(앞서 제공된 내용 참조)"
    names = [str(a.get("filename") or "").strip() for a in (files + images) if str(a.get("filename") or "").strip()]
    if names:
        label += ": " + ", ".join(names[:4])
    return f"[{label}]"


def build_content(settings, msg: dict, atts: list[dict], *, include_images: bool,
                  include_text: bool = True) -> str | list[dict]:
    """DB 메시지 1개 + 첨부 → LLM content(str 또는 parts 리스트).

    include_text=False 면 파일 본문은 넣지 않고 짧은 참조만 남긴다(후속 스텝·이전 턴용).
    이미지는 replay 창에 들어올 때만 parts 로 보내고, 아니면 짧은 참조/생략 안내를 남긴다.
    """
    text = str(msg.get("content") or "").strip()
    images = [a for a in atts if a.get("kind") == "image"]
    files = [a for a in atts if a.get("kind") == "file"]
    if not text and not images and not files:
        return ""
    blocks: list[str] = []
    extra_notes: list[str] = []
    if include_text:
        for index, att in enumerate(files, start=1):
            body = str(att.get("text_content") or "")
            head = f"[첨부 파일 {index}: {att.get('filename') or '파일'} ({_size_text(int(att.get('bytes') or 0))}, {int(att.get('chars') or 0):,}자)]"
            if not body:
                body = "(내용을 읽지 못했어요)"
            elif att.get("truncated"):
                body = body + "\n(나머지 생략)"
            fname = str(att.get("filename") or "").lower()
            if fname.endswith(".hwpx"):
                path = file_path(settings, att)
                if path is not None:
                    head += f"\n(첨부 원본 파일 경로: {path} — hwpx_read·hwpx_fill 같은 도구의 원본으로 그대로 쓸 수 있어요. 원본은 덮어쓰지 않고 새 파일로 저장해요)"
            elif fname.endswith(".hwp"):
                head += ("\n(구형 한글 문서(.hwp)예요 — 내용을 임시로 변환해 읽었어요. 고치거나 양식으로 채우려면 "
                         "한글에서 [다른 이름으로 저장 → 한글 문서(*.hwpx)]로 저장한 뒤 다시 첨부해 달라고 안내하세요)")
            blocks.append(head + "\n" + body)
    elif files:
        extra_notes.append(attachment_reference(files))
    if not text:
        text = "(첨부한 이미지)" if images else "(첨부한 파일)"
    if blocks:
        text = text + "\n\n" + "\n\n".join(blocks)
    # v0.7.2: 이미지 OCR 글자 추출 결과는 후속 스텝·다음 턴에서 이미지가 생략돼도 계속 전달한다.
    image_blocks: list[str] = []
    for index, att in enumerate(images, start=1):
        body = str(att.get("text_content") or "").strip()
        if not body:
            continue
        head = (f"[첨부 이미지 글자 추출 {index}: {att.get('filename') or '이미지'} "
                f"({_size_text(int(att.get('bytes') or 0))}, {int(att.get('chars') or 0):,}자)]")
        try:
            att_w, att_h = int(att.get("width") or 0), int(att.get("height") or 0)
        except (TypeError, ValueError):
            att_w, att_h = 0, 0
        if 0 < max(att_w, att_h) < ocr.LOW_RES_LONG_SIDE:
            head += f"\n(저해상도 안내: {ocr.LOW_RES_MESSAGE})"
        excerpt = body[:1600]
        if len(body) > 1600:
            excerpt += "\n(나머지 생략)"
        image_blocks.append(head + "\n" + excerpt)
    if image_blocks:
        text = text + "\n\n" + "\n\n".join(image_blocks)
    if extra_notes:
        text = text + "\n\n" + "\n\n".join(extra_notes)
    skipped_note = ""
    if images and not include_images:
        skipped_note = f"\n(첨부 이미지 {len(images)}장은 오래되어 이번 요청에서 생략됨)"
        if not include_text:
            skipped_note = "\n" + attachment_reference(images)
    if not images or not include_images:
        return text + skipped_note
    parts: list[dict] = [{"type": "text", "text": text + skipped_note}]
    loaded = 0
    for att in images:
        path = file_path(settings, att)
        if path is None:
            continue
        try:
            data = base64.b64encode(path.read_bytes()).decode("ascii")
        except OSError:
            continue
        parts.append({"type": "image", "mime": att.get("mime") or "image/png", "data": data})
        loaded += 1
    if not loaded:
        return text + "\n(첨부 이미지를 불러오지 못해 이번 요청에서 생략됨)"
    return parts


def history_messages(conn, settings, history: list[dict], *, replay_images: int | None = None,
                     include_file_text: bool | None = None) -> list[dict]:
    """DB 대화 기록 → LLM messages.

    v0.6.2 T3: 첨부 파일 본문은 기본적으로 마지막(현재) 사용자 메시지에만 넣고, 이전 턴의 첨부는
    짧은 참조로 대체한다. 이미지는 최근 replay_images 개 메시지만 포함(기본 1).
    include_file_text=False 이면 현재 메시지도 참조만 남긴다(같은 실행의 후속 스텝).
    """
    cfg = limits(conn)
    limit = cfg["replay_images"] if replay_images is None else max(0, int(replay_images))
    atts_map = repo.attachments_for_messages(conn, [m["id"] for m in history])
    with_images = [m["id"] for m in history
                   if m.get("role") == "user" and any(a.get("kind") == "image" for a in atts_map.get(m["id"], []))]
    recent = set(with_images[-limit:]) if limit > 0 else set()
    user_ids = [m["id"] for m in history if m.get("role") == "user"]
    last_user_id = user_ids[-1] if user_ids else None
    out: list[dict] = []
    for m in history:
        atts = atts_map.get(m["id"]) or []
        if not atts or m.get("role") != "user":
            out.append({"role": m["role"], "content": m.get("content") or ""})
            continue
        if include_file_text is None:
            include_text = m["id"] == last_user_id
        else:
            include_text = bool(include_file_text)
        # 이전 턴 첨부는 파일 본문을 다시 보내지 않는다(참조만).
        include_images = m["id"] in recent
        content = build_content(settings, m, atts, include_images=include_images, include_text=include_text)
        out.append({"role": "user", "content": content})
    return out


def summary_text(content: str, atts: list[dict] | None) -> str:
    """제목·요약용 짧은 텍스트 — 텍스트가 없으면 첨부 종류로 대신한다."""
    text = str(content or "").strip()
    if text:
        return text
    atts = atts or []
    images = sum(1 for a in atts if a.get("kind") == "image")
    files = sum(1 for a in atts if a.get("kind") == "file")
    parts = []
    if images:
        parts.append(f"이미지 {images}장")
    if files:
        parts.append(f"파일 {files}개")
    return "첨부 " + " · ".join(parts) if parts else ""


__all__ = [
    "AttachmentError", "IMAGE_MIMES", "IMAGE_MAX_BYTES", "IMAGE_LONG_SIDE", "PENDING_TTL_HOURS",
    "TOTAL_TEXT_MAX", "HWPX_MIME", "HWP_MIME", "limits", "attachments_dir", "sanitize_filename", "sniff_image", "image_size",
    "classify", "extract_text", "hwpx_text", "file_path", "stored_name", "public_meta", "save_upload", "delete_files", "cleanup",
    "build_content", "history_messages", "summary_text", "attachment_reference",
]
