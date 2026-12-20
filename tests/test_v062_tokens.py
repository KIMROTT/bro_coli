"""v0.6.2 — 토큰 절감·프롬프트 캐시·usage 계측·기억 개인정보 필터 (T1~T6, S8, B8 backend)."""

from __future__ import annotations

import json
import time

import pytest

from broccoli.core import attachments, memory, prompts, reflection, runner, skills
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.llm.base import ProviderError, SYSTEM_DYNAMIC_MARKER
from broccoli.llm.openai_compat import OpenAICompatProvider
from broccoli.tools import all_tools, tool_catalog_text

from fakes.fake_llm import VALID_KEY
from m37_helpers import new_session, plan, post_message, setup_provider, upload, wait_run


# ── T1. 도구 카탈로그·스킬 인덱스·조건부 규칙 블록 ─────────────────────────────
def test_t1_tool_catalog_is_compact_but_keeps_required_args_types_and_enums():
    catalog = tool_catalog_text()
    assert len(catalog) < 13731 * 0.6, f"도구 카탈로그가 충분히 줄지 않았습니다: {len(catalog)}자"
    assert "입력 스키마:" not in catalog
    # 필수 인자 이름·타입·enum 은 유지
    assert "browser_fill_secret(site*:str, field*:enum(username|password))" in catalog
    assert "browser_open(url*:str" in catalog and "enum(auto|edge|chrome)" in catalog
    assert "fs_list(path:str)" in catalog
    assert "fs_read(path*:str" in catalog
    assert "fs_batch_move(moves*:arr, on_conflict:enum(rename|skip|fail))" in catalog
    for spec in all_tools():
        assert f"- {spec.name}(" in catalog


def test_t1_skills_index_goal_ranked_short_and_limited(settings):
    conn = connect(settings.db_path)
    try:
        for i in range(30):
            skills.create_skill(settings, conn, name=f"스킬 {i}", description=f"일반 작업 {i} 를 처리할 때 쓴다",
                                triggers=[f"trigger{i}"], body=f"## 절차\n1. 작업 {i}.")
        skills.create_skill(settings, conn, name="이메일 발송 정리", description="메일로 답장을 보낼 때 쓴다",
                            triggers=["이메일", "메일", "발송"], body="## 절차\n1. 메일을 보낸다.")
        text = skills.skills_index(conn, settings, goal="이메일 메일 발송 답장을 정리해줘")
        lines = [ln for ln in text.splitlines() if ln.startswith("- ")]
        assert len(lines) == skills.SKILLS_INDEX_LIMIT == 20
        # v0.6.4: 카탈로그는 목표·사용 횟수와 무관한 고정 순서(이름순)
        other = [ln for ln in skills.skills_index(conn, settings, goal="다른 목표").splitlines() if ln.startswith("- ")]
        assert other == lines
        # 목표 관련 후보는 related_skills 로 따로 3~5줄 — 이메일 스킬이 첫 줄, 트리거·짧은 설명 포함
        related = skills.related_skills(conn, settings, goal="이메일 메일 발송 답장을 정리해줘")
        rel_lines = [ln for ln in related.splitlines() if ln.startswith("- ")]
        assert 1 <= len(rel_lines) <= 5
        assert rel_lines[0].startswith("- 이메일-발송-정리 — 이메일 발송 정리:") and "(트리거: 이메일, 메일, 발송)" in rel_lines[0]
        assert skills.INDEX_DESC_LIMIT_DEFAULT == 36 and skills.INDEX_TRIGGERS_MAX == 3
        # 기본 정렬(goal 없음)도 상한 20, 관련 스킬이 없으면 빈 문자열
        assert len([ln for ln in skills.skills_index(conn, settings).splitlines() if ln.startswith("- ")]) == 20
        assert skills.related_skills(conn, settings, goal="") == ""
        assert skills.related_skills(conn, settings, goal="zzz 검색어없음") == ""
    finally:
        conn.close()


def test_t1_hard_rule_blocks_conditional_on_goal_or_tools():
    base = dict(tool_schemas=tool_catalog_text(), skills_index="- s1 — 스킬")
    plain = prompts.build_system_prompt(goal="안녕", **base)
    assert "## 지켜야 할 규칙 (변경 불가)" in plain
    assert "## 한글(.hwpx) 문서 규칙" not in plain and "hwpx_read로 구조" not in plain
    assert "## 브라우저 도구 규칙" not in plain and "browser_login_request로" not in plain

    hwp = prompts.build_system_prompt(goal="이 hwpx 양식 좀 채워줘", **base)
    assert "## 한글(.hwpx) 문서 규칙" in hwp and "## 브라우저 도구 규칙" not in hwp
    browser = prompts.build_system_prompt(goal="브라우저로 사이트에 로그인해줘", **base)
    assert "## 브라우저 도구 규칙" in browser and "## 한글(.hwpx) 문서 규칙" not in browser
    by_tool = prompts.build_system_prompt(goal="안녕", tool_names=["hwpx_read", "browser_open"], **base)
    assert "## 한글(.hwpx) 문서 규칙" in by_tool and "## 브라우저 도구 규칙" in by_tool
    # 기존 상수 호환(전체 규칙 문자열)
    assert "hwpx_read로 구조" in prompts.HARD_RULES and "browser_login_request로" in prompts.HARD_RULES


def test_t1_static_prompt_reduced_at_least_20_percent(settings):
    conn = connect(settings.db_path)
    try:
        skills.bootstrap(settings, conn)
        index = skills.skills_index(conn, settings, goal="파일 정리")
        catalog = tool_catalog_text()
        system = prompts.build_system_prompt(goal="파일 정리", tool_schemas=catalog, skills_index=index,
                                             now="2026-12-19 10:00")
        static = system.split(SYSTEM_DYNAMIC_MARKER, 1)[0]
        # v0.6.1 실측 기준: tool_catalog 13,731자 / build_system_prompt 정적 31,482자
        assert len(catalog) < 13731 * 0.8
        assert len(static) < 31482 * 0.8, f"정적 프롬프트 {len(static)}자 (기준 31,482자)"
        assert len(index) < 7862 * 0.8
    finally:
        conn.close()


# ── T2. 오래된 스텝 관찰 요약 ─────────────────────────────────────────────────
def test_t2_old_step_observations_are_summarized_recent_two_kept():
    messages: list[dict] = []
    for i in range(5):
        obs = json.dumps({"ok": True, "path": f"C:/work/f{i}.txt", "content": f"내용-{i} " * 120}, ensure_ascii=False)
        plan_json = json.dumps({"action": "tool", "tool": f"fs_read", "args": {"path": f"C:/work/f{i}.txt"}},
                               ensure_ascii=False)
        runner._append_step(messages, plan_json, obs)
    results = [m["content"] for m in messages if m.get("role") == "user" and m["content"].startswith("[도구 결과]")]
    assert len(results) == 5
    for old in results[:3]:
        assert old.startswith("[도구 결과]\n요약:")               # 기존 [도구 결과] 마커 유지
        assert "fs_read" in old and "성공" in old
        assert "자 생략)" in old and len(old) < 400
    for recent in results[3:]:
        assert not recent.startswith("[도구 결과]\n요약:")         # 최근 2스텝은 원문
        assert "내용-" in recent and len(recent) > 400
    # 실패 관찰은 실패로 표기
    messages2: list[dict] = []
    for i in range(3):
        runner._append_step(messages2, json.dumps({"action": "tool", "tool": "fs_read", "args": {}}),
                            f"도구 실행 실패(permanent): 없는 파일 {i}")
    first = [m["content"] for m in messages2 if m.get("role") == "user"][0]
    assert "요약: fs_read 실패" in first


def test_t2_runner_resent_context_shrinks_older_observations(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    files = []
    for i in range(4):
        p = work / f"f{i}.txt"
        p.write_text(f"파일{i} " + ("긴내용 " * 80), encoding="utf-8")
        files.append(p)
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [plan("tool", tool="fs_read", args={"path": str(p)}) for p in files] + [
        plan("respond", text="다 읽었어요.")]
    sid = new_session(client, auth)
    res = post_message(client, auth, sid, content="파일 네 개 내용 확인해줘")
    status = wait_run(client, auth, res.json()["run_id"])
    assert status["status"] == "completed", status
    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 5
    last_msgs = calls[-1]["messages"]
    tool_msgs = [m["content"] for m in last_msgs if m.get("role") == "user"
                 and isinstance(m.get("content"), str) and m["content"].startswith("[도구 결과]")]
    assert len(tool_msgs) == 4
    summaries = [t for t in tool_msgs if t.startswith("[도구 결과]\n요약:")]
    raws = [t for t in tool_msgs if not t.startswith("[도구 결과]\n요약:")]
    assert len(summaries) == 2 and len(raws) == 2
    assert all("fs_read" in s and "성공" in s and "자 생략)" in s for s in summaries)
    # 마지막 요청에서도 관찰 상한 4000자는 유지
    assert all(len(t) <= 4200 for t in tool_msgs)


# ── T3. 첨부 원문은 첫 LLM 호출에만, 후속 스텝·이후 턴은 짧은 참조 ──────────────
def test_t3_build_content_and_history_reference_modes(settings):
    conn = connect(settings.db_path)
    try:
        assert attachments.limits(conn)["replay_images"] == 1
        att = {"id": "att_x", "kind": "file", "filename": "memo.txt", "bytes": 30, "chars": 20,
               "text_content": "첨부 본문 비밀코드 ABC-123", "truncated": False}
        msg = {"content": "요약해줘"}
        full = attachments.build_content(settings, msg, [att], include_images=False)
        assert "ABC-123" in full and "[첨부 파일 1: memo.txt" in full
        ref = attachments.build_content(settings, msg, [att], include_images=False, include_text=False)
        assert "ABC-123" not in ref and "첨부 파일 1개(앞서 제공된 내용 참조)" in ref

        sid = repo.create_session(conn, "첨부")["id"]
        saved1 = attachments.save_upload(settings, conn, "첫 번째 첨부 본문 OLD-BODY-999".encode(), "old.txt")
        m1 = repo.add_message(conn, sid, "user", "첫 질문")
        repo.bind_attachments(conn, [saved1["id"]], sid, m1["id"])
        saved2 = attachments.save_upload(settings, conn, "두 번째 첨부 본문 NEW-BODY-111".encode(), "new.txt")
        m2 = repo.add_message(conn, sid, "user", "두 번째 질문")
        repo.bind_attachments(conn, [saved2["id"]], sid, m2["id"])
        msgs = attachments.history_messages(conn, settings, [m1, m2])
        old_content = msgs[0]["content"]
        new_content = msgs[1]["content"]
        assert "OLD-BODY-999" not in old_content and "앞서 제공된 내용 참조" in old_content
        assert "NEW-BODY-111" in new_content                     # 현재 턴은 원문 포함
    finally:
        conn.close()


def test_t3_runner_sends_attachment_body_only_on_first_call_and_ref_on_next_turn(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    doc = upload(client, auth, "첨부 비밀 본문 SECRET-ATT-777".encode("utf-8"), "memo.txt").json()
    fake_llm.script = [
        plan("tool", tool="fs_list", args={"path": str(work)}),
        plan("respond", text="확인했어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="이 파일 요약해줘", attachment_ids=[doc["id"]])
    assert r.status_code == 200, r.text
    assert wait_run(client, auth, r.json()["run_id"])["status"] == "completed"
    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 2
    first_text = json.dumps(calls[0]["messages"], ensure_ascii=False)
    second_text = json.dumps(calls[1]["messages"], ensure_ascii=False)
    assert "SECRET-ATT-777" in first_text                     # 첫 호출엔 원문 포함
    assert "SECRET-ATT-777" not in second_text                # 같은 실행 후속 스텝엔 참조만
    assert "앞서 제공된 내용 참조" in second_text

    # 이후 대화 턴에서도 이전 첨부 본문을 다시 보내지 않는다
    fake_llm.script = [plan("respond", text="네.")]
    r2 = post_message(client, auth, sid, content="아까 그 파일이 뭐였지?")
    assert wait_run(client, auth, r2.json()["run_id"])["status"] == "completed"
    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    last_text = json.dumps(calls[-1]["messages"], ensure_ascii=False)
    assert "SECRET-ATT-777" not in last_text and "앞서 제공된 내용 참조" in last_text


# ── T4. 기억 게이트·예산·스킬 중복 병합 ────────────────────────────────────────
def _make_reflect_run(tmp_path, user_text="요청", with_tool=True):
    from broccoli.config import Settings

    s = Settings(data_dir=tmp_path / "refl", token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False)
    init_db(s.db_path)
    conn = connect(s.db_path)
    sess = repo.create_session(conn, "대화")
    repo.add_message(conn, sess["id"], "user", user_text)
    repo.add_message(conn, sess["id"], "assistant", "응답")
    run = repo.create_run(conn, sess["id"], user_text)
    if with_tool:
        repo.add_tool_call(conn, run["id"], 0, "fs_list", {}, f"h_{run['id']}", status="succeeded")
    repo.update_run(conn, run["id"], status="completed")
    return s, conn, repo.get_run(conn, run["id"])


def test_t4_memory_gate_requires_tool_call_or_explicit_request(tmp_path):
    s, conn, _run = _make_reflect_run(tmp_path, "오늘 날씨 어떤지 궁금하네", with_tool=False)
    try:
        run = repo.create_run(conn, repo.list_sessions(conn)[0]["id"], "오늘 날씨 어떤지 궁금하네")
        repo.update_run(conn, run["id"], status="completed")
        assert reflection._memory_gate(conn, repo.get_run(conn, run["id"])) is False
        assert reflection.user_requested_memory_save("이거 꼭 기억해줘: 내 고양이는 몽글이야") is True
        assert reflection.user_requested_memory_save("오늘 날씨 어떤지 궁금하네") is False
    finally:
        conn.close()
    # 명시적 기억 요청만 있는 도구 0회 실행도 게이트 통과
    _s2, conn2, run2 = _make_reflect_run(tmp_path / "b", "이거 꼭 기억해줘: 내 고양이는 몽글이야", with_tool=False)
    try:
        assert reflection._memory_gate(conn2, run2) is True
    finally:
        conn2.close()
    # 도구 1회가 있으면 명시 요청이 없어도 게이트 통과
    _s3, conn3, run3 = _make_reflect_run(tmp_path / "c", "폴더에 어떤 파일이 있는지 확인해줘", with_tool=True)
    try:
        assert reflection._memory_gate(conn3, run3) is True
    finally:
        conn3.close()


def test_t4_zero_tool_run_skips_memory_and_skill_llm_calls(tmp_path, monkeypatch):
    s, conn, _run = _make_reflect_run(tmp_path, "그냥 잡담이에요 정말로", with_tool=False)
    try:
        sessions = repo.list_sessions(conn)
        run = repo.create_run(conn, sessions[0]["id"], "그냥 잡담이에요 정말로")
        repo.update_run(conn, run["id"], status="completed")
        called = {"json": 0, "title": 0}
        monkeypatch.setattr(reflection.title, "maybe_generate_title",
                            lambda *a, **k: called.__setitem__("title", called["title"] + 1))
        monkeypatch.setattr(reflection, "_call_json",
                            lambda *a, **k: called.__setitem__("json", called["json"] + 1))
        result = reflection.reflect_run(s, run["id"])
        assert result == {"memory": 0, "skill": None}
        assert called["title"] == 1 and called["json"] == 0
        assert reflection.EXISTING_BODY_BUDGET == 2000
    finally:
        conn.close()


def test_t4_similar_auto_skill_updates_existing_instead_of_creating_duplicate(settings):
    conn = connect(settings.db_path)
    try:
        skills.create_skill(settings, conn, name="폴더 목록 정리 메모", description="허용 폴더의 파일 목록을 확인해 정리할 때 쓴다",
                            triggers=["폴더", "목록", "정리"],
                            body="## 절차\n1. fs_list로 본다.\n2. fs_search로 찾는다.", source="auto")
        found = skills.find_similar_skill(
            settings, name="폴더 목록 정리 메모", description="폴더 파일 목록 정리 방법",
            triggers=["폴더", "목록"], body="## 절차\n1. fs_list로 본다.\n2. fs_search로 찾는다.\n3. 새 단계.")
        assert found is not None and found["slug"] == "폴더-목록-정리-메모"
        updated = skills.update_skill(settings, conn, found["slug"],
                                      body="## 절차\n1. fs_list로 본다.\n2. fs_search로 찾는다.\n3. 새 단계.")
        assert updated["version"] == 2 and len(skills.scan_skills(settings)) == 1
    finally:
        conn.close()


def test_t4_reflection_merges_duplicate_skill_and_emits_updated(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "a.txt"; memo.write_text("내용", encoding="utf-8")
    (work / "b.txt").write_text("메모", encoding="utf-8")
    setup_provider(client, auth, fake_llm, allowed_folders=[str(work)])
    client.post("/api/skills", headers=auth, json={
        "name": "폴더 목록 정리 메모", "description": "허용 폴더의 파일 목록을 확인해 정리할 때 쓴다",
        "triggers": ["폴더", "목록", "정리"],
        "body": "## 절차\n1. fs_list로 본다.\n2. fs_search로 찾는다."})
    variant = json.dumps({
        "should_save": True, "name": "폴더 목록 정리 메모",
        "description": "허용 폴더의 파일 목록을 확인해 정리할 때 쓴다",
        "triggers": ["폴더", "목록", "정리"],
        "body": "## 절차\n1. fs_list로 본다.\n2. fs_search로 찾는다.\n3. 새 함정: 목록은 한 번만 확인한다.",
    }, ensure_ascii=False)
    fake_llm.script = [
        plan("tool", tool="fs_list", args={"path": str(work)}),
        plan("tool", tool="fs_read", args={"path": str(memo)}),
        plan("tool", tool="fs_search", args={"path": str(work), "pattern": "메모"}),
        plan("respond", text="정리했어요."),
        json.dumps({"items": [], "memory_md_patch": ""}), variant,
    ]
    sid = new_session(client, auth)
    res = post_message(client, auth, sid, content="폴더를 정리해서 목록 메모로 남겨줘")
    assert wait_run(client, auth, res.json()["run_id"])["status"] == "completed"
    deadline = time.time() + 8
    updated = None
    while time.time() < deadline:
        conn = connect(settings.db_path)
        try:
            row = conn.execute("SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_updated'",
                               (res.json()["run_id"],)).fetchone()
            if row:
                updated = json.loads(row["payload_json"])
                break
        finally:
            conn.close()
        time.sleep(0.05)
    assert updated is not None and updated["version"] == 2
    assert len(skills.scan_skills(settings)) == 1


# ── T5. 변이 블록을 카탈로그 뒤 동적 구역으로 ─────────────────────────────────
def test_t5_mutable_blocks_after_tool_catalog_and_do_not_break_static_prefix():
    common = dict(tool_schemas="fs_list: 목록", skills_index="- s1 — 스킬1", goal="같은 목표",
                  now="2026-12-19 10:00")
    a = prompts.build_system_prompt(
        conversation_summary="요약 A", kb_enabled=True, kb_context="[내 자료에서 찾은 문단]\n- A",
        known_paths="C:/work/a.txt", folder_rules="## 이 폴더 규칙\n- 규칙 A",
        has_images=True, goal_note="## 자율 목표 모드\n남은 턴: 3", **common)
    b = prompts.build_system_prompt(
        conversation_summary="요약 B 가 길어졌다", kb_enabled=True, kb_context="[내 자료에서 찾은 문단]\n- B",
        known_paths="C:/work/b.txt", folder_rules="## 이 폴더 규칙\n- 규칙 B",
        has_images=True, goal_note="## 자율 목표 모드\n남은 턴: 1", **common)
    static_a, dyn_a = a.split(SYSTEM_DYNAMIC_MARKER, 1)
    static_b, dyn_b = b.split(SYSTEM_DYNAMIC_MARKER, 1)
    assert static_a == static_b
    assert "## 도구 목록" in static_a and "## 사용 가능한 스킬" in static_a
    for needle in ("## 이전 대화 요약", "[내 자료에서 찾은 문단]", "## 이 대화에서 확인한 실제 경로",
                   "## 이 폴더 규칙", "## 첨부 이미지·파일", "## 자율 목표 모드"):
        assert needle not in static_a, needle
        assert needle in dyn_a, needle
    assert "요약 B 가 길어졌다" in dyn_b and "C:/work/b.txt" in dyn_b


# ── T6. 스트리밍 usage 요청 + 판정 호출 usage 기록 ─────────────────────────────
def test_t6_stream_request_sets_include_usage_and_parses_usage(fake_llm):
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, VALID_KEY)
    res = p.chat("fake/model-a", [{"role": "user", "content": "안녕"}], stream=True, on_token=lambda _t: None)
    assert (res.prompt_tokens, res.completion_tokens) == (11, 7)
    bodies = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert bodies[-1]["stream"] is True
    assert bodies[-1]["stream_options"] == {"include_usage": True}
    # 비스트리밍 요청에는 stream_options 를 넣지 않는다
    p.chat("fake/model-a", [{"role": "user", "content": "안녕"}], stream=False)
    bodies = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert "stream_options" not in bodies[-1]


def test_t6_smart_judge_usage_is_recorded_with_purpose_judge(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm, approval_mode="smart",
                   **{"auxiliary.approval_judge": {"provider": "custom", "model": "fake/model-b"}})
    judge_reply = json.dumps({"decision": "allow", "risk": "low", "reason": "읽기 전용 명령"}, ensure_ascii=False)
    fake_llm.script = [
        plan("tool", tool="shell_exec", args={"command": "cmd /c exit 0"}, thought="확인"),
        judge_reply,
        plan("respond", text="실행했어요."),
    ]
    sid = new_session(client, auth)
    res = post_message(client, auth, sid, content="echo hello 실행해줘")
    status = wait_run(client, auth, res.json()["run_id"], timeout=10)
    assert status["status"] == "completed", status
    conn = connect(settings.db_path)
    try:
        rows = conn.execute(
            "SELECT purpose, provider, model, prompt_tokens, completion_tokens FROM llm_usage "
            "WHERE run_id = ? AND purpose = 'judge'", (res.json()["run_id"],)).fetchall()
    finally:
        conn.close()
    assert rows, "judge 호출이 llm_usage 에 기록되지 않았습니다"
    row = dict(rows[0])
    assert row["provider"] == "custom" and row["model"] == "fake/model-b"
    assert row["prompt_tokens"] == 11 and row["completion_tokens"] == 7


# ── S8. 기억 개인정보 필터·유사 사실 병합 ─────────────────────────────────────
def test_s8_personal_info_filtered_from_memory(settings):
    for text in ("내 이메일은 bob@example.com 이야", "전화번호는 010-1234-5678 이다",
                 "서울시 강남구 테헤란로 123에 산다", "집은 역삼동 456번지야"):
        assert memory.looks_personal_info(text), text
        assert memory.looks_sensitive(text), text
    for text in ("답변은 짧게", "파이썬 자동화를 배우는 중"):
        assert not memory.looks_personal_info(text), text
    conn = connect(settings.db_path)
    try:
        for text in ("내 이메일은 bob@example.com 이야", "전화번호는 010-1234-5678 이다",
                     "서울시 강남구 테헤란로 123에 산다"):
            with pytest.raises(memory.MemoryError):
                memory.add_item(conn, "contact", text)
        assert memory.list_items(conn) == []
    finally:
        conn.close()


def test_s8_similar_fact_merges_instead_of_adding_duplicate(settings):
    conn = connect(settings.db_path)
    try:
        first = memory.add_item(conn, "preference", "답변은 짧고 결론부터 말한다")
        similar = memory.find_similar_item(conn, "답변은 짧고 결론부터 말하고 근거는 뒤에 붙인다")
        assert similar is not None and similar["id"] == first["id"]
        merged = memory.add_item(conn, "preference", "답변은 짧고 결론부터 말하고 근거는 뒤에 붙인다")
        assert merged["deduped"] is True and merged["id"] == first["id"]
        assert len(memory.list_items(conn)) == 1 and "근거는 뒤에" in merged["text"]
    finally:
        conn.close()


def test_s8_reflection_drops_pii_items_and_patch_lines(tmp_path, monkeypatch):
    s, conn, run = _make_reflect_run(tmp_path, "제 연락처와 주소를 기억해줘")
    try:
        reply = {
            "items": [
                {"kind": "contact", "text": "내 이메일은 bob@example.com 이야"},
                {"kind": "contact", "text": "전화번호는 010-1234-5678 이다"},
                {"kind": "fact", "text": "서울시 강남구 테헤란로 123에 산다"},
                {"kind": "fact", "text": "등산을 좋아한다"},
            ],
            "memory_md_patch": "## 연락처\n- bob@example.com\n- 등산을 좋아한다\n- 010-1234-5678",
        }
        monkeypatch.setattr(reflection, "_call_json", lambda *a, **k: reply)
        reflection._extract_memory(s, conn, run)
        texts = [i["text"] for i in memory.list_items(conn)]
        assert texts == ["등산을 좋아한다"]
        md = memory.read_memory_md(s)
        assert "등산을 좋아한다" in md
        assert "bob@example.com" not in md and "010-1234-5678" not in md and "테헤란로" not in md
    finally:
        conn.close()


# ── B8. 공급자 raw 오류 응답 숨김 ─────────────────────────────────────────────
def test_b8_provider_error_hides_raw_response_json(fake_llm):
    fake_llm.fail = (400, '{"error":{"message":"RAW-SECRET-DETAIL-xyz","code":"bad"}}')
    p = OpenAICompatProvider("fake", "Fake", fake_llm.openai_base, VALID_KEY)
    with pytest.raises(ProviderError) as excinfo:
        p.chat("m", [{"role": "user", "content": "hi"}])
    msg = excinfo.value.message
    assert excinfo.value.kind == "permanent" and "400" in msg
    assert "요청이 거부됐어요" in msg
    assert "RAW-SECRET-DETAIL-xyz" not in msg and "{" not in msg and "error" not in msg
