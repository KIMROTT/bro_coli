"""스킬 — 슬러그·frontmatter 왕복·CRUD·토글·삭제(.trash)·인덱스 주입 (§6)."""

from __future__ import annotations

from broccoli.core import skills
from broccoli.db.connection import connect

SAMPLE = """---
name: 파이썬 설치 확인
description: 이 PC에 파이썬이 설치돼 있는지 확인할 때 사용
triggers: ["파이썬", "python", "버전"]
version: 2
enabled: true
created: 2026-12-15
updated: 2026-12-15
use_count: 3
source: auto
---

## 언제 쓰나
"파이썬 깔려 있어?"라고 물을 때.

## 절차
1. `shell_exec("python --version")` 실행.
"""


def test_slugify_keeps_korean_and_dedupes():
    assert skills.slugify("파이썬 설치 확인") == "파이썬-설치-확인"
    assert skills.slugify("  폴더에서 큰 파일 찾아 목록 만들기!! ") == "폴더에서-큰-파일-찾아-목록-만들기"
    assert skills.slugify("네이버 검색 API 사용법") == "네이버-검색-api-사용법"
    assert skills.slugify("a/b:c*d?") == "a-b-c-d"
    assert skills.slugify("   ") == "skill"


def test_parse_and_render_roundtrip():
    meta, body = skills.parse_skill_text(SAMPLE)
    assert meta["name"] == "파이썬 설치 확인" and meta["version"] == 2 and meta["enabled"] is True
    assert meta["triggers"] == ["파이썬", "python", "버전"] and meta["source"] == "auto" and meta["use_count"] == 3
    assert body.startswith("## 언제 쓰나") and "shell_exec" in body
    rendered = skills.render_skill_text({**meta, "slug": "x"}, body)
    meta2, body2 = skills.parse_skill_text(rendered)
    for key in ("name", "description", "triggers", "version", "enabled", "created", "updated", "use_count", "source"):
        assert meta2[key] == meta[key], key
    assert body2.strip() == body.strip()
    # frontmatter 없는 파일도 읽힌다
    plain_meta, plain_body = skills.parse_skill_text("# 제목\n그냥 메모")
    assert plain_meta == {} and plain_body.startswith("# 제목")


def test_create_read_update_toggle_delete_trash(settings):
    conn = connect(settings.db_path)
    try:
        created = skills.create_skill(settings, conn, name="파이썬 설치 확인",
                                      description="이 PC에 파이썬이 설치돼 있는지 확인할 때 사용",
                                      body="## 언제 쓰나\n파이썬 버전을 물을 때.\n\n## 절차\n1. shell_exec(\"python --version\")",
                                      triggers=["파이썬", "버전"])
        slug = created["slug"]
        assert slug == "파이썬-설치-확인" and created["version"] == 1 and created["source"] == "user"
        assert created["enabled"] is True and created["use_count"] == 0
        assert (settings.data_dir / "skills" / f"{slug}.md").exists()
        row = conn.execute("SELECT * FROM skills WHERE slug = ?", (slug,)).fetchone()
        assert row["name"] == "파이썬 설치 확인" and row["enabled"] == 1

        # 같은 이름으로 또 만들면 슬러그 -2
        second = skills.create_skill(settings, conn, name="파이썬 설치 확인", description="다른 설명", body="## 절차\n1. 뭔가")
        assert second["slug"] == "파이썬-설치-확인-2"

        # 규칙 위반
        for kwargs in ({"name": "", "description": "d", "body": "b"}, {"name": "n", "description": "", "body": "b"},
                       {"name": "n", "description": "d", "body": ""}, {"name": "n", "description": "d", "body": "가" * 7001}):
            try:
                skills.create_skill(settings, conn, **kwargs)
                raise AssertionError("SkillError 가 나야 합니다")
            except skills.SkillError:
                pass

        # 수정 → version +1, updated 갱신
        updated = skills.update_skill(settings, conn, slug, body="## 언제 쓰나\n버전을 확인할 때.\n\n## 절차\n1. shell_exec(\"py --version\")")
        assert updated["version"] == 2 and "py --version" in updated["body"]
        same = skills.update_skill(settings, conn, slug, body=updated["body"])
        assert same["version"] == 2  # 내용이 그대로면 version 유지
        renamed = skills.update_skill(settings, conn, slug, name="파이썬 버전 확인", description="파이썬 버전을 확인할 때")
        assert renamed["name"] == "파이썬 버전 확인" and renamed["version"] == 3

        # 끄기(PATCH 성격) → version 유지
        off = skills.set_enabled(settings, conn, slug, False)
        assert off["enabled"] is False and off["version"] == 3
        index = skills.skills_index(conn, settings)
        assert f"- {slug} — " not in index
        assert "- 파이썬-설치-확인-2 — " in index  # 켜져 있는 다른 스킬은 남습니다

        on = skills.set_enabled(settings, conn, slug, True)
        assert on["enabled"] is True and f"- {slug} — " in skills.skills_index(conn, settings)

        used = skills.mark_skill_used(settings, conn, slug)
        assert used == 1 and skills.read_skill(settings, slug, conn)["use_count"] == 1

        # 삭제 → .trash 로 이동, DB 행 제거
        gone = skills.delete_skill(settings, conn, slug)
        assert gone["slug"] == slug and "trash" in gone["trashed_to"]
        assert not (settings.data_dir / "skills" / f"{slug}.md").exists()
        assert (settings.data_dir / "skills" / ".trash").glob(f"*_{slug}.md")
        assert skills.read_skill(settings, slug, conn) is None
        assert conn.execute("SELECT COUNT(*) AS n FROM skills WHERE slug = ?", (slug,)).fetchone()["n"] == 0
        assert skills.delete_skill(settings, conn, slug) is None
    finally:
        conn.close()


def test_scan_picks_up_files_dropped_by_user_and_removes_missing(settings):
    conn = connect(settings.db_path)
    try:
        folder = skills.skills_dir(settings)
        (folder / "검색-API-사용법.md").write_text(SAMPLE.replace("파이썬 설치 확인", "검색 API 사용법"), encoding="utf-8")
        found = skills.scan_skills(settings, conn)
        assert [m["slug"] for m in found] == ["검색-API-사용법"]
        assert conn.execute("SELECT COUNT(*) AS n FROM skills").fetchone()["n"] == 1
        (folder / "검색-API-사용법.md").unlink()
        assert skills.scan_skills(settings, conn) == []
        assert conn.execute("SELECT COUNT(*) AS n FROM skills").fetchone()["n"] == 0
        # .trash 안의 파일은 목록에 나오지 않는다
        (folder / ".trash").mkdir(exist_ok=True)
        (folder / ".trash" / "old.md").write_text(SAMPLE, encoding="utf-8")
        assert skills.list_skills(settings, conn) == []
    finally:
        conn.close()


def test_index_limits_20_and_fixed_order(settings):
    conn = connect(settings.db_path)
    try:
        for i in range(65):
            skills.create_skill(settings, conn, name=f"스킬 {i:02d}", description=f"설명 {i}", body="## 절차\n1. 실행")
        target = skills.read_skill(settings, "스킬-44")
        skills.mark_skill_used(settings, conn, "스킬-44", delta=5)
        index = skills.skills_index(conn, settings)
        lines = [l for l in index.splitlines() if l.startswith("- ")]
        assert len(lines) == 20   # v0.6.2 T1: 상한 60 → 20
        # v0.6.4: 사용 횟수와 무관한 고정 순서(이름순) — 프롬프트 프리픽스 캐시 유지
        assert lines[0].startswith("- 스킬-00 — ")
        skills.mark_skill_used(settings, conn, "스킬-44", delta=5)
        again = [l for l in skills.skills_index(conn, settings).splitlines() if l.startswith("- ")]
        assert again == lines
        assert "fs_read(path)" in index and "skills/<슬러그>.md" in index
        assert target["slug"] == "스킬-44"
    finally:
        conn.close()


def test_is_duplicate_detection(settings):
    conn = connect(settings.db_path)
    try:
        skills.create_skill(settings, conn, name="바탕화면 정리 메모", description="바탕화면 파일을 보고 메모 파일로 저장할 때",
                            body="## 절차\n1. fs_list\n2. fs_write")
        assert skills.is_duplicate(settings, name="바탕화면 정리 메모", description="아무 설명") is True
        assert skills.is_duplicate(settings, name="바탕화면 정리 메모 2", description="바탕화면 파일을 보고 메모 파일로 저장할 때") is True
        assert skills.is_duplicate(settings, name="완전 다른 일", description="날씨를 알려줄 때", tool_names=["fs_list", "fs_write"]) is False
        assert skills.is_duplicate(settings, name="바탕화면 보기", description="바탕화면 목록을 볼 때", tool_names=["fs_list", "fs_write"]) is False
    finally:
        conn.close()


def test_skills_api_flow(client, auth):
    r = client.get("/api/skills", headers=auth)
    assert r.status_code == 200 and r.json() == {"skills": [], "count": 0}

    r = client.post("/api/skills", headers=auth, json={
        "name": "메모 저장", "description": "메모를 파일로 저장할 때", "triggers": ["메모", "저장"],
        "body": "## 언제 쓰나\n메모를 남길 때.\n\n## 절차\n1. fs_write"})
    assert r.status_code == 201
    slug = r.json()["skill"]["slug"]
    assert slug == "메모-저장"

    r = client.post("/api/skills", headers=auth, json={"name": "", "description": "d", "body": "b"})
    assert r.status_code == 422

    listed = client.get("/api/skills?sort=name", headers=auth).json()
    assert listed["count"] == 1 and listed["skills"][0]["slug"] == slug
    assert "body" not in listed["skills"][0]  # 목록은 메타만
    assert client.get("/api/skills?sort=bogus", headers=auth).status_code == 422

    got = client.get(f"/api/skills/{slug}", headers=auth).json()
    assert got["name"] == "메모 저장" and "fs_write" in got["body"] and got["text"].startswith("---")
    assert client.get("/api/skills/없는스킬", headers=auth).status_code == 404
    assert client.get("/api/skills/..%2Fsecret", headers=auth).status_code in (404, 422)

    r = client.put(f"/api/skills/{slug}", headers=auth, json={"body": "## 절차\n1. fs_write\n2. 확인"})
    assert r.status_code == 200 and r.json()["skill"]["version"] == 2

    r = client.patch(f"/api/skills/{slug}", headers=auth, json={"enabled": False})
    assert r.status_code == 200 and r.json()["enabled"] is False
    assert client.patch(f"/api/skills/{slug}", headers=auth, json={"enabled": "yes"}).status_code == 422

    r = client.delete(f"/api/skills/{slug}", headers=auth)
    assert r.status_code == 200 and "trash" in r.json()["trashed_to"]
    assert client.get(f"/api/skills/{slug}", headers=auth).status_code == 404
    assert client.delete(f"/api/skills/{slug}", headers=auth).status_code == 404


# ── 버전 기록·되돌리기 (M2-4A) ─────────────────────────────
def test_skill_versions_are_recorded_trimmed_and_restorable(settings):
    conn = connect(settings.db_path)
    try:
        created = skills.create_skill(settings, conn, name="메모 정리", description="메모를 정리할 때 쓴다", body="## 절차\n1. 첫 판")
        slug = created["slug"]
        v1 = skills.list_versions(settings, conn, slug)
        assert [v["version"] for v in v1] == [1] and "첫 판" in v1[0]["body"]

        updated = skills.update_skill(settings, conn, slug, body="## 절차\n1. 둘째 판")
        assert updated["version"] == 2
        versions = skills.list_versions(settings, conn, slug)
        assert [v["version"] for v in versions] == [2, 1]
        assert "둘째 판" in versions[0]["body"] and "첫 판" in versions[1]["body"]

        # 켜기/끄기·사용 횟수는 버전을 만들지 않는다
        skills.set_enabled(settings, conn, slug, False)
        skills.set_enabled(settings, conn, slug, True)
        skills.mark_skill_used(settings, conn, slug)
        assert [v["version"] for v in skills.list_versions(settings, conn, slug)] == [2, 1]

        # 되돌리기 → 내용은 v1, 버전 번호는 +1(새 버전으로 기록)
        rolled = skills.rollback_skill(settings, conn, slug, 1)
        assert rolled["version"] == 3 and "첫 판" in rolled["body"] and "둘째 판" not in rolled["body"]
        assert [v["version"] for v in skills.list_versions(settings, conn, slug)] == [3, 2, 1]
        # 같은 내용으로 다시 되돌리면 변화 없음
        same = skills.rollback_skill(settings, conn, slug, 1)
        assert same["version"] == 3
        assert skills.rollback_skill(settings, conn, slug, 99) is None

        # 최근 10개만 보관
        for i in range(12):
            skills.update_skill(settings, conn, slug, body=f"## 절차\n1. 판 {i}")
        kept = skills.list_versions(settings, conn, slug)
        assert len(kept) == skills.MAX_VERSIONS == 10
        assert kept[0]["version"] == rolled["version"] + 12  # 가장 최신이 맨 위
        assert min(v["version"] for v in kept) > 1
    finally:
        conn.close()


def test_skill_versions_api(client, auth):
    created = client.post("/api/skills", headers=auth, json={
        "name": "예산 메모", "description": "예산 메모를 남길 때 쓴다", "body": "## 절차\n1. 저장"}).json()["skill"]
    slug = created["slug"]
    assert client.put(f"/api/skills/{slug}", headers=auth, json={"body": "## 절차\n1. 저장\n2. 확인"}).status_code == 200

    res = client.get(f"/api/skills/{slug}/versions", headers=auth)
    assert res.status_code == 200
    data = res.json()
    assert data["current_version"] == 2 and [v["version"] for v in data["versions"]] == [2, 1]
    assert client.get("/api/skills/없는슬러그/versions", headers=auth).status_code == 404
    assert client.get(f"/api/skills/{slug}/versions").status_code == 401

    bad = client.post(f"/api/skills/{slug}/rollback", headers=auth, json={"version": "abc"})
    assert bad.status_code == 422
    missing = client.post(f"/api/skills/{slug}/rollback", headers=auth, json={"version": 77})
    assert missing.status_code == 404
    ok = client.post(f"/api/skills/{slug}/rollback", headers=auth, json={"version": 1})
    assert ok.status_code == 200
    body = ok.json()
    assert body["changed"] is True and body["skill"]["version"] == 3 and "2. 확인" not in body["skill"]["body"]
    assert client.post("/api/skills/없는슬러그/rollback", headers=auth, json={"version": 1}).status_code == 404
