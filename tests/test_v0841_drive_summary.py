"""v0.8.4.1 핫픽스: Drive 7단계 뒤 3회 연속 빈 응답이어도 실패 대신 완료 요약으로 정상 종료한다."""

from __future__ import annotations

import json
import logging

from PIL import Image

from broccoli.core import drive, runner
from broccoli.db import repo
from broccoli.db.connection import connect


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup(settings, fake_llm):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.provider", "custom")
        repo.set_setting(conn, "providers.custom.base_url", fake_llm.openai_base)
        repo.set_setting(conn, "llm.primary_model", {"provider": "custom", "model": "fake/model-a"})
        repo.set_setting(conn, "approval_mode", "autonomy")
    finally:
        conn.close()


def _make_run(settings, *, goal="원데이키즈 검색해줘"):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], goal, max_steps=12)
        repo.add_event(conn, run["id"], "drive_mode", {"source": "voice"})
        return run["id"]
    finally:
        conn.close()


class _ScreenState:
    """조작이 일어날 때만 화면 색이 바뀐다. 캡처 직후 require_fresh_shot 재캡처는 같은 지문이어야 한다."""

    def __init__(self):
        self.index = 0
        self.calls = 0
        self._palette = [(20, 20, 20), (70, 150, 230), (246, 240, 222), (230, 60, 90), (40, 180, 100)]

    def bump(self):
        self.index = min(len(self._palette) - 1, self.index + 1)

    def __call__(self, target="screen"):
        self.calls += 1
        return Image.new("RGB", (320, 240), self._palette[self.index % len(self._palette)])


class _DriveBackend:
    """drive_keys·drive_type 실행 때 화면이 바뀌는 가짜 입력 백엔드."""

    def __init__(self, screen: _ScreenState):
        self.screen = screen
        self.events: list[tuple] = []

    def send_keys(self, tokens, repeat=1):
        self.events.append(("keys", list(tokens), repeat))
        self.screen.bump()

    def type_text(self, text):
        self.events.append(("type", text))
        self.screen.bump()

    def screen_rect(self):
        return (0, 0, 320, 240)


def _install_drive(monkeypatch):
    screen = _ScreenState()
    backend = _DriveBackend(screen)
    ctl = drive.DriveController(backend=backend, capture=screen, screen_size_fn=backend.screen_rect)
    monkeypatch.setattr(drive, "controller_for", lambda settings: ctl)
    return screen, backend


def _chat_bodies(fake_llm):
    return [b for (_m, path, b) in fake_llm.requests
            if path == "/v1/chat/completions" and isinstance(b, dict)]


def _count_images_and_text(body: dict) -> tuple[int, str]:
    images = 0
    texts: list[str] = []
    for m in body.get("messages") or []:
        content = m.get("content")
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    images += 1
                elif part.get("type") == "text":
                    texts.append(str(part.get("text") or ""))
        elif isinstance(content, str):
            texts.append(content)
    return images, "\n".join(texts)


def _events(conn, run_id, kind):
    return [e["data"] for e in repo.list_events(conn, run_id) if e["type"] == kind]


def test_drive_seven_steps_then_three_empty_responses_finishes_with_summary(
        settings, fake_llm, monkeypatch, caplog):
    _setup(settings, fake_llm)
    _install_drive(monkeypatch)
    run_id = _make_run(settings)
    fake_llm.finish_reason = "length"
    fake_llm.script = [
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        _plan("tool", tool="drive_keys", args={"keys": "ctrl+l"}),
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        _plan("tool", tool="drive_type", args={"text": "원데이키즈"}),
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        _plan("tool", tool="drive_keys", args={"keys": "enter"}),
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        "", "", "",  # 3회 연속 빈 응답
        _plan("respond", text="원데이키즈를 검색하고 실행했습니다."),
    ]
    with caplog.at_level(logging.WARNING, logger="broccoli.runner"):
        runner.execute_run(settings, run_id)

    bodies = _chat_bodies(fake_llm)
    assert len(bodies) == 11, len(bodies)
    # 완료된 7단계 도구 호출이 모두 성공 기록으로 남아 있다
    conn = connect(settings.db_path)
    try:
        st = repo.get_run(conn, run_id)
        assert st["status"] == "completed" and st["stop_reason"] is None
        assert not _events(conn, run_id, "error"), _events(conn, run_id, "error")
        calls = conn.execute(
            "SELECT tool, status FROM tool_calls WHERE run_id=? ORDER BY rowid", (run_id,)
        ).fetchall()
        assert [(r["tool"], r["status"]) for r in calls] == [
            ("drive_screenshot", "succeeded"), ("drive_keys", "succeeded"), ("drive_screenshot", "succeeded"),
            ("drive_type", "succeeded"), ("drive_screenshot", "succeeded"), ("drive_keys", "succeeded"),
            ("drive_screenshot", "succeeded"),
        ]
        msgs = repo.list_messages(conn, st["session_id"])
        assert msgs[-1]["role"] == "assistant"
        assert "검색하고 실행했습니다" in msgs[-1]["content"]
        # 빈 응답 원인이 진단 이벤트로 남는다(일반 창 모드에서도 DB 에 보존)
        empties = _events(conn, run_id, "empty_response")
        assert len(empties) == 3
        assert [e["attempt"] for e in empties] == [1, 2, 3]
        for e in empties:
            assert e["finish_reason"] == "length"
            assert e["http_status"] == 200
            assert e["model"] == "fake/model-a"
            assert e["response_chars"] == 0
        recovery = _events(conn, run_id, "empty_response_recovery")
        assert len(recovery) == 1 and recovery[0]["mode"] == "final_summary"
        assert recovery[0]["finish_reason"] == "length" and recovery[0]["model"] == "fake/model-a"
    finally:
        conn.close()

    # 마지막(최종 요약) 요청은 텍스트만 담고 이미지를 제거했다
    images, text = _count_images_and_text(bodies[-1])
    assert images == 0
    assert "완료된 도구" in text and "drive_screenshot" in text
    assert "원데이키즈" in text
    # 로그에도 원인 필드가 남고, 실패로 끝났다는 로그는 없다
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "빈 응답 감지" in logs and "최종 요약 복구" in logs
    assert "빈 응답으로 실행 중단" not in logs
    for key in ("finish_reason", "response_chars", "http_status", "model"):
        assert key in logs


def test_final_summary_also_empty_falls_back_to_completed_work_text_without_images(
        settings, fake_llm, monkeypatch):
    _setup(settings, fake_llm)
    _install_drive(monkeypatch)
    run_id = _make_run(settings)
    fake_llm.script = [
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        "", "", "",  # 빈 응답 3회 소진
        "",  # 최종 요약 요청도 빈 응답
    ]
    runner.execute_run(settings, run_id)

    bodies = _chat_bodies(fake_llm)
    images, _text = _count_images_and_text(bodies[-1])
    assert images == 0 and len(bodies) == 5
    conn = connect(settings.db_path)
    try:
        st = repo.get_run(conn, run_id)
        assert st["status"] == "completed" and st["stop_reason"] is None
        msgs = repo.list_messages(conn, st["session_id"])
        assert msgs[-1]["role"] == "assistant" and msgs[-1]["content"].strip()
        assert "화면 캡처" in msgs[-1]["content"] or "작업" in msgs[-1]["content"]
    finally:
        conn.close()
