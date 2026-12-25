"""화면 조작(Drive) 도구 5종 — 실제 마우스·키보드로 눈에 보이게 조작한다.

- drive_screenshot: 화면을 캡처해 모델에게 이미지로 넘긴다(전송 중 말풍선 배지).
- drive_mouse / drive_keys / drive_type: 가장 최근 스크린샷 직후 1회만 허용.
- drive_wait: 잠깐 기다린다.
안전장치(사용자 입력 일시정지·Esc 2회 정지)는 core/drive.py 가 들고 있다.
"""

from __future__ import annotations

from ..core import attachments, drive
from ..db import repo
from ..llm import registry
from .base import ToolContext, ToolError, ToolSpec, register

TOOL_NAMES = ("drive_screenshot", "drive_mouse", "drive_keys", "drive_type", "drive_wait")
READ_TOOL_NAMES = ("drive_screenshot", "drive_wait")
ACTION_TOOL_NAMES = ("drive_mouse", "drive_keys", "drive_type")


def _ensure_enabled(ctx: ToolContext) -> None:
    conn = getattr(ctx, "conn", None)
    if conn is None:
        return
    try:
        if not bool(repo.get_setting(conn, "drive.enabled", True)):
            raise ToolError("설정에서 화면 조작이 꺼져 있어요. 설정 › 음성에서 켤 수 있어요.", "policy")
    except ToolError:
        raise
    except Exception:  # noqa: BLE001
        return


def _ctl(ctx: ToolContext) -> drive.DriveController:
    return drive.controller_for(getattr(ctx, "settings", None))


def _guard(exc: drive.DriveGuardError) -> ToolError:
    kind = exc.kind
    if kind in ("paused", "stopped", "shot", "changed"):
        return ToolError(exc.message, "policy")
    return ToolError(exc.message, "permanent")


def _screenshot_model(ctx: ToolContext) -> tuple[str, str]:
    """이번 실행에 쓰는 공급자/모델(Drive WebP 지원 판별용). ToolContext 우선, 없으면 설정의 1순위 모델."""
    provider = str(getattr(ctx, "provider", "") or "")
    model = str(getattr(ctx, "model", "") or "")
    if (not provider or not model) and getattr(ctx, "conn", None) is not None:
        try:
            target = registry.default_target(ctx.conn) or {}
            provider = provider or str(target.get("provider") or "")
            model = model or str(target.get("model") or "")
        except Exception:  # noqa: BLE001
            pass
    return provider, model


def _drive_screenshot(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    ctl = _ctl(ctx)
    target = str(args.get("target") or "screen")
    try:
        max_width = int(args.get("max_width") or 1600)
    except (TypeError, ValueError):
        max_width = 1600
    max_width = max(480, min(max_width, 2560))
    fmt = str(args.get("format") or "auto").strip().lower()
    if fmt not in drive.IMAGE_FORMATS:
        fmt = "auto"
    provider, model = _screenshot_model(ctx)
    allow_webp = registry.supports_webp(provider, model)
    try:
        shot = ctl.take_screenshot(target=target, max_width=max_width, fmt=fmt, allow_webp=allow_webp)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"화면을 캡처하지 못했어요: {exc}", "transient") from None
    if shot.get("unchanged"):
        return {"ok": True, "unchanged": True, "target": shot["target"],
                "width": shot["width"], "height": shot["height"],
                "format": shot.get("format") or "png", "caption": "화면 그대로",
                "note": "방금 본 화면과 같아요. 화면을 다시 찍지 않아도 바로 조작할 수 있어요."}
    image = shot.get("image") or shot.get("png") or b""
    out_fmt = shot.get("format") or "png"
    mime = shot.get("mime") or ("image/webp" if out_fmt == "webp" else "image/png")
    note = "이 화면을 본 직후 한 번만 클릭·입력할 수 있어요. 조작 뒤에는 다시 캡처하세요. 좌표는 이 스크린샷 픽셀 기준이며 서버가 원본 화면 좌표로 변환합니다."
    if fmt == "png":
        note += " 정밀 재시도를 위해 원본 해상도 PNG로 보냈어요."
    elif fmt == "auto" and shot.get("full_resolution"):
        note += " 연속으로 화면이 바뀌지 않아 원본 PNG로 다시 보냈어요."
    elif fmt == "auto" and not allow_webp:
        note += " 지금 모델은 WebP를 지원하지 않아 PNG로 보냈어요."
    out = {"kind": "image", "image_path": "", "target": shot["target"],
           "width": shot["width"], "height": shot["height"], "bytes": len(image),
           "format": out_fmt, "mime": mime,
           "original_width": int(shot.get("original_width") or shot["width"]),
           "original_height": int(shot.get("original_height") or shot["height"]),
           "full_resolution": bool(shot.get("full_resolution")),
           "caption": "화면 캡처", "badge": True, "note": note}
    rect = None
    try:
        rect = ctl.screen_size_fn() if ctl.screen_size_fn else None
    except Exception:  # noqa: BLE001
        rect = None
    if rect:
        out["screen"] = {"left": int(rect[0]), "top": int(rect[1]), "width": int(rect[2]), "height": int(rect[3])}
    if getattr(ctx, "conn", None) is not None and getattr(ctx, "settings", None) is not None:
        try:
            fname = "화면 캡처.webp" if out_fmt == "webp" else "화면 캡처.png"
            att = attachments.save_upload(ctx.settings, ctx.conn, image, fname)
            att_id = str(att.get("id") or "")
            path = attachments.file_path(ctx.settings, att)
            out["att_id"] = att_id
            out["image_path"] = str(path or "")
            out["att_url"] = f"/api/attachments/{att_id}"
            if getattr(ctx, "run_id", ""):
                try:
                    repo.add_event(ctx.conn, ctx.run_id, "drive_shot",
                                   {"att_id": att_id, "width": shot["width"], "height": shot["height"],
                                    "format": out_fmt})
                except Exception:  # noqa: BLE001
                    pass
        except Exception as exc:  # noqa: BLE001
            raise ToolError(f"화면을 저장하지 못했어요: {exc}", "permanent") from None
    return out


def _drive_mouse(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    ctl = _ctl(ctx)
    action = str(args.get("action") or "click").lower()
    if action in ("click", "double", "right") and (args.get("x") is None or args.get("y") is None):
        raise ToolError("클릭할 x, y 좌표가 필요해요. 화면 캡처에서 위치를 확인하세요.", "permanent")
    if action == "drag" and (args.get("to_x") is None or args.get("to_y") is None):
        raise ToolError("끌 도착 좌표 to_x, to_y 가 필요해요.", "permanent")
    try:
        msg = ctl.mouse_action(action, x=args.get("x"), y=args.get("y"),
                               to_x=args.get("to_x"), to_y=args.get("to_y"),
                               button=str(args.get("button") or "left"),
                               amount=args.get("amount"))
    except drive.DriveGuardError as exc:
        raise _guard(exc) from None
    return {"ok": True, "result": msg, "action": action,
            "note": "다음 조작 전에 drive_screenshot 으로 화면을 다시 캡처하세요."}


def _drive_keys(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    ctl = _ctl(ctx)
    keys = str(args.get("keys") or "").strip()
    if not keys:
        raise ToolError("눌러야 할 키 조합(keys)이 비어 있어요. 예: ctrl+s, enter", "permanent")
    try:
        msg = ctl.press_keys(keys, repeat=args.get("repeat") or 1)
    except drive.DriveGuardError as exc:
        raise _guard(exc) from None
    return {"ok": True, "result": msg, "note": "다음 조작 전에 drive_screenshot 으로 화면을 다시 캡처하세요."}


def _drive_type(args: dict, ctx: ToolContext) -> dict:
    _ensure_enabled(ctx)
    ctl = _ctl(ctx)
    text = str(args.get("text") if args.get("text") is not None else "")
    if not text:
        raise ToolError("입력할 글자(text)가 비어 있어요.", "permanent")
    try:
        msg = ctl.type_text(text)
    except drive.DriveGuardError as exc:
        raise _guard(exc) from None
    return {"ok": True, "result": msg, "note": "다음 조작 전에 drive_screenshot 으로 화면을 다시 캡처하세요."}


def _drive_wait(args: dict, ctx: ToolContext) -> dict:
    ctl = _ctl(ctx)
    try:
        msg = ctl.wait(args.get("ms") or 0)
    except drive.DriveGuardError as exc:
        raise _guard(exc) from None
    return {"ok": True, "result": msg}


def register_tools() -> None:
    register(ToolSpec(
        name="drive_screenshot",
        description="지금 PC 화면을 캡처해 모델이 직접 본다. 화면 좌표(screen)와 이미지가 함께 온다. "
                    "기본은 용량을 줄인 WebP이며 모델이 지원하지 않으면 PNG로 자동 전환된다. "
                    "이 직후 한 번만 drive_mouse(클릭)·drive_keys·drive_type 을 실행할 수 있고, "
                    "다음 조작 전에는 반드시 다시 캡처한다. 좌표는 이 스크린샷 픽셀 기준이며 서버가 원본 화면 좌표로 변환한다. "
                    "정밀 클릭이 필요하거나 연속 실패하면 format='png'로 원본 해상도 PNG를 요청한다. "
                    "화면이 모델로 가는 동안 말풍선에 표시가 뜬다.",
        input_schema={"type": "object", "properties": {
            "target": {"type": "string", "enum": ["screen", "window"]},
            "max_width": {"type": "integer", "minimum": 480, "maximum": 2560},
            "format": {"type": "string", "enum": ["auto", "webp", "png"]},
        }, "required": []},
        side_effect="read", handler=_drive_screenshot,
        summarize=lambda a: "화면 캡처" + (" (앞 창)" if a.get("target") == "window" else ""),
    ))
    register(ToolSpec(
        name="drive_mouse",
        description="화면에서 마우스를 실제로 움직이거나 클릭·스크롤·끌기 한다. "
                    "action=move 는 캡처 없이 가능하고, click/double/right/drag/scroll 은 "
                    "가장 최근 drive_screenshot 직후에만 1회 실행할 수 있다(오래됐거나 화면이 바뀌면 다시 캡처). "
                    "좌표는 drive_screenshot 이 준 화면 좌표계(픽셀)다.",
        input_schema={"type": "object", "properties": {
            "action": {"type": "string", "enum": ["move", "click", "double", "right", "drag", "scroll"]},
            "x": {"type": "integer"}, "y": {"type": "integer"},
            "to_x": {"type": "integer"}, "to_y": {"type": "integer"},
            "button": {"type": "string", "enum": ["left", "right", "middle"]},
            "amount": {"type": "integer", "minimum": -30, "maximum": 30},
        }, "required": ["action"]},
        side_effect="write", handler=_drive_mouse, idempotent=False,
        summarize=lambda a: f"화면 마우스 {a.get('action') or 'click'}"
                            + (f" ({a.get('x')}, {a.get('y')})" if a.get("x") is not None else ""),
    ))
    register(ToolSpec(
        name="drive_keys",
        description="키 조합을 실제 키보드로 누른다(예: 'ctrl+s', 'enter', 'alt+left', 'win+r'). "
                    "가장 최근 drive_screenshot 직후에만 1회 실행할 수 있다. Win+L(화면 잠금)은 거부된다. "
                    "Win+R(실행 창)은 앱 실행의 직접 수단이 없을 때만 보조로 써야 한다.",
        input_schema={"type": "object", "properties": {
            "keys": {"type": "string", "maxLength": 60},
            "repeat": {"type": "integer", "minimum": 1, "maximum": 10},
        }, "required": ["keys"]},
        side_effect="write", handler=_drive_keys, idempotent=False,
        summarize=lambda a: f"화면 키 입력: {str(a.get('keys') or '')[:40]}",
    ))
    register(ToolSpec(
        name="drive_type",
        description="글자를 실제 키보드로 입력한다(한글 포함, 최대 2000자). "
                    "가장 최근 drive_screenshot 직후에만 1회 실행할 수 있다. 비밀번호는 입력하지 않는다.",
        input_schema={"type": "object", "properties": {
            "text": {"type": "string", "maxLength": 2000},
        }, "required": ["text"]},
        side_effect="write", handler=_drive_type, idempotent=False,
        summarize=lambda a: f"화면에 {len(str(a.get('text') or ''))}자 입력",
    ))
    register(ToolSpec(
        name="drive_wait",
        description="화면이 바뀔 시간을 잠깐 기다린다(0~5000ms). 기다린 뒤에는 화면을 다시 캡처한다.",
        input_schema={"type": "object", "properties": {
            "ms": {"type": "integer", "minimum": 0, "maximum": 5000},
        }, "required": ["ms"]},
        side_effect="read", handler=_drive_wait,
        summarize=lambda a: f"{a.get('ms') or 0}ms 대기",
    ))


register_tools()

__all__ = ["TOOL_NAMES", "READ_TOOL_NAMES", "ACTION_TOOL_NAMES", "register_tools"]
