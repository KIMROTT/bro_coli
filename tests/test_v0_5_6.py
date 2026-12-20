"""v0.5.6 — 승인 카드 잠금/즉시 닫힘·멱등 승인 · SSE 즉시 전달 · 도구 단계 중복 제거 · 경과 시간 유지."""

from __future__ import annotations

import json
import time

from broccoli.db.connection import connect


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
        time.sleep(0.03)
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


def test_approval_event_is_committed_before_waiting_status(client, auth, fake_llm, tmp_path, settings):
    """SSE 가 waiting_approval 상태를 보고 스트림을 닫기 전에 approval 이벤트가 이미 있어야 카드가 지연 없이 뜬다."""
    work = tmp_path / "work"
    work.mkdir()
    target = work / "memo.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "메모"}),
        _plan("respond", text="저장했어요."),
    ]
    sid, run_id = _start(client, auth, "메모 저장해줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    # 상태가 waiting_approval 로 보이는 그 시점에 이벤트가 이미 커밋돼 있어야 한다(순서 경쟁 제거)
    evs = _db(settings, "SELECT type, id FROM run_events WHERE run_id = ? AND type = 'approval' ORDER BY id", (run_id,))
    assert len(evs) == 1
    # SSE 첫 연결에서도 즉시 approval 이벤트를 받는다
    t0 = time.time()
    events = _sse(client, auth, run_id)
    assert any(t == "approval" for t, _ in events)
    assert time.time() - t0 < 3.0


def test_approval_decision_is_idempotent_and_does_not_pile_errors(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "memo.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "한 번만"}),
        _plan("respond", text="저장했어요."),
    ]
    sid, run_id = _start(client, auth, "메모 저장해줘")
    status = _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    assert status["status"] == "waiting_approval"
    data = [d for t, d in _sse(client, auth, run_id) if t == "approval"][0]
    aid = data["approval_id"]

    first = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": aid, "decision": "approved"})
    assert first.status_code == 200 and first.json() == {"ok": True, "run_status": "queued"}
    # 같은 승인 ID 로 중복 클릭/재전송 — 이미 처리된 승인인데 에러(409)가 아니라 멱등 성공이어야 한다
    dups = []
    for _ in range(3):
        r = client.post(f"/api/runs/{run_id}/approvals", headers=auth, json={"approval_id": aid, "decision": "approved"})
        assert r.status_code == 200, r.text
        dups.append(r.json())
    assert all(d.get("ok") is True and d.get("already_handled") is True for d in dups)
    assert all(d.get("decision") == "approved" for d in dups)

    done = _wait(client, auth, run_id)
    assert done["status"] == "completed" and done["step_no"] == 1
    assert target.read_text(encoding="utf-8") == "한 번만"
    # 승인 안내(승인됐어요)는 정확히 1회만 남고, 승인 이벤트도 1건뿐이다
    evs = _sse(client, auth, run_id)
    assert len([1 for t, _ in evs if t == "approval"]) == 1
    notices = [d.get("text", "") for t, d in evs if t == "notice" and "승인됐어요" in str(d.get("text", ""))]
    assert len(notices) == 1
    assert len(_db(settings, "SELECT id FROM tool_calls WHERE run_id = ?", (run_id,))) == 1
    # 실행 상세에 처리 상태 맵(started_at·approval_decisions)이 있어 재접속 시 카드replay를 막는다
    assert done["approval_decisions"].get(aid) == "approved"


def test_run_started_at_is_exposed_and_parseable(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    target = work / "memo.md"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "x"}),
        _plan("respond", text="끝"),
    ]
    sid, run_id = _start(client, auth, "저장")
    _wait(client, auth, run_id, TERMINAL + ("waiting_approval",))
    info = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert info.get("started_at")
    assert isinstance(info["started_at"], str) and "T" in info["started_at"]
    # node Date.parse() 가 읽을 수 있는 ISO 형식(+09:00 포함)
    assert info["started_at"] == info["created_at"]


def test_v0_5_6_hwpx_docs_skill_has_template_fill_rules():
    import hashlib

    from broccoli.core import prompts, skills

    manifest = skills.bundled_manifest()
    assert manifest["bundle_version"] == 8 and manifest["count"] == 43
    entry = next(e for e in manifest["skills"] if e["slug"] == "hwpx-docs")
    raw = (skills.bundled_dir() / "hwpx-docs.md").read_bytes()
    assert entry["sha256"] == hashlib.sha256(raw).hexdigest()
    text = raw.decode("utf-8")
    assert "## 양식 채우기 기본 규칙 (항상 지킨다)" in text
    for needle in (
        "각 표 칸(셀)의 기존 글자 수와 줄 수 분량",
        "글자 잘림과 의도치 않은 페이지 넘김을 막는다",
        "열 너비나 용지 여백을 직접 바꿀 수 없는 편집 환경에서는 문장을 더 간결하게 다듬어",
        "사용자가 분량을 늘려 달라고 요청했거나",
        "핵심 내용이 빠지거나 가독성이 크게 떨어지는 경우에는 페이지 수가 늘어나더라도 읽기 좋게 작성한다",
        "불필요한 빈 줄, 연속 공백(두 칸 이상), 어색한 강제 줄바꿈",
        "전체 문서를 hwpx_read로 다시 읽어",
        "지명·기관명·날짜 등",
        "남은 옛 값 0개 · 누락 칸 0개",
        "같은 output 경로에 덮어쓴 뒤 다시 검증한다",
        "hwpx_check·hwpx_read 검증",
    ):
        assert needle in text, needle
    # 시스템 프롬프트 불변 규칙에도 같은 원칙을 둔다
    for needle in (
        "각 표 칸의 기존 글자 수·줄 수 분량",
        "페이지 증가를 허용한다",
        "불필요한 빈 줄·연속 공백·어색한 강제 줄바꿈은 정리",
        "옛 지명·기관명·날짜 같은 옛 단어가 남은 칸이나 누락 칸이 0개인지",
    ):
        assert needle in prompts.HARD_RULES, needle


def test_v0_5_6_frontend_guards(client):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    chat = client.get("/chat.js").text.replace("\r\n", "\n")
    style = client.get("/style.css").text
    routes = (root / "src/broccoli/api/routes_chat.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    runner = (root / "src/broccoli/core/runner.py").read_text(encoding="utf-8").replace("\r\n", "\n")

    # 1) 승인 버튼 클릭 즉시 잠금 + 성공 즉시 카드 제거 + 배지 1회
    assert "function lockCard()" in chat
    assert 'card.classList.add("locked")' in chat
    assert 'card.querySelectorAll("button, input, textarea, select")' in chat
    assert 'card.dataset.done === "1"' in chat
    assert "handledApprovalIds[" in chat and "approvalBadgeShown[" in chat
    assert "function showApprovalBadgeOnce(" in chat
    assert 'mergeApprovalBadge(runId, data.tool_call_id, "승인됐어요"' in chat
    assert ".approval-card.locked" in style
    # 이미 처리된 승인 ID 에러 문구는 쌓지 않는다
    assert "지금 기다리는 승인 요청이 아닙니다|이미 처리된 승인입니다" in chat
    assert "already_handled" in routes and "approval_decisions" in routes

    # 2) 승인 카드 도착 즉시 스크롤 (rAF + preventScroll 포커스)
    assert "function showApprovalCard(data, runId)" in chat
    assert "requestAnimationFrame(function () { scrollToBottom(); })" in chat
    assert "focus({ preventScroll: true })" in chat
    # 백엔드: 승인 이벤트를 먼저 커밋한 뒤 waiting_approval 로 전환
    idx_add = runner.index('repo.add_event(conn, run_id, "approval", approval_payload)')
    idx_wait = runner.index('repo.update_run(conn, run_id, status="waiting_approval", pending_tool_call_id=call["id"])', idx_add)
    assert idx_add < idx_wait
    assert "await asyncio.sleep(0.02)" in routes

    # 3) 도구 단계·배지 중복 렌더 방지 — 이벤트 ID 기준
    assert "var seenEventIds = {};" in chat
    assert "if (seenRun[evId]) return;" in chat
    assert "handleEvent(type, data, runId, evId)" in chat
    assert 'var stepKeyId = String(eventId || data.event_id || data.call_id || data.tool || "");' in chat
    assert 'runId + ":step:" + String(stepNo) + ":" + stepKeyId' in chat
    assert 'rid + ":step:" + String(ev.step_no) + ":" + String(ev.event_id || ev.tool || "")' in chat
    assert 'runId + ":skill:" + String(data.step_no) + ":" + String(data.slug || "") + ":" + String(eventId || data.event_id || "")' in chat
    # 재생(평면) 칩도 중복 키를 건너뛴다
    assert "if (oldFlat[fi].getAttribute(\"data-ev-key\") === flatKey) return;" in chat

    # 4) 경과 시간 — 백엔드 started_at 기준, 상태/화면 전환으로 0초 초기화하지 않음
    assert "function parseStartedAt(st)" in chat
    assert "st.started_at || st.created_at" in chat
    assert "run.startedAt = parseStartedAt(st);" in chat
    assert "live.started = run.startedAt || Date.now();" in chat
    assert "if (state !== live.state || !live.started) live.started = Date.now();" not in chat
    assert "if (!live.started) live.started = (run && run.startedAt) || Date.now();" in chat
    assert 'var raw = st && (st.started_at || st.created_at);' in chat
    # 완료·중지된 실행을 다시 열면 작성 중 표시를 지운다
    assert "hideTyping(); clearLive(); setBusy(false);" in chat
    assert '"started_at": run.get("started_at") or run["created_at"]' in routes
