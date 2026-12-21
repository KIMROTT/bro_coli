"""v0.7.0 파트 A1+A2 — 도구 그룹 지연 로딩(tool_load) · 스킬 인덱스 온디맨드 검색(skill_search)."""

from __future__ import annotations

import json

import pytest

from broccoli.config import Settings
from broccoli.core import policy, prompts, runner, skills, soul
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.llm.base import SYSTEM_DYNAMIC_MARKER
from broccoli.tools import (
    TOOL_GROUPS, ToolContext, ToolError, get_tool, group_catalog_text, group_index_text,
    infer_tool_groups, tool_catalog_text, tool_group_of, validate_args,
)

from m37_helpers import new_session, plan, post_message, setup_provider, wait_run

GREETING = "안녕! mcp가 뭔지 궁금해"


def _seeded_settings(tmp_path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli-seed", host="127.0.0.1", port=8765,
                 token="test-launch-token-1234567890", reflection_enabled=False,
                 scheduler_enabled=False, seed_builtin_skills=True)
    init_db(s.db_path)
    conn = connect(s.db_path)
    try:
        skills.bootstrap(s, conn)
    finally:
        conn.close()
    return s


def _run_like_prompt(settings: Settings, conn, goal: str, *, run_id: str = "") -> dict:
    """runner 와 같은 방식으로 시스템 프롬프트를 만든다(스킬/도구 카탈로그는 정적에 넣지 않는다)."""
    cfg = runner._config(conn, settings)
    tools = runner.available_tools(cfg)
    loaded = runner.loaded_tool_groups(conn, run_id, goal)
    system = prompts.build_system_prompt(
        soul=soul.read_soul(settings), memory_summary="",
        now="2026-12-19 10:00", hostname="PC", model="custom/fake/model-a",
        allowed_roots="(미설정 — 사용자 홈 폴더)", approval_mode=cfg["mode"], goal=goal,
        steps_summary="(아직 없음)", remaining_steps=30,
        tool_schemas=runner.static_tool_schemas(cfg), group_index=group_index_text(),
        loaded_tool_schemas=group_catalog_text(loaded, tools=tools),
        kb_enabled=False, kb_context="", conversation_summary="", guidance=cfg["guidance"],
        folder_rules="", extra_notes="", related_skills=skills.related_skills(conn, settings, goal=goal, limit=4),
        has_images=False, goal_note="", known_paths="",
    )
    static, dynamic = system.split(SYSTEM_DYNAMIC_MARKER, 1)
    return {"system": system, "static": static, "dynamic": dynamic, "loaded": loaded,
            "exposed": [t.name for t in runner.exposed_tools(cfg, goal, conn, run_id)], "cfg": cfg}


# ── A1: 지연 로딩 · 프롬프트 크기 ───────────────────────────────────────────
def test_v070_greeting_prompt_shrinks_static_prefix_by_half_and_exposes_only_meta(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        out = _run_like_prompt(s, conn, GREETING)
        static = out["static"]
        # v0.6.4 실측 기준: 안녕! mcp가 뭔지 궁금해 → 정적 12,931자(전체 도구 5,040 + 스킬 2,288)
        # v0.7.1: 단순 텍스트 요청·내부 도구 이름 규칙 2줄(+약 205자)이 더해져 절반+여유까지 허용
        assert len(static) < 12931 / 2 + 220, f"정적 프롬프트 {len(static)}자 — 목표 6,685자 미만"
        assert out["loaded"] == []
        assert out["exposed"] == ["skill_search", "tool_load"]
        # 정적: 메타 도구만 + 고정 그룹 목록. 그룹 도구 카탈로그/스킬 카탈로그 없음
        assert "- tool_load(" in static and "- skill_search(" in static
        assert "도구 그룹 (필요한 그룹만" in static
        assert "- fs_list(" not in static and "- browser_open(" not in static
        assert "[사용 가능한 스킬]" not in out["system"]
        assert "[스킬 검색:" not in out["system"]
        # 동적 꼬리에도 일반 질문이면 로딩된 그룹 도구가 없다
        assert "## 불러온 도구 목록" not in out["dynamic"]
        assert "- fs_list(" not in out["system"] and "- browser_open(" not in out["system"]
        # 도구 전체 목록(실행용)은 그대로 32종 이상 유지(호환)
        assert len(runner.available_tools(out["cfg"])) >= 32
    finally:
        conn.close()


def test_v070_tool_groups_hints_and_static_prefix_independent_of_goal_and_loaded_groups():
    for group in TOOL_GROUPS:
        assert group["id"] and group["label"] and group["description"]
        assert group["keywords"] and isinstance(group["keywords"], tuple)
    assert infer_tool_groups(GREETING) == []
    assert infer_tool_groups("파일 목록 보여줘") == ["fs"]
    assert "browser" in infer_tool_groups("브라우저로 네이버 로그인해줘")
    for hint in ("메일 확인해줘", "본인인증 하자", "간편인증으로 로그인", "공동인증서로 로그인",
                 "정부24 신청", "홈택스 들어가서 확인", "위택스 접속", "네이버 로그인 해줘"):
        assert "browser" in infer_tool_groups(hint), hint
    assert "hwpx" in infer_tool_groups("이 hwpx 양식 좀 채워줘")
    assert tool_group_of("fs_list") == "fs" and tool_group_of("browser_open") == "browser"
    assert tool_group_of("tool_load") is None and tool_group_of("skill_search") is None
    assert group_catalog_text([]) == ""
    fs_cat = group_catalog_text(["fs"])
    assert "- fs_list(" in fs_cat and "- fs_read(" in fs_cat and "- browser_open(" not in fs_cat

    base = dict(tool_schemas=tool_catalog_text([get_tool("tool_load"), get_tool("skill_search")]),
                group_index=group_index_text(), soul="성격", memory_summary="")
    a = prompts.build_system_prompt(goal="파일 목록 정리해줘", loaded_tool_schemas=group_catalog_text(["fs"]), **base)
    b = prompts.build_system_prompt(goal="브라우저로 로그인해줘",
                                    loaded_tool_schemas=group_catalog_text(["browser"]), **base)
    static_a, dyn_a = a.split(SYSTEM_DYNAMIC_MARKER, 1)
    static_b, dyn_b = b.split(SYSTEM_DYNAMIC_MARKER, 1)
    assert static_a == static_b, "목표·로딩 그룹이 달라도 정적 프리픽스는 바이트 단위로 같아야 한다"
    assert "## 사용 가능한 스킬" in static_a and "## 도구 목록" in static_a
    assert "[사용 가능한 스킬]" not in static_a
    # 로딩된 그룹 카탈로그는 동적 꼬리(조건부 규칙 가까이)에 들어간다
    assert "## 불러온 도구 목록" in dyn_a and "- fs_list(" in dyn_a and "- browser_open(" not in dyn_a
    assert "## 불러온 도구 목록" in dyn_b and "- browser_open(" in dyn_b and "- fs_list(" not in dyn_b
    assert "## 한글(.hwpx) 문서 규칙" not in static_a


def test_v070_goal_hint_loads_group_tools_in_dynamic_tail_only(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        fs_out = _run_like_prompt(s, conn, "파일 목록 보여줘")
        assert "fs" in fs_out["loaded"]
        assert "- fs_list(" not in fs_out["static"] and "- fs_list(" in fs_out["dynamic"]
        assert "fs_list" in fs_out["exposed"] and "browser_open" not in fs_out["exposed"]

        br_out = _run_like_prompt(s, conn, "브라우저로 네이버 로그인해줘")
        assert "browser" in br_out["loaded"]
        assert "- browser_open(" not in br_out["static"] and "- browser_open(" in br_out["dynamic"]
        assert "browser_open" in br_out["exposed"]

        # 서로 다른 목표/로딩 그룹이어도 정적 프리픽스는 같다
        assert fs_out["static"] == br_out["static"]
    finally:
        conn.close()


def test_v070_loaded_groups_inferred_from_prior_tool_load_and_direct_calls(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        sess = repo.create_session(conn, "그룹 추론")
        run = repo.create_run(conn, sess["id"], GREETING)
        rid = run["id"]
        cfg = runner._config(conn, s)
        assert runner.loaded_tool_groups(conn, rid, GREETING) == []
        repo.add_tool_call(conn, rid, 0, "tool_load", {"group": "sessions"}, "h1", status="succeeded")
        call = repo.list_tool_calls(conn, rid)[-1]
        repo.update_tool_call(conn, call["id"], output_json=json.dumps({"loaded_groups": ["sessions"]}))
        assert "sessions" in runner.loaded_tool_groups(conn, rid, GREETING)
        out = _run_like_prompt(s, conn, GREETING, run_id=rid)
        assert "- session_search(" not in out["static"] and "- session_search(" in out["dynamic"]
        assert "session_search" in out["exposed"]
        # 직접 호출한 도구의 그룹도 다음 프롬프트에 로딩된다
        run2 = repo.create_run(conn, sess["id"], GREETING)
        repo.add_tool_call(conn, run2["id"], 0, "fs_list", {"path": "."}, "h2", status="succeeded")
        assert "fs" in runner.loaded_tool_groups(conn, run2["id"], GREETING)
        assert "fs_list" in [t.name for t in runner.exposed_tools(cfg, GREETING, conn, run2["id"])]
    finally:
        conn.close()


def test_v070_meta_tools_are_read_only_and_validated():
    for name in ("tool_load", "skill_search"):
        assert name in policy.READ_TOOLS
        assert get_tool(name).side_effect == "read"
        verdict, _reason = policy.check(name, {"group": "fs"} if name == "tool_load" else {"query": "hwpx"},
                                        mode="readonly")
        assert verdict == policy.VERDICT_ALLOW
    assert validate_args(get_tool("skill_search"), {}) == ["필수 인자 'query' 가 없습니다."]
    assert validate_args(get_tool("skill_search"), {"query": "hwpx"}) == []
    assert validate_args(get_tool("tool_load"), {}) == []
    assert validate_args(get_tool("tool_load"), {"group": "fs", "bogus": 1})


def test_v070_tool_load_handler_groups_query_and_recovery():
    handler = get_tool("tool_load").handler
    ctx = ToolContext()
    listed = handler({}, ctx)
    assert {g["id"] for g in listed["available_groups"]} == {g["id"] for g in TOOL_GROUPS}
    assert "tool_load(group=" in listed["catalog"]
    loaded = handler({"group": "fs"}, ctx)
    assert loaded["loaded_groups"] == ["fs"]
    assert "- fs_list(" in loaded["catalog"] and "- browser_open(" not in loaded["catalog"]
    assert handler({"group": "파일"}, ctx)["loaded_groups"] == ["fs"]
    by_query = handler({"query": "한글 문서"}, ctx)
    assert "hwpx" in by_query["loaded_groups"]
    assert "- hwpx_read(" in by_query["catalog"]
    by_tool = handler({"query": "browser_open"}, ctx)
    assert "browser" in by_tool["loaded_groups"]
    none = handler({"query": "zzz없는그룹zzz"}, ctx)
    assert none["loaded_groups"] == [] and "fs" in none["message"]
    with pytest.raises(ToolError) as excinfo:
        handler({"group": "nope"}, ctx)
    assert "tool_load(group=" in excinfo.value.message and "fs(파일)" in excinfo.value.message


# ── A2: 스킬 인덱스 온디맨드 ────────────────────────────────────────────────
def test_v070_skill_search_returns_hwpx_docs_friendly_zero_and_new_skills(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        res = skills.skill_search(conn, s, "hwpx")
        assert res["count"] >= 1 and "hwpx-docs" in res["slugs"]
        assert "- hwpx-docs — " in res["text"]
        assert 'fs_read("skills/<슬러그>.md")' in res["text"]
        # 일반 질문과 무관한 검색은 빈 결과 + skills/ 직접 읽기 안내
        assert skills.related_skills(conn, s, goal=GREETING) == ""
        zero = skills.skill_search(conn, s, "zzz완전없는검색어qq")
        assert zero["count"] == 0 and zero["slugs"] == []
        assert "skills/" in zero["text"] and "찾지 못했" in zero["text"]
        # skills/ 에 나중에 추가된 스킬도 매 호출 스캔으로 바로 검색된다
        skills.create_skill(s, conn, name="새 자동화", description="새 자동화를 돌릴 때 쓴다",
                            triggers=["새자동화"], body="## 절차\n1. 실행")
        found = skills.skill_search(conn, s, "새자동화")
        assert "새-자동화" in found["slugs"]
        # 도구 핸들러 경유(설정+연결)도 같은 결과
        handler = get_tool("skill_search").handler
        out = handler({"query": "hwpx", "limit": 3}, ToolContext(settings=s, conn=conn))
        assert out["count"] >= 1 and "hwpx-docs" in out["slugs"]
        assert "hwpx-docs" in out["catalog"] and "fs_read" in out["hint"]
        out0 = handler({"query": "zzz완전없는검색어qq"}, ToolContext(settings=s, conn=conn))
        assert out0["count"] == 0 and "skills/" in out0["catalog"]
    finally:
        conn.close()


def test_v070_general_prompt_has_no_skill_catalog_and_ignores_skills_index_arg(tmp_path):
    s = _seeded_settings(tmp_path)
    conn = connect(s.db_path)
    try:
        index = skills.skills_index(conn, s, goal=GREETING)
        assert "[사용 가능한 스킬]" in index  # 기존 API/테스트용 함수는 유지
        p = prompts.build_system_prompt(goal=GREETING, skills_index=index, tool_schemas="fs_list: 목록")
        assert "[사용 가능한 스킬]" not in p
        assert "hwpx-docs" not in p
        assert "skill_search" in p and "## 사용 가능한 스킬" in p and "fs_read(\"skills/<슬러그>.md\")" in p
        assert skills.related_skills(conn, s, goal=GREETING, limit=4) == ""
    finally:
        conn.close()


# ── 실행기 통합 ─────────────────────────────────────────────────────────────
def _calls(fake_llm):
    return [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def test_v070_runner_tool_load_then_fs_list_executes(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("파일 내용", encoding="utf-8")
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        plan("tool", tool="tool_load", args={"group": "fs"}, thought="파일 도구 불러오기"),
        plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록 보기"),
        plan("respond", text="확인했어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content=GREETING)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st

    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
    finally:
        conn.close()
    assert [(c["tool"], c["status"]) for c in calls] == [("tool_load", "succeeded"), ("fs_list", "succeeded")]
    # 첫 프롬프트(정적)에는 fs_list 스키마가 없고 메타 도구만 있다
    first_system = _calls(fake_llm)[0]["messages"][0]["content"]
    assert "- tool_load(" in first_system and "- skill_search(" in first_system
    assert "- fs_list(" not in first_system
    assert "[사용 가능한 스킬]" not in first_system
    # tool_load 결과(관찰)에 fs 그룹 카탈로그가 들어가 다음 스텝이 바로 쓸 수 있다
    first_obs = _calls(fake_llm)[1]["messages"]
    tool_result_msgs = [m["content"] for m in first_obs if m.get("role") == "user"
                        and isinstance(m.get("content"), str) and m["content"].startswith("[도구 결과]")]
    assert tool_result_msgs and "- fs_list(" in tool_result_msgs[-1]


def test_v070_runner_direct_call_without_tool_load_still_executes(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "direct.txt").write_text("직접 호출", encoding="utf-8")
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        plan("tool", tool="fs_list", args={"path": str(work)}, thought="바로 호출"),
        plan("respond", text="확인했어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content=GREETING)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
    finally:
        conn.close()
    assert [(c["tool"], c["status"]) for c in calls] == [("fs_list", "succeeded")]
    first_system = _calls(fake_llm)[0]["messages"][0]["content"]
    assert "- fs_list(" not in first_system  # 일반 질문에는 미리 깔지 않지만 직접 호출은 성공한다


def test_v070_runner_unknown_tool_gives_recovery_hint(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        plan("tool", tool="fs_listt", args={}, thought="이름 실수"),
        plan("tool", tool="tool_load", args={"group": "fs"}, thought="안내대로 복구"),
        plan("tool", tool="fs_list", args={"path": str(work)}, thought="다시 호출"),
        plan("respond", text="회복했어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content=GREETING)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st
    conn = connect(settings.db_path)
    try:
        rows = conn.execute("SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,)).fetchall()
        calls = repo.list_tool_calls(conn, run_id)
    finally:
        conn.close()
    obs = rows[0]["observation"] or ""
    assert "fs_listt" in obs and "라는 도구는 없습니다" in obs
    assert 'tool_load(group="<id>")' in obs and "fs(파일)" in obs and "browser(브라우저)" in obs
    assert [c["tool"] for c in calls] == ["tool_load", "fs_list"]
    assert all(c["status"] == "succeeded" for c in calls)


def test_v070_runner_skill_search_then_fs_read_succeeds(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    conn = connect(settings.db_path)
    try:
        skills.create_skill(settings, conn, name="메모 저장", description="메모를 파일로 저장할 때 쓴다",
                            triggers=["메모", "저장"],
                            body="## 절차\n1. MEMO-BODY-MARKER 를 남긴다.")
    finally:
        conn.close()
    fake_llm.script = [
        plan("tool", tool="skill_search", args={"query": "메모"}, thought="스킬 검색"),
        plan("tool", tool="fs_read", args={"path": "skills/메모-저장.md"}, thought="스킬 본문 읽기"),
        plan("respond", text="절차를 따랐어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content=GREETING)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
    finally:
        conn.close()
    assert [(c["tool"], c["status"]) for c in calls] == [("skill_search", "succeeded"), ("fs_read", "succeeded")]
    assert "메모-저장" in json.dumps(calls[0].get("output"), ensure_ascii=False)
    assert "MEMO-BODY-MARKER" in json.dumps(calls[1].get("output"), ensure_ascii=False)
    first_system = _calls(fake_llm)[0]["messages"][0]["content"]
    assert "[사용 가능한 스킬]" not in first_system and "메모-저장 —" not in first_system
    assert "skill_search" in first_system
