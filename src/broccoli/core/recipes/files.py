"""파일/최근 문서 레시피(v0.9.0 Phase 3b) — 화면 조작 대신 파일 시스템에서 바로 찾는다."""

from __future__ import annotations

import os
from pathlib import Path

from .base import RecipeContext, RecipeResult, action

EXT_GROUPS = {
    "doc": {".hwpx", ".hwp", ".docx", ".doc", ".pdf", ".txt", ".md", ".xlsx", ".xls", ".pptx", ".ppt", ".csv", ".odt"},
    "image": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"},
    "video": {".mp4", ".mkv", ".mov", ".webm", ".avi"},
    "any": {".hwpx", ".hwp", ".docx", ".doc", ".pdf", ".txt", ".md", ".xlsx", ".pptx", ".csv",
            ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp4", ".mkv", ".mov", ".webm"},
}
KIND_LABEL = {"doc": "문서", "image": "사진", "video": "영상", "any": "파일"}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData"}
MAX_DEPTH = 2


def _roots() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    out: list[Path] = []
    for name in ("Documents", "Downloads", "Desktop", "Pictures", "Videos"):
        p = home / name
        if p.is_dir():
            out.append(p)
    for extra in ("OneDrive/Documents", "OneDrive/Desktop"):
        p = home / extra
        if p.is_dir():
            out.append(p)
    return out


def _scan(kind: str, limit: int = 5) -> list[dict]:
    exts = EXT_GROUPS.get(kind) or EXT_GROUPS["any"]
    found: list[tuple[float, Path]] = []
    for root in _roots():
        base_depth = len(root.parts)
        try:
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
                if len(Path(dirpath).parts) - base_depth >= MAX_DEPTH:
                    dirnames[:] = []
                for fn in filenames:
                    if fn.startswith("~$") or fn.startswith("."):
                        continue
                    if Path(fn).suffix.lower() not in exts:
                        continue
                    fp = Path(dirpath) / fn
                    try:
                        st = fp.stat()
                    except OSError:
                        continue
                    found.append((st.st_mtime, fp))
        except OSError:
            continue
        if len(found) > 400:
            break
    found.sort(key=lambda x: x[0], reverse=True)
    return [{"path": str(p), "name": p.name, "dir": p.parent.name, "mtime": t} for t, p in found[:max(1, limit)]]


def _open_path(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(path.name)
    if os.name == "nt":
        os.startfile(str(path))  # noqa: S606 — 사용자가 고른 로컬 파일 열기(기본 연결 프로그램)
    else:
        raise OSError("Windows 에서만 파일을 열 수 있어요.")


@action("files", "list_recent", safety="read", label="최근 파일 목록")
def list_recent(ctx: RecipeContext, args: dict) -> RecipeResult:
    kind = str(args.get("kind") or "any")
    kind = kind if kind in EXT_GROUPS else "any"
    items = _scan(kind, 3)
    if not items:
        return RecipeResult(False, f"최근 {KIND_LABEL[kind]}을(를) 찾지 못했어요.")
    names = ", ".join(it["name"] for it in items)
    return RecipeResult(True, f"최근 {KIND_LABEL[kind]}: {names}", evidence={"items": items})


@action("files", "open_recent", safety="ui_write", label="최근 파일 열기")
def open_recent(ctx: RecipeContext, args: dict) -> RecipeResult:
    kind = str(args.get("kind") or "any")
    kind = kind if kind in EXT_GROUPS else "any"
    items = _scan(kind, 1)
    if not items:
        return RecipeResult(False, f"최근 {KIND_LABEL[kind]}을(를) 찾지 못했어요.")
    top = items[0]
    try:
        _open_path(Path(top["path"]))
    except Exception as exc:  # noqa: BLE001
        return RecipeResult(False, f"'{top['name']}' 파일을 열지 못했어요: {exc}")
    return RecipeResult(True, f"최근 {KIND_LABEL[kind]} '{top['name']}'을(를) 열었어요.",
                        evidence={"name": top["name"], "dir": top["dir"], "opened": True}, via="filesystem")


@action("files", "open_folder", safety="ui_write", label="폴더 열기")
def open_folder(ctx: RecipeContext, args: dict) -> RecipeResult:
    name = str(args.get("name") or "").strip().lower()
    table = {"문서": "Documents", "documents": "Documents", "다운로드": "Downloads", "downloads": "Downloads",
             "바탕화면": "Desktop", "desktop": "Desktop", "사진": "Pictures", "pictures": "Pictures",
             "동영상": "Videos", "videos": "Videos"}
    folder = table.get(name)
    if not folder:
        return RecipeResult(False, "문서, 다운로드, 바탕화면, 사진, 동영상 폴더 중에서 말씀해 주세요.")
    path = Path(os.path.expanduser("~")) / folder
    if not path.is_dir():
        return RecipeResult(False, f"{folder} 폴더를 찾지 못했어요.")
    try:
        if os.name == "nt":
            os.startfile(str(path))  # noqa: S606
        else:
            raise OSError("Windows 에서만 폴더를 열 수 있어요.")
    except Exception as exc:  # noqa: BLE001
        return RecipeResult(False, f"폴더를 열지 못했어요: {exc}")
    return RecipeResult(True, f"{folder} 폴더를 열었어요.", evidence={"folder": folder}, via="filesystem")
