"""대화 검색(Ctrl+K) · 이름 변경 — GET /api/search, PATCH /api/sessions/{id} (M2-5A)."""

from __future__ import annotations

from broccoli.db import repo
from broccoli.db.connection import connect


def _seed(conn):
    s1 = repo.create_session(conn, "예산 정리 회의")
    s2 = repo.create_session(conn, "여행 계획")
    repo.add_message(conn, s1["id"], "user", "다음 주 마케팅 예산 회의 자료를 준비해줘")
    repo.add_message(conn, s1["id"], "assistant", "예산안 초안을 만들었어요. 광고비 4200만원 항목을 확인해 주세요.")
    repo.add_message(conn, s2["id"], "user", "제주도 여행 일정을 짜줘")
    repo.add_message(conn, s2["id"], "assistant", "first day: beach, second day: mountain")
    return s1, s2


def test_repo_search_korean_english_prefix_and_title(settings):
    conn = connect(settings.db_path)
    try:
        s1, s2 = _seed(conn)
        hits = repo.search_conversations(conn, "예산")
        assert hits[0]["matched"] == "title" and hits[0]["session_id"] == s1["id"]
        msg = [h for h in hits if h["matched"] == "message"]
        assert msg and any("예산안" in h["snippet"] for h in msg)
        assert {h["role"] for h in msg if "예산안" in h["snippet"]} == {"assistant"}

        # 어절 접두 매칭(한국어 조사가 붙어도 잡힘)
        assert any("제주도" in h["snippet"] for h in repo.search_conversations(conn, "제주"))
        assert any("mountain" in h["snippet"] for h in repo.search_conversations(conn, "mount"))
        # 여러 단어는 모두 들어 있는 메시지만
        both = repo.search_conversations(conn, "광고비 4200")
        assert len(both) == 1 and "광고비" in both[0]["snippet"]
        assert repo.search_conversations(conn, "광고비 없는말") == []
        assert repo.search_conversations(conn, "없는단어xyz") == []
        assert repo.search_conversations(conn, "   ") == []
        # 제목 일치에는 메시지 일치도 함께 붙는다
        assert any(h["matched"] == "message" and h["session_id"] == s1["id"] for h in hits)
        assert s2["id"] in {h["session_id"] for h in repo.search_conversations(conn, "여행")}

        # LIKE 폴백(FTS 테이블이 없거나 MATCH 가 실패해도 검색된다)
        conn.execute("DROP TABLE messages_fts")
        like_hits = repo.search_conversations(conn, "예산안")
        assert any(h["matched"] == "message" and "예산안" in h["snippet"] for h in like_hits)
        assert repo.search_conversations(conn, "mount") and repo.search_conversations(conn, "없는단어xyz") == []
        # LIKE 특수문자는 글자 그대로 찾는다
        assert repo.search_conversations(conn, "%") == []
    finally:
        conn.close()


def test_search_api_and_auth(client, auth, settings):
    conn = connect(settings.db_path)
    try:
        s1, _s2 = _seed(conn)
    finally:
        conn.close()

    r = client.get("/api/search", headers=auth, params={"q": "예산"})
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == len(data["results"]) >= 2
    assert any(x["session_id"] == s1["id"] and x["matched"] == "title" and x["title"] == "예산 정리 회의" for x in data["results"])
    message_hits = [x for x in data["results"] if x["matched"] == "message"]
    assert message_hits and all(x["message_id"] and x["updated_at"] and x["snippet"] for x in message_hits)

    assert client.get("/api/search", headers=auth, params={"q": "없는단어xyz"}).json()["count"] == 0
    assert client.get("/api/search", headers=auth, params={"q": ""}).json()["count"] == 0
    assert client.get("/api/search", headers=auth, params={"q": "예산", "limit": 1}).json()["count"] == 1
    assert client.get("/api/search", params={"q": "예산"}).status_code == 401


def test_session_rename_api_and_limits(client, auth):
    sid = client.post("/api/sessions", headers=auth, json={"title": "처음 이름"}).json()["id"]

    r = client.patch(f"/api/sessions/{sid}", headers=auth, json={"title": "  바뀐 이름  "})
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["session"]["title"] == "바뀐 이름"
    rows = client.get("/api/sessions", headers=auth).json()
    assert rows[0]["id"] == sid and rows[0]["title"] == "바뀐 이름"
    # 제목으로도 찾힌다
    assert any(x["session_id"] == sid for x in client.get("/api/search", headers=auth, params={"q": "바뀐"}).json()["results"])

    assert client.patch(f"/api/sessions/{sid}", headers=auth, json={"title": "   "}).status_code == 422
    assert client.patch(f"/api/sessions/{sid}", headers=auth, json={"title": "가" * 81}).status_code == 422
    ok80 = client.patch(f"/api/sessions/{sid}", headers=auth, json={"title": "가" * 80})
    assert ok80.status_code == 200 and ok80.json()["session"]["title"] == "가" * 80

    assert client.patch("/api/sessions/s_nope", headers=auth, json={"title": "x"}).status_code == 404
    assert client.patch(f"/api/sessions/{sid}", json={"title": "x"}).status_code == 401
