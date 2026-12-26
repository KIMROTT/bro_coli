"""v0.9.0 Phase 3 회귀 테스트 — 문장 파서·레시피 안전 등급·YouTube 타임라인 446초·Gmail 작성·파일·정책·app_recipe 도구."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from broccoli.core import drive, overlay, policy, recipes, voice
from broccoli.core.recipes import base as rbase
from broccoli.core.recipes import files as rfiles
from broccoli.core.recipes import gmail as rgmail
from broccoli.core.recipes import hwpx as rhwpx
from broccoli.core.recipes import youtube as ryt
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.tools import ToolContext, ToolError, get_tool


@pytest.fixture(autouse=True)
def _clean():
    drive.release_pc_lock()
    drive.reset_controllers()
    overlay.reset_for_tests()
    voice.reset_buses()
    yield
    drive.release_pc_lock()
    drive.reset_controllers()
    overlay.reset_for_tests()
    voice.reset_buses()


class FakeManager:
    """브로콜리 전용 브라우저(CDP) 대역."""

    def __init__(self, last_url="https://www.youtube.com/watch?v=Bq3UK2akljg", result=None, running=True):
        self.running = running
        self.last_url = last_url
        self.title = "영상"
        self.exprs: list[str] = []
        self.navigated: list[str] = []
        self.result = result
        self.guard = None

    def evaluate(self, expr, timeout=15.0):
        self.exprs.append(expr)
        if self.result is not None:
            return json.dumps(self.result)
        return json.dumps({"ok": True, "currentTime": 446.0, "duration": 569.0, "paused": False,
                           "title": "인간이 절대 따라할 수 없는", "url": self.last_url})

    def navigate(self, url, timeout=15.0):
        self.navigated.append(url)
        self.last_url = url

    def snapshot(self, max_chars=240, include_elements=True):
        return {"url": self.last_url, "title": self.title, "text": "", "elements": []}

    def set_guard(self, fn):
        self.guard = fn


# ── 1. 문장 → 레시피 동작(LLM 없음) ─────────────────────────────────────────────
@pytest.mark.parametrize("text,fg,expect", [
    ("타임라인을 7분 26초로 바꿔줘", "browser", ("youtube", "seek", {"seconds": 446})),
    ("타임라인을 7분 26초로 바꿔줘", "other", ("youtube", "seek", {"seconds": 446})),
    ("영상 1분 30초로 옮겨줘", "browser", ("youtube", "seek", {"seconds": 90})),
    ("타임라인 7:26으로 맞춰줘", "browser", ("youtube", "seek", {"seconds": 446})),
    ("일시정지해줘", "browser", ("youtube", "pause", {})),
    ("다시 재생해줘", "browser", ("youtube", "play", {})),
    ("다음 영상 틀어줘", "browser", ("youtube", "next", {})),
    ("이전 영상으로 가줘", "browser", ("youtube", "previous", {})),
    ("음소거해줘", "browser", ("youtube", "mute", {})),
    ("음소거 풀어줘", "browser", ("youtube", "unmute", {})),
    ("유튜브에서 빅헤드 검색해줘", "other", ("youtube", "search", {"query": "빅헤드"})),
    ("a@example.com에게 메일 써줘 제목은 안녕 내용은 반가워", "other",
     ("gmail", "compose", {"to": "a@example.com", "subject": "안녕", "body": "반가워"})),
    ("지메일에서 견적서 찾아줘", "other", ("gmail", "search", {"query": "견적서"})),
    ("지메일 보낸편지함 열어줘", "other", ("gmail", "folder", {"name": "보낸편지함"})),
    ("최근 한글 문서 열어줘", "other", ("hwpx", "open_recent", {})),
    ("최근 사진 보여줘", "other", ("files", "list_recent", {"kind": "image"})),
    ("최근 문서 열어줘", "other", ("files", "open_recent", {"kind": "doc"})),
    ("네이버에서 날씨 검색해줘", "other", ("websearch", "search", {"site": "naver", "query": "날씨"})),
])
def test_intents_map_korean_commands(text, fg, expect):
    call = recipes.match(text, foreground=fg)
    assert call is not None, text
    assert (call.recipe, call.action) == expect[:2]
    for k, v in expect[2].items():
        assert call.args.get(k) == v


@pytest.mark.parametrize("text,fg", [
    ("유튜브에서 찾아줘", "other"),          # 검색어 없음 → 레시피 아님(AI 경로)
    ("메모장 켜줘", "other"),                # freefall 영역
    ("아래로 내려", "other"),
    ("", "browser"),
    ("일시정지해줘", "other"),               # 유튜브 문맥 없음(브라우저 앞이 아님)
])
def test_intents_do_not_overreach(text, fg):
    assert recipes.match(text, foreground=fg) is None


def test_intent_parse_seconds_variants():
    assert rbase.parse_clock_seconds("7분 26초") == 446
    assert rbase.parse_clock_seconds("446초") == 446
    assert rbase.parse_clock_seconds("7:26") == 446
    assert rbase.parse_clock_seconds("1시간") is None
    assert rbase.parse_clock_seconds("그냥 해줘") is None


def test_safety_classes_registered():
    assert recipes.safety_of("youtube", "seek") == "ui_write"
    assert recipes.safety_of("gmail", "compose") == "ui_write"
    assert recipes.safety_of("gmail", "send") == "irreversible"
    assert recipes.safety_of("gmail", "search") == "read"
    assert recipes.safety_of("files", "list_recent") == "read"
    assert recipes.safety_of("hwpx", "open_recent") == "ui_write"
    keys = {(m["recipe"], m["action"]) for m in recipes.catalog()}
    for need in [("youtube", "seek"), ("youtube", "play"), ("youtube", "search"), ("gmail", "compose"),
                 ("files", "open_recent"), ("hwpx", "open_recent"), ("websearch", "search")]:
        assert need in keys


# ── 2. YouTube 레시피 ─────────────────────────────────────────────────────────
def test_youtube_seek_sets_current_time_446_via_dom():
    fm = FakeManager()
    seen = []
    out = ryt.seek(rbase.RecipeContext(foreground="browser"), {"seconds": 446}) if False else None
    # 모듈이 들고 있는 browser_manager 를 가짜로 바꿔 끼운다
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: fm
    try:
        t0 = time.perf_counter()
        res = recipes.execute(recipes.RecipeCall("youtube", "seek", {"seconds": 446}),
                              recipes.RecipeContext(foreground="browser"))
        elapsed = time.perf_counter() - t0
    finally:
        ryt.browser_manager = orig
    assert res.ok is True and res.via == "dedicated_dom"
    assert res.evidence["currentTime"] == 446.0 and res.evidence["duration"] == 569.0
    assert len(fm.exprs) == 1 and "v.currentTime=446" in fm.exprs[0]
    assert elapsed < 0.5 and "446" not in "x"  # 계산·LLM 없이 즉시
    assert "7분 26초" in res.message


def test_youtube_seek_detects_wrong_position():
    fm = FakeManager(result={"ok": True, "currentTime": 12.0, "duration": 569.0, "paused": True, "url": "u"})
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: fm
    try:
        res = recipes.execute(recipes.RecipeCall("youtube", "seek", {"seconds": 446}),
                              recipes.RecipeContext(foreground="other"))
    finally:
        ryt.browser_manager = orig
    assert res.ok is False and "옮기지 못했" in res.message


def test_youtube_seek_user_browser_uses_url_with_t_param(monkeypatch):
    fm = FakeManager(running=False)
    seen = []
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: fm
    monkeypatch.setattr(ryt, "current_browser_url", lambda ctx, **kw: "https://www.youtube.com/watch?v=Bq3UK2akljg")
    monkeypatch.setattr(ryt, "navigate_web",
                        lambda url, ctx, prefer_user=False: seen.append((url, prefer_user)) or
                        {"ok": True, "via": "user_browser", "url": url, "title": ""})
    try:
        res = recipes.execute(recipes.RecipeCall("youtube", "seek", {"seconds": 446}),
                              recipes.RecipeContext(foreground="browser"))
    finally:
        ryt.browser_manager = orig
    assert res.ok is True and res.via == "user_browser"
    assert seen == [("https://www.youtube.com/watch?v=Bq3UK2akljg&t=446s", True)]
    assert res.evidence["seconds"] == 446


def test_youtube_seek_without_video_reports_clearly(monkeypatch):
    fm = FakeManager(running=False)
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: fm
    monkeypatch.setattr(ryt, "current_browser_url", lambda ctx, **kw: "https://www.google.com/")
    try:
        res = recipes.execute(recipes.RecipeCall("youtube", "seek", {"seconds": 446}),
                              recipes.RecipeContext(foreground="browser"))
    finally:
        ryt.browser_manager = orig
    assert res.ok is False and "유튜브 영상" in res.message


def test_youtube_play_pause_state_and_user_browser_keys():
    fm = FakeManager(result={"ok": True, "currentTime": 3.0, "duration": 10.0, "paused": True, "url": "u"})
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: fm
    try:
        res = recipes.execute(recipes.RecipeCall("youtube", "pause", {}), recipes.RecipeContext(foreground="browser"))
    finally:
        ryt.browser_manager = orig
    assert res.ok is True and "v.pause()" in fm.exprs[0]
    # 사용자 브라우저(전용 없음) → YouTube 단축키 k
    keys = []
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: FakeManager(running=False)
    sent = ryt.send_keys_guarded
    ryt.send_keys_guarded = lambda tokens, ctx, need_browser=True: keys.append(tokens) or {"ok": True, "via": "keys"}
    try:
        res2 = recipes.execute(recipes.RecipeCall("youtube", "toggle", {}), recipes.RecipeContext(foreground="browser"))
    finally:
        ryt.browser_manager = orig
        ryt.send_keys_guarded = sent
    assert res2.ok is True and keys == [["k"]]


def test_youtube_search_builds_encoded_results_url():
    seen = []
    orig = ryt.navigate_web
    ryt.navigate_web = lambda url, ctx, prefer_user=False: seen.append(url) or {"ok": True, "via": "user_browser", "url": url}
    try:
        res = recipes.execute(recipes.RecipeCall("youtube", "search", {"query": "빅헤드"}),
                              recipes.RecipeContext(foreground="browser"))
    finally:
        ryt.navigate_web = orig
    assert res.ok is True and seen and seen[0].startswith("https://www.youtube.com/results?search_query=")


# ── 3. Gmail 레시피 ───────────────────────────────────────────────────────────
def test_gmail_compose_opens_prefilled_url_without_sending():
    seen = []
    orig = rgmail.navigate_web
    rgmail.navigate_web = lambda url, ctx, prefer_user=False: seen.append(url) or {"ok": True, "via": "user_browser", "url": url}
    try:
        res = recipes.execute(recipes.RecipeCall("gmail", "compose", {
            "to": "a@example.com", "subject": "안녕", "body": "반가워 & 잘 지내?"}),
            recipes.RecipeContext(foreground="browser"))
    finally:
        rgmail.navigate_web = orig
    assert res.ok is True and res.via == "user_browser"
    u = urlparse(seen[0])
    q = parse_qs(u.query)
    assert u.netloc == "mail.google.com" and q["view"] == ["cm"] and q["fs"] == ["1"]
    assert q["to"] == ["a@example.com"] and q["su"] == ["안녕"] and q["body"] == ["반가워 & 잘 지내?"]
    assert "보내기는 직접 확인" in res.message


def test_gmail_send_requires_confirmation_even_if_called_directly(monkeypatch):
    fm = FakeManager(running=True)
    orig = rgmail.browser_manager
    rgmail.browser_manager = lambda s: fm
    try:
        # 확인 없음 → 실행하지 않고 needs_confirm
        res = recipes.execute(recipes.RecipeCall("gmail", "send", {}), recipes.RecipeContext())
        assert res.ok is False and res.needs_confirm is True and fm.exprs == []
        # 확인됨 → 고정 스크립트로 보내기 버튼 클릭
        fm.result = {"ok": True, "title": "Gmail", "url": "https://mail.google.com/mail/u/0/#sent"}
        res2 = recipes.execute(recipes.RecipeCall("gmail", "send", {}), recipes.RecipeContext(confirmed=True))
    finally:
        rgmail.browser_manager = orig
    assert res2.ok is True and len(fm.exprs) == 1 and "Send" in fm.exprs[0]
    assert res2.via == "dedicated_dom"


# ── 4. 파일·한글 문서 레시피 ───────────────────────────────────────────────────
def _touch(path: Path, when: float, data: bytes = b"x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (when, when))


def test_files_recent_scan_and_open(tmp_path, monkeypatch):
    now = time.time()
    _touch(tmp_path / "문서" / "보고서.hwpx", now - 100)
    _touch(tmp_path / "문서" / "메모.txt", now - 50)
    _touch(tmp_path / "다운로드" / "사진1.jpg", now - 10)
    monkeypatch.setattr(rfiles, "_roots", lambda: [tmp_path])
    items = rfiles._scan("doc", 5)
    assert [it["name"] for it in items][:2] == ["메모.txt", "보고서.hwpx"]
    items_img = rfiles._scan("image", 5)
    assert [it["name"] for it in items_img] == ["사진1.jpg"]

    opened = []
    monkeypatch.setattr(rfiles, "_open_path", lambda p: opened.append(Path(p).name))
    res = recipes.execute(recipes.RecipeCall("files", "open_recent", {"kind": "doc"}), recipes.RecipeContext())
    assert res.ok is True and opened == ["메모.txt"] and "메모.txt" in res.message
    res_list = recipes.execute(recipes.RecipeCall("files", "list_recent", {"kind": "doc"}), recipes.RecipeContext())
    assert res_list.ok is True and "보고서.hwpx" in res_list.message


def test_hwpx_recent_prefers_hangul_documents(tmp_path, monkeypatch):
    now = time.time()
    _touch(tmp_path / "문서" / "공문.hwpx", now - 5)
    _touch(tmp_path / "문서" / "worst.txt", now - 1)
    monkeypatch.setattr(rfiles, "_roots", lambda: [tmp_path])
    items = rhwpx.recent_docs(3)
    assert [it["name"] for it in items] == ["공문.hwpx"]
    opened = []
    monkeypatch.setattr(rhwpx, "_open_path", lambda p: opened.append(Path(p).name))
    res = recipes.execute(recipes.RecipeCall("hwpx", "open_recent", {}), recipes.RecipeContext())
    assert res.ok is True and opened == ["공문.hwpx"] and "공문.hwpx" in res.message


# ── 5. 정책: readonly 차단 · irreversible 항상 사람 확인 · 오염 소스 ───────────────
def test_policy_app_recipe_safety_classes():
    seek = {"recipe": "youtube", "action": "seek", "args": {"seconds": 446}}
    send = {"recipe": "gmail", "action": "send", "args": {}}
    search = {"recipe": "gmail", "action": "search", "args": {"query": "x"}}
    assert policy.check("app_recipe", seek, mode="readonly", drive=True)[0] == "denied"
    assert policy.check("app_recipe", send, mode="readonly", drive=True)[0] == "denied"
    assert policy.check("app_recipe", send, mode="yolo", drive=True)[0] == "needs_approval"
    assert policy.check("app_recipe", send, mode="smart", drive=False)[0] == "needs_approval"
    assert policy.check("app_recipe", seek, mode="smart", drive=True)[0] == "allow"
    assert policy.check("app_recipe", seek, mode="smart", drive=False)[0] == "needs_approval"
    assert policy.check("app_recipe", search, mode="readonly", drive=False)[0] == "allow"
    assert policy.check("app_recipe", {"recipe": "nope", "action": "x"}, mode="smart")[0] == "needs_approval"
    assert policy.smart_judge_eligible("app_recipe", send, verdict="needs_approval") is False
    assert "app_recipe" in policy.UNTRUSTED_SOURCE_TOOLS
    assert policy.untrusted_read_taint([{"tool": "app_recipe", "status": "succeeded"}]) is True


# ── 6. app_recipe 도구 ────────────────────────────────────────────────────────
def test_app_recipe_tool_runs_read_recipe_and_rejects_unknown(settings, monkeypatch):
    spec = get_tool("app_recipe")
    assert spec is not None and "youtube.seek" in spec.description and "gmail.compose" in spec.description
    samples = [{"path": "/x/보고서.hwpx", "name": "보고서.hwpx", "dir": "문서", "mtime": 1.0}]
    monkeypatch.setattr(rfiles, "_scan", lambda kind, limit=5: samples)
    ctx = ToolContext(settings=settings, conn=None, run_id="r_test")
    out = spec.handler({"recipe": "files", "action": "list_recent", "args": {"kind": "doc"}}, ctx)
    assert out["ok"] is True and "보고서.hwpx" in out["message"] and out["safety"] == "read"
    with pytest.raises(ToolError):
        spec.handler({"recipe": "nope", "action": "x"}, ctx)


def test_app_recipe_tool_irreversible_needs_confirmed_flag(settings):
    spec = get_tool("app_recipe")
    ctx = ToolContext(settings=settings, conn=None, run_id="r_test")
    out = spec.handler({"recipe": "gmail", "action": "send", "args": {}}, ctx)
    assert out["ok"] is False and out["needs_confirm"] is True and out["safety"] == "irreversible"


# ── 7. 음성 분류 순서: freefall → recipes → AI (LLM 0회) ────────────────────────────
class _Exec:
    def __init__(self):
        self.calls = []

    def execute(self, action):
        self.calls.append(action)
        return "실행"


def test_voice_dispatch_uses_recipe_before_ai_without_llm(settings, monkeypatch):
    fm = FakeManager()
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: fm
    ai_calls = []
    ex = _Exec()
    shown = []
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: None, transcribe_fn=lambda w: "타임라인을 7분 26초로 바꿔줘",
                               foreground_fn=lambda: "browser", overlay_show=lambda t: shown.append(t),
                               overlay_hold=lambda t: None, overlay_hide=lambda: None, executor=ex,
                               ai_starter=lambda t: ai_calls.append(t) or "r_ai", auto_timers=False)
    try:
        t_disp = time.perf_counter()
        res = engine.dispatch_transcript("타임라인을 7분 26초로 바꿔줘")
        disp_s = time.perf_counter() - t_disp
    finally:
        ryt.browser_manager = orig
    print(f"[v090] '타임라인 7분 26초' 레시피 분류·실행: {disp_s * 1000:.1f}ms, currentTime="
          f"{res.get('evidence', {}).get('currentTime')}, LLM 호출 0회, AI 호출 {len(ai_calls)}회")
    assert res["route"] == "recipe" and res["recipe"] == "youtube" and res["action"] == "seek" and res["ok"] is True
    assert res["evidence"]["currentTime"] == 446.0 and "v.currentTime=446" in fm.exprs[0]
    assert ai_calls == [] and ex.calls == []           # AI·즉시명령 어느 쪽도 호출되지 않음(LLM 0회)
    assert any("7분 26초" in s for s in shown)
    # 대화 기록(세션)에 user/assistant 메시지가 남는다
    conn = connect(settings.db_path)
    try:
        sessions = conn.execute("SELECT id FROM sessions ORDER BY updated_at DESC").fetchall()
        msgs = repo.list_messages(conn, sessions[0]["id"]) if sessions else []
    finally:
        conn.close()
    assert [m["role"] for m in msgs][-2:] == ["user", "assistant"]
    assert msgs[-2]["content"] == "타임라인을 7분 26초로 바꿔줘" and "7분 26초" in msgs[-1]["content"]
    job = voice.bus_for(settings).snapshot()
    assert job["stage"] in ("done",) and job["message"]


def test_voice_dispatch_recipe_failure_is_reported_not_ai(settings):
    # 브라우저도 전용 브라우저도 없을 때: 레시피가 실패를 솔직히 말하고 AI로 넘기지 않는다
    orig = ryt.browser_manager
    ryt.browser_manager = lambda s: None
    cur = ryt.current_browser_url
    ryt.current_browser_url = lambda ctx, **kw: "https://www.google.com/"
    ai_calls = []
    engine = voice.VoiceEngine(settings, recorder_factory=lambda: None, transcribe_fn=lambda w: "타임라인을 7분 26초로 바꿔줘",
                               foreground_fn=lambda: "browser", overlay_show=lambda t: None,
                               overlay_hold=lambda t: None, overlay_hide=lambda: None, executor=_Exec(),
                               ai_starter=lambda t: ai_calls.append(t) or "r_ai", auto_timers=False)
    try:
        res = engine.dispatch_transcript("타임라인을 7분 26초로 바꿔줘")
    finally:
        ryt.browser_manager = orig
        ryt.current_browser_url = cur
    assert res["route"] == "recipe" and res["ok"] is False and "유튜브 영상" in res["message"]
    assert ai_calls == []
