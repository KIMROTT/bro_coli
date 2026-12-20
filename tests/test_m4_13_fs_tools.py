"""M4-13: 디스크 용량·대용량 파일 내장 읽기 도구(fs_disk_usage · fs_large_files) — 셸/승인 카드 없이 처리."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import policy, prompts
from broccoli.tools import ToolContext, ToolError, get_tool, validate_args


def _ctx(tmp_path: Path, roots: list[Path]) -> ToolContext:
    settings = Settings(data_dir=tmp_path / "data", token="t")
    return ToolContext(settings=settings, conn=None, allowed_folders=[str(r) for r in roots])


def test_disk_usage_tool_reports_real_numbers_without_shell(tmp_path: Path):
    work = tmp_path / "work"; work.mkdir()
    ctx = _ctx(tmp_path, [work])
    spec = get_tool("fs_disk_usage")
    assert spec is not None and spec.side_effect == "read"
    assert validate_args(spec, {}) == []
    assert validate_args(spec, {"path": str(work)}) == []
    assert validate_args(spec, {"path": 123})  # 타입 검증
    out = spec.handler({}, ctx)
    assert out["total_bytes"] > 0 and out["free_bytes"] >= 0 and out["used_bytes"] >= 0
    assert 0.0 <= out["free_percent"] <= 100.0
    assert out["total_bytes"] == out["used_bytes"] + out["free_bytes"]
    assert out["total_human"].endswith(("B", "KB", "MB", "GB", "TB"))
    assert out["drive"]
    # path 생략 = 허용 폴더의 드라이브; 드라이브 루트 직접 조회도 허용
    if os.name == "nt":
        drive = Path(work).anchor
        direct = spec.handler({"path": drive}, ctx)
        assert direct["total_bytes"] > 0
        assert direct["drive"].upper().startswith(drive[:2].upper())
    # 허용 폴더 밖의 일반 경로는 거부
    outside = tmp_path / "outside"; outside.mkdir()
    other = _ctx(tmp_path, [work])
    with pytest.raises(ToolError) as excinfo:
        spec.handler({"path": str(outside)}, other)
    assert excinfo.value.error_class == "policy"
    assert "디스크" in spec.summarize({})


def test_large_files_tool_finds_top_files_recursively_and_skips_ignored_dirs(tmp_path: Path):
    work = tmp_path / "work"; work.mkdir()
    (work / "sub").mkdir()
    (work / ".git").mkdir()
    (work / "skip.txt").write_bytes(b"x" * 1024)
    (work / "a.bin").write_bytes(b"a" * (3 * 1024 * 1024))
    (work / "sub" / "b.bin").write_bytes(b"b" * (2 * 1024 * 1024))
    (work / "sub" / "c.bin").write_bytes(b"c" * (1 * 1024 * 1024))
    (work / ".git" / "huge.bin").write_bytes(b"g" * (10 * 1024 * 1024))
    ctx = _ctx(tmp_path, [work])
    spec = get_tool("fs_large_files")
    assert spec is not None and spec.side_effect == "read"
    assert validate_args(spec, {}) == []
    assert validate_args(spec, {"min_size_mb": 0.5, "limit": 2}) == []
    assert validate_args(spec, {"limit": 100})
    out = spec.handler({"path": str(work), "min_size_mb": 0.5, "limit": 2}, ctx)
    assert out["root"] == str(work.resolve())
    assert out["matched_count"] == 3 and out["count"] == 2 and out["truncated"] is True
    assert [Path(x["path"]).name for x in out["files"]] == ["a.bin", "b.bin"]
    assert out["files"][0]["size"] >= out["files"][1]["size"]
    assert out["files"][0]["size_mb"] == 3.0 and out["files"][0]["size_human"].endswith("MB")
    assert out["files"][1]["modified_at"]
    assert all(".git" not in Path(x["path"]).parts for x in out["files"])
    assert out["scanned_files"] >= 4 and out["scan_capped"] is False
    # 기본값: 10MB 이상, limit 15 → 위 큰 파일 없음(작은 파일)
    small = spec.handler({"path": str(work)}, ctx)
    assert small["matched_count"] == 0 and small["files"] == [] and small["min_size_mb"] == 10.0
    # 허용 폴더 밖 거부
    outside = tmp_path / "outside"; outside.mkdir()
    with pytest.raises(ToolError) as excinfo:
        spec.handler({"path": str(outside)}, ctx)
    assert excinfo.value.error_class == "policy"
    assert "큰 파일" in spec.summarize({})


def test_new_fs_tools_are_auto_allowed_and_prompts_prefer_them(tmp_path: Path):
    work = tmp_path / "work"; work.mkdir()
    ctx = _ctx(tmp_path, [work])
    for name in ("fs_disk_usage", "fs_large_files"):
        assert policy.check(name, {}, mode="approve")[0] == policy.VERDICT_ALLOW
        assert name in policy.READ_TOOLS
    text = prompts.build_system_prompt(goal="디스크 남은 용량과 큰 파일 확인", guidance=frozenset(prompts.GUIDANCE_ORDER))
    for needle in ("fs_disk_usage", "fs_large_files", "PowerShell/Get-ChildItem", "승인 카드"):
        assert needle in text, needle
