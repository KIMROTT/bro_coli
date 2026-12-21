"""승인 카드 '이번 대화 동안 허용'(allow_for_session, M2-4D).

- 범위: 승인 모드의 fs_write(같은 부모 폴더)·http_request 쓰기(같은 호스트+메서드)만. 삭제·셸은 항상 묻는다.
- 저장: 프로세스 메모리(세션 id 별) — 세션이 바뀌면 자동 해제, 앱을 다시 켜면 사라진다.
"""

from __future__ import annotations

import json
import time

from broccoli.core import policy
from broccoli.db.connection import connect

from test_http import echo  # noqa: F401 — 로컬 에코 서버 픽스처 재사용


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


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


TERMINAL = ("completed", "failed", "canceled")


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=8.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.04)
    return status


def _sse(client, auth, run_id):
    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events", headers=auth) as resp:
        assert resp.status_code == 200
        etype = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                etype = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                events.append((etype, json.loads(line.split(":", 1)[1].strip())))
    return events


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


# ── 정책 단위 ────────────────────────────────────────────────
def test_session_scope_fs_write_same_parent_folder_only(tmp_path):
    dir_a, dir_b = tmp_path / "a", tmp_path / "b"
    k1 = policy.session_scope("fs_write", {"path": str(dir_a / "one.txt")})
    k2 = policy.session_scope("fs_write", {"path": str(dir_a / "two.md")})
    k3 = policy.session_scope("fs_write", {"path": str(dir_a / "sub" / "three.txt")})
    k4 = policy.session_scope("fs_write", {"path": str(dir_b / "one.txt")})
    assert k1 is not None and k1 == k2 and k1 != k3 and k1 != k4
    assert policy.session_scope("fs_write", {"path": "relative.txt"}) is None
    assert policy.session_scope("fs_write", {}) is None


def test_session_scope_http_write_same_host_and_method():
    post = policy.session_scope("http_request", {"url": "https://api.example.com/v1/a", "method": "POST"})
    post2 = policy.session_scope("http_request", {"url": "https://API.EXAMPLE.com/v2/b?x=1", "method": "post"})
    put = policy.session_scope("http_request", {"url": "https://api.example.com/v1/a", "method": "PUT"})
    other = policy.session_scope("http_request", {"url": "https://other.example.com/v1/a", "method": "POST"})
    get = policy.session_scope("http_request", {"url": "https://api.example.com/v1/a", "method": "GET"})
    assert post is not None and post == post2 and post != put and post != other and get is None
    # 삭제·셸은 세션 허용 옵션 자체가 없다
    assert policy.session_scope("fs_delete", {"path": "C:/x/a.txt"}) is None
    assert policy.session_scope("shell_exec", {"command": "dir"}) is None


def test_check_with_session_allow_and_store(tmp_path):
    policy.clear_session_allow()
    a_file, a_other, b_file = tmp_path / "a" / "f.txt", tmp_path / "a" / "g.txt", tmp_path / "b" / "g.txt"
    try:
        key = policy.session_scope("fs_write", {"path": str(a_file)})
        # 기억 전에는 승인 필요
        assert policy.check("fs_write", {"path": str(a_other)}, mode="approve",
                            session_allow=policy.session_allow_for("s1"))[0] == policy.VERDICT_APPROVAL
        policy.remember_session_allow("s1", key)
        allow = policy.session_allow_for("s1")
        assert policy.check("fs_write", {"path": str(a_other)}, mode="approve", session_allow=allow)[0] == policy.VERDICT_ALLOW
        assert policy.check("fs_write", {"path": str(b_file)}, mode="approve", session_allow=allow)[0] == policy.VERDICT_APPROVAL
        assert policy.session_allow_for("s2") == frozenset()
        # 읽기 전용은 세션 허용이 있어도 거부, 삭제·셸은 그대로 승인 필요
        assert policy.check("fs_write", {"path": str(a_other)}, mode="readonly", session_allow=allow)[0] == policy.VERDICT_DENY
        assert policy.check("fs_delete", {"path": str(a_other)}, mode="approve", session_allow=allow)[0] == policy.VERDICT_APPROVAL
        assert policy.check("shell_exec", {"command": "dir"}, mode="approve", session_allow=allow)[0] == policy.VERDICT_APPROVAL

        policy.remember_session_allow("s1", policy.session_scope("http_request", {"url": "https://api.example.com/a", "method": "POST"}))
        allow = policy.session_allow_for("s1")
        assert policy.check("http_request", {"url": "https://api.example.com/b", "method": "POST"}, mode="approve", session_allow=allow)[0] == policy.VERDICT_ALLOW
        assert policy.check("http_request", {"url": "https://api.example.com/b", "method": "DELETE"}, mode="approve", session_allow=allow)[0] == policy.VERDICT_APPROVAL
        assert policy.check("http_request", {"url": "https://other.example.com/b", "method": "POST"}, mode="approve", session_allow=allow)[0] == policy.VERDICT_APPROVAL
        assert policy.check("http_request", {"url": "https://api.example.com/b", "method": "POST"}, mode="readonly", session_allow=allow)[0] == policy.VERDICT_DENY

        policy.clear_session_allow("s1")
        assert policy.session_allow_for("s1") == frozenset()
    finally:
        policy.clear_session_allow()


# ── v0.8.0 회귀: smart 모드도 세션·영구 허용을 적용한다 ──────────────
def test_smart_mode_honors_session_and_persistent_allow_but_not_protected_or_outside(tmp_path):
    from broccoli.config import Settings
    from broccoli.db.migrate import init_db

    work, other, outside = tmp_path / "work", tmp_path / "other", tmp_path / "outside"
    for folder in (work, other, outside):
        folder.mkdir()
    policy.clear_session_allow()
    try:
        target = work / "sub" / "a.txt"
        key = policy.session_scope("fs_write", {"path": str(target)})
        assert key
        policy.remember_session_allow("s-smart", key)
        allow = policy.session_allow_for("s-smart")
        # 같은 부모 폴더(session_scope)는 smart 에서도 통과
        assert policy.check("fs_write", {"path": str(work / "sub" / "b.txt")}, mode="smart",
                            session_allow=allow)[0] == policy.VERDICT_ALLOW
        # 허용 폴더 전체 범위(fs_edit:allowed_roots)도 통과
        policy.remember_session_allow("s-smart", "fs_edit:allowed_roots")
        allow = policy.session_allow_for("s-smart")
        assert policy.check("fs_write", {"path": str(other / "c.txt")}, mode="smart",
                            allowed_folders=[str(work), str(other)], session_allow=allow)[0] == policy.VERDICT_ALLOW
        # 허용 폴더 밖·보호 파일은 여전히 승인
        assert policy.check("fs_write", {"path": str(outside / "d.txt")}, mode="smart",
                            allowed_folders=[str(work), str(other)], session_allow=allow)[0] == policy.VERDICT_APPROVAL
        s = Settings(data_dir=tmp_path / "data", token="t")
        init_db(s.db_path)
        prot = policy.protected_spec(s)
        assert policy.check("fs_write", {"path": str(s.data_dir / "SOUL.md")}, mode="smart",
                            allowed_folders=[str(s.data_dir)], session_allow=allow, protected=prot)[0] == policy.VERDICT_DENY
        # persistent_allow 도 smart 에서 통과
        pkey = policy.persistent_scope("fs_write", {"path": str(outside / "p.txt")})
        assert pkey
        assert policy.check("fs_write", {"path": str(outside / "q.txt")}, mode="smart",
                            persistent_allow=[pkey])[0] == policy.VERDICT_ALLOW
    finally:
        policy.clear_session_allow()


# ── 실행기 통합 ──────────────────────────────────────────────
def test_allow_for_session_skips_cards_across_allowed_folders(client, auth, fake_llm, tmp_path, settings):
    """D3: [이 대화에서 자동 허용]은 허용 폴더 안 파일 수정 전체(fs_write·fs_mkdir 등)를 기억한다."""
    work = tmp_path / "work"; work.mkdir()
    other = tmp_path / "other"; other.mkdir()
    outside = tmp_path / "outside"; outside.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work), str(other)])
    a, b, c = work / "a.txt", work / "sub" / "b.txt", other / "c.txt"
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(a), "content": "하나"}, thought="쓰기"),
        _plan("tool", tool="fs_mkdir", args={"path": str(work / "newdir")}, thought="폴더"),
        _plan("tool", tool="fs_write", args={"path": str(b), "content": "둘"}, thought="다른 경로"),
        _plan("tool", tool="fs_write", args={"path": str(c), "content": "셋"}, thought="다른 허용 폴더"),
        _plan("respond", text="다 썼어요."),
    ]
    sid, run_id = _start(client, auth, "파일 써줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    first = [d for t, d in _sse(client, auth, run_id) if t == "approval"][-1]
    assert first["tool"] == "fs_write" and first["allow_for_session"] is True
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={
        "approval_id": first["approval_id"], "decision": "approved", "allow_for_session": True})
    assert r.status_code == 200
    status = _wait(client, auth, run_id, TERMINAL)
    assert status["status"] == "completed"
    assert a.read_text(encoding="utf-8") == "하나" and b.read_text(encoding="utf-8") == "둘" and c.read_text(encoding="utf-8") == "셋"
    approvals = _db(settings, "SELECT id FROM approvals")
    assert len(approvals) == 1  # 허용 폴더 안 수정 전체가 카드 없이 실행됐다

    # 새 세션에서는 다시 카드
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(work / "d.txt"), "content": "넷"}, thought="쓰기"),
        _plan("respond", text="썼어요."),
    ]
    sid2, run2 = _start(client, auth, "또 써줘")
    assert sid2 != sid
    assert _wait(client, auth, run2, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    card2 = [d for t, d in _sse(client, auth, run2) if t == "approval"][0]
    assert card2["allow_for_session"] is True and "d.txt" in card2["summary"]
    client.post(f"/api/runs/{run2}/approvals", headers=auth, json={
        "approval_id": card2["approval_id"], "decision": "approved"})
    assert _wait(client, auth, run2)["status"] == "completed"
    policy.remember_session_allow(sid, "fs_edit:allowed_roots")
    assert policy.session_allow_for(sid)
    client.delete(f"/api/sessions/{sid}", headers=auth)
    assert policy.session_allow_for(sid) == frozenset()
    # 자동 허용 해제 API
    policy.remember_session_allow(sid2, "fs_edit:allowed_roots")
    r = client.get(f"/api/sessions/{sid2}/session-allows", headers=auth)
    assert r.status_code == 200 and r.json()["allows"]
    assert client.delete(f"/api/sessions/{sid2}/session-allows", headers=auth).status_code == 200
    assert policy.session_allow_for(sid2) == frozenset()


def test_delete_and_shell_never_offer_or_honor_allow_for_session(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    target = work / "del.txt"; target.write_text("x", encoding="utf-8")
    fake_llm.script = [
        _plan("tool", tool="fs_delete", args={"path": str(target)}, thought="삭제"),
        _plan("tool", tool="fs_delete", args={"path": str(target)}, thought="또 삭제"),
        _plan("respond", text="못 지웠어요."),
    ]
    sid, run_id = _start(client, auth, "지워줘")
    assert _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    card = [d for t, d in _sse(client, auth, run_id) if t == "approval"][0]
    assert card["tool"] == "fs_delete" and card["allow_for_session"] is False

    # allow_for_session=true 를 보내도 서버는 무시한다 → 2번째 삭제도 승인 카드
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={
        "approval_id": card["approval_id"], "decision": "approved", "allow_for_session": True})
    assert r.status_code == 200
    assert _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    cards = [d for t, d in _sse(client, auth, run_id) if t == "approval"]
    assert len(cards) == 2 and cards[1]["tool"] == "fs_delete" and cards[1]["allow_for_session"] is False
    client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={
        "approval_id": cards[1]["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run_id)["status"] == "completed"

    # 읽기 전용 shell_exec 은 [이 대화에서 자동 허용] 가능(읽기 전용 명령 전체), 위험 셸은 불가
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "echo hi"}, thought="셸"),
        _plan("respond", text="안 했어요."),
    ]
    _, run2 = _start(client, auth, "셸 실행해줘")
    assert _wait(client, auth, run2, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    shell_card = [d for t, d in _sse(client, auth, run2) if t == "approval"][0]
    assert shell_card["tool"] == "shell_exec" and shell_card["allow_for_session"] is True
    client.post(f"/api/runs/{run2}/approvals", headers=auth, json={
        "approval_id": shell_card["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run2)["status"] == "completed"

    # 자율 모드: 삭제는 여전히 승인 카드이고 세션 허용 옵션도 없다
    assert client.put("/api/settings", headers=auth, json={"approval_mode": "autonomy"}).status_code == 200
    target2 = work / "del2.txt"; target2.write_text("y", encoding="utf-8")
    fake_llm.script = [
        _plan("tool", tool="fs_delete", args={"path": str(target2)}, thought="삭제"),
        _plan("respond", text="안 지웠어요."),
    ]
    _, run3 = _start(client, auth, "지워줘")
    assert _wait(client, auth, run3, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    card3 = [d for t, d in _sse(client, auth, run3) if t == "approval"][0]
    assert card3["allow_for_session"] is False
    client.post(f"/api/runs/{run3}/approvals", headers=auth, json={
        "approval_id": card3["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run3)["status"] == "completed"


def test_http_write_allow_for_session_same_host_and_method(client, auth, fake_llm, tmp_path, settings, echo):
    _setup(client, auth, fake_llm, allowed_folders=[str(tmp_path)], web_fetch_allow_local=True)
    url_a, url_b = echo.root + "/a", echo.root + "/b"
    fake_llm.script = [
        _plan("tool", tool="http_request", args={"url": url_a, "method": "POST", "body": {"n": 1}}, thought="보내기"),
        _plan("tool", tool="http_request", args={"url": url_b, "method": "POST", "body": {"n": 2}}, thought="또 보내기"),
        _plan("tool", tool="http_request", args={"url": url_b, "method": "DELETE"}, thought="다른 메서드"),
        _plan("respond", text="보냈어요."),
    ]
    sid, run_id = _start(client, auth, "외부로 보내줘")
    assert _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    first = [d for t, d in _sse(client, auth, run_id) if t == "approval"][-1]
    assert first["tool"] == "http_request" and first["allow_for_session"] is True  # 같은 호스트 POST

    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={
        "approval_id": first["approval_id"], "decision": "approved", "allow_for_session": True})
    assert r.status_code == 200
    # 같은 호스트·같은 메서드 POST 는 카드 없이 진행 → 다른 메서드(DELETE)만 카드
    assert _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))["status"] == "waiting_approval"
    cards = [d for t, d in _sse(client, auth, run_id) if t == "approval"]
    assert len(cards) == 2 and "DELETE" in cards[-1]["summary"].upper() and cards[-1]["allow_for_session"] is True
    assert [r["content_type"] for r in echo.received]  # 두 번째 POST 까지 실제로 전송됨
    assert len(echo.received) >= 2
    client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={
        "approval_id": cards[-1]["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run_id)["status"] == "completed"
