"""M3-2 A~D: 사이트 차단 목록 · 지침 파일 보호 · 전화번호 마스킹 · 승인 강화(금지 규칙·영구 허용)."""

from __future__ import annotations

import json
import time

import pytest

from broccoli.core import policy, web_policy
from broccoli.db.connection import connect
from broccoli.secrets import redact
from broccoli.tools import get_tool
from broccoli.tools.base import ToolContext, ToolError

TERMINAL = ("completed", "failed", "canceled")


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


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=8.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.04)
    return status


def _planner_calls(fake_llm):
    return [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def _messages(client, auth, sid):
    return client.get(f"/api/sessions/{sid}/messages", headers=auth).json()


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _pending_approval(settings, run_id):
    rows = _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'approval' ORDER BY id DESC LIMIT 1",
               (run_id,))
    assert rows, "approval 이벤트가 없습니다"
    return json.loads(rows[0]["payload_json"])


# ── A. 웹사이트 차단 목록 ──────────────────────────────────
def test_web_policy_matching_subdomains_wildcards_and_disabled():
    cfg = {"enabled": True, "domains": ["spam.com", "*.ads.example"]}
    assert web_policy.is_blocked_url("https://spam.com/page", cfg) == "spam.com"
    assert web_policy.is_blocked_url("https://www.spam.com/page", cfg) == "spam.com"      # 서브도메인 포함
    assert web_policy.is_blocked_url("https://notspam.com/page", cfg) is None             # 비슷한 이름은 통과
    assert web_policy.is_blocked_url("https://img.ads.example/x", cfg) == "*.ads.example"  # 와일드카드
    assert web_policy.is_blocked_url("https://ok.test/x", {"enabled": True, "domains": []}) is None
    assert web_policy.is_blocked_url("https://spam.com/x", {"enabled": False, "domains": ["spam.com"]}) is None
    assert web_policy.clean_domains([" Spam.COM ", ".ads.example", "", "spam.com"]) == ["spam.com", "ads.example"]
    assert web_policy.config_from(lambda k, d: "not-a-dict") == {"enabled": True, "domains": []}


def test_fetch_url_blocked_by_setting_through_runner(client, auth, fake_llm, settings):
    r = client.put("/api/settings", headers=auth, json={"security.website_blocklist": {"enabled": True, "domains": ["Blocked.test"]}})
    assert r.status_code == 200
    assert r.json()["settings"]["security.website_blocklist"] == {"enabled": True, "domains": ["blocked.test"]}
    _setup(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="fetch_url", args={"url": "http://sub.blocked.test/page"}, thought="읽기"),
        _plan("respond", text="차단된 사이트라 못 열었어요."),
    ]
    sid, run_id = _start(client, auth, "그 페이지 열어줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    calls = _planner_calls(fake_llm)
    assert any("차단 목록에 있는 사이트" in m["content"] and "(blocked.test)" in m["content"] for m in calls[1]["messages"])
    rows = _db(settings, "SELECT status, error FROM tool_calls WHERE run_id = ?", (run_id,))
    assert rows[0]["status"] == "failed" and "차단" in (rows[0]["error"] or "")


def test_web_search_filters_blocked_domains(client, monkeypatch, settings, tmp_path):
    import broccoli.tools.web as web

    sample = [
        {"title": "A", "url": "https://ok.test/a", "snippet": "s"},
        {"title": "B", "url": "https://spam.com/b", "snippet": "s"},
        {"title": "C", "url": "https://www.spam.com/c", "snippet": "s"},
    ]
    monkeypatch.setattr(web, "search_web", lambda q, n: (list(sample), "fake", []))
    ctx = ToolContext(settings=settings, blocked_domains=("spam.com",))
    out = get_tool("web_search").handler({"query": "테스트"}, ctx)
    assert [r["url"] for r in out["results"]] == ["https://ok.test/a"]
    assert out["count"] == 1 and out["blocked_count"] == 2

    monkeypatch.setattr(web, "search_web", lambda q, n: ([sample[1]], "fake", []))
    out2 = get_tool("web_search").handler({"query": "테스트2"}, ctx)
    assert out2["count"] == 0 and out2["results"] == [] and "차단 목록 때문" in out2["note"]

    # 차단 목록이 없으면(도메인 비어 있음) 그대로 돌려준다
    monkeypatch.setattr(web, "search_web", lambda q, n: (list(sample), "fake", []))
    ctx_plain = ToolContext(settings=settings)
    out3 = get_tool("web_search").handler({"query": "테스트"}, ctx_plain)
    assert out3["count"] == 3 and "blocked_count" not in out3

    # PUT 검증: 객체가 아니거나 domains 가 목록이 아니면 422
    assert client.put("/api/settings", headers=auth_of(client), json={"security.website_blocklist": "spam.com"}).status_code == 422
    assert client.put("/api/settings", headers=auth_of(client),
                      json={"security.website_blocklist": {"enabled": True, "domains": "spam.com"}}).status_code == 422


def auth_of(client):
    from conftest import TEST_TOKEN
    return {"Authorization": f"Bearer {TEST_TOKEN}"}


# ── B. 지침 파일 보호 ──────────────────────────────────────
def test_protected_files_policy_rules(settings):
    spec = policy.protected_spec(settings)
    data = settings.data_dir
    soul = str(data / "SOUL.md")
    assert policy.is_protected(soul, spec) and policy.is_protected(str(data / "memory.md"), spec)  # 대소문자 무시
    assert policy.is_protected(str(data / "skills" / "메모.md"), spec)
    assert not policy.is_protected(str(data / "skills" / "note.txt"), spec)
    assert not policy.is_protected(str(data / "notes.md"), spec)
    assert policy.is_protected(str(data / "data" / "broccoli.db"), spec)
    assert policy.is_protected(str(data / "vault.dat"), spec)

    # 감사 M7: 보호 파일과 그 상위 폴더는 어떤 모드에서도 거부(deny) — 일반 파일은 자율 허용
    v, reason = policy.check("fs_write", {"path": soul}, mode="autonomy", protected=spec)
    assert v == policy.VERDICT_DENY and "지침" in reason
    v2, _ = policy.check("fs_write", {"path": str(data / "skills" / "x.md")}, mode="autonomy", protected=spec)
    assert v2 == policy.VERDICT_DENY
    assert policy.is_protected(str(data), spec)
    assert policy.is_protected(str(data / "skills"), spec)
    v3, _ = policy.check("fs_write", {"path": str(data / "skills" / "x.txt")}, mode="autonomy", protected=spec)
    assert v3 == policy.VERDICT_ALLOW
    # 읽기 전용 모드는 거부 유지
    v4, _ = policy.check("fs_delete", {"path": str(data / "MEMORY.md")}, mode="readonly", protected=spec)
    assert v4 == policy.VERDICT_DENY
    # '이번 대화·앞으로 항상 허용'으로도 보호 파일은 카드 없이 통과하지 않는다
    scope = policy.session_scope("fs_write", {"path": soul})
    pscope = policy.persistent_scope("fs_write", {"path": soul})
    v5, _ = policy.check("fs_write", {"path": soul}, mode="approve", session_allow={scope}, persistent_allow=[pscope], protected=spec)
    assert v5 == policy.VERDICT_DENY


def test_soul_write_in_autonomy_still_asks_approval(client, auth, fake_llm, settings):
    data = settings.data_dir
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(data)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(data / "SOUL.md"), "content": "성격 바꿈"}, thought="성격 수정"),
        _plan("respond", text="보호 파일은 파일 도구로 바꿀 수 없어요."),
    ]
    sid, run_id = _start(client, auth, "성격 파일 고쳐줘")
    status = _wait(client, auth, run_id)
    # 감사 M7: 보호 파일은 승인 카드가 아니라 하드 거부(deny) — 자율 모드에서도 카드 없이 차단되고 실행은 계속된다
    assert status["status"] == "completed"
    assert not _db(settings, "SELECT a.id FROM approvals a JOIN tool_calls t ON t.id = a.tool_call_id WHERE t.run_id = ?", (run_id,))
    call = _db(settings, "SELECT status, error FROM tool_calls WHERE run_id = ?", (run_id,))[0]
    assert call["status"] == "denied" and "보호" in (call["error"] or "")
    assert "성격 바꿈" not in (data / "SOUL.md").read_text(encoding="utf-8")


def test_normal_file_in_autonomy_runs_without_card(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(work / "memo.txt"), "content": "안녕"}, thought="저장"),
        _plan("respond", text="저장했어요."),
    ]
    sid, run_id = _start(client, auth, "메모 저장해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    assert (work / "memo.txt").read_text(encoding="utf-8") == "안녕"
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,))


# ── C. 전화번호 마스킹 ────────────────────────────────────
def test_redact_phone_number_patterns():
    assert redact.redact("연락처 010-1234-5678 입니다") == "연락처 [PHONE] 입니다"
    assert redact.redact("010 1234 5678") == "[PHONE]"
    assert redact.redact("01012345678") == "[PHONE]"
    assert redact.redact("+82 10-1234-5678") == "[PHONE]"
    assert redact.redact("사무실 02-123-4567") == "사무실 [PHONE]"
    assert redact.redact("지역 031-1234-5678") == "지역 [PHONE]"
    # 카드번호·주민번호는 먼저 마스킹되고 전화번호로 겹쳐 바뀌지 않는다
    assert redact.redact("카드 1234-5678-1234-5678") == "카드 [CARD]"
    assert redact.redact("주민 900101-1234567") == "주민 [RRN]"
    # 금액·날짜·버전은 건드리지 않는다
    for text in ("금액 12,345,678원", "날짜 2026-12-16", "버전 1.2.3", "코드 A-010"):
        assert redact.redact(text) == text
    # 호출별로 끌 수 있다
    assert redact.redact("010-1234-5678", phone=False) == "010-1234-5678"
    d = redact.redact_obj({"tel": "010-9999-8888", "n": 3})
    assert d == {"tel": "[PHONE]", "n": 3}


def test_phone_masking_setting_toggles_immediately(client, auth):
    was = redact.phone_masking_enabled()
    try:
        r = client.put("/api/settings", headers=auth, json={"security.redact_phone_numbers": False})
        assert r.status_code == 200 and r.json()["settings"]["security.redact_phone_numbers"] is False
        assert redact.redact("010-1234-5678") == "010-1234-5678"
        r2 = client.put("/api/settings", headers=auth, json={"security.redact_phone_numbers": True})
        assert r2.status_code == 200 and redact.redact("010-1234-5678") == "[PHONE]"
        assert client.put("/api/settings", headers=auth, json={"security.redact_phone_numbers": "yes"}).status_code == 422
    finally:
        redact.set_phone_masking(was)


# ── D. 승인 강화 — 금지 규칙 · 영구 허용 ──────────────────
def test_deny_match_and_persistent_scope_units():
    assert policy.deny_match("RM -RF /", policy.DEFAULT_DENY) == "rm -rf *"   # 대소문자 무시
    assert policy.deny_match("git push --force origin main", policy.DEFAULT_DENY) == "git push --force*"
    assert policy.deny_match("git push origin main", policy.DEFAULT_DENY) is None
    assert policy.deny_match("", policy.DEFAULT_DENY) is None
    v, reason = policy.check("shell_exec", {"command": "shutdown /s"}, mode="autonomy", deny=list(policy.DEFAULT_DENY))
    assert v == policy.VERDICT_DENY and "금지된 명령" in reason and "shutdown*" in reason
    # 영구 허용 범위 키
    assert policy.persistent_scope("fs_write", {"path": "C:/work/a.txt"}) == "fs_write:c:/work"
    assert policy.persistent_scope("http_request", {"method": "POST", "url": "https://api.test/v1"}) == "http_request:POST:api.test"
    assert policy.persistent_scope("http_request", {"method": "GET", "url": "https://api.test/v1"}) is None
    assert policy.persistent_scope("shell_exec", {"command": "  Echo  Hello "}) == "shell:echo hello"
    assert policy.persistent_scope("fs_delete", {"path": "C:/work/a.txt"}) is None
    # 승인 모드에서만 영구 허용이 효력이 있다 (자율 모드에서는 기존 규칙대로 — 'node run.js' 는 접두어 허용 목록에 없다)
    args = {"command": "node run.js"}
    key = policy.persistent_scope("shell_exec", args)
    assert key == "shell:node run.js"
    assert policy.check("shell_exec", args, mode="approve", persistent_allow=[key])[0] == policy.VERDICT_ALLOW
    assert policy.check("shell_exec", args, mode="autonomy", persistent_allow=[key])[0] == policy.VERDICT_APPROVAL


def test_deny_rules_block_in_autonomy_and_custom_list_via_api(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm, approval_mode="autonomy")
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "rm -rf /tmp/x"}, thought="정리"),
        _plan("respond", text="금지된 명령이라 못 했어요."),
    ]
    sid, run_id = _start(client, auth, "정리해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    calls = _planner_calls(fake_llm)
    assert any("금지된 명령이에요" in m["content"] and "rm -rf *" in m["content"] for m in calls[1]["messages"])
    rows = _db(settings, "SELECT status FROM tool_calls WHERE run_id = ?", (run_id,))
    assert rows[0]["status"] == "denied"
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,))

    # 사용자가 목록을 저장하면 그 목록이 기준(기본 규칙 대체)
    r = client.put("/api/settings", headers=auth, json={"approvals.deny": ["  curl *  ", ""]})
    assert r.status_code == 200 and r.json()["settings"]["approvals.deny"] == ["curl *"]
    assert client.put("/api/settings", headers=auth, json={"approvals.deny": "rm -rf"}).status_code == 422
    fake_llm.script = [_plan("tool", tool="shell_exec", args={"command": "curl http://x.test"}, thought="요청"),
                       _plan("respond", text="안 됐어요.")]
    sid2, run_id2 = _start(client, auth, "curl 써봐")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed"
    assert any("금지된 명령이에요(규칙 'curl *')" in m["content"] for m in _planner_calls(fake_llm)[-1]["messages"])


def test_always_allow_shell_command_saved_and_reused(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "echo hello"}, thought="출력"),
        _plan("respond", text="했어요."),
    ]
    sid, run_id = _start(client, auth, "hello 출력해줘")
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval"
    payload = _pending_approval(settings, run_id)
    assert payload["allow_for_always"] is True and payload["allow_for_session"] is True  # D3: 읽기 전용 셸 전체 자동 허용 가능
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved", "always_allow": True})
    assert r.status_code == 200, r.text
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    assert _db(settings, "SELECT value_json FROM app_settings WHERE key = 'command_allowlist'")[0]["value_json"] == '["shell:echo hello"]'
    notices = [json.loads(e["payload_json"])["text"] for e in
               _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'notice'", (run_id,))]
    assert any("앞으로 항상 허용" in t for t in notices)

    # 새 대화에서 같은 명령은 카드 없이 실행된다
    _setup(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "echo hello"}, thought="출력"),
        _plan("respond", text="또 했어요."),
    ]
    sid2, run_id2 = _start(client, auth, "다시 hello")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed" and status2["step_no"] == 1
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id2,))
    assert _messages(client, auth, sid2)[-1]["content"] == "또 했어요."

    # 다른 명령은 여전히 카드가 뜬다
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "echo other"}, thought="출력"),
        _plan("respond", text="물어봤어요."),
    ]
    sid3, run_id3 = _start(client, auth, "다른 명령")
    status3 = _wait(client, auth, run_id3, ("waiting_approval",) + TERMINAL)
    assert status3["status"] == "waiting_approval"
    payload3 = _pending_approval(settings, run_id3)
    rej = client.post(f"/api/runs/{run_id3}/approvals", headers=auth,
                      json={"approval_id": payload3["approval_id"], "decision": "rejected"})
    assert rej.status_code == 200
    assert _wait(client, auth, run_id3)["status"] == "completed"
    assert _messages(client, auth, sid3)[-1]["content"] == "물어봤어요."


def test_always_allow_fs_write_folder_persists_across_restart(client, auth, fake_llm, tmp_path, settings):
    from fastapi.testclient import TestClient

    from broccoli.api.app import create_app

    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(work / "a.txt"), "content": "하나"}, thought="저장"),
        _plan("respond", text="저장했어요."),
    ]
    sid, run_id = _start(client, auth, "a.txt 저장해줘")
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval"
    payload = _pending_approval(settings, run_id)
    assert payload["allow_for_always"] is True
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved", "always_allow": True})
    assert r.status_code == 200, r.text
    assert _wait(client, auth, run_id)["status"] == "completed"
    expected = [policy.session_scope("fs_write", {"path": str(work / "a.txt")})]
    assert json.loads(_db(settings, "SELECT value_json FROM app_settings WHERE key = 'command_allowlist'")[0]["value_json"]) == expected

    # 앱을 다시 켠 것처럼 새 클라이언트 — 같은 폴더의 다른 파일은 카드 없이 저장된다
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as c2:
        fake_llm.script = [
            _plan("tool", tool="fs_write", args={"path": str(work / "b.txt"), "content": "둘"}, thought="저장"),
            _plan("respond", text="또 저장했어요."),
        ]
        sid2 = c2.post("/api/sessions", headers=auth, json={}).json()["id"]
        run_id2 = c2.post(f"/api/sessions/{sid2}/messages", headers=auth, json={"content": "b.txt도 저장"}).json()["run_id"]
        status2 = _wait(c2, auth, run_id2)
        assert status2["status"] == "completed" and status2["step_no"] == 1
        assert (work / "b.txt").read_text(encoding="utf-8") == "둘"
        assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id2,))


def test_fs_delete_and_protected_files_are_not_always_allowable(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"; work.mkdir()
    victim = work / "old.txt"
    victim.write_text("지울 것", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work), str(settings.data_dir)])
    fake_llm.script = [_plan("tool", tool="fs_delete", args={"path": str(victim)}, thought="삭제")]
    sid, run_id = _start(client, auth, "old.txt 지워줘")
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval"
    payload = _pending_approval(settings, run_id)
    assert payload["allow_for_always"] is False and payload["allow_for_session"] is False
    # 그래도 always_allow 를 보내면? 저장되지 않는다
    client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                json={"approval_id": payload["approval_id"], "decision": "rejected", "always_allow": True})
    assert _wait(client, auth, run_id)["status"] in TERMINAL
    assert _db(settings, "SELECT value_json FROM app_settings WHERE key = 'command_allowlist'") == []

    # 승인 모드의 지침 파일도 하드 거부(deny) — 승인 카드·'항상 허용' 옵션 자체가 없다
    soul = settings.data_dir / "SOUL.md"
    before = soul.read_text(encoding="utf-8")
    fake_llm.script = [_plan("tool", tool="fs_write", args={"path": str(soul), "content": "x"}),
                       _plan("respond", text="보호 파일이라 쓰지 못했어요.")]
    sid2, run_id2 = _start(client, auth, "성격 파일 쓰기")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed"
    call2 = _db(settings, "SELECT status, error FROM tool_calls WHERE run_id = ?", (run_id2,))[0]
    assert call2["status"] == "denied" and "보호" in (call2["error"] or "")
    assert soul.read_text(encoding="utf-8") == before
    assert not _db(settings, "SELECT a.id FROM approvals a JOIN tool_calls t ON t.id = a.tool_call_id WHERE t.run_id = ?", (run_id2,))
