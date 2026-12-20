"""장기 기억 — MEMORY.md + memory_items(FTS5·중복 금지·민감정보 차단·내보내기) (§7)."""

from __future__ import annotations

import pytest

from broccoli.core import memory
from broccoli.db.connection import connect


def test_memory_md_roundtrip_and_prompt_limit(settings):
    assert memory.read_memory_md(settings).startswith("# 장기 기억")
    res = memory.write_memory_md(settings, "# 장기 기억\n- 취미: 등산")
    assert res["ok"] is True and res["over_limit"] is False and res["chars"] > 10

    long_text = "# 장기 기억\n" + "\n".join(f"- 항목 {i} " + "가" * 40 for i in range(80))
    res = memory.write_memory_md(settings, long_text)
    assert res["over_limit"] is True
    conn = connect(settings.db_path)
    try:
        prompt_text = memory.memory_prompt_text(conn, settings)
        assert "앞 1,500자" not in prompt_text
        assert len(prompt_text) < memory.MEMORY_PROMPT_LIMIT + 200
        assert prompt_text.startswith("# 장기 기억")
    finally:
        conn.close()


def test_add_item_validation_dedupe_and_sensitive_block(settings):
    conn = connect(settings.db_path)
    try:
        item = memory.add_item(conn, "preference", "답변은 짧고 결론 먼저가 좋다")
        assert item["deduped"] is False and item["pinned"] is False and item["kind"] == "preference"
        assert item["id"].startswith("mem_")

        dup = memory.add_item(conn, "preference", "답변은 짧고 결론 먼저가 좋다", pinned=True)
        assert dup["deduped"] is True and dup["id"] == item["id"] and dup["pinned"] is True
        assert len(memory.list_items(conn)) == 1

        near = memory.add_item(conn, "preference", "답변은 짧고 결론 먼저가 좋습니다")
        assert near["deduped"] is True and len(memory.list_items(conn)) == 1  # 유사도 0.9 이상

        with pytest.raises(memory.MemoryError):
            memory.add_item(conn, "fact", "   ")
        with pytest.raises(memory.MemoryError):
            memory.add_item(conn, "fact", "가" * 201)
        with pytest.raises(memory.MemoryError):
            memory.add_item(conn, "mood", "기분")
        for secret in ("내 주민번호는 900101-1234567 이다", "카드 1234-5678-9012-3456", "sk-abcdefgh" + "ijklmnop1234",
                       "비밀번호: hunter2", "api_key=abcdef123456", "계좌 110-123-456789"):
            with pytest.raises(memory.MemoryError):
                memory.add_item(conn, "fact", secret)
        assert len(memory.list_items(conn)) == 1
    finally:
        conn.close()


def test_search_fts_prefix_and_fallback(settings):
    conn = connect(settings.db_path)
    try:
        memory.add_item(conn, "project", "검색 앱 만들기: M1 대화와 도구까지 동작")
        memory.add_item(conn, "fact", "파이썬 자동화를 배우는 중")
        memory.add_item(conn, "rule", "파일을 물어보지 않고 지우지 않는다")
        hits = memory.search_items(conn, "파이썬")
        assert [h["text"] for h in hits] == ["파이썬 자동화를 배우는 중"]
        hits2 = memory.search_items(conn, "파일")
        assert any("지우지 않는다" in h["text"] for h in hits2)
        assert memory.search_items(conn, "") == []
        assert memory.search_items(conn, "없는단어xyz") == []
        # LIKE 폴백 경로(FTS 결과가 없을 때도 동작)
        assert len(memory.search_items(conn, "자동화를")) == 1
    finally:
        conn.close()


def test_pinned_items_go_into_prompt_and_export_clear(settings):
    conn = connect(settings.db_path)
    try:
        memory.write_memory_md(settings, "# 장기 기억\n\n## 나에 대해서\n- 등산을 좋아한다")
        memory.add_item(conn, "preference", "답변은 반말로", pinned=True)
        memory.add_item(conn, "fact", "파이썬을 배우는 중")
        text = memory.memory_prompt_text(conn, settings)
        assert "등산을 좋아한다" in text and "항상 기억할 것(고정)" in text and "답변은 반말로" in text

        exported = memory.export_md(conn, settings)
        assert "# 장기 기억" in exported and "## 기억 항목" in exported
        assert "답변은 반말로" in exported and "[고정]" in exported and "파이썬을 배우는 중" in exported

        item = memory.list_items(conn)[0]
        assert memory.update_item(conn, item["id"], text="답변은 아주 짧게", pinned=False)["pinned"] is False
        assert memory.update_item(conn, "mem_nope", text="x") is None

        memory.clear_all(conn, settings)
        assert memory.list_items(conn) == []
        assert memory.read_memory_md(settings) == memory.MEMORY_HEADER
    finally:
        conn.close()


def test_memory_api_flow(client, auth):
    r = client.get("/api/memory", headers=auth)
    assert r.status_code == 200 and r.json()["over_limit"] is False

    r = client.put("/api/memory", headers=auth, json={"content": "# 장기 기억\n- 커피를 좋아한다"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert "커피를 좋아한다" in client.get("/api/memory", headers=auth).json()["content"]

    r = client.post("/api/memory/items", headers=auth, json={"kind": "preference", "text": "아침엔 조용히 일한다"})
    assert r.status_code == 201 and r.json()["deduped"] is False
    item_id = r.json()["item"]["id"]

    r = client.post("/api/memory/items", headers=auth, json={"kind": "preference", "text": "아침엔 조용히 일한다"})
    assert r.status_code == 201 and r.json()["deduped"] is True

    r = client.post("/api/memory/items", headers=auth, json={"kind": "fact", "text": "sk-abcdefghijklmnop"})
    assert r.status_code == 422 and "민감정보" in r.json()["error"]["message"]
    r = client.post("/api/memory/items", headers=auth, json={"kind": "fact", "text": ""})
    assert r.status_code == 422

    items = client.get("/api/memory/items", headers=auth).json()
    assert items["count"] == 1
    found = client.get("/api/memory/items?query=조용히", headers=auth).json()
    assert found["count"] == 1 and found["items"][0]["id"] == item_id

    r = client.patch(f"/api/memory/items/{item_id}", headers=auth, json={"pinned": True, "text": "아침엔 조용히 일한다"})
    assert r.status_code == 200 and r.json()["item"]["pinned"] is True
    assert client.patch("/api/memory/items/mem_nope", headers=auth, json={"pinned": True}).status_code == 404

    exp = client.get("/api/memory/export", headers=auth)
    assert exp.status_code == 200 and "아침엔 조용히 일한다" in exp.text
    assert "attachment" in exp.headers.get("content-disposition", "")

    assert client.delete(f"/api/memory/items/{item_id}", headers=auth).json()["ok"] is True
    assert client.delete(f"/api/memory/items/{item_id}", headers=auth).status_code == 404
    assert client.post("/api/memory/clear", headers=auth).json()["ok"] is True
    assert client.get("/api/memory/items", headers=auth).json()["count"] == 0
