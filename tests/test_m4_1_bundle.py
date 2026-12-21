"""M4-1: 브로콜리 기본 스킬 번들(v0.7.0에서 43개·v8) — 무결성·시드 3분기·되돌리기·큐레이터 제외·API·UI 가드."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from broccoli.api.app import create_app
from broccoli.config import Settings
from broccoli.core import curator, skills
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from conftest import TEST_TOKEN

EXCLUDED = {"apple-notes", "apple-reminders", "findmy", "imessage", "xurl"}


def _seeded_settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli-builtin", host="127.0.0.1", port=8765, token=TEST_TOKEN,
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=True)
    init_db(s.db_path)
    return s


def test_bundled_manifest_and_files_integrity():
    manifest = skills.bundled_manifest()
    entries = manifest["skills"]
    assert manifest["bundle_version"] == 8 and manifest["count"] == len(entries) == 43
    slugs = [e["slug"] for e in entries]
    assert len(set(slugs)) == 43
    assert not (set(slugs) & EXCLUDED)
    assert {"github", "pdf", "humanizer", "systematic-debugging", "folder-organizer", "hwpx-docs", "expense-report", "korean-site-auth", "korean-business-tone"} <= set(slugs)
    assert "hermes-agent" not in set(slugs)
    for entry in entries:
        path = skills.bundled_dir() / f"{entry['slug']}.md"
        assert path.exists(), entry["slug"]
        text = path.read_text(encoding="utf-8")
        meta, body = skills.parse_skill_text(text)
        assert meta["source"] == "builtin", entry["slug"]
        assert meta["name"] and meta["description"] and isinstance(meta["triggers"], list)
        assert len(body) <= skills.BODY_MAX, (entry["slug"], len(body))
        assert len(text.encode("utf-8")) <= skills.SKILL_MAX_BYTES, entry["slug"]
        assert "## 준비물" in body and "## 브로콜리 도구 이름" in body
        assert "fs_read" in body
        if entry["slug"] == "hwpx-docs":
            assert "hwpx_fill" in body and "hwpx_check" in body  # M5-3 한글 문서 전용 스킬
        else:
            assert "shell_exec" in body
        assert entry["chars"] == len(body) or entry["bytes"] <= skills.SKILL_MAX_BYTES


def test_seed_copies_43_builtin_skills_and_indexes_them(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        skills.bootstrap(s, conn)
        rows = skills.list_skills(s, conn)
        builtin = [r for r in rows if r["source"] == "builtin"]
        assert len(builtin) == 43
        # v0.7.5: expense-report 는 좌우 2장 분리·[판독 불가] 가드레일 규칙으로 올려 version 4
        assert all(r["enabled"] and r["version"] == (4 if r["slug"] == "expense-report" else 1) for r in builtin)
        assert any(r["slug"] == "expense-report" and r["version"] == 4 for r in builtin)
        # DB 제약(source auto/user) 호환 — DB 행은 user 로 저장되지만 파일 메타는 builtin
        db_sources = {r["source"] for r in conn.execute("SELECT source FROM skills").fetchall()}
        assert db_sources <= {"auto", "user"}
        state = json.loads((skills.skills_dir(s) / skills.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
        assert len(state["installed"]) == 43 and state["bundle_version"] == 8

        # 카탈로그: v0.6.2 T1 상한 20 + 사용자 스킬이 앞에 온다 + v0.6.4 고정 순서(목표·사용 횟수로 흔들리지 않음)
        assert skills.SKILLS_INDEX_LIMIT == 20
        skills.create_skill(s, conn, name="내 스킬", description="내가 만든 스킬", body="## 절차\n1. 한다.", source="user")
        text = skills.skills_index(conn, s)
        lines = [ln for ln in text.splitlines() if ln.startswith("- ")]
        assert len(lines) == 20  # 기본 43 + 내 스킬 1 중 상위 20개
        assert lines[0].startswith("- 내-스킬 — 내 스킬")
        assert any("github" in ln for ln in lines[1:])
        # 목표 키워드가 달라도 카탈로그 순서는 그대로(프리픽스 캐시 유지)
        goal_text = skills.skills_index(conn, s, goal="github pull request review")
        goal_lines = [ln for ln in goal_text.splitlines() if ln.startswith("- ")]
        assert goal_lines == lines
        # 목표와 관련된 후보는 related_skills 로 따로 3~5줄(동적 꼬리)로 올린다
        related = skills.related_skills(conn, s, goal="github pull request review")
        rel_lines = [ln for ln in related.splitlines() if ln.startswith("- ")]
        assert "## 이번 요청과 관련된 스킬 후보" in related
        assert 1 <= len(rel_lines) <= 5 and "github" in rel_lines[0]
        # 두 번째 부트스트랩은 아무것도 다시 복사하지 않는다(멱등)
        assert skills.seed_bundled(s, conn)["copied"] == 0
    finally:
        conn.close()


def test_seed_preserves_user_edit_and_updates_untouched_on_new_bundle(tmp_path, monkeypatch):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        skills.seed_bundled(s, conn)
        # 사용자가 github 를 고치고, maps 는 그대로 둔다
        edited = skills.read_skill(s, "github", conn)
        skills.update_skill(s, conn, "github", body=edited["body"] + "\n## 내 메모\n- 직접 추가한 절차")
        # 새 번들 판(임시 폴더) — 두 파일 내용을 바꾼다
        new_dir = tmp_path / "bundle-v2"
        new_dir.mkdir()
        manifest = skills.bundled_manifest()
        for slug in ("github", "maps"):
            src = skills.bundled_dir() / f"{slug}.md"
            text = src.read_text(encoding="utf-8").replace("source: builtin", "source: builtin", 1) + "\n<!-- v2 -->\n"
            (new_dir / f"{slug}.md").write_text(text, encoding="utf-8")
        new_manifest = {"bundle_version": 4, "skills": [{"slug": "github"}, {"slug": "maps"}]}
        (new_dir / "bundled_manifest.json").write_text(json.dumps(new_manifest), encoding="utf-8")
        monkeypatch.setattr(skills, "BUNDLED_DIR", new_dir)

        res = skills.seed_bundled(s, conn)
        assert res["updated"] == 1 and res["kept_edited"] == 1
        assert "직접 추가한 절차" in (skills.skills_dir(s) / "github.md").read_text(encoding="utf-8")  # 편집본 보존
        assert "<!-- v2 -->" not in (skills.skills_dir(s) / "github.md").read_text(encoding="utf-8")
        assert "<!-- v2 -->" in (skills.skills_dir(s) / "maps.md").read_text(encoding="utf-8")      # 무수정 → 교체
    finally:
        conn.close()


def test_reset_builtin_restores_bundle_and_rejects_non_builtin(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        skills.seed_bundled(s, conn)
        original = (skills.bundled_dir() / "github.md").read_text(encoding="utf-8")
        skills.update_skill(s, conn, "github", description="내가 바꾼 설명")
        assert skills.read_skill(s, "github", conn)["description"] == "내가 바꾼 설명"
        restored = skills.reset_builtin(s, conn, "github")
        expected_desc = next(e["description"] for e in skills.bundled_manifest()["skills"] if e["slug"] == "github")
        assert restored["source"] == "builtin" and restored["description"] == expected_desc
        assert (skills.skills_dir(s) / "github.md").read_text(encoding="utf-8") == original

        mine = skills.create_skill(s, conn, name="내 스킬", description="직접 만든 스킬", body="## 절차\n1. 한다.")
        with pytest.raises(skills.SkillError):
            skills.reset_builtin(s, conn, mine["slug"])
        with pytest.raises(skills.SkillError):
            skills.reset_builtin(s, conn, "없는-기본-스킬")
    finally:
        conn.close()


def test_curator_skips_builtin_skills(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        skills.seed_bundled(s, conn)
        def age_file(path):
            out = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("created:"):
                    line = "created: 2020-01-01"
                elif line.startswith("updated:"):
                    line = "updated: 2020-01-01"
                out.append(line)
            path.write_text("\n".join(out) + "\n", encoding="utf-8")

        # 기본 스킬 파일 날짜를 아주 오래전으로 바꿔도 정리 대상이 되면 안 된다
        age_file(skills.skills_dir(s) / "github.md")
        mine = skills.create_skill(s, conn, name="오래된 내 스킬", description="정리 대상", body="## 절차\n1. 한다.")
        age_file(skills.skills_dir(s) / f"{mine['slug']}.md")
        res = curator.maybe_run(s, conn, force=True)
        assert res["ran"] is True
        assert "github" not in res["archived"] and "github" not in res["stale"]
        assert (skills.skills_dir(s) / "github.md").exists()
        assert mine["slug"] in res["archived"]
    finally:
        conn.close()


def test_api_builtin_flags_reset_and_delete_guard(tmp_path):
    s = _seeded_settings(tmp_path)
    auth = {"Authorization": f"Bearer {TEST_TOKEN}"}
    with TestClient(create_app(s), base_url="http://127.0.0.1") as client:
        listed = client.get("/api/skills", headers=auth).json()
        items = listed["skills"]
        assert listed["count"] == 43
        assert sum(1 for it in items if it["builtin"]) == 43
        assert all(it["source"] == "builtin" for it in items)

        one = client.get("/api/skills/github", headers=auth).json()
        assert one["source"] == "builtin"
        # 편집해도 source 는 builtin 유지
        upd = client.put("/api/skills/github", headers=auth, json={"description": "내 설명"})
        assert upd.status_code == 200 and upd.json()["skill"]["source"] == "builtin"
        # 기본 스킬 삭제 차단
        dele = client.delete("/api/skills/github", headers=auth)
        assert dele.status_code == 422 and "기본값으로 되돌리기" in dele.json()["error"]["message"]
        # 되돌리기
        res = client.post("/api/skills/github/reset", headers=auth, json={})
        assert res.status_code == 200
        expected_desc = next(e["description"] for e in skills.bundled_manifest()["skills"] if e["slug"] == "github")
        assert res.json()["skill"]["description"] == expected_desc
        # 기본 스킬이 아닌 것 → 422
        client.post("/api/skills", headers=auth, json={"name": "내 스킬", "description": "설명", "body": "## 절차\n1. 한다."})
        bad = client.post("/api/skills/내-스킬/reset", headers=auth, json={})
        assert bad.status_code == 422


def test_m41_ui_and_packaging_guards(client):
    js = client.get("/skills.js").text
    for needle in ["기본 스킬", "skill-builtin-section", "badge builtin", "기본값으로", "sk-reset", "/reset",
                   "source === \"builtin\"", "기본 스킬 (브로콜리 기본 번들"]:
        assert needle in js, needle
    style = client.get("/style.css").text
    for sel in [".skill-builtin-section", ".badge.builtin"]:
        assert sel in style, sel
    repo_root = Path(__file__).resolve().parents[1]
    spec = (repo_root / "packaging" / "broccoli.spec").read_text(encoding="utf-8")
    assert "skills_bundled" in spec
    assert (repo_root / "scripts" / "build_skills_bundle.py").exists()
