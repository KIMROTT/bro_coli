"""M3-5 예약 작업(cron): cron 식·다음 시각 · 스케줄러 tick · 실행기 연동 안전장치 · 실패/일시정지 · API · UI 가드."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from broccoli.api.app import create_app
from broccoli.config import Settings
from broccoli.core import cron, prompts, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db

KST = ZoneInfo("Asia/Seoul")
TERMINAL = ("completed", "failed", "canceled")


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _utc(y, m, d, hh=0, mm=0, ss=0) -> datetime:
    return datetime(y, m, d, hh, mm, ss, tzinfo=timezone.utc)


def _kst(y, m, d, hh=0, mm=0, ss=0) -> datetime:
    return datetime(y, m, d, hh, mm, ss, tzinfo=KST)


def _setup(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _wait_for(fn, timeout=8.0, step=0.04):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(step)
    return None


def _wait_run(client, auth, run_id, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in TERMINAL:
            return status
        time.sleep(0.03)
    return status


def _calls(fake_llm):
    return [b for (_m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]


def _make_job(conn, name="아침 요약", schedule="0 9 * * *", mode="readonly", **kw):
    fields = {"name": name, "prompt": "어제 대화를 요약해 줘", "schedule": schedule, "mode": mode}
    fields.update(kw)
    return cron.create_job(conn, **fields)


def _stub_start(monkeypatch, calls):
    """tick 테스트용 — 실제 run 스레드를 띄우지 않고 cron_runs(running) 행만 만든다."""
    def fake(settings_, conn_, job, *, trigger, scheduled_for, now_iso):
        cr_id = cron._insert_cron_run(conn_, job_id=job["id"], run_id=None, scheduled_for=scheduled_for,
                                      trigger=trigger, status="running", now_iso=now_iso)
        conn_.execute("UPDATE cron_jobs SET last_run_at = ?, last_status = 'running' WHERE id = ?",
                      (now_iso, job["id"]))
        calls.append({"job_id": job["id"], "trigger": trigger, "scheduled_for": scheduled_for})
        return {"cron_run_id": cr_id, "run_id": None, "job_id": job["id"]}
    monkeypatch.setattr(cron, "_start_run", fake)


# ── 1. cron 식과 다음 실행 시각 ──────────────────────────────────────────
def test_validate_schedule_normalizes_and_rejects_bad_expressions():
    assert cron.validate_schedule("  0   9 * * *  ") == "0 9 * * *"
    assert cron.validate_schedule("*/15 8-18 * * 1-5") == "*/15 8-18 * * 1-5"
    assert cron.validate_schedule("0 0 1,15 * 0") == "0 0 1,15 * 0"
    bad = ["", "0 9 * *", "0 9 * * * *", "61 * * * *", "* 24 * * *", "* * 32 * *", "* * * 13 *",
           "* * * * 8", "a * * * *", "*/0 * * * *", "1-5/0 * * * *", "5-1 * * * *", "0 9 * * 1#2"]
    for expr in bad:
        with pytest.raises(cron.CronError) as err:
            cron.validate_schedule(expr)
        assert str(err.value), expr


def test_next_run_timezones_weekly_monthly_and_dst():
    # 매일 09:00 KST = 00:00 UTC
    assert cron.to_utc_iso(cron.next_run("0 9 * * *", after=_utc(2026, 12, 16, 15, 0), tz="Asia/Seoul")) == "2026-12-17T00:00:00+00:00"
    # 같은 식을 UTC 로 보면 09:00 UTC
    assert cron.to_utc_iso(cron.next_run("0 9 * * *", after=_utc(2026, 12, 16, 15, 0), tz="UTC")) == "2026-12-17T09:00:00+00:00"
    # 매시 정각: 00:30 KST(15:30 UTC) → 01:00 KST(16:00 UTC)
    assert cron.to_utc_iso(cron.next_run("0 * * * *", after=_utc(2026, 12, 16, 15, 30), tz="Asia/Seoul")) == "2026-12-16T16:00:00+00:00"
    # 매주 월요일 09:00 KST: 2026-12-16(수) → 12-21(월) 00:00 UTC
    assert cron.to_utc_iso(cron.next_run("0 9 * * 1", after=_utc(2026, 12, 16, 15, 0), tz="Asia/Seoul")) == "2026-12-21T00:00:00+00:00"
    # 요일 7 = 일요일
    assert cron.to_utc_iso(cron.next_run("0 9 * * 7", after=_utc(2026, 12, 16, 15, 0), tz="Asia/Seoul")) == "2026-12-20T00:00:00+00:00"
    # 매월 31일 00:00 KST — 1월엔 31일, 2월엔 없어서 3월 31일로 건너뛴다
    jan31 = cron.next_run("0 0 31 * *", after=_kst(2027, 1, 1, 0, 0), tz="Asia/Seoul")
    assert cron.to_utc_iso(jan31) == "2027-01-30T15:00:00+00:00"
    mar31 = cron.next_run("0 0 31 * *", after=_kst(2027, 2, 1, 0, 0), tz="Asia/Seoul")
    assert cron.to_utc_iso(mar31) == "2027-03-30T15:00:00+00:00"
    # 미국 DST 전환일(2027-03-14) — 02:30 은 그날 존재하지 않지만 다음 시각은 그날 안에서 단조 증가해야 한다
    ny = "America/New_York"
    t = _utc(2027, 3, 13, 12, 0)
    prev = None
    for _ in range(4):
        t = cron.next_run("30 2 * * *", after=t, tz=ny)
        assert prev is None or t > prev
        prev = t
    assert t.date() == datetime(2027, 3, 16).date() or t.date() <= datetime(2027, 3, 17).date()
    assert cron.describe("0 9 * * *") == "매일 09:00" and cron.describe("5 4 * * *") == "5 4 * * *"
    assert cron.local_text("2026-12-17T00:00:00+00:00", "Asia/Seoul") == "2026-12-17 09:00"
    assert cron.local_text("", "Asia/Seoul") == "" and cron.local_text("garbage", "Asia/Seoul") == ""


# ── 2. 스케줄러 tick ─────────────────────────────────────────────────────
def test_tick_starts_due_job_and_advances_next_run(settings, monkeypatch):
    conn = connect(settings.db_path)
    calls = []
    try:
        _stub_start(monkeypatch, calls)
        job = _make_job(conn, now=_utc(2026, 12, 16, 15, 0))          # 다음 실행 2026-12-17 00:00Z
        assert job["next_run_at"] == "2026-12-17T00:00:00+00:00"
        assert cron.tick(settings, conn, now=_utc(2026, 12, 16, 23, 59, 30))["started"] == []   # 아직 아님
        res = cron.tick(settings, conn, now=_utc(2026, 12, 17, 0, 0, 30))                        # 30초 늦음 = 정시
        assert [s["job_id"] for s in res["started"]] == [job["id"]] and res["started"][0]["trigger"] == "schedule"
        assert calls == [{"job_id": job["id"], "trigger": "schedule", "scheduled_for": "2026-12-17T00:00:00+00:00"}]
        again = cron.get_job(conn, job["id"])
        assert again["next_run_at"] == "2026-12-18T00:00:00+00:00" and again["last_status"] == "running"
        assert again["last_run_at"] == "2026-12-17T00:00:30+00:00"
        rows = cron.list_runs(conn, job["id"])
        assert len(rows) == 1 and rows[0]["status"] == "running" and rows[0]["trigger"] == "schedule"
        # 같은 tick 을 다시 불러도 두 번 실행하지 않는다
        assert cron.tick(settings, conn, now=_utc(2026, 12, 17, 0, 0, 45))["started"] == []
    finally:
        conn.close()


def test_tick_skips_disabled_paused_and_master_off(settings, monkeypatch):
    conn = connect(settings.db_path)
    calls = []
    try:
        _stub_start(monkeypatch, calls)
        now = _utc(2026, 12, 17, 0, 0, 30)
        off = _make_job(conn, name="꺼진 예약", schedule="0 9 * * *", now=_utc(2026, 12, 16, 15, 0), enabled=False)
        assert cron.tick(settings, conn, now=now)["started"] == [] and cron.get_job(conn, off["id"])["last_run_at"] is None
        paused = _make_job(conn, name="자동 정지 예약", schedule="0 9 * * *", now=_utc(2026, 12, 16, 15, 0))
        conn.execute("UPDATE cron_jobs SET paused = 1, pause_reason = 'failures' WHERE id = ?", (paused["id"],))
        assert cron.tick(settings, conn, now=now)["started"] == []
        repo.set_setting(conn, "cron.enabled", False)
        res = cron.tick(settings, conn, now=now)
        assert res["enabled"] is False and res["started"] == [] and calls == []
    finally:
        conn.close()


def test_tick_skips_overlap_and_busy(settings, monkeypatch):
    conn = connect(settings.db_path)
    calls = []
    try:
        _stub_start(monkeypatch, calls)
        base = _utc(2026, 12, 16, 15, 0)
        now = _utc(2026, 12, 17, 0, 0, 30)
        a = _make_job(conn, name="A", schedule="0 9 * * *", now=base)
        b = _make_job(conn, name="B", schedule="0 9 * * *", now=base)
        assert a["id"] != b["id"]
        # A 는 이미 실행 중 → overlap, 동시 실행 수 1 이라 B 는 busy 로 건너뛴다
        cron._insert_cron_run(conn, job_id=a["id"], run_id=None, scheduled_for=a["next_run_at"],
                              trigger="schedule", status="running", now_iso="2026-12-17T00:00:00+00:00")
        res = cron.tick(settings, conn, now=now)
        assert [(s["job_id"], s["reason"]) for s in res["skipped"]] == [(a["id"], "overlap"), (b["id"], "busy")]
        assert res["started"] == []
        skip_row = cron.list_runs(conn, a["id"])[0]
        assert skip_row["status"] == "skipped" and skip_row["skip_reason"] == "overlap"
        assert cron.get_job(conn, a["id"])["next_run_at"] == "2026-12-18T00:00:00+00:00"   # 건너뛰어도 다음 예정으로 전진
        assert cron.list_runs(conn, b["id"])[0]["skip_reason"] == "busy"
        # 동시 실행 수가 1이라 같은 tick 에서는 첫 예약(A)만 시작되고 B·C 는 busy 로 건너뛴다
        c = _make_job(conn, name="C", schedule="0 9 * * *", now=_utc(2026, 12, 17, 15, 0))
        conn.execute("DELETE FROM cron_runs")
        res2 = cron.tick(settings, conn, now=_utc(2026, 12, 18, 0, 0, 20))
        assert [s["job_id"] for s in res2["started"]] == [a["id"]]
        assert [(s["job_id"], s["reason"]) for s in res2["skipped"]] == [(b["id"], "busy"), (c["id"], "busy")]
        assert cron.list_runs(conn, c["id"])[0]["skip_reason"] == "busy"
        # 동시 실행 수를 2로 올리면 두 예약이 함께 시작된다
        repo.set_setting(conn, "cron.max_parallel_jobs", 2)
        conn.execute("DELETE FROM cron_runs")
        res3 = cron.tick(settings, conn, now=_utc(2026, 12, 19, 0, 0, 20))
        assert sorted(s["job_id"] for s in res3["started"]) == sorted([a["id"], b["id"]])
        assert any(s["job_id"] == c["id"] and s["reason"] == "busy" for s in res3["skipped"])
    finally:
        conn.close()


def test_tick_skips_when_month_budget_exceeded(settings, monkeypatch):
    conn = connect(settings.db_path)
    calls = []
    try:
        _stub_start(monkeypatch, calls)
        base = _utc(2026, 12, 16, 15, 0)
        now = _utc(2026, 12, 17, 0, 0, 30)
        job = _make_job(conn, now=base)
        repo.set_setting(conn, "budget.monthly_cap_krw", 100)
        repo.set_setting(conn, "budget.usd_krw_rate", 1400)
        repo.record_usage(conn, run_id=None, purpose="chat", provider="custom", model="m",
                          prompt_tokens=1, completion_tokens=1, cost_usd=1.0)   # ≈1,400원 > 한도 100원
        res = cron.tick(settings, conn, now=now)
        assert res["started"] == [] and [(s["job_id"], s["reason"]) for s in res["skipped"]] == [(job["id"], "budget")]
        row = cron.list_runs(conn, job["id"])[0]
        assert row["status"] == "skipped" and row["skip_reason"] == "budget"
        # 건너뛰기 설정을 끄면 한도와 무관하게 실행
        repo.set_setting(conn, "cron.skip_when_over_budget", False)
        res2 = cron.tick(settings, conn, now=_utc(2026, 12, 18, 0, 0, 30))
        assert [s["job_id"] for s in res2["started"]] == [job["id"]]
    finally:
        conn.close()


def test_tick_missed_policy_once_within_grace_and_skip(settings, monkeypatch):
    conn = connect(settings.db_path)
    calls = []
    try:
        _stub_start(monkeypatch, calls)
        job = _make_job(conn, now=_utc(2026, 12, 16, 15, 0))           # 예정 2026-12-17 00:00Z
        # 3시간 늦게(앱이 켜짐) → 유예 24시간 안 → catch_up 1회
        res = cron.tick(settings, conn, now=_utc(2026, 12, 17, 3, 0, 0))
        assert [(s["job_id"], s["trigger"]) for s in res["started"]] == [(job["id"], "catch_up")]
        assert calls[0]["scheduled_for"] == "2026-12-17T00:00:00+00:00"
        assert cron.get_job(conn, job["id"])["next_run_at"] == "2026-12-18T00:00:00+00:00"   # 지금 기준 다음 정시
        # 여러 번 놓쳐도(하루 반 지남) 1회만 보완: 표식은 1개
        conn.execute("DELETE FROM cron_runs")
        conn.execute("UPDATE cron_jobs SET paused = 0 WHERE id = ?", (job["id"],))
        conn.execute("UPDATE cron_jobs SET next_run_at = '2026-12-18T00:00:00+00:00' WHERE id = ?", (job["id"],))
        res2 = cron.tick(settings, conn, now=_utc(2026, 12, 19, 12, 0, 0))   # 36시간 늦음 > 유예 24시간
        assert res2["started"] == [] and [(s["job_id"], s["reason"]) for s in res2["skipped"]] == [(job["id"], "missed")]
        row = cron.list_runs(conn, job["id"])[0]
        assert row["status"] == "skipped" and row["skip_reason"] == "missed"
        nxt = cron.get_job(conn, job["id"])
        assert nxt["next_run_at"] == "2026-12-20T00:00:00+00:00" and nxt["last_status"] == "skipped"
        # 정책 skip 이면 유예 안이어도 건너뛴다
        repo.set_setting(conn, "cron.missed_policy", "skip")
        conn.execute("UPDATE cron_jobs SET next_run_at = '2026-12-21T00:00:00+00:00' WHERE id = ?", (job["id"],))
        res3 = cron.tick(settings, conn, now=_utc(2026, 12, 21, 2, 0, 0))
        assert res3["started"] == [] and res3["skipped"][0]["reason"] == "missed"
    finally:
        conn.close()


# ── 3. 실행기 연동 — 예약 실행의 모드·안전장치 ──────────────────────────
def test_readonly_job_denies_write_tool_and_reports(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    job = client.post("/api/cron", headers=auth, json={
        "name": "보고서 쓰기", "prompt": "report.txt 를 만들어 줘", "schedule": "0 9 * * *", "mode": "readonly"}).json()["job"]
    target = work / "report.txt"
    fake_llm.script = [_plan("tool", tool="fs_write", args={"path": str(target), "content": "x"}, thought="쓰기"),
                       _plan("respond", text="읽기 전용 예약이라 파일을 쓸 수 없어요.")]
    r = client.post(f"/api/cron/{job['id']}/run", headers=auth)
    assert r.status_code == 200 and r.json()["run_id"]
    status = _wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "completed"
    assert not target.exists()
    system = _calls(fake_llm)[0]["messages"][0]["content"]
    assert prompts.CRON_RUN_NOTE.splitlines()[0] in system          # "## 예약 실행 안내"
    steps = _db(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (r.json()["run_id"],))
    assert any("실행할 수 없습니다" in (s["observation"] or "") for s in steps)
    cron_row = _db(settings, "SELECT * FROM cron_runs WHERE job_id = ?", (job["id"],))[0]
    assert cron_row["status"] == "completed" and "읽기 전용 예약이라" in cron_row["result_text"]
    saved = cron.get_job(connect(settings.db_path), job["id"])
    assert saved["last_status"] == "completed" and saved["consecutive_failures"] == 0
    sess = repo.get_session(connect(settings.db_path), saved["session_id"])
    assert sess["title"] == "예약 · 보고서 쓰기"
    assert _db(settings, "SELECT COUNT(*) AS n FROM approvals")[0]["n"] == 0


def test_autonomy_job_writes_without_approval_card(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])          # 전역은 기본 approve 여도
    job = client.post("/api/cron", headers=auth, json={
        "name": "자동 저장", "prompt": "note.txt 를 써줘", "schedule": "0 9 * * *", "mode": "autonomy"}).json()["job"]
    target = work / "note.txt"
    fake_llm.script = [_plan("tool", tool="fs_write", args={"path": str(target), "content": "예약 저장\n"}, thought="쓰기"),
                       _plan("respond", text="저장했어요.")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    assert target.read_text(encoding="utf-8") == "예약 저장\n"
    assert _db(settings, "SELECT COUNT(*) AS n FROM approvals")[0]["n"] == 0
    assert _db(settings, "SELECT status FROM tool_calls WHERE run_id = ?", (run_id,))[0]["status"] == "succeeded"
    assert "## 예약 실행 안내" in _calls(fake_llm)[0]["messages"][0]["content"]


def test_autonomy_job_cannot_write_protected_file_or_delete(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    victim = work / "victim.txt"; victim.write_text("지우지 마", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    job = client.post("/api/cron", headers=auth, json={
        "name": "자율 예약", "prompt": "기억을 고치고 파일을 지워줘", "schedule": "0 9 * * *", "mode": "autonomy"}).json()["job"]
    memory_before = (settings.data_dir / "MEMORY.md").read_text(encoding="utf-8")
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(settings.data_dir / "MEMORY.md"), "content": "덮어쓰기", "mode": "overwrite"}, thought="기억 수정"),
        _plan("tool", tool="fs_delete", args={"path": str(victim)}, thought="삭제"),
        _plan("respond", text="둘 다 거부돼서 하지 못했어요."),
    ]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "completed"
    assert (settings.data_dir / "MEMORY.md").read_text(encoding="utf-8") == memory_before
    assert victim.exists()
    assert _db(settings, "SELECT COUNT(*) AS n FROM approvals")[0]["n"] == 0         # 승인 카드를 만들지 않는다
    calls = _db(settings, "SELECT tool, status, error FROM tool_calls WHERE run_id = ? ORDER BY rowid", (run_id,))
    assert [(c["tool"], c["status"]) for c in calls] == [("fs_write", "denied"), ("fs_delete", "denied")]
    # 보호 파일 쓰기는 감사 M7 로 하드 거부, 일반 파일 삭제는 예약 자율 모드 승인 불가로 거부
    assert "보호" in (calls[0]["error"] or "")
    assert "예약 실행에서는 승인이 필요한 도구" in (calls[1]["error"] or "")
    steps = _db(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
    assert any("보호" in (s["observation"] or "") for s in steps)
    assert any("예약 실행에서는 승인이 필요한 도구" in (s["observation"] or "") for s in steps)


def test_cron_ask_user_stops_with_needs_user_and_counts_as_failure(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    job = client.post("/api/cron", headers=auth, json={
        "name": "질문하는 예약", "prompt": "정리해 줘", "schedule": "0 9 * * *"}).json()["job"]
    fake_llm.script = [_plan("ask_user", question="어떤 파일을 말하나요?")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    status = _wait_run(client, auth, run_id)
    assert status["status"] == "failed" and status["stop_reason"] == "needs_user"
    assert "예약 실행이라 사용자 질문이 필요해 멈췄어요" in (status.get("error") or "")
    row = _db(settings, "SELECT * FROM cron_runs WHERE job_id = ?", (job["id"],))[0]
    assert row["status"] == "failed" and "어떤 파일을 말하나요?" in row["result_text"]
    saved = cron.get_job(connect(settings.db_path), job["id"])
    assert saved["consecutive_failures"] == 1 and saved["last_status"] == "failed"
    # 질문 이벤트(카드)는 만들지 않는다
    assert _db(settings, "SELECT COUNT(*) AS n FROM run_events WHERE run_id = ? AND type = 'question'", (run_id,))[0]["n"] == 0


def test_cron_job_max_steps_is_enforced(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    job = client.post("/api/cron", headers=auth, json={
        "name": "한 단계만", "prompt": "폴더를 보고 답해줘", "schedule": "0 9 * * *", "max_steps": 1}).json()["job"]
    fake_llm.script = [_plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록"),
                       _plan("respond", text="안 나와야 하는 답")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    status = _wait_run(client, auth, run_id)
    assert status["status"] != "completed"
    assert len(_calls(fake_llm)) == 1                              # 두 번째 계획은 묻지 않는다


def test_cron_job_budget_seconds_overrides_global(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    job = client.post("/api/cron", headers=auth, json={
        "name": "짧은 시간 예산", "prompt": "폴더를 보고 답해줘", "schedule": "0 9 * * *",
        "max_budget_seconds": 1}).json()["job"]
    fake_llm.delay = 1.2                                            # 첫 호출에서 1초 예산을 넘긴다
    fake_llm.script = [_plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록"),
                       _plan("respond", text="안 나와야 하는 답")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    status = _wait_run(client, auth, run_id, timeout=12.0)
    fake_llm.delay = 0.0
    assert status["status"] == "failed" and status["stop_reason"] == "run_budget_exceeded"
    row = _db(settings, "SELECT status FROM cron_runs WHERE job_id = ?", (job["id"],))[0]
    assert row["status"] == "failed"
    # 전역 예산(기본 600초)보다 job 예산이 우선했다 = 1초 만에 멈췄다


# ── 4. 실패 카운트·자동 일시정지·재개·보관 ────────────────────────────────
def test_consecutive_failures_auto_pause_and_resume_resets(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    job = client.post("/api/cron", headers=auth, json={
        "name": "실패하는 예약", "prompt": "해줘", "schedule": "0 9 * * *"}).json()["job"]
    for i in range(1, 4):
        fake_llm.script = [_plan("ask_user", question=f"질문 {i}")]
        run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
        assert _wait_run(client, auth, run_id)["status"] == "failed"
        saved = cron.get_job(connect(settings.db_path), job["id"])
        assert saved["consecutive_failures"] == i
    saved = cron.get_job(connect(settings.db_path), job["id"])
    assert saved["paused"] == 1 and saved["pause_reason"] == "failures"      # 기본 failure_pause_after = 3
    # 자동 일시정지된 예약은 tick 이 집지 않는다
    conn = connect(settings.db_path)
    try:
        assert cron.tick(settings, conn, now=cron.utc_now() + timedelta(days=2))["started"] == []
    finally:
        conn.close()
    # 재개(PATCH enabled=true) → 자동 일시정지 해제·카운터 0·다음 정시로 재계산
    resumed = client.patch(f"/api/cron/{job['id']}", headers=auth, json={"enabled": True}).json()["job"]
    assert resumed["paused"] == 0 and resumed["consecutive_failures"] == 0 and resumed["enabled"] == 1
    assert cron.parse_iso(resumed["next_run_at"]) > cron.utc_now()
    # 성공하면 카운터가 0 으로 돌아간다
    fake_llm.script = [_plan("ask_user", question="질문 하나")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    assert _wait_run(client, auth, run_id)["status"] == "failed"
    assert cron.get_job(connect(settings.db_path), job["id"])["consecutive_failures"] == 1
    fake_llm.script = [_plan("respond", text="이번엔 성공했어요.")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    saved = cron.get_job(connect(settings.db_path), job["id"])
    assert saved["consecutive_failures"] == 0 and saved["last_status"] == "completed" and saved["paused"] == 0


def test_output_retention_prunes_old_cron_runs(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    client.put("/api/settings", headers=auth, json={"cron.output_retention": 5})
    job = client.post("/api/cron", headers=auth, json={
        "name": "보관 테스트", "prompt": "해줘", "schedule": "0 9 * * *"}).json()["job"]
    conn = connect(settings.db_path)
    try:
        for i in range(7):          # 오래된 기록 7개 (완료)
            cron._insert_cron_run(conn, job_id=job["id"], run_id=None, scheduled_for=f"2026-12-0{i + 1}T00:00:00+00:00",
                                  trigger="schedule", status="completed", now_iso=f"2026-12-0{i + 1}T00:05:00+00:00")
            conn.execute("UPDATE cron_runs SET created_at = ?, finished_at = ? WHERE job_id = ? AND scheduled_for = ?",
                         (f"2026-12-0{i + 1}T00:05:00+00:00", f"2026-12-0{i + 1}T00:05:00+00:00", job["id"],
                          f"2026-12-0{i + 1}T00:00:00+00:00"))
    finally:
        conn.close()
    assert len(cron.list_runs(connect(settings.db_path), job["id"], limit=50)) == 7
    fake_llm.script = [_plan("respond", text="새 실행이에요.")]
    run_id = client.post(f"/api/cron/{job['id']}/run", headers=auth).json()["run_id"]
    assert _wait_run(client, auth, run_id)["status"] == "completed"
    rows = cron.list_runs(connect(settings.db_path), job["id"], limit=50)
    assert len(rows) == 5 and rows[0]["status"] == "completed" and "새 실행이에요" in rows[0]["result_text"]
    assert not any(r["scheduled_for"] == "2026-12-01T00:00:00+00:00" for r in rows)   # 가장 오래된 것부터 지워짐


# ── 5. 시작 정리 · 시간대 · 스케줄러 게이팅 ─────────────────────────────
def test_reconcile_startup_closes_interrupted_cron_runs(settings):
    conn = connect(settings.db_path)
    try:
        job = _make_job(conn)
        sess = repo.create_session(conn, "예약 · 아침 요약")
        run = repo.create_run(conn, sess["id"], "요약해 줘", status="running")
        cr_id = cron._insert_cron_run(conn, job_id=job["id"], run_id=run["id"], scheduled_for="2026-12-17T00:00:00+00:00",
                                      trigger="schedule", status="running", now_iso="2026-12-17T00:00:01+00:00")
        conn.execute("UPDATE cron_jobs SET last_status = 'running' WHERE id = ?", (job["id"],))
        # 이미 끝난 run 이 남아 있는 기록도 함께 닫힌다
        sess2 = repo.create_session(conn, "예약 · 둘째")
        run2 = repo.create_run(conn, sess2["id"], "요약", status="completed")
        cr2 = cron._insert_cron_run(conn, job_id=job["id"], run_id=run2["id"], scheduled_for="2026-12-16T00:00:00+00:00",
                                    trigger="schedule", status="running", now_iso="2026-12-16T00:00:01+00:00")
        res = cron.reconcile_startup(settings, conn, now=_utc(2026, 12, 17, 1, 0, 0))
        assert res["interrupted"] == 2
        rows = {r["id"]: r for r in _db(settings, "SELECT * FROM cron_runs")}
        assert rows[cr_id]["status"] == "canceled" and rows[cr_id]["skip_reason"] == "interrupted"
        assert "앱이 꺼져 실행이 중단됐어요" in rows[cr_id]["result_text"]
        r1 = repo.get_run(conn, run["id"])
        assert r1["status"] == "canceled" and r1["stop_reason"] == "interrupted"
        assert _db(settings, "SELECT COUNT(*) AS n FROM run_events WHERE run_id = ? AND type = 'done'", (run["id"],))[0]["n"] == 1
        assert rows[cr2]["status"] == "completed"               # 실제로 끝난 run 은 그 상태로 닫힘
        assert cron.get_job(conn, job["id"])["last_status"] == "canceled"
        # 두 번째 호출은 아무것도 하지 않는다
        assert cron.reconcile_startup(settings, conn)["interrupted"] == 0
    finally:
        conn.close()


def test_timezone_change_recomputes_next_runs(client, auth, settings):
    created = client.post("/api/cron", headers=auth, json={
        "name": "아침 9시", "prompt": "해줘", "schedule": "0 9 * * *"}).json()["job"]
    assert created["next_run_local"].endswith("09:00")
    assert client.get("/api/cron", headers=auth).json()["timezone"] == "Asia/Seoul"
    assert client.put("/api/settings", headers=auth, json={"timezone": "UTC"}).status_code == 200
    job = client.get("/api/cron", headers=auth).json()["jobs"][0]
    assert client.get("/api/cron", headers=auth).json()["timezone"] == "UTC"
    dt = cron.parse_iso(job["next_run_at"]).astimezone(timezone.utc)
    assert (dt.hour, dt.minute) == (9, 0)                       # UTC 기준 09:00 으로 다시 계산됨
    assert job["next_run_local"].endswith("09:00") and job["describe"] == "매일 09:00"


def test_scheduler_thread_gated_by_settings(tmp_path):
    s = Settings(data_dir=tmp_path / "sched", token="test-launch-token-1234567890", reflection_enabled=False,
                 scheduler_enabled=True)
    init_db(s.db_path)
    with TestClient(create_app(s), base_url="http://127.0.0.1") as _c:
        sched = cron.get_scheduler(s)
        assert sched is not None and sched.thread is not None and sched.thread.is_alive()
        assert sched.thread.name == "cron-scheduler" and sched.thread.daemon is True
    assert sched.thread is not None and not sched.thread.is_alive()      # 앱 종료(lifespan)에서 멈춘다
    assert cron.get_scheduler(s) is None
    # 기본 설정(scheduler_enabled=False 인 테스트 픽스처)에서는 스레드가 없다
    s2 = Settings(data_dir=tmp_path / "sched2", token="t", reflection_enabled=False, scheduler_enabled=False)
    init_db(s2.db_path)
    with TestClient(create_app(s2), base_url="http://127.0.0.1"):
        assert cron.get_scheduler(s2) is None
        assert not any(t.name == "cron-scheduler" and t.is_alive() for t in __import__("threading").enumerate())


# ── 6. API ───────────────────────────────────────────────────────────────
def test_cron_api_crud_and_validation(client, auth, settings):
    bad_payloads = [
        {"name": "", "prompt": "해줘", "schedule": "0 9 * * *"},
        {"name": "이름", "prompt": " ", "schedule": "0 9 * * *"},
        {"name": "이름", "prompt": "해줘", "schedule": "0 9 * *"},
        {"name": "이름", "prompt": "해줘", "schedule": "0 0 31 2 *"},
        {"name": "이름", "prompt": "해줘", "schedule": "0 9 * * *", "mode": "nope"},
        {"name": "이름", "prompt": "해줘", "schedule": "0 9 * * *", "max_steps": 0},
        {"name": "이름", "prompt": "해줘", "schedule": "0 9 * * *", "max_steps": 21},
        {"name": "이름", "prompt": "해줘", "schedule": "0 9 * * *", "max_budget_seconds": -1},
        {"name": "이름", "prompt": "해줘", "schedule": "0 9 * * *", "max_budget_seconds": 3601},
    ]
    for payload in bad_payloads:
        r = client.post("/api/cron", headers=auth, json=payload)
        assert r.status_code == 422, (payload, r.status_code)
        assert r.json()["error"]["message"]
    # 기본값: default_mode(readonly)·default_max_steps(6)·default_max_budget_seconds(180)
    created = client.post("/api/cron", headers=auth, json={
        "name": "아침 요약", "prompt": "어제 대화를 5줄로 요약해 줘", "schedule": " 0  9 * * * "})
    assert created.status_code == 201
    job = created.json()["job"]
    assert job["schedule"] == "0 9 * * *" and job["mode"] == "readonly" and job["max_steps"] == 6
    assert job["max_budget_seconds"] == 180 and job["enabled"] == 1 and job["describe"] == "매일 09:00"
    assert job["next_run_local"].endswith("09:00") and len(job["next_run_local"]) == 16
    jid = job["id"]
    # 수정
    upd = client.put(f"/api/cron/{jid}", headers=auth, json={
        "name": "아침 요약 2", "schedule": "30 7 * * 1-5", "mode": "autonomy", "max_steps": 10, "max_budget_seconds": 0})
    assert upd.status_code == 200
    j2 = upd.json()["job"]
    assert j2["name"] == "아침 요약 2" and j2["schedule"] == "30 7 * * 1-5" and j2["mode"] == "autonomy"
    assert j2["max_steps"] == 10 and j2["max_budget_seconds"] == 0
    dt = cron.parse_iso(j2["next_run_at"]).astimezone(KST)
    assert (dt.hour, dt.minute) == (7, 30) and dt.weekday() < 5       # 평일 07:30 KST
    assert client.put(f"/api/cron/{jid}", headers=auth, json={"schedule": "bad"}).status_code == 422
    assert client.put("/api/cron/cj_missing", headers=auth, json={"name": "x"}).status_code == 404
    # 일시정지·재개
    paused = client.patch(f"/api/cron/{jid}", headers=auth, json={"enabled": False}).json()["job"]
    assert paused["enabled"] == 0 and paused["paused"] == 1 and paused["pause_reason"] == "user"
    resumed = client.patch(f"/api/cron/{jid}", headers=auth, json={"enabled": True}).json()["job"]
    assert resumed["enabled"] == 1 and resumed["paused"] == 0
    assert client.patch(f"/api/cron/{jid}", headers=auth, json={"enabled": "yes"}).status_code == 422
    # 목록
    listing = client.get("/api/cron", headers=auth).json()
    assert [j["id"] for j in listing["jobs"]] == [jid] and listing["unread"] == 0
    assert listing["settings"]["missed_policy"] == "once" and listing["settings"]["max_parallel_jobs"] == 1
    assert listing["scheduler"] == {"enabled": False, "running": False, "ticks": 0}
    # 삭제
    assert client.delete(f"/api/cron/{jid}", headers=auth).json() == {"ok": True}
    assert client.get("/api/cron", headers=auth).json()["jobs"] == []
    assert client.delete(f"/api/cron/{jid}", headers=auth).status_code == 404


def test_cron_api_manual_run_conflict_runs_detail_unread_and_delete(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    job = client.post("/api/cron", headers=auth, json={
        "name": "요약 실행", "prompt": "폴더를 보고 요약해 줘", "schedule": "0 9 * * *"}).json()["job"]
    jid = job["id"]
    # 활성 실행이 있으면 즉시 실행은 409
    conn = connect(settings.db_path)
    try:
        cron._insert_cron_run(conn, job_id=jid, run_id=None, scheduled_for=cron.to_utc_iso(cron.utc_now()),
                              trigger="schedule", status="running", now_iso=cron.to_utc_iso(cron.utc_now()))
    finally:
        conn.close()
    conflict = client.post(f"/api/cron/{jid}/run", headers=auth)
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "invalid_state"
    conn = connect(settings.db_path)
    try:
        conn.execute("DELETE FROM cron_runs")
    finally:
        conn.close()
    # 일시정지 상태여도 즉시 실행은 된다(trigger=manual)
    client.patch(f"/api/cron/{jid}", headers=auth, json={"enabled": False})
    fake_llm.script = [_plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록"),
                       _plan("respond", text="폴더가 비어 있어요. 요약할 내용이 없어요.")]
    started = client.post(f"/api/cron/{jid}/run", headers=auth)
    assert started.status_code == 200 and started.json()["run_id"] and started.json()["cron_run_id"]
    assert _wait_run(client, auth, started.json()["run_id"])["status"] == "completed"
    assert client.post("/api/cron/cj_missing/run", headers=auth).status_code == 404
    # 최근 실행 기록
    runs = client.get(f"/api/cron/{jid}/runs?limit=5", headers=auth).json()
    assert runs["count"] == 1
    row = runs["runs"][0]
    assert row["trigger"] == "manual" and row["status"] == "completed" and row["scheduled_local"]
    assert len(row["result_text"]) <= 200 and "요약할 내용이 없어요" in row["result_text"]
    # 상세: 전체 결과 + 도구 호출 요약
    detail = client.get(f"/api/cron/runs/{row['id']}", headers=auth).json()
    assert "## 예약 실행" not in detail["result_text"]
    assert [c["tool"] for c in detail["tool_calls"]] == ["fs_list"] and detail["tool_calls"][0]["status"] == "succeeded"
    assert client.get("/api/cron/runs/cr_missing", headers=auth).status_code == 404
    assert client.get("/api/cron/cj_missing/runs", headers=auth).status_code == 404
    # 안 읽음 배지 → seen 하면 0
    assert client.get("/api/cron", headers=auth).json()["unread"] == 1
    seen = client.post("/api/cron/seen", headers=auth).json()
    assert seen["unread"] == 0 and client.get("/api/cron", headers=auth).json()["unread"] == 0
    # 삭제: 실행 기록은 지워지고 대화 세션은 남는다
    session_id = cron.get_job(conn_c(settings), jid)["session_id"]
    assert session_id
    assert client.delete(f"/api/cron/{jid}", headers=auth).status_code == 200
    assert _db(settings, "SELECT COUNT(*) AS n FROM cron_runs")[0]["n"] == 0
    conn = connect(settings.db_path)
    try:
        assert repo.get_session(conn, session_id) is not None
    finally:
        conn.close()


def conn_c(settings):
    return connect(settings.db_path)


def test_cron_settings_validation(client, auth):
    ok = client.put("/api/settings", headers=auth, json={
        "cron.enabled": True, "cron.missed_policy": "skip", "cron.missed_grace_hours": 12,
        "cron.max_parallel_jobs": 2, "cron.default_mode": "autonomy", "cron.default_max_steps": 8,
        "cron.default_max_budget_seconds": 300, "cron.skip_when_over_budget": False,
        "cron.failure_pause_after": 5, "cron.output_retention": 30})
    assert ok.status_code == 200
    s = ok.json()["settings"]
    assert (s["cron.missed_policy"], s["cron.missed_grace_hours"], s["cron.max_parallel_jobs"]) == ("skip", 12, 2)
    assert (s["cron.default_mode"], s["cron.default_max_steps"], s["cron.default_max_budget_seconds"]) == ("autonomy", 8, 300)
    assert s["cron.skip_when_over_budget"] is False and s["cron.failure_pause_after"] == 5 and s["cron.output_retention"] == 30
    for payload in ({"cron.missed_policy": "always"}, {"cron.default_mode": "full"},
                    {"cron.missed_grace_hours": 0}, {"cron.missed_grace_hours": 169},
                    {"cron.max_parallel_jobs": 0}, {"cron.max_parallel_jobs": 6},
                    {"cron.default_max_steps": 21}, {"cron.default_max_budget_seconds": 3601},
                    {"cron.failure_pause_after": -1}, {"cron.output_retention": 4}, {"cron.output_retention": 201},
                    {"cron.enabled": "yes"}):
        assert client.put("/api/settings", headers=auth, json=payload).status_code == 422, payload


# ── 7. UI 정적 가드 ──────────────────────────────────────────────────────
def test_m35_cron_ui_wired(client):
    cron_js = client.get("/cron.js").text
    for needle in ["window.BroccoliViews.cron", "/api/cron", 'data-act="run"', 'data-act="toggle"', 'data-act="delete"',
                   "/api/cron/seen", "cron-f-schedule", "data-freq", "매시", "매일", "매주", "매월",
                   "cron-f-preview", "/api/cron/preview", "cron-f-freq", "data-dow", "parseCronToPicker",
                   "직접 입력(고급)", "세부 설정 (기본값 권장)", "cron-f-details", "cron-f-hour", "cron-f-minute",
                   "cron-f-dom", "읽기 전용", "자율", "cron-runs-section", "cron-s-enabled", "cron-s-save",
                   "/api/cron/runs/", "data-run-detail"]:
        assert needle in cron_js, needle
    index = client.get("/").text
    assert 'data-view="cron"' in index and 'id="nav-cron-badge"' in index and '<script src="/cron.js' in index
    app_js = client.get("/app.js").text
    assert 'cron: "예약"' in app_js and "function loadCronBadge" in app_js and "loadCronBadge();" in app_js
    assert "setInterval(loadCronBadge" in app_js and "nav-cron-badge" in app_js
    style = client.get("/style.css").text
    for needle in [".nav-badge", ".cron-card", ".cron-run-row", ".cron-actions",
                   ".cron-builder", ".cron-freq", ".cron-pick", ".dow-list", ".dow-chip", ".cron-preview", ".cron-advanced"]:
        assert needle in style, needle
    assert "브로콜리가 켜져 있을 때만 실행돼요" in cron_js


# ── 8. 쉬운 스케줄 미리보기 (예약 화면 개편) ──────────────────────────────
def test_preview_text_korean_phrases():
    assert cron.preview_text("0 9 * * *") == "매일 오전 09:00에 실행돼요"
    assert cron.preview_text("30 14 * * *") == "매일 오후 02:30에 실행돼요"
    assert cron.preview_text("0 0 * * *") == "매일 오전 12:00에 실행돼요"
    assert cron.preview_text("0 12 * * *") == "매일 오후 12:00에 실행돼요"
    assert cron.preview_text("0 * * * *") == "매시 정각에 실행돼요"
    assert cron.preview_text("15 * * * *") == "매시 15분에 실행돼요"
    assert cron.preview_text("0 9 * * 1") == "매주 월요일 오전 09:00에 실행돼요"
    assert cron.preview_text("0 9 * * 1,3,5") == "매주 월·수·금요일 오전 09:00에 실행돼요"
    assert cron.preview_text("0 9 * * 0") == "매주 일요일 오전 09:00에 실행돼요"
    assert cron.preview_text("0 9 * * 1-5") == "매주 월·화·수·목·금요일 오전 09:00에 실행돼요"
    assert cron.preview_text("0 9 * * 1,2,3,4,5,6,0") == "매일 오전 09:00에 실행돼요"
    assert cron.preview_text("0 9 1 * *") == "매월 1일 오전 09:00에 실행돼요"
    assert cron.preview_text("0 0 25 * *") == "매월 25일 오전 12:00에 실행돼요"
    assert cron.preview_text("*/15 * * * *") == "15분마다 실행돼요"
    assert cron.preview_text("* * * * *") == "매분 실행돼요"
    # 선택기로 만들 수 없는 복잡한 식은 원문을 보여 준다
    assert cron.preview_text("0 9 * 1 *") == "cron 식 '0 9 * 1 *' 으로 실행돼요"
    try:
        cron.preview_text("not a cron")
        raise AssertionError("CronError 가 필요합니다")
    except cron.CronError:
        pass


def test_cron_preview_api(client, auth):
    r = client.post("/api/cron/preview", headers=auth, json={"schedule": "30 8 * * 2,4"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["schedule"] == "30 8 * * 2,4"
    assert d["preview"] == "매주 화·목요일 오전 08:30에 실행돼요"
    assert d["describe"] == "30 8 * * 2,4"
    assert len(d["next_run_local"]) == 16 and ":" in d["next_run_local"]
    # 다음 실행 시각은 선택한 시·분과 일치한다(설정 시간대 기준)
    assert d["next_run_local"].endswith("08:30")

    bad = client.post("/api/cron/preview", headers=auth, json={"schedule": "not cron"})
    assert bad.status_code == 422 and bad.json()["error"]["message"]
    empty = client.post("/api/cron/preview", headers=auth, json={})
    assert empty.status_code == 422


def test_job_public_includes_korean_preview(client, auth):
    r = client.post("/api/cron", headers=auth, json={"name": "아침 요약", "prompt": "요약해 줘", "schedule": "0 9 * * *"})
    assert r.status_code == 201, r.text
    job = r.json()["job"]
    assert job["preview"] == "매일 오전 09:00에 실행돼요"
    listed = client.get("/api/cron", headers=auth).json()["jobs"]
    assert listed and listed[0]["preview"] == "매일 오전 09:00에 실행돼요"
    assert listed[0]["describe"] == "매일 09:00"   # 기존 필드 유지
