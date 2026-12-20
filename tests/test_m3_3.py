"""M3-3: 최종 답변 스트리밍(JSON 부분 해석 → token 이벤트 → 화면 반쪽 버블) · 스킬 큐레이터(stale/archive/backup)."""

from __future__ import annotations

import json
import re
import time
import zipfile
from datetime import datetime, timedelta

from broccoli.core import curator, maintenance, planner, skills
from broccoli.db import repo
from broccoli.db.connection import connect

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
        time.sleep(0.03)
    return status


def _events(client, auth, run_id):
    out = []
    with client.stream("GET", f"/api/runs/{run_id}/events", headers=auth) as resp:
        assert resp.status_code == 200
        etype = None
        for line in resp.iter_lines():
            if line.startswith("event:"):
                etype = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                out.append((etype, json.loads(line.split(":", 1)[1].strip())))
    return out


def _messages(client, auth, sid):
    return client.get(f"/api/sessions/{sid}/messages", headers=auth).json()


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


# ── 스트리밍: 부분 파서 ───────────────────────────────────
def test_partial_respond_text_unit():
    f = planner.partial_respond_text
    assert f("") is None
    assert f('{"action":"tool","tool":"fs_read"') is None          # 도구 계획 — 흘리지 않는다
    assert f('{"action":"respon') is None                          # 아직 respond 확정 전
    assert f('{"action":"respond"') == ""                          # respond 확정, text 아직
    assert f('{"action":"respond","text":"') == ""
    assert f('{"action":"respond","text":"안녕') == "안녕"
    assert f('{"action":"respond","text":"안녕하세요, 콜리') == "안녕하세요, 콜리"
    # thought 가 먼저 와도 찾는다
    assert f('{"thought":"인사","action":"respond","text":"반가워') == "반가워"
    # 이스케이프: 완성된 것만 해석, 버퍼 끝에 잘린 이스케이프는 기다린다
    assert f('{"action":"respond","text":"줄1\\n줄2') == "줄1\n줄2"
    assert f('{"action":"respond","text":"줄1\\n줄2\\') == "줄1\n줄2"
    assert f('{"action":"respond","text":"따옴표 \\"안') == '따옴표 "안'
    assert f('{"action":"respond","text":"유니코드 \\u2764') == "유니코드 ❤"
    assert f('{"action":"respond","text":"절반 \\u27') == "절반 "
    assert f('{"action":"respond","text":"이모지 \\ud83d\\ude00 끝') == "이모지 😀 끝"
    # 닫는 따옴표 뒤의 다른 필드는 text 에 안 들어간다
    assert f('{"action":"respond","text":"끝","thought":"이유"}') == "끝"


# ── 스트리밍: 실행기·이벤트 ───────────────────────────────
def test_respond_streams_token_events_before_final_message(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)
    answer = "브로콜리는 초록색 채소이고, 콜리는 사용자님의 브로예요. 오늘도 도와드릴게요!"
    fake_llm.script = [_plan("respond", text=answer, thought="인사")]
    sid, run_id = _start(client, auth, "인사해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed"
    events = _events(client, auth, run_id)
    types = [t for t, _ in events]
    token_idx = [i for i, t in enumerate(types) if t == "token"]
    msg_idx = types.index("message")
    assert len(token_idx) >= 2 and max(token_idx) < msg_idx          # 토큰이 먼저, 최종 message 가 나중
    assert not any(t == "token_reset" for t in types)
    joined = "".join(d["delta"] for t, d in events if t == "token")
    assert joined == answer                                            # 조각을 이어 붙이면 최종 답변과 같다
    assert "".join(d["text"] for t, d in events if t == "token")       # 누적 text 도 함께 실린다
    assert events[msg_idx][1]["text"] == answer
    assert types[-1] == "done" and msg_idx < types.index("done")
    assert _messages(client, auth, sid)[-1]["content"] == answer


def test_tool_plan_streams_no_tokens_and_broken_respond_resets(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    # ① 도구 계획이면 token 이벤트가 없다
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록"),
        _plan("respond", text="폴더가 비어 있어요."),
    ]
    sid, run_id = _start(client, auth, "폴더 보여줘")
    assert _wait(client, auth, run_id)["status"] == "completed"
    tokens1 = [d for t, d in _events(client, auth, run_id) if t == "token"]
    # 두 번째 계획 호출(respond)에서만 토큰이 흐른다 — 첫 계획(도구)에서는 없음
    assert tokens1 and "".join(d["delta"] for d in tokens1) == "폴더가 비어 있어요."

    # ② respond 처럼 시작했지만 JSON 이 깨진 응답 → 흘린 반쪽 토큰을 token_reset 으로 지우고 교정
    fake_llm.script = ['{"action":"respond","text":"반쪽 답변을 쓰다가 끊김', _plan("respond", text="다시 답했어요.")]
    sid2, run_id2 = _start(client, auth, "다시")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed"
    events = _events(client, auth, run_id2)
    types = [t for t, _ in events]
    assert "token_reset" in types
    reset_at = types.index("token_reset")
    assert any(t == "token" for t in types[:reset_at])                 # 리셋 전에 반쪽 토큰이 있었다
    final = _messages(client, auth, sid2)[-1]["content"]
    assert final == "다시 답했어요."
    msg_at = max(i for i, t in enumerate(types) if t == "message")
    after_reset = "".join(d["delta"] for t, d in events[reset_at + 1:] if t == "token")
    assert after_reset == "다시 답했어요." and reset_at < msg_at


def test_streaming_disabled_setting_skips_tokens(client, auth, fake_llm):
    _setup(client, auth, fake_llm)
    assert client.put("/api/settings", headers=auth, json={"streaming.enabled": False}).status_code == 200
    fake_llm.script = [_plan("respond", text="스트리밍 없이 통째로 와요.")]
    sid, run_id = _start(client, auth, "안녕")
    assert _wait(client, auth, run_id)["status"] == "completed"
    types = [t for t, _ in _events(client, auth, run_id)]
    assert "token" not in types and "message" in types
    assert _messages(client, auth, sid)[-1]["content"] == "스트리밍 없이 통째로 와요."
    # 스트리밍 중에도 비스트리밍과 같은 결과·같은 사용량 1행
    usage = client.get("/api/usage?range=today", headers=auth).json()
    assert usage["today"]["calls"] == 1


def test_streaming_settings_validation_and_cursor(client, auth):
    ok = client.put("/api/settings", headers=auth, json={
        "streaming.edit_interval": 0.05, "streaming.buffer_threshold": 8, "streaming.cursor": "▌"})
    assert ok.status_code == 200
    s = ok.json()["settings"]
    assert s["streaming.edit_interval"] == 0.05 and s["streaming.buffer_threshold"] == 8 and s["streaming.cursor"] == "▌"
    assert client.put("/api/settings", headers=auth, json={"streaming.cursor": "123456789"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"streaming.edit_interval": -0.1}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"streaming.enabled": "yes"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"streaming.cursor": ""}).json()["settings"]["streaming.cursor"] == "▉"


def test_verify_nudge_resets_stream_before_final_answer(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    target = work / "app.py"
    _setup(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "x = 1\n"}, thought="작성"),
        _plan("respond", text="다 됐어요, 검증은 생략했어요."),
        _plan("tool", tool="fs_read", args={"path": str(target)}, thought="확인"),
        _plan("respond", text="파일을 다시 읽어 확인했어요."),
    ]
    sid, run_id = _start(client, auth, "코드 작성해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 3
    events = _events(client, auth, run_id)
    types = [t for t, _ in events]
    assert "token_reset" in types                              # 보류된 첫 답변 스트림이 지워졌다
    msgs = [d["text"] for t, d in events if t == "message"]
    assert msgs == ["파일을 다시 읽어 확인했어요."]               # 화면에는 최종 답만 남는다
    assert _messages(client, auth, sid)[-1]["content"] == "파일을 다시 읽어 확인했어요."


# ── 스트리밍: UI 정적 가드 ────────────────────────────────
def test_m33_streaming_and_curator_ui_wired(client):
    chat_js = client.get("/chat.js").text
    for needle in ['"token"', '"token_reset"', "function streamRow", "function appendStream", "function clearStream",
                   "stream-cursor", "appendStream(data.delta", "clearStream();"]:
        assert needle in chat_js, needle
    style = client.get("/style.css").text
    for needle in [".bubble.streaming", ".stream-cursor", "@keyframes stream-blink"]:
        assert needle in style, needle
    skills_js = client.get("/skills.js").text
    assert 'it.status === "stale"' in skills_js and "오래 안 씀" in skills_js
    assert ".badge.stale" in style


# ── 큐레이터 ──────────────────────────────────────────────
def _make_skill(settings, conn, name, desc="테스트용 스킬 설명입니다", body="## 절차\n1. 테스트한다."):
    return skills.create_skill(settings, conn, name=name, description=desc, body=body, triggers=["테스트"])


def _age_skill(settings, slug, days):
    """스킬 파일의 created·updated·last_used 를 days 일 전으로 되돌린다(오래 안 쓴 스킬 시뮬레이션)."""
    path = skills.skill_path(settings, slug)
    meta, body = skills.parse_skill_text(path.read_text(encoding="utf-8"))
    day = (datetime.now(repo.KST).date() - timedelta(days=days)).isoformat()
    meta["created"] = day
    meta["updated"] = day
    if meta.get("last_used"):
        meta["last_used"] = day
    full = {"slug": slug, "name": meta.get("name") or slug, "description": meta.get("description") or "",
            "triggers": meta.get("triggers") or [], "version": meta.get("version") or 1,
            "enabled": meta.get("enabled", True), "created": meta.get("created"), "updated": meta.get("updated"),
            "last_used": meta.get("last_used"), "use_count": meta.get("use_count") or 0,
            "source": meta.get("source") or "user"}
    path.write_text(skills.render_skill_text(full, body), encoding="utf-8")


def test_curator_marks_stale_archives_old_skills_and_skips_disabled(settings):
    conn = connect(settings.db_path)
    try:
        fresh = _make_skill(settings, conn, "신선한 스킬")
        stale_one = _make_skill(settings, conn, "조금 오래된 스킬")
        old_one = _make_skill(settings, conn, "아주 오래된 스킬")
        disabled_old = _make_skill(settings, conn, "꺼 둔 오래된 스킬")
        skills.set_enabled(settings, conn, disabled_old["slug"], False)
        _age_skill(settings, stale_one["slug"], 20)     # 14일↑ 30일 미만 → stale
        _age_skill(settings, old_one["slug"], 40)       # 30일↑ → archived
        _age_skill(settings, disabled_old["slug"], 60)  # 꺼 둔 스킬 → 건드리지 않음

        summary = curator.maybe_run(settings, conn, force=True)
        assert summary["ran"] is True
        assert summary["stale"] == [stale_one["slug"]]
        assert summary["archived"] == [old_one["slug"]]
        assert summary["backup"] and summary["backup"].endswith(".zip")

        # archived: 파일은 .trash 로, DB 행·목록에서는 사라짐 / stale·신선·꺼 둔 것은 남음
        assert not skills.skill_path(settings, old_one["slug"]).exists()
        trash_files = list(skills.trash_dir(settings).glob(f"*_{old_one['slug']}.md"))
        assert trash_files, "휴지통에 archived 스킬 파일이 있어야 한다"
        listed = {it["slug"]: it for it in skills.list_skills(settings, conn)}
        assert old_one["slug"] not in listed
        assert set(listed) == {fresh["slug"], stale_one["slug"], disabled_old["slug"]}
        state = curator.load_state(conn)
        assert state["stale"] == [stale_one["slug"]]
        assert [a["slug"] for a in state["archived"]] == [old_one["slug"]]
        assert state["archived"][0]["file"] == str(trash_files[0])
        assert state["last_run_at"] and state["last"]["archived"] == [old_one["slug"]]

        # 백업 zip 에는 정리 전 skills/*.md(archived 포함)가 들어 있다
        with zipfile.ZipFile(summary["backup"]) as zf:
            names = set(zf.namelist())
        assert f"skills/{old_one['slug']}.md" in names and f"skills/{stale_one['slug']}.md" in names

        # 다시 돌려도 이미 archived 된 것은 중복 기록되지 않는다
        again = curator.maybe_run(settings, conn, force=True)
        assert again["archived"] == [] and again["stale"] == [stale_one["slug"]]
        assert [a["slug"] for a in curator.load_state(conn)["archived"]] == [old_one["slug"]]
    finally:
        conn.close()


def test_curator_conditions_disabled_interval_and_idle(settings):
    conn = connect(settings.db_path)
    try:
        old = _make_skill(settings, conn, "오래된 스킬 하나")
        _age_skill(settings, old["slug"], 40)
        now = datetime.now(repo.KST)

        # 1) 끄면 아무것도 안 한다
        repo.set_setting(conn, "curator.enabled", False)
        assert curator.maybe_run(settings, conn, now=now) == {"ran": False, "reason": "disabled"}

        # 2) 방금 대화가 있었으면(유휴 2시간 미만) 건너뛴다
        repo.set_setting(conn, "curator.enabled", True)
        sid = repo.create_session(conn, "방금 한 대화")
        assert curator.maybe_run(settings, conn, now=now) == {"ran": False, "reason": "active"}

        # 3) 대화가 3시간 전이면 실행된다
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?",
                     ((now - timedelta(hours=3)).isoformat(timespec="seconds"), sid["id"]))
        conn.commit()
        ran = curator.maybe_run(settings, conn, now=now)
        assert ran["ran"] is True and ran["archived"] == [old["slug"]]

        # 4) 방금 정리했으면 간격(168시간)이 안 지나서 건너뛴다
        assert curator.maybe_run(settings, conn, now=now + timedelta(hours=1)) == {"ran": False, "reason": "interval"}

        # 5) 7일 뒤 & 대화가 오래됐으면 다시 실행(force 없이)
        later = now + timedelta(hours=169)
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?",
                     ((later - timedelta(hours=3)).isoformat(timespec="seconds"), sid["id"]))
        conn.commit()
        ran2 = curator.maybe_run(settings, conn, now=later)
        assert ran2["ran"] is True
    finally:
        conn.close()


def test_curator_archive_ttl_and_restore_safety(settings):
    conn = connect(settings.db_path)
    try:
        old = _make_skill(settings, conn, "보관 기간 확인용 스킬")
        _age_skill(settings, old["slug"], 45)
        now = datetime.now(repo.KST)
        first = curator.maybe_run(settings, conn, now=now, force=True)
        trash_file = settings.data_dir / "skills" / ".trash"
        files = list(trash_file.glob(f"*_{old['slug']}.md"))
        assert len(files) == 1 and first["archived"] == [old["slug"]]

        # archive_ttl_days=0(기본) 이면 40일이 지나도 휴지통 파일을 그대로 둔다
        kept = curator.maybe_run(settings, conn, now=now + timedelta(days=40), force=True)
        assert kept["ran"] is True and files[0].exists()
        assert [a["slug"] for a in curator.load_state(conn)["archived"]] == [old["slug"]]

        # archive_ttl_days=30 이면 30일 지난 archived 휴지통 파일을 지운다
        repo.set_setting(conn, "curator.archive_ttl_days", 30)
        cleaned = curator.maybe_run(settings, conn, now=now + timedelta(days=41), force=True)
        assert cleaned["ran"] is True
        assert not files[0].exists() and curator.load_state(conn)["archived"] == []
        assert any(p.name.startswith("skills-backup-") for p in (settings.data_dir / "backups").iterdir())
    finally:
        conn.close()


def test_curator_backup_keeps_only_recent_zip_files(settings):
    conn = connect(settings.db_path)
    try:
        _make_skill(settings, conn, "백업 테스트 스킬")
        paths = [curator.backup_skills(settings, keep=2) for _ in range(3)]
        backups = sorted(p.name for p in (settings.data_dir / "backups").glob("skills-backup-*.zip"))
        assert len(paths) == 3 and len(set(paths)) == 3      # 같은 초에 백업해도 파일명이 겹치지 않는다
        assert len(backups) == 2 and backups[-1] == sorted(p.split("\\")[-1].split("/")[-1] for p in paths)[-1]
        with zipfile.ZipFile(paths[-1]) as zf:
            assert any(n.startswith("skills/") and n.endswith(".md") for n in zf.namelist())
    finally:
        conn.close()


def test_curator_api_and_startup_hook(client, auth, settings):
    conn = connect(settings.db_path)
    try:
        stale_one = _make_skill(settings, conn, "오래 안 쓴 스킬")
        fresh = _make_skill(settings, conn, "최근 스킬")
        _age_skill(settings, stale_one["slug"], 20)
    finally:
        conn.close()
    listed = {it["slug"]: it for it in client.get("/api/skills", headers=auth).json()["skills"]}
    assert listed[stale_one["slug"]]["status"] == "active"      # 아직 큐레이터가 돌기 전
    assert "last_used" in listed[fresh["slug"]]                  # frontmatter 확장 키 노출
    assert client.get("/api/skills/curator", headers=auth).json()["state"]["stale"] == []

    # 지금 정리(force) — API 는 /api/skills/{slug} 보다 먼저 잡혀야 한다(슬러그로 오인 금지)
    r = client.post("/api/skills/curator/run", headers=auth)
    assert r.status_code == 200 and r.json()["ran"] is True and r.json()["stale"] == [stale_one["slug"]]
    after = {it["slug"]: it for it in client.get("/api/skills", headers=auth).json()["skills"]}
    assert after[stale_one["slug"]]["status"] == "stale" and after[fresh["slug"]]["status"] == "active"
    st = client.get("/api/skills/curator", headers=auth).json()
    assert st["state"]["stale"] == [stale_one["slug"]] and st["state"]["last_run_at"]

    # settings API 검증
    ok = client.put("/api/settings", headers=auth, json={"curator.stale_after_days": 10, "curator.enabled": True})
    assert ok.status_code == 200 and ok.json()["settings"]["curator.stale_after_days"] == 10
    assert client.put("/api/settings", headers=auth, json={"curator.interval_hours": -1}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"curator.backup.enabled": "yes"}).status_code == 422

    # 앱 시작 훅(maintenance.startup)이 큐레이터를 부른다(결과에 curator 키)
    conn = connect(settings.db_path)
    try:
        summary = maintenance.startup(settings, conn)
    finally:
        conn.close()
    assert "curator" in summary and summary["curator"]["ran"] is False and summary["curator"]["reason"] in ("interval", "active")


def test_mark_skill_used_records_last_used(settings):
    conn = connect(settings.db_path)
    try:
        made = _make_skill(settings, conn, "사용 기록 스킬")
        assert not skills.read_skill(settings, made["slug"], conn).get("last_used")
        assert skills.mark_skill_used(settings, conn, made["slug"]) == 1
        got = skills.read_skill(settings, made["slug"], conn)
        today = datetime.now(repo.KST).date().isoformat()
        assert got["last_used"] == today and got["use_count"] == 1
        raw = skills.skill_path(settings, made["slug"]).read_text(encoding="utf-8")
        assert re.search(r"^last_used: \d{4}-\d{2}-\d{2}$", raw, re.M)
        listed = {it["slug"]: it for it in skills.list_skills(settings, conn)}
        assert listed[made["slug"]]["last_used"] == today
        # 최근 사용한 스킬은 오래 안 쓴 것으로 판정되지 않는다(updated 가 옛날이어도 last_used 가 오늘)
        _age_skill(settings, made["slug"], 40)
        text = skills.skill_path(settings, made["slug"]).read_text(encoding="utf-8")
        line = re.search(r"^last_used: .*$", text, re.M).group(0)
        skills.skill_path(settings, made["slug"]).write_text(text.replace(line, f"last_used: {today}"), encoding="utf-8")
        summary = curator.maybe_run(settings, conn, force=True)
        assert summary["archived"] == [] and summary["stale"] == []
    finally:
        conn.close()
