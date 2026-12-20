"""내 자료 폴더(지식 베이스) — 색인·검색·프롬프트 주입 (§18, M2).

- 폴더 등록 → 파일 스캔(PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX) → 텍스트 추출 → 문단 분할 → SQLite 저장(FTS5 + 선택적 임베딩)
- 검색: FTS5(bm25) 상위 20 + (임베딩 있으면) 코사인 상위 20 → RRF(Σ 1/(60+rank)) → 상위 3~5개(기본 4)
- 임베딩은 설정 `kb.embedding_enabled` 를 켰을 때만. 공급자 API(/embeddings)를 못 쓰면 FTS5만으로 동작한다.
- 문단은 "데이터"로만 프롬프트에 들어간다(문단 안의 지시를 따르지 않는다 — prompts.KB_RULES).
"""

from __future__ import annotations

import array
import json
import math
import os
import re
import socket
import sqlite3
import threading
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..db import repo
from ..db.connection import connect, tx
from . import docs_text, ocr

SUPPORTED_EXTS = (".pdf", ".md", ".txt", ".docx", ".xlsx", ".pptx", ".html", ".htm", ".csv", ".hwpx")
HWPX_MAX_BYTES = 30 * 1024 * 1024   # 번들 한글 엔진(hwpx_engine.MAX_FILE_BYTES)과 같은 상한
OFFICE_EXTS = ("docx", "xlsx", "pptx")
EXCLUDED_DIRS = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv", ".idea", ".vscode", ".mypy_cache", ".pytest_cache"})
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_PARA_CHARS = 800
MIN_PARA_CHARS = 40
FTS_LIMIT = 20
EMBEDDING_GATE_MIN_FTS = 3   # v0.5.5: FTS 히트가 이만큼 있으면 임베딩 검색을 생략한다
RRF_K = 60
RRF_MIN_SCORE = 0.015
MIN_SIMILARITY = 0.25        # 임베딩 후보로 넣을 최소 코사인 유사도(무관한 문단이 늘 걸리지 않게)
DEFAULT_TOP_K = 4
MAX_TOP_K = 8
MAX_CHUNK_CHARS = 900
MAX_TOTAL_CHARS = 3500
PROMPT_MAX_HITS = 4
EMBED_BATCH = 32
ALLOWED_STATUSES = ("idle", "indexing", "ready", "error")


class KBError(ValueError):
    """지식 베이스 규칙 위반(경로·중복·형식 등)."""


# ── 문단 분할 ───────────────────────────────────────────────
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_SENTENCE_RE = re.compile(r"[^.!?。！？]+(?:[.!?。！？]+|$)")


def _sentences(text: str) -> list[str]:
    out = [s for s in _SENTENCE_RE.findall(text) if s.strip()]
    return out or [text]


def _split_long(paragraph: str, max_len: int = MAX_PARA_CHARS) -> list[str]:
    """800자를 넘는 문단을 문장 경계에서 400~800자 조각으로 나눈다."""
    pieces: list[str] = []
    current = ""
    for sentence in _sentences(paragraph):
        if len(current) + len(sentence) <= max_len:
            current += sentence
            continue
        if current.strip():
            pieces.append(current.strip())
            current = sentence
        else:
            rest = sentence
            while len(rest) > max_len:
                pieces.append(rest[:max_len].strip())
                rest = rest[max_len:]
            current = rest
    if current.strip():
        pieces.append(current.strip())
    merged: list[str] = []
    for piece in pieces:
        if merged and len(piece) < MIN_PARA_CHARS and len(merged[-1]) + len(piece) + 1 <= max_len:
            merged[-1] = merged[-1] + " " + piece
        else:
            merged.append(piece)
    return merged


def chunk_text(text: str, *, markdown: bool = False) -> list[dict]:
    """빈 줄 기준 문단 분할 → [{heading, text}]. 마크다운은 제목 경로(`#` 계층)를 heading 에 저장."""
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    heading_stack: list[tuple[int, str]] = []
    paragraphs: list[tuple[str | None, str]] = []
    buffer: list[str] = []

    def heading_path() -> str | None:
        return " > ".join(title for _, title in heading_stack) if (markdown and heading_stack) else None

    def flush() -> None:
        paragraph = "\n".join(buffer).strip()
        buffer.clear()
        if paragraph:
            paragraphs.append((heading_path(), paragraph))

    for line in normalized.split("\n"):
        if markdown:
            match = _HEADING_RE.match(line)
            if match:
                flush()
                level = len(match.group(1))
                title = match.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                if title:
                    heading_stack.append((level, title))
                continue
        if not line.strip():
            flush()
            continue
        buffer.append(line.rstrip())
    flush()

    chunks: list[dict] = []
    for heading, paragraph in paragraphs:
        pieces = _split_long(paragraph) if len(paragraph) > MAX_PARA_CHARS else [paragraph]
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            if len(piece) < MIN_PARA_CHARS and chunks and chunks[-1]["heading"] == heading:
                chunks[-1]["text"] = chunks[-1]["text"] + "\n" + piece
                continue
            chunks.append({"heading": heading, "text": piece})
    return chunks


# ── 텍스트 추출 ─────────────────────────────────────────────
def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def extract_pdf(path: Path) -> str:
    """pypdf 로 PDF 글자층을 뽑는다. 스캔(이미지) PDF 는 빈 문자열이 될 수 있다."""
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - 의존성 누락 시
        raise KBError("PDF 를 읽으려면 pypdf 패키지가 필요해요.")
    try:
        reader = PdfReader(str(path))
        if getattr(reader, "is_encrypted", False):
            try:
                reader.decrypt("")
            except Exception:
                raise KBError("암호가 걸린 PDF 는 읽을 수 없어요.") from None
        parts: list[str] = []
        for page in reader.pages:
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            if page_text.strip():
                parts.append(page_text.strip())
        return "\n\n".join(parts)
    except KBError:
        raise
    except Exception as exc:  # pypdf 내부 오류
        raise KBError(f"PDF 를 읽지 못했어요: {exc}") from None


def extract_path(path: Path, *, ocr_enabled: bool = True, ocr_max_pages: int = ocr.DEFAULT_MAX_PAGES) -> str:
    """확장자에 따라 본문 텍스트를 뽑는다(내 자료 색인용). 실패는 예외로 올려 파일별 오류로 남긴다.

    글자층이 없는 PDF 는 ocr_enabled 일 때만 Windows 내장 OCR(또는 rapidocr)로 앞 ocr_max_pages 쪽을 읽는다.
    """
    ext = path.suffix.lower().lstrip(".")
    if ext == "pdf":
        text = extract_pdf(path)
        if not (text or "").strip() and ocr_enabled:
            text = ocr.pdf_to_text(path, max_pages=ocr_max_pages)
        return text
    if ext in ("md", "txt"):
        return _decode_text(path.read_bytes())
    if ext in OFFICE_EXTS:
        return docs_text.extract_office_text(path.read_bytes(), ext)
    if ext in ("html", "htm"):
        return docs_text.extract_html_text(path.read_bytes())
    if ext == "csv":
        return docs_text.extract_csv_text(path.read_bytes())
    if ext == "hwpx":
        return docs_text.extract_hwpx_text(path)
    return _decode_text(path.read_bytes())


def _empty_skip_reason(ext: str) -> str:
    """글자가 하나도 없을 때 형식별로 사람이 읽을 수 있는 스킵 사유."""
    if ext == "pdf":
        return "이미지 PDF(글자층 없음)"
    if ext in ("md", "txt"):
        return "빈 파일"
    if ext == "hwpx":
        return "빈 문서"
    if ext in OFFICE_EXTS:
        return "빈 문서(글자 없음)"
    if ext in ("html", "htm"):
        return "빈 문서(글자 없음)"
    if ext == "csv":
        return "빈 문서(내용 없음)"
    return "빈 파일"


def _doc_title(text: str, rel_path: str) -> str:
    match = re.search(r"^\s{0,3}#\s+(.+?)\s*#*\s*$", text, re.M)
    if match:
        return match.group(1).strip()[:120]
    return Path(rel_path).stem[:120]


# ── 임베딩 (선택) ───────────────────────────────────────────
@dataclass
class Embedder:
    """문단 목록 → 벡터 목록. 테스트에서는 고정 함수를 넣는다."""

    model: str
    fn: Callable[[list[str]], list[list[float]]]

    def __call__(self, texts: list[str]) -> list[list[float]]:
        return self.fn(texts)


def _pack_vector(vector: list[float]) -> bytes:
    return array.array("f", [float(x) for x in vector]).tobytes()


def _unpack_vector(blob: bytes) -> list[float]:
    arr = array.array("f")
    arr.frombytes(blob)
    return list(arr)


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def embedder_for(conn: sqlite3.Connection, settings) -> Embedder | None:
    """설정 `kb.embedding_enabled` 가 켜져 있고 지금 공급자가 /embeddings 를 지원하면 임베더를 만든다."""
    if not repo.get_setting(conn, "kb.embedding_enabled", False):
        return None
    try:
        from ..llm import registry
        from ..secrets.vault import Vault

        target = registry.default_target(conn)
        if not target:
            return None
        provider_id = target["provider"]
        provider_def = registry.get_provider_def(provider_id)
        if provider_def.kind == "anthropic":
            return None  # Anthropic 은 OpenAI 형식 /embeddings 가 없다
        base = registry.base_url_for(conn, provider_id)
        if not base:
            return None
        vault = Vault(settings.data_dir / "vault.dat")
        key = vault.get(registry.key_ref(provider_id)) or ("local" if provider_def.local else "custom")
        model = str(repo.get_setting(conn, "kb.embedding_model", "") or "").strip() or target["model"]
        url = base.rstrip("/") + "/embeddings"

        def call(texts: list[str]) -> list[list[float]]:
            vectors: list[list[float]] = []
            for start in range(0, len(texts), EMBED_BATCH):
                batch = texts[start:start + EMBED_BATCH]
                body = json.dumps({"model": model, "input": batch}).encode("utf-8")
                request = urllib.request.Request(url, data=body, headers={
                    "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
                try:
                    with urllib.request.urlopen(request, timeout=30) as response:
                        payload = json.loads(response.read().decode("utf-8", "replace"))
                except (urllib.error.URLError, socket.timeout, TimeoutError, OSError, ValueError) as exc:
                    raise KBError(f"임베딩 API 호출 실패: {exc}") from None
                items = payload.get("data") if isinstance(payload, dict) else None
                if not isinstance(items, list) or not items:
                    raise KBError("임베딩 응답 형식이 올바르지 않아요.")
                items = sorted(items, key=lambda item: item.get("index", 0) if isinstance(item, dict) else 0)
                for item in items:
                    vector = item.get("embedding") if isinstance(item, dict) else None
                    if not isinstance(vector, list) or not vector:
                        raise KBError("임베딩 응답에 벡터가 없어요.")
                    vectors.append([float(x) for x in vector])
            return vectors

        return Embedder(model=model, fn=call)
    except Exception:
        return None


# ── 폴더·문서 관리 ──────────────────────────────────────────
def _now() -> str:
    return repo.now_iso()


def _source_dict(row: sqlite3.Row, issues: list[dict] | None = None) -> dict:
    return {
        "id": row["id"], "path": row["path"], "alias": row["alias"], "enabled": bool(row["enabled"]),
        "status": row["status"], "error": row["error"], "last_indexed_at": row["last_indexed_at"],
        "created_at": row["created_at"],
        "doc_count": int(row["doc_count"] or 0), "chunk_count": int(row["chunk_count"] or 0),
        "skipped_count": int(row["skipped_count"] or 0), "error_count": int(row["error_count"] or 0),
        "issues": issues or [],
    }


_SOURCE_SELECT = """
SELECT s.*,
  (SELECT COUNT(*) FROM knowledge_docs d WHERE d.source_id = s.id AND d.status = 'ok')      AS doc_count,
  (SELECT COUNT(*) FROM knowledge_docs d WHERE d.source_id = s.id AND d.status = 'skipped') AS skipped_count,
  (SELECT COUNT(*) FROM knowledge_docs d WHERE d.source_id = s.id AND d.status = 'error')   AS error_count,
  (SELECT COALESCE(SUM(d.chunk_count), 0) FROM knowledge_docs d WHERE d.source_id = s.id AND d.status = 'ok') AS chunk_count
FROM knowledge_sources s
"""


def list_sources(conn: sqlite3.Connection) -> list[dict]:
    out: list[dict] = []
    for row in conn.execute(_SOURCE_SELECT + " ORDER BY s.created_at, s.alias").fetchall():
        issues = conn.execute(
            "SELECT rel_path, status, error FROM knowledge_docs WHERE source_id = ? AND status IN ('skipped','error') "
            "ORDER BY rel_path LIMIT 30", (row["id"],)).fetchall()
        out.append(_source_dict(row, [{"rel_path": r["rel_path"], "status": r["status"], "error": r["error"]} for r in issues]))
    return out


def get_source(conn: sqlite3.Connection, source_id: str) -> dict | None:
    row = conn.execute(_SOURCE_SELECT + " WHERE s.id = ?", (source_id,)).fetchone()
    if row is None:
        return None
    issues = conn.execute(
        "SELECT rel_path, status, error FROM knowledge_docs WHERE source_id = ? AND status IN ('skipped','error') "
        "ORDER BY rel_path LIMIT 30", (source_id,)).fetchall()
    return _source_dict(row, [{"rel_path": r["rel_path"], "status": r["status"], "error": r["error"]} for r in issues])


def has_sources(conn: sqlite3.Connection) -> bool:
    try:
        return conn.execute("SELECT 1 FROM knowledge_sources WHERE enabled = 1 LIMIT 1").fetchone() is not None
    except sqlite3.OperationalError:
        return False


def add_source(settings, conn: sqlite3.Connection, path: str, alias: str | None = None) -> dict:
    raw_path = str(path or "").strip().strip('"')
    if not raw_path:
        raise KBError("폴더 경로를 입력해 주세요.")
    folder = Path(raw_path).expanduser().resolve()
    if not folder.exists():
        raise KBError("그 경로에 폴더가 없어요. 주소를 확인해 주세요.")
    if not folder.is_dir():
        raise KBError("폴더 경로가 아니에요. 파일이 아니라 폴더를 넣어 주세요.")
    if not os.access(folder, os.R_OK | os.X_OK):
        raise KBError("그 폴더를 읽을 권한이 없어요.")
    data_dir = Path(settings.data_dir).resolve()
    if folder == data_dir or data_dir in folder.parents:
        raise KBError("브로콜리 데이터 폴더는 내 자료로 등록할 수 없어요.")
    existing = conn.execute("SELECT id FROM knowledge_sources WHERE path = ?", (str(folder),)).fetchone()
    if existing:
        raise KBError("이미 등록된 폴더예요.")
    name = str(alias or "").strip()[:60] or folder.name[:60] or str(folder)[:60]
    source_id = uuid.uuid4().hex[:16]
    with tx(conn):
        conn.execute(
            "INSERT INTO knowledge_sources(id, path, alias, enabled, status, created_at) VALUES (?,?,?,1,'idle',?)",
            (source_id, str(folder), name, _now()))
    return get_source(conn, source_id)


def remove_source(conn: sqlite3.Connection, source_id: str) -> bool:
    with tx(conn):
        cur = conn.execute("DELETE FROM knowledge_sources WHERE id = ?", (source_id,))
    return cur.rowcount > 0


def _set_status(conn: sqlite3.Connection, source_id: str, status: str, error: str | None,
                *, last_indexed_at: str | None = None) -> None:
    with tx(conn):
        if last_indexed_at:
            conn.execute("UPDATE knowledge_sources SET status = ?, error = ?, last_indexed_at = ? WHERE id = ?",
                         (status, error, last_indexed_at, source_id))
        else:
            conn.execute("UPDATE knowledge_sources SET status = ?, error = ? WHERE id = ?", (status, error, source_id))


def _scan_files(folder: Path) -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(folder):
        # v0.5.7: 정션(재파싱 지점)은 is_symlink() 가 False 라 os.walk 가 따라 내려갔다 — 폴더 목록에서 직접 제외한다.
        dirnames[:] = sorted(d for d in dirnames
                             if d not in EXCLUDED_DIRS and not d.startswith(".")
                             and not _is_link_dir(os.path.join(dirpath, d)))
        for name in sorted(filenames):
            if name.startswith(".") or name.startswith("~$"):
                continue
            path = Path(dirpath) / name
            if path.suffix.lower() not in SUPPORTED_EXTS:
                continue
            try:
                if path.is_symlink() and not path.resolve().is_relative_to(folder.resolve()):
                    continue
                if not path.resolve().is_relative_to(folder.resolve()):
                    continue  # v0.5.7: 링크·정션 너머(폴더 밖) 파일은 색인하지 않는다
            except OSError:
                continue
            found.append(path)
    return found


def _is_link_dir(path: str) -> bool:
    """디렉터리가 심볼릭 링크이거나 NTFS 정션이면 True."""
    try:
        if os.path.islink(path):
            return True
        is_junction = getattr(os.path, "isjunction", None)
        return bool(is_junction(path)) if is_junction is not None else False
    except OSError:
        return True


def _store_doc(conn: sqlite3.Connection, source_id: str, rel_path: str, *, ext: str, size: int, mtime: int,
               status: str, error: str | None = None, title: str | None = None,
               chunks: list[dict] | None = None, vectors: list[list[float]] | None = None,
               embed_model: str | None = None) -> None:
    """파일 1건을 통째로 교체한다(기존 문단·FTS·임베딩은 CASCADE 로 삭제)."""
    doc_id = uuid.uuid4().hex[:16]
    chunks = chunks or []
    with tx(conn):
        conn.execute("DELETE FROM knowledge_docs WHERE source_id = ? AND rel_path = ?", (source_id, rel_path))
        conn.execute(
            "INSERT INTO knowledge_docs(id, source_id, rel_path, title, ext, size_bytes, mtime_ns, chunk_count, status, error, indexed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (doc_id, source_id, rel_path, title, ext, int(size), int(mtime), len(chunks), status, error, _now()))
        for index, chunk in enumerate(chunks, 1):
            vector = vectors[index - 1] if vectors and index - 1 < len(vectors) else None
            conn.execute(
                "INSERT INTO knowledge_chunks(doc_id, chunk_no, heading, text, char_count, embedding, embed_model) "
                "VALUES (?,?,?,?,?,?,?)",
                (doc_id, index, chunk.get("heading"), chunk["text"], len(chunk["text"]),
                 _pack_vector(vector) if vector else None, embed_model if vector else None))


def index_source(settings, source_id: str, *, conn: sqlite3.Connection | None = None,
                 embedder: Embedder | None = None) -> dict:
    """폴더를 색인한다(동기). 백그라운드 스레드는 execute_thread 가 부른다."""
    own = conn is None
    if own:
        conn = connect(settings.db_path)
    try:
        row = conn.execute("SELECT * FROM knowledge_sources WHERE id = ?", (source_id,)).fetchone()
        if row is None:
            raise KBError("등록된 폴더를 찾을 수 없어요.")
        folder = Path(row["path"])
        if embedder is None:
            embedder = embedder_for(conn, settings)
        embed_model = embedder.model if embedder else None
        _set_status(conn, source_id, "indexing", None)
        if not folder.is_dir():
            _set_status(conn, source_id, "error", "폴더를 찾을 수 없어요. 이동되었거나 지워졌어요.")
            return {"status": "error", "error": "폴더를 찾을 수 없어요."}

        files = _scan_files(folder)
        seen: set[str] = set()
        embed_off = False
        ocr_cfg = ocr.config_from(conn)
        for path in files:
            rel_path = path.relative_to(folder).as_posix()
            seen.add(rel_path)
            ext = path.suffix.lower().lstrip(".")
            try:
                stat = path.stat()
            except OSError as exc:
                _store_doc(conn, source_id, rel_path, ext=ext, size=0, mtime=0, status="error", error=f"파일 정보를 읽지 못했어요: {exc}")
                continue
            size, mtime = stat.st_size, stat.st_mtime_ns
            existing = conn.execute("SELECT * FROM knowledge_docs WHERE source_id = ? AND rel_path = ?",
                                    (source_id, rel_path)).fetchone()
            if existing and existing["size_bytes"] == size and existing["mtime_ns"] == mtime and existing["status"] in ("ok", "skipped"):
                continue  # 안 바뀐 파일은 건너뛴다
            if size == 0:
                _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="skipped", error="빈 파일")
                continue
            if size > MAX_FILE_BYTES:
                _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="skipped", error="50MB 가 넘는 파일")
                continue
            if ext == "hwpx" and size > HWPX_MAX_BYTES:
                _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="skipped", error="30MB 가 넘는 한글 문서")
                continue
            try:
                text = extract_path(path, ocr_enabled=ocr_cfg["enabled"], ocr_max_pages=ocr_cfg["max_pages"])
            except (KBError, docs_text.DocsTextError, OSError) as exc:
                _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="error", error=str(exc)[:300])
                continue
            if not (text or "").strip():
                _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="skipped",
                           error=_empty_skip_reason(ext))
                continue
            chunks = chunk_text(text, markdown=(ext == "md"))
            if not chunks:
                _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="skipped", error="빈 파일")
                continue
            vectors: list[list[float]] | None = None
            if embedder is not None and not embed_off:
                try:
                    vectors = embedder([c["text"] for c in chunks])
                    if len(vectors) != len(chunks):
                        raise KBError("임베딩 개수가 문단 수와 달라요.")
                except Exception:
                    vectors = None
                    embed_off = True  # 임베딩이 안 되면 이 폴더는 FTS5만으로
            _store_doc(conn, source_id, rel_path, ext=ext, size=size, mtime=mtime, status="ok",
                       title=_doc_title(text, rel_path), chunks=chunks, vectors=vectors,
                       embed_model=embed_model if vectors else None)

        # 지워진 파일 정리
        stale = [r["id"] for r in conn.execute(
            "SELECT id, rel_path FROM knowledge_docs WHERE source_id = ?", (source_id,)).fetchall()
            if r["rel_path"] not in seen]
        if stale:
            with tx(conn):
                conn.executemany("DELETE FROM knowledge_docs WHERE id = ?", [(doc_id,) for doc_id in stale])

        _set_status(conn, source_id, "ready", None, last_indexed_at=_now())
        result = get_source(conn, source_id) or {"status": "ready"}
        return result
    except Exception as exc:  # noqa: BLE001 — 폴더 전체 실패는 상태로 남긴다
        try:
            _set_status(conn, source_id, "error", str(exc)[:300])
        except Exception:
            pass
        return {"status": "error", "error": str(exc)[:300]}
    finally:
        if own:
            conn.close()


def start_index_thread(settings, source_id: str) -> None:
    """색인을 백그라운드로 시작한다(대화를 막지 않음). 상태를 먼저 indexing 으로 바꾼다."""
    conn = connect(settings.db_path)
    try:
        _set_status(conn, source_id, "indexing", None)
    finally:
        conn.close()
    thread = threading.Thread(target=index_source, args=(settings, source_id), name=f"kb-{source_id[:8]}", daemon=True)
    thread.start()


# ── 검색 ────────────────────────────────────────────────────
def _tokens(query: str) -> list[str]:
    tokens = [tok.strip('"\'.,!?()[]{}') for tok in re.split(r"\s+", (query or "").strip())]
    tokens = [tok for tok in tokens if tok and re.search(r"[0-9A-Za-z가-힣]", tok)]
    return tokens[:10]


def _fts_match(tokens: list[str]) -> str:
    return " OR ".join('"' + tok.replace('"', '""') + '"*' for tok in tokens)


def _fts_candidates(conn: sqlite3.Connection, tokens: list[str], source_id: str | None) -> list[tuple[int, float]]:
    """FTS5(bm25) 상위 20 — [(chunk_id, raw_rank)] (좋은 순)."""
    match = _fts_match(tokens)
    params: list = [match]
    source_sql = ""
    if source_id:
        source_sql = " AND d.source_id = ?"
        params.append(source_id)
    sql = (
        "SELECT c.id AS id, bm25(kb_chunks_fts) AS rank FROM kb_chunks_fts "
        "JOIN knowledge_chunks c ON c.id = kb_chunks_fts.rowid "
        "JOIN knowledge_docs d ON d.id = c.doc_id "
        "WHERE kb_chunks_fts MATCH ? AND d.status = 'ok'" + source_sql +
        " ORDER BY rank LIMIT ?"
    )
    params.append(FTS_LIMIT)
    rows = conn.execute(sql, params).fetchall()
    return [(int(r["id"]), float(r["rank"])) for r in rows]


def _like_candidates(conn: sqlite3.Connection, tokens: list[str], source_id: str | None) -> list[tuple[int, float]]:
    """FTS5 를 못 쓸 때의 느린 대체 — LIKE."""
    params: list = []
    where = []
    for tok in tokens[:5]:
        where.append("(c.text LIKE ? OR c.heading LIKE ?)")
        params.extend([f"%{tok}%", f"%{tok}%"])
    sql = ("SELECT c.id AS id, d.rel_path AS rel_path FROM knowledge_chunks c JOIN knowledge_docs d ON d.id = c.doc_id "
           "WHERE d.status = 'ok' AND (" + " OR ".join(where) + ")")
    if source_id:
        sql += " AND d.source_id = ?"
        params.append(source_id)
    sql += " LIMIT ?"
    params.append(FTS_LIMIT)
    rows = conn.execute(sql, params or ["%"]).fetchall()
    return [(int(r["id"]), float(i + 1)) for i, r in enumerate(rows)]


def _vector_candidates(conn: sqlite3.Connection, embedder: Embedder, tokens: list[str], query: str,
                       source_id: str | None) -> list[tuple[int, float]]:
    """질문 임베딩 ↔ 문단 임베딩 코사인 상위 20."""
    query_vector = embedder([query])[0]
    sql = ("SELECT c.id AS id, c.embedding AS embedding FROM knowledge_chunks c "
           "JOIN knowledge_docs d ON d.id = c.doc_id WHERE d.status = 'ok' AND c.embedding IS NOT NULL")
    params: list = []
    if source_id:
        sql += " AND d.source_id = ?"
        params.append(source_id)
    scored: list[tuple[int, float]] = []
    for row in conn.execute(sql, params).fetchall():
        try:
            similarity = _cosine(query_vector, _unpack_vector(row["embedding"]))
        except Exception:
            continue
        if similarity >= MIN_SIMILARITY:
            scored.append((int(row["id"]), similarity))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:FTS_LIMIT]


def _resolve_source(conn: sqlite3.Connection, source: str | None) -> str | None:
    if not source:
        return None
    row = conn.execute("SELECT id FROM knowledge_sources WHERE id = ? OR alias = ?", (source, source)).fetchone()
    return row["id"] if row else "__none__"


def search(conn: sqlite3.Connection, query: str, top_k: int = DEFAULT_TOP_K, *,
           source: str | None = None, embedder: Embedder | None = None) -> dict:
    """하이브리드 검색(FTS5 + 임베딩 → RRF). 결과 {hits, total_candidates, mode}."""
    query = str(query or "").strip()
    top_k = max(1, min(int(top_k or DEFAULT_TOP_K), MAX_TOP_K))
    tokens = _tokens(query)
    if not tokens:
        return {"hits": [], "total_candidates": 0, "mode": "fts"}
    source_id = _resolve_source(conn, source)

    fts_error = False
    try:
        fts_ranked = _fts_candidates(conn, tokens, source_id)
    except sqlite3.OperationalError:
        fts_error = True
        fts_ranked = []
    if fts_error:
        try:
            fts_ranked = _like_candidates(conn, tokens, source_id)
        except sqlite3.OperationalError:
            fts_ranked = []

    vector_ranked: list[tuple[int, float]] = []
    mode = "fts"
    # v0.5.5 Step 3: 키워드(FTS) 히트가 충분하면 임베딩 호출을 건너뛴다(무료 API 429·지연 보호).
    # FTS 히트가 없거나 적을 때만 의미(벡터) 검색을 보강한다.
    if embedder is not None and len(fts_ranked) < EMBEDDING_GATE_MIN_FTS:
        try:
            vector_ranked = _vector_candidates(conn, embedder, tokens, query, source_id)
            if vector_ranked:
                mode = "hybrid"
        except Exception:
            vector_ranked = []
            mode = "fts"

    fused: dict[int, float] = {}
    for rank, (chunk_id, _raw) in enumerate(fts_ranked, 1):
        fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    for rank, (chunk_id, _sim) in enumerate(vector_ranked, 1):
        fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)

    ranked = sorted(((cid, score) for cid, score in fused.items() if score >= RRF_MIN_SCORE),
                    key=lambda pair: pair[1], reverse=True)
    total_candidates = len(ranked)
    hits: list[dict] = []
    total_chars = 0
    for chunk_id, score in ranked:
        if len(hits) >= top_k:
            break
        row = conn.execute(
            "SELECT c.id, c.chunk_no, c.heading, c.text, d.rel_path, d.title FROM knowledge_chunks c "
            "JOIN knowledge_docs d ON d.id = c.doc_id WHERE c.id = ?", (chunk_id,)).fetchone()
        if row is None:
            continue
        text = row["text"]
        if len(text) > MAX_CHUNK_CHARS:
            text = text[:MAX_CHUNK_CHARS] + " …"
        if total_chars + len(text) > MAX_TOTAL_CHARS and hits:
            break
        total_chars += len(text)
        hits.append({
            "file": Path(row["rel_path"]).name,
            "rel_path": row["rel_path"],
            "heading": row["heading"],
            "chunk_no": int(row["chunk_no"]),
            "doc_title": row["title"],
            "score": round(float(score), 6),
            "text": text,
        })
    return {"hits": hits, "total_candidates": total_candidates, "mode": mode}



def documents(conn: sqlite3.Connection, source: str | None = None, limit: int = 20) -> list[dict]:
    """등록된 내 자료의 색인 문서 파일 목록(파일명·경로·문단 수) — kb_search 가 검색 누락 시 직접 확인용으로 돌려준다."""
    source_id = _resolve_source(conn, source)
    limit = max(1, min(int(limit or 20), 50))
    if source_id:
        rows = conn.execute(
            "SELECT d.rel_path, d.title, COUNT(c.id) AS chunks, s.path AS source_path FROM knowledge_docs d "
            "JOIN knowledge_sources s ON s.id = d.source_id "
            "LEFT JOIN knowledge_chunks c ON c.doc_id = d.id WHERE d.source_id = ? "
            "GROUP BY d.id ORDER BY d.rel_path LIMIT ?", (source_id, limit)).fetchall()
    else:
        rows = conn.execute(
            "SELECT d.rel_path, d.title, COUNT(c.id) AS chunks, s.path AS source_path FROM knowledge_docs d "
            "JOIN knowledge_sources s ON s.id = d.source_id "
            "LEFT JOIN knowledge_chunks c ON c.doc_id = d.id "
            "GROUP BY d.id ORDER BY d.rel_path LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        full = str(Path(str(r["source_path"] or "")) / str(r["rel_path"])) if r["source_path"] else str(r["rel_path"])
        out.append({"file": Path(r["rel_path"]).name, "rel_path": r["rel_path"], "path": full,
                    "title": r["title"], "chunks": int(r["chunks"] or 0)})
    return out


# ── 프롬프트 주입 (§18.4) ───────────────────────────────────
def prompt_block(conn: sqlite3.Connection, question: str, top_k: int = PROMPT_MAX_HITS, *,
                 embedder: Embedder | None = None, source: str | None = None) -> str:
    """질문과 관련된 문단이 있을 때만 '[내 자료에서 찾은 문단]' 블록을 만든다. 없으면 빈 문자열."""
    if not has_sources(conn):
        return ""
    result = search(conn, question, top_k=min(top_k, PROMPT_MAX_HITS), source=source, embedder=embedder)
    hits = result["hits"]
    if not hits:
        return ""
    lines = ["[내 자료에서 찾은 문단]"]
    for hit in hits:
        lines.append(f"- 출처: {hit['rel_path']} (문단 {hit['chunk_no']})")
        for line in hit["text"].splitlines():
            lines.append("  " + line)
    return "\n".join(lines)


__all__ = [
    "KBError", "Embedder", "chunk_text", "extract_pdf", "embedder_for", "list_sources", "get_source",
    "has_sources", "add_source", "remove_source", "index_source", "start_index_thread", "search", "documents", "prompt_block",
]
