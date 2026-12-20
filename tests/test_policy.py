"""권한 정책(policy.py) — 읽기/쓰기/삭제/터미널 × 승인 모드 3종."""

from __future__ import annotations

from pathlib import Path

from broccoli.core import policy


def test_read_tools_always_allowed_in_every_mode():
    for mode in policy.APPROVAL_MODES:
        for tool in ("fs_list", "fs_read", "fs_search", "web_search", "fetch_url"):
            assert policy.check(tool, {}, mode=mode)[0] == policy.VERDICT_ALLOW, (mode, tool)


def test_write_shell_delete_need_approval_in_default_mode():
    assert policy.check("fs_write", {"path": "a"}, mode="approve")[0] == "needs_approval"
    assert policy.check("shell_exec", {"command": "Get-Date"}, mode="approve")[0] == "needs_approval"
    assert policy.check("fs_delete", {"path": "a"}, mode="approve")[0] == "needs_approval"


def test_readonly_mode_denies_write_delete_shell():
    for tool, args in (("fs_write", {"path": "a"}), ("fs_delete", {"path": "a"}), ("shell_exec", {"command": "Get-Date"})):
        verdict, reason = policy.check(tool, args, mode="readonly")
        assert verdict == policy.VERDICT_DENY and "읽기 전용" in reason


def test_autonomy_allows_write_but_delete_still_needs_approval():
    assert policy.check("fs_write", {"path": "a"}, mode="autonomy")[0] == policy.VERDICT_ALLOW
    verdict, reason = policy.check("fs_delete", {"path": "a"}, mode="autonomy")
    assert verdict == policy.VERDICT_APPROVAL and "삭제" in reason


def test_autonomy_shell_only_for_plain_allowed_prefixes():
    assert policy.check("shell_exec", {"command": "Get-Date"}, mode="autonomy")[0] == policy.VERDICT_ALLOW
    home = str(Path.home())
    assert policy.check("shell_exec", {"command": f"dir {home}"}, mode="autonomy")[0] == policy.VERDICT_ALLOW
    # 허용 폴더 밖 절대경로 읽기는 자율 모드에서도 승인 카드로
    assert policy.check("shell_exec", {"command": "dir C:\\Users"}, mode="autonomy")[0] == policy.VERDICT_APPROVAL
    assert policy.check("shell_exec", {"command": "Get-Content C:\\Windows\\win.ini"}, mode="autonomy")[0] == policy.VERDICT_APPROVAL
    assert policy.check("shell_exec", {"command": "Remove-Item x"}, mode="autonomy")[0] == policy.VERDICT_APPROVAL
    for chained in ("Get-Date; Remove-Item x", "Get-Date && whoami", "Get-Date | Out-File x", "echo $(whoami)", "Get-Date > out.txt"):
        assert policy.check("shell_exec", {"command": chained}, mode="autonomy")[0] == policy.VERDICT_APPROVAL, chained


def test_unknown_tool_denied_and_custom_prefixes():
    verdict, reason = policy.check("mystery", {}, mode="approve")
    assert verdict == policy.VERDICT_DENY and "mystery" in reason
    assert policy.check("shell_exec", {"command": "mycmd --ok"}, mode="autonomy", shell_prefixes=["mycmd"])[0] == policy.VERDICT_ALLOW
    assert policy.check("shell_exec", {"command": "   "}, mode="autonomy")[0] == policy.VERDICT_APPROVAL
