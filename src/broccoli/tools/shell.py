"""shell_exec — PowerShell 명령 1줄 실행(타임아웃·출력 제한·하드 블록) (§5.2 ③)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time

from .base import ToolContext, ToolError, ToolSpec, register

OUTPUT_LIMIT = 8000
HARD_BLOCK = (
    # 디스크 포맷 명령만 막는다 — PowerShell 의 Format-Table/Format-List 같은 출력 서식 cmdlet 은 통과시킨다
    r"(^|[\r\n;&|]|\s/c\s)\s*format(?:\.com)?(?:\s+[a-z]:|\s*$)", r"\bshutdown\b", r"\brestart-computer\b", r"\bstop-computer\b",
    r"\breg\s+delete\b", r"\bdiskpart\b", r"\bbcdedit\b", r"\bcipher\s+/w\b",
    r"\bnet\s+user\b", r"\btakeown\b", r"\brm\s+-rf\s+/(\s|$)", r"\bdel\s+/[sfq]",
    r"\bmkfs\b", r"\bdd\s+if=", r"\bremove-item\b[^\n]*[a-z]:\\[^\n]*-recurse", r"\bremove-item\b[^\n]*-recurse[^\n]*[a-z]:\\",
    # 별칭·cmd 변형·인코딩 실행 우회 차단
    r"\b(?:ri|rd|rmdir|erase|del)\b[^\n]*(?:-recurse|/s\b|/q\b|/f\b)",
    r"\b(?:powershell|pwsh)\b[^\n]*\s-(?:e|en|enc|encodedcommand)\b",
    r"\bfrombase64string\b",
    # v0.5.7: 파이프·연결 뒤 파괴/변조 명령, 다운로드 실행, 보안 설정·계정 권한 변경, 민감 파일 반출
    r"\|\s*(?:%\{[^}]*\b)?(?:remove-item\b|ri\b|del\b|erase\b|rd\b|rmdir\b|rm\b|clear-content\b|clc\b|move-item\b|copy-item\b|stop-service\b|reg\b|icacls\b|takeown\b|invoke-expression\b|iex\b)",
    r"\b(?:invoke-expression|iex)\b",
    r"\b(?:invoke-webrequest|iwr|invoke-restmethod|irm|start-bitstransfer|downloadstring|downloadfile|webclient)\b",
    r"\b(?:stop-service|set-service|suspend-service|sc(?:\.exe)?\s+(?:stop|delete|config)\s)",
    r"\b(?:set-mppreference|add-mppreference|set-executionpolicy|disable-netfirewallrule|netsh\s+advfirewall\s+set)\b",
    r"\b(?:reg\s+add|reg\s+import|new-itemproperty|set-itemproperty|remove-itemproperty)\b",
    r"\b(?:icacls|takeown|cacls)\b", r"\bvssadmin\b", r"\bwmic\s+shadowcopy\b", r"\bshadowcopy\s+delete\b",
    r"\b(?:set-content|add-content|out-file|new-item)\b[^\n]*[a-z]:\\(?:windows|program files|programdata)\b",
    r"\b(?:move-item|mi\b|copy-item|cpi\b)\b[^\n]*[a-z]:\\(?:windows|program files)\b",
    r"\b(?:get-content|gc\b|cat\b|type\b|copy-item|cpi\b|move-item|mi\b|copy\b|cp\b|mv\b)[^\n|;]*(?:\\\.ssh\\|/\.ssh/|\\\.aws\\|/\.aws/|\.gnupg|id_rsa|id_ed25519|vault\.dat|\\\.env\b|/\.env\b)",
)


def _norm_block_text(command: str) -> str:
    """따옴표·호출 연산자(&)·캐럿 이스케이프를 지워 난독화된 명령도 같은 패턴으로 본다."""
    low = (command or "").lower()
    return low.replace('"', "").replace("'", "").replace("&", "").replace("^", "").replace("`", "")


def hard_blocked(command: str) -> str | None:
    """절대 실행하지 않는 명령 패턴이면 그 패턴을 돌려준다(원문+난독화 제거 본 둘 다 검사)."""
    low = (command or "").lower()
    plain = _norm_block_text(command)
    for candidate in (low, plain):
        for pattern in HARD_BLOCK:
            if re.search(pattern, candidate):
                return pattern
    return None


def _decode(data: bytes) -> str:
    for enc in ("utf-8", "cp949", "mbcs"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", "replace")


def _kill_tree(proc) -> None:
    """실행 중인 명령 프로세스와 자식 프로세스까지 즉시 종료한다."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        else:
            proc.terminate()
    except Exception:  # noqa: BLE001
        pass
    try:
        proc.kill()
    except Exception:  # noqa: BLE001
        pass


def _shell_exec(args: dict, ctx: ToolContext) -> dict:
    command = str(args.get("command") or "").strip()
    if not command:
        raise ToolError("실행할 명령(command)이 비어 있습니다.")
    if hard_blocked(command):
        raise ToolError("안전상 이 명령은 실행할 수 없어요(하드 블록).", "policy")
    timeout = max(1, min(int(args.get("timeout_s") or 30), 120))
    cwd = None
    if args.get("cwd"):
        from .fs import resolve_path

        cwd = str(resolve_path(ctx, str(args["cwd"]), must_exist=True))
    else:
        # 자율 모드 자동 허용 시 상대 경로가 임의 위치(앱 설치 폴더 등)를 읽지 않도록 허용 폴더 첫 곳을 기본 cwd 로 쓴다.
        try:
            from .fs import allowed_roots
            roots = allowed_roots(ctx)
            if roots and roots[0].is_dir():
                cwd = str(roots[0])
        except Exception:  # noqa: BLE001
            cwd = None
    # v0.6.2 S1: 정책(check)을 거치지 않은 직접 호출도 민감 경로·금고 접근을 막는다(실제 cwd 기준).
    try:
        from ..core import policy as _policy
        folders = list(getattr(ctx, "allowed_folders", None) or [])
        guard = _policy.shell_sensitive_path_reason(command, cwd=cwd, allowed_folders=folders or None)
        if guard:
            raise ToolError(guard, "policy")
    except ToolError:
        raise
    except Exception:  # noqa: BLE001 — 검사 실패가 일반 명령 실행을 막지 않는다
        pass
    # v0.7.1: 동결 EXE 에는 python.exe 가 없다 — 번들 스킬 스크립트(`python "skills/…/x.py" …`)는
    # 같은 프로세스 안에서 실행한다(내장 파이썬 실행기). 일반 셸 명령은 그대로 PowerShell 로 간다.
    if getattr(sys, "frozen", False):
        try:
            from ..core import embedded_python
            data_dir = getattr(getattr(ctx, "settings", None), "data_dir", None)
            embedded = embedded_python.maybe_run(command, data_dir=data_dir, cwd=cwd, timeout=timeout)
        except Exception:  # noqa: BLE001 — 내장 실행기 실패는 다음 셸 실행으로 넘기지 않고 그대로 알린다
            embedded = None
        if embedded is not None:
            return embedded
    argv = (["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
            if os.name == "nt" else ["bash", "-lc", command])
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd)
    except OSError as exc:
        raise ToolError(f"명령을 실행하지 못했어요: {exc}", "transient") from None
    deadline = time.monotonic() + timeout
    raw_out = raw_err = b""
    while True:
        try:
            raw_out, raw_err = proc.communicate(timeout=0.1)
            break
        except subprocess.TimeoutExpired:
            cancel = False
            try:
                cancel = bool(ctx.cancel_event is not None and ctx.cancel_event.is_set())
            except Exception:  # noqa: BLE001
                cancel = False
            if not cancel and ctx.conn is not None and ctx.run_id:
                try:
                    from ..db import repo
                    row = repo.get_run(ctx.conn, ctx.run_id)
                    cancel = bool(row and row.get("cancel_requested"))
                except Exception:  # noqa: BLE001 — 취소 확인 실패가 명령 실행을 막지 않는다
                    cancel = False
            if cancel:
                _kill_tree(proc)
                try:
                    proc.communicate(timeout=1.0)
                except Exception:  # noqa: BLE001
                    pass
                raise ToolError("사용자가 중지해서 명령을 멈췄어요.", "transient") from None
            if time.monotonic() > deadline:
                proc.kill()
                proc.communicate()
                raise ToolError(f"명령이 {timeout}초 안에 끝나지 않아 멈췄어요.", "transient") from None
    stdout = _decode(raw_out or b"")
    stderr = _decode(raw_err or b"")
    return {
        "exit_code": proc.returncode,
        "stdout": stdout[:OUTPUT_LIMIT],
        "stderr": stderr[:OUTPUT_LIMIT],
        "truncated": len(stdout) > OUTPUT_LIMIT or len(stderr) > OUTPUT_LIMIT,
    }


def _register() -> None:
    register(ToolSpec(
        name="shell_exec",
        description="파일 목록·검색·내용 읽기는 fs_list·fs_search·fs_read 를 먼저 쓰고, shell_exec 는 그것으로 안 되는 일(실행·빌드·설치 확인·시스템 조회)에만 쓴다. "
                    "PowerShell 명령을 1줄 실행하고 출력(stdout·stderr·exit_code)을 돌려준다. "
                    "승인 카드가 뜨며(자율 모드에서는 허용 접두어 명령과 읽기 전용 접두어의 파이프 체인만 자동 실행), 파괴적 명령은 하드 블록된다.",
        input_schema={"type": "object", "properties": {
            "command": {"type": "string", "minLength": 1, "maxLength": 500},
            "timeout_s": {"type": "integer", "minimum": 1, "maximum": 120},
            "cwd": {"type": "string", "maxLength": 500},
        }, "required": ["command"]},
        side_effect="shell", handler=_shell_exec, idempotent=False,
        summarize=lambda a: f"터미널 명령 실행: {str(a.get('command') or '')[:100]}",
    ))


_register()
