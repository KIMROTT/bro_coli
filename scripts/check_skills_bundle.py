"""M4-3 번들 검증 스크립트 — 한국어 재작성 품질·크기·매니페스트 v2·동봉 파일·토큰 보존.

사용:
    uv run python scripts/check_skills_bundle.py
    uv run python scripts/check_skills_bundle.py --only github,codex --source "<브로콜리 데이터 폴더/skills>"
    uv run python scripts/check_skills_bundle.py --source "<브로콜리 데이터 폴더/skills>"   # 토큰 보존 경고 포함

종료 코드 0 = 오류 없음(토큰 보존 누락은 기본 경고만), 1 = 오류.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_DIR = ROOT / "src" / "broccoli" / "skills_bundled"
BODY_MAX = 7000
FILE_MAX_BYTES = 24576
SUPPORT_MAX_BYTES = 7 * 1024 * 1024
SUPPORT_MAX_FILE = 512 * 1024
HANGUL_MIN_RATIO = 0.45
EXCLUDED_SLUGS = {"apple-notes", "apple-reminders", "findmy", "imessage", "xurl"}
BUNDLE_VERSION = 8
EXPECTED_COUNT = 43
# A안 선별 14개 + M5-3 hwpx-docs + v0.7.0 hangeul-gosu·한국형 스킬팩 3종(지원 폴더 있는 2종) = 17개 스킬
EXPECTED_SUPPORT_SKILLS = {
    "architecture-diagram", "baoyu-infographic", "blocked-page-recovery", "dogfood", "github",
    "grounded-citations", "himalaya", "hwpx-docs", "youtube-content", "google-workspace", "maps",
    "microsoft-office", "pdf", "arxiv", "p5js", "expense-report", "korean-site-auth",
}
EXCLUDED_SUPPORT_DIRS = {"ascii-video", "manim-video", "popular-web-designs"}
EXPECTED_SCRIPT_FILES = frozenset("""
arxiv/scripts/search_arxiv.py
blocked-page-recovery/scripts/recover_page.py
expense-report/scripts/make_expense_report.py
expense-report/scripts/make_expense_xlsx.py
hwpx-docs/gosu/engine/art.py
hwpx-docs/gosu/engine/blocks.py
hwpx-docs/gosu/engine/deco.py
hwpx-docs/gosu/engine/gosu.py
hwpx-docs/gosu/engine/hwpx.py
hwpx-docs/gosu/engine/school.py
hwpx-docs/gosu/engine/shapes.py
hwpx-docs/gosu/engine/show.py
hwpx-docs/gosu/engine/thinking.py
hwpx-docs/gosu/refs/examples/fit.py
hwpx-docs/gosu/refs/examples/fit2.py
hwpx-docs/gosu/refs/examples/tailfix.py
hwpx-docs/gosu/samples/make_calibration.py
hwpx-docs/gosu/samples/make_diagrams.py
hwpx-docs/gosu/samples/make_feature_test.py
hwpx-docs/gosu/samples/make_fonts.py
hwpx-docs/gosu/samples/make_form.py
hwpx-docs/gosu/samples/make_formative.py
hwpx-docs/gosu/samples/make_guide.py
hwpx-docs/gosu/samples/make_junctions.py
hwpx-docs/gosu/samples/make_letter.py
hwpx-docs/gosu/samples/make_memo.py
hwpx-docs/gosu/samples/make_news.py
hwpx-docs/gosu/samples/make_official.py
hwpx-docs/gosu/samples/make_paged.py
hwpx-docs/gosu/samples/make_parts.py
hwpx-docs/gosu/samples/make_plan.py
hwpx-docs/gosu/samples/make_report.py
hwpx-docs/gosu/samples/make_report_band.py
hwpx-docs/gosu/samples/make_report_box.py
hwpx-docs/gosu/samples/make_samples.py
hwpx-docs/gosu/samples/make_themes.py
hwpx-docs/gosu/samples/make_worksheet.py
hwpx-docs/gosu/tools/autofit.py
hwpx-docs/gosu/tools/broccoli_create.py
hwpx-docs/gosu/tools/build.py
hwpx-docs/gosu/tools/calib_hangul.py
hwpx-docs/gosu/tools/calib_measure.py
hwpx-docs/gosu/tools/check_all.py
hwpx-docs/gosu/tools/check_blank.py
hwpx-docs/gosu/tools/check_design.py
hwpx-docs/gosu/tools/check_locked.py
hwpx-docs/gosu/tools/check_numbers.py
hwpx-docs/gosu/tools/check_official.py
hwpx-docs/gosu/tools/check_print.py
hwpx-docs/gosu/tools/check_privacy.py
hwpx-docs/gosu/tools/check_refs.py
hwpx-docs/gosu/tools/difftext.py
hwpx-docs/gosu/tools/dumptext.py
hwpx-docs/gosu/tools/estimate.py
hwpx-docs/gosu/tools/extract.py
hwpx-docs/gosu/tools/fill_form.py
hwpx-docs/gosu/tools/flowfit.py
hwpx-docs/gosu/tools/hwp2hwpx.py
hwpx-docs/gosu/tools/images.py
hwpx-docs/gosu/tools/like.py
hwpx-docs/gosu/tools/lint_fit.py
hwpx-docs/gosu/tools/lint_hwpx.py
hwpx-docs/gosu/tools/lint_lines.py
hwpx-docs/gosu/tools/lint_style.py
hwpx-docs/gosu/tools/nudge.py
hwpx-docs/gosu/tools/pagetext.py
hwpx-docs/gosu/tools/preview_pdf.py
hwpx-docs/gosu/tools/render.py
hwpx-docs/gosu/tools/strip_exif.py
hwpx-docs/gosu/tools/svgtext.py
hwpx-docs/gosu/tools/tails.py
hwpx-docs/gosu/tools/toc.py
hwpx-docs/gosu/tools/utf8io.py
maps/scripts/maps_client.py
pdf/scripts/pdf_read.py
""".split())
# v0.7.0: 옛 .hwpx 템플릿 4종 삭제 — 번들에 .hwpx 없음(동봉 gosu 엔진이 새로 만든다)
EXPECTED_HWPX_TEMPLATES: set[str] = set()
TEMPLATE_MAX_BYTES = 30 * 1024
EXPECTED_SUPPORT_FILES = 266


def sha_bytes(data: bytes) -> str:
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


def _strip_noise(text: str) -> str:
    """한글 비율 계산용: 코드 펜스·인라인 코드·URL·경로·표 기호 제거."""
    out = re.sub(r"```.*?```", " ", text, flags=re.S)
    out = re.sub(r"`[^`\n]*`", " ", out)
    out = re.sub(r"https?://\S+", " ", out)
    out = re.sub(r"[A-Za-z]:\\\\\S+|(?:~|\.{0,2})/[\w./\\-]+", " ", out)
    out = re.sub(r"[#>*_|\-\[\]()]+", " ", out)
    return out


def hangul_ratio(body: str) -> float:
    prose = _strip_noise(body)
    hangul = len(re.findall(r"[가-힣]", prose))
    alpha = len(re.findall(r"[A-Za-z]", prose))
    return hangul / (hangul + alpha) if (hangul + alpha) else 0.0


def check_main(path: Path, slug: str) -> tuple[list[str], dict]:
    errors: list[str] = []
    if not path.exists():
        return [f"{slug}: 파일 없음"], {}
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return [f"{slug}: UTF-8 아님"], {}
    meta, body = parse_front(text)
    ratio = hangul_ratio(body)
    stats = {"slug": slug, "chars": len(body), "bytes": len(raw), "hangul_ratio": round(ratio, 3)}
    if meta.get("source") != "builtin":
        errors.append(f"{slug}: source: builtin 아님 ({meta.get('source')!r})")
    if meta.get("name") != slug:
        errors.append(f"{slug}: name 이 슬러그와 다름 ({meta.get('name')!r})")
    desc = meta.get("description", "")
    if not desc or not re.search(r"[가-힣]", desc):
        errors.append(f"{slug}: description 한국어 없음")
    if len(desc) > 180:
        errors.append(f"{slug}: description 180자 초과 ({len(desc)})")
    if not meta.get("triggers"):
        errors.append(f"{slug}: triggers 없음")
    if len(body) > BODY_MAX:
        errors.append(f"{slug}: 본문 {len(body)}자 > {BODY_MAX}")
    if len(raw) > FILE_MAX_BYTES:
        errors.append(f"{slug}: 파일 {len(raw)}바이트 > {FILE_MAX_BYTES}")
    for marker in ("## 준비물", "## 브로콜리 도구 이름"):
        if marker not in body:
            errors.append(f"{slug}: '{marker}' 누락")
    if len(re.findall(r"^##\s+", body, flags=re.M)) < 2:
        errors.append(f"{slug}: ## 절이 2개 미만")
    if ratio < HANGUL_MIN_RATIO:
        errors.append(f"{slug}: 한글 비율 {ratio:.3f} < {HANGUL_MIN_RATIO}")
    return errors, stats


def _tokens(body: str) -> set[str]:
    return {t.strip() for t in re.findall(r"`([^`\n]{2,80})`", body) if t.strip()}


def check_tokens(slug: str, body: str, source_dir: Path) -> list[str]:
    cands = list(source_dir.glob(f"*/{slug}/SKILL.md"))
    if not cands:
        return []
    _, orig = parse_front(cands[0].read_text(encoding="utf-8", errors="replace"))
    src, dst = _tokens(orig), _tokens(body)
    missing = sorted(t for t in src - dst if t not in body)
    # 경로·제외 스크립트 관련 토큰은 치환이 허용되므로 제외
    missing = [t for t in missing if not any(x in t for x in ("references/", "scripts/", "templates/"))]
    return missing


def check_bundle(out_dir: Path = BUNDLED_DIR, source_dir: Path | None = None, only: list[str] | None = None) -> tuple[list[str], list[str], list[dict]]:
    errors: list[str] = []
    warnings: list[str] = []
    stats: list[dict] = []
    manifest_path = out_dir / "bundled_manifest.json"
    manifest = None
    if only is None:
        if not manifest_path.exists():
            errors.append("bundled_manifest.json 없음")
        else:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("bundle_version") != BUNDLE_VERSION:
                errors.append(f"bundle_version {manifest.get('bundle_version')} != {BUNDLE_VERSION}")
            if manifest.get("count") != EXPECTED_COUNT or len(manifest.get("skills") or []) != EXPECTED_COUNT:
                errors.append(f"스킬 수 {manifest.get('count')} != {EXPECTED_COUNT}")
        slugs = [p.stem for p in sorted(out_dir.glob("*.md"))]
        if set(slugs) & EXCLUDED_SLUGS:
            errors.append(f"제외 슬러그 포함: {sorted(set(slugs) & EXCLUDED_SLUGS)}")
        by_slug = {e.get("slug"): e for e in (manifest or {}).get("skills", []) if isinstance(e, dict)}
        for slug in slugs:
            path = out_dir / f"{slug}.md"
            e, st = check_main(path, slug)
            errors.extend(e)
            if st:
                stats.append(st)
            raw = path.read_bytes()
            meta, body = parse_front(raw.decode("utf-8"))
            if manifest is not None:
                entry = by_slug.get(slug)
                if entry is None:
                    errors.append(f"{slug}: 매니페스트 항목 없음")
                else:
                    if entry.get("sha256") != sha_bytes(raw):
                        errors.append(f"{slug}: 매니페스트 sha256 불일치")
                    if entry.get("chars") != len(body):
                        errors.append(f"{slug}: 매니페스트 chars 불일치 ({entry.get('chars')} vs {len(body)})")
                    if entry.get("bytes") != len(raw):
                        errors.append(f"{slug}: 매니페스트 bytes 불일치")
            if source_dir is not None:
                miss = check_tokens(slug, body, source_dir)
                if miss:
                    warnings.append(f"{slug}: 원문 인라인 토큰 누락 {len(miss)}개 예: {miss[:5]}")
        # 동봉 파일 검사
        support_dir_paths = [p for p in sorted(out_dir.iterdir()) if p.is_dir()]
        support_dirs = [p.name for p in support_dir_paths]
        if set(support_dirs) & EXCLUDED_SUPPORT_DIRS:
            errors.append(f"제외 동봉 폴더 있음: {sorted(set(support_dirs) & EXCLUDED_SUPPORT_DIRS)}")
        if set(support_dirs) != EXPECTED_SUPPORT_SKILLS:
            errors.append(f"동봉 스킬 폴더 불일치: {sorted(set(support_dirs) ^ EXPECTED_SUPPORT_SKILLS)}")
        all_support: list[Path] = []
        for d in support_dir_paths:
            all_support.extend(p for p in d.rglob("*") if p.is_file())
        total_bytes = sum(p.stat().st_size for p in all_support)
        if len(all_support) != EXPECTED_SUPPORT_FILES:
            errors.append(f"동봉 파일 수 {len(all_support)} != {EXPECTED_SUPPORT_FILES}")
        if total_bytes > SUPPORT_MAX_BYTES:
            errors.append(f"동봉 파일 총량 {total_bytes} > {SUPPORT_MAX_BYTES}")
        for p in all_support:
            rel = p.relative_to(out_dir).as_posix()
            if "__pycache__" in p.parts or p.suffix in (".pyc", ".pyo") or "tests" in p.parts:
                errors.append(f"동봉 금지 파일: {rel}")
            if p.stat().st_size > SUPPORT_MAX_FILE:
                errors.append(f"동봉 파일 {SUPPORT_MAX_FILE // 1024}KB 초과: {rel}")
        actual_scripts = {p.relative_to(out_dir).as_posix() for p in all_support if p.suffix in (".py", ".sh", ".js")}
        if actual_scripts != EXPECTED_SCRIPT_FILES:
            errors.append(f"동봉 스크립트 목록 불일치: {sorted(actual_scripts ^ EXPECTED_SCRIPT_FILES)}")
        # M5-3 표준 한글 템플릿 4종 — 존재·크기·zip 머리 확인
        actual_hwpx = {p.relative_to(out_dir).as_posix() for p in all_support if p.suffix.lower() == ".hwpx"}
        if actual_hwpx != EXPECTED_HWPX_TEMPLATES:
            errors.append(f"동봉 .hwpx 템플릿 목록 불일치: {sorted(actual_hwpx ^ EXPECTED_HWPX_TEMPLATES)}")
        for p in all_support:
            if p.suffix.lower() != ".hwpx":
                continue
            rel = p.relative_to(out_dir).as_posix()
            if p.stat().st_size > TEMPLATE_MAX_BYTES:
                errors.append(f"템플릿 30KB 초과: {rel} ({p.stat().st_size}B)")
            try:
                head = p.read_bytes()[:4]
            except OSError as exc:
                errors.append(f"템플릿 읽기 실패 {rel}: {exc}")
                continue
            if head[:2] != b"PK":
                errors.append(f"템플릿이 zip(.hwpx) 형식이 아님: {rel}")
        for p in all_support:
            if p.suffix == ".py":
                try:
                    compile(p.read_text(encoding="utf-8"), str(p), "exec")
                except SyntaxError as exc:
                    errors.append(f"스크립트 구문 오류 {p.relative_to(out_dir)}: {exc}")
        # 매니페스트 files[] 와 실제 파일 목록·해시 정합
        if manifest is not None:
            for e in manifest.get("skills", []):
                slug = e.get("slug")
                listed = {f.get("path"): f for f in (e.get("files") or []) if isinstance(f, dict)}
                folder = out_dir / str(slug)
                actual = {}
                if folder.is_dir():
                    for p in folder.rglob("*"):
                        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                            actual[p.relative_to(folder).as_posix()] = p
                if set(listed) != set(actual):
                    errors.append(f"{slug}: 매니페스트 files 와 실제 동봉 파일 불일치")
                for rel, f in listed.items():
                    p = actual.get(rel)
                    if p is not None and f.get("sha256") != sha_bytes(p.read_bytes()):
                        errors.append(f"{slug}/{rel}: 동봉 파일 sha256 불일치")
            # 본문이 참조하는 skills/<slug>/... 경로 정합
            for slug in slugs:
                _, body = parse_front((out_dir / f"{slug}.md").read_text(encoding="utf-8"))
                for ref in set(re.findall(r"skills/([a-z0-9-]+)/([A-Za-z0-9_./-]+)", body)):
                    ref_slug, rel = ref
                    if not (out_dir / ref_slug / rel).exists():
                        errors.append(f"{slug}: 깨진 동봉 파일 참조 skills/{ref_slug}/{rel}")
    else:
        for slug in only:
            e, st = check_main(out_dir / f"{slug}.md", slug)
            errors.extend(e)
            if st:
                stats.append(st)
            if source_dir is not None and (out_dir / f"{slug}.md").exists():
                _, body = parse_front((out_dir / f"{slug}.md").read_text(encoding="utf-8"))
                miss = check_tokens(slug, body, source_dir)
                if miss:
                    warnings.append(f"{slug}: 원문 인라인 토큰 누락 {len(miss)}개 예: {miss[:5]}")
    return errors, warnings, stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="쉼표로 구분한 슬러그만 본문 검사")
    ap.add_argument("--source", default="", help="브로콜리 데이터 폴더 skills(토큰 보존 비교용)")
    args = ap.parse_args()
    only = [s.strip() for s in args.only.split(",") if s.strip()] or None
    source_dir = Path(args.source) if args.source else None
    errors, warnings, stats = check_bundle(source_dir=source_dir, only=only)
    for w in warnings:
        print("WARN", w)
    for e in errors:
        print("FAIL", e)
    if stats:
        avg = sum(s["hangul_ratio"] for s in stats) / len(stats)
        print(f"checked {len(stats)} skills | avg hangul ratio={avg:.3f} | min={min(s['hangul_ratio'] for s in stats):.3f} | max chars={max(s['chars'] for s in stats)} | max bytes={max(s['bytes'] for s in stats)}")
    print("RESULT", "FAIL" if errors else "OK", f"errors={len(errors)} warnings={len(warnings)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
