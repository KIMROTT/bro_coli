"""장기 기억 — MEMORY.md(사람이 읽는 문서) + memory_items(구조화 기억, FTS5 검색) (§7.2~7.4)."""

from __future__ import annotations

import difflib
import os
import re
import sqlite3
from pathlib import Path

from ..db import repo

MEMORY_KINDS = ("fact", "preference", "project", "contact", "rule")
MEMORY_SAVE_MODES = ("auto", "ask")     # auto: 바로 저장(기본) / ask: 후보 카드에서 고른 것만 저장
MAX_MEMORY_CANDIDATES = 10
MEMORY_PROMPT_LIMIT = 2200   # memory.memory_char_limit 기본값 — 상한 설정이 없을 때 쓰는 기본
MEMORY_TEXT_MAX = 200
DEDUPE_RATIO = 0.9
SIMILAR_MERGE_RATIO = 0.78   # 이 이상 비슷하거나 한 문장이 다른 문장에 포함되면 새로 만들지 않고 병합·갱신
MEMORY_HEADER = "# 장기 기억\n"


def char_limit(conn) -> int:
    """`memory.memory_char_limit` — MEMORY.md 프롬프트 반영·자동 패치 상한(기본 2,200자, 0 = 상한 없음)."""
    if conn is None:
        return MEMORY_PROMPT_LIMIT
    try:
        value = repo.get_setting(conn, "memory.memory_char_limit", MEMORY_PROMPT_LIMIT)
    except Exception:  # noqa: BLE001 — 설정을 못 읽으면 기본값
        return MEMORY_PROMPT_LIMIT
    if isinstance(value, bool) or value is None or value == "":
        return MEMORY_PROMPT_LIMIT
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return MEMORY_PROMPT_LIMIT

# 민감정보 제외 규칙(하드) — 저장 후보 단계에서 차단한다.
_SENSITIVE = (
    re.compile(r"\b\d{6}[- ]?[1-9]\d{6}\b"),                                        # 주민등록번호
    re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b"),                          # 카드번호
    re.compile(r"\b\d{2,6}-\d{2,6}-\d{4,8}\b"),                                      # 계좌번호 모양
    re.compile(r"\b(sk-[A-Za-z0-9_\-]{8,}|sk-ant-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{20,}|AQ\.[A-Za-z0-9_\-]{20,}|"
               r"gsk_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9\-]{10,})\b"),
    re.compile(r"(?i)(bearer\s+[A-Za-z0-9._\-]{8,}|api[_-]?key\s*[=:]\s*\S{6,})"),
    re.compile(r"(?i)\b(비밀번호|패스워드|password|passwd|secret)\s*[:=]?\s*\S{4,}"),
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),                                             # 긴 hex
    re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b"),                                     # 긴 base64
)


class MemoryError(ValueError):
    """기억 저장 규칙 위반(빈 내용·길이 초과·민감정보)."""


# v0.6.2 S8: 개인정보(이메일·전화번호·도로명/지번 주소)는 장기 기억에 저장하지 않는다.
_PERSONAL_INFO = (
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),                       # 이메일
    re.compile(r"(?<!\d)(?:\+?82[\-.\s]?)?0\d{1,2}[\-.\s]\d{3,4}[\-.\s]\d{4}(?!\d)"),          # 전화번호(010-1234-5678 등)
    re.compile(r"(?<!\d)(?:0\d{1,2})[\-.\s]?\d{3,4}[\-.\s]?\d{4}(?!\d)\s*(?:로|으로)?\b"),      # 공백 구분 전화번호
    re.compile(r"[가-힣]{2,}(?:로|길)\s*\d+(?:\s*[-]\s*\d+)?(?:\s*[가-힣0-9]+(?:호|층|동))?"),    # 도로명주소
    re.compile(r"[가-힣]{2,}(?:동|읍|면|리|가)\s*(?:산\s*)?\d+(?:\s*[-]\s*\d+)?(?:\s*[가-힣0-9]+(?:호|층))?"),  # 지번주소
)


def looks_personal_info(text: str) -> bool:
    """이메일·전화번호·주소 같은 개인정보 항목인지 — 기억 저장 전에 차단한다(v0.6.2 S8)."""
    return any(pattern.search(str(text or "")) for pattern in _PERSONAL_INFO)


def looks_sensitive(text: str) -> bool:
    return looks_personal_info(text) or any(pattern.search(text or "") for pattern in _SENSITIVE)


# ── MEMORY.md ───────────────────────────────────────────────
def memory_path(settings) -> Path:
    return Path(settings.data_dir) / "MEMORY.md"


def ensure_memory_md(settings) -> str:
    path = memory_path(settings)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(MEMORY_HEADER, encoding="utf-8")
    return path.read_text(encoding="utf-8")


def read_memory_md(settings) -> str:
    return ensure_memory_md(settings)


def write_memory_md(settings, text: str, *, limit: int | None = None) -> dict:
    if not isinstance(text, str):
        raise MemoryError("MEMORY.md 내용은 문자열이어야 합니다.")
    if len(text) > 50_000:
        raise MemoryError("MEMORY.md 가 너무 깁니다(최대 50,000자). 줄여 주세요.")
    path = memory_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    cap = MEMORY_PROMPT_LIMIT if limit is None else max(0, int(limit))
    return {"ok": True, "chars": len(text), "prompt_limit": cap,
            "over_limit": bool(cap > 0 and len(text) > cap)}


# ── memory_items ───────────────────────────────────────────
def _item(row) -> dict | None:
    if row is None:
        return None
    item = dict(row)
    item["pinned"] = bool(item["pinned"])
    return item


def get_item(conn: sqlite3.Connection, item_id: str) -> dict | None:
    return _item(conn.execute("SELECT * FROM memory_items WHERE id = ?", (item_id,)).fetchone())


def list_items(conn: sqlite3.Connection, kind: str | None = None) -> list[dict]:
    if kind:
        rows = conn.execute("SELECT * FROM memory_items WHERE kind = ? ORDER BY pinned DESC, updated_at DESC, rowid DESC", (kind,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM memory_items ORDER BY pinned DESC, updated_at DESC, rowid DESC").fetchall()
    return [_item(r) for r in rows]


def _clean_text(text, max_len: int = MEMORY_TEXT_MAX) -> str:
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        raise MemoryError("기억할 내용이 비어 있어요.")
    if len(cleaned) > max_len:
        raise MemoryError(f"기억은 한 문장 {max_len}자 안으로 줄여 주세요(지금 {len(cleaned)}자).")
    if looks_sensitive(cleaned):
        raise MemoryError("민감정보(비밀번호·API 키·카드번호 등)로 보여 기억에 저장하지 않았어요.")
    return cleaned


def clean_candidate(text: str) -> str | None:
    """기억 후보 문장 검증(빈 값·길이·민감정보). 통과하면 다듬은 문장, 아니면 None."""
    try:
        return _clean_text(text)
    except MemoryError:
        return None


def append_memory_patch(settings, patch: str, *, limit: int | None = None) -> bool:
    """MEMORY.md 끝에 추가분을 덧붙인다. 민감정보·상한 초과면 붙이지 않고 False.

    limit: memory.memory_char_limit (None 이면 기본 2,200자, 0 이면 상한 없음)
    """
    raw = str(patch or "").strip()
    if not raw or looks_sensitive(raw):
        return False
    current = read_memory_md(settings).rstrip()
    combined = current + "\n" + raw + f"\n<!-- 자동 요약 {repo.now_iso()[:10]} -->\n"
    cap = MEMORY_PROMPT_LIMIT if limit is None else max(0, int(limit))
    if cap > 0 and len(combined) > cap:
        return False
    write_memory_md(settings, combined, limit=cap if limit is not None else None)
    return True


def apply_candidates(conn: sqlite3.Connection, settings, items: list[dict], md_patch: str = "") -> dict:
    """'물어보고 저장' 카드에서 고른 기억 후보를 저장한다(민감정보는 여기서도 막힌다)."""
    saved: list[dict] = []
    deduped = 0
    rejected: list[dict] = []
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("kind") or "fact")
        text = str(raw.get("text") or "").strip()
        update_id = str(raw.get("update_id") or "").strip() or None
        try:
            item = add_item(conn, kind, text, pinned=bool(raw.get("pinned")), update_id=update_id)
        except MemoryError as exc:
            rejected.append({"text": text[:80], "reason": str(exc)})
            continue
        if item.get("deduped"):
            deduped += 1
        else:
            saved.append(item)
    md_applied = append_memory_patch(settings, md_patch) if str(md_patch or "").strip() else False
    return {"saved": saved, "deduped": deduped, "rejected": rejected, "md_applied": md_applied}


def _norm_for_match(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(text or "").casefold())


def _similarity(a: str, b: str) -> float:
    """유사도 — 정규화 문자열 기준 SequenceMatcher + 한쪽이 다른 쪽에 통째로 들어가면 1.0."""
    na, nb = _norm_for_match(a), _norm_for_match(b)
    if not na or not nb:
        return 0.0
    if na in nb or nb in na:
        return 1.0
    ratio = difflib.SequenceMatcher(None, na, nb).ratio()
    # "답변은 짧고 결론부터 말한다" ↔ "답변은 짧고 결론부터 말하고 근거는 뒤에 붙인다" 처럼
    # 앞부분이 길게 같으면 같은 선호·규칙을 더 자세히 쓴 것으로 보고 병합 대상으로 본다.
    prefix = len(os.path.commonprefix([na, nb]))
    if prefix >= min(10, min(len(na), len(nb))):
        ratio = max(ratio, 0.85)
    return ratio


def find_similar_item(conn: sqlite3.Connection, text: str, *,
                      threshold: float = SIMILAR_MERGE_RATIO) -> dict | None:
    """기존 기억 중 같은 사실에 해당할 만큼 비슷한 항목을 찾는다(v0.6.2 S8 병합용)."""
    best = None
    best_ratio = 0.0
    for existing in list_items(conn):
        ratio = _similarity(existing["text"], text)
        if ratio > best_ratio:
            best, best_ratio = existing, ratio
    if best is not None and best_ratio >= threshold:
        return best
    return None


def merge_texts(existing: str, new: str) -> str:
    """같은 사실의 두 문장 중 더 길고 구체적인 쪽을 남긴다(길이가 같으면 새 문장)."""
    old = str(existing or "").strip()
    cur = str(new or "").strip()
    if not old:
        return cur
    if not cur:
        return old
    return cur if len(cur) >= len(old) else old


def add_item(conn: sqlite3.Connection, kind: str, text: str, *, source_message_id: str | None = None,
             pinned: bool = False, update_id: str | None = None) -> dict:
    """기억 1건 추가 — 유사 기억은 새로 만들지 않고 병합·갱신한다(중복 금지).

    - update_id 가 기존 항목을 가리키면 그 항목을 고친다(더 정확·완전한 문장으로 갱신).
    - 아니면 기존 항목과 비교해 78% 이상 비슷하거나 한 문장이 다른 문장에 포함되면 병합한다.
      더 길고 구체적인 문장을 남기고, pinned 는 한 번 켜지면 유지한다.
    """
    if kind not in MEMORY_KINDS:
        raise MemoryError(f"기억 종류(kind)는 {', '.join(MEMORY_KINDS)} 중 하나여야 합니다.")
    cleaned = _clean_text(text)
    if update_id:
        existing = get_item(conn, update_id)
        if existing is not None:
            merged_text = cleaned if len(cleaned) >= len(existing["text"]) or _similarity(existing["text"], cleaned) >= 0.5 else existing["text"]
            with repo.tx(conn):
                conn.execute(
                    "UPDATE memory_items SET kind = ?, text = ?, pinned = CASE WHEN ? THEN 1 ELSE pinned END, updated_at = ? WHERE id = ?",
                    (kind, merged_text, 1 if pinned else 0, repo.now_iso(), update_id),
                )
            item = get_item(conn, update_id)
            item["deduped"] = True
            item["merged"] = merged_text != existing["text"] or kind != existing["kind"] or bool(pinned and not existing["pinned"])
            return item
    best = None
    best_ratio = 0.0
    for existing in list_items(conn):
        ratio = _similarity(existing["text"], cleaned)
        if ratio > best_ratio:
            best, best_ratio = existing, ratio
    if best is not None and best_ratio >= SIMILAR_MERGE_RATIO:
        merged_text = cleaned if len(cleaned) > len(best["text"]) else best["text"]
        merged_kind = kind if kind == best["kind"] else best["kind"]
        changed = merged_text != best["text"] or merged_kind != best["kind"]
        with repo.tx(conn):
            conn.execute(
                "UPDATE memory_items SET kind = ?, text = ?, updated_at = ?, pinned = CASE WHEN ? THEN 1 ELSE pinned END WHERE id = ?",
                (merged_kind, merged_text, repo.now_iso(), 1 if pinned else 0, best["id"]),
            )
        item = get_item(conn, best["id"])
        item["deduped"] = True
        item["merged"] = changed or bool(pinned and not best["pinned"])
        return item
    item_id = repo.new_id("mem")
    ts = repo.now_iso()
    with repo.tx(conn):
        conn.execute(
            "INSERT INTO memory_items(id, kind, text, source_message_id, pinned, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (item_id, kind, cleaned, source_message_id, 1 if pinned else 0, ts, ts),
        )
    item = get_item(conn, item_id)
    item["deduped"] = False
    return item


def update_item(conn: sqlite3.Connection, item_id: str, *, text: str | None = None, kind: str | None = None,
                pinned: bool | None = None) -> dict | None:
    existing = get_item(conn, item_id)
    if existing is None:
        return None
    sets, params = [], []
    if text is not None:
        sets.append("text = ?")
        params.append(_clean_text(text))
    if kind is not None:
        if kind not in MEMORY_KINDS:
            raise MemoryError(f"기억 종류(kind)는 {', '.join(MEMORY_KINDS)} 중 하나여야 합니다.")
        sets.append("kind = ?")
        params.append(kind)
    if pinned is not None:
        sets.append("pinned = ?")
        params.append(1 if pinned else 0)
    if not sets:
        return existing
    sets.append("updated_at = ?")
    params.append(repo.now_iso())
    params.append(item_id)
    with repo.tx(conn):
        conn.execute(f"UPDATE memory_items SET {', '.join(sets)} WHERE id = ?", params)
    return get_item(conn, item_id)


def delete_item(conn: sqlite3.Connection, item_id: str) -> bool:
    with repo.tx(conn):
        cur = conn.execute("DELETE FROM memory_items WHERE id = ?", (item_id,))
    return cur.rowcount > 0


def clear_all(conn: sqlite3.Connection, settings) -> None:
    with repo.tx(conn):
        conn.execute("DELETE FROM memory_items")
    write_memory_md(settings, MEMORY_HEADER)


def search_items(conn: sqlite3.Connection, query: str, limit: int = 10) -> list[dict]:
    """FTS5 접두 매칭('한국어*') 우선, 실패·빈 결과면 LIKE 로 떨어진다."""
    tokens = [tok for tok in re.split(r"\s+", (query or "").strip()) if tok][:8]
    if not tokens:
        return []
    match = " AND ".join('"' + tok.replace('"', '""') + '"*' for tok in tokens)
    try:
        rows = conn.execute(
            "SELECT m.* FROM memory_items m JOIN memory_fts f ON f.rowid = m.rowid "
            "WHERE memory_fts MATCH ? ORDER BY bm25(memory_fts) LIMIT ?",
            (match, int(limit)),
        ).fetchall()
        if rows:
            return [_item(r) for r in rows]
    except sqlite3.OperationalError:
        pass
    like = "%" + tokens[0] + "%"
    rows = conn.execute(
        "SELECT * FROM memory_items WHERE text LIKE ? ORDER BY pinned DESC, updated_at DESC LIMIT ?",
        (like, int(limit)),
    ).fetchall()
    return [_item(r) for r in rows]


def pinned_items(conn: sqlite3.Connection, limit: int = 10) -> list[dict]:
    rows = conn.execute("SELECT * FROM memory_items WHERE pinned = 1 ORDER BY updated_at DESC, rowid DESC LIMIT ?", (limit,)).fetchall()
    return [_item(r) for r in rows]


def memory_prompt_text(conn: sqlite3.Connection, settings) -> str:
    """프롬프트에 넣을 요약 — MEMORY.md 앞 memory.memory_char_limit(기본 2,200)자 + 고정(pinned) 항목."""
    md = read_memory_md(settings).strip()
    limit = char_limit(conn)
    if limit > 0:
        body = md[:limit]
        if len(md) > limit:
            body += "\n…(요약 상한을 넘어 뒤쪽은 생략)"
    else:
        body = md
    pinned = pinned_items(conn)
    if pinned:
        body += "\n\n## 항상 기억할 것(고정)\n" + "\n".join(f"- {p['text']}" for p in pinned)
    return body or "(아직 저장된 장기 기억이 없습니다)"


def export_md(conn: sqlite3.Connection, settings) -> str:
    lines = [read_memory_md(settings).rstrip(), "", "## 기억 항목", ""]
    for item in list_items(conn):
        pin = " [고정]" if item["pinned"] else ""
        lines.append(f"- ({item['kind']}) {item['text']} ({str(item['created_at'])[:10]}){pin}")
    return "\n".join(lines) + "\n"


__all__ = ["MEMORY_KINDS", "MEMORY_SAVE_MODES", "MAX_MEMORY_CANDIDATES", "MEMORY_PROMPT_LIMIT", "MEMORY_TEXT_MAX",
           "DEDUPE_RATIO", "SIMILAR_MERGE_RATIO", "MEMORY_HEADER", "char_limit",
           "MemoryError", "looks_sensitive", "looks_personal_info", "find_similar_item", "merge_texts",
           "memory_path", "ensure_memory_md", "read_memory_md",
           "write_memory_md", "get_item", "list_items", "add_item", "update_item", "delete_item",
           "clear_all", "search_items", "pinned_items", "memory_prompt_text", "export_md",
           "clean_candidate", "append_memory_patch", "apply_candidates"]
