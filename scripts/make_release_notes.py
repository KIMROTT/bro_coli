"""GitHub Release 본문을 만든다 — 요약 → 설치·SHA-256 → 세부 변경점(접은 글) 순서.

- 요약·세부 변경점은 `docs/RELEASE-{버전}.md` 에서 읽는다(첫 제목 `# ...` 아래 요약 문단 → 첫 `## ` 절부터 끝까지).
  릴리스 노트 문서가 없으면 짧은 기본 요약만 넣는다.
- SHA-256 과 파일 크기는 설치 파일에서 직접 계산한다(워크플로우가 따로 넘기지 않는다).

사용:
    uv run python scripts/make_release_notes.py --version 0.7.4 \
        --installer dist/Broccoli-Setup-0.7.4.exe --repo KIMROTT/bro_coli --out release-notes.md
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = ROOT / "docs"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_notes(version: str, notes_dir: Path = NOTES_DIR) -> str:
    """`docs/RELEASE-{버전}.md` 본문(없으면 빈 문자열)."""
    doc = notes_dir / f"RELEASE-{version}.md"
    return doc.read_text(encoding="utf-8-sig").replace("\r\n", "\n") if doc.is_file() else ""


def split_notes(text: str) -> tuple[str, str]:
    """릴리스 노트 문서를 (요약, 세부 변경점)으로 나눈다.

    첫 `# ` 제목은 릴리스 본문에 쓰지 않는다. 첫 `## ` 절 앞까지가 요약, 그 뒤가 세부 변경점이다.
    """
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    body = "\n".join(lines).strip()
    for idx, line in enumerate(body.splitlines()):
        if line.startswith("## "):
            summary = "\n".join(body.splitlines()[:idx]).strip()
            details = "\n".join(body.splitlines()[idx:]).strip()
            return summary, details
    return body, ""


def render_release_notes(version: str, installer: Path, repo: str, notes_text: str = "") -> str:
    """기존 릴리스 양식과 같은 본문을 만든다(요약 → 설치·SHA-256 → 세부 변경점)."""
    name = installer.name
    size_mb = installer.stat().st_size / (1024 * 1024)
    sha = sha256_file(installer)
    summary, details = split_notes(notes_text) if notes_text else ("", "")
    if not summary:
        summary = f"브로콜리 v{version} 릴리스입니다."
    parts = [
        "## ✨ 주요 변경 사항",
        "",
        summary,
        "",
        "## 📥 설치 및 실행 안내",
        "",
        f"1. 아래 첨부된 **`{name}`** ({size_mb:.1f} MB)를 내려받아 실행하세요.",
        "2. Windows SmartScreen 경고가 뜨면 **추가 정보 → 실행**을 눌러 진행하세요.",
        "3. 기존 버전이 설치되어 있으면 대화·기억·AI 키는 그대로 유지된 채 업데이트됩니다.",
        "",
        f"- **SHA-256**: `{sha}`",
        f"- **빌드 출처 증명**: `gh attestation verify {name} --repo {repo}`",
    ]
    if details:
        parts += ["", "<details>", "<summary>세부 변경 내역 보기</summary>", "", details, "", "</details>"]
    return "\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="GitHub Release 본문 만들기")
    parser.add_argument("--version", required=True)
    parser.add_argument("--installer", required=True, type=Path)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--notes", type=Path, default=None, help="릴리스 노트 문서(기본: docs/RELEASE-{버전}.md)")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    installer = args.installer.resolve()
    if not installer.is_file():
        raise SystemExit(f"설치 파일을 찾지 못했어요: {args.installer}")
    if args.notes is not None:
        notes_text = args.notes.read_text(encoding="utf-8-sig") if args.notes.is_file() else ""
    else:
        notes_text = read_notes(args.version)
    body = render_release_notes(args.version, installer, args.repo, notes_text)
    args.out.write_text(body, encoding="utf-8", newline="\n")
    print(f"release notes: {args.out} ({len(body)} chars)")


if __name__ == "__main__":
    main()
