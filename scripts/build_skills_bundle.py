"""M4-3(기본): skills_bundled/ 한국어 정본에서 bundled_manifest.json(v2)만 다시 만든다.

- 번들 스킬을 다시 영문으로 변환하지 않는다(한국어 정본 보호). 이 스크립트는 매니페스트만 재생성한다.
- 매니페스트 항목: slug, name, description, sha256(파일 전체), chars(본문 글자 수), bytes, files[]
  (files: skills_bundled/<slug>/ 아래 references|templates|scripts 파일의 path·sha256·bytes)

사용:
    uv run python scripts/build_skills_bundle.py            # 매니페스트 재생성
    uv run python scripts/build_skills_bundle.py --check    # 생성 없이 결과 요약만
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "src" / "broccoli" / "skills_bundled"
BUNDLE_VERSION = 8


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_front(text: str) -> tuple[dict, str]:
    raw = text.lstrip("\ufeff")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3 and not parts[0].strip():
            meta: dict[str, str] = {}
            for line in parts[1].splitlines():
                if ":" in line and not line.startswith(" "):
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip().strip("\"'")
            return meta, parts[2].lstrip("\n")
    return {}, raw


def build_manifest(out_dir: Path = OUT_DIR) -> dict:
    entries: list[dict] = []
    for md in sorted(out_dir.glob("*.md")):
        slug = md.stem
        raw = md.read_bytes()
        text = raw.decode("utf-8")
        meta, body = parse_front(text)
        files = []
        folder = out_dir / slug
        if folder.is_dir():
            for f in sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"):
                fb = f.read_bytes()
                files.append({"path": f.relative_to(folder).as_posix(), "sha256": _sha(fb), "bytes": len(fb)})
        entries.append({
            "slug": slug,
            "name": meta.get("name", slug),
            "description": meta.get("description", ""),
            "sha256": _sha(raw),
            "chars": len(body),
            "bytes": len(raw),
            "files": files,
        })
    return {"bundle_version": BUNDLE_VERSION, "generated": date.today().isoformat(), "count": len(entries), "skills": entries}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="파일을 쓰지 않고 요약만 출력")
    args = ap.parse_args()
    manifest = build_manifest()
    if not args.check:
        (OUT_DIR / "bundled_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total_files = sum(len(e["files"]) for e in manifest["skills"])
    total_bytes = sum(f["bytes"] for e in manifest["skills"] for f in e["files"])
    print(f"bundle_version={manifest['bundle_version']} skills={manifest['count']} support_files={total_files} support_bytes={total_bytes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
