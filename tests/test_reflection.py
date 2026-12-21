"""run 종료 뒤 백그라운드 정리(기억 추출·스킬 자동 저장) 와 온보딩 인수 조건 (§6.4, §7.4, §13 M1)."""

from __future__ import annotations

import json
import time

from broccoli.core import memory, skills
from broccoli.db.connection import connect


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


MEM_OK = json.dumps({
    "items": [{"kind": "preference", "text": "답변은 짧게", "pinned": True}],
    "memory_md_patch": "## 나에 대해서\n- 파이썬을 배우는 중",
}, ensure_ascii=False)

MEM_SENSITIVE = json.dumps({
    "items": [
        {"kind": "fact", "text": "내 주민번호는 900101-1234567 이다"},
        {"kind": "fact", "text": "키는 sk-abcdefghijklmnop 이다"},
        {"kind": "fact", "text": "등산을 좋아한다", "pinned": False},
    ],
    "memory_md_patch": "",
}, ensure_ascii=False)

MEM_EMPTY = json.dumps({"items": [], "memory_md_patch": ""})

SKILL_JSON = json.dumps({
    "should_save": True,
    "name": "바탕화면 목록 메모 저장",
    "description": "바탕화면 파일을 목록으로 정리해 메모 파일로 저장할 때",
    "triggers": ["바탕화면", "메모", "정리"],
    "body": "## 언제 쓰나\n바탕화면 파일을 정리해 메모로 남길 때.\n\n## 절차\n1. fs_list로 바탕화면을 본다.\n"
            "2. fs_write로 메모 파일을 저장한다.\n\n## 주의\n- 허용 폴더 안에만 저장한다.",
}, ensure_ascii=False)


def _setup(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _wait_run(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in ("completed", "failed", "canceled"):
            return status
        time.sleep(0.04)
    return status


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _wait_for(fn, timeout=8.0, step=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(step)
    return None


def _two_tool_script(work, memo):
    """v0.5.5 Step 3: 스킬 정리 게이트(도구 3회 이상·도구 2종 이상)를 만족하는 3-도구 대본."""
    other = work / "notes.txt"
    if not other.exists():
        other.write_text("메모", encoding="utf-8")
    return [
        _plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록 보기"),
        _plan("tool", tool="fs_read", args={"path": str(memo)}, thought="내용 읽기"),
        _plan("tool", tool="fs_search", args={"path": str(work), "pattern": "메모"}, thought="검색하기"),
        _plan("respond", text="정리했어요."),
    ]


def test_completed_run_extracts_memory_and_auto_saves_skill(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "todo.txt"
    memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = _two_tool_script(work, memo) + [MEM_OK, SKILL_JSON]

    sid, run_id = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 3

    events = _wait_for(lambda: _db(settings, "SELECT type, payload_json FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run_id,)))
    assert events, "skill_saved 이벤트가 없습니다"
    payload = json.loads(events[0]["payload_json"])
    assert payload["slug"] == "바탕화면-목록-메모-저장" and payload["name"] == "바탕화면 목록 메모 저장"

    created = skills.read_skill(settings, "바탕화면-목록-메모-저장", connect(settings.db_path))
    assert created["source"] == "auto" and created["enabled"] is True and created["version"] == 1
    assert created["triggers"] == ["바탕화면", "메모", "정리"] and "fs_write" in created["body"]
    assert (settings.data_dir / "skills" / "바탕화면-목록-메모-저장.md").exists()

    items = memory.list_items(connect(settings.db_path))
    assert [i["text"] for i in items] == ["답변은 짧게"] and items[0]["pinned"] is True and items[0]["kind"] == "preference"
    assert "파이썬을 배우는 중" in memory.read_memory_md(settings)

    usage = _db(settings, "SELECT purpose, COUNT(*) AS n FROM llm_usage GROUP BY purpose")
    by_purpose = {row["purpose"]: row["n"] for row in usage}
    assert by_purpose.get("chat") == 4 and by_purpose.get("memory") == 1 and by_purpose.get("skill") == 1
    types = {row["type"] for row in _db(settings, "SELECT type FROM run_events WHERE run_id = ?", (run_id,))}
    assert {"memory_saved", "skill_saved", "done"} <= types

    listed = client.get("/api/skills", headers=auth).json()
    assert listed["count"] == 1 and listed["skills"][0]["source"] == "auto"


def test_skill_save_mode_ask_only_suggests_candidate(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "a.txt"
    memo.write_text("내용", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], skill_save_mode="ask")
    fake_llm.script = _two_tool_script(work, memo) + [MEM_OK, SKILL_JSON]

    sid, run_id = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_suggested'", (run_id,)))
    assert events, "skill_suggested 이벤트가 없습니다"
    payload = json.loads(events[0]["payload_json"])
    assert payload["name"] == "바탕화면 목록 메모 저장" and "fs_write" in payload["body"]
    assert not (settings.data_dir / "skills" / "바탕화면-목록-메모-저장.md").exists()  # 아직 저장 안 함
    assert skills.scan_skills(settings) == []
    candidates = _db(settings, "SELECT value_json FROM app_settings WHERE key = 'skill_candidates'")[0]["value_json"]
    assert json.loads(candidates)[0]["run_id"] == run_id

    # 사용자가 카드에서 [저장] → 같은 내용으로 스킬 생성
    r = client.post("/api/skills", headers=auth, json={k: payload[k] for k in ("name", "description", "body")} | {"triggers": ["바탕화면"]})
    assert r.status_code == 201 and r.json()["skill"]["slug"] == "바탕화면-목록-메모-저장"


def test_single_tool_run_skips_skill_and_blocks_sensitive_memory(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("respond", text="폴더가 비어 있어요."),
        MEM_SENSITIVE,
    ]
    sid, run_id = _start(client, auth, "폴더에 어떤 파일이 있는지 확인해 줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    saved = _wait_for(lambda: [r for r in _db(settings, "SELECT text FROM memory_items") if r["text"] == "등산을 좋아한다"])
    assert saved, "안전한 기억이 저장되지 않았습니다"
    time.sleep(0.3)  # 혹시 뒤따라 저장되는 게 없는지 잠깐 본다
    texts = [r["text"] for r in _db(settings, "SELECT text FROM memory_items")]
    assert texts == ["등산을 좋아한다"]
    assert skills.scan_skills(settings) == []  # 도구 1회 → 스킬 후보 아님
    calls = _db(settings, "SELECT purpose, COUNT(*) AS n FROM llm_usage GROUP BY purpose")
    by_purpose = {row["purpose"]: row["n"] for row in calls}
    assert by_purpose.get("memory") == 1 and "skill" not in by_purpose


def test_similar_skill_is_not_saved_twice(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"
    work.mkdir()
    memo = work / "a.txt"
    memo.write_text("내용", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])

    fake_llm.script = _two_tool_script(work, memo) + [MEM_EMPTY, SKILL_JSON]
    _, run1 = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run1)["status"] == "completed"
    assert _wait_for(lambda: _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run1,)))

    fake_llm.script = _two_tool_script(work, memo) + [MEM_EMPTY, SKILL_JSON]
    _, run2 = _start(client, auth, "바탕화면을 다시 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run2)["status"] == "completed"
    assert _wait_for(lambda: _db(settings, "SELECT COUNT(*) AS n FROM llm_usage WHERE purpose = 'skill'")[0]["n"] >= 2)
    time.sleep(0.2)
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run2,)) == []
    assert [m["slug"] for m in skills.scan_skills(settings)] == ["바탕화면-목록-메모-저장"]


def test_system_prompt_carries_soul_memory_skills_and_skill_read_counts(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    # 성격·기억·스킬을 미리 준비
    assert client.post("/api/soul/preset", headers=auth, json={"preset": "secretary", "overwrite": True}).json()["ok"] is True
    assert client.put("/api/memory", headers=auth, json={"content": "# 장기 기억\n- 아침형 인간이다"}).status_code == 200
    assert client.post("/api/memory/items", headers=auth, json={"kind": "rule", "text": "파일을 묻지 않고 지우지 않는다", "pinned": True}).status_code == 201
    created = client.post("/api/skills", headers=auth, json={
        "name": "메모 저장", "description": "메모를 파일로 저장할 때", "body": "## 절차\n1. fs_write로 저장한다."}).json()["skill"]
    assert created["slug"] == "메모-저장"

    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": "skills/메모-저장.md"}, thought="스킬 본문을 읽어야 해"),
        _plan("respond", text="메모 저장 스킬을 확인했어요."),
    ]
    sid, run_id = _start(client, auth, "메모 저장하는 방법대로 해줘")
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1

    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    system = calls[0]["messages"][0]["content"]
    assert "## 지켜야 할 규칙 (변경 불가)" in system
    assert "개인 비서 브로콜리" in system and "해요체와 합니다체" in system   # SOUL.md (v0.5.3 개편 원문)
    assert "저는 사용자님의 브로, 콜리에요!" in system              # 자기소개 정체성
    assert "제품 이름은 '브로콜리'" in system
    assert "다른 이름(개발 프로젝트명·회사명 등)으로 자신을 부르지 않는다" in system
    assert "HERMES KR" not in system
    assert "아침형 인간이다" in system and "항상 기억할 것(고정)" in system and "파일을 묻지 않고 지우지 않는다" in system
    # v0.7.0: 정적 스킬 카탈로그 제거 — 필요할 때 skill_search 로 찾아 fs_read 로 읽는다
    assert "[사용 가능한 스킬]" not in system
    assert "skill_search" in system and "스킬 목록은 프롬프트에 미리 넣지 않는다" in system
    # 스킬 사용 규칙(progressive disclosure): 카탈로그만 보고 관련 있을 때 본문을 읽는다
    assert "스킬 사용 규칙" in system and "본문을 읽어 그 절차를 따른다" in system
    assert "관련 없는 스킬은 읽지 않는다" in system and "사용자의 현재 지시가 다르면 사용자 지시가 항상 우선" in system
    assert "스킬 보강 필요" in system
    assert "목표: 메모 저장하는 방법대로 해줘" in system and "승인 모드: 바꾸는 일은 항상 확인" in system
    assert "날짜/시간: 20" in system and "PC:" in system and "모델: custom/fake/model-a" in system

    # 스킬 본문을 읽었으므로 skill_used 이벤트 + use_count 증가
    rows = _db(settings, "SELECT type, payload_json FROM run_events WHERE run_id = ? AND type = 'skill_used'", (run_id,))
    assert rows and json.loads(rows[0]["payload_json"])["slug"] == "메모-저장"
    conn = connect(settings.db_path)
    try:
        skill = skills.read_skill(settings, "메모-저장", conn)
    finally:
        conn.close()
    assert skill["use_count"] == 1 and skill["version"] == 1


def test_onboarding_flow_alone_starts_a_chat(client, auth, fake_llm, tmp_path):
    """인수 조건 1: 새 설치 상태에서 온보딩(4단계 API)만으로 대화가 시작된다."""
    work = tmp_path / "work"
    work.mkdir()
    state = client.get("/api/onboarding", headers=auth).json()
    assert state["done"] is False and state["default_preset"] == "friendly" and state["skill_save_mode"] == "auto"
    assert [p["label"] for p in state["soul_presets"]] == ["친근한 비서형", "정중한 비서체", "친근한 친구 반말", "간결한 실무형", "친절한 쉬운 설명", "직접 입력"]

    # 1단계: 공급자 선택 + 연결 테스트 (커스텀 = 가짜 로컬 서버)
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base, "allowed_folders": [str(work)]})
    assert r.status_code == 200
    tested = client.post("/api/providers/custom/test", headers=auth).json()
    assert tested["ok"] is True and isinstance(tested["latency_ms"], int)

    # 2단계: 모델 목록을 받아 1순위 선택
    models = client.get("/api/providers/custom/models?refresh=true", headers=auth).json()
    ids = [m["id"] for m in models["models"]]
    assert "fake/model-a" in ids and "fake/model-b" in ids
    r = client.put("/api/settings", headers=auth, json={"llm.primary_model": {"provider": "custom", "model": "fake/model-a"}})
    assert r.status_code == 200 and r.json()["settings"]["llm.primary_model"]["model"] == "fake/model-a"

    # 3단계: 말투 프리셋 선택 (첫 실행 기본값은 secretary — 다른 프리셋으로 바꿀 땐 overwrite)
    r = client.post("/api/soul/preset", headers=auth, json={"preset": "friend", "overwrite": True})
    assert r.status_code == 200 and r.json()["ok"] is True

    # 4단계: 스킬 저장 방식(건너뛰면 자동) + 시작하기
    r = client.put("/api/settings", headers=auth, json={"onboarding_done": True})
    assert r.status_code == 200 and r.json()["settings"]["onboarding_done"] is True
    assert client.get("/api/onboarding", headers=auth).json()["done"] is True

    # 첫 대화가 바로 된다
    fake_llm.script = [_plan("respond", text="준비됐어요! 무엇을 도와드릴까요?")]
    sid, run_id = _start(client, auth, "안녕 콜리")
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed"
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[-1]["content"] == "준비됐어요! 무엇을 도와드릴까요?"
    system = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"][0]["messages"][0]["content"]
    assert "손발 맞춰 일하는 든든한 친구" in system  # '친근한 친구 반말' 프리셋(개편 원문)이 실제로 반영됐다
    assert client.get("/api/usage?range=today", headers=auth).json()["today"]["calls"] == 1


# ── 스킬 기준 적용(인덱스 트리거·사용 규칙·기존 스킬 보강) ──────────
def test_skills_index_lists_triggers_and_catalog_only(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    created = client.post("/api/skills", headers=auth, json={
        "name": "바탕화면 정리 메모", "description": "바탕화면 파일을 정리해 메모로 남길 때 쓴다",
        "triggers": ["바탕화면", "메모", "정리"], "body": "## 절차\n1. fs_list로 본다.\n" + ("본문 자세한 설명 " * 200),
    }).json()["skill"]
    assert created["slug"] == "바탕화면-정리-메모"

    fake_llm.script = [_plan("respond", text="네.")]
    sid, run_id = _start(client, auth, "안녕")
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    system = calls[0]["messages"][0]["content"]
    # v0.7.0: 일반 질문 프롬프트에는 스킬 카탈로그를 미리 넣지 않는다(온디맨드 검색)
    assert "바탕화면-정리-메모 — 바탕화면 정리 메모" not in system
    assert "[사용 가능한 스킬]" not in system
    assert "본문 자세한 설명" not in system
    assert "본문을 읽어 그 절차를 따른다" in system and "스킬 보강 필요" in system
    # 필요할 때 skill_search 도구가 같은 줄을 돌려준다(본문은 넣지 않는다)
    conn = connect(settings.db_path)
    try:
        found = skills.skill_search(conn, settings, "바탕화면 정리", limit=5)
    finally:
        conn.close()
    assert "- 바탕화면-정리-메모 — 바탕화면 정리 메모: 바탕화면 파일을 정리해 메모로 남길 때 쓴다 (트리거: 바탕화면, 메모, 정리)" in found["text"]
    assert "본문 자세한 설명" not in found["text"]


UPDATE_SKILL_JSON = json.dumps({
    "should_save": True,
    "update_slug": "바탕화면-메모",
    "name": "바탕화면 메모",
    "description": "바탕화면 파일을 목록으로 정리해 메모로 남길 때 쓴다",
    "triggers": ["바탕화면", "메모", "정리"],
    "body": "## 언제 쓰나\n바탕화면 파일을 정리해 메모로 남길 때.\n\n## 절차\n1. fs_list로 바탕화면 목록을 본다.\n"
            "2. fs_write로 메모 파일을 저장한다.\n\n## 주의\n- 허용 폴더 안에만 저장한다.\n- 새 함정: 한글 파일명은 UTF-8로 저장한다.",
}, ensure_ascii=False)


def test_reflection_improves_existing_skill_instead_of_creating_duplicate(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "todo.txt"; memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    created = client.post("/api/skills", headers=auth, json={
        "name": "바탕화면 메모", "description": "바탕화면 파일을 정리해 메모로 남길 때 쓴다",
        "triggers": ["바탕화면", "메모"],
        "body": "## 언제 쓰나\n바탕화면 파일을 정리해 메모로 남길 때.\n\n## 절차\n1. fs_list로 바탕화면 목록을 본다.\n2. fs_write로 메모 파일을 저장한다.",
    }).json()["skill"]
    assert created["slug"] == "바탕화면-메모" and created["version"] == 1

    fake_llm.script = _two_tool_script(work, memo) + [MEM_EMPTY, UPDATE_SKILL_JSON]
    sid, run_id = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_updated'", (run_id,)))
    assert events, "skill_updated 이벤트가 없습니다"
    payload = json.loads(events[0]["payload_json"])
    assert payload["slug"] == "바탕화면-메모" and payload["version"] == 2
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run_id,)) == []

    conn = connect(settings.db_path)
    try:
        updated = skills.read_skill(settings, "바탕화면-메모", conn)
    finally:
        conn.close()
    assert updated["version"] == 2 and updated["slug"] == "바탕화면-메모"
    assert "새 함정: 한글 파일명은 UTF-8로 저장한다" in updated["body"]     # 새 내용
    assert "fs_list로 바탕화면 목록을 본다" in updated["body"]              # 기존 내용 보존
    assert len(skills.scan_skills(settings)) == 1                          # 중복 스킬이 생기지 않는다

    # 스킬 판단용 LLM 요청에 기존 스킬 본문과 갱신 규칙이 들어 있었다
    sent = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"][-1]
    skill_system = sent["messages"][0]["content"]
    skill_user = sent["messages"][1]["content"]
    assert "update_slug" in skill_system and "만들지 말 것" in skill_system and "함정" in skill_system
    assert "- 바탕화면-메모 — 바탕화면 메모" in skill_user and "fs_list로 바탕화면 목록을 본다" in skill_user


def test_reflection_update_suggestion_in_ask_mode_does_not_write(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "todo.txt"; memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], skill_save_mode="ask")
    client.post("/api/skills", headers=auth, json={
        "name": "바탕화면 메모", "description": "바탕화면 파일을 정리해 메모로 남길 때 쓴다",
        "triggers": ["바탕화면"], "body": "## 절차\n1. fs_list로 본다.",
    })
    fake_llm.script = _two_tool_script(work, memo) + [MEM_EMPTY, UPDATE_SKILL_JSON]
    sid, run_id = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_suggested'", (run_id,)))
    assert events
    payload = json.loads(events[0]["payload_json"])
    assert payload["update_slug"] == "바탕화면-메모" and payload["update"] is True
    # ask 모드에서는 아직 파일을 고치지 않는다
    assert skills.read_skill(settings, "바탕화면-메모")["version"] == 1 and "새 함정" not in skills.read_skill(settings, "바탕화면-메모")["body"]


def test_reflection_uses_aux_model_when_configured(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "todo.txt"; memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], **{"llm.aux_model": {"provider": "custom", "model": "fake/model-b"}})
    fake_llm.script = _two_tool_script(work, memo) + [MEM_OK, SKILL_JSON]
    sid, run_id = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    assert _wait_for(lambda: _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_saved'", (run_id,)))

    calls = [(b if isinstance(b, dict) else json.loads(b))
             for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    models = [c.get("model") for c in calls]
    assert models[:4] == ["fake/model-a"] * 4        # 계획(본 대화: 도구 3 + respond)은 주 모델
    assert models[4:] == ["fake/model-b", "fake/model-b"]   # 기억·스킬 정리는 보조 모델

    usage = _db(settings, "SELECT purpose, model FROM llm_usage WHERE purpose IN ('memory', 'skill') ORDER BY purpose")
    assert {(r["purpose"], r["model"]) for r in usage} == {("memory", "fake/model-b"), ("skill", "fake/model-b")}


# ── B: 같은 도구·같은 인자 3회 실패 → 수정안 카드(자동 저장 금지) ──────────
FAILURE_UPDATE_JSON = json.dumps({
    "should_save": True,
    "update_slug": "메모-읽기",
    "name": "메모 읽기",
    "description": "메모 파일을 읽을 때 쓴다",
    "triggers": ["메모", "읽기"],
    "body": "## 언제 쓰나\n메모 파일을 읽을 때.\n\n## 절차\n1. fs_list로 폴더를 본다.\n2. fs_read로 읽는다.\n\n"
            "## 주의\n- 경로를 정확히 쓴다.\n- 파일이 없으면 fs_list로 먼저 확인한다.",
}, ensure_ascii=False)


def _fail_read_script(work, count):
    return [_plan("tool", tool="fs_read", args={"path": str(work / "missing.txt")}, thought="읽기") for _ in range(count)]


def test_repeated_same_failure_suggests_fix_card_without_auto_save(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])  # skill_save_mode 기본 auto
    created = client.post("/api/skills", headers=auth, json={
        "name": "메모 읽기", "description": "메모 파일을 읽을 때 쓴다", "triggers": ["메모"],
        "body": "## 절차\n1. fs_read로 읽는다.\n\n## 주의\n- 경로를 정확히 쓴다."}).json()["skill"]
    assert created["slug"] == "메모-읽기" and created["version"] == 1

    fake_llm.script = _fail_read_script(work, 3) + [
        _plan("respond", text="파일을 찾지 못했어요."), MEM_EMPTY, FAILURE_UPDATE_JSON]
    sid, run_id = _start(client, auth, "메모 파일을 읽어서 내용을 알려줘")
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 3

    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_suggested'", (run_id,)))
    assert events, "skill_suggested 이벤트가 없습니다"
    payload = json.loads(events[0]["payload_json"])
    assert payload["reason"] == "failures" and payload["update_slug"] == "메모-읽기" and payload["update"] is True
    assert "+- 파일이 없으면 fs_list로 먼저 확인한다." in payload["diff"] and " - 경로를 정확히 쓴다." in payload["diff"]
    assert payload["failures"][0]["tool"] == "fs_read" and payload["failures"][0]["count"] == 3
    assert "missing.txt" in payload["failures"][0]["args"]["path"] and payload["failures"][0]["errors"]

    # 저장 모드가 auto 여도 자동 저장/덮어쓰기는 하지 않는다
    assert skills.read_skill(settings, "메모-읽기")["version"] == 1
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type IN ('skill_updated','skill_saved')", (run_id,)) == []

    # 판단용 LLM 요청에 반복 실패 요약과 실패 문단이 들어갔다
    sent = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"][-1]
    assert "반복 실패" in sent["messages"][1]["content"] and "×3회 실패" in sent["messages"][1]["content"]
    assert "반복 실패가 있을 때" in sent["messages"][0]["content"]

    # 카드 [반영] → PUT API 로 버전 +1·스냅샷·새 주의 문구
    r = client.put("/api/skills/메모-읽기", headers=auth, json={
        "description": payload["description"], "body": payload["body"], "triggers": payload["triggers"]})
    assert r.status_code == 200
    updated = r.json()["skill"]
    assert updated["version"] == 2 and "파일이 없으면 fs_list로 먼저 확인한다" in updated["body"]
    versions = client.get("/api/skills/메모-읽기/versions", headers=auth).json()["versions"]
    assert [v["version"] for v in versions] == [2, 1]


def test_two_failures_do_not_suggest_skill_fix(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = _fail_read_script(work, 2) + [_plan("respond", text="못 찾았어요."), MEM_EMPTY]
    sid, run_id = _start(client, auth, "메모 파일을 찾아서 내용을 알려줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    assert _wait_for(lambda: _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'memory'"))
    time.sleep(0.2)
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'skill_suggested'", (run_id,)) == []
    assert skills.scan_skills(settings) == []
    assert _db(settings, "SELECT id FROM llm_usage WHERE purpose = 'skill'") == []  # 실패 2회 → 스킬 판단 자체를 안 함


# ── C: 기억 '물어보고 저장' 카드 ─────────────────────────────
def test_memory_save_mode_ask_suggests_candidates_and_apply_saves(reflect_client, auth, fake_llm, tmp_path):
    client, settings = reflect_client
    work = tmp_path / "work"; work.mkdir()
    memo = work / "todo.txt"; memo.write_text("장보기: 브로콜리", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], memory_save_mode="ask")
    assert client.get("/api/settings", headers=auth).json()["settings"]["memory_save_mode"] == "ask"

    fake_llm.script = _two_tool_script(work, memo) + [MEM_OK]
    sid, run_id = _start(client, auth, "바탕화면을 정리해서 메모로 남겨줘")
    assert _wait_run(client, auth, run_id)["status"] == "completed"

    events = _wait_for(lambda: _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'memory_suggested'", (run_id,)))
    assert events, "memory_suggested 이벤트가 없습니다"
    payload = json.loads(events[0]["payload_json"])
    assert payload["run_id"] == run_id
    assert payload["items"] == [{"kind": "preference", "text": "답변은 짧게", "pinned": True}]
    assert "파이썬을 배우는 중" in payload["memory_md_patch"]

    # ask 모드: 자동 저장 안 함
    assert memory.list_items(connect(settings.db_path)) == []
    assert "파이썬을 배우는 중" not in memory.read_memory_md(settings)
    assert _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'memory_saved'", (run_id,)) == []
    candidates = json.loads(_db(settings, "SELECT value_json FROM app_settings WHERE key = 'memory_candidates'")[0]["value_json"])
    assert candidates[0]["run_id"] == run_id and candidates[0]["items"][0]["text"] == "답변은 짧게"

    # 카드 [저장] → API 로 고른 항목·MEMORY.md 추가분 저장
    r = client.post("/api/memory/suggestions/apply", headers=auth, json={
        "run_id": run_id, "items": payload["items"], "memory_md_patch": payload["memory_md_patch"]})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["ok"] is True and res["count"] == 1 and res["texts"] == ["답변은 짧게"] and res["md_applied"] is True
    conn = connect(settings.db_path)
    try:
        items = memory.list_items(conn)
    finally:
        conn.close()
    assert [(i["kind"], i["text"], i["pinned"]) for i in items] == [("preference", "답변은 짧게", True)]
    assert "파이썬을 배우는 중" in memory.read_memory_md(settings)
    assert _db(settings, "SELECT value_json FROM app_settings WHERE key = 'memory_candidates'")[0]["value_json"] == "[]"

    # 민감정보 후보는 API 에서도 차단된다
    r = client.post("/api/memory/suggestions/apply", headers=auth, json={
        "items": [{"kind": "fact", "text": "내 주민번호는 900101-1234567 이다"}, {"kind": "fact", "text": "등산을 좋아한다"}]})
    assert r.status_code == 200
    res = r.json()
    assert res["count"] == 1 and res["texts"] == ["등산을 좋아한다"] and len(res["rejected"]) == 1
    assert client.post("/api/memory/suggestions/apply", json={"items": []}).status_code == 401


def test_memory_save_mode_setting_validation(client, auth):
    assert client.put("/api/settings", headers=auth, json={"memory_save_mode": "ask"}).status_code == 200
    assert client.get("/api/settings", headers=auth).json()["settings"]["memory_save_mode"] == "ask"
    assert client.put("/api/settings", headers=auth, json={"memory_save_mode": "always"}).status_code == 422
