"""v0.8.4 Drive 스크린샷 WebP 전송 · PNG 폴백 · 좌표 역변환 · 원본 PNG 재시도 테스트."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from broccoli.core import drive
from broccoli.db.connection import connect
from broccoli.llm import registry
from broccoli.tools import ToolContext, ToolError
from broccoli.tools import drive as drive_tools


class FakeBackend:
    def __init__(self, rect=(0, 0, 2560, 1440)):
        self.calls = []
        self._rect = rect

    def send_keys(self, tokens, repeat=1):
        self.calls.append(("keys", list(tokens), repeat))

    def type_text(self, text):
        self.calls.append(("type", text))

    def mouse_move(self, x, y):
        self.calls.append(("move", x, y))

    def mouse_click(self, button="left", double=False, x=None, y=None):
        self.calls.append(("click", button, double, x, y))

    def mouse_wheel(self, notches):
        self.calls.append(("wheel", notches))

    def mouse_drag(self, x1, y1, x2, y2, button="left"):
        self.calls.append(("drag", x1, y1, x2, y2, button))

    def screen_rect(self):
        return self._rect


class Clock:
    def __init__(self):
        self.t = 10.0

    def __call__(self):
        return self.t


class Capture:
    def __init__(self, size=(640, 400)):
        self.size = size
        self.calls = 0
        self.color = (240, 240, 240)

    def __call__(self, target="screen"):
        self.calls += 1
        return Image.new("RGB", self.size, self.color)


def _rich_image(size=(1280, 720)):
    """실제 화면처럼 잔디·노이즈·글자 형태가 섞인 이미지(PNG 보다 WebP 가 작아지는 조건)."""
    noisy = Image.effect_noise(size, 42).convert("RGB")
    img = Image.blend(Image.new("RGB", size, (250, 250, 250)), noisy, 0.16)
    d = ImageDraw.Draw(img)
    for i in range(0, size[1], 24):
        d.rectangle([0, i, size[0] // 3, i + 10], fill=(40 + (i * 3) % 180, 80, 200 - (i % 120)))
    for i in range(0, size[0], 37):
        d.line([(i, 0), (i + 200, size[1])], fill=(10, 10, 10), width=2)
    return img


def test_supports_webp_capability_by_provider():
    for pid in ("openai", "gemini", "anthropic"):
        assert registry.supports_webp(pid, "model-x") is True
    for pid in ("custom", "local", "opengateway", "", None):
        assert registry.supports_webp(pid, "model-x") is False
    assert registry.supports_webp("openai", "") is False


def test_default_screenshot_is_webp_and_smaller_than_png():
    img = _rich_image()
    ctl = drive.DriveController(backend=FakeBackend(rect=(0, 0, 1280, 720)),
                                capture=lambda t: img, now_fn=Clock())
    ctl.start_drive_run()
    webp = ctl.take_screenshot("screen", max_width=960)
    assert webp["format"] == "webp" and webp["mime"] == "image/webp"
    assert webp["image"][:4] == b"RIFF" and webp["image"][8:12] == b"WEBP"
    assert webp["width"] == 960 and webp["height"] == 540
    # 같은 화면을 PNG 로 강제 비교
    ctl2 = drive.DriveController(backend=FakeBackend(rect=(0, 0, 1280, 720)),
                                 capture=lambda t: img, now_fn=Clock())
    ctl2.start_drive_run()
    png = ctl2.take_screenshot("screen", max_width=960, allow_webp=False)
    assert png["format"] == "png" and png["mime"] == "image/png"
    assert png["image"][:8] == b"\x89PNG\r\n\x1a\n"
    assert len(webp["image"]) < len(png["image"])


def test_format_png_forces_original_resolution_png():
    capture = Capture((2560, 1440))
    ctl = drive.DriveController(backend=FakeBackend(rect=(0, 0, 2560, 1440)),
                                capture=capture, now_fn=Clock())
    ctl.start_drive_run()
    shot = ctl.take_screenshot("screen", max_width=800, fmt="png")
    assert shot["format"] == "png" and shot["full_resolution"] is True
    assert shot["width"] == 2560 and shot["height"] == 1440
    assert shot["image"][:8] == b"\x89PNG\r\n\x1a\n"


def test_downscaled_screenshot_click_maps_back_to_screen_coordinates():
    backend = FakeBackend(rect=(100, 50, 2560, 1440))
    ctl = drive.DriveController(backend=backend, capture=Capture((2560, 1440)),
                                now_fn=Clock(), screen_size_fn=backend.screen_rect)
    ctl.start_drive_run()
    shot = ctl.take_screenshot("screen", max_width=1600)
    assert shot["width"] == 1600 and shot["height"] == 900
    assert shot["coord"] == {"orig_w": 2560, "orig_h": 1440, "out_w": 1600, "out_h": 900,
                             "origin_x": 100, "origin_y": 50}
    # 이미지 좌표 (400, 225) -> 화면 100+400*1.6=740, 50+225*1.6=410
    assert ctl.mouse_action("click", x=400, y=225) == "클릭했습니다"
    assert ("click", "left", False, 740, 410) in backend.calls


def test_drag_maps_both_points_and_rejects_out_of_image_bounds():
    backend = FakeBackend(rect=(0, 0, 2560, 1440))
    ctl = drive.DriveController(backend=backend, capture=Capture((2560, 1440)),
                                now_fn=Clock(), screen_size_fn=backend.screen_rect)
    ctl.start_drive_run()
    ctl.take_screenshot("screen", max_width=1600)
    assert ctl.mouse_action("drag", x=0, y=0, to_x=800, to_y=450) == "끌었습니다"
    assert ("drag", 0, 0, 1280, 720, "left") in backend.calls

    ctl.take_screenshot("screen", max_width=1600)
    with pytest.raises(drive.DriveGuardError) as e:
        ctl.mouse_action("click", x=1600, y=10)
    assert e.value.kind == "args" and "format='png'" in e.value.message


def test_window_capture_origin_maps_click_with_window_offset(monkeypatch):
    monkeypatch.setattr(drive.win_input, "foreground_rect", lambda: (200, 100, 640, 400))
    backend = FakeBackend(rect=(0, 0, 1920, 1080))
    ctl = drive.DriveController(backend=backend, capture=Capture((640, 400)),
                                now_fn=Clock(), screen_size_fn=backend.screen_rect)
    ctl.start_drive_run()
    shot = ctl.take_screenshot("window", max_width=320)
    assert shot["width"] == 320 and shot["height"] == 200
    assert shot["coord"]["origin_x"] == 200 and shot["coord"]["origin_y"] == 100
    assert ctl.mouse_action("click", x=160, y=100) == "클릭했습니다"
    assert ("click", "left", False, 520, 300) in backend.calls


def test_failure_streak_switches_to_original_png_and_resets_on_change():
    clock = Clock()
    cap = Capture((1280, 720))
    backend = FakeBackend(rect=(0, 0, 1280, 720))
    ctl = drive.DriveController(backend=backend, capture=cap, now_fn=clock,
                                screen_size_fn=backend.screen_rect)
    ctl.start_drive_run()
    first = ctl.take_screenshot("screen", max_width=640)
    assert first["format"] == "webp" and first["failure_streak"] == 0
    # 조작했는데 화면이 그대로 → 1회
    ctl.mouse_action("click", x=10, y=10)
    second = ctl.take_screenshot("screen", max_width=640)
    assert second["format"] == "webp" and second["failure_streak"] == 1
    # 또 조작했는데 그대로 → 2회 → 원본 PNG 자동 전환
    ctl.mouse_action("click", x=20, y=20)
    third = ctl.take_screenshot("screen", max_width=640, allow_webp=True)
    assert third["failure_streak"] == 2
    assert third["format"] == "png" and third["full_resolution"] is True
    assert third["width"] == 1280 and third["height"] == 720
    # 화면이 바뀌면 누적 초기화 + 다시 WebP
    cap.color = (10, 20, 30)
    fourth = ctl.take_screenshot("screen", max_width=640, allow_webp=True)
    assert fourth["failure_streak"] == 0 and fourth["format"] == "webp"
    # 바뀐 화면에서 조작 후 또 바뀌면 실패 누적도 계속 0
    ctl.mouse_action("click", x=30, y=30)
    cap.color = (180, 30, 30)
    fifth = ctl.take_screenshot("screen", max_width=640, allow_webp=True)
    assert fifth["failure_streak"] == 0 and fifth["format"] == "webp"


def test_drive_tool_webp_model_fallback_and_attachment(settings, monkeypatch):
    ctl = drive.DriveController(backend=FakeBackend(rect=(0, 0, 640, 400)),
                                capture=Capture((640, 400)), now_fn=Clock(),
                                screen_size_fn=lambda: (0, 0, 640, 400))
    ctl.start_drive_run()
    monkeypatch.setattr(drive, "controller_for", lambda _s: ctl)
    conn = connect(settings.db_path)
    try:
        ctx_web = ToolContext(settings=settings, conn=conn, provider="openai", model="gpt-4o")
        out = drive_tools._drive_screenshot({"max_width": 480}, ctx_web)
        assert out["format"] == "webp" and out["mime"] == "image/webp"
        assert out["width"] == 480 and out["original_width"] == 640
        assert "좌표는 이 스크린샷 픽셀 기준" in out["note"]
        att_path = Path(out["image_path"])
        assert att_path.is_file() and att_path.suffix == ".webp"
    finally:
        conn.close()

    ctl2 = drive.DriveController(backend=FakeBackend(rect=(0, 0, 640, 400)),
                                 capture=Capture((640, 400)), now_fn=Clock(),
                                 screen_size_fn=lambda: (0, 0, 640, 400))
    ctl2.start_drive_run()
    monkeypatch.setattr(drive, "controller_for", lambda _s: ctl2)
    ctx_png = ToolContext(settings=settings, conn=None, provider="custom", model="local-model")
    out2 = drive_tools._drive_screenshot({"max_width": 480}, ctx_png)
    assert out2["format"] == "png" and out2["mime"] == "image/png"
    assert "PNG로 보냈어요" in out2["note"]

    ctl3 = drive.DriveController(backend=FakeBackend(rect=(0, 0, 640, 400)),
                                 capture=Capture((640, 400)), now_fn=Clock(),
                                 screen_size_fn=lambda: (0, 0, 640, 400))
    ctl3.start_drive_run()
    monkeypatch.setattr(drive, "controller_for", lambda _s: ctl3)
    out3 = drive_tools._drive_screenshot({"max_width": 480, "format": "png"}, ctx_png)
    assert out3["format"] == "png" and out3["full_resolution"] is True
    assert out3["width"] == 640 and "원본 해상도 PNG" in out3["note"]


def test_drive_mouse_out_of_bounds_tool_error_mentions_png_retry(monkeypatch, tmp_path):
    ctl = drive.DriveController(backend=FakeBackend(rect=(0, 0, 640, 400)),
                                capture=Capture((640, 400)), now_fn=Clock(),
                                screen_size_fn=lambda: (0, 0, 640, 400))
    ctl.start_drive_run()
    monkeypatch.setattr(drive, "controller_for", lambda _s: ctl)
    ctx = ToolContext(settings=SimpleNamespace(data_dir=str(tmp_path)), conn=None)
    drive_tools._drive_screenshot({"max_width": 480}, ctx)
    with pytest.raises(ToolError) as e:
        drive_tools._drive_mouse({"action": "click", "x": 480, "y": 10}, ctx)
    assert "format='png'" in e.value.message
