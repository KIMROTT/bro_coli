"""긴 대화 요약 압축 + 보조 모델(aux) 슬롯."""

from __future__ import annotations

import json
import time
from pathlib import Path

from broccoli.core import compression
from broccoli.db import repo
from broccoli.db.connection import connect


def _long(i: int) -> str:
    return f"옛날이야기-{i:03d} " + "내용 " * 100


def test_maybe_compress_summarizes_old_messages_and_remembers_cursor(tmp_path: Path, settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "긴 대화")
        for i in range(26):
            repo.add_message(conn, session["id"], "user" if i % 2 == 0 else "assistant", _long(i))
        calls = []

        def summarize(previous: str, transcript: str) -> str:
            calls.append((previous, transcript))
            return "요약: 예산 4200만원, 보고서 마감은 3월"

        info = compression.maybe_compress(conn, session["id"], summarize=summarize)
        # M3-2: 기본 protect_first_n=3 — 첫 3개 메시지는 요약하지 않는다
        assert info is not None and info["count"] == 11 and info["text"].startswith("요약: 예산")
        previous, transcript = calls[0]
        assert previous == ""
        assert "옛날이야기-000" not in transcript and "옛날이야기-002" not in transcript   # 첫 3개는 보호
        assert "옛날이야기-003" in transcript and "옛날이야기-013" in transcript   # 오래된 것부터 11개
        assert "옛날이야기-014" not in transcript                               # 최근 12개는 원문 유지
        stored = compression.get_summary(conn, session["id"])
        assert stored["text"].startswith("요약: 예산") and stored["upto_id"]
        ids = [m["id"] for m in repo.list_messages(conn, session["id"], limit=200) if m["role"] in ("user", "assistant")]
        assert stored["upto_id"] == ids[13]                                    # 14번째 메시지까지 포함

        # 바로 다시 불러도 새로 요약할 게 없다(최근 12개뿐)
        assert compression.maybe_compress(conn, session["id"], summarize=summarize) is None

        # 새 메시지가 쌓이면 '지난 요약 + 새 오래된 메시지'를 합쳐 다시 요약
        for i in range(26, 38):
            repo.add_message(conn, session["id"], "user" if i % 2 == 0 else "assistant", _long(i))
        info2 = compression.maybe_compress(conn, session["id"], summarize=summarize)
        assert info2 is not None and info2["count"] == 12
        previous2, transcript2 = calls[1]
        assert previous2.startswith("요약: 예산")       # 지난 요약을 합쳐 다시 쓴다
        assert "옛날이야기-014" in transcript2 and "옛날이야기-025" in transcript2 and "옛날이야기-026" not in transcript2

        compression.clear_summary(conn, session["id"])
        assert compression.get_summary(conn, session["id"]) == {"upto_id": "", "text": ""}
    finally:
        conn.close()


def test_maybe_compress_skips_when_too_short_or_few(tmp_path: Path, settings):
    conn = connect(settings.db_path)
    try:
        session = repo.create_session(conn, "짧은 대화")
        for i in range(26):
            repo.add_message(conn, session["id"], "user" if i % 2 == 0 else "assistant", f"안녕 {i}")
        called = []
        assert compression.maybe_compress(conn, session["id"], summarize=lambda p, t: called.append(1) or "요약") is None
        assert called == []          # 글자 수가 3,000자 미만이면 요약 호출 자체를 안 한다

        s2 = repo.create_session(conn, "적은 대화")
        for i in range(14):
            repo.add_message(conn, s2["id"], "user" if i % 2 == 0 else "assistant", _long(i))
        assert compression.maybe_compress(conn, s2["id"], summarize=lambda p, t: "요약") is None  # 최근 12개 빼면 2개뿐
    finally:
        conn.close()


def test_prompt_includes_conversation_summary_section():
    from broccoli.core import prompts

    without = prompts.build_system_prompt(goal="안녕")
    assert "이전 대화 요약" not in without
    with_summary = prompts.build_system_prompt(goal="이어서 하자", conversation_summary="예산은 4200만원으로 정했음")
    assert "## 이전 대화 요약 (오래된 메시지는 압축됨)" in with_summary and "예산은 4200만원으로 정했음" in with_summary
    # v0.6.4: 장기 기억도 동적 꼬리로 옮겨 카탈로그(스킬·도구) 뒤에 둔다 — 대화 요약보다 앞
    assert with_summary.index("## 사용 가능한 스킬") < with_summary.index("## 장기 기억") < with_summary.index("## 이전 대화 요약")


def test_aux_model_setting_api(client, auth):
    assert client.put("/api/settings", headers=auth, json={"llm.aux_model": "not-a-dict"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"llm.aux_model": {"provider": "nope", "model": "x"}}).status_code == 422
    ok = client.put("/api/settings", headers=auth, json={"llm.aux_model": {"provider": "custom", "model": "fake/model-b"}})
    assert ok.status_code == 200 and ok.json()["settings"]["llm.aux_model"] == {"provider": "custom", "model": "fake/model-b"}
    cleared = client.put("/api/settings", headers=auth, json={"llm.aux_model": None})
    assert cleared.status_code == 200 and cleared.json()["settings"].get("llm.aux_model") is None


# ── 실행기 통합(가짜 LLM) ───────────────────────────────────
def _setup(client, auth, fake_llm, **extra):
    payload = {"llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
               "llm.primary_model": {"provider": "custom", "model": "fake/model-a"}}
    payload.update(extra)
    assert client.put("/api/settings", headers=auth, json=payload).status_code == 200


def test_runner_compresses_long_history_with_aux_model(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm, **{"llm.aux_model": {"provider": "custom", "model": "fake/model-b"}})
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    conn = connect(settings.db_path)
    try:
        for i in range(26):
            repo.add_message(conn, sid, "user" if i % 2 == 0 else "assistant", _long(i))
    finally:
        conn.close()

    fake_llm.script = [
        "오래된 대화 요약: 예산 4200만원, 보고서 마감은 3월",            # 압축 호출(보조 모델)
        json.dumps({"action": "respond", "text": "네, 예산 4200만원 기억하고 있어요."}, ensure_ascii=False),
    ]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "우리 예산 얼마였지?"}).json()["run_id"]
    deadline = time.time() + 8.0
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in ("completed", "failed", "canceled"):
            break
        time.sleep(0.04)
    assert status["status"] == "completed", status

    calls = [(b if isinstance(b, dict) else json.loads(b))
             for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 2
    compress_call, chat_call = calls
    assert compress_call["model"] == "fake/model-b"          # 압축은 보조 모델로
    assert "긴 대화의 앞부분을 요약" in compress_call["messages"][0]["content"]
    assert "옛날이야기-000" not in compress_call["messages"][1]["content"]   # M3-2: 첫 3개는 보호
    assert "옛날이야기-003" in compress_call["messages"][1]["content"]
    assert chat_call["model"] == "fake/model-a"              # 본 대화는 주 모델
    system = chat_call["messages"][0]["content"]
    assert "## 이전 대화 요약 (오래된 메시지는 압축됨)" in system and "예산 4200만원, 보고서 마감은 3월" in system
    sent_text = json.dumps(chat_call["messages"], ensure_ascii=False)
    assert "옛날이야기-000" not in sent_text and "옛날이야기-013" not in sent_text   # 옛 메시지는 원문 대신 요약으로
    assert "옛날이야기-025" in sent_text                                            # 최근 메시지는 원문 유지
    assert "우리 예산 얼마였지?" in sent_text

    conn = connect(settings.db_path)
    try:
        row = conn.execute("SELECT model, purpose FROM llm_usage WHERE purpose = 'compress'").fetchone()
        events = [r["type"] for r in conn.execute("SELECT type FROM run_events WHERE run_id = ?", (run_id,)).fetchall()]
    finally:
        conn.close()
    assert row["model"] == "fake/model-b"
    assert "notice" in events
