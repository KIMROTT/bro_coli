"""v0.6.3 — 취소된 브라우저 작업 잔존 루프 · 민감 파일 즉시 거절 · 승인 배지 타이밍 · UI 정리 가드."""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

import pytest

from broccoli.core import browser as B, policy
from broccoli.db.connection import connect
from broccoli.usage import KST, usage_summary

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
WEB = ROOT / "src" / "broccoli" / "web"
TERMINAL = ("completed", "failed", "canceled")
EXAMPLE = "https://example.com/"


@pytest.fixture(autouse=True)
def _clean_browser(monkeypatch):
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    yield
    B.reset_registry_for_tests()
    policy.clear_session_allow(None)


@pytest.fixture
def fake_browser(monkeypatch):
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    return FAKE_BROWSER


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup_provider(client, auth, fake_llm, **extra):
    payload = {"llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
               "llm.primary_model": {"provider": "custom", "model": "fake/model-a"}}
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _new_session(client, auth) -> str:
    r = client.post("/api/sessions", headers=auth, json={})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _post(client, auth, sid: str, content: str):
    r = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": content})
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def _wait(client, auth, run_id: str, statuses=TERMINAL, timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    st = None
    while time.time() < deadline:
        st = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if st.get("status") in statuses:
            return st
        time.sleep(0.04)
    return st


def _write_fake_page(settings) -> None:
    path = Path(settings.data_dir) / "browser" / "fake_page.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "pages": {EXAMPLE: {"title": "Example Domain", "text": "Example Domain", "els": []}},
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 0, "y": 0, "w": 80, "h": 24, "hit": True},
    }, ensure_ascii=False), encoding="utf-8")


def _rows(settings, sql: str, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


# ── 1. 취소된 브라우저 작업 — 턴 종료 기록 + 브라우저 정리 + 새 질문 재개 가드 ─────────
def test_v063_takeover_cancel_closes_turn_and_guards_next_question(client, auth, fake_llm, settings, fake_browser):
    _write_fake_page(settings)
    _setup_provider(client, auth, fake_llm)
    fake_llm.script = [
        _plan("tool", tool="browser_open", args={"url": EXAMPLE}),
        _plan("tool", tool="browser_takeover",
              args={"reason": "위택스 로그인은 직접 해 주세요", "expect": "로그인 후 계속 진행"}),
        _plan("respond", text="env 파일은 설정 값을 모아 둔 파일이에요."),
    ]
    sid = _new_session(client, auth)
    run_id = _post(client, auth, sid, "위택스 들어가서 로그인해줘")
    st = _wait(client, auth, run_id, ("waiting_input",) + TERMINAL)
    assert st["status"] == "waiting_input"
    assert B.manager_for(settings).running and B.manager_for(settings).headless is False

    # 직접 조작 카드 [취소]
    r = client.post(f"/api/runs/{run_id}/cancel", headers=auth)
    assert r.status_code == 200 and r.json()["status"] == "canceled"
    st = _wait(client, auth, run_id)
    assert st["status"] == "canceled" and st["stop_reason"] == "user_cancel"
    assert st["pending_question"] is None and st["pending_input_event_id"] == 0
    # 대화 이력에 턴 종료가 남아 다음 턴에서 취소된 요청이 '미완료'로 보이지 않는다
    msgs = _rows(settings, "SELECT role, content FROM messages WHERE session_id = ? ORDER BY rowid", (sid,))
    assert msgs[-1]["role"] == "assistant" and "브라우저 작업을 취소했어요" in msgs[-1]["content"]
    # 대기 중이던 헤드풀 브라우저 창·스냅샷을 닫아 잔존 상태를 없앤다
    m = B.manager_for(settings)
    assert not m.running and m.headless is None
    assert (m.last_snapshot() if m else None) in (None, {})

    # 이전 작업과 무관한 새 질문 — 자동 재개 금지 안내가 프롬프트에 들어간다
    run2 = _post(client, auth, sid, "env 파일이 뭐야..?")
    done = _wait(client, auth, run2)
    assert done["status"] == "completed"
    calls = [b for (method, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    last = calls[-1]["messages"]
    system = last[0]["content"]
    assert "이전 작업 안내" in system
    assert "위택스 들어가서 로그인해줘" in system and "취소" in system
    assert "일반 질문에서 다시 읽거나 실행하지 않는다" in system
    assert any(m["role"] == "assistant" and "브라우저 작업을 취소했어요" in str(m["content"]) for m in last)
    assert any(m["role"] == "user" and "env 파일이 뭐야" in str(m["content"]) for m in last)
    # 새 실행은 브라우저 도구를 한 번도 부르지 않았다
    assert _rows(settings, "SELECT id FROM tool_calls WHERE run_id = ?", (run2,)) == []
    # 대화 이력도 남아 있다
    msgs2 = _rows(settings, "SELECT role, content FROM messages WHERE session_id = ? ORDER BY rowid", (sid,))
    assert msgs2[-1]["role"] == "assistant" and "env 파일은 설정 값" in msgs2[-1]["content"]


def test_v063_cancel_closing_rules_only_apply_to_waiting_input(client, auth, fake_llm, settings, fake_browser):
    """대기 입력 카드 취소가 아니면(실행 중 중지) 기존 _finish 문구를 그대로 쓴다."""
    _write_fake_page(settings)
    _setup_provider(client, auth, fake_llm)
    fake_llm.script = [_plan("tool", tool="browser_open", args={"url": EXAMPLE})]
    sid = _new_session(client, auth)
    run_id = _post(client, auth, sid, "예제 페이지 열어줘")
    _wait(client, auth, run_id)
    msgs = _rows(settings, "SELECT role, content FROM messages WHERE run_id = ?", (run_id,))
    assert all("브라우저 작업을 취소했어요" not in m["content"] for m in msgs)


# ── 2. 민감 파일 차단 — 우회 시도 없이 즉시 거절 응답 ──────────────────────────────
def test_v063_sensitive_file_denial_stops_immediately_without_bypass(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / ".env").write_text("API_KEY=not-a-real-key\n", encoding="utf-8")
    _setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_read", args={"path": str(work / ".env")}),
        _plan("tool", tool="shell_exec", args={"command": "dir /s .env*"}),
        _plan("respond", text="우회 결과를 정리했어요."),
    ]
    sid = _new_session(client, auth)
    run_id = _post(client, auth, sid, ".env 내용 읽어줘")
    st = _wait(client, auth, run_id)
    assert st["status"] == "completed"
    calls = [b for (method, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 1, "보안 거부 뒤 모델을 다시 불러 우회 시도하면 안 된다"
    msgs = _rows(settings, "SELECT role, content FROM messages WHERE run_id = ? ORDER BY rowid", (run_id,))
    answer = msgs[-1]["content"]
    assert "도와드릴 수 없어요" in answer and "민감한" in answer
    assert "vault.dat" not in answer and "금고" not in answer
    tool_names = [r["tool"] for r in _rows(settings, "SELECT tool FROM tool_calls WHERE run_id = ?", (run_id,))]
    assert tool_names == ["fs_read"], tool_names


def test_v063_vault_folder_search_denial_is_generic_and_final(client, auth, fake_llm, settings):
    _setup_provider(client, auth, fake_llm, approval_mode="autonomy")
    fake_llm.script = [
        _plan("tool", tool="fs_search", args={"pattern": ".env", "path": str(settings.data_dir)}),
        _plan("tool", tool="fs_search", args={"pattern": "API_KEY", "path": str(Path.home())}),
        _plan("tool", tool="shell_exec", args={"command": "dir /s .env*"}),
        _plan("respond", text="우회 시도 결과"),
    ]
    sid = _new_session(client, auth)
    run_id = _post(client, auth, sid, ".env 내용 읽어줘")
    st = _wait(client, auth, run_id)
    assert st["status"] == "completed", (st.get("error"), st.get("stop_reason"), st.get("step_no"))
    calls = [b for (method, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 1
    answer = _rows(settings, "SELECT content FROM messages WHERE run_id = ? ORDER BY rowid DESC LIMIT 1", (run_id,))[0]["content"]
    assert "도와드릴 수 없어요" in answer and "vault.dat" not in answer
    # 저장된 거부 사유에도 내부 파일 이름이 들어가지 않는다
    errs = [r["error"] for r in _rows(settings, "SELECT error FROM tool_calls WHERE run_id = ?", (run_id,))]
    assert errs and all(e and "vault.dat" not in e for e in errs)
    assert all("금고" in e for e in errs)


def test_v063_tool_batch_sensitive_denial_stops_immediately(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / ".env").write_text("API_KEY=not-a-real-key\n", encoding="utf-8")
    _setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool_batch", calls=[{"tool": "fs_read", "args": {"path": str(work / ".env")}},
                                   {"tool": "fs_list", "args": {"path": str(work)}}]),
        _plan("tool", tool="shell_exec", args={"command": "dir /s .env*"}),
        _plan("respond", text="우회 시도 결과"),
    ]
    sid = _new_session(client, auth)
    run_id = _post(client, auth, sid, ".env 내용 읽어줘")
    st = _wait(client, auth, run_id)
    assert st["status"] == "completed"
    calls = [b for (method, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 1
    answer = _rows(settings, "SELECT content FROM messages WHERE run_id = ? ORDER BY rowid DESC LIMIT 1", (run_id,))[0]["content"]
    assert "도와드릴 수 없어요" in answer
    names = [r["tool"] for r in _rows(settings, "SELECT tool FROM tool_calls WHERE run_id = ?", (run_id,))]
    assert "shell_exec" not in names and set(names) <= {"fs_read", "fs_list"}


def test_v063_security_refusal_messages_are_generic():
    sensitive = policy.security_refusal("비밀번호·인증서·키 같은 민감한 파일/폴더(.env)는 파일 도구로 읽거나 바꿀 수 없어요.")
    vault = policy.security_refusal("보안 금고가 들어 있는 폴더는 검색할 수 없어요.")
    assert sensitive and "민감한" in sensitive and "vault.dat" not in sensitive
    assert vault and "도와드릴 수 없어요" in vault and "vault.dat" not in vault
    assert policy.security_refusal("읽기 전용 모드에서는 도구를 쓸 수 없어요") is None
    # 정책 사유 문구 자체에도 내부 보안 파일 이름이 없다
    assert "vault.dat" not in policy.vault_access_reason("type vault.dat")
    assert "vault.dat" not in policy.check("shell_exec", {"command": "type C:/x/vault.dat"}, mode="yolo")[1]


# ── 3. 승인 완료 배지 — 직접 조작 카드가 대기 중이면 숨기고 [조작 완료] 때 보여 준다 ──
def test_v063_approval_notice_waits_for_takeover_done(client):
    chat = client.get("/chat.js").text
    assert "deferredApprovalNotices" in chat
    assert "function holdApprovalNotices(runId)" in chat
    assert "function releaseApprovalNotices(runId)" in chat
    assert 'data-approval-note' in chat
    # 카드가 뜰 때 승인 안내를 거둬 두고
    assert "showTakeoverCard(data, runId, eventId);\n      holdApprovalNotices(runId);" in chat
    assert "showLoginCard(data, runId);\n      holdApprovalNotices(runId);" in chat
    # [조작 완료 · 계속 진행] 성공 뒤에만 다시 보여 준다
    done_start = chat.index('var doneBtn = card.querySelector(\'[data-act="takeover-done"]\')')
    done_block = chat[done_start:chat.index('cancelBtn.addEventListener("click"', done_start)]
    assert "releaseApprovalNotices(runId);" in done_block
    cancel_start = chat.index('cancelBtn.addEventListener("click"', done_start)
    cancel_block = chat[cancel_start:chat.index("box.appendChild(card);", cancel_start)]
    assert "dropApprovalNotices(runId);" in cancel_block
    # 승인 배지가 엉뚱한 다음 단계 칩(직접 조작 칩)에 붙지 않게 매칭을 호출 ID 로만 좁힌다
    assert 'String(pend.tool || data.tool || "")' not in chat


# ── 6·7. 사용량 표기 · 앱 정보 카드 · 개발자 고급 값 정리 ────────────────────────────
def test_v063_settings_usage_app_info_and_dev_extra_cleanup(client):
    settings = client.get("/settings.js").text
    css = client.get("/style.css").text
    index = client.get("/").text

    # 사용량 — '요금 단위' 대신 '토큰'
    assert "요금 단위" not in settings
    assert "토큰 (입력 / 출력)" in settings
    assert "단가를 모르는 모델은 토큰 수만 셉니다" in settings
    assert 'id="usage-today-detail">호출 0회 · 토큰 0<' in settings
    # 모델명 models/ 접두사 정규화
    assert "stripModelsPrefix" in settings
    assert 'esc(label)' in settings and "esc(row.model)" not in settings

    # 앱 정보 카드 — 일반 모드에서 제목·버전·저장소 중복/개발 용어/긴 URL 제거
    assert "앱 정보 · 업데이트 확인" not in settings
    assert "GitHub Releases" not in settings
    assert "SHA-256 검증" not in settings
    assert "연결된 릴리즈 저장소" not in settings
    assert "upd-meta" not in settings and "upd-link" not in settings
    assert "relLink.textContent = relUrl" not in settings
    assert 'id="m37-upd-current">v' in settings and "최신 버전이에요" in settings
    assert 'id="m37-upd-releases"' in settings and "변경 내역 보기" in settings
    # 개발자 모드 — 저장소 입력/자동 확인/저장 2줄 레이아웃
    assert settings.count('class="upd-dev-row"') == 2
    assert 'class="upd-dev"' in settings and 'data-mode="dev"' in settings
    assert "white-space: nowrap" in css
    assert ".upd-dev-row" in css and ".upd-line" in css and ".upd-changelog" in css

    # 개발자 고급 값 — 모달 제목과 본문 제목 중복 제거, 안내 문구 1회만
    assert "<strong>개발자 고급 값</strong>" not in settings
    assert 'id="dev-extra-msg" role="status"></span>' in settings
    assert settings.count("바꾼 항목만 저장돼요") == 1

    # v0.8.2: 모델 선택·생각 깊이는 채팅 화면 우측 상단, 알아서 끝까지 모드는 설정 > 고급
    topbar = index[index.index('class="topbar"'):index.index("</header>")]
    dock = index[index.index('id="advanced-dock"'):]
    assert 'id="btn-goal"' not in topbar and 'id="btn-export-session"' in topbar
    assert 'id="btn-reasoning"' in topbar and 'id="reasoning-pop"' in topbar
    form = index[index.index('id="composer"'):index.index("</form>")]
    assert 'id="model-picker"' not in form and 'id="btn-reasoning"' not in form
    assert 'id="model-picker"' in topbar and 'id="btn-reasoning"' in topbar
    assert topbar.index('id="model-picker"') < topbar.index('id="btn-reasoning"')
    assert 'id="reasoning-pop"' in topbar and 'id="model-picker"' not in dock


# ── 6. usage 집계 — models/ 접두사 제거 + 같은 모델 두 표기 합산 ──────────────────────
def test_v063_usage_summary_normalizes_models_prefix(settings):
    now = datetime.now(KST)
    stamp = now.isoformat(timespec="seconds")
    conn = connect(settings.db_path)
    try:
        rows = [
            ("u1", "models/gemini-flash-lite-latest", 100, 20, 0.001),
            ("u2", "gemini-flash-lite-latest", 50, 10, 0.001),
            ("u3", "openai/gpt-5-mini", 10, 5, 0.002),
        ]
        for rid, model, pt, ct, cost in rows:
            conn.execute(
                "INSERT INTO llm_usage(id, run_id, purpose, provider, model, prompt_tokens, completion_tokens,"
                " cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (rid, None, "chat", "opengateway", model, pt, ct, cost, stamp),
            )
        conn.commit()
        out = usage_summary(conn, range="month", now=now)
    finally:
        conn.close()
    by_model = {r["model"]: r for r in out["by_model"]}
    assert set(by_model) == {"gemini-flash-lite-latest", "openai/gpt-5-mini"}
    gem = by_model["gemini-flash-lite-latest"]
    assert gem["calls"] == 2 and gem["prompt_tokens"] == 150 and gem["completion_tokens"] == 30
    # 회사/모델 접두사는 그대로 둔다
    assert by_model["openai/gpt-5-mini"]["calls"] == 1
