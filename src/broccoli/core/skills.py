"""스킬 — skills/*.md 파일이 원본, DB(skills)는 목록 캐시 (§6)."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from ..db import repo

SKILLS_INDEX_LIMIT = 20   # v0.6.2 T1: 60→20, 목표 키워드와 겹치는 스킬 우선
SKILL_MAX_BYTES = 24576  # M4-3 D4: 한국어 UTF-8(3B/자) 7,000자 + 머리말을 담도록 8KB→24KB
BUILTIN_SOURCE = "builtin"
BUNDLED_STATE_FILE = ".bundled_state.json"
BUNDLED_DIR = Path(__file__).resolve().parents[1] / "skills_bundled"
BUILTIN_DEFAULT_DESC = "Broccoli Agent 기본 스킬"
# v0.5.4: 구버전 자동 생성 진단 스킬 퇴역 목록 — source: auto 인 것만 skills/.trash/ 로 옮긴다
LEGACY_AUTO_SKILLS = ("browser_open-실패-원인-진단",)

NAME_MAX = 60
DESC_MAX = 200
BODY_MAX = 7000
TRIGGERS_MAX = 8
MAX_VERSIONS = 10       # 스킬당 보관하는 최근 버전 수
EXTERNAL_DIRS_MAX = 5   # M3-4 D6: 외부 스킬 폴더 최대 개수
INDEX_DESC_LIMIT_DEFAULT = 36  # v0.6.2 T1: 프롬프트 카탈로그의 한 줄 설명 길이(30~40자)
INDEX_TRIGGERS_MAX = 3         # v0.6.2 T1: 카탈로그에 나열하는 트리거 수
INDEX_TRIGGER_CHARS = 16


class SkillError(ValueError):
    """스킬 규칙 위반(사용자에게 보여 줄 한국어 메시지)."""


# ── 경로 ────────────────────────────────────────────────────
def skills_dir(settings) -> Path:
    path = Path(settings.data_dir) / "skills"
    path.mkdir(parents=True, exist_ok=True)
    return path


def trash_dir(settings) -> Path:
    path = skills_dir(settings) / ".trash"
    path.mkdir(parents=True, exist_ok=True)
    return path


def skill_path(settings, slug: str) -> Path:
    slug = str(slug or "").strip()
    if not slug or any(ch in slug for ch in '/\\:*?"<>|') or slug in (".", ".."):
        raise SkillError("스킬 이름(슬러그)이 올바르지 않습니다.")
    return skills_dir(settings) / f"{slug}.md"


# ── 슬러그 ──────────────────────────────────────────────────
_BAD_CHARS = re.compile(r'[\\/:*?"<>|#\.`\[\](){},;!~\'\n\r\t]+')


def slugify(name: str) -> str:
    """한글 유지, 공백→'-', 금지 문자 제거, 중복 '-' 정리."""
    text = str(name or "").strip().lower()
    text = _BAD_CHARS.sub(" ", text)
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return (text[:60] or "skill")


def unique_slug(settings, name: str) -> str:
    base = slugify(name)
    slug = base
    index = 2
    while (skills_dir(settings) / f"{slug}.md").exists():
        slug = f"{base}-{index}"
        index += 1
    return slug


# ── frontmatter ─────────────────────────────────────────────
def _parse_scalar(raw: str):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        try:
            value = json.loads(raw)
            if isinstance(value, list):
                return [str(v) for v in value]
        except ValueError:
            pass
        return [part.strip().strip("\"'") for part in raw[1:-1].split(",") if part.strip()]
    low = raw.lower()
    if low in ("true", "false"):
        return low == "true"
    if re.fullmatch(r"-?\d+", raw):
        return int(raw)
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("\"", "'"):
        return raw[1:-1]
    return raw


def parse_skill_text(text: str) -> tuple[dict, str]:
    """마크다운 스킬 파일 → (frontmatter dict, 본문). frontmatter 가 없어도 동작한다."""
    raw = (text or "").lstrip("\ufeff")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3 and not parts[0].strip():
            meta: dict = {}
            for line in parts[1].splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or ":" not in stripped:
                    continue
                key, value = stripped.split(":", 1)
                meta[key.strip()] = _parse_scalar(value)
            return meta, parts[2].lstrip("\n")
    return {}, raw


def render_skill_text(meta: dict, body: str) -> str:
    triggers = [str(t) for t in (meta.get("triggers") or []) if str(t).strip()][:TRIGGERS_MAX]
    lines = [
        "---",
        f"name: {_one_line(meta.get('name'))}",
        f"description: {_one_line(meta.get('description'))}",
        f"triggers: {json.dumps(triggers, ensure_ascii=False)}",
        f"version: {int(meta.get('version') or 1)}",
        f"enabled: {'true' if meta.get('enabled', True) else 'false'}",
        f"created: {meta.get('created') or _today()}",
        f"updated: {meta.get('updated') or _today()}",
        *([f"last_used: {meta.get('last_used')}"] if meta.get("last_used") else []),
        f"use_count: {int(meta.get('use_count') or 0)}",
        f"source: {'auto' if meta.get('source') == 'auto' else ('builtin' if meta.get('source') == 'builtin' else 'user')}",
        "---",
        "",
        (body or "").strip() + "\n",
    ]
    return "\n".join(lines)


def _one_line(value) -> str:
    return " ".join(str(value or "").replace("\n", " ").split())


def _today() -> str:
    # v0.8.2: CI(UTC)와 한국(KST) 날짜 경계가 달라도 last_used·created·updated 가 같은 날짜를 쓰도록 KST 기준
    return datetime.now(repo.KST).date().isoformat()


def _meta_from_file(path: Path) -> tuple[dict, str] | None:
    try:
        meta, body = parse_skill_text(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    slug = path.stem
    meta["slug"] = slug
    meta.setdefault("name", slug)
    meta.setdefault("description", "")
    meta.setdefault("triggers", [])
    meta.setdefault("version", 1)
    meta["enabled"] = bool(meta.get("enabled", True))
    meta.setdefault("created", "")
    meta.setdefault("updated", "")
    meta.setdefault("use_count", 0)
    meta.setdefault("source", "user")
    meta["path"] = str(path)
    return meta, body


def _validate(*, name: str, description: str, body: str) -> tuple[str, str, str]:
    name = _one_line(name)[:NAME_MAX]
    description = _one_line(description)[:DESC_MAX]
    body = str(body or "").strip()
    if not name:
        raise SkillError("스킬 이름이 비어 있어요.")
    if not description:
        raise SkillError("스킬 설명(한 줄)이 비어 있어요. 언제 쓰는 스킬인지 적어 주세요.")
    if not body:
        raise SkillError("스킬 본문이 비어 있어요.")
    if len(body) > BODY_MAX:
        raise SkillError(f"스킬 본문이 너무 길어요(최대 {BODY_MAX}자).")
    return name, description, body


# ── DB 동기화 ───────────────────────────────────────────────
def _sync_row(conn: sqlite3.Connection, meta: dict) -> None:
    with repo.tx(conn):
        conn.execute(
            "INSERT INTO skills(slug, name, description, path, enabled, version, source, use_count, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(slug) DO UPDATE SET "
            "name = excluded.name, description = excluded.description, path = excluded.path, enabled = excluded.enabled, "
            "version = excluded.version, source = excluded.source, use_count = excluded.use_count, updated_at = excluded.updated_at",
            (meta["slug"], meta["name"], meta["description"], meta["path"], 1 if meta.get("enabled", True) else 0,
             int(meta.get("version") or 1), "auto" if meta.get("source") == "auto" else "user",
             int(meta.get("use_count") or 0), str(meta.get("updated") or repo.now_iso())),
        )


def _save_version(conn: sqlite3.Connection | None, meta: dict, body: str) -> None:
    """저장할 때마다 그 버전의 스냅샷을 남기고 스킬당 최근 MAX_VERSIONS 개만 유지한다."""
    if conn is None:
        return
    slug = meta["slug"]
    with repo.tx(conn):
        conn.execute(
            "INSERT INTO skill_versions(slug, version, name, description, triggers_json, body, source, created_at) "
            "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(slug, version) DO UPDATE SET name = excluded.name, "
            "description = excluded.description, triggers_json = excluded.triggers_json, body = excluded.body, "
            "source = excluded.source, created_at = excluded.created_at",
            (slug, int(meta.get("version") or 1), str(meta.get("name") or slug), str(meta.get("description") or ""),
             json.dumps([str(t) for t in (meta.get("triggers") or [])], ensure_ascii=False), body or "",
             "auto" if meta.get("source") == "auto" else "user", repo.now_iso()))
        conn.execute(
            "DELETE FROM skill_versions WHERE slug = ? AND id NOT IN "
            "(SELECT id FROM skill_versions WHERE slug = ? ORDER BY version DESC, id DESC LIMIT ?)",
            (slug, slug, MAX_VERSIONS))


def list_versions(settings, conn: sqlite3.Connection | None, slug: str, limit: int = MAX_VERSIONS) -> list[dict]:
    """스킬 버전 기록(최신 버전 먼저)."""
    skill_path(settings, slug)  # 슬러그 검증
    if conn is None:
        return []
    rows = conn.execute(
        "SELECT * FROM skill_versions WHERE slug = ? ORDER BY version DESC, id DESC LIMIT ?",
        (slug, max(1, min(int(limit), 50)))).fetchall()
    out: list[dict] = []
    for row in rows:
        try:
            triggers = json.loads(row["triggers_json"] or "[]")
        except ValueError:
            triggers = []
        out.append({"slug": row["slug"], "version": int(row["version"]), "name": row["name"],
                    "description": row["description"], "triggers": triggers, "body": row["body"],
                    "source": row["source"], "created_at": row["created_at"], "chars": len(row["body"] or "")})
    return out


def rollback_skill(settings, conn: sqlite3.Connection | None, slug: str, version: int) -> dict | None:
    """옛 버전의 이름·설명·트리거·본문으로 되돌린다. 되돌리기도 새 버전(+1)으로 기록된다."""
    current = read_skill(settings, slug, conn)
    if current is None or conn is None:
        return None
    row = conn.execute("SELECT * FROM skill_versions WHERE slug = ? AND version = ?", (slug, int(version))).fetchone()
    if row is None:
        return None
    try:
        triggers = json.loads(row["triggers_json"] or "[]")
    except ValueError:
        triggers = []
    return update_skill(settings, conn, slug, name=row["name"], description=row["description"],
                        body=row["body"], triggers=triggers)


def scan_skills(settings, conn: sqlite3.Connection | None = None) -> list[dict]:
    """skills/*.md 를 훑어 메타 목록을 돌려주고, conn 이 있으면 DB 목록을 맞춘다(사라진 파일은 행 삭제)."""
    folder = skills_dir(settings)
    found: list[dict] = []
    for path in sorted(folder.glob("*.md")):
        parsed = _meta_from_file(path)
        if parsed is None:
            continue
        meta, _body = parsed
        found.append(meta)
    if conn is not None:
        slugs = [m["slug"] for m in found]
        for meta in found:
            _sync_row(conn, meta)
        with repo.tx(conn):
            if slugs:
                placeholders = ",".join("?" for _ in slugs)
                conn.execute(f"DELETE FROM skills WHERE slug NOT IN ({placeholders})", slugs)
            else:
                conn.execute("DELETE FROM skills")
    return found


def list_skills(settings, conn: sqlite3.Connection | None = None, *, sort: str = "recent") -> list[dict]:
    """앱 스킬 목록(+ conn 이 있으면 외부 스킬 폴더의 읽기 전용 스킬을 뒤에 합친다, M3-4 D6)."""
    rows: list[dict] = []
    for m in scan_skills(settings, conn):
        row = {k: m.get(k) for k in _SKILL_PUBLIC_KEYS}
        row["read_only"] = False
        row["external"] = False
        rows.append(row)
    if conn is not None:
        for m in external_skills(settings, conn, taken=[r["slug"] for r in rows]):
            row = {k: m.get(k) for k in _SKILL_PUBLIC_KEYS}
            row["read_only"] = True
            row["external"] = True
            rows.append(row)
    if sort == "name":
        rows.sort(key=lambda m: str(m.get("name") or "").lower())
    elif sort == "use":
        rows.sort(key=lambda m: (-int(m.get("use_count") or 0), str(m.get("name") or "").lower()))
    else:
        rows.sort(key=lambda m: (str(m.get("updated") or "")), reverse=True)
    return rows


_SKILL_PUBLIC_KEYS = ("slug", "name", "description", "triggers", "version", "enabled", "created", "updated",
                      "last_used", "use_count", "source", "path")


def external_dirs(conn) -> list[str]:
    """외부 스킬 폴더 목록(읽기 전용) — app_settings `skills.external_dirs`, 최대 5개."""
    raw = repo.get_setting(conn, "skills.external_dirs", []) or []
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if text and text not in out:
            out.append(text)
    return out[:EXTERNAL_DIRS_MAX]


def index_desc_limit(conn) -> int:
    value = repo.get_setting(conn, "skills.index_desc_limit", INDEX_DESC_LIMIT_DEFAULT)
    if isinstance(value, bool) or value is None or value == "":
        return INDEX_DESC_LIMIT_DEFAULT
    try:
        return max(10, min(200, int(value)))
    except (TypeError, ValueError):
        return INDEX_DESC_LIMIT_DEFAULT


def external_skills(settings, conn, *, taken=None) -> list[dict]:
    """외부 스킬 폴더의 최상위 *.md 를 읽기 전용 메타로 읽는다(DB 에 쓰지 않는다).

    - 슬러그는 파일 이름(stem). `taken`(앱 스킬 슬러그)과 겹치면 앱 스킬 우선으로 제외.
    - 심볼릭 링크는 따라가지 않고, 먼저 나온 폴더의 같은 슬러그가 이긴다.
    """
    if conn is None:
        return []
    seen: set[str] = set(taken or ())
    try:
        app_root = skills_dir(settings).resolve()
    except OSError:
        app_root = None
    out: list[dict] = []
    for raw in external_dirs(conn):
        try:
            folder = Path(str(raw)).expanduser()
            if not folder.is_dir():
                continue
            root = folder.resolve()
        except OSError:
            continue
        if app_root is not None and root == app_root:
            continue  # 앱 스킬 폴더를 외부 폴더로 중복 등록한 경우
        for path in sorted(root.glob("*.md")):
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            slug = path.stem
            if slug in seen:
                continue
            try:
                meta, _body = parse_skill_text(text)
            except Exception:  # noqa: BLE001 — 깨진 파일은 건너뛴다
                continue
            seen.add(slug)
            out.append({
                "slug": slug, "name": meta.get("name") or slug, "description": meta.get("description") or "",
                "triggers": meta.get("triggers") or [], "version": meta.get("version") or 1,
                "enabled": bool(meta.get("enabled", True)), "created": meta.get("created") or "",
                "updated": meta.get("updated") or "", "last_used": meta.get("last_used") or "",
                "use_count": 0, "source": "external", "path": str(path),
            })
    return out


def read_external_skill(settings, conn, slug: str) -> dict | None:
    """외부 스킬 폴더의 스킬 하나를 본문까지 읽어 돌려준다(읽기 전용). 앱 스킬과 슬러그가 겹치면 None."""
    app_slugs = [m["slug"] for m in scan_skills(settings, None)]
    for meta in external_skills(settings, conn, taken=app_slugs):
        if meta["slug"] == slug:
            try:
                text = Path(meta["path"]).read_text(encoding="utf-8")
                _m, body = parse_skill_text(text)
            except (OSError, UnicodeDecodeError):
                return None
            return {**meta, "body": body, "text": text, "read_only": True, "external": True}
    return None


def read_skill(settings, slug: str, conn: sqlite3.Connection | None = None) -> dict | None:
    path = skill_path(settings, slug)
    if not path.exists():
        return None
    parsed = _meta_from_file(path)
    if parsed is None:
        return None
    meta, body = parsed
    if conn is not None:
        _sync_row(conn, meta)
    return {**meta, "body": body, "text": path.read_text(encoding="utf-8")}


def create_skill(settings, conn: sqlite3.Connection | None, *, name: str, description: str, body: str,
                 triggers: list[str] | None = None, source: str = "user", slug: str | None = None) -> dict:
    name, description, body = _validate(name=name, description=description, body=body)
    slug = slugify(slug) if slug else unique_slug(settings, name)
    path = skill_path(settings, slug)
    if path.exists():
        raise SkillError(f"같은 슬러그의 스킬이 이미 있어요: {slug}")
    folder = skills_dir(settings)
    existing = {p.stem for p in folder.glob("*.md")}
    if slug in existing:
        raise SkillError(f"같은 슬러그의 스킬이 이미 있어요: {slug}")
    today = _today()
    meta = {"slug": slug, "name": name, "description": description,
            "triggers": [str(t).strip() for t in (triggers or []) if str(t).strip()][:TRIGGERS_MAX],
            "version": 1, "enabled": True, "created": today, "updated": today, "use_count": 0,
            "source": "auto" if source == "auto" else "user", "path": str(path)}
    text = render_skill_text(meta, body)
    if len(text.encode("utf-8")) > SKILL_MAX_BYTES:
        raise SkillError(f"스킬 파일이 너무 커요(최대 {SKILL_MAX_BYTES // 1024}KB). 본문을 줄여 주세요.")
    path.write_text(text, encoding="utf-8")
    if conn is not None:
        _sync_row(conn, meta)
    _save_version(conn, meta, body)
    return read_skill(settings, slug, conn)


def update_skill(settings, conn: sqlite3.Connection | None, slug: str, *, name: str | None = None,
                 description: str | None = None, body: str | None = None,
                 triggers: list[str] | None = None, enabled: bool | None = None) -> dict | None:
    current = read_skill(settings, slug, conn)
    if current is None:
        return None
    new_meta = dict(current)
    new_body = current["body"] if body is None else body
    new_name, new_desc, new_body = _validate(
        name=current["name"] if name is None else name,
        description=current["description"] if description is None else description,
        body=new_body,
    )
    changed = False
    if new_name != current["name"] or new_desc != current["description"] or new_body.strip() != current["body"].strip():
        changed = True
    if triggers is not None and [str(t) for t in triggers] != list(current.get("triggers") or []):
        changed = True
    if enabled is not None and bool(enabled) != bool(current.get("enabled", True)):
        changed = True
    if not changed:
        return current
    new_meta.update({"name": new_name, "description": new_desc,
                     "triggers": [str(t).strip() for t in (triggers if triggers is not None else current.get("triggers") or []) if str(t).strip()][:TRIGGERS_MAX],
                     "enabled": current["enabled"] if enabled is None else bool(enabled),
                     "updated": _today(), "path": str(skill_path(settings, slug))})
    if name is not None or description is not None or body is not None or triggers is not None:
        new_meta["version"] = int(current.get("version") or 1) + 1
    text = render_skill_text(new_meta, new_body)
    if len(text.encode("utf-8")) > SKILL_MAX_BYTES:
        raise SkillError(f"스킬 파일이 너무 커요(최대 {SKILL_MAX_BYTES // 1024}KB). 본문을 줄여 주세요.")
    skill_path(settings, slug).write_text(text, encoding="utf-8")
    if conn is not None:
        _sync_row(conn, new_meta)
    if int(new_meta.get("version") or 1) != int(current.get("version") or 1):
        _save_version(conn, new_meta, new_body)
    return read_skill(settings, slug, conn)


def set_enabled(settings, conn: sqlite3.Connection | None, slug: str, enabled: bool) -> dict | None:
    current = read_skill(settings, slug, conn)
    if current is None:
        return None
    meta = dict(current)
    meta["enabled"] = bool(enabled)
    meta["updated"] = _today()
    skill_path(settings, slug).write_text(render_skill_text(meta, current["body"]), encoding="utf-8")
    if conn is not None:
        _sync_row(conn, meta)
    return read_skill(settings, slug, conn)


def delete_skill(settings, conn: sqlite3.Connection | None, slug: str) -> dict | None:
    """skills/.trash/ 로 이동(복구 가능)."""
    path = skill_path(settings, slug)
    if not path.exists():
        return None
    stamp = repo.now_iso().replace(":", "").replace("-", "")[:15]
    target = trash_dir(settings) / f"{stamp}_{slug}.md"
    shutil.move(str(path), str(target))
    if conn is not None:
        with repo.tx(conn):
            conn.execute("DELETE FROM skills WHERE slug = ?", (slug,))
    return {"slug": slug, "trashed_to": str(target)}


def mark_skill_used(settings, conn: sqlite3.Connection | None, slug: str, delta: int = 1) -> int:
    """스킬 본문을 실제로 읽어 썼을 때 use_count +1 (파일 frontmatter·DB 둘 다)."""
    try:
        current = read_skill(settings, slug, conn)
    except SkillError:
        return 0
    if current is None:
        return 0
    meta = dict(current)
    meta["use_count"] = int(meta.get("use_count") or 0) + int(delta)
    meta["last_used"] = _today()  # 큐레이터가 '오래 안 쓴 스킬'을 판정하는 기준(M3-3)
    try:
        path = skill_path(settings, slug)
        path.write_text(render_skill_text(meta, current["body"]), encoding="utf-8")
    except OSError:
        return meta["use_count"]
    if conn is not None:
        _sync_row(conn, meta)
    return meta["use_count"]


def _desc_for_index(description, limit: int) -> str:
    text = _one_line(description)
    return text if len(text) <= limit else text[: max(1, limit - 1)].rstrip() + "…"


_GOAL_TOKEN_RE = re.compile(r"[가-힣A-Za-z0-9]{2,}")


def _goal_tokens(text: str) -> set[str]:
    return {tok.casefold() for tok in _GOAL_TOKEN_RE.findall(str(text or ""))}


def _skill_relevance(meta: dict, goal_tokens: set[str]) -> int:
    """목표 키워드와 트리거(3점)·이름(2점)·설명(1점)의 겹침 점수 (v0.6.2 T1)."""
    if not goal_tokens:
        return 0
    score = 0
    for trigger in meta.get("triggers") or []:
        t = str(trigger or "").casefold().strip()
        if not t:
            continue
        if t in goal_tokens or any(t in tok or tok in t for tok in goal_tokens if len(tok) >= 2 and len(t) >= 2):
            score += 3
    name = str(meta.get("name") or "").casefold()
    slug = str(meta.get("slug") or "").casefold()
    desc = str(meta.get("description") or "").casefold()
    for tok in goal_tokens:
        if tok in name or tok in slug:
            score += 2
        if tok in desc:
            score += 1
    return score


def _index_triggers(meta: dict) -> str:
    triggers = [str(t).strip()[:INDEX_TRIGGER_CHARS] for t in (meta.get("triggers") or []) if str(t).strip()]
    triggers = triggers[:INDEX_TRIGGERS_MAX]
    return f" (트리거: {', '.join(triggers)})" if triggers else ""


def skills_index(conn: sqlite3.Connection, settings, limit: int = SKILLS_INDEX_LIMIT, goal: str = "") -> str:
    """프롬프트 카탈로그(스킬당 1줄, 최대 limit 개) — v0.6.4: 고정 순서(프롬프트 프리픽스 캐시 유지).

    - 한 줄 형식: `- 슬러그 — 이름: 한 줄 설명 (트리거: a, b, c)`.
    - 정렬은 사용자 스킬 먼저, 같은 그룹은 이름순으로 **항상 같다**. goal·사용 횟수에 따라 순서를 바꾸지 않는다
      (매 턴 순서가 달라지면 정적 프롬프트 프리픽스 캐시가 깨진다).
    - goal 과 관련된 상위 후보는 `related_skills` 로 따로 뽑아 동적 꼬리(프롬프트 뒤쪽)에 넣는다.
    - 앱 스킬 뒤에 외부 스킬 폴더(읽기 전용)를 남은 자리만큼. 외부 줄은 `[외부·읽기 전용]` 표시와 본문 경로를 붙인다.
    """
    _ = goal  # 옛 호출 호환 — 순서에는 쓰지 않는다
    desc_limit = index_desc_limit(conn)
    app = [m for m in scan_skills(settings, conn) if m.get("enabled", True)]
    # 사용자·자동 스킬을 먼저, 기본 스킬은 그 뒤에(고정: 이름·슬러그순 — use_count 로 흔들리지 않는다)
    app.sort(key=lambda m: (1 if m.get("source") == BUILTIN_SOURCE else 0,
                            str(m.get("name") or "").casefold(), str(m.get("slug") or "")))
    lines: list[str] = []
    for m in app[:limit]:
        lines.append(f"- {m['slug']} — {m['name']}: {_desc_for_index(m.get('description') or '', desc_limit)}{_index_triggers(m)}")
    if len(lines) < limit:
        ext = [m for m in external_skills(settings, conn, taken=[x["slug"] for x in app]) if m.get("enabled", True)]
        ext.sort(key=lambda m: str(m.get("name") or "").casefold())
        for m in ext[: limit - len(lines)]:
            lines.append(f"- {m['slug']} — {m['name']} [외부·읽기 전용]: {_desc_for_index(m.get('description') or '', desc_limit)}"
                         f"{_index_triggers(m)} · 본문: {m['path']}")
    text = "\n".join(lines) if lines else "(아직 저장된 스킬이 없습니다)"
    return f"[사용 가능한 스킬]\n{text}\n[도구] fs_read(path)로 스킬 본문을 읽을 수 있다: skills/<슬러그>.md (외부 스킬은 줄 끝의 본문 경로)"


def skill_search(conn: sqlite3.Connection | None, settings, query: str = "", limit: int = 8) -> dict:
    """v0.7.0 A2: 스킬 인덱스 온디맨드 검색 — 프롬프트에 미리 넣지 않고 필요할 때 관련 스킬 줄을 찾는다.

    - 기존 `_goal_tokens`·`_skill_relevance` 로 트리거(3점)·이름/슬러그(2점)·설명(1점) 겹침을 점수화한다.
    - 앱 스킬과 외부 스킬 폴더(읽기 전용)를 함께 찾고, skills/ 에 새로 추가된 스킬도 매 호출 스캔하므로 자동으로 잡힌다.
    - 반환: {"query", "count", "slugs", "lines", "text", "hint"}. 0건이면 skills/ 폴더에서 직접 찾을 수 있다고 안내한다.
    """
    q = _one_line(query)
    try:
        limit = max(1, min(int(limit or 8), 20))
    except (TypeError, ValueError):
        limit = 8
    tokens = _goal_tokens(q)
    desc_limit = index_desc_limit(conn) if conn is not None else INDEX_DESC_LIMIT_DEFAULT
    app = [m for m in scan_skills(settings, conn) if m.get("enabled", True)]
    ext = [m for m in external_skills(settings, conn, taken=[x["slug"] for x in app]) if m.get("enabled", True)]
    q_cf = q.casefold()
    scored: list[tuple[int, int, dict]] = []
    for items in (ext, app):
        for meta in items:
            score = _skill_relevance(meta, tokens) if tokens else 0
            if q_cf:
                if q_cf in str(meta.get("slug") or "").casefold() or q_cf in str(meta.get("name") or "").casefold():
                    score += 2
                if q_cf in str(meta.get("description") or "").casefold():
                    score += 1
            if score > 0:
                scored.append((score, 0, meta))
    scored.sort(key=lambda item: (-item[0], 1 if item[2].get("source") == BUILTIN_SOURCE else 0,
                                  str(item[2].get("name") or "").casefold(), str(item[2].get("slug") or "")))
    picked = [meta for _score, _order, meta in scored[:limit]]
    lines: list[str] = []
    for meta in picked:
        if meta.get("source") == "external":
            lines.append(f"- {meta['slug']} — {meta['name']} [외부·읽기 전용]: "
                         f"{_desc_for_index(meta.get('description') or '', desc_limit)}{_index_triggers(meta)}"
                         f" · 본문: {meta['path']}")
        else:
            lines.append(f"- {meta['slug']} — {meta['name']}: "
                         f"{_desc_for_index(meta.get('description') or '', desc_limit)}{_index_triggers(meta)}")
    slugs = [str(meta.get("slug") or "") for meta in picked]
    if lines:
        text = (f"[스킬 검색: {q}]\n" + "\n".join(lines) +
                '\n본문은 fs_read("skills/<슬러그>.md")로 읽어 절차를 따른다. (외부 스킬은 줄 끝의 본문 경로)')
        hint = ""
    else:
        text = (f"'{q}'와 관련된 스킬을 찾지 못했어요. 스킬 파일은 skills/ 폴더의 <슬러그>.md 로도 있으니 "
                '필요하면 fs_list("skills")·fs_search 로 직접 찾아볼 수 있어요.')
        hint = "검색 결과가 없습니다. 검색어를 바꾸거나 스킬 없이 진행하세요."
    return {"query": q, "count": len(lines), "slugs": slugs, "lines": lines, "text": text, "hint": hint}


def related_skills(conn: sqlite3.Connection, settings, goal: str = "", limit: int = 4) -> str:
    """v0.6.4: 이번 목표와 키워드가 겹치는 스킬 상위 후보 3~5줄(동적 꼬리용).

    고정 카탈로그 순서는 그대로 두고, 모델이 지금 요청에서 먼저 볼 스킬만 앞에 다시 알려 준다.
    관련도가 0이면 빈 문자열(블록 생략).
    """
    goal_tokens = _goal_tokens(goal)
    if not goal_tokens:
        return ""
    desc_limit = index_desc_limit(conn)
    app = [m for m in scan_skills(settings, conn) if m.get("enabled", True)]
    scored = [(_skill_relevance(m, goal_tokens), m) for m in app]
    scored = [(score, m) for score, m in scored if score > 0]
    if not scored:
        return ""
    scored.sort(key=lambda pair: (-pair[0], 1 if pair[1].get("source") == BUILTIN_SOURCE else 0,
                                   str(pair[1].get("name") or "").casefold(), str(pair[1].get("slug") or "")))
    picks = scored[: max(1, min(int(limit or 4), 5))]
    lines = [f"- {m['slug']} — {m['name']}: {_desc_for_index(m.get('description') or '', desc_limit)}"
             f"{_index_triggers(m)}" for _score, m in picks]
    return "## 이번 요청과 관련된 스킬 후보 (본문은 fs_read(\"skills/<슬러그>.md\")로 확인)\n" + "\n".join(lines)


def _norm_skill_text(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(text or "").casefold())


def _text_similarity(a: str, b: str) -> float:
    import difflib

    na, nb = _norm_skill_text(a), _norm_skill_text(b)
    if not na or not nb:
        return 0.0
    if na in nb or nb in na:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def find_similar_skill(settings, *, name: str, description: str, body: str = "",
                       triggers: list[str] | None = None) -> dict | None:
    """같은 이름·설명·트리거·본문의 기존 스킬 찾기(v0.6.2 T4) — 새로 만들지 말고 갱신할 대상."""
    import difflib

    slug = slugify(name)
    name_text = str(name or "").strip()
    desc_text = str(description or "").strip()
    new_triggers = {str(t).strip().casefold() for t in (triggers or []) if str(t).strip()}
    best: dict | None = None
    best_score = 0.0
    for meta in scan_skills(settings):
        if meta["slug"] == slug:
            return meta
        name_ratio = difflib.SequenceMatcher(None, str(meta.get("name") or ""), name_text).ratio()
        desc_ratio = difflib.SequenceMatcher(None, str(meta.get("description") or ""), desc_text).ratio()
        old_triggers = {str(t).strip().casefold() for t in (meta.get("triggers") or []) if str(t).strip()}
        trig_union = new_triggers | old_triggers
        trig_ratio = (len(new_triggers & old_triggers) / len(trig_union)) if trig_union else 0.0
        body_ratio = 0.0
        if body:
            try:
                existing_body = (read_skill(settings, meta["slug"]) or {}).get("body") or ""
            except (SkillError, TypeError):
                existing_body = ""
            if existing_body:
                body_ratio = _text_similarity(existing_body, body)
        score = max(name_ratio, desc_ratio, trig_ratio * 0.9, body_ratio)
        if (name_ratio >= 0.85 or desc_ratio >= 0.85 or body_ratio >= 0.8
                or (desc_ratio >= 0.6 and trig_ratio >= 0.6) or (trig_ratio >= 0.8 and body_ratio >= 0.5)):
            if score > best_score:
                best, best_score = meta, score
    return best


def is_duplicate(settings, *, name: str, description: str, body: str = "", tool_names: list[str] | None = None) -> bool:
    """같은 스킬이 이미 있는지 — 슬러그·이름·설명·트리거·본문 유사도, 또는 설명 유사 + 같은 도구 조합."""
    import difflib

    if find_similar_skill(settings, name=name, description=description, body=body) is not None:
        return True
    slug = slugify(name)
    for meta in scan_skills(settings):
        if meta["slug"] == slug:
            return True
        name_ratio = difflib.SequenceMatcher(None, str(meta.get("name") or ""), str(name or "")).ratio()
        desc_ratio = difflib.SequenceMatcher(None, str(meta.get("description") or ""), str(description or "")).ratio()
        if name_ratio >= 0.85:
            return True
        if desc_ratio >= 0.85:
            return True
        if desc_ratio >= 0.7 and tool_names:
            try:
                existing_body = read_skill(settings, meta["slug"])["body"]
            except (SkillError, TypeError):
                existing_body = ""
            if all(tool in existing_body for tool in set(tool_names)):
                return True
    return False


# ── M4-1 기본 스킬 번들(D1·D5) ───────────────────────────────
def bundled_dir() -> Path:
    return BUNDLED_DIR


def bundled_manifest() -> dict:
    path = bundled_dir() / "bundled_manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"bundle_version": 0, "skills": []}
    if not isinstance(data, dict):
        return {"bundle_version": 0, "skills": []}
    return data


def _sha256_text(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


# 동봉 파일 중 텍스트(UTF-8)로 읽으면 깨지는 바이너리 확장자 — M5-3 한글 템플릿(.hwpx) 포함
BINARY_SUPPORT_EXTS = {".hwpx", ".hwp", ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".bin"}


def _is_binary_rel(rel: str | Path) -> bool:
    return Path(str(rel)).suffix.lower() in BINARY_SUPPORT_EXTS


def _sha256_file(rel: str | Path, path: Path) -> str:
    """동봉 파일 해시 — 바이너리는 바이트 그대로, 텍스트는 UTF-8 문자열 기준(기존 해시 호환)."""
    if _is_binary_rel(rel):
        return _sha256_bytes(path.read_bytes())
    return _sha256_text(path.read_text(encoding="utf-8"))


def _bundled_state_path(settings) -> Path:
    return skills_dir(settings) / BUNDLED_STATE_FILE


def _load_bundled_state(settings) -> dict:
    try:
        data = json.loads(_bundled_state_path(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"installed": {}}
    if not isinstance(data, dict) or not isinstance(data.get("installed"), dict):
        return {"installed": {}}
    return data


def _save_bundled_state(settings, state: dict) -> None:
    try:
        _bundled_state_path(settings).write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def builtin_slugs() -> list[str]:
    return [str(m.get("slug")) for m in bundled_manifest().get("skills") or [] if isinstance(m, dict) and m.get("slug")]


def _manifest_files(slug: str, entry: dict | None) -> list[dict]:
    """매니페스트 v2 의 동봉 파일 목록. 항목이 없으면 번들 폴더를 훑어 대신 찾는다(구형/테스트 호환)."""
    entry = entry or {}
    raw = entry.get("files")
    out: list[dict] = []
    if isinstance(raw, list):
        for f in raw:
            if isinstance(f, dict) and str(f.get("path") or "").strip():
                out.append({"path": str(f["path"]).replace("\\", "/").strip(), "sha256": str(f.get("sha256") or ""), "bytes": int(f.get("bytes") or 0)})
        return out
    folder = bundled_dir() / str(slug)
    if folder.is_dir():
        for path in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            rel = path.relative_to(folder).as_posix()
            out.append({"path": rel, "sha256": _sha256_file(rel, path), "bytes": path.stat().st_size})
    return out


def _safe_rel_path(rel: str) -> Path | None:
    clean = str(rel or "").replace("\\", "/").strip()
    if not clean or clean.startswith("/") or ":" in clean:
        return None
    parts = [p for p in clean.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    return Path(*parts)


def _seed_one_file(src_text: str, dst: Path, seeded_hash: str | None) -> tuple[str, str | None]:
    """파일 1개 시드 3분기 → (결과, 새 설치 해시). 결과: copied|updated|kept|same"""
    bundle_hash = _sha256_text(src_text)
    if not dst.exists():
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(src_text, encoding="utf-8")
        except OSError:
            return "error", seeded_hash
        return "copied", bundle_hash
    try:
        current_hash = _sha256_text(dst.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return "error", seeded_hash
    if seeded_hash == current_hash:
        if current_hash != bundle_hash:
            try:
                dst.write_text(src_text, encoding="utf-8")
            except OSError:
                return "error", seeded_hash
            return "updated", bundle_hash
        return "same", bundle_hash
    if current_hash == bundle_hash:
        return "same", bundle_hash  # 상태 파일이 없던 이전 설치와 동일 → 무수정으로 간주
    return "kept", seeded_hash  # 사용자가 고친 파일은 보존


def _seed_one_binary(src_bytes: bytes, dst: Path, seeded_hash: str | None) -> tuple[str, str | None]:
    """바이너리 동봉 파일 1개 시드 — _seed_one_file 과 같은 3분기(복사·갱신·보존)."""
    bundle_hash = _sha256_bytes(src_bytes)
    if not dst.exists():
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src_bytes)
        except OSError:
            return "error", seeded_hash
        return "copied", bundle_hash
    try:
        current_hash = _sha256_bytes(dst.read_bytes())
    except OSError:
        return "error", seeded_hash
    if seeded_hash == current_hash:
        if current_hash != bundle_hash:
            try:
                dst.write_bytes(src_bytes)
            except OSError:
                return "error", seeded_hash
            return "updated", bundle_hash
        return "same", bundle_hash
    if current_hash == bundle_hash:
        return "same", bundle_hash
    return "kept", seeded_hash


def seed_bundled(settings, conn: sqlite3.Connection | None = None) -> dict:
    """기본 스킬을 skills/ 로 시드한다(M4-1 D1, M4-3 D6: 동봉 파일 포함).
    - 대상 파일이 없으면 복사
    - 설치 당시 해시(상태 파일)와 현재 파일이 같으면(사용자 무수정) 새 번들로 교체
    - 다르면(사용자 편집) 건드리지 않는다
    """
    manifest = bundled_manifest()
    state = _load_bundled_state(settings)
    installed = state.get("installed", {})
    counts = {"copied": 0, "updated": 0, "kept_edited": 0, "removed": 0, "files_copied": 0, "files_updated": 0, "files_kept_edited": 0}
    for item in manifest.get("skills") or []:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "").strip()
        if not slug:
            continue
        src = bundled_dir() / f"{slug}.md"
        if not src.exists():
            continue
        try:
            bundle_text = src.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        raw_state = installed.get(slug)
        if isinstance(raw_state, dict):
            seeded_main = raw_state.get("main")
            seeded_files = raw_state.get("files") if isinstance(raw_state.get("files"), dict) else {}
        else:
            seeded_main = raw_state  # M4-1 v1 상태: 슬러그 → 본문 해시 문자열
            seeded_files = {}
        dst = skills_dir(settings) / f"{slug}.md"
        outcome, new_hash = _seed_one_file(bundle_text, dst, seeded_main)
        if outcome == "copied":
            counts["copied"] += 1
        elif outcome == "updated":
            counts["updated"] += 1
        elif outcome == "kept":
            counts["kept_edited"] += 1
        new_files = dict(seeded_files)
        files_entry: dict[str, str] = {}
        for f in _manifest_files(slug, item):
            rel = _safe_rel_path(f["path"])
            if rel is None:
                continue
            fsrc = bundled_dir() / slug / rel
            if not fsrc.exists():
                continue
            key = rel.as_posix()
            fdst = skills_dir(settings) / slug / rel
            if _is_binary_rel(rel):
                try:
                    fbytes = fsrc.read_bytes()
                except OSError:
                    continue
                fout, fhash = _seed_one_binary(fbytes, fdst, new_files.get(key))
            else:
                try:
                    ftext = fsrc.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                fout, fhash = _seed_one_file(ftext, fdst, new_files.get(key))
            if fout == "copied":
                counts["files_copied"] += 1
            elif fout == "updated":
                counts["files_updated"] += 1
            elif fout == "kept":
                counts["files_kept_edited"] += 1
            if fhash:
                files_entry[key] = fhash
        # 사용자가 수정하지 않은 파일 중 이번에 교체되지 않았더라도 기존 해시 유지
        for key, h in new_files.items():
            if key not in files_entry and (skills_dir(settings) / slug / key).exists():
                try:
                    if _sha256_file(key, skills_dir(settings) / slug / key) == h:
                        files_entry[key] = h
                except (OSError, UnicodeDecodeError):
                    pass
        installed[slug] = {"main": new_hash or seeded_main or _sha256_text(bundle_text), "files": files_entry}
    # 번들에서 빠진 옛 기본 스킬 정리 — 무수정 사본이면 지우고, 사용자가 고친 사본은 남기되 관리 목록에서 뺀다.
    active_slugs = {str(item.get("slug") or "").strip() for item in manifest.get("skills") or [] if isinstance(item, dict)}
    for stale in [slug for slug in list(installed) if slug not in active_slugs]:
        raw_state = installed.get(stale)
        seeded = raw_state.get("main") if isinstance(raw_state, dict) else raw_state
        path = skills_dir(settings) / f"{stale}.md"
        if path.exists():
            try:
                current = _sha256_text(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                current = None
            if seeded == current:
                try:
                    path.unlink()
                    counts["removed"] += 1
                except OSError:
                    continue
        installed.pop(stale, None)
    _save_bundled_state(settings, {"bundle_version": manifest.get("bundle_version", 0), "installed": installed})
    return {**counts, "total": len(manifest.get("skills") or [])}


def reset_builtin(settings, conn: sqlite3.Connection | None, slug: str) -> dict | None:
    """기본 스킬을 번들 원본(본문+동봉 파일)으로 되돌린다(M4-1 D5, M4-3 D6). 기본 스킬이 아니면 SkillError."""
    slug = str(slug or "").strip()
    src = bundled_dir() / f"{slug}.md"
    entry = next((m for m in bundled_manifest().get("skills") or [] if isinstance(m, dict) and m.get("slug") == slug), None)
    if entry is None or not src.exists():
        raise SkillError("기본 스킬이 아니에요 — 되돌릴 기본값이 없어요.")
    try:
        bundle_text = src.read_text(encoding="utf-8")
        skill_path(settings, slug).write_text(bundle_text, encoding="utf-8")
    except OSError as exc:
        raise SkillError(f"기본 스킬을 되돌리지 못했어요: {exc}") from None
    files_state: dict[str, str] = {}
    for f in _manifest_files(slug, entry):
        rel = _safe_rel_path(f["path"])
        if rel is None:
            continue
        fsrc = bundled_dir() / slug / rel
        if not fsrc.exists():
            continue
        try:
            fdst = skills_dir(settings) / slug / rel
            if _is_binary_rel(rel):
                fbytes = fsrc.read_bytes()
                fdst.parent.mkdir(parents=True, exist_ok=True)
                fdst.write_bytes(fbytes)
                files_state[rel.as_posix()] = _sha256_bytes(fbytes)
            else:
                ftext = fsrc.read_text(encoding="utf-8")
                fdst.parent.mkdir(parents=True, exist_ok=True)
                fdst.write_text(ftext, encoding="utf-8")
                files_state[rel.as_posix()] = _sha256_text(ftext)
        except (OSError, UnicodeDecodeError) as exc:
            raise SkillError(f"기본 스킬의 동봉 파일을 되돌리지 못했어요: {exc}") from None
    state = _load_bundled_state(settings)
    installed = state.setdefault("installed", {})
    installed[slug] = {"main": _sha256_text(bundle_text), "files": files_state}
    _save_bundled_state(settings, state)
    item = read_skill(settings, slug, conn)
    if item is not None and conn is not None:
        _save_version(conn, item, item.get("body") or "")
    return item


def retire_legacy_auto_skills(settings, conn: sqlite3.Connection | None = None) -> list[str]:
    """v0.5.4: 구버전이 자동으로 만들어 둔 진단 스킬 중 지금은 해로운 것(과도한 shell_exec 유발)을 보관함으로 치운다.

    - browser_open 실패 원인 진단 스킬: 잔존 잠금 정리·임시 프로필 재시도·Chrome 폴백을 백엔드가 스스로 하므로
      AI 가 shell_exec 승인 카드를 띄워 프로세스·잠금 파일을 뒤질 필요가 없다.
    - 사용자가 직접 만든 스킬(source != auto)은 건드리지 않는다. 파일은 skills/.trash/ 로 옮겨 되돌릴 수 있게 둔다.
    """
    retired: list[str] = []
    for slug in LEGACY_AUTO_SKILLS:
        path = skill_path(settings, slug)
        if not path.is_file():
            continue
        parsed = _meta_from_file(path)
        if parsed is None:
            continue
        meta, _body = parsed
        if str(meta.get("source") or "") != "auto":
            continue
        try:
            res = delete_skill(settings, conn, slug)
        except Exception:  # noqa: BLE001 — 정리가 실패해도 앱 시작을 막지 않는다
            continue
        if res:
            retired.append(slug)
    return retired


def bootstrap(settings, conn: sqlite3.Connection | None = None) -> None:
    """앱 시작 시: 폴더 만들고 기본 스킬 번들을 시드한 뒤 skills/ 폴더를 훑어 DB 목록을 맞춘다."""
    skills_dir(settings)
    trash_dir(settings)
    if getattr(settings, "seed_builtin_skills", True):
        try:
            seed_bundled(settings, conn)
        except Exception:  # noqa: BLE001 — 번들 시드 실패가 앱 시작을 막지 않는다
            pass
    scan_skills(settings, conn)
    try:
        retire_legacy_auto_skills(settings, conn)
    except Exception:  # noqa: BLE001 — 퇴역 정리가 실패해도 앱 시작을 막지 않는다
        pass


__all__ = ["SkillError", "SKILLS_INDEX_LIMIT", "SKILL_MAX_BYTES", "MAX_VERSIONS", "EXTERNAL_DIRS_MAX",
           "INDEX_DESC_LIMIT_DEFAULT", "INDEX_TRIGGERS_MAX", "BUILTIN_SOURCE", "skills_dir", "trash_dir", "skill_path",
           "bundled_dir", "bundled_manifest", "builtin_slugs", "seed_bundled", "reset_builtin",
           "slugify", "unique_slug", "parse_skill_text", "render_skill_text", "scan_skills", "list_skills",
           "read_skill", "create_skill", "update_skill", "set_enabled", "delete_skill", "mark_skill_used",
           "skills_index", "skill_search", "related_skills", "is_duplicate", "find_similar_skill", "bootstrap", "list_versions", "rollback_skill",
           "LEGACY_AUTO_SKILLS", "retire_legacy_auto_skills",
           "external_dirs", "index_desc_limit", "external_skills", "read_external_skill"]
