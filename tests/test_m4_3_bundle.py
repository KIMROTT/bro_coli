"""M4-3: 기본 스킬 43개 한국어 정본 + 원문 동봉 파일 선별(17개 스킬 266개) + 매니페스트 v2·시딩·문서 가드."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import skills
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from conftest import TEST_TOKEN

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "src" / "broccoli" / "skills_bundled"
EXPECTED_SLUGS = {
    "architecture-diagram", "arxiv", "ascii-video", "baoyu-infographic", "blocked-page-recovery",
    "claude-code", "claude-design", "codebase-inspection", "codex", "competitor-news-monitor",
    "computer-use", "document-to-action-items", "dogfood", "email-inbox-triage", "folder-organizer", "github",
    "google-workspace", "grounded-citations", "himalaya", "humanizer", "hwpx-docs",
    "manim-video", "maps", "meeting-action-items", "microsoft-office", "obsidian", "p5js", "pdf",
    "popular-web-designs", "product-price-monitor", "requesting-code-review", "sdlc-review",
    "simplify-code", "songwriting-and-ai-music", "spike", "systematic-debugging",
    "teams-meeting-pipeline", "test-driven-development", "weekly-review-planning", "youtube-content",
    "expense-report", "korean-site-auth", "korean-business-tone",
}
SUPPORT_SKILLS = {
    "architecture-diagram", "baoyu-infographic", "blocked-page-recovery", "dogfood", "github",
    "grounded-citations", "himalaya", "hwpx-docs", "youtube-content", "google-workspace", "maps",
    "microsoft-office", "pdf", "arxiv", "p5js", "expense-report", "korean-site-auth",
}


def _checker():
    path = ROOT / "scripts" / "check_skills_bundle.py"
    spec = importlib.util.spec_from_file_location("check_skills_bundle", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _seeded_settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli-m43", host="127.0.0.1", port=8765, token=TEST_TOKEN,
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=True)
    init_db(s.db_path)
    return s


# ── 번역 품질 ───────────────────────────────────────────────
def test_m43_all_43_korean_rewrites_quality():
    checker = _checker()
    files = sorted(BUNDLED.glob("*.md"))
    assert {p.stem for p in files} == EXPECTED_SLUGS and len(files) == 43
    errors = []
    ratios = []
    for p in files:
        e, st = checker.check_main(p, p.stem)
        errors.extend(e)
        if st:
            ratios.append(st["hangul_ratio"])
    assert not errors, "\n".join(errors[:20])
    assert min(ratios) >= 0.45, min(ratios)
    assert sum(ratios) / len(ratios) >= 0.55, sum(ratios) / len(ratios)
    # 대표 스킬: 한국어 설명·본문, 도구 이름·동봉 파일 경로 유지
    gh = (BUNDLED / "github.md").read_text(encoding="utf-8")
    assert "skills/github/references/auth.md" in gh and "skills/github/templates/bug-report.md" in gh
    assert "gh pr create" in gh or "gh " in gh
    meta, body = skills.parse_skill_text(gh)
    assert any("\uac00" <= ch <= "\ud7a3" for ch in meta["description"])
    maps = (BUNDLED / "maps.md").read_text(encoding="utf-8")
    assert "skills/maps/scripts/maps_client.py" in maps
    # 제외한 스크립트를 동봉 파일처럼 가리키는 깨진 참조가 없어야 한다
    for p in files:
        txt = p.read_text(encoding="utf-8")
        for ref in set(__import__("re").findall(r"skills/([a-z0-9-]+)/([A-Za-z0-9_./-]+)", txt)):
            slug, rel = ref
            assert (BUNDLED / slug / rel).exists(), f"{p.stem}: 깨진 참조 skills/{slug}/{rel}"


# ── 매니페스트 v2·크기 상한 ─────────────────────────────────
def test_m43_manifest_v2_limits_and_sizes():
    assert skills.SKILL_MAX_BYTES == 24576
    assert skills.BODY_MAX == 7000
    manifest = skills.bundled_manifest()
    assert manifest["bundle_version"] == 8 and manifest["count"] == 43
    entries = manifest["skills"]
    assert {e["slug"] for e in entries} == EXPECTED_SLUGS
    checker = _checker()
    for e in entries:
        raw = (BUNDLED / f"{e['slug']}.md").read_bytes()
        text = raw.decode("utf-8")
        meta, body = skills.parse_skill_text(text)
        assert len(body) <= 7000 and len(raw) <= 24576, e["slug"]
        assert e["sha256"] == checker.sha_bytes(raw), e["slug"]
        assert e["chars"] == len(body) and e["bytes"] == len(raw), e["slug"]
        assert e["description"] == meta["description"] and e["name"] == e["slug"]
        files = {f["path"]: f for f in e["files"]}
        folder = BUNDLED / e["slug"]
        actual = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()} if folder.is_dir() else {}
        assert set(files) == set(actual), e["slug"]
        for rel, f in files.items():
            assert f["sha256"] == checker.sha_bytes(actual[rel].read_bytes())
            assert f["bytes"] == actual[rel].stat().st_size


# ── 동봉 파일 선별·스크립트 ─────────────────────────────────
def test_m43_support_selection_counts_and_scripts():
    dirs = {p.name for p in BUNDLED.iterdir() if p.is_dir()}
    assert dirs == SUPPORT_SKILLS and len(dirs) == 17
    all_files = [p for d in dirs for p in (BUNDLED / d).rglob("*") if p.is_file()]
    assert len(all_files) == 266
    total = sum(p.stat().st_size for p in all_files)
    assert total <= 7 * 1024 * 1024, total
    hwpx = {p.relative_to(BUNDLED).as_posix() for p in all_files if p.suffix.lower() == ".hwpx"}
    # v0.7.0: 옛 .hwpx 템플릿 4종 삭제 — 번들에는 .hwpx 가 없다(hangeul-gosu 엔진이 새로 만든다)
    assert hwpx == set()
    for p in all_files:
        if p.suffix.lower() == ".hwpx":
            assert p.stat().st_size <= 30 * 1024 and p.read_bytes()[:2] == b"PK", p
    assert not ({"hermes-agent", "ascii-video", "manim-video", "popular-web-designs"} & dirs)
    for p in all_files:
        assert "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo") and "tests" not in p.parts, p
        assert p.stat().st_size <= 512 * 1024, p
    scripts = {p.relative_to(BUNDLED).as_posix() for p in all_files if p.suffix in (".py", ".sh", ".js")}
    checker = _checker()
    assert scripts == set(checker.EXPECTED_SCRIPT_FILES) and len(scripts) == 75
    assert {"maps/scripts/maps_client.py", "arxiv/scripts/search_arxiv.py",
            "blocked-page-recovery/scripts/recover_page.py", "pdf/scripts/pdf_read.py",
            "hwpx-docs/gosu/engine/gosu.py", "hwpx-docs/gosu/tools/fill_form.py",
            "hwpx-docs/gosu/tools/check_all.py", "expense-report/scripts/make_expense_report.py",
            "expense-report/scripts/make_expense_xlsx.py"} <= scripts
    for rel in scripts:
        src = (BUNDLED / rel).read_text(encoding="utf-8")
        compile(src, rel, "exec")
        assert "BroccoliAgent/1.0" not in src
    for p in all_files:
        if p.suffix in (".md", ".html"):
            raw = p.read_bytes()
            assert raw.decode("utf-8").strip(), p


# ── 시딩·보존·되돌리기 ──────────────────────────────────────
def test_m43_seed_copies_main_and_support_files_state_v2(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        res = skills.bootstrap(s, conn) or None
        # bootstrap 반환값은 없지만 시드 결과는 상태 파일로 확인
        state = json.loads((skills.skills_dir(s) / skills.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
        assert state["bundle_version"] == 8 and len(state["installed"]) == 43
        gh_state = state["installed"]["github"]
        assert isinstance(gh_state, dict) and len(gh_state["main"]) == 64
        assert "references/auth.md" in gh_state["files"] and "templates/bug-report.md" in gh_state["files"]
        assert len(gh_state["files"]) == 14
        data_skills = skills.skills_dir(s)
        assert (data_skills / "github" / "references" / "auth.md").exists()
        assert (data_skills / "github" / "templates" / "bug-report.md").exists()
        assert (data_skills / "baoyu-infographic" / "references" / "layouts" / "bento-grid.md").exists()
        copied_files = sum(len(v["files"]) for v in state["installed"].values() if isinstance(v, dict))
        assert copied_files == 266
        # 스킬 목록은 43개 그대로(동봉 폴더는 스킬로 잡히지 않는다)
        listed = skills.list_skills(s, conn)
        assert len([x for x in listed if x["source"] == "builtin"]) == 43
        assert not any(x["slug"].startswith("github/") for x in listed)
        # 두 번째 시드는 아무것도 다시 복사하지 않는다(멱등)
        again = skills.seed_bundled(s, conn)
        assert again["copied"] == 0 and again["files_copied"] == 0
        assert again["updated"] == 0 and again["files_updated"] == 0
    finally:
        conn.close()


def test_m43_seed_preserves_edits_updates_unmodified_and_handles_v1_state(tmp_path, monkeypatch):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        skills.seed_bundled(s, conn)
        data_skills = skills.skills_dir(s)
        # 1) 사용자: github 본문 수정 + 동봉 auth.md 수정, bug-report.md 는 그대로
        current = skills.read_skill(s, "github", conn)
        skills.update_skill(s, conn, "github", description="내가 바꾼 설명")
        auth_path = data_skills / "github" / "references" / "auth.md"
        auth_path.write_text(auth_path.read_text(encoding="utf-8") + "\n<!-- 사용자 메모 -->\n", encoding="utf-8")
        # 2) v1 상태 호환: maps 를 v1 문자열 상태(현재 파일 해시)로 되돌려 둔다
        state = json.loads((data_skills / skills.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
        maps_hash = state["installed"]["maps"]["main"]
        state["installed"]["maps"] = maps_hash
        (data_skills / skills.BUNDLED_STATE_FILE).write_text(json.dumps(state), encoding="utf-8")

        # 3) 새 번들(v3) 임시 폴더: github.md/auth.md/bug-report.md/maps.md 와 동봉 파일 변경
        new_dir = tmp_path / "bundle-v3"
        (new_dir / "github" / "references").mkdir(parents=True)
        (new_dir / "github" / "templates").mkdir(parents=True)
        (new_dir / "maps").mkdir(parents=True)
        changed = {
            "github.md": (BUNDLED / "github.md").read_text(encoding="utf-8") + "\n<!-- v3 -->\n",
            "maps.md": (BUNDLED / "maps.md").read_text(encoding="utf-8") + "\n<!-- v3 -->\n",
            "github/references/auth.md": (BUNDLED / "github" / "references" / "auth.md").read_text(encoding="utf-8") + "\n<!-- v3 -->\n",
            "github/templates/bug-report.md": (BUNDLED / "github" / "templates" / "bug-report.md").read_text(encoding="utf-8") + "\n<!-- v3 -->\n",
        }
        for rel, text in changed.items():
            (new_dir / rel).write_text(text, encoding="utf-8")
        import hashlib
        def h(p):
            return hashlib.sha256(p.read_bytes()).hexdigest()
        manifest = {"bundle_version": 4, "skills": [
            {"slug": "github", "files": [
                {"path": "references/auth.md", "sha256": h(new_dir / "github/references/auth.md")},
                {"path": "templates/bug-report.md", "sha256": h(new_dir / "github/templates/bug-report.md")},
            ]},
            {"slug": "maps", "files": []},
        ]}
        (new_dir / "bundled_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        monkeypatch.setattr(skills, "BUNDLED_DIR", new_dir)
        res = skills.seed_bundled(s, conn)
        # github 본문/편집한 auth.md 는 보존, 무수정 bug-report.md 는 교체
        gh_text = (data_skills / "github.md").read_text(encoding="utf-8")
        assert "<!-- v3 -->" not in gh_text and "내가 바꾼 설명" in gh_text
        assert "사용자 메모" in auth_path.read_text(encoding="utf-8") and "<!-- v3 -->" not in auth_path.read_text(encoding="utf-8")
        assert "<!-- v3 -->" in (data_skills / "github" / "templates" / "bug-report.md").read_text(encoding="utf-8")
        assert res["kept_edited"] == 1 and res["files_kept_edited"] == 1 and res["files_updated"] == 1
        # v1 상태였던 maps: 무수정(현재 해시==v1 설치 해시) → 새 번들로 교체
        assert "<!-- v3 -->" in (data_skills / "maps.md").read_text(encoding="utf-8")
        assert res["updated"] == 1
        new_state = json.loads((data_skills / skills.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
        assert isinstance(new_state["installed"]["maps"], dict) and new_state["bundle_version"] == 4
    finally:
        conn.close()


def test_m43_reset_restores_main_and_support_keeps_user_extra(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        skills.seed_bundled(s, conn)
        data_skills = skills.skills_dir(s)
        orig_main = (BUNDLED / "github.md").read_text(encoding="utf-8")
        orig_auth = (BUNDLED / "github" / "references" / "auth.md").read_text(encoding="utf-8")
        skills.update_skill(s, conn, "github", description="바뀐 설명")
        p_auth = data_skills / "github" / "references" / "auth.md"
        p_auth.write_text("사용자가 고친 내용", encoding="utf-8")
        extra = data_skills / "github" / "my-notes.md"
        extra.write_text("내가 추가한 파일", encoding="utf-8")

        restored = skills.reset_builtin(s, conn, "github")
        assert restored is not None and restored["description"] != "바뀐 설명"
        assert (data_skills / "github.md").read_text(encoding="utf-8") == orig_main
        assert p_auth.read_text(encoding="utf-8") == orig_auth
        assert extra.exists() and extra.read_text(encoding="utf-8") == "내가 추가한 파일"  # 사용자 추가 파일은 보존
        state = json.loads((data_skills / skills.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
        assert isinstance(state["installed"]["github"], dict)
        assert "references/auth.md" in state["installed"]["github"]["files"]
        with pytest.raises(skills.SkillError):
            skills.reset_builtin(s, conn, "없는-스킬")
    finally:
        conn.close()


# ── 문서 최신화(3번) 가드 ───────────────────────────────────
def test_m43_docs_progress_top_summary_and_numbers_updated():
    text = (ROOT / "docs" / "PROGRESS.md").read_text(encoding="utf-8")
    head = "\n".join(text.splitlines()[:110])
    assert "v1.7" in head and "docs/00-master-spec-v1.7.md" in head
    assert "M4-3" in head and "M4-2" in head and "M4-1" in head
    assert "스키마 v11" in head or "**v11**" in head or "v11" in head
    assert "118" in head
    assert "187 passed" not in head
    assert "M4-3 완료" in text
    assert "590" in head  # 최신 테스트 수 (업데이트 기본 저장소·랜딩 다운로드 가드 2개 추가)
    assert "M5-1" in head and "M5-2" in head and "M5-3" in head and "40개" in head and "29종" in head and "120개" in head
    assert "M4-5" in head and "M4-6" in head and "M4-7" in head and "M4-9" in head and "M4-10" in head and "M4-11" in head and "M4-12" in head and "M4-13" in head and "M4-14" in head and "M4-15" in head and "119" in head

def test_m43_bundled_support_file_readable_via_skills_path(tmp_path, fake_llm):
    """시드된 동봉 파일을 에이전트가 fs_read("skills/github/templates/bug-report.md")로 읽을 수 있다."""
    from fastapi.testclient import TestClient
    from broccoli.api.app import create_app
    from m37_helpers import new_session, plan, post_message, setup_provider, wait_run

    s = _seeded_settings(tmp_path)
    auth = {"Authorization": f"Bearer {TEST_TOKEN}"}
    with TestClient(create_app(s), base_url="http://127.0.0.1") as client:
        setup_provider(client, auth, fake_llm)
        fake_llm.script = [
            plan("tool", tool="fs_read", args={"path": "skills/github/templates/bug-report.md"}),
            plan("respond", text="템플릿을 읽었어요."),
        ]
        sid = new_session(client, auth)
        r = post_message(client, auth, sid, content="깃허브 버그 리포트 템플릿 읽어줘")
        assert r.status_code == 200, r.text
        run_id = r.json()["run_id"]
        st = wait_run(client, auth, run_id)
        assert st["status"] == "completed", st
        assert st["summary"]["steps"] == 1 and st["summary"]["by_tool"] == {"fs_read": 1} and st["summary"]["failures"] == 0
        evs = client.get(f"/api/sessions/{sid}/tool-steps", headers=auth).json()["runs"][0]["events"]
        assert evs[0]["tool"] == "fs_read" and evs[0]["ok"] is True
        assert "bug-report.md" in evs[0]["summary"]

