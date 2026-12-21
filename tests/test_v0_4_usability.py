"""v0.4.0 사용성 개선 5종 + max_steps 60/개발자 100 + 이어서 계속 진행 테스트."""

from __future__ import annotations

import json
import os
import time

from broccoli.core import toast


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


def _wait(client, auth, run_id, statuses=("completed", "failed", "canceled", "waiting_input", "waiting_approval"), timeout=10.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.04)
    return status


def test_agent_max_steps_default_60_and_developer_range(client, auth, fake_llm):
    # 기본 60 — 새 run 은 설정값(기본 60)을 쓴다
    _setup(client, auth, fake_llm)
    fake_llm.script = [_plan("respond", text="안녕")]
    _sid, run_id = _start(client, auth, "인사")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["max_steps"] == 60

    # 개발자 모드 조절 범위: 1~100 정수
    assert client.put("/api/settings", headers=auth, json={"agent.max_steps": 101}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"agent.max_steps": 0}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"agent.max_steps": 60.5}).status_code == 422
    r = client.put("/api/settings", headers=auth, json={"agent.max_steps": 100})
    assert r.status_code == 200 and r.json()["settings"]["agent.max_steps"] == 100
    fake_llm.script = [_plan("respond", text="또 안녕")]
    _sid2, run_id2 = _start(client, auth, "인사2")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed" and status2["max_steps"] == 100


def test_max_steps_exceeded_continue_button_resumes_same_run(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("hello", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    # PUT 의 점 표기 키는 지원되지 않으므로 직접 설정 키로 저장
    from broccoli.db import repo
    from broccoli.db.connection import connect
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "agent.max_steps", 1)
    finally:
        conn.close()
    fake_llm.script = [
        _plan("tool", tool="fs_list", args={"path": str(work)}),
        _plan("respond", text="이어서 마무리했어요."),
    ]
    sid, run_id = _start(client, auth, "파일 확인해줘")
    status = _wait(client, auth, run_id, statuses=("completed", "failed"))
    assert status["status"] == "failed" and status["stop_reason"] == "max_steps_exceeded"
    assert status["step_no"] == 1 and "이어서 계속 진행" in (status.get("error") or "")

    r = client.post(f"/api/runs/{run_id}/continue", headers=auth)
    assert r.status_code == 200 and r.json()["max_steps"] == 61
    status2 = _wait(client, auth, run_id, statuses=("completed", "failed"), timeout=15.0)
    assert status2["status"] == "completed", status2
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msgs[-1]["role"] == "assistant" and "이어서 마무리했어요" in msgs[-1]["content"]
    assert any("계속 진행해 주세요" in (m.get("content") or "") for m in msgs if m["role"] == "user")
    # 이미 완료된 실행은 다시 이어갈 수 없다
    assert client.post(f"/api/runs/{run_id}/continue", headers=auth).status_code == 409


def test_result_file_open_endpoint_guards_and_success(client, auth, settings, tmp_path, monkeypatch):
    from broccoli.db import repo
    from broccoli.db.connection import connect
    work = tmp_path / "work"
    work.mkdir()
    f = work / "결과.txt"
    f.write_text("결과", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("밖", encoding="utf-8")
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "allowed_folders", [str(work)])
    finally:
        conn.close()
    opened = []
    monkeypatch.setattr(os, "startfile", lambda p: opened.append(p), raising=False)
    r = client.post("/api/system/open", headers=auth, json={"path": str(f), "reveal": False})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert opened and opened[-1].endswith("결과.txt")
    r2 = client.post("/api/system/open", headers=auth, json={"path": str(f), "reveal": True})
    assert r2.status_code == 200 and opened[-1].endswith("work")
    assert client.post("/api/system/open", headers=auth, json={"path": str(outside)}).status_code == 403
    assert client.post("/api/system/open", headers=auth, json={"path": str(work / "없음.txt")}).status_code == 404


def test_allow_folder_card_pauses_and_resumes_after_one_click(client, auth, fake_llm, tmp_path, settings):
    work = tmp_path / "work"
    work.mkdir()
    target_dir = tmp_path / "새폴더"
    target_dir.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="smart")
    target = target_dir / "메모.txt"
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "허용 뒤 저장"}),
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "허용 뒤 저장"}),
        _plan("respond", text="새 폴더에 저장했어요."),
    ]
    sid, run_id = _start(client, auth, "새폴더에 메모 저장해줘")
    st = _wait(client, auth, run_id, statuses=("waiting_input", "completed", "failed"))
    assert st["status"] == "waiting_input", st
    pending = json.loads(st["pending_question"])
    assert pending["kind"] == "allow_folder" and pending["path"] == str(target_dir.resolve())
    events = client.get(f"/api/runs/{run_id}/events", headers=auth).text
    assert "allow_folder" in events and "새폴더" in events
    assert not target.exists()
    r = client.post(f"/api/runs/{run_id}/allow-folder", headers=auth, json={"path": pending["path"]})
    assert r.status_code == 200 and r.json()["ok"] is True
    # v0.5.5: 스마트 모드에서도 새로 쓰기는 승인 카드 1장을 거친다
    st_appr = _wait(client, auth, run_id, statuses=("waiting_approval", "completed", "failed"), timeout=15.0)
    assert st_appr["status"] == "waiting_approval", st_appr
    events_text = client.get(f"/api/runs/{run_id}/events", headers=auth).text
    assert '"type": "approval"' in events_text or "event: approval" in events_text
    approval_id = None
    for line in events_text.splitlines():
        if line.startswith("data:") and '"approval_id"' in line:
            approval_id = json.loads(line[5:].strip())["approval_id"]
    assert approval_id
    r_appr = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                         json={"approval_id": approval_id, "decision": "approved"})
    assert r_appr.status_code == 200 and r_appr.json().get("ok") is True
    st2 = _wait(client, auth, run_id, statuses=("completed", "failed"), timeout=15.0)
    assert st2["status"] == "completed", st2
    assert target.exists() and target.read_text(encoding="utf-8") == "허용 뒤 저장"
    conn = __import__("broccoli.db.connection", fromlist=["connect"]).connect(settings.db_path)
    try:
        from broccoli.db import repo
        folders = repo.get_setting(conn, "allowed_folders", [])
    finally:
        conn.close()
    assert str(target_dir.resolve()) in folders


def test_toast_deep_link_and_pending_nav(client, auth, settings, tmp_path):
    url = toast.build_launch_url({"view": "chat", "session_id": "s1", "run_id": "r1", "kind": "approval"})
    assert url.startswith("broccoli://focus?") and "session=s1" in url and "run=r1" in url
    parsed = toast.parse_focus_uri(url)
    assert parsed["view"] == "chat" and parsed["session_id"] == "s1" and parsed["run_id"] == "r1"
    cron_url = toast.build_launch_url({"view": "cron", "job_id": "j1", "run_id": "r2", "kind": "cron"})
    assert "view=cron" in cron_url and "job=j1" in cron_url
    assert toast.parse_focus_uri("broccoli://focus") == {}
    assert toast.parse_focus_uri(None) == {}
    assert toast.write_pending_nav({"view": "chat", "session_id": "s1", "run_id": "r1"}, settings.data_dir) is True
    r = client.get("/api/system/pending-nav", headers=auth)
    assert r.status_code == 200 and r.json()["nav"]["session_id"] == "s1"
    assert client.get("/api/system/pending-nav", headers=auth).json()["nav"] is None
    # 오래된 요청은 무시
    (settings.data_dir / "pending_nav.json").write_text(json.dumps({"view": "cron", "ts": time.time() - 9999}), encoding="utf-8")
    assert client.get("/api/system/pending-nav", headers=auth).json()["nav"] is None
    xml = toast.build_toast_xml("브로, 콜리", "작업이 끝났어요.", launch=url)
    assert "launch=\"broccoli://focus?view=chat" in xml


def test_ui_v0_4_static_guards(client):
    import re
    index = client.get("/").text
    assert "/modal.js" in index and '<div class="topbar-blur"' in index
    js_all = ""
    for name in ("app.js", "chat.js", "cron.js", "memory.js", "settings.js", "skills.js", "modal.js"):
        js_all += client.get("/" + name).text
    assert not re.search(r"window\.(confirm|prompt|alert)\s*\(", js_all)
    chat = client.get("/chat.js").text
    for needle in ["result-files", "파일 열기", "폴더 열기", "/api/system/open",
                   "auto-save-line", "noteAutoSave", "자동 저장",
                   "addPathRefs", "broccoliOnNativeDrop", "첨부한 로컬 경로",
                   "showAllowFolderCard", "allow_folder", "이 폴더 맡기고 계속", "/allow-folder",
                   "showContinueNote", "이어서 계속 진행", "/continue", "continue-card",
                   "session_id", "approval_id"]:
        assert needle in chat, needle
    assert "run-live-status" not in chat and "run-live-status" not in index
    app = client.get("/app.js").text
    for needle in ["applyPendingNav", "handlePendingNav", "/api/system/pending-nav", "__broccoliFocusJob"]:
        assert needle in app, needle
    settings_js = client.get("/settings.js").text
    for needle in ["알아서 하되 되돌리기 어려운 것만 확인(추천)", "agent.max_steps", "턴당 최대 단계 수", "auxiliary.approval_judge"]:
        assert needle in settings_js, needle
    style = client.get("/style.css").text
    for sel in [".result-files", ".auto-save-line", ".allow-folder-card", ".continue-card", ".bc-modal-overlay", ".attach-chip.path"]:
        assert sel in style, sel
    modal = client.get("/modal.js").text
    assert "BroccoliModal" in modal and "confirm:" in modal and "prompt:" in modal

def test_result_files_attached_to_run_after_fs_write(client, auth, fake_llm, tmp_path, settings, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="autonomy")
    target = work / "보고서.txt"
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "보고서 본문"}),
        _plan("respond", text="보고서를 만들었어요."),
    ]
    sid, run_id = _start(client, auth, "보고서 만들어줘")
    st = _wait(client, auth, run_id, statuses=("completed", "failed"))
    assert st["status"] == "completed", st
    info = client.get(f"/api/runs/{run_id}", headers=auth).json()
    files = info["result_files"]
    assert len(files) == 1 and files[0]["name"] == "보고서.txt" and files[0]["path"] == str(target.resolve())
    events = client.get(f"/api/runs/{run_id}/events", headers=auth).text
    assert '"files"' in events and "보고서.txt" in events
    opened = []
    monkeypatch.setattr(os, "startfile", lambda p: opened.append(p), raising=False)
    r = client.post("/api/system/open", headers=auth, json={"path": files[0]["path"], "reveal": False})
    assert r.status_code == 200 and opened and opened[-1].endswith("보고서.txt")

def test_tool_done_empty_summary_retries_without_tools_then_succeeds(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    src = work / "자료.txt"; src.write_text("내용", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="smart")
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(src)}),
        "",  # 도구 완료 뒤 최종 정리 턴에서 모델이 content 없이 빈 응답
        _plan("respond", text="자료를 확인했어요. 추가 도구 호출 없이 정리한 최종 보고예요."),
    ]
    sid, run_id = _start(client, auth, "자료 확인해줘")
    st = _wait(client, auth, run_id, statuses=("completed", "failed"), timeout=12.0)
    assert st["status"] == "completed", st
    info = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert info["stop_reason"] is None and info.get("error") is None
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msgs[-1]["role"] == "assistant"
    assert "최종 보고" in msgs[-1]["content"]
    assert "빈 응답이 이어졌어요" not in msgs[-1]["content"]
    calls = [b for (m, p, b) in fake_llm.requests if p == "/v1/chat/completions"]
    # 1차 도구 계획 → 2차 빈 응답 → 3차 요약 재요청(도구 정의 비움: tools 파라미터 없음/비어 있음)
    assert len(calls) == 3
    retry = calls[2]
    assert not retry.get("tools")
    all_text = "\n".join(str(m.get("content") or "") for m in retry.get("messages") or [])
    assert "추가 도구 호출 없이" in all_text and "완료된 결과와 생성 파일" in all_text


def test_tool_done_empty_summary_uses_aux_model(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    src = work / "자료.txt"; src.write_text("내용", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="smart",
           **{"llm.aux_model": {"provider": "custom", "model": "fake/model-b"}})
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(src)}),
        "",  # 기본 모델 빈 응답
        "",  # tools 비운 1차 재요청도 빈 응답
        _plan("respond", text="보조 모델이 정리한 최종 요약이에요."),
    ]
    sid, run_id = _start(client, auth, "자료 요약해줘")
    st = _wait(client, auth, run_id, statuses=("completed", "failed"), timeout=12.0)
    assert st["status"] == "completed", st
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    assert msgs[-1]["content"] == "보조 모델이 정리한 최종 요약이에요."
    calls = [b for (m, p, b) in fake_llm.requests if p == "/v1/chat/completions"]
    assert len(calls) == 4
    assert calls[2].get("model") == "fake/model-a" and not calls[2].get("tools")
    assert calls[3].get("model") == "fake/model-b" and not calls[3].get("tools")


def test_tool_done_empty_summary_final_fallback_lists_files_as_normal_answer(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    target = work / "완성본.txt"
    _setup(client, auth, fake_llm, allowed_folders=[str(work)], approval_mode="autonomy")
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "완성"}),
        "",  # 기본 모델 빈 응답
        "",  # aux_model 없음 → 3차 결정적 안내 답변
    ]
    sid, run_id = _start(client, auth, "완성본 만들어줘")
    st = _wait(client, auth, run_id, statuses=("completed", "failed"), timeout=12.0)
    assert st["status"] == "completed", st
    info = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert info["stop_reason"] is None
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    ans = msgs[-1]["content"]
    assert msgs[-1]["role"] == "assistant" and "작업을 마쳤어요" in ans
    assert "완성본.txt" in ans and str(target.resolve()) in ans
    assert "빈 응답" not in ans and "다시 한 번 요청" not in ans
