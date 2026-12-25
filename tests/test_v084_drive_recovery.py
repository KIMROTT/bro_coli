"""v0.8.4 Drive 연속 스크린샷 이미지 예산 · 빈 응답 복구 · 브라우저 Ctrl+L 우선 흐름 테스트."""

from __future__ import annotations

import io
import json
import logging

import pytest
from PIL import Image

from broccoli.core import drive, freefall, runner
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.llm.openai_compat import OpenAICompatProvider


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


def _make_run(settings, *, goal="화면 확인해줘"):
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "음성 명령")
        run = repo.create_run(conn, sess["id"], goal, max_steps=8)
        repo.add_event(conn, run["id"], "drive_mode", {"source": "voice"})
        return run["id"]
    finally:
        conn.close()


class _FakeDriveCapture:
    def __init__(self):
        self.calls = 0

    def __call__(self, target="screen"):
        self.calls += 1
        palette = [(18, 18, 18), (70, 150, 230), (246, 240, 222), (230, 60, 90)]
        base = Image.new("RGB", (320, 240), palette[(self.calls - 1) % len(palette)])
        noise = Image.effect_noise((320, 240), 55).convert("RGB")
        return Image.blend(base, noise, 0.12)


def _install_fake_drive(monkeypatch):
    capture = _FakeDriveCapture()
    ctl = drive.DriveController(capture=capture, screen_size_fn=lambda: (0, 0, 320, 240))
    monkeypatch.setattr(drive, "controller_for", lambda settings: ctl)
    return capture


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


def _image_parts(body: dict) -> list[dict]:
    out = []
    for m in body.get("messages") or []:
        content = m.get("content")
        if isinstance(content, list):
            out.extend(p for p in content if isinstance(p, dict) and p.get("type") == "image_url")
    return out


# ── 1. Drive 스크린샷 3장 연속 → 모델 payload 에는 최신 1장만 ─────────────
def test_drive_three_screenshots_payload_keeps_latest_one_image(settings, fake_llm, monkeypatch):
    _setup(settings, fake_llm)
    _install_fake_drive(monkeypatch)
    run_id = _make_run(settings)
    fake_llm.script = [
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        _plan("respond", text="화면을 확인했어요."),
    ]
    runner.execute_run(settings, run_id)

    bodies = _chat_bodies(fake_llm)
    assert len(bodies) == 4, [len(bodies), fake_llm.script]
    # 요청 2·3도 각각 최신 1장만 유지
    for idx in (1, 2, 3):
        n, text = _count_images_and_text(bodies[idx])
        assert n == 1, (idx, n)
    # 마지막 요청에는 이전 캡처가 짧은 텍스트로 치환돼 있다
    n_final, final_text = _count_images_and_text(bodies[3])
    assert n_final == 1
    assert runner.DRIVE_OLD_SHOT_TEXT in final_text
    assert "[이전 화면 캡처 생략됨]" in final_text
    # 각 요청의 이미지 해시가 모두 달라 최신 캡처로 교체됐음을 확인
    urls = [_image_parts(b)[0]["image_url"]["url"] for b in bodies[1:4]]
    assert len(set(urls)) == 3


def test_append_step_drops_old_drive_images_but_keeps_other_images():
    messages: list[dict] = []
    cfg = {"mode": "smart"}
    img_a = {"type": "image", "mime": "image/png", "data": "AAA"}
    img_b = {"type": "image", "mime": "image/png", "data": "BBB"}
    img_c = {"type": "image", "mime": "image/png", "data": "CCC"}
    runner._append_step(messages, _plan("tool", tool="fs_read", args={"path": "x.png"}),
                        json.dumps({"ok": True}), cfg, images=[img_a], image_source="fs_read")
    runner._append_step(messages, _plan("tool", tool="drive_screenshot", args={}),
                        json.dumps({"ok": True}), cfg, images=[img_b], image_source="drive_screenshot")
    # fs_read 이미지는 drive 캡처가 추가돼도 지워지지 않는다
    imgs_two = [p for m in messages if isinstance(m.get("content"), list)
                for p in m["content"] if isinstance(p, dict) and p.get("type") == "image"]
    assert any(p.get("_src") == "fs_read" for p in imgs_two)
    assert any(p.get("_src") == "drive_screenshot" and p["data"] == "BBB" for p in imgs_two)
    runner._append_step(messages, _plan("tool", tool="drive_screenshot", args={}),
                        json.dumps({"ok": True}), cfg, images=[img_c], image_source="drive_screenshot")
    # drive 이미지는 최신 1장만 남는다(이전 drive 캡처는 텍스트로 치환)
    recent_imgs = [p for m in messages if isinstance(m.get("content"), list)
                   for p in m["content"] if isinstance(p, dict) and p.get("type") == "image"]
    drive_imgs = [p for m in messages if isinstance(m.get("content"), list)
                  for p in m["content"] if isinstance(p, dict) and p.get("type") == "image"
                  and p.get("_src") == "drive_screenshot"]
    assert len(drive_imgs) == 1 and drive_imgs[0]["data"] == "CCC"
    flat = [m.get("content") for m in messages]
    assert any(isinstance(c, str) and runner.DRIVE_OLD_SHOT_TEXT in c for c in flat)


# ── 2. 빈 응답 복구: 이미지 변환 + 복구 힌트, 원인 로그 ─────────────────
def test_empty_response_after_image_recovers_with_converted_image_and_hint(
        settings, fake_llm, monkeypatch, caplog):
    _setup(settings, fake_llm)
    _install_fake_drive(monkeypatch)
    run_id = _make_run(settings)
    fake_llm.script = [
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        "",  # 이미지 포함 요청 뒤 빈 응답
        _plan("respond", text="복구해서 마무리했어요."),
    ]
    with caplog.at_level(logging.WARNING, logger="broccoli.runner"):
        runner.execute_run(settings, run_id)
    bodies = _chat_bodies(fake_llm)
    assert len(bodies) == 3
    # 첫 빈 응답 뒤 재시도 요청에는 이미지와 복구 힌트가 포함된다
    n_before, text_before = _count_images_and_text(bodies[1])
    n_after, text_after = _count_images_and_text(bodies[2])
    assert n_before == 1 and n_after == 1
    assert "좌표 클릭 대신 단축키" in text_after
    assert "drive_keys" in text_after and "drive_type" in text_after
    # 모델 payload 이미지가 PNG↔WebP 로 변환됐다
    before_url = _image_parts(bodies[1])[0]["image_url"]["url"]
    after_url = _image_parts(bodies[2])[0]["image_url"]["url"]
    assert before_url != after_url
    # 로그에 실제 원인 진단 필드가 남는다
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "빈 응답 감지" in logs
    for key in ("finish_reason", "response_chars", "http_status"):
        assert key in logs
    st = runner.repo.get_run(connect(settings.db_path), run_id)
    assert st["status"] == "completed"


def test_empty_response_repeated_recovers_with_final_summary(
        settings, fake_llm, monkeypatch, caplog):
    _setup(settings, fake_llm)
    _install_fake_drive(monkeypatch)
    run_id = _make_run(settings)
    fake_llm.finish_reason = "length"
    fake_llm.script = [
        _plan("tool", tool="drive_screenshot", args={"max_width": 480}),
        "", "", "",
        _plan("respond", text="화면을 확인하고 실행했어요."),
    ]
    with caplog.at_level(logging.WARNING, logger="broccoli.runner"):
        runner.execute_run(settings, run_id)
    bodies = _chat_bodies(fake_llm)
    assert len(bodies) == 5
    # 첫 재시도는 원래 요청과 달라야 한다(복구 힌트·이미지 변환 추가)
    assert bodies[1] != bodies[2]
    # 이미지가 실려 있으면 두 번째 재시도도 이미지 변환으로 달라져 동일 요청을 반복하지 않는다
    if _count_images_and_text(bodies[2])[0] and _count_images_and_text(bodies[3])[0]:
        assert bodies[2] != bodies[3]
    # 마지막 최종 요약 요청에는 이미지가 없어야 한다
    n_summary, summary_text = _count_images_and_text(bodies[4])
    assert n_summary == 0 and "완료된 도구" in summary_text
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "빈 응답으로 실행 중단" not in logs
    assert "최종 요약 복구" in logs and "finish_reason" in logs
    conn = connect(settings.db_path)
    try:
        st = runner.repo.get_run(conn, run_id)
        assert st["status"] == "completed" and st["stop_reason"] is None
        msgs = repo.list_messages(conn, st["session_id"])
        assert msgs[-1]["role"] == "assistant" and "실행했어요" in msgs[-1]["content"]
    finally:
        conn.close()


def test_openai_chat_result_exposes_empty_response_diagnostics():
    res = OpenAICompatProvider._parse_completion(
        {"model": "m", "choices": [{"message": {"content": ""}, "finish_reason": "length"}]},
        "m", [{"role": "user", "content": "hi"}], status=200)
    assert res.text == ""
    assert res.finish_reason == "length"
    assert res.response_chars == 0
    assert res.http_status == 200


# ── 3. 브라우저 검색창/주소창은 Ctrl+L → 입력 → Enter 우선 ──────────────
class _FakeInputBackend:
    def __init__(self, foreground="browser"):
        self.foreground = foreground
        self.events: list[tuple] = []

    def foreground_kind(self):
        return self.foreground

    def send_keys(self, tokens, repeat=1):
        self.events.append(("keys", list(tokens), repeat))

    def type_text(self, text):
        self.events.append(("type", text))


def test_browser_search_and_address_bar_prefer_ctrl_l_flow():
    cases = [
        ("현재 브라우저 검색창에 최신 유행 음악 장르 검색해줘", "최신 유행 음악 장르"),
        ("주소창에 네이버 쳐줘", "네이버"),
        ("브라우저 주소창에 google.com 입력해줘", "google.com"),
    ]
    for phrase, expected_text in cases:
        action = freefall.parse(phrase)
        assert action is not None, phrase
        assert action["kind"] == "address_input", (phrase, action)
        assert action["guard"] == "browser"
        assert action["args"]["text"] == expected_text
        routed = freefall.dispatch(phrase, foreground="browser")
        assert routed["route"] == "local" and routed["action"]["kind"] == "address_input"
        backend = _FakeInputBackend("browser")
        out = drive.LocalExecutor(backend=backend).execute(routed["action"])
        assert out
        assert backend.events == [
            ("keys", ["ctrl", "l"], 1),
            ("type", expected_text),
            ("keys", ["enter"], 1),
        ], backend.events


def test_browser_search_requires_browser_focus_before_typing():
    routed = freefall.dispatch("현재 브라우저 검색창에 날씨 검색해줘", foreground="explorer")
    assert routed["route"] == "ai" and routed["reason"] == "guard"
    backend = _FakeInputBackend("explorer")
    action = freefall.parse("주소창에 날씨 쳐줘")
    with pytest.raises(drive.DriveGuardError):
        drive.LocalExecutor(backend=backend).execute(action)
    assert backend.events == []


def test_drive_prompt_mentions_ctrl_l_before_mouse_click():
    note = runner.DRIVE_MODE_NOTE
    assert "Ctrl+L" in note
    assert "drive_type" in note and "drive_keys" in note
    assert "마우스로 주소창을 클릭하지 말고" in note
