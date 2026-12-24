"""v0.6.4 — 캐시 적중 계측·비용 할인 · 정적 프롬프트 프리픽스 고정 · env 검색 상한 ·
입력창 순서/모델명 표기 · 저장된 로그인 1회 묶음 승인 & 로그인 버튼 클릭 가드."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from broccoli.config import SCHEMA_VERSION, Settings
from broccoli.core import browser as B
from broccoli.core import browser_login, policy, prompts, skills
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.llm import registry
from broccoli.llm.openai_compat import OpenAICompatProvider
from broccoli.usage import usage_summary

from fakes.fake_llm import VALID_KEY
from m37_helpers import new_session, plan, post_message, setup_provider, wait_run

ROOT = Path(__file__).resolve().parents[1]
FAKE_BROWSER = ROOT / "tests" / "fakes" / "fake_browser.py"
TERMINAL = ("completed", "failed", "canceled")
NAVER_LOGIN = "https://nid.naver.com/login"
SECRET_ID = "user0640@naver.example"
SECRET_PW = "S3cr3t-Pass-0640!"


# ── 1. 캐시 적중 계측 + 비용 할인 ────────────────────────────────────
def test_v064_cache_tokens_parse_openai_deepseek_gemini_variants():
    parse = OpenAICompatProvider._cache_tokens
    assert parse({"prompt_tokens_details": {"cached_tokens": 128}}) == (128, 0)   # OpenGateway/OpenAI
    assert parse({"prompt_cache_hit_tokens": 64}) == (64, 0)                     # DeepSeek
    assert parse({"cachedContentTokenCount": 33}) == (33, 0)                     # Gemini 네이티브 usage
    assert parse({"usageMetadata": {"cachedContentTokenCount": 21}}) == (21, 0)  # Gemini usageMetadata
    assert parse({"cache_read_input_tokens": 10, "cache_creation_input_tokens": 5}) == (10, 5)
    assert parse({"prompt_tokens_details": {"cached_tokens": 7}, "prompt_cache_hit_tokens": 99}) == (7, 0)
    assert parse({}) == (0, 0) and parse(None) == (0, 0)
    assert parse({"prompt_tokens_details": {"cached_tokens": "bad"}}) == (0, 0)


def test_v064_openai_compat_returns_cache_tokens_stream_and_nonstream(fake_llm):
    fake_llm.openai_cache_read = 5
    p = OpenAICompatProvider("custom", "Custom", fake_llm.openai_base, VALID_KEY)
    msgs = [{"role": "user", "content": "안녕"}]
    res = p.chat("fake/model-a", msgs, stream=False)
    assert (res.prompt_tokens, res.completion_tokens) == (11, 7)
    assert (res.cache_read_tokens, res.cache_write_tokens) == (5, 0)
    parts: list[str] = []
    res2 = p.chat("fake/model-a", msgs, stream=True, on_token=parts.append)
    assert (res2.cache_read_tokens, res2.cache_write_tokens) == (5, 0)


def test_v064_migration_v12_to_v13_adds_cache_columns_default_zero(tmp_path):
    db = tmp_path / "data" / "broccoli.db"
    assert init_db(db) == SCHEMA_VERSION == 13
    conn = connect(db)
    try:
        # v12 상태를 흉내 낸다: 캐시 컬럼 없는 기존 행이 이미 있다
        conn.execute(
            "INSERT INTO llm_usage(id, run_id, purpose, provider, model, prompt_tokens, completion_tokens, cost_usd, created_at) "
            "VALUES ('u-old', NULL, 'chat', 'custom', 'fake/model-a', 100, 20, 0.1, '2026-12-19T00:00:00+09:00')")
        conn.execute("ALTER TABLE llm_usage DROP COLUMN cache_read_tokens")
        conn.execute("ALTER TABLE llm_usage DROP COLUMN cache_write_tokens")
        conn.execute("UPDATE schema_version SET version = 12")
        conn.commit()
        cols = {r[1] for r in conn.execute("PRAGMA table_info(llm_usage)").fetchall()}
        assert "cache_read_tokens" not in cols and "cache_write_tokens" not in cols
    finally:
        conn.close()

    assert init_db(db) == 13
    assert list(db.parent.glob("broccoli.db.bak-*")), "v12→v13 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        cols = {r[1]: r for r in conn.execute("PRAGMA table_info(llm_usage)").fetchall()}
        assert "cache_read_tokens" in cols and "cache_write_tokens" in cols
        assert cols["cache_read_tokens"][4] == "0" and cols["cache_write_tokens"][4] == "0"   # 기본값 0
        old = conn.execute("SELECT cache_read_tokens, cache_write_tokens, prompt_tokens FROM llm_usage WHERE id='u-old'").fetchone()
        assert (old["cache_read_tokens"], old["cache_write_tokens"], old["prompt_tokens"]) == (0, 0, 100)
        # 새 행도 기본값 0
        conn.execute(
            "INSERT INTO llm_usage(id, run_id, purpose, provider, model, prompt_tokens, completion_tokens, cost_usd, created_at) "
            "VALUES ('u-new', NULL, 'chat', 'custom', 'fake/model-a', 1, 1, 0.0, '2026-12-19T00:00:00+09:00')")
        row = conn.execute("SELECT cache_read_tokens, cache_write_tokens FROM llm_usage WHERE id='u-new'").fetchone()
        assert (row["cache_read_tokens"], row["cache_write_tokens"]) == (0, 0)
    finally:
        conn.close()


def _seed_pricing(settings, provider_id: str, model: str, prompt: str, completion: str, **extra):
    conn = connect(settings.db_path)
    try:
        pricing = {"prompt": prompt, "completion": completion, **extra}
        repo.set_setting(conn, registry.cache_ref(provider_id), {
            "at": "2026-12-19T12:00:00+09:00",
            "models": [{"id": model, "extra": {"owned_by": "test", "pricing": pricing}}],
        })
    finally:
        conn.close()


def test_v064_usage_cost_applies_cache_read_discount(settings):
    conn = connect(settings.db_path)
    try:
        class Remote:
            local = False

        _seed_pricing(settings, "custom", "fake/model-a", "0.000001", "0.000002", input_cache_read="0.0000001")
        price = registry.model_pricing(conn, "custom", "fake/model-a")
        assert price == {"prompt": 1e-6, "completion": 2e-6, "cache_read": 1e-7}
        # 캐시 적중분은 할인 단가, 나머지 입력은 정가: (100-40)*1e-6 + 40*1e-7 + 10*2e-6
        cost = registry.usage_cost(conn, Remote(), "custom", "fake/model-a", 100, 10, cache_read_tokens=40)
        assert cost == pytest.approx(60 * 1e-6 + 40 * 1e-7 + 10 * 2e-6, abs=1e-12)
        # 캐시 적중 토큰이 없으면 기존 공식 그대로
        assert registry.usage_cost(conn, Remote(), "custom", "fake/model-a", 100, 10) == pytest.approx(100 * 1e-6 + 10 * 2e-6, abs=1e-12)
        # 할인 단가가 없는 모델은 캐시 적중이 있어도 정가 계산(기존 동작 유지)
        _seed_pricing(settings, "custom", "plain/model", "0.000001", "0.000002")
        assert registry.model_pricing(conn, "custom", "plain/model") == {"prompt": 1e-6, "completion": 2e-6}
        assert registry.usage_cost(conn, Remote(), "custom", "plain/model", 100, 10, cache_read_tokens=40) == pytest.approx(100 * 1e-6 + 10 * 2e-6, abs=1e-12)
        # 적중 토큰이 prompt 토큰보다 커도 음수가 되지 않는다(입력 토큰 상한까지만 할인)
        _seed_pricing(settings, "custom", "fake/model-a", "0.000001", "0.000002", input_cache_read="0.0000001")
        assert registry.usage_cost(conn, Remote(), "custom", "fake/model-a", 10, 0, cache_read_tokens=50) == pytest.approx(10 * 1e-7, abs=1e-12)
    finally:
        conn.close()


def test_v064_chat_run_persists_cache_tokens_and_usage_summary_shows_them(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    _seed_pricing(settings, "custom", "fake/model-a", "0.000001", "0.000002", input_cache_read="0.0000001")
    fake_llm.openai_cache_read = 5
    fake_llm.script = [plan("respond", text="완료했어요.")]
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="인사")
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    st = wait_run(client, auth, run_id)
    assert st["status"] == "completed", st

    conn = connect(settings.db_path)
    try:
        row = conn.execute(
            "SELECT prompt_tokens, completion_tokens, cache_read_tokens, cache_write_tokens, cost_usd "
            "FROM llm_usage WHERE run_id = ? AND purpose = 'chat'", (run_id,)).fetchone()
        assert row is not None
        assert (row["prompt_tokens"], row["completion_tokens"]) == (11, 7)
        assert (row["cache_read_tokens"], row["cache_write_tokens"]) == (5, 0)
        # (11-5)*1e-6 + 5*1e-7 + 7*2e-6 = 2.05e-5 USD
        assert row["cost_usd"] == pytest.approx(6 * 1e-6 + 5 * 1e-7 + 14 * 1e-6, abs=1e-12)
        run_usage = repo.usage_for_run(conn, run_id)
        assert run_usage["cache_read_tokens"] == 5 and run_usage["cache_write_tokens"] == 0
        summary = usage_summary(conn, range="month")
        assert summary["month"]["cache_read_tokens"] == 5
        model_row = [m for m in summary["by_model"] if m["model"] == "fake/model-a"][0]
        assert model_row["cache_read_tokens"] == 5
    finally:
        conn.close()


def test_v064_anthropic_cache_tokens_flow_into_db(fake_llm, settings):
    """Anthropic 이 읽어 온 cache_read/creation 토큰이 ChatResult → 실행기 기록 경로로 DB 에 저장된다."""
    from broccoli.llm.anthropic import AnthropicProvider

    fake_llm.cache_read_tokens = 120
    fake_llm.cache_write_tokens = 30
    p = AnthropicProvider("anthropic", "Anthropic", fake_llm.root, VALID_KEY)
    res = p.chat("claude-fake", [{"role": "system", "content": "시스템"}, {"role": "user", "content": "안녕"}])
    assert (res.cache_read_tokens, res.cache_write_tokens) == (120, 30)
    conn = connect(settings.db_path)
    try:
        repo.record_usage(conn, run_id=None, purpose="chat", provider="anthropic", model="claude-fake",
                          prompt_tokens=res.prompt_tokens, completion_tokens=res.completion_tokens,
                          cost_usd=None, cache_read_tokens=res.cache_read_tokens,
                          cache_write_tokens=res.cache_write_tokens)
        row = conn.execute("SELECT cache_read_tokens, cache_write_tokens FROM llm_usage WHERE provider='anthropic'").fetchone()
        assert (row["cache_read_tokens"], row["cache_write_tokens"]) == (120, 30)
        assert usage_summary(conn, range="month")["month"]["cache_write_tokens"] == 30
    finally:
        conn.close()


def test_v064_ui_usage_shows_cache_hit_only_when_present():
    chat_js = (ROOT / "src" / "broccoli" / "web" / "chat.js").read_text(encoding="utf-8")
    settings_js = (ROOT / "src" / "broccoli" / "web" / "settings.js").read_text(encoding="utf-8")
    style_css = (ROOT / "src" / "broccoli" / "web" / "style.css").read_text(encoding="utf-8")
    assert "usage.cache_read_tokens" in chat_js and "캐시 적중 " in chat_js
    assert "if (cacheRead > 0)" in chat_js
    assert "function cacheHitText(block)" in settings_js and "if (read <= 0) return \"\"" in settings_js
    assert "usage-cache" in settings_js and ".usage-cache" in style_css


# ── 2. 정적 프롬프트 프리픽스 고정 ──────────────────────────────────
def test_v064_static_prefix_fixed_when_goal_memory_and_skills_change():
    marker = prompts.SYSTEM_DYNAMIC_MARKER
    base = dict(now="2026-12-19 02:00", hostname="PC-A", model="p/m", allowed_roots="C:/work",
                approval_mode="smart", steps_summary="1단계: fs_list", remaining_steps=9,
                tool_schemas="fs_list: 목록", skills_index="- s1 — 스킬1 (트리거: 일반)")
    a = prompts.build_system_prompt(goal="이 hwpx 양식 좀 채워줘", memory_summary="기억 A",
                                    related_skills="## 이번 요청과 관련된 스킬 후보\n- hwpx — 한글 양식",
                                    known_paths="C:/work/a.txt", **base)
    b = prompts.build_system_prompt(goal="브라우저로 네이버에 로그인해줘", memory_summary="기억 B — 실행 뒤 갱신됨",
                                    related_skills="", known_paths="C:/work/b.txt", **base)
    c = prompts.build_system_prompt(goal="그냥 질문", memory_summary="", **base)
    static_a, dyn_a = a.split(marker, 1)
    static_b, dyn_b = b.split(marker, 1)
    static_c, dyn_c = c.split(marker, 1)
    assert static_a == static_b == static_c, "목표·기억·관련 스킬이 달라도 정적 프리픽스(캐시 대상)는 그대로여야 한다"
    # 정적 구역에는 규칙·성격·고정 스킬 카탈로그·도구 목록만 — 조건부 규칙/기억/관련 스킬은 동적 꼬리
    for needle in ("## 한글(.hwpx) 문서 규칙", "## 브라우저 도구 규칙", "## 장기 기억 (MEMORY.md 요약)",
                   "이번 요청과 관련된 스킬 후보"):
        assert needle not in static_a and needle not in static_b, needle
    assert "## 장기 기억 (MEMORY.md 요약)" in dyn_c and "기억 B" in dyn_b
    assert "## 한글(.hwpx) 문서 규칙" in dyn_a and "## 브라우저 도구 규칙" not in dyn_a
    assert "## 브라우저 도구 규칙" in dyn_b and "## 한글(.hwpx) 문서 규칙" not in dyn_b
    assert "이번 요청과 관련된 스킬 후보" in dyn_a and "이번 요청과 관련된 스킬 후보" not in dyn_b
    # 동적 꼬리 순서: 기억이 조건부 규칙보다 앞, 관련 스킬은 그 뒤, 상황/이번 작업은 맨 끝
    assert dyn_a.index("## 장기 기억") < dyn_a.index("## 한글(.hwpx) 문서 규칙") < dyn_a.index("이번 요청과 관련된 스킬 후보")
    assert dyn_a.index("이번 요청과 관련된 스킬 후보") < dyn_a.index("## 지금 상황")
    assert a.rstrip().endswith("남은 스텝: 9")
    # '## 지금 상황' 제목은 한 번만 나온다(동적 마커와 겹치지 않게 이름을 바꿨다)
    assert prompts.SYSTEM_DYNAMIC_MARKER == "\n\n## 참고 정보\n"
    assert a.count("## 지금 상황") == 1
    # 기억 블록은 고정 도구·스킬 카탈로그 뒤에 있다
    assert static_a.index("## 도구 목록") < a.index("## 장기 기억 (MEMORY.md 요약)")
    assert static_a.index("## 사용 가능한 스킬") < a.index("## 장기 기억 (MEMORY.md 요약)")
    assert static_a.index("## 사용 가능한 스킬") < static_a.index("## 도구 목록")


def test_v064_skills_index_fixed_order_and_related_skills_in_dynamic_tail(settings):
    conn = connect(settings.db_path)
    try:
        for i in range(25):
            skills.create_skill(settings, conn, name=f"일반 {i}", description=f"일반 작업 {i}", body="## 절차\n1. 실행")
        skills.create_skill(settings, conn, name="네이버 로그인", description="네이버 아이디·비밀번호로 로그인할 때 쓴다",
                            triggers=["네이버", "로그인"], body="## 절차\n1. 로그인한다.")
        before = skills.skills_index(conn, settings, goal="네이버 로그인해줘")
        skills.mark_skill_used(settings, conn, "일반-3", delta=9)
        after = skills.skills_index(conn, settings, goal="다른 질문")
        assert before == after, "사용 횟수·목표가 바뀌어도 스킬 카탈로그 순서는 고정"
        related = skills.related_skills(conn, settings, goal="네이버 로그인해줘")
        assert "네이버-로그인" in related.splitlines()[1]
        assert skills.related_skills(conn, settings, goal="", limit=9) == ""
        # 동적 꼬리에만 관련 후보가 붙는다
        p = prompts.build_system_prompt(goal="네이버 로그인해줘", tool_schemas="fs_list: 목록",
                                        skills_index=after, memory_summary="기억", related_skills=related)
        static_part, dyn_part = p.split(prompts.SYSTEM_DYNAMIC_MARKER, 1)
        head = "## 이번 요청과 관련된 스킬 후보"
        assert head not in static_part and head in dyn_part and "네이버-로그인" in dyn_part.split(head, 1)[1]
    finally:
        conn.close()


# ── 3. 점 없는 env 검색 지연 방어 ───────────────────────────────────
def _fs_ctx(settings, work: Path):
    from broccoli.tools import ToolContext
    return ToolContext(settings=settings, allowed_folders=[str(work)])


def test_v064_fs_search_caps_files_and_time_but_finds_normal_env_files(settings, tmp_path, monkeypatch):
    from broccoli.tools import fs as fs_tools
    from broccoli.tools import get_tool

    work = tmp_path / "work"
    work.mkdir()
    (work / "env.md").write_text("# 환경 메모\n환경 설정 방법", encoding="utf-8")
    (work / "environment.txt").write_text("ENVIRONMENT=dev\n환경 변수 설명", encoding="utf-8")
    (work / "notes.txt").write_text("일반 메모", encoding="utf-8")
    ctx = _fs_ctx(settings, work)
    search = get_tool("fs_search").handler

    # 정상 파일(env.md, environment.txt)은 그대로 찾는다
    out = search({"path": str(work), "pattern": "환경"}, ctx)
    names = {Path(h["path"]).name for h in out["hits"]}
    assert {"env.md", "environment.txt"} <= names
    assert not out.get("capped") and out["truncated"] is False
    out2 = search({"path": str(work), "pattern": "env"}, ctx)
    assert {"env.md", "environment.txt"} <= {Path(h["path"]).name for h in out2["hits"]}
    # 단일 파일 검색도 정상
    one = search({"path": str(work / "env.md"), "pattern": "환경"}, ctx)
    assert one["count"] == 1 and not one.get("capped")

    # 파일 수 상한 — 넓은 폴더에서 대량 검색은 상한에서 끊고 안내를 붙인다
    many = tmp_path / "many"
    many.mkdir()
    for i in range(20):
        (many / f"f{i:02d}.txt").write_text(f"환경 설명 {i}", encoding="utf-8")
    monkeypatch.setattr(fs_tools, "FS_SEARCH_MAX_FILES", 3)
    capped = search({"path": str(many), "pattern": "환경"}, _fs_ctx(settings, many))
    assert capped["capped"] is True and capped["truncated"] is True
    assert capped["count"] <= 3
    assert "상한" in capped["note"] and "범위를 좁혀" in capped["note"]

    # 시간 예산이 지나면 첫 파일도 읽지 않고 바로 멈춘다
    monkeypatch.setattr(fs_tools, "FS_SEARCH_MAX_FILES", 4000)
    monkeypatch.setattr(fs_tools, "FS_SEARCH_BUDGET_S", -1.0)
    timed = search({"path": str(many), "pattern": "환경"}, _fs_ctx(settings, many))
    assert timed["capped"] is True and timed["hits"] == [] and timed["truncated"] is True

    # 프롬프트에도 넓은 검색 금지 규칙이 들어간다
    assert "홈 폴더 전체를 뒤지지 않는다" in prompts.HARD_RULES_CORE


# ── 4. 입력창 순서 + 모델명 표시 ────────────────────────────────────
def test_v064_composer_order_model_then_reasoning_then_send():
    index = (ROOT / "src" / "broccoli" / "web" / "index.html").read_text(encoding="utf-8")
    form = index[index.index('id="composer"'):index.index("</form>")]
    order = [form.index(tag) for tag in ('id="composer-input"', 'id="btn-send"')]
    assert order == sorted(order), "입력창 순서: [입력] [↑]"
    # v0.8.2: 모델 선택·생각 깊이는 채팅 화면 우측 상단으로 복귀(순서·id 유지).
    assert 'id="model-picker"' not in form and 'id="composer-reasoning"' not in form
    topbar = index[index.index('class="topbar"'):index.index("</header>")]
    assert 'id="composer-model"' in topbar and 'id="composer-reasoning"' in topbar
    assert topbar[topbar.index('id="composer-model"'):].index('id="composer-reasoning"')
    assert topbar[topbar.index('id="model-picker"'):].index('id="btn-reasoning"')
    # 좁은 창에서 모델 버튼이 부모 폭을 넘어 옆 버튼 위로 겹치지 않게 부모 폭에 맞춘다
    css = (ROOT / "src" / "broccoli" / "web" / "style.css").read_text(encoding="utf-8")
    assert ".composer-model { position: relative; flex: 0 1 auto; align-self: center; min-width: 0; max-width: 188px; display: flex; }" in css
    assert ".composer-model .model-picker { max-width: 100%; min-width: 0;" in css


def test_v064_model_display_strips_vendor_prefix_but_keeps_internal_id():
    app = (ROOT / "src" / "broccoli" / "web" / "app.js").read_text(encoding="utf-8")
    assert "function displayModelName(id)" in app and 'text.lastIndexOf("/")' in app
    assert "displayModelName(info.model)" in app          # 입력창 모델 표시
    assert "esc(displayModelName(m.id))" in app           # 모델 목록 항목 표시
    assert 'data-model="\' + esc(m.id) + \'"' in app       # 내부 API 호출용 모델 ID 는 그대로
    assert "toast(\"모델을 바꿨어요 · \" + providerName(providerId) + \" / \" + displayModelName(model))" in app
    assert "stripModels(info.model)" not in app and "esc(m.id) + '</span>'" not in app

    # 같은 정규화를 node 로 직접 실행해 확인한다
    import shutil
    import subprocess
    node = shutil.which("node")
    if node:
        script = (
            "function stripModels(id){return String(id==null?'':id).replace(/^models\\//,'');}"
            "function displayModelName(id){var t=stripModels(id);var s=t.lastIndexOf('/');"
            "return s>=0?t.slice(s+1):t;}"
            "console.log(JSON.stringify([displayModelName('deepseek/deepseek-v4.1-flash-ultrafast'),"
            "displayModelName('models/gemini-3.5-flash'),displayModelName('gemini-flash-lite-latest'),"
            "displayModelName('openrouter/anthropic/claude-x')]));"
        )
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=20)
        assert out.returncode == 0, out.stderr
        assert json.loads(out.stdout.strip()) == [
            "deepseek-v4.1-flash-ultrafast", "gemini-3.5-flash", "gemini-flash-lite-latest", "claude-x",
        ]


# ── 5. 저장된 로그인 1회 묶음 승인 + 로그인 버튼 클릭 가드 ─────────────
def test_v064_login_bundle_scope_policy_same_host_only():
    assert policy.login_scope("https://NID.NAVER.COM/login") == "browser:login:nid.naver.com"
    assert policy.login_scope("nid.naver.com") == "browser:login:nid.naver.com"
    assert policy.login_scope("") is None and policy.login_scope(None) is None
    key = policy.login_scope("nid.naver.com")
    assert policy.session_scope_label(key) == "이 사이트 로그인(아이디·비밀번호·로그인 버튼)을 이 대화 동안 허용"
    # 세션 범위 키: 사이트 인자(도메인) 기준
    assert policy.session_scope_broad("browser_fill_secret", {"site": "nid.naver.com", "field": "password"},
                                      browser_host="nid.naver.com") == key
    assert policy.session_scope_broad("browser_fill_secret", {"site": "https://nid.naver.com/login", "field": "username"},
                                      browser_host="nid.naver.com") == key
    assert policy.session_scope_broad("browser_click", {"text": "로그인"}, browser_host="nid.naver.com") == "browser:site:nid.naver.com"

    allow = {key}
    same = {"host": "nid.naver.com", "site_host": "nid.naver.com"}
    # 같은 사이트: 아이디·비밀번호 입력 모두 추가 승인 없이 통과
    v, r = policy.check("browser_fill_secret", {"site": "nid.naver.com", "field": "username"}, mode="smart",
                        browser=same, session_allow=allow)
    assert v == policy.VERDICT_ALLOW and "같은 사이트 로그인 흐름" in r
    assert policy.check("browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, mode="ask",
                        browser=same, session_allow=allow)[0] == policy.VERDICT_ALLOW
    # 로그인 버튼 클릭(일반 클릭): 같은 사이트는 자동 허용
    assert policy.check("browser_click", {"text": "로그인"}, mode="ask", browser={"host": "nid.naver.com"},
                        session_allow=allow)[0] == policy.VERDICT_ALLOW
    # 다른 도메인: 묶음 승인은 통하지 않는다(입력은 호스트 불일치 거부, 클릭은 승인 카드)
    other = {"host": "accounts.other.com", "site_host": "accounts.other.com"}
    assert policy.check("browser_fill_secret", {"site": "accounts.other.com", "field": "password"}, mode="ask",
                        browser=other, session_allow=allow)[0] == policy.VERDICT_APPROVAL
    assert policy.check("browser_click", {"text": "로그인"}, mode="ask", browser={"host": "accounts.other.com"},
                        session_allow=allow)[0] == policy.VERDICT_APPROVAL
    # 다른 사이트에 저장된 비밀번호를 이 사이트에 넣으려 하면 거부
    mismatch = {"host": "evil.example.com", "site_host": "nid.naver.com"}
    assert policy.check("browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, mode="ask",
                        browser=mismatch, session_allow=allow)[0] == policy.VERDICT_DENY
    # 위험 조작·미확인 대상·제출은 묶음 승인으로도 자동 허용하지 않는다
    assert policy.check("browser_click", {"text": "로그인"}, mode="ask", browser={"host": "nid.naver.com", "risky": True},
                        session_allow=allow)[0] == policy.VERDICT_APPROVAL
    assert policy.check("browser_type", {"text": "id", "submit": True}, mode="ask", browser={"host": "nid.naver.com"},
                        session_allow=allow)[0] == policy.VERDICT_APPROVAL
    assert policy.check("browser_click", {"text": "로그인"}, mode="ask", browser={"host": "nid.naver.com", "unknown": True},
                        session_allow=allow)[0] == policy.VERDICT_APPROVAL
    # 키가 없으면 예전처럼 승인 카드
    assert policy.check("browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, mode="ask",
                        browser=same, session_allow={"browser:site:nid.naver.com"})[0] == policy.VERDICT_APPROVAL
    # 다른 도메인으로 넘어가면 그 사이트의 로그인 묶음 승인은 해제된다
    policy.remember_session_allow("sess-064", key)
    policy.remember_session_allow("sess-064", "browser:site:accounts.other.com")
    policy.forget_login_scopes_except("sess-064", "accounts.other.com")
    left = policy.session_allow_for("sess-064")
    assert key not in left and "browser:site:accounts.other.com" in left
    policy.remember_session_allow("sess-064", key)
    policy.forget_login_scopes_except("sess-064", "nid.naver.com")
    assert key in policy.session_allow_for("sess-064")      # 같은 사이트에 머무는 동안은 유지
    policy.clear_session_allow("sess-064")


def test_v064_login_click_pending_helper_detects_unclicked_login(settings):
    from broccoli.core import runner

    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "로그인")
        run = repo.create_run(conn, sess["id"], "네이버 로그인해줘")
        rid = run["id"]
        assert runner._login_click_pending(conn, rid) is False
        repo.add_tool_call(conn, rid, 0, "browser_open", {"url": NAVER_LOGIN}, "h1", status="succeeded")
        repo.add_tool_call(conn, rid, 1, "browser_fill_secret", {"site": "nid.naver.com", "field": "username"}, "h2", status="succeeded")
        repo.add_tool_call(conn, rid, 2, "browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, "h3", status="succeeded")
        assert runner._login_click_pending(conn, rid) is True       # 비밀번호까지 넣고 버튼 클릭 전
        # 로그인 버튼 클릭 뒤에는 해제
        repo.add_tool_call(conn, rid, 3, "browser_click", {"text": "로그인"}, "h4", status="succeeded")
        assert runner._login_click_pending(conn, rid) is False
        # 제출형 입력(submit=true)도 클릭으로 본다
        run2 = repo.create_run(conn, sess["id"], "로그인2")
        r2 = run2["id"]
        repo.add_tool_call(conn, r2, 1, "browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, "h5", status="succeeded")
        assert runner._login_click_pending(conn, r2) is True
        repo.add_tool_call(conn, r2, 2, "browser_type", {"ref": "e1", "text": "x", "submit": True}, "h6", status="succeeded")
        assert runner._login_click_pending(conn, r2) is False
        # 실패한 클릭은 해제로 치지 않는다
        run3 = repo.create_run(conn, sess["id"], "로그인3")
        r3 = run3["id"]
        repo.add_tool_call(conn, r3, 1, "browser_fill_secret", {"site": "nid.naver.com", "field": "password"}, "h7", status="succeeded")
        repo.add_tool_call(conn, r3, 2, "browser_click", {"text": "로그인"}, "h8", status="failed")
        assert runner._login_click_pending(conn, r3) is True
    finally:
        conn.close()


# ── 5-통합: 가짜 브라우저로 승인 1회 → 나머지 자동 + 클릭 가드 ─────────
@pytest.fixture
def fake_browser(monkeypatch):
    B.reset_registry_for_tests()
    monkeypatch.setattr(B, "SETTLE_QUIET_S", 0.03)
    monkeypatch.setattr(B, "LAUNCH_TIMEOUT_S", 8.0)
    monkeypatch.setenv("BROCCOLI_BROWSER_PATH", str(FAKE_BROWSER))
    yield FAKE_BROWSER
    B.reset_registry_for_tests()


def _el(ref, tag="button", text="", **kw) -> dict:
    base = {"ref": ref, "tag": tag, "role": "", "type": "", "text": text, "placeholder": "", "href": "",
            "disabled": False, "sensitive": False}
    base.update(kw)
    return base


def _write_login_page(s: Settings) -> None:
    cfg = {
        "pages": {
            NAVER_LOGIN: {"title": "네이버 로그인", "text": "네이버 로그인\n아이디\n비밀번호\n로그인",
                          "els": [_el("e1", "input", "아이디", type="text", placeholder="아이디"),
                                  _el("e2", "input", "(민감 입력칸)", type="password", sensitive=True),
                                  _el("e3", "button", "로그인", type="submit")]},
            "https://example.com/": {"title": "Example Domain", "text": "Example Domain", "els": []},
        },
        "default": {"title": "", "text": "", "els": []},
        "rect": {"ok": True, "x": 10, "y": 10, "w": 10, "h": 10, "hit": True},
    }
    d = Path(s.data_dir) / "browser"
    d.mkdir(parents=True, exist_ok=True)
    (d / "fake_page.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


def _events(s: Settings, run_id: str, etype: str) -> list[dict]:
    conn = connect(s.db_path)
    try:
        return [json.loads(r["payload_json"]) for r in conn.execute(
            "SELECT payload_json FROM run_events WHERE run_id=? AND type=? ORDER BY id", (run_id, etype)).fetchall()]
    finally:
        conn.close()


def _wait_event(s: Settings, run_id: str, etype: str, timeout: float = 6.0) -> list[dict]:
    end = time.time() + timeout
    while time.time() < end:
        ev = _events(s, run_id, etype)
        if ev:
            return ev
        time.sleep(0.04)
    return []


def _start(client, auth, text="네이버 로그인해 줘") -> str:
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content=text)
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def _steps(s: Settings, run_id: str) -> list[dict]:
    conn = connect(s.db_path)
    try:
        return [dict(r) for r in conn.execute(
            "SELECT step_no, plan_json, observation FROM run_steps WHERE run_id=? ORDER BY step_no", (run_id,)).fetchall()]
    finally:
        conn.close()


def test_v064_login_single_approval_then_auto_fill_and_nudge_to_click(client, auth, fake_llm, settings, fake_browser):
    _write_login_page(settings)
    browser_login.save_login(settings.data_dir, "nid.naver.com", SECRET_ID, SECRET_PW)   # 저장된 계정(동의 카드 없음)
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [
        plan("tool", tool="browser_open", args={"url": NAVER_LOGIN}, thought="로그인 페이지 열기"),
        plan("tool", tool="browser_fill_secret", args={"site": "nid.naver.com", "field": "username"}, thought="아이디 입력"),
        plan("tool", tool="browser_fill_secret", args={"site": "nid.naver.com", "field": "password"}, thought="비밀번호 입력"),
        # 버튼을 누르지 않고 2단계 인증을 예고하며 끝내려는 응답 → 가드가 한 번 막는다
        plan("respond", text="2단계 인증 알림이 뜨면 휴대폰에서 승인해 주세요."),
        plan("tool", tool="browser_click", args={"text": "로그인"}, thought="로그인 버튼 클릭"),
        plan("respond", text="로그인 버튼까지 눌렀어요."),
    ]
    run_id = _start(client, auth)
    st = wait_run(client, auth, run_id, ("waiting_approval",) + TERMINAL, timeout=12.0)
    assert st["status"] == "waiting_approval", st
    approvals = _wait_event(settings, run_id, "approval")
    assert len(approvals) == 1
    payload = approvals[0]
    assert payload["tool"] == "browser_fill_secret"
    assert payload["allow_for_session"] is True
    assert payload["session_scope_label"] == "이 사이트 로그인(아이디·비밀번호·로그인 버튼)을 이 대화 동안 허용"
    # 1회 승인 — allow_for_session 을 따로 켜지 않아도 같은 사이트 로그인 묶음이 기억된다
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved"})
    assert r.status_code == 200, r.text
    done = wait_run(client, auth, run_id, TERMINAL, timeout=15.0)
    assert done["status"] == "completed", done

    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        run_row = repo.get_run(conn, run_id)
    finally:
        conn.close()
    # 승인 1회로 같은 사이트 로그인 묶음이 세션에 기억됐다
    assert "browser:login:nid.naver.com" in policy.session_allow_for(run_row["session_id"])
    policy.clear_session_allow(run_row["session_id"])
    fills = [c for c in calls if c["tool"] == "browser_fill_secret"]
    assert len(fills) == 2 and all(c["status"] == "succeeded" for c in fills), calls
    clicks = [c for c in calls if c["tool"] == "browser_click"]
    assert len(clicks) == 1 and clicks[0]["status"] == "succeeded"
    # 승인 카드는 아이디 입력 1장뿐 — 비밀번호 입력·로그인 버튼 클릭은 묶음 승인으로 이어졌다
    assert len(_events(settings, run_id, "approval")) == 1
    # 클릭 전 응답은 넛지로 막혔고, 넛지 뒤 로그인 버튼을 눌렀다
    steps = _steps(settings, run_id)
    nudge_idx = [i for i, s in enumerate(steps) if "login_click_nudge" in (s["plan_json"] or "")]
    assert len(nudge_idx) == 1
    assert "아직 로그인 버튼을 누르지 않았어요" in (steps[nudge_idx[0]]["observation"] or "")
    later_tools = [json.loads(s["plan_json"]).get("tool") for s in steps[nudge_idx[0] + 1:] if (s["plan_json"] or "").startswith("{\"action\": \"tool")]
    assert later_tools and later_tools[0] == "browser_click"
    assert SECRET_PW not in json.dumps(steps, ensure_ascii=False) and SECRET_ID not in json.dumps(steps, ensure_ascii=False)


def test_v064_takeover_blocked_until_login_button_clicked(client, auth, fake_llm, settings, fake_browser):
    _write_login_page(settings)
    browser_login.save_login(settings.data_dir, "nid.naver.com", SECRET_ID, SECRET_PW)
    setup_provider(client, auth, fake_llm, approval_mode="autonomy")   # 승인 카드 없이 가드만 확인
    fake_llm.script = [
        plan("tool", tool="browser_open", args={"url": NAVER_LOGIN}, thought="로그인 페이지 열기"),
        plan("tool", tool="browser_fill_secret", args={"site": "nid.naver.com", "field": "username"}, thought="아이디"),
        plan("tool", tool="browser_fill_secret", args={"site": "nid.naver.com", "field": "password"}, thought="비밀번호"),
        plan("tool", tool="browser_takeover", args={"reason": "2단계 인증 알림이 뜨면 승인해 주세요"}, thought="대기"),
        plan("tool", tool="browser_click", args={"text": "로그인"}, thought="로그인 버튼 클릭"),
        plan("respond", text="로그인 버튼까지 누른 뒤 결과를 확인했어요."),
    ]
    run_id = _start(client, auth)
    st = wait_run(client, auth, run_id, ("waiting_approval",) + TERMINAL, timeout=12.0)
    assert st["status"] == "waiting_approval", st
    payload = _wait_event(settings, run_id, "approval")[0]
    assert payload["tool"] == "browser_fill_secret"
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved"})
    assert r.status_code == 200, r.text
    done = wait_run(client, auth, run_id, TERMINAL, timeout=15.0)
    assert done["status"] == "completed", done

    conn = connect(settings.db_path)
    try:
        calls = repo.list_tool_calls(conn, run_id)
        run_row = repo.get_run(conn, run_id)
    finally:
        conn.close()
    policy.clear_session_allow(run_row["session_id"])
    takeovers = [c for c in calls if c["tool"] == "browser_takeover"]
    assert takeovers and takeovers[0]["status"] == "denied"    # 로그인 버튼 클릭 전에는 대기 카드로 넘어가지 않는다
    assert "아직 로그인 버튼을 누르지 않았어요" in (takeovers[0].get("error") or "")
    assert _events(settings, run_id, "browser_takeover") == []      # 대기 카드가 뜨지 않았다
    clicks = [c for c in calls if c["tool"] == "browser_click"]
    assert clicks and clicks[0]["status"] == "succeeded"
    assert len(_events(settings, run_id, "approval")) == 1          # 승인은 첫 입력 1장뿐
