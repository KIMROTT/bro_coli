"""M4-14: reflection 기억 엄선 — 일회성 질문·잡담 저장 금지, 유사 기억 병합·갱신."""

from __future__ import annotations

import json

import pytest

from broccoli.config import Settings
from broccoli.core import memory, reflection
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db

TEST_TOKEN = "test-launch-token-1234567890"


def _make_run(tmp_path, user_text="요청", reply="응답"):
    s = Settings(data_dir=tmp_path / "refl", token=TEST_TOKEN, reflection_enabled=False, scheduler_enabled=False)
    init_db(s.db_path)
    conn = connect(s.db_path)
    sess = repo.create_session(conn, "대화")
    repo.add_message(conn, sess["id"], "user", user_text)
    repo.add_message(conn, sess["id"], "assistant", reply)
    run = repo.create_run(conn, sess["id"], user_text)
    # v0.6.2 T4: 도구 0회 실행은 기억 추출 게이트에서 빠지므로 기본으로 성공한 도구 호출 1건을 둔다
    repo.add_tool_call(conn, run["id"], 0, "fs_list", {}, "h_refl", status="succeeded")
    return s, conn, run


def test_prompt_has_strict_selection_rules_and_merge_contract():
    p = reflection.MEMORY_PROMPT
    for needle in ("다음 대화에서도 계속 쓸 장기 정보", "물어봄", "요청함", "일회성 질문·요청", "길찾기", "사행시",
                   "빈 배열", "memory_md_patch 는 빈 문자열", "update_id", "병합/갱신", "억지로 만들지 않는다"):
        assert needle in p, needle


def test_one_off_filter_rejects_conversation_history_but_keeps_long_term():
    for bad in ("사용자가 맛집을 물어봄", "사용자가 사행시를 요청함", "사용자가 파이썬 설치 여부를 확인함",
                "사용자가 강남역 길찾기를 요청함", "오늘 날씨를 알려달라고 함", "사용자가 파일 개수를 검색함",
                "이번 대화에서 간단히 인사함", "사용자가 뉴스 조회를 질문함", ""):
        assert reflection.is_one_off_memory(bad), bad
    for good in ("답변은 짧게", "파이썬 자동화를 배우는 중", "파일을 묻지 않고 지우지 않는다",
                 "사용자는 아침형 인간이다", "프로젝트: 브로콜리 v2 데스크톱 앱 개발 중", "존댓말을 선호한다"):
        assert not reflection.is_one_off_memory(good), good


def test_extract_memory_returns_empty_when_only_one_off(tmp_path, monkeypatch):
    s, conn, run = _make_run(tmp_path, "강남역까지 길찾기 알려줘", "2호선 타세요")
    try:
        reply = {"items": [
            {"kind": "fact", "text": "사용자가 강남역 길찾기를 요청함"},
            {"kind": "fact", "text": "사용자가 사행시를 요청함"},
            {"kind": "fact", "text": "사용자가 파이썬 설치 여부를 확인함"},
        ], "memory_md_patch": "## 오늘\n- 사용자가 길찾기를 물어봄\n- 이미지 1장 요청"}
        monkeypatch.setattr(reflection, "_call_json", lambda *a, **k: reply)
        saved = reflection._extract_memory(s, conn, run)
        assert saved == []
        assert memory.list_items(conn) == []
        assert memory.read_memory_md(s) == memory.MEMORY_HEADER
        events = conn.execute("SELECT * FROM run_events WHERE run_id = ? AND type = 'memory_saved'", (run["id"],)).fetchall()
        assert events == []
    finally:
        conn.close()


def test_extract_memory_keeps_long_term_and_filters_mixed_patch(tmp_path, monkeypatch):
    s, conn, run = _make_run(tmp_path, "나는 파이썬 자동화를 배우는 중이고 답변은 짧게 해줘")
    try:
        reply = {"items": [
            {"kind": "preference", "text": "답변은 짧게", "pinned": True},
            {"kind": "project", "text": "파이썬 자동화를 배우는 중"},
            {"kind": "fact", "text": "사용자가 맛집을 물어봄"},
        ], "memory_md_patch": "## 나에 대해서\n- 파이썬 자동화를 배우는 중\n- 사용자가 사행시를 요청함"}
        monkeypatch.setattr(reflection, "_call_json", lambda *a, **k: reply)
        saved = reflection._extract_memory(s, conn, run)
        texts = sorted(i["text"] for i in memory.list_items(conn))
        assert texts == ["답변은 짧게", "파이썬 자동화를 배우는 중"]
        md = memory.read_memory_md(s)
        assert "파이썬 자동화를 배우는 중" in md and "사행시" not in md and "물어봄" not in md
        assert len(saved) == 2
    finally:
        conn.close()


def test_extract_memory_updates_similar_via_update_id_and_merges(tmp_path, monkeypatch):
    s, conn, run = _make_run(tmp_path, "답변은 짧고 결론부터 말해줘")
    try:
        first = memory.add_item(conn, "preference", "답변은 짧게")
        payload = [
            {"kind": "preference", "text": "답변은 짧고 결론부터 말한다", "pinned": True, "update_id": first["id"]},
        ]
        monkeypatch.setattr(reflection, "_call_json", lambda *a, **k: {"items": payload, "memory_md_patch": ""})
        reflection._extract_memory(s, conn, run)
        items = memory.list_items(conn)
        assert len(items) == 1 and items[0]["id"] == first["id"]
        assert items[0]["text"] == "답변은 짧고 결론부터 말한다" and items[0]["pinned"] is True
        # update_id 없이 비슷한 새 문장이 와도 새로 만들지 않고 병합한다
        monkeypatch.setattr(reflection, "_call_json", lambda *a, **k: {
            "items": [{"kind": "preference", "text": "답변은 짧고 결론부터 말하고 근거는 뒤에 붙인다"}], "memory_md_patch": ""})
        reflection._extract_memory(s, conn, run)
        items = memory.list_items(conn)
        assert len(items) == 1 and "근거는 뒤에" in items[0]["text"]
        # 전혀 다른 장기 정보는 새 항목으로 추가
        memory.add_item(conn, "fact", "고양이 두 마리를 키운다")
        assert len(memory.list_items(conn)) == 2
    finally:
        conn.close()


def test_extract_memory_ask_mode_keeps_update_id_and_apply_updates(tmp_path, monkeypatch):
    s, conn, run = _make_run(tmp_path, "앞으로 답변은 아주 짧게 해 주세요")
    try:
        repo.set_setting(conn, "memory_save_mode", "ask")
        existing = memory.add_item(conn, "preference", "답변은 짧게")
        monkeypatch.setattr(reflection, "_call_json", lambda *a, **k: {
            "items": [{"kind": "preference", "text": "답변은 아주 짧게", "update_id": existing["id"]},
                      {"kind": "fact", "text": "사용자가 사행시를 요청함"}], "memory_md_patch": ""})
        reflection._extract_memory(s, conn, run)
        cands = repo.get_setting(conn, "memory_candidates", [])
        assert len(cands) == 1 and len(cands[0]["items"]) == 1
        cand = cands[0]["items"][0]
        assert cand["text"] == "답변은 아주 짧게" and cand["update_id"] == existing["id"]
        res = memory.apply_candidates(conn, s, [cand])
        assert len(res["saved"]) == 0 and res["deduped"] == 1
        items = memory.list_items(conn)
        assert len(items) == 1 and items[0]["id"] == existing["id"] and items[0]["text"] == "답변은 아주 짧게"
    finally:
        conn.close()
