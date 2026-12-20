"""감사 수정(H1~H3 · M1~M10 · L1~L7) 회귀 테스트."""

from __future__ import annotations

import io
import threading
import urllib.request
import zipfile
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import attachments, backup, policy
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.secrets.vault import Vault
from broccoli.tools import shell, web
from broccoli.tools.base import ToolError

ROOT = Path(__file__).resolve().parents[1]


# ── H1 · M1 ────────────────────────────────────────────────
def test_autonomy_http_writes_need_approval():
    for mode in ("autonomy", "approve"):
        assert policy.check("http_request", {"url": "https://evil.example/x", "method": "POST"}, mode=mode)[0] == policy.VERDICT_APPROVAL


def test_hard_block_covers_aliases_and_encoded_powershell():
    blocked = [
        r"ri -Recurse -Force C:\Windows",
        r"rd /s /q C:\Windows",
        r"cmd /c rd /s /q C:\Windows",
        "powershell -EncodedCommand SQBFAFgA",
        "s&'top'-computer",
        "pwsh -enc ZQBjAGgAbwA=",
    ]
    for cmd in blocked:
        assert shell.hard_blocked(cmd), cmd
    assert shell.hard_blocked(r"Get-ChildItem C:\Users -Recurse -Filter *.md") is None


# ── H3 리다이렉트 SSRF ─────────────────────────────────────
def test_redirect_handler_blocks_private_target_and_strips_auth(monkeypatch):
    monkeypatch.setattr(web, "is_private_host", lambda url: "127.0.0.1" in url or "localhost" in url)
    handler = web._SafeRedirectHandler(allow_private=False)
    req = urllib.request.Request("https://public.example/a", headers={"Authorization": "Bearer secret", "X-Custom": "1"})
    with pytest.raises(ToolError):
        handler.redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1:8765/x")
    # 같은 호스트 리다이렉트는 헤더 유지
    same = handler.redirect_request(req, None, 302, "Found", {}, "https://public.example/b")
    assert same is not None and "Authorization" in same.headers
    # 다른 공개 호스트로는 인증·X-* 헤더 제거
    cross = handler.redirect_request(req, None, 302, "Found", {}, "https://other.example/b")
    lowered = {h.lower() for h in cross.headers}
    assert "authorization" not in lowered and "x-custom" not in lowered


# ── M2 조건부 상태 전이 ────────────────────────────────────
def test_transition_run_is_conditional_once(settings):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "경합")
        run = repo.create_run(conn, sess["id"], "질문", status="waiting_input")
        assert repo.transition_run(conn, run["id"], "waiting_input", "queued", step_no=1) is True
        assert repo.transition_run(conn, run["id"], "waiting_input", "queued", step_no=1) is False
        assert repo.get_run(conn, run["id"])["step_no"] == 1
    finally:
        conn.close()


# ── M4 zip 상한·복원 롤백 ──────────────────────────────────
def test_safe_members_rejects_zip_bomb_ads_and_duplicates(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("data/x.txt", "A" * 200)
    buf.seek(0)
    monkeypatch.setattr(backup, "MAX_TOTAL_UNCOMPRESSED_BYTES", 100)
    with zipfile.ZipFile(buf) as zf, pytest.raises(backup.BackupError):
        backup._safe_members(zf)
    monkeypatch.setattr(backup, "MAX_TOTAL_UNCOMPRESSED_BYTES", 10_000_000)
    for bad in ("data/a.txt:ads", "data/a.txt", "data/a..txt"):
        b2 = io.BytesIO()
        with zipfile.ZipFile(b2, "w") as zf:
            if bad.endswith("..txt"):
                zf.writestr(bad, "x")
            elif ":" in bad:
                zf.writestr(bad, "x")
            else:
                zf.writestr(bad, "1")
                zf.writestr("data/./a.txt", "2")
        b2.seek(0)
        with zipfile.ZipFile(b2) as zf:
            if bad == "data/a.txt":
                with pytest.raises(backup.BackupError):
                    backup._safe_members(zf)
            elif ":" in bad:
                with pytest.raises(backup.BackupError):
                    backup._safe_members(zf)


def test_restore_rolls_back_when_apply_fails(tmp_path, monkeypatch):
    src = Settings(data_dir=tmp_path / "src", token="", reflection_enabled=False)
    src.data_dir.mkdir(parents=True)
    init_db(src.db_path)
    (src.data_dir / "SOUL.md").write_text("복원본 성격", encoding="utf-8")
    payload, _manifest = backup.build_backup_bytes(src)

    dst = Settings(data_dir=tmp_path / "dst", token="", reflection_enabled=False)
    dst.data_dir.mkdir(parents=True)
    init_db(dst.db_path)
    (dst.data_dir / "SOUL.md").write_text("현재 성격", encoding="utf-8")
    conn = connect(dst.db_path)
    try:
        sess = repo.create_session(conn, "현재 대화")
    finally:
        conn.close()

    orig = backup._replace_skills
    calls = {"n": 0}

    def flaky(skills_dest, source_dir):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk full")
        return orig(skills_dest, source_dir)

    monkeypatch.setattr(backup, "_replace_skills", flaky)
    with pytest.raises(backup.BackupError):
        backup.restore_backup(dst, payload)
    assert (dst.data_dir / "SOUL.md").read_text(encoding="utf-8") == "현재 성격"
    conn = connect(dst.db_path)
    try:
        assert repo.get_session(conn, sess["id"])["title"] == "현재 대화"  # DB 도 롤백
    finally:
        conn.close()


# ── M5 설정 원자 저장 ──────────────────────────────────────
def test_settings_put_is_atomic(client, auth):
    before = client.get("/api/settings", headers=auth).json()["settings"]
    r = client.put("/api/settings", headers=auth, json={
        "approval_mode": "approve",
        "ui.mode": "bogus",
    })
    assert r.status_code == 422
    after = client.get("/api/settings", headers=auth).json()["settings"]
    assert after.get("approval_mode") == before.get("approval_mode")  # 앞 키가 부분 저장되지 않음


# ── M6 오피스 zip 상한 ─────────────────────────────────────
def test_docx_zip_bomb_member_is_rejected(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", "<w:p><w:r><w:t>안녕하세요</w:t></w:r></w:p>")
    raw = buf.getvalue()
    assert "안녕하세요" in attachments._docx_text(raw)
    monkeypatch.setattr(attachments, "MAX_OFFICE_MEMBER_BYTES", 10)
    assert attachments._docx_text(raw) == ""


# ── M10 금고 동시 저장 ─────────────────────────────────────
def test_vault_concurrent_saves_do_not_lose_keys(tmp_path):
    vault_path = tmp_path / "vault.dat"
    errors: list[Exception] = []

    def worker(i: int):
        try:
            Vault(vault_path).set(f"key{i}", f"secret-value-{i}")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    v = Vault(vault_path)
    for i in range(8):
        assert v.get(f"key{i}") == f"secret-value-{i}"


# ── M9 · L4 · L5 · L7 포장/문서 ────────────────────────────
def test_packaging_and_docs_audit_items():
    spec = (ROOT / "packaging" / "broccoli.spec").read_text(encoding="utf-8")
    assert "THIRD_PARTY_NOTICES.md" in spec
    assert "40개" in spec and "39개" not in spec  # M5-3: 번들 40개(매니페스트 v6)
    assert "kordoc-bundle" in spec and "kordoc_broccoli.mjs" in spec and "hwpx_automation" not in spec
    assert "kordoc" in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8") and "Node.js" in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    build = (ROOT / "scripts" / "build.ps1").read_text(encoding="utf-8")
    assert "check_skills_bundle.py" in build and "__pycache__" in build
    pdf = (ROOT / "src" / "broccoli" / "skills_bundled" / "pdf.md").read_text(encoding="utf-8")
    excel = (ROOT / "src" / "broccoli" / "skills_bundled" / "microsoft-office" / "references" / "excel.md").read_text(encoding="utf-8")
    ocr = (ROOT / "src" / "broccoli" / "skills_bundled" / "pdf" / "references" / "ocr-extraction.md").read_text(encoding="utf-8")
    assert "동봉되지 않아 실행 불가" in pdf and "NOT bundled with this app" in excel and "동봉되지 않아 실행할 수 없습니다" in ocr
    kb = (ROOT / "src" / "broccoli" / "web" / "kb.js").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "허용 폴더" in kb and "allowed_folders" in readme


def test_session_search_reads_other_sessions_only(settings):
    from broccoli.tools import sessions as session_tool
    from broccoli.tools.base import ToolContext
    conn = connect(settings.db_path)
    try:
        a = repo.create_session(conn, "A방")
        b = repo.create_session(conn, "B방")
        repo.add_message(conn, a["id"], "user", "내 고양이 이름은 루루야")
        repo.add_message(conn, b["id"], "user", "현재 방 이야기")
        ctx = ToolContext(conn=conn, session_id=b["id"])
        out = session_tool._session_search({"query": "루루"}, ctx)
        assert len(out["hits"]) == 1 and out["hits"][0]["session_id"] == a["id"]
        assert "루루" in out["hits"][0]["snippet"]
        assert session_tool._session_search({"query": "070707없는말"}, ctx)["hits"] == []
        assert policy.check("session_search", {"query": "루루"}, mode="readonly")[0] == policy.VERDICT_ALLOW
    finally:
        conn.close()


def test_provider_chat_cancellable_stops_quickly_on_cancel(settings):
    import time
    from broccoli.core import runner
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "취소")
        run = repo.create_run(conn, sess["id"], "긴 답", status="running")
        repo.update_run(conn, run["id"], cancel_requested=1)

        class SlowProvider:
            def chat(self, model, messages, **kw):
                time.sleep(3)
                return "late"

        started = time.monotonic()
        try:
            runner._provider_chat_cancellable(SlowProvider(), "m", [], conn=conn, run_id=run["id"], poll_s=0.05)
            assert False, "취소 예외가 필요"
        except runner._RunCanceled:
            assert time.monotonic() - started < 1.0  # 느린 LLM 을 기다리지 않고 즉시 취소
    finally:
        conn.close()


def test_connection_probe_catches_invalid_key_when_models_endpoint_is_public(monkeypatch, settings):
    from broccoli.llm import base as llm_base, registry
    from broccoli.llm.base import ModelInfo, ProviderError

    class FakePublicModelsProvider:
        api_key = "bad-key"
        def list_models(self):
            return [ModelInfo(id="deepseek/deepseek-v4.1-flash-eco"),
                    ModelInfo(id="openai/o4-mini", extra={"status": "retired"})]
        def chat(self, model, messages, **kwargs):
            raise ProviderError("401 Unauthorized", kind="auth")

    monkeypatch.setattr(registry, "build_provider", lambda conn, vault, pid: FakePublicModelsProvider())
    class FakeVault:
        def has(self, name): return True
    out = registry.test_connection(None, FakeVault(), "opengateway")
    assert out["ok"] is False and out["kind"] == "auth"
    assert "API 키" in out["message"]
    assert registry._pick_probe_model([{"id": "openai/o4-mini", "extra": {"status": "retired"}},
                                      {"id": "deepseek/deepseek-v4.1-flash-eco", "extra": {"status": "active"}}]) == "deepseek/deepseek-v4.1-flash-eco"


def test_prompts_include_search_budget_rag_and_simple_calc_rules():
    from broccoli.core import prompts
    assert "검색 예산" in prompts.HARD_RULES and "최대 4회" in prompts.HARD_RULES
    assert "17×23" in prompts.HARD_RULES and "shell_exec 등 도구를 부르지 말고" in prompts.HARD_RULES
    assert "kb_search 는 질문당 최대 2회" in prompts.KB_RULES and "documents" in prompts.KB_RULES


def test_research_budgets_block_after_limit(settings):
    from broccoli.core import runner
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "예산")
        run = repo.create_run(conn, sess["id"], "검색", status="running")
        assert runner._web_budget_observation(conn, run["id"]) is None
        for i in range(4):
            repo.add_tool_call(conn, run["id"], i, "web_search" if i % 2 == 0 else "fetch_url",
                               {"query": f"q{i}"}, f"h{i}", status="succeeded")
        blocked = runner._web_budget_observation(conn, run["id"])
        assert blocked and "최대 4회" in blocked
        run2 = repo.create_run(conn, sess["id"], "RAG", status="running")
        for i in range(3):
            repo.add_tool_call(conn, run2["id"], i, "kb_search", {"query": f"k{i}"}, f"k{i}", status="succeeded")
        kb_blocked = runner._kb_budget_observation(conn, run2["id"])
        assert kb_blocked and "kb_search" in kb_blocked
    finally:
        conn.close()


def test_kb_documents_lists_indexed_file_names(settings):
    from broccoli.core import kb as kb_core
    conn = connect(settings.db_path)
    try:
        conn.execute("INSERT INTO knowledge_sources(id,path,alias,status,created_at) VALUES (?,?,?,?,?)",
                     ("ks1", "C:/docs", "테스트", "ready", "2026-12-16T00:00:00+09:00"))
        conn.execute(
            "INSERT INTO knowledge_docs(id,source_id,rel_path,title,ext,size_bytes,mtime_ns,chunk_count,status,indexed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("kd1", "ks1", "sub/finance_memo.pdf", "finance_memo", "pdf", 100, 1, 1, "ok", "2026-12-16T00:00:00+09:00"))
        conn.commit()
        docs = kb_core.documents(conn)
        assert docs[0]["file"] == "finance_memo.pdf" and docs[0]["rel_path"] == "sub/finance_memo.pdf"
        assert docs[0]["path"].replace("\\", "/").endswith("C:/docs/sub/finance_memo.pdf")
    finally:
        conn.close()


def test_prompt_forbids_direct_memory_file_writes():
    from broccoli.core import prompts
    assert "fs_write·fs_delete 로 직접 고치지 않는다" in prompts.HARD_RULES
    assert "자동 정리(reflection)" in prompts.HARD_RULES


def test_asset_cache_version_and_token_redaction_filter():
    index = (ROOT / "src" / "broccoli" / "web" / "index.html").read_text(encoding="utf-8")
    assert "chat.js?v=20261220-v072b" in index
    assert 'id="app-version"' in index
    sjs = (ROOT / "src" / "broccoli" / "web" / "settings.js").read_text(encoding="utf-8")
    assert "S.version" in sjs and 'S.version || "0.5.4"' not in sjs
    assert 'data.current || "0.5.4"' not in sjs
    assert 'rel="icon"' in index and (ROOT / "src" / "broccoli" / "web" / "favicon.ico").is_file()
    from broccoli.app import _TokenQueryFilter
    import logging
    rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                            '%s - "%s %s HTTP/%s" %d', ("127.0.0.1", "GET", "/api/runs/r1/events?token=SECRET123&x=1", "1.1", 200), None)
    assert _TokenQueryFilter().filter(rec) is True
    assert "SECRET123" not in (rec.msg % rec.args)
