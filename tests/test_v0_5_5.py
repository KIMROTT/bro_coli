"""v0.5.5 — 온보딩·승인 카드 UX 개편 + 성능·토큰 효율 개선(Step 1~3)."""
from __future__ import annotations

from fakes.fake_llm import VALID_KEY


# ── Step 1. 프롬프트 캐시 구조 + Anthropic cache_control / max_tokens ────────
def test_prompt_static_prefix_invariant_and_dynamic_moved_last():
    from broccoli.core import prompts

    # v0.6.2 T5: 변이 블록(대화 요약·확인 경로·폴더 규칙)이 턴마다 달라도 정적 prefix 는 그대로이고 동적 구역에 들어간다
    a = prompts.build_system_prompt(
        now="2026-12-18 01:00", hostname="PC-A", model="p/m", allowed_roots="C:/work",
        approval_mode="smart", goal="첫 번째 요청", steps_summary="1단계: fs_list", remaining_steps=9,
        tool_schemas="fs_list: 목록", skills_index="- s1 — 스킬1",
        conversation_summary="요약 A", known_paths="C:/work/a.txt", folder_rules="## 이 폴더 규칙\n- 규칙 A")
    b = prompts.build_system_prompt(
        now="2026-12-18 01:07", hostname="PC-A", model="p/m", allowed_roots="C:/work",
        approval_mode="smart", goal="첫 번째 요청", steps_summary="2단계: fs_read", remaining_steps=8,
        tool_schemas="fs_list: 목록", skills_index="- s1 — 스킬1",
        conversation_summary="요약 B", known_paths="C:/work/b.txt", folder_rules="## 이 폴더 규칙\n- 규칙 B")
    marker = prompts.SYSTEM_DYNAMIC_MARKER
    assert marker in a and marker in b
    static_a, dyn_a = a.split(marker, 1)
    static_b, dyn_b = b.split(marker, 1)
    assert static_a == static_b, "정적 prefix 가 매 스텝 동일해야 자동 prefix 캐시가 산다"
    assert "## 도구 목록" in static_a and "## 지켜야 할 규칙 (변경 불가)" in static_a
    assert "## 이번 작업" not in static_a and "## 지금 상황" not in static_a
    # 변이 블록은 정적 prefix(도구·스킬 카탈로그) 뒤 동적 구역에 있다
    for needle in ("## 이전 대화 요약", "C:/work/a.txt", "## 이 폴더 규칙"):
        assert needle not in static_a, needle
        assert needle in dyn_a, needle
    assert "## 지금 상황" in dyn_a and "날짜/시간: 2026-12-18 01:00" in dyn_a
    assert "목표: 첫 번째 요청" in dyn_a and "남은 스텝: 9" in dyn_a
    assert "남은 스텝: 8" in dyn_b
    # 동적 영역은 정적 영역(도구 카탈로그 포함) 뒤, 맨 끝에 온다
    assert a.rstrip().endswith("남은 스텝: 9")


def test_system_blocks_split_static_with_cache_control_and_dynamic_without():
    from broccoli.core import prompts
    from broccoli.llm.base import split_system_blocks

    system = prompts.build_system_prompt(now="2026-12-18 01:00", goal="테스트 목표", tool_schemas="x")
    blocks = split_system_blocks(system)
    assert len(blocks) == 2
    assert blocks[0]["cache_control"] == {"type": "ephemeral"}
    assert "## 도구 목록" in blocks[0]["text"] and "## 이번 작업" not in blocks[0]["text"]
    assert "cache_control" not in blocks[1] and "목표: 테스트 목표" in blocks[1]["text"]
    # 표식이 없는 짧은 시스템 문자열은 단일 캐시 블록
    only = split_system_blocks("시스템 지시")
    assert only == [{"type": "text", "text": "시스템 지시", "cache_control": {"type": "ephemeral"}}]
    assert split_system_blocks("") == []


def test_anthropic_sends_cache_control_blocks_and_high_max_tokens(fake_llm):
    from broccoli.core import prompts
    from broccoli.llm.anthropic import AnthropicProvider, DEFAULT_MAX_TOKENS

    assert DEFAULT_MAX_TOKENS >= 4096
    p = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    system = prompts.build_system_prompt(now="2026-12-18 01:00", goal="캐시 테스트", tool_schemas="fs_list: 목록")
    p.chat("claude-fake", [{"role": "system", "content": system}, {"role": "user", "content": "안녕"}])
    body = [b for (m, path, b) in fake_llm.requests if path == "/v1/messages"][0]
    assert body["max_tokens"] == DEFAULT_MAX_TOKENS == 8192
    blocks = body["system"]
    assert isinstance(blocks, list) and len(blocks) == 2
    assert blocks[0]["cache_control"] == {"type": "ephemeral"}
    assert "fs_list: 목록" in blocks[0]["text"]
    assert "cache_control" not in blocks[1] and "목표: 캐시 테스트" in blocks[1]["text"]


def test_anthropic_counts_cache_read_and_write_tokens(fake_llm):
    from broccoli.llm.anthropic import AnthropicProvider

    fake_llm.cache_read_tokens = 120
    fake_llm.cache_write_tokens = 30
    p = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    msgs = [{"role": "system", "content": "시스템"}, {"role": "user", "content": "안녕"}]
    res = p.chat("claude-fake", msgs)
    assert (res.cache_read_tokens, res.cache_write_tokens) == (120, 30)
    parts: list[str] = []
    res2 = p.chat("claude-fake", msgs, stream=True, on_token=parts.append)
    assert (res2.cache_read_tokens, res2.cache_write_tokens) == (120, 30)


# ── Step 2. httpx keep-alive · 스트리밍 지연 단축 · 증분 파서 ────────────────
def test_shared_httpx_client_reuses_connection_and_enables_h2(fake_llm):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from broccoli.llm.http import shared_client, _http2_available
    from broccoli.llm.openai_compat import OpenAICompatProvider

    assert shared_client() is shared_client()
    assert _http2_available() is True  # h2 의존성이 있으면 HTTP/2 협상 가능

    class CountingServer(ThreadingHTTPServer):
        connections = 0

        def get_request(self):
            type(self).connections += 1
            return super().get_request()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            data = b'{"data":[{"id":"m1"}]}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = CountingServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}/v1"
        p = OpenAICompatProvider("fake", "Fake", base, VALID_KEY)
        for _ in range(3):
            assert [m.id for m in p.list_models()] == ["m1"]
        # 매 호출 새 TCP 연결을 열던 urllib 시절에는 3이었다 → keep-alive 로 1개 연결 재사용
        assert CountingServer.connections == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_partial_respond_parser_incremental_matches_full_parse():
    import json
    from broccoli.core import planner

    text = '줄1\n"따옴표" \\ 역슬래시 😀 끝'
    raw = json.dumps({"action": "respond", "text": text}, ensure_ascii=False)
    # 기존 API(전체 버퍼) 결과와 동일
    assert planner.partial_respond_text(raw) == text
    # 토큰 조각을 흘려 넣는 증분 파서 — 새로 나온 조각(delta)만 돌려준다
    state: dict = {}
    pieces: list[str] = []
    started = False
    for i in range(1, len(raw) + 1):
        started, delta = planner.partial_respond_delta(raw[:i], state)
        if delta:
            pieces.append(delta)
    assert started is True
    assert "".join(pieces) == text
    # state 를 넘긴 partial_respond_text 도 같은 결과를 이어서 만든다
    state2: dict = {}
    for i in range(0, len(raw) + 1, 3):
        chunk = raw[:i]
        if not chunk:
            continue
        result = planner.partial_respond_text(chunk, state2)
        if result is not None:
            assert raw[:i].startswith('{"action": "respond"')
    assert planner.partial_respond_text(raw, state2) == text


def test_streaming_edit_interval_default_shortened(settings):
    from broccoli.core import runner
    from broccoli.db.connection import connect

    conn = connect(settings.db_path)
    try:
        cfg = runner._config(conn, settings)
    finally:
        conn.close()
    assert cfg["streaming"]["edit_interval"] == 0.12
    assert cfg["streaming"]["edit_interval"] < 0.15


# ── v0.5.5 추가: 채팅 첨부 .hwpx(kordoc 추출) · 구형 .hwp 변환 안내 ───────────
def _hwpx_bytes(tmp_path, paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    import hwpx

    doc = hwpx.HwpxDocument.new()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table:
        t = doc.add_table(len(table), len(table[0]))
        for r, row in enumerate(table):
            for c, val in enumerate(row):
                t.rows[r].cells[c].set_text(val)
    path = tmp_path / "fixture.hwpx"
    doc.save(str(path))
    return path.read_bytes()


def test_attachment_hwpx_extracts_body_and_tables(client, auth, settings, tmp_path):
    from m37_helpers import upload

    from broccoli.core import attachments
    from broccoli.db.connection import connect

    raw = _hwpx_bytes(tmp_path, ["2026년 사업 계획서", "담당자: 홍길동"],
                      [["항목", "금액"], ["여비", "120,000원"]])
    res = upload(client, auth, raw, "사업계획.hwpx")
    assert res.status_code == 201, res.text
    meta = res.json()
    assert meta["kind"] == "file" and meta["mime"] == attachments.HWPX_MIME
    assert meta["chars"] > 0 and "notice" not in meta
    row = connect(settings.db_path).execute(
        "SELECT text_content, chars FROM attachments WHERE id = ?", (meta["id"],)).fetchone()
    text = row["text_content"]
    assert "2026년 사업 계획서" in text and "담당자: 홍길동" in text
    assert "[표 1]" in text and "항목 | 금액" in text and "여비 | 120,000원" in text
    # 저장 파일 확장자는 .hwpx 이고, LLM 메시지에는 본문 + 원본 경로(도구용)가 들어간다
    stored = attachments.file_path(settings, {"id": meta["id"]})
    assert stored is not None and stored.suffix == ".hwpx"
    msg = attachments.build_content(settings, {"content": "이 양식 채워 줘"},
                                    [{"id": meta["id"], "kind": "file", "filename": "사업계획.hwpx",
                                      "mime": attachments.HWPX_MIME, "bytes": len(raw), "chars": meta["chars"],
                                      "text_content": text}], include_images=False)
    assert "이 양식 채워 줘" in msg and "[첨부 파일 1: 사업계획.hwpx" in msg
    assert "첨부 원본 파일 경로:" in msg and str(stored) in msg and "hwpx_fill" in msg


def test_attachment_hwpx_rejects_fake_content_and_supports_ui_picker(client, auth):
    from m37_helpers import upload

    bad = upload(client, auth, b"not a real hwpx", "가짜.hwpx")
    assert bad.status_code == 422 and "형식과 맞지 않아요" in bad.json()["error"]["message"]
    generic = upload(client, auth, b"MZ\x90\x00" + b"\x00" * 50, "tool.exe")
    assert generic.status_code == 422 and "HWPX" in generic.json()["error"]["message"]
    index = client.get("/").text
    assert ".hwpx,.hwp" in index and "accept=" in index


def test_attachment_old_hwp_gives_conversion_guidance(client, auth, tmp_path):
    from m37_helpers import upload

    # 구형 .hwp 매직(D0CF11E0) — 변환 실패해도 업로드는 되고 안내 문구가 붙는다
    raw = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
    res = upload(client, auth, raw, "구형문서.hwp")
    assert res.status_code == 201, res.text
    meta = res.json()
    assert meta["kind"] == "file" and meta["mime"] == "application/x-hwp"
    assert "다른 이름으로 저장" in meta.get("notice", "") and "한글 문서(*.hwpx)" in meta.get("notice", "")
    # .hwp 확장자인데 한글 문서 매직이 아니면 변환 안내와 함께 거부
    fake = upload(client, auth, b"plain text", "가짜.hwp")
    assert fake.status_code == 422 and "한글 문서(*.hwpx)" in fake.json()["error"]["message"]


# ── Step 3. 긴 도구 인자 요약 · 기억/스킬 추출 게이트 · 압축/KB 게이트 ────────
def test_summarize_plan_for_context_shrinks_only_long_args():
    from broccoli.core import runner

    long_text = "가나다라마바사 " * 100
    n_chars = len(long_text)
    plan = '{"action":"tool","tool":"fs_write","args":{"path":"C:/work/a.txt","content":"' + long_text + '"}}'
    out = runner._summarize_plan_for_context(plan)
    assert "fs_write" in out and "C:/work/a.txt" in out
    assert "자 생략 · sha1:" in out and long_text not in out
    import json
    obj = json.loads(out)
    assert obj["args"]["content"].startswith(f"<{n_chars}자 생략 · sha1:")
    assert obj["args"]["path"] == "C:/work/a.txt"
    # 짧은 인자는 그대로 둔다
    short = '{"action":"tool","tool":"fs_read","args":{"path":"C:/work/a.txt"}}'
    assert runner._summarize_plan_for_context(short) == short
    # tool_batch 안의 긴 인자도 요약
    batch = json.dumps({"action": "tool_batch", "calls": [
        {"tool": "fs_read", "args": {"path": "a.txt"}},
        {"tool": "fs_write", "args": {"path": "b.txt", "content": long_text}}]}, ensure_ascii=False)
    out_batch = runner._summarize_plan_for_context(batch)
    assert long_text not in out_batch and f"{n_chars}자 생략" in out_batch


def test_long_fs_write_arg_kept_in_db_but_summarized_in_next_prompt(client, auth, fake_llm, settings, tmp_path):
    import json

    from m37_helpers import new_session, plan, post_message, setup_provider, wait_run

    from broccoli.db.connection import connect

    work = tmp_path / "work"; work.mkdir()
    setup_provider(client, auth, fake_llm, approval_mode="autonomy", allowed_folders=[str(work)])
    content = "아주 긴 문서 내용입니다. " * 80   # 1000자 이상
    target = work / "long.txt"
    fake_llm.script = [
        plan("tool", tool="fs_write", args={"path": str(target), "content": content}, thought="저장"),
        plan("respond", text="저장했어요."),
    ]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="긴 문서를 파일로 저장해 줘")
    assert r.status_code == 200, r.text
    st = wait_run(client, auth, r.json()["run_id"])
    assert st["status"] == "completed", st
    assert target.read_text(encoding="utf-8") == content
    # 두 번째(최종 답) 요청의 대화 컨텍스트에는 긴 본문이 요약 치환돼 있어야 한다
    calls = [b for (m, path, b) in fake_llm.requests if path == "/v1/chat/completions"]
    assert len(calls) == 2
    sent_assistant = [m["content"] for m in calls[1]["messages"] if m.get("role") == "assistant"]
    assert sent_assistant and "자 생략 · sha1:" in sent_assistant[-1] and content not in sent_assistant[-1]
    # DB 원본(run_steps.plan_json)에는 전체 본문이 그대로 남는다
    conn = connect(settings.db_path)
    try:
        row = conn.execute("SELECT plan_json FROM run_steps WHERE run_id = ? AND step_no = 0",
                           (r.json()["run_id"],)).fetchone()
    finally:
        conn.close()
    assert row is not None and content in row["plan_json"]


def test_reflection_memory_skill_gates_skip_low_value_runs(reflect_client, auth, fake_llm, tmp_path):
    import time

    from m37_helpers import plan, setup_provider

    from broccoli.core import compression
    from broccoli.db.connection import connect

    client, settings = reflect_client
    setup_provider(client, auth, fake_llm)

    def _usage(purpose: str) -> int:
        conn = connect(settings.db_path)
        try:
            return conn.execute("SELECT COUNT(*) AS n FROM llm_usage WHERE purpose = ?", (purpose,)).fetchone()["n"]
        finally:
            conn.close()

    # ① 짧은 인사("안녕") → 기억 추출 LLM 을 부르지 않는다
    fake_llm.script = [plan("respond", text="안녕하세요!")]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth,
                         json={"content": "안녕"}).json()["run_id"]
    deadline = time.time() + 8
    while time.time() < deadline:
        if client.get(f"/api/runs/{run_id}", headers=auth).json()["status"] == "completed":
            break
        time.sleep(0.05)
    time.sleep(0.5)
    assert _usage("memory") == 0 and _usage("skill") == 0

    # ② 도구 2회만 쓴 실행 → 스킬 추출 LLM 을 부르지 않는다(3회 이상 게이트)
    work = tmp_path / "work"; work.mkdir()
    memo = work / "a.txt"; memo.write_text("내용", encoding="utf-8")
    setup_provider(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        plan("tool", tool="fs_list", args={"path": str(work)}, thought="목록"),
        plan("tool", tool="fs_read", args={"path": str(memo)}, thought="읽기"),
        plan("respond", text="확인했어요."),
        '{"items": [], "memory_md_patch": ""}',
    ]
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth,
                         json={"content": "폴더에 어떤 파일이 있는지 확인해 줘"}).json()["run_id"]
    deadline = time.time() + 8
    while time.time() < deadline:
        if client.get(f"/api/runs/{run_id}", headers=auth).json()["status"] == "completed":
            break
        time.sleep(0.05)
    deadline = time.time() + 4
    while time.time() < deadline and _usage("memory") == 0:
        time.sleep(0.05)
    time.sleep(0.5)
    assert _usage("memory") == 1 and _usage("skill") == 0
    assert compression.MAX_ATTEMPTS == 2


def test_kb_embedding_gate_skips_when_fts_hits_are_enough(settings, tmp_path):
    from broccoli.core import kb
    from broccoli.db.connection import connect

    folder = tmp_path / "kb_gate"; folder.mkdir()
    for i in range(4):
        (folder / f"예산{i}.md").write_text(
            f"예산 편성 지침 문서 {i}번입니다. 예산 항목과 예산 집행 절차를 자세히 설명합니다. " * 3, encoding="utf-8")

    class CountingEmbedder:
        model = "fixed-embed"

        def __init__(self):
            self.calls = 0

        def __call__(self, texts):
            self.calls += 1
            return [[1.0, 0.0] for _ in texts]

    embedder = CountingEmbedder()
    conn = connect(settings.db_path)
    try:
        source = kb.add_source(settings, conn, str(folder))
        kb.index_source(settings, source["id"], embedder=embedder)
        embedder.calls = 0
        # 키워드(FTS) 히트가 충분한 질문 → 임베딩 호출을 건너뛴다
        res = kb.search(conn, "예산", top_k=3, embedder=embedder)
        assert res["hits"] and embedder.calls == 0 and res["mode"] == "fts"
        # 키워드 히트가 없는 질문 → 의미 검색 보강을 위해 임베딩을 1회 호출
        res2 = kb.search(conn, "우주선", top_k=3, embedder=embedder)
        assert embedder.calls == 1 and res2["mode"] == "hybrid"
    finally:
        conn.close()


# ── UX 1~5위: 온보딩 다이어트 · 연결 마법사 자동전송 · sticky 푸터 · 승인 카드 · 문구 ──
def test_no_model_error_event_carries_code_and_connect_hint(client, auth):
    import time

    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": "안녕"}).json()["run_id"]
    deadline = time.time() + 8
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in ("completed", "failed", "canceled"):
            break
        time.sleep(0.03)
    assert status["status"] == "failed"
    assert "모델이 아직 정해지지 않았어요" in status["error"] and "AI 연결을 먼저" in status["error"]
    events_text = client.get(f"/api/runs/{run_id}/events", headers=auth).text
    assert '"code": "no_model"' in events_text


def test_ux_1_to_5_guards_web(client):
    index = client.get("/").text
    onb = client.get("/onboarding.js").text
    wiz = client.get("/gemini_wizard.js").text
    chat = client.get("/chat.js").text
    app = client.get("/app.js").text
    style = client.get("/style.css").text

    # 1위 온보딩 다이어트 — Google 무료 시작 중심 + 기본값 자동 세팅 + 모달 위 모달 제거
    assert "Google 계정으로 무료 시작" in onb and 'id="onb-google-start"' in onb
    assert "이미 다른 AI 열쇠가 있어요" in onb and "나중에 할게요" in onb
    assert "step-dot" not in onb and "i <= 6" not in onb and "1단계 ·" not in onb
    assert 'onboarding_done: true, "ui.mode": "simple", theme: "system"' in onb
    assert 'skill_save_mode: "auto", memory_save_mode: "auto"' in onb
    assert "/api/onboarding/data-dir" not in onb  # 데이터 폴더는 설정에 위임
    for gone in ("stepMode", "stepAI", "stepModel", "stepSoul", "stepLang", "stepSave"):
        assert gone not in onb, gone
    # 온보딩을 닫은 뒤 연결 마법사를 연다(두 모달이 겹치지 않음)
    google_block = onb[onb.index("function startGoogle()"):onb.index("function canProceedManual()")]
    assert google_block.index("close();") < google_block.index("BroccoliGeminiWizard.open")
    assert "onCancel: function () { open(); }" in google_block
    # 2위 '나중에' 막다른 길 제거 — 미연결 전송 시 마법사 + 연결 완료 후 자동 전송
    assert "function hasModel()" in chat
    assert "if (!hasModel()) {" in chat and "openConnectWizardForPending()" in chat
    assert "pendingConnectSend = true" in chat and "setTimeout(function () { onSubmit(); }, 0)" in chat
    assert "AppendConnectNote" not in chat and "function appendConnectNote()" in chat
    assert 'data.code === "no_model"' in chat and "무료로 AI 연결하기" in chat
    assert "btn.disabled = ob.busy || !canProceedManual()" in onb  # 키 미입력 시 [다음] 비활성
    assert 'id="onb-next"' in onb and 'id="onb-back"' in onb
    # 3위 sticky 푸터 + loadSettings 완료 후 화면 전환·배너 동기화
    foot = style[style.index(".modal-foot { position: sticky"):]
    foot = foot[:foot.index("}")]
    assert "position: sticky" in foot and "bottom:" in foot and "background: var(--bg-cell)" in foot
    assert "onboardingFinished" in app
    fn = app[app.index("function onboardingFinished(skip)"):app.index("function openOnboarding()")]
    assert fn.index("return loadSettings().then") < fn.index("showView(parsed.view")
    assert "BroccoliChat.updateSetupNote()" in app
    assert "updateSetupNote: updateSetupNote" in chat
    # 4위 승인 카드 — 자연어 질문 + 파일명/경로, JSON·해시·도구명은 고급 안으로, 빈 고급 옵션은 숨김
    for phrase in ("이 파일을 휴지통으로 보낼까요?", "이 파일에 내용을 저장할까요?", "이 명령을 실행할까요?",
                   "이 내용을 외부로 보낼까요?", "분 안에 누르지 않으면 이 작업은 취소돼요",
                   "다음에도 묻지 않기(고급)", "card-target", "card-file", "card-dir"):
        assert phrase in chat, phrase
    chat_n = chat.replace("\r\n", "\n")
    assert "shield-check\") + '실행할까요?</div>" not in chat_n  # 옛 일반 문구 제거
    assert "var hasAdvanced = !!(data.allow_for_always || data.allow_for_prefix);" in chat_n
    assert "(hasAdvanced\n        ? '<details class=\"card-advanced\">" in chat_n
    assert chat_n.index("var hasAdvanced") < chat_n.index("<details class=\"card-advanced\"")
    # 원시 JSON·요청 해시는 고급 옵션 안에서만 렌더된다(카드 상단에 바로 노출하지 않음)
    assert "'<pre class=\"card-args\"></pre>'" not in chat_n.split("var hasAdvanced")[0]
    assert "card-tool-meta" in chat_n and "if (metaEl) metaEl.textContent = meta;" in chat_n
    assert "도구: " in chat_n and "data.args_hash" in chat_n
    # 5위 문구 일치 — 온보딩·빈 화면·설정 안내가 스마트 모드 실제 동작과 같다
    assert "읽기·정리는 바로" in onb and "새로 쓰거나 삭제·외부 전송은 먼저 확인해요" in onb
    assert "읽기·정리는 바로 하고, 삭제·발송은 한 번만 확인받아요" in chat
    assert "읽기·정리는 바로 하고, 새로 쓰거나 삭제·외부 전송처럼 되돌리기 어려운 일만 먼저 확인해요" in client.get("/settings.js").text
    assert "파일을 쓰거나 명령을 돌리기 전에는 먼저 여쭤봐요" not in chat
    # 마법사 단일 번호 체계 + onDone 전에 loadSettings 완료
    for title in ("1/3 연결", "2/3 키 확인", "3/3 연결하고 시작하기"):
        assert title in wiz
    assert "wiz.finished = true" in wiz and "onCancel" in wiz
    assert "Promise.resolve(H().loadSettings()).then(after, after)" in wiz
    assert "H().newSession" not in wiz
