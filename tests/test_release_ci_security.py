"""릴리스 CI 워크플로우 · 릴리스 노트 양식 · CSP(script-src) · 보안 문서 점검."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"


def test_csp_blocks_inline_scripts(client):
    """script-src 에서 'unsafe-inline' 을 뺐다 — 인라인 스크립트·인라인 이벤트 핸들러는 실행되지 않는다."""
    for path in ("/api/health", "/"):
        csp = client.get(path).headers.get("content-security-policy", "")
        assert csp, path
        directives = dict(part.strip().split(" ", 1) for part in csp.split(";") if part.strip())
        script_src = directives.get("script-src", "")
        assert script_src == "'self'", (path, script_src)
        assert "unsafe-inline" not in script_src and "unsafe-eval" not in script_src
        # 스타일 인라인은 그대로 허용한다(화면 스타일이 깨지지 않게)
        assert "style-src 'self' 'unsafe-inline'" in csp


def test_web_assets_have_no_inline_scripts_or_handlers():
    """외부 .js 로만 스크립트를 불러오고, HTML 에 인라인 이벤트 핸들러가 없다."""
    web = ROOT / "src" / "broccoli" / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, re.I | re.S)
    assert scripts, "index.html 에 스크립트 태그가 없습니다"
    for attrs, body in scripts:
        assert re.search(r'\bsrc="[^"]+"', attrs), attrs
        assert not body.strip(), f"인라인 스크립트 본문이 있습니다: {body[:60]}"
    assert not re.search(r"\son[a-z]{3,}\s*=", html, re.I)
    for js in sorted(web.rglob("*.js")):
        if "vendor" in js.parts:
            continue
        text = js.read_text(encoding="utf-8", errors="replace")
        assert not re.search(r"\son(?:click|change|input|submit|load|error|keydown|keyup|focus|blur)\s*=\s*[\"'`]", text), js.name
        assert not re.search(r"""setAttribute\(\s*["']on[a-z]+["']""", text), js.name
    # index.html 이 부르는 스크립트 파일이 모두 존재한다
    for src in re.findall(r'<script src="([^"?]+)', html):
        assert (web / src.lstrip("/")).is_file(), src


def test_release_workflow_contract():
    """v* 태그·수동 실행, 공개 소스 빌드에 필요한 도구, 최소 권한, 자동 업데이트 호환 자산, Attestation."""
    yml = WORKFLOW.read_text(encoding="utf-8")
    for needle in [
        "tags:",
        '- "v*"',
        "workflow_dispatch:",
        "runs-on: windows-latest",
        "astral-sh/setup-uv@",
        'python-version: "3.12"',
        "uv sync --frozen --extra dev --group dev --python 3.12",
        "actions/setup-node@",
        'node-version: "24"',
        "choco install innosetup",
        "scripts/build_kordoc_bundle.py",
        "uv run pytest",
        r".\scripts\build.ps1 -Installer",
        "actions/attest-build-provenance@",
        "contents: write",
        "id-token: write",
        "attestations: write",
        "scripts/make_release_notes.py",
        "--notes-file",
        "--draft",
        "Broccoli-Setup-$env:VERSION.exe",
        'Join-Path "dist" "$name.sha256"',
    ]:
        assert needle in yml, needle
    # Attestation 은 설치 파일만 대상으로 한다(포터블 zip·sha 파일 제외)
    assert "subject-path: dist/Broccoli-Setup-${{ steps.meta.outputs.version }}.exe" in yml
    # GitHub Pages 배포와 섞이지 않는다 — pages 권한·배포 동작 없음
    for forbidden in ["pages:", "pages: write", "deploy-pages", "gh-pages", "actions/deploy"]:
        assert forbidden not in yml, forbidden
    # 저장소 기본 권한은 읽기만, 쓰기 권한은 build 작업에만 준다
    assert re.search(r"^permissions:\n  contents: read$", yml, re.M)


def test_release_notes_keep_existing_format(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_release_notes", ROOT / "scripts" / "make_release_notes.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    render_release_notes, split_notes = mod.render_release_notes, mod.split_notes

    notes = (ROOT / "docs" / "RELEASE-0.7.3.md").read_text(encoding="utf-8")
    summary, details = split_notes(notes)
    assert summary.startswith("v0.7.2를 실사용하며") and "## 1." not in summary
    assert details.startswith("## 1.") and "## 검증" in details

    installer = tmp_path / "Broccoli-Setup-0.9.9.exe"
    payload = b"MZ" + b"release-test" * 100
    installer.write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()
    body = render_release_notes("0.9.9", installer, "KIMROTT/bro_coli", notes)

    order = [body.index("## ✨ 주요 변경 사항"), body.index("## 📥 설치 및 실행 안내"),
             body.index(f"- **SHA-256**: `{sha}`"), body.index("<summary>세부 변경 내역 보기</summary>")]
    assert order == sorted(order), order
    assert "**`Broccoli-Setup-0.9.9.exe`**" in body
    assert "gh attestation verify Broccoli-Setup-0.9.9.exe --repo KIMROTT/bro_coli" in body
    assert body.rstrip().endswith("</details>")
    # 릴리스 노트 문서가 없으면 기본 요약만으로도 양식을 지킨다
    plain = render_release_notes("0.9.9", installer, "KIMROTT/bro_coli", "")
    assert "브로콜리 v0.9.9 릴리스입니다." in plain and "<details>" not in plain


def test_docs_reflect_mit_public_repo_and_hard_block_limit():
    updates = (ROOT / "src" / "broccoli" / "core" / "updates.py").read_text(encoding="utf-8")
    assert "소스 코드는 올리지 않는다" not in updates
    assert "MIT" in updates.split('"""', 2)[1]
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "정규식" in security and "100%" in security and "승인 모드" in security
