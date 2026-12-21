"""M4-4 전역 속도 개선 — 실행 단위 중복 차단 · 읽기/검색 병렬 tool_batch · 단순 질문 지름길/경로 고정 프롬프트 · maps.md 예외."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from broccoli.core import planner, prompts
from broccoli.db.connection import connect
from broccoli.db import repo
from m37_helpers import db_rows, new_session, plan, post_message, setup_provider, wait_run

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "src" / "broccoli" / "skills_bundled"


def batch(*calls: tuple[str, dict], thought: str = "병렬로 모은다") -> str:
    return json.dumps({"action": "tool_batch", "calls": [{"tool": t, "args": a} for t, a in calls], "thought": thought},
                      ensure_ascii=False)


def _fake_web(monkeypatch, *, delay: float = 0.0, counter: dict | None = None):
    from broccoli.tools import TOOLS

    def handler(args, ctx):
        if counter is not None:
            with counter["lock"]:
                counter["active"] += 1
                counter["max"] = max(counter["max"], counter["active"])
                counter["queries"].append(args.get("query"))
        try:
            if delay:
                time.sleep(delay)
            return {"provider": "fake", "query": args.get("query"), "results": [{"title": "결과: " + str(args.get("query"))}]}
        finally:
            if counter is not None:
                with counter["lock"]:
                    counter["active"] -= 1

    monkeypatch.setattr(TOOLS["web_search"], "handler", handler)


# ── 1. 실행 단위 전역 중복 차단 ─────────────────────────────
def test_run_dedupe_fs_read_fs_list_web_search_across_interleaved_tools(client, auth, fake_llm, settings, tmp_path, monkeypatch):
    setup_provider(client, auth, fake_llm, allowed_folders=[str(tmp_path)])
    note = tmp_path / "note.txt"
    note.write_text("메모 파일 내용", encoding="utf-8")
    _fake_web(monkeypatch)
    fake_llm.script = [
        plan("tool", tool="fs_read", args={"path": "note.txt"}),
        plan("tool", tool="web_search", args={"query": "제주 날씨"}),
        plan("tool", tool="fs_list", args={"path": str(tmp_path)}),
        plan("tool", tool="fs_read", args={"path": "note.txt"}),                 # 같은 경로(상대) → 차단
        plan("tool", tool="fs_read", args={"path": str(note)}),                 # 같은 경로(절대) → 차단
        plan("tool", tool="web_search", args={"query": "  제주   날씨  "}),       # 같은 쿼리(공백 정규화) → 차단
        plan("tool", tool="fs_list", args={"path": "."}),                       # 같은 폴더(상대 .) → 차단
        plan("tool", tool="web_search", args={"query": "부산 날씨"}),            # 다른 쿼리 → 실행
        plan("respond", text="확인했어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="제주랑 부산 날씨 확인해줘")
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st

    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
    finally:
        conn.close()
    by_tool: dict[str, int] = {}
    for c in calls:
        by_tool[c["tool"]] = by_tool.get(c["tool"], 0) + 1
    assert by_tool == {"fs_read": 1, "fs_list": 1, "web_search": 2}, by_tool
    assert all(c["status"] == "succeeded" for c in calls)

    obs = "\n".join(row["observation"] or "" for row in db_rows(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,)))
    assert obs.count("이번 실행에서 이미 확인했습니다") == 4, obs
    assert "fs_read(note.txt" in obs and "web_search('  제주   날씨  ')" in obs
    assert "부산 날씨" in obs
    # 스텝 요약: 실제 실행 4회만 도구 단계로 남는다(차단된 중복은 도구 호출/이벤트 없음)
    assert st["summary"]["steps"] == 4 and st["summary"]["by_tool"] == {"fs_read": 1, "fs_list": 1, "web_search": 2}


# ── 2. 읽기·검색 병렬 실행(tool_batch) ──────────────────────
def test_tool_batch_runs_in_parallel_and_skips_duplicates(client, auth, fake_llm, settings, tmp_path, monkeypatch):
    setup_provider(client, auth, fake_llm, allowed_folders=[str(tmp_path)])
    note = tmp_path / "note.txt"
    note.write_text("메모 파일 내용", encoding="utf-8")
    counter = {"lock": threading.Lock(), "active": 0, "max": 0, "queries": []}
    _fake_web(monkeypatch, delay=0.25, counter=counter)
    fake_llm.script = [
        plan("tool", tool="fs_read", args={"path": "note.txt"}),
        # 앞 스텝에서 읽은 fs_read 는 건너뛰고, 서로 다른 web_search 2개는 동시에 실행. 같은 쿼리 중복은 차단.
        batch(("fs_read", {"path": "note.txt"}), ("web_search", {"query": "서울 맛집"}),
              ("web_search", {"query": "부산 맛집"}), ("web_search", {"query": "서울 맛집"})),
        plan("respond", text="두 도시 맛집을 찾았어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="서울이랑 부산 맛집 찾아줘")
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st

    assert counter["max"] >= 2, counter  # 두 web_search 가 실제로 동시에 실행됨
    assert sorted(counter["queries"]) == ["부산 맛집", "서울 맛집"]
    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
    finally:
        conn.close()
    assert sorted(c["tool"] for c in calls) == ["fs_read", "web_search", "web_search"]
    assert all(c["status"] == "succeeded" for c in calls)
    rows = db_rows(settings, "SELECT plan_json, observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
    batch_row = next(r for r in rows if json.loads(r["plan_json"] or "{}").get("action") == "tool_batch")
    obs = batch_row["observation"] or ""
    assert "병렬 도구 결과 (4개)" in obs
    assert obs.count("이번 실행에서 이미 확인했습니다") == 2, obs
    assert "결과: 서울 맛집" in obs and "결과: 부산 맛집" in obs
    assert "note.txt" in obs
    # 한 모델 스텝(step_no)에서 도구 3개가 실행되어 왕복이 늘지 않는다 — tool_calls 의 batch 스텝 번호가 모두 같다
    batch_step = json.loads(batch_row["plan_json"])
    assert batch_step["action"] == "tool_batch"
    conn = connect(settings.db_path)
    try:
        batch_calls = [c for c in repo.list_tool_calls(conn, run_id) if c["tool"] != "fs_read" or c["step_no"] > 0]
    finally:
        conn.close()
    assert len({c["step_no"] for c in batch_calls if c["tool"] == "web_search"}) == 1


def test_tool_batch_rejects_approval_or_invalid_calls(client, auth, fake_llm, settings, tmp_path):
    setup_provider(client, auth, fake_llm, allowed_folders=[str(tmp_path)])
    target = tmp_path / "out.txt"
    fake_llm.script = [
        # 승인이 필요한 fs_write 는 배치로 묶지 못한다(아무것도 실행되지 않음)
        batch(("fs_write", {"path": str(target), "content": "x"}), ("fs_list", {"path": str(tmp_path)})),
        # 없는 도구도 배치 거부
        batch(("no_such_tool", {"x": 1})),
        plan("respond", text="단일 호출로 해야겠어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="파일 써줘")
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st
    assert not target.exists()
    conn = connect(settings.db_path)
    try:
        assert repo.list_tool_calls(conn, run_id) == []
    finally:
        conn.close()
    obs = "\n".join(row["observation"] or "" for row in db_rows(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,)))
    assert "병렬 도구 호출은 승인 없이 실행되는 도구만" in obs  # v0.8.0: 정책상 허용이면 쓰기 도구도 배치 가능, 승인 필요 도구는 거부
    assert "no_such_tool" in obs and "라는 도구는 없습니다" in obs


def test_tool_batch_web_search_cap_blocks_overflow_batch(client, auth, fake_llm, settings, tmp_path, monkeypatch):
    setup_provider(client, auth, fake_llm, allowed_folders=[str(tmp_path)],
                   **{"tool_loop_guardrails.loop_caps.max_web_searches": 2})
    _fake_web(monkeypatch)
    fake_llm.script = [
        batch(("web_search", {"query": "a"}), ("web_search", {"query": "b"}), ("web_search", {"query": "c"})),
        plan("respond", text="검색이 너무 많아요."),
    ]
    sid = new_session(client, auth)
    run_id = post_message(client, auth, sid, content="검색 3개").json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st
    obs = "\n".join(row["observation"] or "" for row in db_rows(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,)))
    assert "웹 검색은 이번 실행에서 2번을 넘어" in obs
    conn = connect(settings.db_path)
    try:
        assert repo.list_tool_calls(conn, run_id) == []  # 배치 전체 거부 — 하나도 실행되지 않음
    finally:
        conn.close()


# ── 3. 플래너·시스템 프롬프트 지침 ──────────────────────────
def test_planner_parses_tool_batch_and_rejects_bad_shapes():
    p = planner.parse_plan(json.dumps({"action": "tool_batch", "calls": [
        {"tool": "web_search", "args": {"query": "q1"}}, {"tool": "fs_read", "args": {"path": "a.md"}},
    ], "thought": "병렬"}))
    assert p.action == "tool_batch" and len(p.calls) == 2 and p.calls[0]["tool"] == "web_search"
    assert p.as_dict()["calls"][1]["args"] == {"path": "a.md"}
    for bad in (
        {"action": "tool_batch"},
        {"action": "tool_batch", "calls": []},
        {"action": "tool_batch", "calls": "nope"},
        {"action": "tool_batch", "calls": [{"tool": "web_search", "args": {}}] * 7},
        {"action": "tool_batch", "calls": [{"args": {}}]},
        {"action": "tool_batch", "calls": [{"tool": "fs_read", "args": "bad"}]},
    ):
        with pytest.raises(planner.PlannerError):
            planner.parse_plan(json.dumps(bad))
    assert "tool_batch" in planner.ACTIONS and planner.MAX_BATCH_CALLS == 6


def test_system_prompt_speed_guidance_and_shortcuts():
    prompt = prompts.build_system_prompt(goal="강남역에서 서울역 가는 지하철 알려줘")
    for needle in [
        "tool_batch", "독립적인 검색·읽기는 한 턴에 모아서", "최대 6개",
        "단순 정보·대중교통 길찾기", "한국 버스·지하철", "web_search를 1~2회 바로",
        "skills/ 파일이나 shell_exec를 뒤지지 말고",
        "skills/<슬러그>/...` 상대경로만", "외부 옛 경로를 참조하거나 실행하지 않는다",
    ]:
        assert needle in prompt, needle
    # 병렬 지침 블록은 설정으로 끌 수 있고, 핵심 단순질문·경로 규칙은 불변 규칙(HARD_RULES)에 남는다
    without_parallel = prompts.build_system_prompt(goal="x", guidance=frozenset())
    assert "독립적인 검색·읽기는 한 턴에 모아서" not in without_parallel  # 병렬 지침 블록은 끌 수 있다
    assert "tool_batch" in without_parallel  # JSON 응답 형식은 남는다
    assert "web_search를 1~2회 바로" in without_parallel and "상대경로만 쓴다" in without_parallel


# ── 4. maps.md 한국 대중교통 예외·경로 고정·번들 버전 ────────
def test_maps_md_korean_transit_exception_and_relative_script_path():
    text = (BUNDLED / "maps.md").read_text(encoding="utf-8")
    assert "한국 대중교통(버스·지하철) 길찾기" in text
    assert "버스·지하철" in text and "대중교통" in text
    assert "maps_client.py" in text and "실행하지 않는다" in text
    assert "바로 `web_search`로 조회한다" in text
    assert "web_search` 1~2회" in text or "web_search` 1~2회와" in text
    assert "skills/maps/scripts/maps_client.py" in text
    assert "현재 브로콜리 데이터 폴더" in text and "상대경로" in text
    for forbidden in ("AppData\\Local\\hermes", "AppData/Local/hermes", "~/.hermes", "HERMES_HOME"):
        assert forbidden not in text, forbidden
    manifest = json.loads((BUNDLED / "bundled_manifest.json").read_text(encoding="utf-8"))
    assert manifest["bundle_version"] == 8  # v0.7.0: hangeul-gosu 이식·한국형 스킬팩 추가로 v8
    # maps 는 선별 동봉 스크립트를 계속 참조한다
    maps_entry = next(e for e in manifest["skills"] if e["slug"] == "maps")
    assert [f["path"] for f in maps_entry["files"]] == ["scripts/maps_client.py"]
