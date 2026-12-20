"""v0.5.3 — 상황별 윈도우 알림 + 예약 완료 알림 '딱 1회' 보장(중복·유령 알림 방지) 가드."""

from __future__ import annotations

import time

import pytest

from datetime import timedelta

from broccoli.core import cron, presence, runner, toast
from broccoli.db import repo
from broccoli.db.connection import connect

NAV_CHAT = {"view": "chat", "session_id": "s_notify", "run_id": "r_x", "kind": "done"}


@pytest.fixture(autouse=True)
def _reset_presence():
    presence.reset()
    yield
    presence.reset()


@pytest.fixture
def notify_calls(monkeypatch):
    """toast.notify 를 가로채 호출을 기록한다(실제 PowerShell 토스트 안 띄움)."""
    calls: list[dict] = []

    def fake(kind, title=None, body=None, nav=None, *, detail=None, name=None):
        t, b = toast.compose(kind, detail if detail is not None else (body or ""), title=title, name=name)
        rec = {"kind": kind, "title": t, "body": b, "nav": nav, "detail": detail, "name": name}
        calls.append(rec)
        return {"ok": True, "kind": kind, "title": t, "body": b, "launch": toast.build_launch_url(nav)}

    monkeypatch.setattr(toast, "notify", fake)
    return calls


def _cron_run(conn, *, name="아침 브리핑", prompt="어제 대화를 요약해 줘", reply="어제 대화 요약입니다. 일정 3건, 회의 1건이었어요."):
    """사용자가 등록한 예약 1개 + 그 예약이 만든 실행(run)·cron_runs(running) 1건을 만든다."""
    job = cron.create_job(conn, name=name, prompt=prompt, schedule="0 9 * * *", mode="readonly")
    sess = repo.create_session(conn, f"예약 · {name}")
    run = repo.create_run(conn, sess["id"], prompt, max_steps=6)
    now = "2026-12-17T00:00:00+00:00"
    cr_id = cron._insert_cron_run(conn, job_id=job["id"], run_id=run["id"], scheduled_for=now, trigger="schedule",
                                  status="running", now_iso=now)
    if reply:
        repo.add_message(conn, sess["id"], "assistant", reply, run_id=run["id"])
    return job, sess, run, cr_id


# ── 1. 상황별 제목·본문 ───────────────────────────────────────────
def test_compose_titles_and_bodies_by_situation():
    assert toast.compose("done", "") == ("작업 완료", "작업이 끝났어요.")
    assert toast.compose("done", "다운로드 폴더 정리 끝났어요!") == ("작업 완료", "다운로드 폴더 정리 끝났어요!")
    assert toast.compose("cron", "", name="아침 브리핑") == ("예약 작업 완료", "‘아침 브리핑’ 예약 작업이 끝났어요.")
    assert toast.compose("cron", "일정 3건 요약", name="아침 브리핑") == (
        "예약 작업 완료", "‘아침 브리핑’ 예약 작업이 끝났어요. — 일정 3건 요약")
    assert toast.compose("cron_failed", "네트워크 오류", name="아침 브리핑") == (
        "예약 작업 확인 필요", "‘아침 브리핑’ 예약 작업이 실패했어요. — 네트워크 오류")
    assert toast.compose("cron_canceled", "", name="아침 브리핑") == ("예약 작업 중단", "‘아침 브리핑’ 예약 작업이 중단됐어요.")
    assert toast.compose("approval", "파일 쓰기 · 보고서 저장") == ("승인이 필요해요!", "승인 요청: 파일 쓰기 · 보고서 저장")
    assert toast.compose("approval", "") == ("승인이 필요해요!", toast.DEFAULT_BODIES["approval"])
    assert toast.compose("input", "어느 폴더를 정리할까요?") == ("정보를 입력해 주세요!", "어느 폴더를 정리할까요?")
    assert toast.compose("input", "") == ("정보를 입력해 주세요!", toast.DEFAULT_BODIES["input"])
    assert toast.compose("error", "접근 권한이 없어요(EACCES)") == ("작업에 문제가 생겼어요", "접근 권한이 없어요(EACCES)")
    assert toast.compose("error", "") == ("작업에 문제가 생겼어요", "실패한 작업을 확인해 주세요.")
    assert toast.compose("canceled", "") == ("작업이 중단됐어요", "중단된 작업을 확인해 주세요.")
    # 알 수 없는 kind 는 작업 완료로 안전하게
    assert toast.compose("weird-kind", "")[0] == "작업 완료"
    # 줄바꿈·연속 공백은 한 줄로 접고 길이는 상한을 넘지 않는다
    title, body = toast.compose("done", "첫 줄\n 둘째   줄 " + "가" * 400)
    assert "\n" not in body and "  " not in body and body.endswith("…") and len(body) <= toast.MAX_BODY_CHARS
    assert len(title) <= 60


def test_toast_xml_is_icon_free_for_every_kind():
    for kind in toast.TITLES:
        title, body = toast.compose(kind, "한 줄 요약", name="예약 이름")
        xml = toast.build_toast_xml(title, body, launch=toast.build_launch_url(NAV_CHAT))
        assert f"<text>{title}</text>" in xml and body in xml
        assert "image" not in xml.lower() and "icon" not in xml.lower()
        assert 'activationType="protocol"' in xml and 'audio silent="true"' in xml


def test_notify_composes_and_keeps_click_nav(monkeypatch):
    shown = []
    monkeypatch.setattr(toast, "show", lambda kind, title=None, body=None, **kw: shown.append((kind, title, body, kw)) or True)
    res = toast.notify("approval", None, None, nav=NAV_CHAT | {"approval_id": "ap1", "kind": "approval"},
                       detail="파일 쓰기 · 보고서 저장")
    assert res["ok"] is True and res["title"] == "승인이 필요해요!" and res["body"] == "승인 요청: 파일 쓰기 · 보고서 저장"
    assert shown and shown[0][1] == "승인이 필요해요!"
    nav = toast.parse_focus_uri(shown[0][3]["launch"])
    assert nav.get("view") == "chat" and nav.get("session_id") == "s_notify" and nav.get("approval_id") == "ap1"
    # 예약 알림은 예약 화면(그 job)으로 이동
    res2 = toast.notify("cron", None, None, nav={"view": "cron", "job_id": "j1", "run_id": "r1", "session_id": "s1"},
                        name="아침 브리핑", detail="요약")
    nav2 = toast.parse_focus_uri(res2["launch"])
    assert nav2.get("view") == "cron" and nav2.get("job_id") == "j1" and nav2.get("run_id") == "r1"


# ── 2. 예약 완료 알림: 새로 완료된 '사용자가 등록한 예약'에 대해 딱 1회 ──
def test_on_run_finished_closes_cron_run_only_once(settings):
    conn = connect(settings.db_path)
    try:
        job, sess, run, cr_id = _cron_run(conn)
        repo.update_run(conn, run["id"], status="completed")
        first = cron.on_run_finished(conn, run["id"])
        assert first["closed"] is True and first["job_name"] == "아침 브리핑" and first["status"] == "completed"
        assert first["job_id"] == job["id"] and first["cron_run_id"] == cr_id
        # 두 번째 호출은 이미 닫힌 cron_runs → closed False (알림 발송 기준이 아니다)
        second = cron.on_run_finished(conn, run["id"])
        assert second["closed"] is False
        # 예약과 무관한 실행은 None
        plain = repo.create_run(conn, sess["id"], "그냥 대화")
        repo.update_run(conn, plain["id"], status="completed")
        assert cron.on_run_finished(conn, plain["id"]) is None
    finally:
        conn.close()


def test_cron_finish_notifies_exactly_once_and_with_name_and_summary(settings, notify_calls):
    conn = connect(settings.db_path)
    try:
        job, sess, run, cr_id = _cron_run(conn)
        runner._finish(conn, run["id"], "completed", None)
        assert len(notify_calls) == 1
        call = notify_calls[0]
        assert call["kind"] == "cron" and call["title"] == "예약 작업 완료"
        assert call["name"] == "아침 브리핑"
        assert call["body"].startswith("‘아침 브리핑’ 예약 작업이 끝났어요. — 어제 대화 요약입니다.")
        assert call["nav"]["view"] == "cron" and call["nav"]["job_id"] == job["id"] and call["nav"]["session_id"] == sess["id"]
        # _finish 가 같은 run 으로 다시 불려도(중복 마감) 알림은 더 나가지 않는다
        runner._finish(conn, run["id"], "completed", None)
        assert len(notify_calls) == 1
        # done 이벤트에 cron 표시가 붙는다 → 대화 화면은 자체 '작업 완료' 토스트를 건너뛴다
        done_events = [e for e in repo.list_events(conn, run["id"], after_id=0) if e["type"] == "done"]
        assert done_events and done_events[0]["data"].get("cron") is True
    finally:
        conn.close()


def test_cron_failed_and_canceled_use_distinct_titles(settings, notify_calls):
    conn = connect(settings.db_path)
    try:
        _, _, run_f, _ = _cron_run(conn, name="실패 예약", reply="")
        runner._finish(conn, run_f["id"], "failed", "permanent", error="모델 응답 시간 초과")
        _, _, run_c, _ = _cron_run(conn, name="중단 예약", reply="")
        runner._finish(conn, run_c["id"], "canceled", "user_cancel")
        kinds = [(c["kind"], c["title"]) for c in notify_calls]
        assert kinds == [("cron_failed", "예약 작업 확인 필요"), ("cron_canceled", "예약 작업 중단")]
        assert "모델 응답 시간 초과" in notify_calls[0]["body"] and "실패 예약" in notify_calls[0]["body"]
        assert "중단 예약" in notify_calls[1]["body"]
    finally:
        conn.close()


def test_plain_chat_run_never_sends_cron_notification(settings, notify_calls):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "일반 대화")
        run = repo.create_run(conn, sess["id"], "파일 정리해 줘")
        repo.add_message(conn, sess["id"], "assistant", "정리 끝났어요.", run_id=run["id"])
        runner._finish(conn, run["id"], "completed", None)
        assert notify_calls == []                       # 예약이 아닌 실행은 예약 알림을 보내지 않는다
        done_events = [e for e in repo.list_events(conn, run["id"], after_id=0) if e["type"] == "done"]
        assert done_events and "cron" not in done_events[0]["data"]
    finally:
        conn.close()


def test_deleted_schedule_never_notifies(settings, notify_calls):
    conn = connect(settings.db_path)
    try:
        job, sess, run, cr_id = _cron_run(conn)
        assert cron.delete_job(conn, job["id"]) is True   # 사용자가 예약을 지웠다 → cron_runs 도 함께 지워짐(FK)
        runner._finish(conn, run["id"], "completed", None)
        assert notify_calls == []
    finally:
        conn.close()


def test_no_notification_when_user_is_already_viewing_that_conversation(settings, notify_calls):
    conn = connect(settings.db_path)
    try:
        job, sess, run, cr_id = _cron_run(conn, name="보고 있는 예약")
        # ① 같은 대화방을 보고 있고 창이 포커스 → 윈도우 토스트 생략
        presence.update(focused=True, view="chat", session_id=sess["id"])
        runner._finish(conn, run["id"], "completed", None)
        assert notify_calls == []
        # ② 다른 대화방을 보고 있으면 알림을 보낸다
        _, sess2, run2, _ = _cron_run(conn, name="다른 예약")
        presence.update(focused=True, view="chat", session_id=sess["id"])
        runner._finish(conn, run2["id"], "completed", None)
        assert len(notify_calls) == 1
        # ③ 같은 대화방이지만 창이 포커스가 아니면(최소화·다른 앱) 알림을 보낸다
        _, sess3, run3, _ = _cron_run(conn, name="백그라운드 예약")
        presence.update(focused=False, view="chat", session_id=sess3["id"])
        runner._finish(conn, run3["id"], "completed", None)
        assert len(notify_calls) == 2
    finally:
        conn.close()


# ── 3. presence(무엇을 보고 있는지) ────────────────────────────
def test_presence_module_ttl_and_view_rules():
    presence.update(focused=True, view="chat", session_id="s1", now=1000.0)
    assert presence.is_viewing("s1", now=1005.0) is True
    assert presence.is_viewing("s1", now=1000.0 + presence.PRESENCE_TTL_S + 1) is False   # 오래된 표시(TTL)는 무시
    assert presence.is_viewing("s2", now=1005.0) is False
    assert presence.is_viewing("", now=1005.0) is False
    presence.update(focused=True, view="settings", session_id="s1", now=1000.0)
    assert presence.is_viewing("s1", now=1005.0) is False                                # 대화 화면이 아님
    presence.update(focused=False, view="chat", session_id="s1", now=1000.0)
    assert presence.is_viewing("s1", now=1005.0) is False                                # 포커스 아님
    presence.reset()
    assert presence.snapshot()["fresh"] is False


def test_presence_api_updates_viewing_state(client, auth):
    r = client.post("/api/system/presence", headers=auth, json={"focused": True, "view": "chat", "session_id": "s_api"})
    assert r.status_code == 200 and r.json() == {"ok": True, "focused": True, "view": "chat", "session_id": "s_api"}
    assert presence.is_viewing("s_api") is True
    r = client.post("/api/system/presence", headers=auth, json={"focused": False, "view": "chat", "session_id": "s_api"})
    assert r.status_code == 200 and presence.is_viewing("s_api") is False
    # 인증 없이는 거부
    assert client.post("/api/system/presence", json={"focused": True}).status_code in (401, 403)


# ── 4. 중복 실행·유령 기록 방지 (tick 원자적 선점 · 고아 실행 기록 정리) ──
def test_claim_next_is_compare_and_set(settings):
    from datetime import datetime, timezone
    conn = connect(settings.db_path)
    try:
        job = cron.create_job(conn, name="매분 예약", prompt="점검", schedule="* * * * *", mode="readonly")
        row = cron.get_job(conn, job["id"])
        scheduled = row["next_run_at"]
        now_dt = datetime.fromisoformat(scheduled) + timedelta(seconds=5)   # 예약 시각이 지난 뒤(tick 이 보는 시점)
        tz = "Asia/Seoul"
        first = cron._claim_next(conn, row, scheduled, now_dt, tz)
        assert first and first != scheduled                       # 이 프로세스가 가져가고 다음 시각으로 미룸
        # 같은 scheduled 로 다시 시도하면 이미 next_run_at 이 바뀌어 실패(CAS) → 다른 인스턴스가 중복 실행하지 않는다
        assert cron._claim_next(conn, row, scheduled, now_dt, tz) is None
        assert cron.get_job(conn, job["id"])["next_run_at"] == first
    finally:
        conn.close()


def test_tick_does_not_run_the_same_due_schedule_twice(settings, monkeypatch):
    conn = connect(settings.db_path)
    try:
        job = cron.create_job(conn, name="아침 요약", prompt="요약해 줘", schedule="0 9 * * *", mode="readonly")
        due_sched = "2026-12-17T00:00:00+00:00"   # 2026-12-17 09:00 KST
        with repo.tx(conn):
            conn.execute("UPDATE cron_jobs SET next_run_at = ? WHERE id = ?", (due_sched, job["id"]))
        started = []

        def fake_start(settings_, conn_, job_, *, trigger, scheduled_for, now_iso):
            cr_id = cron._insert_cron_run(conn_, job_id=job_["id"], run_id=None, scheduled_for=scheduled_for,
                                          trigger=trigger, status="running", now_iso=now_iso)
            started.append(job_["id"])
            return {"cron_run_id": cr_id, "run_id": None, "job_id": job_["id"]}

        monkeypatch.setattr(cron, "_start_run", fake_start)
        from datetime import datetime, timezone
        due = datetime(2026, 12, 17, 0, 0, 5, tzinfo=timezone.utc)   # 09:00:05 KST — 예약 시각 직후
        first = cron.tick(settings, conn, now=due)
        second = cron.tick(settings, conn, now=due)
        assert len(started) == 1 and len(first["started"]) == 1 and second["started"] == []
    finally:
        conn.close()


def test_reconcile_startup_removes_orphan_cron_runs(settings):
    conn = connect(settings.db_path)
    try:
        job = cron.create_job(conn, name="곧 지울 예약", prompt="점검", schedule="0 9 * * *", mode="readonly")
        cron._insert_cron_run(conn, job_id=job["id"], run_id=None, scheduled_for="2026-12-17T00:00:00+00:00",
                              trigger="schedule", status="running", now_iso="2026-12-17T00:00:00+00:00")
        # 외래키 검사를 잠시 끄고 예약이 사라진 '유령' 실행 기록을 심는다(옛 버그·테스트 잔재 시나리오)
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute(
            "INSERT INTO cron_runs(id, job_id, run_id, scheduled_for, trigger, status, created_at) "
            "VALUES ('cr_ghost000001', 'cj_missing0001', NULL, '2026-12-17T00:00:00+00:00', 'schedule', 'running', "
            "'2026-12-17T00:00:00+00:00')")
        conn.execute("PRAGMA foreign_keys=ON")
        assert conn.execute("SELECT COUNT(*) FROM cron_runs WHERE job_id='cj_missing0001'").fetchone()[0] == 1
        res = cron.reconcile_startup(settings, conn)
        assert res["orphans_removed"] == 1
        assert conn.execute("SELECT COUNT(*) FROM cron_runs WHERE job_id='cj_missing0001'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM cron_runs WHERE job_id=?", (job["id"],)).fetchone()[0] == 1
    finally:
        conn.close()


# ── 5. 프론트 가드(정적) ─────────────────────────────────────────
def test_chat_js_sends_situational_toasts_and_skips_when_viewing(client):
    js = client.get("/chat.js").text
    for needle in ("function viewingNavTarget", "document.hasFocus() && !document.hidden", "function approvalToastDetail",
                   "function loginToastDetail", "function lastAssistantToastSummary", "approvalToastDetail(data)",
                   '"input:question:"', '"input:login:"', '"approval:folder:"', "loginToastDetail(data)",
                   'desktopToastOnce("done:"', 'desktopToastOnce("error:"', 'desktopToastOnce("canceled:"',
                   "!!data.cron", "window.pywebview.api.notify(kind, detail || \"\", nav || null, \"\", name || \"\")"):
        assert needle in js, needle


def test_app_js_reports_presence_on_focus_and_change(client):
    js = client.get("/app.js").text
    for needle in ("function reportPresence", '"/api/system/presence"', 'window.addEventListener("focus", reportPresence)',
                   'window.addEventListener("blur", reportPresence)', 'document.addEventListener("visibilitychange", reportPresence)',
                   "setInterval(reportPresence, 10000)", "reportPresence();", "document.hasFocus() && !document.hidden"):
        assert needle in js, needle


def test_runner_only_notifies_presence_aware_closed_cron_runs():
    from pathlib import Path
    src = Path(runner.__file__).read_text(encoding="utf-8")
    block = src[src.index("def _notify_cron_finished"):src.index("def _obs_text")]
    assert "_presence.is_viewing(session_id)" in block and "if _presence.is_viewing(session_id):" in block
    assert 'kind = "cron" if status == "completed"' in block
    assert "_toast.notify(kind, None, None, nav=nav, detail=detail, name=job_name)" in block
    assert 'closed.get("closed")' in src
    # 반복 알림 방지: _finish 는 on_run_finished 가 '새로 닫았을 때'만 알린다
    assert 'if cron_info and closed and closed.get("closed"):' in src
