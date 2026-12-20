"""성격(SOUL.md) — 읽기·쓰기·프리셋 적용 (§4.5, 부록 A)."""

from __future__ import annotations

from pathlib import Path

from ..db import repo
from .prompts import DEFAULT_PRESET, PRESET_ORDER, SOUL_PRESETS, SOUL_WARN_CHARS


class SoulError(Exception):
    """SOUL 조작 오류(사용자에게 보여 줄 한국어 메시지)."""


def soul_path(settings) -> Path:
    return Path(settings.data_dir) / "SOUL.md"


def ensure_soul(settings) -> str:
    """SOUL.md 가 없으면 기본 프리셋으로 만든다(첫 실행)."""
    path = soul_path(settings)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SOUL_PRESETS[DEFAULT_PRESET]["content"], encoding="utf-8")
    return path.read_text(encoding="utf-8")


def read_soul(settings) -> str:
    return ensure_soul(settings)


def write_soul(settings, text: str) -> dict:
    if not isinstance(text, str):
        raise SoulError("SOUL.md 내용은 문자열이어야 합니다.")
    if len(text) > 20_000:
        raise SoulError("SOUL.md 가 너무 깁니다(최대 20,000자). 짧게 줄여 주세요.")
    path = soul_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return {"ok": True, "chars": len(text), "warn": len(text) > SOUL_WARN_CHARS, "warn_chars": SOUL_WARN_CHARS}


def _current_preset(conn) -> str:
    preset = repo.get_setting(conn, "soul_preset", DEFAULT_PRESET)
    return preset if preset in SOUL_PRESETS else DEFAULT_PRESET


def apply_preset(settings, conn, preset_id: str, *, overwrite: bool = False) -> dict:
    """프리셋 원문으로 SOUL.md 를 덮어쓴다. 사용자가 고쳐 둔 내용이 다르면 overwrite=True 없이는 확인만 돌려준다."""
    if preset_id not in SOUL_PRESETS or preset_id not in PRESET_ORDER:
        raise SoulError(f"알 수 없는 성격 프리셋입니다: {preset_id}")
    content = SOUL_PRESETS[preset_id]["content"]
    path = soul_path(settings)
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    if current.strip() and current.strip() != content.strip() and not overwrite:
        return {"ok": False, "needs_confirm": True, "preset": preset_id, "current_preset": _current_preset(conn)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    repo.set_setting(conn, "soul_preset", preset_id)
    return {"ok": True, "needs_confirm": False, "preset": preset_id, "content": content,
            "chars": len(content), "warn": len(content) > SOUL_WARN_CHARS}


def reset_to_current_preset(settings, conn) -> dict:
    """[기본값으로 되돌리기] — 지금 고른 프리셋 원문 복원."""
    return apply_preset(settings, conn, _current_preset(conn), overwrite=True)


def soul_state(settings, conn) -> dict:
    content = read_soul(settings)
    preset = _current_preset(conn)
    preset_text = SOUL_PRESETS[preset]["content"]
    return {
        "content": content, "chars": len(content), "warn": len(content) > SOUL_WARN_CHARS,
        "warn_chars": SOUL_WARN_CHARS, "preset": preset, "default_preset": DEFAULT_PRESET,
        "modified": content.strip() != preset_text.strip(), "presets": [
            {"id": key, "label": SOUL_PRESETS[key]["label"], "description": SOUL_PRESETS[key]["description"]}
            for key in PRESET_ORDER
        ],
    }


__all__ = ["SoulError", "soul_path", "ensure_soul", "read_soul", "write_soul", "apply_preset",
           "reset_to_current_preset", "soul_state"]
