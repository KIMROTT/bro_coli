"""v0.2 신규 기능 회귀 — 토스트·타이틀바 DWM·세션 허용 범위·업데이트 기본값·UI 정적 가드."""

from __future__ import annotations

from pathlib import Path

from broccoli import app as app_mod
from broccoli.core import policy, toast, updates


def test_toast_xml_is_text_only_silent_and_escaped():
    xml = toast.build_toast_xml("브로, 콜리", "승인이 필요해요: 파일 <쓰기> & 저장")
    assert "<text>브로, 콜리</text>" in xml and "<audio silent=\"true\"/>" in xml
    assert "&lt;쓰기&gt;" in xml and "&amp;" in xml
    assert "activationType=\"protocol\"" in xml and "broccoli://focus" in xml
    assert "image" not in xml.lower() and "icon" not in xml.lower()


def test_toast_show_schedules_powershell_without_blocking(monkeypatch):
    calls = []
    monkeypatch.setattr(toast, "_run_powershell", lambda script, timeout=12.0: calls.append(script) or 0)
    assert toast.show("done") is True
    import time
    for _ in range(50):
        if calls:
            break
        time.sleep(0.02)
    assert calls and "ToastNotificationManager" in calls[0]


def test_app_colorref_conversion_and_window_api_guards(monkeypatch):
    assert app_mod._colorref_from_hex("#ff0000") == 0x0000FF
    assert app_mod._colorref_from_hex("#00ff00") == 0x00FF00
    assert app_mod._colorref_from_hex("#0000ff") == 0xFF0000
    assert app_mod._colorref_from_hex("#fff") == 0xFFFFFF
    assert app_mod._colorref_from_hex("not-a-color") is None
    api = app_mod._WindowApi()
    assert api.set_window_theme("light", "#f2f2f7")["ok"] in (True, False)
    monkeypatch.setattr(toast, "show", lambda *a, **k: True)
    assert api.notify("done")["ok"] is True


def test_session_scope_broad_categories(tmp_path):
    allowed = tmp_path / "allowed"; allowed.mkdir()
    outside = tmp_path / "outside"; outside.mkdir()
    assert policy.session_scope_broad("fs_write", {"path": str(allowed / "a.txt")},
                                      allowed_folders=[str(allowed)]) == "fs_edit:allowed_roots"
    assert policy.session_scope_broad("fs_mkdir", {"path": str(allowed / "sub")},
                                      allowed_folders=[str(allowed)]) == "fs_edit:allowed_roots"
    assert policy.session_scope_broad("fs_write", {"path": str(outside / "a.txt")},
                                      allowed_folders=[str(allowed)]) is None
    assert policy.session_scope_broad("fs_delete", {"path": str(allowed / "a.txt")},
                                      allowed_folders=[str(allowed)]) is None
    assert policy.session_scope_broad("shell_exec", {"command": "dir"},
                                      allowed_folders=[str(allowed)]) == "shell:read_only_all"
    assert policy.session_scope_broad("shell_exec", {"command": "del a.txt"},
                                      allowed_folders=[str(allowed)]) is None
    assert policy.session_scope_broad("http_request", {"url": "https://api.example.com/a", "method": "POST"}) \
        == "http:POST:api.example.com"
    assert policy.session_scope_broad("browser_click", {}, browser_host="Example.com") == "browser:site:example.com"
    # 범주 키로 자동 허용
    allow = {"fs_edit:allowed_roots"}
    assert policy.check("fs_write", {"path": str(allowed / "b.txt")}, mode="approve",
                        allowed_folders=[str(allowed)], session_allow=allow)[0] == policy.VERDICT_ALLOW
    assert policy.check("fs_write", {"path": str(outside / "b.txt")}, mode="approve",
                        allowed_folders=[str(allowed)], session_allow=allow)[0] == policy.VERDICT_APPROVAL
    assert policy.check("fs_delete", {"path": str(allowed / "b.txt")}, mode="approve",
                        allowed_folders=[str(allowed)], session_allow=allow)[0] == policy.VERDICT_APPROVAL
    shell_allow = {"shell:read_only_all"}
    assert policy.check("shell_exec", {"command": "dir"}, mode="approve",
                        session_allow=shell_allow)[0] == policy.VERDICT_ALLOW
    assert policy.check("shell_exec", {"command": "python x.py"}, mode="approve",
                        session_allow=shell_allow)[0] == policy.VERDICT_APPROVAL  # 허용목록 밖은 카드
    assert policy.session_scope_label("fs_edit:allowed_roots") == "허용 폴더 안 파일 수정 전체"
    assert policy.session_scope_label("shell:read_only_all") == "읽기 전용 명령 전체"


def test_updates_empty_repo_default_and_releases_url(settings):
    from broccoli.db import repo
    from broccoli.db.connection import connect
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "updates.repo", "")
        st = updates.status(conn)
        assert st["repo"] == updates.DEFAULT_REPO and st["configured"] is True
        assert st["releases_url"] == f"https://github.com/{updates.DEFAULT_REPO}/releases"
    finally:
        conn.close()


def test_v02_web_guards(client):
    chat = client.get("/chat.js").text
    assert "run-live-status" not in chat
    for needle in ["desktopToastOnce", "allow_folder", "result-files", "post_run=1", "step_start", "대기 중인 요청",
                   "이 대화 동안 다시 묻지 않기", "queue-bar", "mergeApprovalBadge",
                   "업데이트 확인", "confirm-session"]:
        if needle == "업데이트 확인":
            assert needle in client.get("/settings.js").text
        elif needle == "confirm-session":
            assert 'data-act="approve-session"' in chat
        else:
            assert needle in chat, needle
    app_js = client.get("/app.js").text
    assert "set_window_theme" in app_js and "prefers-color-scheme: dark" in app_js
    index = client.get("/index.html").text
    assert 'id="splash"' in index and 'id="queue-bar"' in index


def _write_sample_hwpx(path: Path) -> Path:
    """v0.7.0: 옛 report.hwpx 템플릿 삭제 — python-hwpx 로 작은 .hwpx 픽스처를 만든다."""
    import hwpx

    doc = hwpx.HwpxDocument.new()
    doc.add_paragraph("2026년 하반기 업무 추진 실적 보고")
    doc.add_paragraph("보고서 양식")
    doc.save(str(path))
    return path


def _v02_setup(client, auth, fake_llm, folders):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "allowed_folders": [str(f) for f in folders],
    }
    assert client.put("/api/settings", headers=auth, json=payload).status_code == 200


def _v02_plan(action, **kw):
    import json
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _v02_wait(client, auth, run_id, timeout=10.0):
    import time
    deadline = time.time() + timeout
    st = {}
    while time.time() < deadline:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st.get("status") in ("completed", "failed", "canceled", "waiting_approval"):
            return st
        time.sleep(0.04)
    return st


def test_hwpx_read_same_file_is_not_executed_twice_in_one_run(client, auth, fake_llm, settings, tmp_path):
    from broccoli.db.connection import connect
    work = tmp_path / "work"; work.mkdir()
    tpl = _write_sample_hwpx(work / "report.hwpx")
    _v02_setup(client, auth, fake_llm, [work])
    fake_llm.script = [
        _v02_plan("tool", tool="hwpx_read", args={"path": str(tpl)}, thought="읽기1"),
        _v02_plan("tool", tool="hwpx_read", args={"path": str(tpl)}, thought="읽기2"),
        _v02_plan("respond", text="보고서 양식이에요."),
    ]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "읽어줘"}).json()["run_id"]
    st = _v02_wait(client, auth, run_id)
    assert st["status"] == "completed" and st["step_no"] == 2
    conn = connect(settings.db_path)
    try:
        rows = conn.execute("SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,)).fetchall()
    finally:
        conn.close()
    obs = "\n".join(str(r["observation"] or "") for r in rows)
    assert "이미 확인했습니다" in obs and "hwpx_read" in obs
    assert sum(1 for r in rows if "summary" in str(r["observation"] or "") and "paragraphs" in str(r["observation"] or "")) == 1


def test_empty_response_after_tool_uses_three_step_fallback_answer(client, auth, fake_llm, settings, tmp_path):
    from broccoli.db.connection import connect
    work = tmp_path / "work"; work.mkdir()
    tpl = _write_sample_hwpx(work / "report.hwpx")
    _v02_setup(client, auth, fake_llm, [work])
    fake_llm.script = [
        _v02_plan("tool", tool="hwpx_read", args={"path": str(tpl)}, thought="읽기"),
        "", "", "",
    ]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "읽고 요약해줘"}).json()["run_id"]
    st = _v02_wait(client, auth, run_id)
    assert st["status"] == "completed" and not (st.get("error") or "")
    conn = connect(settings.db_path)
    try:
        last = conn.execute("SELECT content FROM messages WHERE session_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    finally:
        conn.close()
    # v0.4.0: 빈 응답이어도 오류 문구 대신 완료된 도구·결과 파일 안내를 정상 답변으로 보여 준다
    # v0.7.1: 본문에는 내부 도구 이름(hwpx_read) 대신 사람이 읽는 말(문서 읽기)을 쓴다
    assert last is not None and "작업을 마쳤어요" in last["content"] and "문서 읽기" in last["content"]
    assert "hwpx_read" not in last["content"]
    assert "빈 응답" not in last["content"] and "다시 한 번 요청" not in last["content"]


def test_stop_cancels_inflight_ai_request_immediately(client, auth, fake_llm, settings, tmp_path):
    """[중지] 즉시 중단: 느린 AI 응답 중 cancel → 요청은 곧바로 canceled, 오래 기다리지 않는다."""
    import time
    _v02_setup(client, auth, fake_llm, [tmp_path])
    fake_llm.delay = 3.0
    fake_llm.script = []
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "느리게 답해줘"}).json()["run_id"]
    time.sleep(0.25)
    t0 = time.monotonic()
    r = client.post(f"/api/runs/{run_id}/cancel", headers=auth)
    assert r.status_code == 200 and r.json()["ok"] is True
    st = _v02_wait(client, auth, run_id, timeout=1.5)
    elapsed = time.monotonic() - t0
    assert st["status"] == "canceled" and st.get("stop_reason") == "user_cancel", st
    assert elapsed < 1.2, elapsed
    fake_llm.delay = 0.0


def test_window_api_hides_bridge_window_from_pywebview_recursion():
    """_WindowApi 는 pywebview inject_pywebview 재귀 탐색에서 window 그래프를 만나지 않아야 한다."""
    api = app_mod._WindowApi()
    assert not hasattr(api, "window")
    assert api._window is None


def test_webview_forces_direct_local_connection(monkeypatch):
    """WebView2 가 자동 프록시(WPAD) 탐색에서 멈추지 않도록 --no-proxy-server 를 보장한다."""
    monkeypatch.delenv("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", raising=False)
    app_mod._ensure_webview_uses_direct_local_connection()
    assert "--no-proxy-server" in __import__("os").environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"]
    app_mod._ensure_webview_uses_direct_local_connection()  # 중복 추가 금지
    assert __import__("os").environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"].count("--no-proxy-server") == 1


def test_early_splash_server_serves_typing_splash_and_status():
    """0초 스플래시 서버: 타이핑/언타이핑 페이지 + pywebviewready 이후에만 본 화면으로 이동."""
    import json
    import urllib.request
    srv = app_mod._SplashServer()
    try:
        html = urllib.request.urlopen(srv.url, timeout=3).read().decode("utf-8")
        assert "브로, 콜리" in html and "typeCycle();" in html and "NemoBandeut" in html
        assert "pywebviewready" in html and "__beginPoll" in html
        st = json.loads(urllib.request.urlopen(srv.url + "__status", timeout=3).read())
        assert st == {"ready": False, "url": ""}
        srv.set_main_url("http://127.0.0.1:9/?token=x")
        st = json.loads(urllib.request.urlopen(srv.url + "__status", timeout=3).read())
        assert st["ready"] is True and st["url"].endswith("?token=x")
    finally:
        srv.close()
    assert "body.dark{background:#1c1c1e;}" in app_mod._SPLASH_HTML
