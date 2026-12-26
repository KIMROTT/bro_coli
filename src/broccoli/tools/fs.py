"""파일·폴더 도구 7종 — fs_list / fs_read / fs_search / fs_write / fs_delete / fs_disk_usage / fs_large_files (§5.2).

모든 경로는 '허용 폴더'(설정 allowed_folders, 비어 있으면 사용자 홈) 안이어야 한다(벗어나면 policy 오류).
"""

from __future__ import annotations

import difflib
import io
import os
import re
import shutil
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from ..core import checkpoints, ocr
from ..db import repo
from .base import ToolContext, ToolError, ToolSpec, register

MAX_LIST = 200
MAX_READ = 20000
MAX_SEARCH_HITS = 50
MAX_SEARCH_FILE_BYTES = 512_000
# v0.6.4: 넓은 폴더(예: 사용자 홈 전체) 검색이 수십 초~분 단위로 멈추지 않게 상한을 둔다.
FS_SEARCH_BUDGET_S = 6.0          # 한 번의 fs_search 가 쓰는 최대 시간(초)
FS_SEARCH_MAX_FILES = 4000        # 읽어 보는 파일 수 상한
FS_SEARCH_MAX_BYTES = 32_000_000  # 읽어 보는 파일 용량 합계 상한(약 32MB)
FS_SEARCH_CAPPED_NOTE = (
    "검색 범위가 넓어 일부만 확인했어요(파일 수·시간 상한). path 나 glob 으로 범위를 좁혀 다시 검색하거나, "
    "찾은 범위만 정직하게 보고하세요.")
SKIP_EXTS = {
    ".exe", ".dll", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".zip", ".7z", ".rar",
    ".mp3", ".mp4", ".wav", ".pdf", ".db", ".pyc", ".woff", ".woff2", ".ttf",
}
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", "$recycle.bin"}


def allowed_roots(ctx: ToolContext) -> list[Path]:
    roots: list[Path] = []
    for raw in ctx.allowed_folders or []:
        try:
            roots.append(Path(os.path.expandvars(str(raw))).expanduser().resolve())
        except OSError:
            continue
    return roots or [Path.home().resolve()]


# ── v0.5.7 보안: 민감 경로 보호 + 정션/심볼릭 링크 안전 순회 ──────────────────
# 허용 폴더 기본값이 사용자 홈이어도 비밀번호·인증서·키가 모이는 곳은 파일 도구로 다룰 수 없게 막는다.
SENSITIVE_DIR_NAMES = frozenset({
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store", ".1password",
})
SENSITIVE_FILE_NAMES = frozenset({
    ".env", ".netrc", "_netrc", ".npmrc", ".pypirc", ".pgpass", ".git-credentials", ".htpasswd", "credentials",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "id_ecdsa_sk", "id_ed25519_sk", "vault.dat",
})
SENSITIVE_FILE_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".jks", ".keystore", ".kdbx", ".ppk", ".p8")
SENSITIVE_MSG = ("비밀번호·인증서·키 같은 민감한 파일/폴더({what})는 파일 도구로 읽거나 바꿀 수 없어요. "
                 "필요하면 탐색기에서 직접 열어 주세요.")
APP_DATA_FOLDER_LABEL = "브로콜리 데이터 폴더"


@lru_cache(maxsize=8)
def _app_data_roots_cached(data_dir: str, base_dir: str, local: str) -> tuple[str, ...]:
    raw_roots = [data_dir, base_dir]
    if local:
        raw_roots.append(os.path.join(local, "Broccoli"))
    else:
        raw_roots.append(str(Path.home() / ".broccoli"))
    roots: list[str] = []
    for raw in raw_roots:
        if not raw:
            continue
        try:
            norm = str(Path(raw).expanduser()).replace("\\", "/").rstrip("/").casefold()
        except (OSError, ValueError):
            continue
        if norm:
            roots.append(norm)
    return tuple(dict.fromkeys(roots))


def app_data_roots() -> tuple[str, ...]:
    """v0.8.6: 브로콜리 자체 데이터 폴더(%LOCALAPPDATA%\\Broccoli·BROCCOLI_DATA_DIR) — 파일 도구 열람 차단."""
    return _app_data_roots_cached(os.environ.get("BROCCOLI_DATA_DIR", "").strip(),
                                  os.environ.get("BROCCOLI_BASE_DIR", "").strip(),
                                  os.environ.get("LOCALAPPDATA", "").strip() if os.name == "nt" else "")


def app_data_path_reason(path) -> str | None:
    try:
        norm = str(Path(path)).replace("\\", "/").rstrip("/").casefold()
    except (OSError, ValueError):
        return None
    if not norm:
        return None
    for root in app_data_roots():
        if norm == root or norm.startswith(root + "/"):
            # v0.8.6: 스킬(skills/)은 에이전트가 읽도록 허용된 자료라 데이터 폴더 보호에서 뺀다.
            if norm == root + "/skills" or norm.startswith(root + "/skills/"):
                continue
            return APP_DATA_FOLDER_LABEL
    return None


def ctx_data_dir_path(path: Path, ctx) -> bool:
    """허용 폴더가 바뀐 경우(data_dir 포인터·BROCCOLI_DATA_DIR·테스트 tmp)에도 자체 데이터 폴더를 막는다."""
    data_dir = getattr(getattr(ctx, "settings", None), "data_dir", None)
    if not data_dir:
        return False
    try:
        root = Path(str(data_dir)).resolve()
        real = Path(path).resolve()
    except (OSError, ValueError):
        return False
    # v0.8.6: 스킬 폴더(data_dir/skills)는 fs_read·fs_list 로 읽을 수 있어야 한다(도구 문서·템플릿).
    skills_root = root / "skills"
    if real == skills_root or skills_root in real.parents:
        return False
    return real == root or root in real.parents


def sensitive_path_reason(path: Path) -> str | None:
    """민감한 폴더(.ssh·.aws …) 안이거나 민감한 파일(.env·*.pem·id_rsa …)이면 그 이름을 돌려준다."""
    app_why = app_data_path_reason(path)
    if app_why:
        return app_why
    try:
        parts = [str(p) for p in Path(path).parts]
    except (OSError, ValueError):
        return None
    for part in parts:
        low = part.casefold()
        if low in SENSITIVE_DIR_NAMES:
            return part
    name = str(Path(path).name).casefold()
    if name in SENSITIVE_FILE_NAMES or name.startswith(".env.") or name.endswith(SENSITIVE_FILE_SUFFIXES):
        return str(Path(path).name)
    return None


def _entry_is_link(entry) -> bool:
    """심볼릭 링크이거나 NTFS 정션(재파싱 지점)이면 True. Python 의 is_symlink() 는 정션에 False 를 주므로 is_junction 도 본다."""
    try:
        if entry.is_symlink():
            return True
        is_junction = getattr(entry, "is_junction", None)
        if is_junction is not None and is_junction():
            return True
        if os.name == "nt":
            try:
                return bool(os.path.isjunction(entry.path))
            except (OSError, AttributeError):
                return False
        return False
    except OSError:
        return True


def _path_inside_roots(path: Path, roots: list[Path]) -> bool:
    try:
        real = path.resolve()
    except OSError:
        return False
    return any(real == root or root in real.parents for root in roots)


def read_roots(ctx: ToolContext) -> list[Path]:
    """읽기 허용 루트 = 허용 폴더 + 스킬 폴더 + 외부 스킬 폴더(읽기 전용)."""
    roots = allowed_roots(ctx)
    if ctx.skills_dir:
        try:
            roots.append(Path(ctx.skills_dir).resolve())
        except OSError:
            pass
    for extra in getattr(ctx, "extra_read_roots", ()) or ():
        try:
            roots.append(Path(str(extra)).expanduser().resolve())
        except OSError:
            continue
    return roots


def iter_files_safe(base: Path, roots: list[Path], *, skip_sensitive: bool = True):
    """허용 루트 안의 일반 파일만 순회한다 — 정션·심볼릭 링크·민감 경로는 내려가지 않는다(v0.5.7).

    Path.rglob 은 정션을 디렉터리로 따라 내려가 허용 폴더 밖 파일까지 읽었다(보안 점검 H-2).
    """
    stack: list[Path] = [base]
    while stack:
        folder = stack.pop()
        try:
            it = os.scandir(folder)
        except OSError:
            continue
        with it:
            for entry in it:
                try:
                    if _entry_is_link(entry):
                        continue
                    child = Path(entry.path)
                    if skip_sensitive and sensitive_path_reason(child):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name.casefold() in _SKIP_DIRS:
                            continue
                        stack.append(child)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if not _path_inside_roots(child, roots):
                        continue
                    yield child
                except OSError:
                    continue


def _glob_match(rel: str, pattern: str) -> bool:
    """rglob(glob) 과 같은 체감의 글롭 매칭 — '/' 가 없으면 파일 이름만, 있으면 상대 경로 전체와 비교."""
    import fnmatch
    pat = str(pattern or "*").strip().replace("\\", "/")
    if pat in ("", "*", "**", "**/*"):
        return True
    if "/" not in pat:
        return fnmatch.fnmatch(rel.rsplit("/", 1)[-1].casefold(), pat.casefold())
    return fnmatch.fnmatch(rel.casefold(), pat.casefold())


def resolve_path(ctx: ToolContext, raw: str, *, must_exist: bool = False, write: bool = False) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ToolError("경로가 비어 있습니다.")
    path = Path(os.path.expandvars(raw.strip())).expanduser()
    rel = raw.strip().replace("\\", "/")
    skills_root = Path(ctx.skills_dir).resolve() if ctx.skills_dir else None
    if not path.is_absolute():
        if skills_root is not None and (rel == "skills" or rel.startswith("skills/")):
            path = skills_root.parent / rel  # 데이터 폴더 기준 "skills/슬러그.md"
        else:
            path = allowed_roots(ctx)[0] / path
    try:
        path = path.resolve()
    except OSError as exc:
        raise ToolError(f"경로를 확인할 수 없어요: {exc}") from None
    roots = allowed_roots(ctx) + ([skills_root] if skills_root is not None else [])
    if not write:
        # M3-4 D6: 외부 스킬 폴더는 읽기만 허용 — fs_write/fs_delete 는 이 목록을 쓰지 않는다
        for extra in getattr(ctx, "extra_read_roots", ()) or ():
            try:
                roots.append(Path(str(extra)).expanduser().resolve())
            except OSError:
                continue
    if not any(path == root or root in path.parents for root in roots):
        raise ToolError("허용된 폴더 밖의 경로는 다룰 수 없어요. 설정의 '허용 폴더'를 확인해 주세요.", "policy")
    reason = sensitive_path_reason(path)
    if reason:
        raise ToolError(SENSITIVE_MSG.format(what=reason), "policy")
    if ctx_data_dir_path(path, ctx):
        raise ToolError(SENSITIVE_MSG.format(what=APP_DATA_FOLDER_LABEL), "policy")
    if must_exist and not path.exists():
        raise ToolError(f"경로를 찾을 수 없어요: {path}")
    return path


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _fs_list(args: dict, ctx: ToolContext) -> dict:
    folder = resolve_path(ctx, args.get("path") or str(allowed_roots(ctx)[0]), must_exist=True)
    if not folder.is_dir():
        raise ToolError(f"폴더가 아니에요: {folder}")
    try:
        entries = sorted(folder.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
    except OSError as exc:
        raise ToolError(f"폴더를 읽지 못했어요: {exc}") from None
    items = []
    for entry in entries[:MAX_LIST]:
        try:
            size = entry.stat().st_size if entry.is_file() else None
        except OSError:
            size = None
        items.append({"name": entry.name, "type": "dir" if entry.is_dir() else "file", "size": size})
    return {"path": str(folder), "count": len(items), "items": items, "truncated": len(entries) > MAX_LIST}


IMAGE_READ_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic")


def _ocr_ready_image(raw: bytes, suffix: str) -> tuple[bytes, str]:
    """작은 사진 영수증도 글자가 읽히도록 키운 뒤(회전·회색·대비 보정) OCR 에 넘길 바이트."""
    return ocr.prepare_image(raw, suffix)


def _fs_read(args: dict, ctx: ToolContext) -> dict:
    path = resolve_path(ctx, args.get("path", ""), must_exist=True)
    if not path.is_file():
        raise ToolError(f"파일이 아니에요: {path}")
    size = path.stat().st_size
    if size > 5_000_000:
        raise ToolError("파일이 너무 커요(5MB 초과). 다른 방법으로 나눠 읽어 주세요.")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ToolError(f"파일을 읽지 못했어요: {exc}") from None
    limit = int(args.get("max_chars") or MAX_READ)
    limit = max(500, min(limit, MAX_READ))
    # v0.7.3: 사용자가 영수증 이미지 경로를 직접 지정하면 바이너리 대신 OCR 글자를 돌려주고
    # (비전 모델에는 같은 이미지를 함께 보내) 그 결과만 데이터로 쓰게 한다.
    if path.suffix.lower() in IMAGE_READ_SUFFIXES:
        text = ""
        try:
            if ocr.config_from(getattr(ctx, "conn", None)).get("enabled", True):
                text = ocr.image_to_text(raw, suffix=path.suffix.lower()) or ""
        except Exception:  # noqa: BLE001 — OCR 실패가 파일 읽기 자체를 막지 않는다
            text = ""
        quality = ocr.text_quality(text) if text else "empty"
        regions = sum(1 for label in ocr.SPLIT_LABELS if f"[{label}]" in text)
        low_res = ocr.is_low_resolution(raw)
        note = ("이미지 파일입니다. 아래 글자 추출(OCR) 결과와 함께 보이는 이미지가 사용자가 지정한 "
                "영수증의 실제 내용입니다. 이 내용만으로 날짜·거래처·금액을 판단하고 폴더의 다른 "
                ".json·임시 문서를 읽어 데이터를 대체하지 마세요. 읽지 못한 값은 지어내지 말고 "
                "ask_user로 확인하세요.")
        if regions:
            note += (f" 사진에서 좌우로 나란히 놓인 영수증 {regions}장을 나눠 각각 읽었어요. "
                     "각 구역의 거래처·날짜·금액을 다른 영수증에 복사하지 말고, 읽지 못한 구역은 [판독 불가]로 두세요.")
        if quality == "low":
            note += (" OCR 글자가 깨져 있을 수 있어요(신뢰도 낮음). 불확실한 거래처·주소·사업자번호·날짜·금액은 "
                     "추측하거나 지어내지 말고 [판독 불가]로 두고 ask_user로 확인하세요.")
        if low_res:
            note += " " + ocr.LOW_RES_MESSAGE
        return {"path": str(path), "size": size, "kind": "image", "image_path": str(path),
                "ocr": bool(text), "ocr_quality": quality, "ocr_regions": regions,
                "ocr_low_resolution": low_res,
                "text": text[:limit], "truncated": len(text) > limit, "note": note}
    try:
        text = _decode(raw)
    except OSError as exc:
        raise ToolError(f"파일을 읽지 못했어요: {exc}") from None
    return {"path": str(path), "size": size, "text": text[:limit], "truncated": len(text) > limit}


def _fs_search(args: dict, ctx: ToolContext) -> dict:
    pattern = str(args.get("pattern") or "").strip()
    if not pattern:
        raise ToolError("찾을 문자열(pattern)이 비어 있습니다.")
    base = resolve_path(ctx, args.get("path") or str(allowed_roots(ctx)[0]), must_exist=True)
    glob = str(args.get("glob") or "*")
    if pattern.startswith("re:"):
        try:
            regex = re.compile(pattern[3:], re.IGNORECASE)
        except re.error as exc:
            raise ToolError(f"정규식이 올바르지 않아요: {exc}") from None
        matcher = lambda text: regex.search(text) is not None  # noqa: E731
    else:
        low = pattern.lower()
        matcher = lambda text: low in text.lower()  # noqa: E731

    hits: list[dict] = []
    truncated = False
    capped = False
    scanned = 0
    read_bytes = 0
    deadline = time.monotonic() + FS_SEARCH_BUDGET_S
    roots = read_roots(ctx)
    root_display = str(base)
    single_file = base.is_file()
    if single_file:
        candidates = [base]
        base = base.parent
    else:
        candidates = iter_files_safe(base, roots)
    for path in candidates:
        if len(hits) >= MAX_SEARCH_HITS:
            truncated = True
            break
        if scanned >= FS_SEARCH_MAX_FILES or read_bytes >= FS_SEARCH_MAX_BYTES or time.monotonic() > deadline:
            capped = True
            truncated = True
            break
        try:
            if not path.is_file():
                continue
            if not _path_inside_roots(path, roots):
                continue
            if not single_file:
                try:
                    rel_posix = path.relative_to(base).as_posix()
                except ValueError:
                    rel_posix = path.name
                if not _glob_match(rel_posix, glob):
                    continue
            size = path.stat().st_size
            if path.suffix.lower() in SKIP_EXTS or size > MAX_SEARCH_FILE_BYTES:
                continue
            if any(part.lower() in _SKIP_DIRS for part in path.parts):
                continue
        except OSError:
            continue
        scanned += 1
        read_bytes += size
        rel = str(path)
        name_hit = matcher(path.name)
        try:
            lines = _decode(path.read_bytes()).splitlines()
        except OSError:
            lines = []
        line_hits = [(i + 1, line.strip()[:200]) for i, line in enumerate(lines) if matcher(line)][:3]
        if name_hit or line_hits:
            hits.append({"path": rel, "name_match": name_hit, "lines": [{"line": n, "text": t} for n, t in line_hits]})
    out = {"pattern": pattern, "root": root_display, "hits": hits, "count": len(hits), "truncated": truncated or capped}
    if capped:
        out["capped"] = True
        out["note"] = FS_SEARCH_CAPPED_NOTE
    return out


def _fs_write(args: dict, ctx: ToolContext) -> dict:
    path = resolve_path(ctx, args.get("path", ""), write=True)
    content = args.get("content")
    if not isinstance(content, str):
        raise ToolError("content(문자열)가 필요합니다.")
    mode = args.get("mode") or "create"
    existed = path.exists()
    if existed and mode == "create" and not args.get("overwrite"):
        raise ToolError("같은 이름의 파일이 이미 있어요. 덮어쓰려면 mode='overwrite' 로 다시 요청하세요.")
    if path.exists() and path.is_dir():
        raise ToolError("같은 이름의 폴더가 있어요. 파일로 덮어쓸 수 없습니다.")
    checkpoints.record(ctx.settings, ctx.conn, run_id=ctx.run_id, tool="fs_write", path=path,
                       tool_call_id=ctx.tool_call_id or None)  # 되돌리기용 백업(run 안에서만)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ToolError(f"파일을 쓰지 못했어요: {exc}") from None
    return {"path": str(path), "bytes": len(content.encode("utf-8")), "created": not existed,
            "lines": content.count("\n") + (1 if content and not content.endswith("\n") else 0)}


def _fs_delete(args: dict, ctx: ToolContext) -> dict:
    path = resolve_path(ctx, args.get("path", ""), must_exist=True, write=True)
    if any(path == root for root in allowed_roots(ctx)):
        raise ToolError("허용 폴더 자체는 지울 수 없어요.")
    permanent = bool(args.get("permanent"))
    checkpoints.record(ctx.settings, ctx.conn, run_id=ctx.run_id, tool="fs_delete", path=path,
                       tool_call_id=ctx.tool_call_id or None)  # 되돌리기용 백업(폴더는 기록 안 함)
    if permanent:
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            raise ToolError(f"지우지 못했어요: {exc}") from None
        return {"path": str(path), "permanent": True, "deleted": True}
    trash_root = Path(ctx.settings.data_dir) / "trash" if ctx.settings is not None else path.parent
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = trash_root / f"{stamp}_{path.name}"
    try:
        trash_root.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
    except OSError as exc:
        raise ToolError(f"휴지통으로 옮기지 못했어요: {exc}") from None
    return {"path": str(path), "permanent": False, "trashed_to": str(target)}


MAX_BATCH_DELETE = 200


def _fs_batch_delete(args: dict, ctx: ToolContext) -> dict:
    """여러 파일/폴더를 한 번의 승인으로 삭제한다(항목별 결과 반환, 부분 실패 허용)."""
    raw_paths = args.get("paths")
    if not isinstance(raw_paths, list) or not raw_paths:
        raise ToolError("paths 는 삭제할 파일 경로 목록이어야 해요.")
    paths = [str(v or "").strip() for v in raw_paths if str(v or "").strip()]
    if not paths:
        raise ToolError("삭제할 파일 경로가 없어요.")
    if len(paths) > MAX_BATCH_DELETE:
        raise ToolError(f"한 번에 삭제하는 파일은 최대 {MAX_BATCH_DELETE}개까지예요.")
    permanent = bool(args.get("permanent"))
    roots = allowed_roots(ctx)
    trash_root = Path(ctx.settings.data_dir) / "trash" if ctx.settings is not None else None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    results: list[dict] = []
    deleted: list[str] = []
    failed = 0
    for index, raw in enumerate(paths):
        item = {"path": raw, "ok": False}
        try:
            path = resolve_path(ctx, raw, must_exist=True, write=True)
            if any(path == root for root in roots):
                raise ToolError("허용 폴더 자체는 지울 수 없어요.")
            checkpoints.record(ctx.settings, ctx.conn, run_id=ctx.run_id, tool="fs_delete", path=path,
                               tool_call_id=ctx.tool_call_id or None)
            if permanent:
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
                item.update({"ok": True, "permanent": True, "deleted": True})
            else:
                target_root = trash_root if trash_root is not None else path.parent
                target = target_root / f"{stamp}_{index:03d}_{path.name}"
                target_root.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(target))
                item.update({"ok": True, "permanent": False, "trashed_to": str(target)})
            item["path"] = str(path)
            deleted.append(str(path))
        except ToolError as exc:
            item["error"] = exc.message
            failed += 1
        except OSError as exc:
            item["error"] = f"지우지 못했어요: {exc}"
            failed += 1
        results.append(item)
    return {"permanent": permanent, "requested": len(paths), "deleted": len(deleted),
            "failed": failed, "paths": deleted, "results": results}


MAX_LARGE_SCAN_FILES = 50_000
DEFAULT_LARGE_MIN_MB = 10
MAX_LARGE_LIMIT = 50


def _fmt_bytes(num: float) -> str:
    """사람이 읽기 쉬운 용량 문자열(LLM·요약용)."""
    value = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{value:.1f} TB"


def _disk_anchor(ctx: ToolContext, raw: str) -> Path:
    r"""용량 조회 기준 경로 — 허용 폴더 안 경로 또는 드라이브 루트(예: C:\). 없는 경로는 있는 상위로."""
    txt = str(raw or "").strip()
    if not txt:
        anchor = allowed_roots(ctx)[0]
    elif re.fullmatch(r"[A-Za-z]:[\\/]?", txt):
        anchor = Path(txt[0].upper() + ":\\")
    else:
        anchor = resolve_path(ctx, txt, must_exist=True)
    while not anchor.exists() and anchor != anchor.parent:
        anchor = anchor.parent
    return anchor


def _fs_disk_usage(args: dict, ctx: ToolContext) -> dict:
    """디스크 전체·사용·남은 용량 — shell_exec 없이 shutil.disk_usage 로 읽는다(읽기 전용)."""
    anchor = _disk_anchor(ctx, args.get("path") or "")
    try:
        usage = shutil.disk_usage(str(anchor))
    except OSError as exc:
        raise ToolError(f"디스크 용량을 읽지 못했어요: {exc}") from None
    total, used, free = int(usage.total), int(usage.used), int(usage.free)
    free_pct = round(free / total * 100.0, 1) if total else 0.0
    return {
        "path": str(anchor),
        "drive": str(Path(anchor.anchor)) if anchor.anchor else str(anchor),
        "total_bytes": total, "used_bytes": used, "free_bytes": free,
        "total_gb": round(total / (1024 ** 3), 1), "used_gb": round(used / (1024 ** 3), 1),
        "free_gb": round(free / (1024 ** 3), 1), "free_percent": free_pct,
        "total_human": _fmt_bytes(total), "used_human": _fmt_bytes(used), "free_human": _fmt_bytes(free),
    }


def _fs_large_files(args: dict, ctx: ToolContext) -> dict:
    """허용 폴더 아래에서 기준 용량 이상 파일을 재귀 검색해 큰 순서로 돌려준다(읽기 전용)."""
    base = resolve_path(ctx, args.get("path") or str(allowed_roots(ctx)[0]), must_exist=True)
    if not base.is_dir():
        raise ToolError(f"폴더가 아니에요: {base}")
    try:
        min_mb = float(args.get("min_size_mb", DEFAULT_LARGE_MIN_MB))
    except (TypeError, ValueError):
        min_mb = float(DEFAULT_LARGE_MIN_MB)
    min_mb = max(0.0, min(min_mb, 1024 * 1024))
    try:
        limit = int(args.get("limit") or 15)
    except (TypeError, ValueError):
        limit = 15
    limit = max(1, min(limit, MAX_LARGE_LIMIT))
    min_bytes = int(min_mb * 1024 * 1024)

    stack = [base]
    scanned = 0
    errors = 0
    capped = False
    matched: list[dict] = []
    roots = read_roots(ctx)
    while stack:
        folder = stack.pop()
        try:
            it = os.scandir(folder)
        except OSError:
            errors += 1
            continue
        with it:
            for entry in it:
                if scanned >= MAX_LARGE_SCAN_FILES:
                    capped = True
                    break
                try:
                    if _entry_is_link(entry):
                        continue  # v0.5.7: 정션·심볼릭 링크를 따라 허용 폴더 밖으로 나가지 않는다
                    child = Path(entry.path)
                    if sensitive_path_reason(child):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name.lower() in _SKIP_DIRS:
                            continue
                        if not _path_inside_roots(child, roots):
                            continue
                        stack.append(child)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if not _path_inside_roots(child, roots):
                        continue
                    scanned += 1
                    st = entry.stat(follow_symlinks=False)
                    if st.st_size < min_bytes:
                        continue
                    matched.append({
                        "path": entry.path,
                        "name": entry.name,
                        "size": int(st.st_size),
                        "size_mb": round(st.st_size / (1024 ** 2), 2),
                        "size_human": _fmt_bytes(st.st_size),
                        "modified_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                    })
                except OSError:
                    errors += 1
                    continue
        if capped:
            break
    matched.sort(key=lambda x: (-x["size"], x["path"].lower()))
    top = matched[:limit]
    return {
        "root": str(base), "min_size_mb": min_mb, "min_size_bytes": min_bytes, "limit": limit,
        "scanned_files": scanned, "matched_count": len(matched), "count": len(top),
        "truncated": len(matched) > limit or capped, "scan_capped": capped, "errors": errors,
        "files": top,
    }

def _preview_fs_write(args: dict, ctx: ToolContext) -> str:
    """승인 카드용 미리보기 — 새 파일이면 앞부분, 덮어쓰기면 지금 내용과의 차이(diff)."""
    path = resolve_path(ctx, args.get("path", ""), write=True)
    content = args.get("content")
    if not isinstance(content, str):
        return "쓸 내용(content)이 없어요."
    new_lines = content.splitlines()
    existed = path.exists() and path.is_file()
    header = (f"{'덮어쓰기' if existed else '새 파일'}: {path} "
              f"({len(new_lines):,}줄, {len(content.encode('utf-8')):,}바이트)")
    if not existed:
        body = "\n".join("+ " + line for line in new_lines[:30])
        if len(new_lines) > 30:
            body += f"\n… (+{len(new_lines) - 30}줄 더)"
        return header + ("\n" + body if body else "")
    try:
        old_text = _decode(path.read_bytes()[:200_000])
    except OSError as exc:
        return header + f"\n(지금 내용을 읽지 못했어요: {exc})"
    old_lines = old_text.splitlines()
    if old_lines == new_lines:
        return header + "\n내용이 지금 파일과 똑같아요(변경 없음)."
    diff = list(difflib.unified_diff(old_lines, new_lines, fromfile="지금", tofile="쓴 뒤", lineterm="", n=2))
    if len(diff) > 60:
        diff = diff[:60] + [f"… (차이 {len(diff) - 60}줄 더)"]
    return header + "\n" + "\n".join(diff)


BINARY_PREVIEW_EXTS = frozenset({
    ".hwpx", ".hwp", ".docx", ".xlsx", ".pptx", ".pdf", ".odt", ".ods", ".hwpml",
    ".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz", ".jar", ".apk", ".msi", ".cab",
    ".exe", ".dll", ".sys", ".com", ".bat", ".cmd", ".ps1",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".heic", ".svgz",
    ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm",
    ".db", ".sqlite", ".sqlite3", ".bin", ".dat", ".pak", ".iso", ".img", ".dmg",
})


def _is_binary_for_preview(path: Path) -> bool:
    if path.suffix.lower() in BINARY_PREVIEW_EXTS:
        return True
    try:
        sample = path.read_bytes()[:4096]
    except OSError:
        return True
    if b"\x00" in sample:
        return True
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def _delete_meta_line(path: Path, how: str) -> str:
    try:
        st = path.stat()
        size = int(st.st_size)
        mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError as exc:
        return f"파일을 {how}: {path} (정보를 읽지 못했어요: {exc})"
    return f"파일을 {how}: {path} ({size:,}바이트, 수정 {mtime})"


def _preview_fs_delete(args: dict, ctx: ToolContext) -> str:
    """승인 카드용 미리보기 — 텍스트만 앞부분, 바이너리/압축은 파일명·용량·수정일만."""
    path = resolve_path(ctx, args.get("path", ""), must_exist=True, write=True)
    permanent = bool(args.get("permanent"))
    how = "완전히 지웁니다" if permanent else "휴지통으로 옮깁니다"
    if path.is_dir():
        try:
            # v0.6.2 S6: 정션·심볼릭 링크 밖 파일은 세지 않는다(iter_files_safe)
            roots = allowed_roots(ctx)
            files = list(iter_files_safe(path, roots))
            count = len(files)
            total = sum(int(p.stat().st_size) for p in files if p.exists())
        except OSError:
            count, total = 0, 0
        return f"폴더를 {how}: {path} (안에 파일 {count:,}개, {total:,}바이트)"
    if _is_binary_for_preview(path) or path.stat().st_size > 256 * 1024:
        return _delete_meta_line(path, how)
    try:
        size = path.stat().st_size
        text = _decode(path.read_bytes()[:4000])
    except OSError as exc:
        return f"파일을 {how}: {path} (정보를 읽지 못했어요: {exc})"
    head = "\n".join(text.splitlines()[:5])
    return f"파일을 {how}: {path} ({size:,}바이트)" + (f"\n--- 앞부분 ---\n{head}" if head else "")


def _preview_fs_batch_delete(args: dict, ctx: ToolContext) -> str:
    raw = args.get("paths") if isinstance(args.get("paths"), list) else []
    permanent = bool(args.get("permanent"))
    how = "완전히 지웁니다" if permanent else "휴지통으로 옮깁니다"
    lines = [f"파일 {len(raw)}개를 {how}: 승인 1회로 일괄 삭제합니다."]
    for item in raw[:100]:
        try:
            path = resolve_path(ctx, str(item or ""), must_exist=True, write=True)
            if path.is_dir():
                try:
                    # v0.6.2 S6: 정션·심볼릭 링크 밖 파일은 세지 않는다(iter_files_safe)
                    n = sum(1 for _ in iter_files_safe(path, allowed_roots(ctx)))
                except OSError:
                    n = 0
                lines.append(f"- {path} (폴더, 파일 {n:,}개)")
            else:
                lines.append("- " + _delete_meta_line(path, how).replace(f"파일을 {how}: ", ""))
        except Exception as exc:  # noqa: BLE001
            lines.append(f"- {item} (확인 실패: {exc})")
    if len(raw) > 100:
        lines.append(f"… 외 {len(raw) - 100}개")
    return "\n".join(lines)[:4000]



# ── M5-1 폴더 정리 비서: fs_mkdir · fs_move · fs_batch_move · fs_plan_organize ──────────────
# 모두 shell_exec 없이 허용 폴더 안에서만 동작한다. 이름 충돌 시 절대 덮어쓰지 않는다.
MAX_BATCH_MOVES = 300
PLAN_MAX_FILES = 5000
PREVIEW_SAMPLES = 5
ON_CONFLICT_VALUES = ("rename", "skip", "fail")

DEFAULT_CATEGORIES = {
    "문서": (".pdf", ".doc", ".docx", ".hwp", ".hwpx", ".xls", ".xlsx", ".ppt", ".pptx",
             ".txt", ".rtf", ".odt", ".csv", ".md"),
    "이미지": (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".svg", ".tif", ".tiff"),
    "영상": (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".m4v", ".flv"),
    "음악": (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma"),
    "압축": (".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz"),
    "설치파일": (".exe", ".msi", ".msix"),
    "코드": (".py", ".js", ".ts", ".json", ".html", ".css", ".c", ".cpp", ".h", ".java", ".cs",
             ".go", ".rs", ".sh", ".ps1", ".sql", ".yaml", ".yml", ".xml"),
}
_SYSTEM_FILE_NAMES = {"desktop.ini", "thumbs.db"}
_TEMP_SUFFIXES = (".tmp", ".part", ".crdownload", ".download")


def _cf(path) -> str:
    return str(path).replace("\\", "/").rstrip("/").casefold()


def _is_under(child: Path, parent: Path) -> bool:
    c, pa = _cf(child), _cf(parent)
    return c == pa or c.startswith(pa + "/")


def _conflict_target(final: Path, taken: set[str]) -> Path:
    """같은 이름이 있으면 '이름 (1).ext' 첫 빈 번호를 돌려준다(절대 덮어쓰지 않음)."""
    if not final.exists() and _cf(final) not in taken:
        return final
    folder_like = final.suffix == "" or (final.exists() and final.is_dir())
    stem, suffix = (final.name, "") if folder_like else (final.stem, final.suffix)
    n = 1
    while True:
        cand = final.with_name(f"{stem} ({n}){suffix}")
        if not cand.exists() and _cf(cand) not in taken:
            return cand
        n += 1


def _resolve_src_dst(ctx: ToolContext, raw_src: str, raw_dst: str) -> tuple[Path, Path]:
    """출발지·목적지 경로 검증 → (src, final_dst). final_dst 는 'to 가 이미 있는 폴더면 그 안 + 원래 이름'."""
    if not isinstance(raw_src, str) or not raw_src.strip() or not isinstance(raw_dst, str) or not raw_dst.strip():
        raise ToolError("출발지(from)와 도착지(to) 경로가 모두 필요해요.")
    src = resolve_path(ctx, raw_src, must_exist=True, write=True)
    dst = resolve_path(ctx, raw_dst, write=True)
    for root in allowed_roots(ctx):
        if src == root:
            raise ToolError("허용 폴더 자체는 옮길 수 없어요.")
    final = (dst / src.name) if (dst.exists() and dst.is_dir()) else dst
    if _cf(final) == _cf(src):
        raise ToolError("출발지와 도착지가 같아요. 옮길 필요가 없습니다.")
    if src.is_dir() and _is_under(final, src):
        raise ToolError("폴더를 자기 자신의 하위 폴더로 옮길 수 없어요.")
    return src, final


def _plan_moves(ctx: ToolContext, moves, on_conflict: str) -> list[dict]:
    """이동 목록 전체를 미리 검증하고 최종 목적지(충돌 처리 포함)를 계산한다. 하나라도 틀리면 ToolError(아무것도 옮기지 않음)."""
    if on_conflict not in ON_CONFLICT_VALUES:
        raise ToolError("on_conflict 는 rename, skip, fail 중 하나여야 해요.")
    if not isinstance(moves, list) or not moves:
        raise ToolError("옮길 목록(moves)이 비어 있어요. moves 에 [{from, to}, ...] 형식으로 넣어 주세요.")
    if len(moves) > MAX_BATCH_MOVES:
        raise ToolError(f"한 번에 최대 {MAX_BATCH_MOVES}개까지 옮길 수 있어요(요청 {len(moves)}개). 폴더별로 나눠 요청하세요.")
    errors: list[str] = []
    plan: list[dict] = []
    taken: set[str] = set()
    for i, item in enumerate(moves, 1):
        if not isinstance(item, dict):
            errors.append(f"{i}번째 항목이 {{from, to}} 객체가 아니에요.")
            continue
        try:
            src, final = _resolve_src_dst(ctx, item.get("from"), item.get("to"))
        except ToolError as exc:
            errors.append(f"{i}번째 — {exc.message}")
            continue
        occupied = final.exists() or _cf(final) in taken
        if occupied:
            if on_conflict == "fail":
                errors.append(f"{i}번째 — 같은 이름의 항목이 이미 있어요(덮어쓰지 않아요): {final}")
                continue
            if on_conflict == "skip":
                plan.append({"index": i, "src": src, "dst": final, "action": "skip", "renamed_from": None})
                continue
            dest = _conflict_target(final, taken)
            taken.add(_cf(dest))
            plan.append({"index": i, "src": src, "dst": dest, "action": "move", "renamed_from": (final, dest)})
            continue
        taken.add(_cf(final))
        plan.append({"index": i, "src": src, "dst": final, "action": "move", "renamed_from": None})
    if errors:
        tail = f" … 외 {len(errors) - 5}개" if len(errors) > 5 else ""
        raise ToolError("정리 계획에 잘못된 항목이 있어 아무것도 옮기지 않았어요: " + "; ".join(errors[:5]) + tail)
    return plan


def _fs_mkdir(args: dict, ctx: ToolContext) -> dict:
    path = resolve_path(ctx, args.get("path", ""), write=True)
    if path.exists():
        if path.is_dir():
            return {"path": str(path), "created": False, "existed": True}
        raise ToolError(f"같은 이름의 파일이 이미 있어요: {path}")
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ToolError(f"폴더를 만들지 못했어요: {exc}") from None
    return {"path": str(path), "created": True, "existed": False}


def _preview_fs_mkdir(args: dict, ctx: ToolContext) -> str:
    path = resolve_path(ctx, args.get("path", ""), write=True)
    if path.exists() and path.is_dir():
        return f"이미 있는 폴더: {path}"
    if path.exists():
        return f"같은 이름의 파일이 이미 있어요: {path}"
    return f"새 폴더: {path}"


def _record_batch(ctx: ToolContext) -> dict | None:
    if ctx.conn is None or not str(ctx.run_id or "").strip():
        return None
    return repo.create_move_batch(ctx.conn, ctx.run_id, ctx.tool_call_id or None)


def _fs_move(args: dict, ctx: ToolContext) -> dict:
    on_conflict = args.get("on_conflict") or "rename"
    if on_conflict not in ON_CONFLICT_VALUES:
        raise ToolError("on_conflict 는 rename, skip, fail 중 하나여야 해요.")
    src, final = _resolve_src_dst(ctx, args.get("from", ""), args.get("to", ""))
    conflict = final.exists()
    renamed = False
    if conflict:
        if on_conflict == "fail":
            raise ToolError(f"같은 이름의 항목이 이미 있어요. 덮어쓰지 않았어요: {final}")
        if on_conflict == "skip":
            return {"from": str(src), "to": str(final), "moved": False, "skipped": True, "renamed": False,
                    "conflict": True, "reason": "같은 이름의 항목이 이미 있어요(건너뜀)."}
        dest = _conflict_target(final, set())
        renamed = True
    else:
        dest = final
    batch = _record_batch(ctx)
    op = repo.add_move_op(ctx.conn, batch["id"], 0, str(src), str(dest), state="pending") if batch else None
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
    except OSError as exc:
        if op:
            repo.update_move_op(ctx.conn, op["id"], state="failed", error=str(exc))
        raise ToolError(f"옮기지 못했어요: {exc}") from None
    if op:
        repo.update_move_op(ctx.conn, op["id"], state="moved", error=None)
    return {"from": str(src), "to": str(dest), "moved": True, "skipped": False, "renamed": renamed,
            "conflict": conflict, "batch_id": batch["id"] if batch else None}


def _preview_fs_move(args: dict, ctx: ToolContext) -> str:
    on_conflict = args.get("on_conflict") or "rename"
    try:
        src, final = _resolve_src_dst(ctx, args.get("from", ""), args.get("to", ""))
    except ToolError as exc:
        return f"옮기지 못해요: {exc.message}"
    head = f"파일 옮기기: {src} → {final}"
    if final.exists():
        if on_conflict == "rename":
            alt = _conflict_target(final, set())
            return head + f"\n같은 이름이 있어 '{alt.name}'로 저장합니다(덮어쓰지 않음)."
        if on_conflict == "skip":
            return head + "\n같은 이름이 있어 건너뜁니다(옮기지 않음)."
        return head + "\n같은 이름이 있어 실행하면 거부됩니다(덮어쓰지 않음)."
    return head + "\n삭제하는 파일은 없어요."


def _fs_batch_move(args: dict, ctx: ToolContext) -> dict:
    on_conflict = args.get("on_conflict") or "rename"
    plan = _plan_moves(ctx, args.get("moves"), on_conflict)
    batch = _record_batch(ctx)
    moved: list[dict] = []
    skipped: list[dict] = []
    failed: list[dict] = []
    renamed = 0
    bytes_moved = 0
    folders: dict[str, int] = {}
    folder_bytes: dict[str, int] = {}
    samples: dict[str, list[str]] = {}
    for seq, item in enumerate(plan):
        src: Path = item["src"]
        dst: Path = item["dst"]
        if item["action"] == "skip":
            if batch:
                repo.add_move_op(ctx.conn, batch["id"], seq, str(src), str(dst), state="skipped",
                                 error="같은 이름의 항목이 이미 있어요.")
            skipped.append({"from": str(src), "reason": "같은 이름의 항목이 이미 있어요(건너뜀)."})
            continue
        op = repo.add_move_op(ctx.conn, batch["id"], seq, str(src), str(dst), state="pending") if batch else None
        planned_dst = dst
        was_renamed = bool(item.get("renamed_from"))
        try:
            size = src.stat().st_size if src.is_file() else 0
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():  # 승인 뒤 실행 직전 재확인 — 그 사이 같은 이름이 생겼으면 다시 번호
                dst = _conflict_target(dst, set())
                was_renamed = True
                if op:
                    repo.update_move_op(ctx.conn, op["id"], dst=str(dst))
            shutil.move(str(src), str(dst))
        except OSError as exc:
            if op:
                repo.update_move_op(ctx.conn, op["id"], state="failed", error=str(exc))
            failed.append({"from": str(src), "error": str(exc)})
            continue
        if op:
            repo.update_move_op(ctx.conn, op["id"], state="moved", error=None)
        if was_renamed:
            renamed += 1
        bytes_moved += size
        folder = str(dst.parent)
        folders[folder] = folders.get(folder, 0) + 1
        folder_bytes[folder] = folder_bytes.get(folder, 0) + size
        bag = samples.setdefault(folder, [])
        if len(bag) < PREVIEW_SAMPLES:
            bag.append(dst.name)
        moved.append({"from": str(src), "to": str(dst), "renamed": was_renamed})
    return {"batch_id": batch["id"] if batch else None, "total": len(plan), "moved": len(moved),
            "renamed": renamed, "skipped": skipped, "failed": failed, "folders": folders,
            "folder_bytes": folder_bytes, "samples": samples, "bytes_moved": bytes_moved}


def _preview_fs_batch_move(args: dict, ctx: ToolContext) -> str:
    on_conflict = args.get("on_conflict") or "rename"
    try:
        plan = _plan_moves(ctx, args.get("moves"), on_conflict)
    except ToolError as exc:
        return f"정리 계획을 확인하지 못했어요: {exc.message}"
    folders: dict[str, int] = {}
    folder_bytes: dict[str, int] = {}
    samples: dict[str, list[str]] = {}
    conflicts: list[str] = []
    skipped_here = 0
    for item in plan:
        if item["action"] == "skip":
            skipped_here += 1
            continue
        dst: Path = item["dst"]
        folder = str(dst.parent)
        folders[folder] = folders.get(folder, 0) + 1
        try:
            size = item["src"].stat().st_size if item["src"].is_file() else 0
        except OSError:
            size = 0
        folder_bytes[folder] = folder_bytes.get(folder, 0) + size
        bag = samples.setdefault(folder, [])
        if len(bag) < PREVIEW_SAMPLES:
            bag.append(dst.name)
        if item.get("renamed_from"):
            old, new = item["renamed_from"]
            conflicts.append(f"{old.name} → {new.name}")
    total_moves = sum(folders.values())
    lines = [f"파일 {total_moves}개 정리(이동) — {len(folders)}개 폴더로"]
    for folder in sorted(folders, key=lambda f: f.casefold()):
        count = folders[folder]
        lines.append(f"- {Path(folder).name or folder}/ → {folder} · {count}개 ({_fmt_bytes(folder_bytes.get(folder, 0))})")
        names = samples.get(folder) or []
        more = count - len(names)
        lines.append("    " + ", ".join(names) + (f", … 외 {more}개" if more > 0 else ""))
    if conflicts:
        extra = f" … 외 {len(conflicts) - 3}건" if len(conflicts) > 3 else ""
        lines.append(f"이름 충돌 {len(conflicts)}건 → 번호를 붙여 저장합니다: " + "; ".join(conflicts[:3]) + extra)
    if skipped_here:
        lines.append(f"같은 이름이 있어 건너뜀 {skipped_here}개(덮어쓰지 않음)")
    lines.append("삭제하는 파일은 없어요.")
    return "\n".join(lines)[:3900]


def _clean_category(name) -> str:
    text = str(name or "").strip()
    if not text or len(text) > 40:
        raise ToolError("분류 폴더 이름이 비었거나 너무 길어요(최대 40자).")
    if any(ch in text for ch in '/\\:*?"<>|') or text in (".", ".."):
        raise ToolError(f"분류 폴더 이름에 쓸 수 없는 문자가 있어요: {name}")
    return text


def _category_table(override) -> tuple[dict[str, str], set[str]]:
    ext_map: dict[str, str] = {}
    for folder, exts in DEFAULT_CATEGORIES.items():
        for ext in exts:
            ext_map[ext] = folder
    names = set(DEFAULT_CATEGORIES) | {"기타"}
    if override not in (None, {}):
        if not isinstance(override, dict):
            raise ToolError("categories 는 {\"확장자\": \"폴더명\"} 객체여야 해요.")
        for ext, folder in override.items():
            raw = str(ext or "").strip().lstrip(".")
            if not raw:
                continue
            key = "." + raw.lower()
            clean = _clean_category(folder)
            ext_map[key] = clean
            names.add(clean)
    return ext_map, {n.casefold() for n in names}


def _fs_plan_organize(args: dict, ctx: ToolContext) -> dict:
    base = resolve_path(ctx, args.get("folder") or str(allowed_roots(ctx)[0]), must_exist=True)
    if not base.is_dir():
        raise ToolError(f"폴더가 아니에요: {base}")
    group_by = str(args.get("group_by") or "type")
    if group_by not in ("type", "date", "type_date"):
        raise ToolError("group_by 는 type, date, type_date 중 하나여야 해요.")
    include_sub = bool(args.get("include_subfolders"))
    include_other = bool(args.get("include_other"))
    ext_map, category_names = _category_table(args.get("categories"))

    skipped = {"hidden": 0, "system": 0, "temp": 0, "empty": 0, "folder": 0, "symlink": 0, "other": 0,
               "in_place": 0, "unreadable": 0}
    scanned = 0
    truncated = False
    queue: list[Path] = [base]
    groups: dict[str, dict] = {}
    moves: list[dict] = []
    total_candidates = 0
    total_bytes = 0
    conflict_count = 0
    conflict_samples: list[str] = []
    planned_dst: set[str] = set()
    while queue:
        folder = queue.pop(0)
        try:
            with os.scandir(folder) as it:
                entries = sorted(it, key=lambda e: e.name.casefold())
        except OSError:
            skipped["unreadable"] += 1
            continue
        for entry in entries:
            try:
                if _entry_is_link(entry):
                    skipped["symlink"] += 1
                    continue
                if sensitive_path_reason(Path(entry.path)):
                    skipped["other"] += 1
                    continue
                if entry.is_dir(follow_symlinks=False):
                    low_dir = entry.name.casefold()
                    if include_sub and low_dir not in _SKIP_DIRS and low_dir not in category_names:
                        queue.append(Path(entry.path))
                    else:
                        skipped["folder"] += 1
                    continue
                if not entry.is_file(follow_symlinks=False):
                    skipped["other"] += 1
                    continue
                if scanned >= PLAN_MAX_FILES:
                    truncated = True
                    break
                name = entry.name
                low = name.casefold()
                st = entry.stat(follow_symlinks=False)
                hidden_attr = bool(getattr(st, "st_file_attributes", 0) & 0x2) if os.name == "nt" else False
                if name.startswith(".") or hidden_attr:
                    skipped["hidden"] += 1
                    continue
                scanned += 1
                if low in _SYSTEM_FILE_NAMES:
                    skipped["system"] += 1
                    continue
                if low.startswith("~$") or low.endswith(_TEMP_SUFFIXES):
                    skipped["temp"] += 1
                    continue
                if st.st_size == 0:
                    skipped["empty"] += 1
                    continue
                ext = ("." + low.rsplit(".", 1)[1]) if "." in low else ""
                category = ext_map.get(ext)
                if category is None:
                    if not include_other:
                        skipped["other"] += 1
                        continue
                    category = "기타"
                try:
                    ym = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m")
                except (OSError, OverflowError, ValueError):
                    ym = "날짜모름"
                if group_by == "type":
                    sub, key = category, category
                elif group_by == "date":
                    sub, key = ym, ym
                else:
                    sub = f"{category}/{ym}"
                    key = sub
                target_dir = base / Path(*sub.split("/"))
                dst = target_dir / name
                if _cf(dst) == _cf(entry.path):
                    skipped["in_place"] += 1
                    continue
                src = Path(entry.path)
                total_candidates += 1
                total_bytes += int(st.st_size)
                grp = groups.setdefault(key, {"count": 0, "bytes": 0, "target": str(target_dir), "samples": []})
                grp["count"] += 1
                grp["bytes"] += int(st.st_size)
                if len(grp["samples"]) < PREVIEW_SAMPLES:
                    grp["samples"].append(name)
                if dst.exists() or _cf(dst) in planned_dst:
                    conflict_count += 1
                    if len(conflict_samples) < 5:
                        conflict_samples.append(name)
                planned_dst.add(_cf(dst))
                if len(moves) < MAX_BATCH_MOVES:
                    moves.append({"from": str(src), "to": str(dst), "category": category})
            except OSError:
                skipped["unreadable"] += 1
                continue
        if truncated:
            break
    return {
        "folder": str(base), "group_by": group_by,
        "scan": {"scanned": scanned, "truncated": truncated, "max_files": PLAN_MAX_FILES},
        "total_candidates": total_candidates, "candidates_bytes": total_bytes,
        "groups": groups, "moves": moves, "moves_truncated": total_candidates > len(moves),
        "conflicts": {"count": conflict_count, "samples": conflict_samples, "naming": "이름 (1).ext"},
        "skipped": {"count": sum(skipped.values()), "reasons": skipped},
        "note": "이 도구는 아무것도 옮기지 않아요. 이동은 fs_batch_move로 실행하세요. 삭제하는 파일은 없습니다.",
    }


_SKILL_SUMMARY_NAMES = {
    "expense-report": "영수증 정리", "hwpx-docs": "한글 문서", "folder-organizer": "폴더 정리",
    "meeting-action-items": "회의록 정리", "youtube-content": "유튜브 요약",
}


def _summary_fs_read(a: dict) -> str:
    """v0.7.3: 도구 칩에 skills/expense-report.md 같은 내부 스킬 경로·영문 슬러그를 노출하지 않는다."""
    raw = str(a.get("path") or "").strip()
    norm = raw.replace("\\", "/")
    match = re.search(r"(?:^|/)skills/([a-z0-9_-]+)\.md$", norm, re.IGNORECASE)
    if match:
        slug = match.group(1).lower()
        return f"{_SKILL_SUMMARY_NAMES.get(slug, '스킬 안내')} 안내 읽기"
    return f"{raw} 읽기"


def _register_fs() -> None:
    register(ToolSpec(
        name="fs_list",
        description="폴더 안의 파일·하위 폴더 목록을 본다(읽기 전용, 승인 불필요). path 를 생략하면 허용 폴더의 첫 곳.",
        input_schema={"type": "object", "properties": {"path": {"type": "string", "maxLength": 500}},
                      "required": []},
        side_effect="read", handler=_fs_list,
        summarize=lambda a: f"{a.get('path') or '(기본 폴더)'} 목록 보기",
    ))
    register(ToolSpec(
        name="fs_read",
        description="텍스트 파일 하나를 읽는다(읽기 전용, 승인 불필요). 20000자까지만 돌려준다.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "max_chars": {"type": "integer", "minimum": 500, "maximum": 20000},
        }, "required": ["path"]},
        side_effect="read", handler=_fs_read,
        summarize=_summary_fs_read,
    ))
    register(ToolSpec(
        name="fs_search",
        description="허용 폴더 안에서 파일 이름과 내용을 검색한다(읽기 전용, 승인 불필요). "
                    "pattern 이 're:' 로 시작하면 정규식, 아니면 대소문자 무시 부분 문자열. glob 예: '*.md'.",
        input_schema={"type": "object", "properties": {
            "pattern": {"type": "string", "minLength": 1, "maxLength": 200},
            "path": {"type": "string", "maxLength": 500},
            "glob": {"type": "string", "maxLength": 60},
        }, "required": ["pattern"]},
        side_effect="read", handler=_fs_search,
        summarize=lambda a: f"'{a.get('pattern', '')}' 검색",
    ))
    register(ToolSpec(
        name="fs_disk_usage",
        description="드라이브의 전체·사용·남은 디스크 용량을 읽는다(읽기 전용, 승인 불필요). "
                    "path 를 생략하면 허용 폴더의 첫 드라이브, 'C:\\' 같은 드라이브 루트도 조회할 수 있다. "
                    "디스크 용량을 shell_exec/PowerShell 로 묻지 말고 이 도구를 쓴다.",
        input_schema={"type": "object", "properties": {"path": {"type": "string", "maxLength": 500}},
                      "required": []},
        side_effect="read", handler=_fs_disk_usage,
        summarize=lambda a: f"{a.get('path') or '(기본 드라이브)'} 디스크 용량 보기",
    ))
    register(ToolSpec(
        name="fs_large_files",
        description="허용 폴더 아래에서 min_size_mb 이상인 큰 파일을 크기 내림차순으로 찾는다(읽기 전용, 승인 불필요). "
                    "기본 min_size_mb=10, limit=15(최대 50). 큰 파일을 shell_exec/Get-ChildItem 으로 찾지 말고 이 도구를 쓴다.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "maxLength": 500},
            "min_size_mb": {"type": "number", "minimum": 0, "maximum": 1048576},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        }, "required": []},
        side_effect="read", handler=_fs_large_files,
        summarize=lambda a: f"{a.get('path') or '(기본 폴더)'}에서 {a.get('min_size_mb', DEFAULT_LARGE_MIN_MB)}MB 이상 큰 파일 찾기",
    ))
    register(ToolSpec(
        name="fs_write",
        description="텍스트 파일을 만든다(기존 파일이 있으면 mode='overwrite' 필요). 부모 폴더가 없으면 만든다. "
                    "승인 카드가 뜬다(자율 모드에서는 바로 실행).",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "content": {"type": "string", "maxLength": 500000},
            "mode": {"type": "string", "enum": ["create", "overwrite"]},
            "overwrite": {"type": "boolean"},
        }, "required": ["path", "content"]},
        side_effect="write", handler=_fs_write, idempotent=False, preview=_preview_fs_write,
        summarize=lambda a: f"{a.get('path', '')} 에 글을 씁니다 ({len(str(a.get('content') or '')):,}자)",
    ))
    register(ToolSpec(
        name="fs_delete",
        description="파일이나 폴더를 지운다. 기본은 휴지통(데이터 폴더의 trash)으로 옮기고, permanent=true 면 완전히 지운다. "
                    "삭제는 자율 모드에서도 항상 승인이 필요하다.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
            "permanent": {"type": "boolean"},
        }, "required": ["path"]},
        side_effect="destructive", handler=_fs_delete, idempotent=False, preview=_preview_fs_delete,
        summarize=lambda a: f"{a.get('path', '')} 삭제" + (" (완전 삭제)" if a.get("permanent") else " (휴지통으로)"),
    ))
    register(ToolSpec(
        name="fs_batch_delete",
        description="여러 파일/폴더를 한 번의 승인 카드로 일괄 삭제한다. 파일마다 카드를 따로 띄우지 말고 "
                    "2개 이상 삭제할 때 이 도구를 쓴다. paths=[경로,...] (최대 200개), permanent=false 면 "
                    "데이터 폴더 휴지통으로 옮기고 true 면 완전 삭제. 항목별 성공/실패를 결과로 돌려준다.",
        input_schema={"type": "object", "properties": {
            "paths": {"type": "array"},
            "permanent": {"type": "boolean"},
        }, "required": ["paths"]},
        side_effect="destructive", handler=_fs_batch_delete, idempotent=False, preview=_preview_fs_batch_delete,
        summarize=lambda a: (f"파일 {len(a.get('paths') or [])}개 일괄 삭제"
                             + (" (완전 삭제)" if a.get("permanent") else " (휴지통으로)")
                             if isinstance(a.get("paths"), list) else "파일 일괄 삭제"),
    ))


    register(ToolSpec(
        name="fs_mkdir",
        description="허용 폴더 안에 폴더를 만든다(이미 같은 이름의 폴더가 있으면 그대로 성공). 같은 이름의 파일이 있으면 오류. "
                    "승인 카드가 뜬다(자율 모드에서는 바로 실행). 폴더 생성에 shell_exec를 쓰지 않는다.",
        input_schema={"type": "object", "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 500},
        }, "required": ["path"]},
        side_effect="write", handler=_fs_mkdir, idempotent=False, preview=_preview_fs_mkdir,
        summarize=lambda a: f"{a.get('path', '')} 폴더 만들기",
    ))
    register(ToolSpec(
        name="fs_move",
        description="파일 1개 전용(여러 개는 fs_batch_move). 허용 폴더 안에서 파일이나 폴더 1개를 옮긴다(shell_exec 없이). "
                    "to 가 이미 있는 폴더면 그 안으로 원래 이름으로 옮긴다. "
                    "같은 이름이 있으면 절대 덮어쓰지 않고 on_conflict(rename 기본: '이름 (1).ext' 번호 붙이기 / skip: 건너뜀 / "
                    "fail: 거부)로 처리한다. 승인 카드가 뜬다.",
        input_schema={"type": "object", "properties": {
            "from": {"type": "string", "minLength": 1, "maxLength": 500},
            "to": {"type": "string", "minLength": 1, "maxLength": 500},
            "on_conflict": {"type": "string", "enum": ["rename", "skip", "fail"]},
        }, "required": ["from", "to"]},
        side_effect="write", handler=_fs_move, idempotent=False, preview=_preview_fs_move,
        summarize=lambda a: f"{a.get('from', '')} → {a.get('to', '')} 옮기기",
    ))
    register(ToolSpec(
        name="fs_batch_move",
        description="여러 파일을 한 번에 정리(이동)한다 — 호출 1번에 승인 카드 1장. moves=[{from, to}, ...] (최대 300개), "
                    "목적지 폴더는 자동으로 만든다. 같은 이름은 절대 덮어쓰지 않고 on_conflict(rename 기본: 번호 붙이기 / "
                    "skip: 건너뜀 / fail: 충돌 시 전체 거부)로 처리한다. 삭제는 하지 않는다. "
                    "폴더 정리·파일 분류는 shell_exec 없이 fs_plan_organize → 이 도구로 한다.",
        input_schema={"type": "object", "properties": {
            "moves": {"type": "array"},
            "on_conflict": {"type": "string", "enum": ["rename", "skip", "fail"]},
        }, "required": ["moves"]},
        side_effect="write", handler=_fs_batch_move, idempotent=False, preview=_preview_fs_batch_move,
        summarize=lambda a: (f"파일 {len(a.get('moves') or [])}개 정리(이동)"
                             if isinstance(a.get("moves"), list) else "파일 정리(이동)"),
    ))
    register(ToolSpec(
        name="fs_plan_organize",
        description="폴더 정리 계획을 세운다(읽기 전용, 승인 불필요, 아무것도 옮기지 않음). "
                    "group_by='type'(기본, 확장자별 문서·이미지·영상·음악·압축·설치파일·코드) / 'date'(YYYY-MM) / "
                    "'type_date'(분류/YYYY-MM). categories={'pdf': '계약서'} 로 확장자→폴더명을 바꿀 수 있다. "
                    "결과 moves 를 그대로 fs_batch_move 에 넘긴다. 숨김·임시·0바이트·분류 폴더는 건너뛴다. "
                    "폴더 정리는 shell_exec 없이 이 도구로 계획한다.",
        input_schema={"type": "object", "properties": {
            "folder": {"type": "string", "minLength": 1, "maxLength": 500},
            "group_by": {"type": "string", "enum": ["type", "date", "type_date"]},
            "include_subfolders": {"type": "boolean"},
            "include_other": {"type": "boolean"},
            "categories": {"type": "object"},
        }, "required": ["folder"]},
        side_effect="read", handler=_fs_plan_organize,
        summarize=lambda a: f"{a.get('folder', '')} 정리 계획 세우기",
    ))

_register_fs()
