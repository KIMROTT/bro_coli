"""권한 정책 — 도구 이름과 설정만으로 '허용 / 승인 필요 / 금지' 를 정한다(§5.4).

- 등급은 코드(이 표)가 정하고 모델은 바꿀 수 없다.
- approval_mode: "approve"(기본, 쓰기·터미널은 승인 카드) / "autonomy"(자율 모드) / "readonly"(읽기 전용)
- 삭제(fs_delete)는 자율 모드에서도 항상 승인. 읽기 도구는 항상 허용.
- 세션 허용(allow_for_session, M2-4D): 승인 모드에서 fs_write(같은 부모 폴더)·http_request 쓰기(같은 호스트+메서드)만
  '이번 대화 동안' 카드 없이 허용한다. 프로세스 메모리에만 두므로 앱을 다시 켜면 사라지고,
  삭제(fs_delete)·셸(shell_exec)은 이 옵션을 주지 않는다(항상 승인).
"""

from __future__ import annotations

import fnmatch
import os
import re
import threading
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

READ_TOOLS = frozenset({"fs_list", "fs_read", "fs_search", "fs_disk_usage", "fs_large_files",
                        "fs_plan_organize", "system_info",
                        "web_search", "fetch_url", "kb_search", "session_search",
                        "browser_open", "browser_read", "browser_screenshot", "browser_close",
                        "drive_screenshot", "drive_wait", "drive_verify",
                        "hwpx_read", "hwpx_check",
                        "tool_load", "skill_search"})
WRITE_TOOLS = frozenset({"fs_write", "fs_mkdir", "fs_move", "fs_batch_move",
                         "hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense", "hwpx_expense_batch"})
# v0.5.5: 스마트 모드에서도 '정리(이동)'만 허용 폴더 안에서 승인 없이 실행하고,
# 새로 쓰기·폴더 만들기·한글 문서 쓰기는 먼저 확인한다(안내 문구와 실제 동작 일치).
SMART_AUTO_WRITE_TOOLS = frozenset({"fs_move", "fs_batch_move"})
DESTRUCTIVE_TOOLS = frozenset({"fs_delete", "fs_batch_delete"})
# M5-2: PC 브라우저 도구 — 조작(클릭·입력)은 사이트(호스트) 단위 세션 허용, takeover 는 항상 허용
BROWSER_READ_TOOLS = frozenset({"browser_open", "browser_read", "browser_screenshot", "browser_close"})
BROWSER_TOOLS = frozenset({"browser_click", "browser_type"})
# v0.5.2 P1: 보안 로그인 — 요청 카드(항상 허용) · 금고 값 입력(승인/카드 동의)
TAKEOVER_TOOLS = frozenset({"browser_takeover", "browser_login_request"})
SECRET_FILL_TOOLS = frozenset({"browser_fill_secret"})
BROWSER_ALL_TOOLS = BROWSER_READ_TOOLS | BROWSER_TOOLS | TAKEOVER_TOOLS | SECRET_FILL_TOOLS
# v0.5.2 P1: 금고(vault.dat) 읽기·검색 금지 대상 파일 도구
VAULT_READ_TOOLS = frozenset({"fs_read", "fs_search"})
VAULT_BASENAME = "vault.dat"
# 경로 보호(지침·설정 파일) 검사를 받는 파일 도구 (M5-1: mkdir·move·batch_move 포함 · M5-3: 한글 문서 쓰기 3종)
PATH_WRITE_TOOLS = frozenset({"fs_write", "fs_delete", "fs_batch_delete", "fs_mkdir", "fs_move", "fs_batch_move",
                              "hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense", "hwpx_expense_batch"})
# M5-3: 한글(.hwpx) 공문서·양식 도구 — 읽기 2종 자동 · 쓰기 4종+묶음은 항상 승인 카드 1장(세션·영구 허용 없음)
HWPX_READ_TOOLS = frozenset({"hwpx_read", "hwpx_check"})
HWPX_WRITE_TOOLS = frozenset({"hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense", "hwpx_expense_batch"})
HWPX_ALL_TOOLS = HWPX_READ_TOOLS | HWPX_WRITE_TOOLS
SHELL_TOOLS = frozenset({"shell_exec"})
# v0.8.1 화면 조작(Drive) — 화면 캡처·대기는 읽기, 실제 조작은 Drive 실행에서만 자동 허용
DRIVE_READ_TOOLS = frozenset({"drive_screenshot", "drive_wait", "drive_verify"})
# v0.8.6: drive_find 는 click=true 로 누를 수 있으므로 조작 도구와 같은 등급으로 다룬다.
DRIVE_ACTION_TOOLS = frozenset({"drive_mouse", "drive_keys", "drive_type", "drive_find"})
DRIVE_ALL_TOOLS = DRIVE_READ_TOOLS | DRIVE_ACTION_TOOLS

APPROVAL_MODES = ("smart", "ask", "yolo", "readonly")
APPROVAL_MODE_ALIASES = {"approve": "ask", "autonomy": "yolo"}
DEFAULT_APPROVAL_MODE = "smart"


def normalize_mode(mode: str | None) -> str:
    """approve/autonomy 는 옛 별칭 — 각각 ask/yolo 로 해석한다."""
    m = str(mode or "ask").strip().lower()
    m = APPROVAL_MODE_ALIASES.get(m, m)
    return m if m in APPROVAL_MODES else "ask"

# 영구 허용(command_allowlist)으로 기억할 수 있는 도구 — fs_delete 는 제외(삭제는 항상 묻는다)
PERSISTENT_SCOPE_TOOLS = ("fs_write", "http_request", "shell_exec")

# 금지 규칙(approvals.deny) 기본값 — 설정 키가 없을 때만 쓴다(사용자가 목록을 저장하면 그 목록이 기준).
# 대소문자 무시 fnmatch, 자율 모드·승인 모드 모두에서 차단한다. 빈 목록을 저장하면 기본 규칙도 꺼진다.
DEFAULT_DENY = ("rm -rf *", "git push --force*", "shutdown*", "format *", "reg delete *")

# 지침·설정 파일(security.protected_instruction_files) — 쓰기·삭제는 자율 모드에서도 항상 승인
PROTECTED_FILE_NAMES = ("SOUL.md", "MEMORY.md", "vault.dat", "location.txt")
PROTECTED_DB_DIR = "data"   # 데이터 폴더/data/broccoli.db* (옛 이름 DB 도 보호)

DEFAULT_SHELL_PREFIXES = (
    "Get-", "dir", "ls", "echo", "whoami", "where", "type ",
    "python --version", "python -V", "uv --version", "git status", "git log",
)

# M3-6 A: 자율 모드에서 승인 없이 실행할 수 있는 '읽기 전용' 접두어 — 파이프(|) 체인은 모든 조각이 여기 속할 때만 통과한다.
# 끝에 '-' 가 붙은 항목은 PowerShell 동사-명사 cmdlet 계열(Get-*, Format-*)을 뜻한다. 쓰기·삭제·실행 cmdlet 은 넣지 않는다.
# v0.6.2 S1: 파일 내용을 읽는 cmdlet(get-content·gc·cat·type·head·tail·more)은 자동 허용 목록에서 뺀다.
#   경로 토큰을 안전 검사(_shell_file_read_safe)한 뒤에만 읽기 파이프 체인으로 허용한다.
FILE_READ_SHELL_TOKENS = frozenset({"get-content", "gc", "cat", "type", "head", "tail", "more"})
READONLY_SHELL_PREFIXES = (
    "get-", "gci", "gi", "dir", "ls",
    "nvidia-smi", "systeminfo", "ipconfig", "hostname", "tasklist", "ver", "uname", "df", "du", "stat",
    "select-string", "sls", "findstr", "where", "where-object", "sort", "sort-object",
    "select", "select-object", "measure", "measure-object", "format-", "ft", "fl",
    "out-string", "echo", "write-output", "test-path", "pwd", "get-location",
    "whoami", "compare-object", "group-object", "uniq", "wc",
)
# 파이프 체인에 섞이면 자동 허용하지 않는 연결·리다이렉트·하위식 문자
SHELL_CHAIN_BANNED = (";", "&&", "||", "`", "$(", ">", "<", "\n", "\r", "&")

# M3-6 A+: Windows 기본 조회 명령(cmd /c dir · cmd /c wmic logicaldisk get …) — 토큰 앞부분이 정확히 이 순서일 때만 읽기 전용으로 본다.
# cmd /c del·cmd /c rd·wmic process call create 같은 쓰기·실행 하위 명령은 여기에 없다(계속 승인).
CMD_READONLY_SEQUENCES = (
    ("cmd", "/c", "dir"), ("cmd", "/c", "type"), ("cmd", "/c", "where"), ("cmd", "/c", "echo"),
    ("cmd", "/c", "ver"), ("cmd", "/c", "hostname"), ("cmd", "/c", "ipconfig"), ("cmd", "/c", "systeminfo"),
    ("cmd", "/c", "tasklist"), ("cmd", "/c", "tree"),
    ("cmd", "/c", "wmic", "logicaldisk", "get"), ("cmd", "/c", "wmic", "os", "get"),
    ("cmd", "/c", "wmic", "cpu", "get"), ("cmd", "/c", "wmic", "diskdrive", "get"),
    ("cmd", "/c", "wmic", "computersystem", "get"), ("cmd", "/c", "wmic", "baseboard", "get"),
    ("wmic", "logicaldisk", "get"), ("wmic", "os", "get"), ("wmic", "diskdrive", "get"),
    ("wmic", "computersystem", "get"), ("wmic", "cpu", "get"),
)

# 읽기 전용 명령 시퀀스 — 첫 단어만으로 허용하면 git push 같은 쓰기까지 열리므로 접두 시퀀스로 확인한다.
READONLY_COMMAND_SEQUENCES = (
    "git status", "git diff", "git log", "git show", "git branch --show-current", "git rev-parse",
    "python --version", "python -v", "python3 --version", "node --version", "npm --version",
    "uv --version", "pip --version", "nvidia-smi", "systeminfo",
)
# 절대 차단(자율·스마트·YOLO 포함) — 복구 불가한 파괴 명령만. 설정에서 해제 불가.
_HARD_DENY_PATTERNS = (
    r"\bformat-volume\b", r"\bclear-disk\b", r"\binitialize-disk\b", r"\bremove-partition\b",
    r"\bformat\s+[a-z]:", r"\bdiskpart\b.*\b(clean|format)\b",
    r"\b(rd|rmdir)\b.*(/s|/q).*\b[a-z]:\\?\*?(\s|$)", r"\b(rd|rmdir)\b\s+/s\s+/q\s+[a-z]:\\?(\s|$)",
    r"remove-item\b.*(-recurse|-r)\b.*(-force|-fo)\b.*([a-z]:\\?(\s|$)|\\windows\b|\\program files)",
    r"remove-item\b.*([a-z]:\\?\s*$|\\windows\b|\\program files).*(-recurse|-r).*(-force|-fo)?",
    r"\bdel\b.*/s.*/q.*[a-z]:\\?\*", r"\bshutdown\b.*(/s|/r|/p)", r"\brestart-computer\b", r"\bstop-computer\b",
    r"\bbcdedit\b.*(delete|/delete|/set.*recoverysequence)", r"\bcipher\b.*/w", r"\bvssadmin\b.*delete\s+shadows",
    r"\bwbadmin\b.*delete",
)


def hard_deny_reason(command: str) -> str | None:
    """복구 불가한 파괴 명령이면 이유를, 아니면 None. 자율·smart·YOLO 모두에서 절대 차단한다."""
    cmd = " ".join(str(command or "").strip().lower().split())
    if not cmd:
        return None
    # Remove-Item C:\ 같은 루트/시스템 경로 재귀 강제 삭제는 표기 순서와 무관하게 차단
    if "remove-item" in cmd and ("-recurse" in cmd or " -r " in cmd) and ("-force" in cmd or " -fo " in cmd or "-fo " in cmd):
        if any(x in cmd for x in (" c:\\", " c:/", " c:", "\\windows", "\\program files")):
            return "시스템/드라이브 루트 삭제는 복구할 수 없어 절대 차단합니다."
    for pat in _HARD_DENY_PATTERNS:
        try:
            if re.search(pat, cmd):
                return "복구할 수 없는 파괴 명령은 자율 모드에서도 차단합니다."
        except re.error:
            continue
    return None


VERDICT_ALLOW = "allow"
VERDICT_APPROVAL = "needs_approval"
VERDICT_DENY = "denied"

# ── 세션 허용(M2-4D) ──────────────────────────────────────────
SESSION_SCOPE_TOOLS = ("fs_write", "http_request")
WRITE_HTTP_METHODS = ("POST", "PUT", "PATCH", "DELETE")

_session_allow: dict[str, set[str]] = {}
_session_lock = threading.Lock()

# MCP 도구 등급(M2-8) — core/mcp.sync_tool_registry 가 채운다. 값: read(읽기 자동) | write(쓰기 승인)
MCP_TOOL_GRADES: dict[str, str] = {}


def register_mcp_tool(name: str, grade: str) -> None:
    MCP_TOOL_GRADES[name] = "read" if grade == "read" else "write"


def clear_mcp_tools() -> None:
    MCP_TOOL_GRADES.clear()


def session_scope(tool: str, args: dict | None, browser_host: str | None = None) -> str | None:
    """'이번 대화 동안 허용' 범위 키 — 지원하지 않는 도구·인자면 None.

    - fs_write: 같은 부모 폴더(절대 경로만 — 상대 경로는 None)
    - http_request: 쓰기 메서드(POST/PUT/PATCH/DELETE) + 같은 호스트
    - browser_click·browser_type: 지금 탭의 호스트(browser_host) → browser:{host} (M5-2)
    - fs_delete·shell_exec 등은 항상 사람이 승인한다(None)
    """
    args = args or {}
    if tool in BROWSER_TOOLS:
        host = str(browser_host or "").strip().lower()
        return f"browser:{host}" if host else None
    if tool in SECRET_FILL_TOOLS:
        host = _args_site_host(args) or str(browser_host or "").strip().lower()
        return login_scope(host)
    if tool == "fs_write":
        raw = str(args.get("path") or "").strip()
        if not raw:
            return None
        try:
            path = Path(raw).expanduser()
            if not path.is_absolute():
                return None
            parent = str(path.resolve().parent).replace("\\", "/").rstrip("/").casefold()
        except (OSError, ValueError):
            return None
        return "fs_write:" + parent
    if tool == "http_request":
        method = str(args.get("method") or "GET").upper()
        if method not in WRITE_HTTP_METHODS:
            return None
        try:
            host = (urlparse(str(args.get("url") or "")).hostname or "").lower()
        except ValueError:
            return None
        if not host:
            return None
        return f"http_request:{method}:{host}"
    return None


def session_scope_label(scope_key: str) -> str:
    """세션 자동 허용 범위 키 → 사용자 표시용 한국어 라벨."""
    key = str(scope_key or "")
    if key == "fs_edit:allowed_roots" or key.startswith("fs_write:"):
        return "허용 폴더 안 파일 수정 전체"
    if key == "shell:read_only_all":
        return "읽기 전용 명령 전체"
    if key.startswith("http:") or key.startswith("http_request:"):
        parts = key.split(":")
        if len(parts) >= 3:
            return f"{parts[2]} {parts[1]} 요청"
        return "같은 사이트 요청"
    if key.startswith("browser:login:"):
        return "이 사이트 로그인(아이디·비밀번호·로그인 버튼)을 이 대화 동안 허용"
    if key.startswith("browser:risky::"):
        cat = key.split("::", 1)[1]
        label = risk_category_label(cat)
        return f"이 사이트에서 {label}는 이 대화 동안 다시 묻지 않기"
    if key.startswith("browser:site:") or key.startswith("browser:"):
        return "이 사이트에서 이번 대화 동안 조작 허용"
    return "이 대화에서 허용한 동작"


def login_scope(host: str) -> str | None:
    """v0.6.4: 같은 사이트(호스트)의 저장된 계정 로그인 흐름 묶음 승인 키.

    한 번 승인하면 그 사이트에서 아이디 입력·비밀번호 입력·로그인 버튼 클릭까지 세션 동안 이어진다.
    호스트가 다르면 키가 달라 자동 허용되지 않는다(다른 도메인으로 넘어가면 승인 해제 효과).
    """
    key = str(host or "").strip().lower()
    if not key:
        return None
    if "://" in key:
        try:
            key = (urlparse(key).hostname or "").lower()
        except ValueError:
            return None
    return f"browser:login:{key}" if key else None


# ── v0.8.0: 위험 브라우저 조작 범주 ─────────────────────────────
# 승인 카드의 문구·세션 기억을 사람이 이해하는 범주로 묶는다(예: 보내기/결제/삭제/제출).
_RISK_CATEGORY_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("send", ("보내기", "전송", "발송", "send")),
    ("pay", ("결제", "구매", "주문", "송금", "이체", "출금", "환불", "pay", "checkout", "purchase", "buy", "order", "transfer", "refund")),
    ("delete", ("삭제", "탈퇴", "해지", "delete", "remove account", "unsubscribe")),
    ("submit", ("제출", "신청", "확정", "예약완료", "예약 완료", "인증번호 발송", "submit", "confirm", "book now")),
)
_RISK_CATEGORY_LABELS = {"send": "보내기", "pay": "결제", "delete": "삭제", "submit": "제출", "other": "위험 작업"}


def risk_category(text: str | None) -> str | None:
    """브라우저 위험 조작 글자를 범주(send|pay|delete|submit)로 묶는다 — 모르면 None."""
    s = " ".join(str(text or "").split()).casefold()
    if not s:
        return None
    for cat, words in _RISK_CATEGORY_WORDS:
        for word in words:
            w = word.casefold()
            if all(ord(ch) < 128 for ch in w):
                if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", s):
                    return cat
            elif w in s:
                return cat
    return None


def risk_category_label(category: str | None) -> str:
    """위험 범주 → 승인 카드에 보여 줄 한국어 이름."""
    return _RISK_CATEGORY_LABELS.get(str(category or "").strip().lower(), "위험 작업")


def _args_site_host(args: dict | None) -> str:
    raw = str((args or {}).get("site") or "").strip().lower()
    if not raw:
        return ""
    if "://" in raw:
        try:
            return (urlparse(raw).hostname or "").lower()
        except ValueError:
            return ""
    return raw.split("/", 1)[0]


def session_scope_broad(tool: str, args: dict | None, *, allowed_folders=None,
                        browser_host: str | None = None) -> str | None:
    """D3: 굵직한 범주 단위 세션 자동 허용 키(등급 B). 항상 1회 승인 대상은 None.

    - 허용 폴더 안 파일 수정: fs_write·fs_mkdir·fs_move·fs_batch_move → fs_edit:allowed_roots
    - 읽기 전용 셸 전체: shell_exec 중 읽기 전용 판정 통과 명령 → shell:read_only_all
    - http_request 쓰기: 같은 호스트+메서드 → http:<METHOD>:<host>
    - browser_click/type: 같은 사이트 → browser:site:<host>
    - fs_delete·위험 셸·hwpx 쓰기·보호 파일 등은 None(항상 카드).
    """
    args = args or {}
    if tool in BROWSER_TOOLS:
        # v0.8.0: 위험 클릭·입력은 사이트 전체가 아니라 위험 범주별 세션 키로만 기억한다.
        cat = risk_category(str(args.get("text") or args.get("target") or ""))
        if cat:
            return f"browser:risky::{cat}"
        host = str(browser_host or "").strip().lower()
        return f"browser:site:{host}" if host else None
    if tool in SECRET_FILL_TOOLS:
        # v0.6.4: 저장된 계정 로그인 흐름 — 한 번 승인하면 같은 사이트의 아이디·비밀번호 입력과
        # 로그인 버튼 클릭까지 묶음 승인된다(browser_login_scope).
        host = _args_site_host(args) or str(browser_host or "").strip().lower()
        return login_scope(host)
    if tool in ("fs_write", "fs_mkdir", "fs_move", "fs_batch_move"):
        paths = protected_candidate_paths(tool, args)
        if not paths:
            return None
        roots = _shell_roots(allowed_folders)
        for raw in paths:
            try:
                path = Path(raw).expanduser()
            except (OSError, ValueError):
                return None
            if not path.is_absolute():
                return None
            if not _path_inside_roots(str(path), roots):
                return None
        return "fs_edit:allowed_roots"
    if tool == "shell_exec":
        cmd = str(args.get("command") or "").strip()
        if cmd and shell_command_prefix(cmd):
            if _shell_paths_within_allowed(cmd, args.get("cwd"), allowed_folders):
                return "shell:read_only_all"
        return None
    if tool == "http_request":
        method = str(args.get("method") or "GET").upper()
        if method not in WRITE_HTTP_METHODS:
            return None
        try:
            host = (urlparse(str(args.get("url") or "")).hostname or "").lower()
        except ValueError:
            return None
        return f"http:{method}:{host}" if host else None
    return None


def remember_session_allow(session_id: str, scope_key: str) -> None:
    """이 대화(session_id)에서 scope_key 동작을 카드 없이 허용하도록 기억한다(메모리 전용)."""
    if not session_id or not scope_key:
        return
    with _session_lock:
        _session_allow.setdefault(str(session_id), set()).add(str(scope_key))


def session_allow_for(session_id: str | None) -> frozenset[str]:
    if not session_id:
        return frozenset()
    with _session_lock:
        return frozenset(_session_allow.get(str(session_id)) or ())


def forget_login_scopes_except(session_id: str | None, host: str | None) -> None:
    """v0.6.4: 로그인 묶음 승인(`browser:login:<host>`)은 지금 보고 있는 사이트에만 유효하다.

    다른 도메인으로 넘어가면 이전 사이트의 로그인 묶음 승인을 해제한다(되돌아와도 자동 허용하지 않는다).
    """
    if not session_id:
        return
    keep = login_scope(host or "")
    with _session_lock:
        items = _session_allow.get(str(session_id))
        if not items:
            return
        for key in [k for k in items if k.startswith("browser:login:") and k != keep]:
            items.discard(key)


def clear_session_allow(session_id: str | None = None) -> None:
    """세션 허용을 지운다(인자를 주면 그 대화만, 없으면 전부 — 테스트·대화 삭제용)."""
    with _session_lock:
        if session_id is None:
            _session_allow.clear()
        else:
            _session_allow.pop(str(session_id), None)



def _shell_prefix_allowed(command: str, prefixes: list[str] | tuple[str, ...]) -> bool:
    cmd = (command or "").strip().lower()
    if not cmd:
        return False
    if "|" in cmd or any(ch in cmd for ch in SHELL_CHAIN_BANNED):
        return False  # 자율 모드라도 파이프·연결·리다이렉트가 붙은 명령은 사람이 승인한다(파이프는 읽기 전용 체인만 따로 허용)
    first = cmd.split()[0] if cmd.split() else ""
    first = first[:-4] if first.endswith(".exe") else first
    if first in FILE_READ_SHELL_TOKENS:
        return False  # v0.6.2 S1: 파일 읽기 cmdlet 은 접두어 자동 허용에서 뺀다(경로 안전 검사를 거쳐야 함)
    return any(cmd == p.strip().lower() or cmd.startswith(p.strip().lower()) for p in prefixes if str(p).strip())


def _shell_segments(command: str) -> list[str] | None:
    """파이프(|)로 나눈 명령 조각들 — 비었거나 연결·리다이렉트·하위식이 있으면 None."""
    raw = str(command or "").strip().lower()
    if not raw or any(tok in raw for tok in SHELL_CHAIN_BANNED):
        return None
    segments = [s.strip() for s in " ".join(raw.split()).split("|")]
    return segments if all(segments) else None


def _readonly_segment_allowed(segment: str, *, allow_file_read: bool = False) -> bool:
    """명령 조각이 읽기 전용 허용 목록에 속하는지(시퀀스 우선, 그다음 첫 단어)."""
    seg = " ".join(str(segment or "").strip().lower().split())
    if not seg:
        return False
    for seq in READONLY_COMMAND_SEQUENCES:
        if seg == seq or seg.startswith(seq + " ") or seg.startswith(seq + "="):
            return True
    parts = seg.split()
    if not parts:
        return False
    token = parts[0]
    if token.endswith(".exe"):
        token = token[:-4]
    # git 은 시퀀스로만 허용(git push/or commit 등 금지)
    if token == "git":
        return False
    if token in FILE_READ_SHELL_TOKENS:
        return bool(allow_file_read)  # v0.6.2 S1: 경로 안전 검사를 통과한 경우에만 허용
    return any(token == p or (p.endswith("-") and token.startswith(p)) for p in READONLY_SHELL_PREFIXES)


def _cmd_readonly_prefix(segment: str) -> str | None:
    """cmd /c dir·cmd /c wmic logicaldisk get 같은 Windows 기본 조회 명령이면 그 안전 접두어를 돌려준다."""
    tokens = segment.split()
    for seq in CMD_READONLY_SEQUENCES:
        if len(tokens) >= len(seq) and tuple(tokens[:len(seq)]) == seq:
            return " ".join(seq)
    return None


def shell_command_prefix(command: str, *, allow_file_read: bool = False) -> str | None:
    """'앞으로 항상 허용 · 접두어' 범위(첫 부분) — 읽기 전용 접두어 명령/파이프 체인이면 첫 단어,

    cmd /c dir 처럼 Windows 기본 조회 명령 하나면 그 토큰 순서(CMD_READONLY_SEQUENCES)를 돌려준다.
    연결·리다이렉트·쓰기 조각이 있으면 None (M3-6 B).
    allow_file_read=True(v0.6.2 S1): 경로 안전 검사를 통과한 파일 읽기 cmdlet 도 읽기 전용으로 본다.
    """
    if shell_auto_denied(command):
        return None  # v0.8.6 M-1: 클립보드·환경변수·명령줄 조회는 읽기 전용 자동 허용 대상이 아니다
    segments = _shell_segments(command)
    if not segments:
        return None
    if all(_readonly_segment_allowed(seg, allow_file_read=allow_file_read) for seg in segments):
        first = " ".join(segments[0].split())
        for seq in READONLY_COMMAND_SEQUENCES:
            if first == seq or first.startswith(seq + " ") or first.startswith(seq + "="):
                return seq
        token = first.split()[0]
        return token[:-4] if token.endswith(".exe") else token
    if len(segments) == 1:
        return _cmd_readonly_prefix(segments[0])
    return None


def _shell_roots(allowed_folders) -> list[Path]:
    roots: list[Path] = []
    for raw in allowed_folders or []:
        try:
            roots.append(Path(str(raw)).expanduser().resolve())
        except (OSError, ValueError):
            continue
    return roots or [Path.home().resolve()]


def _path_inside_roots(candidate: str, roots: list[Path]) -> bool:
    try:
        path = Path(candidate).expanduser().resolve()
    except (OSError, ValueError):
        return False
    return any(path == root or root in path.parents for root in roots)


def _shell_paths_within_allowed(command: str, cwd, allowed_folders) -> bool:
    """자율 모드 자동 허용 전에 셸 인자의 경로·환경변수 확장이 허용 폴더 안인지 보수적으로 확인한다."""
    roots = _shell_roots(allowed_folders)
    text = str(command or "")
    if not text.strip():
        return False
    # 환경변수·홈 별칭·하위식으로 경로를 우회하는 표현은 자동 허용하지 않는다(승인 카드로).
    if re.search(r"(\$env:|\$home|\$\{|%[A-Za-z_][A-Za-z0-9_]*%|~)", text, re.I):
        return False
    if cwd is not None and str(cwd).strip():
        if not _path_inside_roots(str(cwd), roots):
            return False
    # 따옴표 안팎의 Windows 절대경로·UNC·POSIX 절대경로 후보를 모두 검사한다.
    candidates = re.findall(r"[A-Za-z]:[\\/][^\s\"'|;<>]*|\\\\[^\s\"'|;<>]+|(?<![A-Za-z0-9_])/[^\s\"'|;<>]+/[^\s\"'|;<>]*", text)
    for cand in candidates:
        cleaned = cand.strip("\"'").rstrip(".,);]}")
        if not cleaned:
            continue
        if not _path_inside_roots(cleaned, roots):
            return False
    # 상대 경로의 .. 탈출은 허용하지 않는다(셸 cwd 는 허용 루트로 고정하지만 보수적으로 거절).
    for token in re.split(r"\s+", text):
        bare = token.strip("\"'").replace("\\", "/")
        if bare == ".." or bare.startswith("../") or "/../" in bare or bare.endswith("/.."):
            return False
    return True


# ── v0.6.2 S1: 셸 명령의 경로 토큰 민감경로·금고 접근 검사 ─────────────────────
def _shell_tokenize(command: str) -> list[str]:
    """따옴표를 묶어 명령 문자열을 토큰으로 나눈다(파이프·연결·리다이렉트 기호는 제외)."""
    text = str(command or "")
    out: list[str] = []
    for match in re.finditer(r'"([^"]*)"|\'([^\']*)\'|([^\s|;&<>]+)', text):
        tok = next((g for g in match.groups() if g is not None), "")
        tok = str(tok).strip()
        if tok:
            out.append(tok)
    return out


def _shell_base_dir(cwd, allowed_folders) -> Path:
    """상대경로 해석 기준 폴더 — 명시 cwd(절대) → 허용 폴더 첫 곳 → 홈."""
    roots = _shell_roots(allowed_folders)
    base = roots[0]
    if cwd is not None and str(cwd).strip():
        try:
            cand = Path(str(cwd)).expanduser()
            if not cand.is_absolute():
                cand = base / cand
            base = cand
        except (OSError, ValueError):
            pass
    return base


def _expand_shell_token(token: str) -> str:
    """토큰의 환경변수($env:NAME·%NAME%·$HOME·~)와 인용부호를 펼친다."""
    t = str(token or "").strip().strip('"').strip("'")
    if not t:
        return ""
    t = re.sub(r"(?i)\$env:([A-Za-z_][A-Za-z0-9_]*)", lambda m: os.environ.get(m.group(1), ""), t)
    for alias in ("$HOME", "$home", "${HOME}"):
        if alias in t:
            t = t.replace(alias, str(Path.home()))
    try:
        t = os.path.expandvars(t)   # %VAR% (Windows)
    except Exception:  # noqa: BLE001
        pass
    try:
        t = os.path.expanduser(t)
    except Exception:  # noqa: BLE001
        pass
    return t.strip('"').strip("'")


def _is_pathish_token(token: str) -> bool:
    """파일 경로일 수 있는 토큰인지 — 경로 구분자·확장자·상대표기·와일드카드."""
    t = str(token or "").strip()
    if not t or t.startswith("-"):
        return False
    if t in (".", ".."):
        return True
    if any(ch in t for ch in "\\/*?"):
        return True
    if t.startswith(".") or t.startswith("~"):
        return True
    return "." in t


def _glob_shell_path(pattern: str, base: Path, limit: int = 200) -> list[Path]:
    """와일드카드(*, ?) 토큰을 실제 존재 파일로 확장한다(재귀 없음, 최대 limit개)."""
    try:
        path = Path(pattern)
    except (OSError, ValueError):
        return []
    if not path.is_absolute():
        path = base / path
    parts = path.parts
    idx = len(parts)
    for i, part in enumerate(parts):
        if any(ch in part for ch in "*?["):
            idx = i
            break
    if idx >= len(parts):
        return [path] if path.exists() else []
    try:
        root = Path(*parts[:idx]) if idx else base
        rest = str(Path(*parts[idx:]))
        if not root.is_dir():
            return []
        return list(root.glob(rest))[:limit]
    except (OSError, ValueError, NotImplementedError):
        return []


def shell_sensitive_path_reason(command: str, *, cwd=None, allowed_folders=None) -> str | None:
    """셸 명령의 경로 토큰(환경변수·인용부호·상대경로·와일드카드 확장 포함)이

    민감한 파일/폴더(.env·.ssh·*.pem …)나 금고(vault.dat)를 가리키면 사유를 돌려준다(v0.6.2 S1).
    """
    text = str(command or "")
    if not text.strip():
        return None
    base = _shell_base_dir(cwd, allowed_folders)
    try:
        from ..tools.fs import SENSITIVE_MSG, sensitive_path_reason
    except Exception:  # noqa: BLE001 — import 실패해도 금고 검사는 계속한다
        SENSITIVE_MSG, sensitive_path_reason = "", None
    for tok in _shell_tokenize(text):
        raw_tokens = [tok.split("=", 1)[1]] if (tok.startswith("-") and "=" in tok) else [tok]
        for raw in raw_tokens:
            if not raw or not _is_pathish_token(raw):
                continue
            expanded = _expand_shell_token(raw)
            if not expanded:
                continue
            if any(ch in expanded for ch in "*?["):
                candidates = _glob_shell_path(expanded, base)
            else:
                try:
                    cand = Path(expanded)
                    if not cand.is_absolute():
                        cand = base / cand
                    candidates = [cand]
                except (OSError, ValueError):
                    candidates = []
            for cand in candidates:
                vguard = vault_access_reason(str(cand))
                if vguard:
                    return vguard
                if sensitive_path_reason is not None:
                    why = sensitive_path_reason(cand)
                    if why:
                        return SENSITIVE_MSG.format(what=why) if SENSITIVE_MSG else f"민감한 경로({why})"
    return None


def _shell_file_read_safe(command: str) -> bool:
    """파일 읽기 cmdlet 을 읽기 전용 체인으로 자동 허용해도 되는지(v0.6.2 S1).

    와일드카드·환경변수·홈 표기가 든 명령은 자동 허용하지 않고 승인 카드로 넘긴다(민감 파일 은닉 방지).
    """
    for tok in _shell_tokenize(command):
        if any(ch in tok for ch in "*?$%~"):
            return False
    return True


def _write_paths(tool: str, args: dict | None) -> list[str]:
    """쓰기 도구가 실제로 쓰는 대상 경로들(허용 폴더 검사용)."""
    args = args or {}
    if tool == "fs_batch_move":
        out: list[str] = []
        for item in args.get("moves") if isinstance(args.get("moves"), list) else []:
            if isinstance(item, dict):
                for key in ("from", "to"):
                    raw = str(item.get(key) or "").strip()
                    if raw:
                        out.append(raw)
        return out
    if tool == "fs_move":
        return [str(args.get(k) or "").strip() for k in ("from", "to") if str(args.get(k) or "").strip()]
    if tool == "hwpx_expense_batch":
        return [str(doc.get("output") or "").strip() for doc in (args.get("docs") if isinstance(args.get("docs"), list) else [])
                if isinstance(doc, dict) and str(doc.get("output") or "").strip()]
    if tool in ("hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense"):
        raw = str(args.get("output") or "").strip()
        return [raw] if raw else []
    raw = str(args.get("path") or "").strip()
    return [raw] if raw else []


def write_in_allowed_folders(tool: str, args: dict | None, allowed_folders) -> bool:
    """쓰기/생성 대상 경로가 모두 허용 폴더 안(또는 상대경로)인지."""
    args = args or {}
    roots = _shell_roots(allowed_folders)
    if tool == "fs_write" and not any(ch in str(args.get("path") or "") for ch in ("..", "~", "$", "%")):
        raw = str(args.get("path") or "").strip()
        if raw and not Path(raw).expanduser().is_absolute():
            return True  # 허용 폴더 cwd 기준 상대경로
    paths = _write_paths(tool, args)
    if not paths:
        return False
    for raw in paths:
        if not raw or any(tok in raw for tok in ("..", "~", "$", "%")):
            return False
        try:
            pth = Path(raw).expanduser()
            if not pth.is_absolute():
                continue
            if not _path_inside_roots(str(pth), roots):
                return False
        except (OSError, ValueError):
            return False
    return True


_SHELL_HUMAN_ONLY = (
    r"\b(del|erase|rd|rmdir|remove-item|ri|rm)\b",
    r"\b(curl|wget|invoke-webrequest|invoke-restmethod|scp|sftp|ftp|bitsadmin)\b",
    r"\b(reg|set-itemproperty|new-itemproperty|remove-itemproperty|schtasks|sc|netsh|powercfg|bcdedit|diskpart|setx)\b",
    r"\b(certutil|mshta|rundll32|regsvr32|start-process|wevtutil|fsutil|wmic|installutil|msiexec)\b",
    r"\bnet\s+(?:user|localgroup)\b.*(?:\/add|\/delete|\/active|\/domain|\/del)\b",
    r"\bnet\s+(?:user|localgroup)\s+\S+\s+\S+\s+\/add\b",
    r"\bwmic\b.*\bcall\s+create\b",
    r"\bgit\s+push\b", r"\bgit\s+reset\s+--hard\b", r"\bgit\s+clean\b.*\s-[a-z]*f",
)

# v0.8.6 M-1: smart/yolo 자동 허용 목록에서 뺄 민감 조회(클립보드·환경변수·다른 프로세스 명령줄).
_SHELL_AUTO_DENY = (
    (r"\bget-clipboard\b", "Get-Clipboard"),
    (r"(?:^|[|;&]\s*)gcb(?:\s|$)", "gcb"),
    (r"\benv:", "Env:"),
    (r"\bget-childitem\b[^|;&]*\benv\b", "Get-ChildItem Env:"),
    (r"(?:^|[|;&]\s*)gci\b[^|;&]*\benv\b", "gci Env:"),
    (r"(?:^|[|;&]\s*)dir\b[^|;&]*\benv:", "dir Env:"),
    (r"\bwin32_process\b", "Win32_Process"),
    (r"\bcommandline\b", "CommandLine"),
)


def shell_auto_denied(command: str) -> str | None:
    """클립보드·환경변수·프로세스 명령줄처럼 smart 자동 허용하면 안 되는 조회면 그 이름을 돌려준다."""
    cmd = " ".join(str(command or "").strip().lower().split())
    if not cmd:
        return None
    for pat, label in _SHELL_AUTO_DENY:
        try:
            if re.search(pat, cmd):
                return label
        except re.error:
            continue
    return None


def shell_human_only(command: str) -> bool:
    """삭제·외부 전송·레지스트리/시스템 변경 셸 명령 — smart 판정으로 자동 통과시키지 않는다."""
    cmd = " ".join(str(command or "").strip().lower().split())
    if not cmd:
        return False
    for pat in _SHELL_HUMAN_ONLY:
        try:
            if re.search(pat, cmd):
                return True
        except re.error:
            continue
    return False


# ── v0.5.7 보안: 외부에서 읽은 내용을 다른 곳으로 보내는 GET 반출 가드 ──────────
# 날씨·뉴스·검색 같은 정상 조회는 그대로 자동 허용하고, '외부 콘텐츠를 읽은 뒤' 나가는 GET 주소에
# 읽은 내용/비밀값 같은 데이터가 실려 다른 곳으로 나가는 패턴만 승인 카드로 확인한다.
# v0.6.2 S2: 브라우저 열기·웹 검색도 외부로 데이터를 실어 나르는 통로가 될 수 있어 함께 검사한다.
EXFIL_GATED_TOOLS = frozenset({"http_request", "fetch_url", "browser_open", "web_search"})
UNTRUSTED_SOURCE_TOOLS = frozenset({"fetch_url", "web_search", "browser_open", "browser_read",
                                     "browser_screenshot", "http_request", "drive_screenshot",
                                     "app_recipe", "fs_read"})  # v0.9.2: 파일(다운로드·첨부·메일)도 간접 인젝션 오염원
# v0.9.2 P1-1: 오염 상태(파일·외부 읽은 뒤)에서 승인 게이트를 강제하는 동작 도구
TAINT_GATED_TOOLS = frozenset(SHELL_TOOLS | WRITE_TOOLS | DESTRUCTIVE_TOOLS | BROWSER_ALL_TOOLS)
_KEYISH_PARAM_RE = re.compile(
    r"(?i)^(?:api[_-]?key|apikey|key|appid|app_id|token|access[_-]?token|auth|client[_-]?id|"
    r"client[_-]?secret|secret|signature|sig)$")
_QUOTE_CHARS = frozenset("{}[]<>\"'`\\")
_HEX_VALUE_RE = re.compile(r"^[0-9a-fA-F]{16,}$")
_SHORT_HEX_RE = re.compile(r"^[0-9a-fA-F]{6,}$")
_B64ISH_VALUE_RE = re.compile(r"^[A-Za-z0-9+/_\-]{32,}={0,2}$")
_SECRETISH_RE = re.compile(
    r"(?:\b(?:sk-[A-Za-z0-9_.\-]{8,}|sk-ant-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{20,}|AQ\.[A-Za-z0-9_\-]{20,}|gsk_[A-Za-z0-9]{16,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|(?:AKIA|ASIA)[0-9A-Z]{16}|"
    r"hf_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_\-]{20,}|(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}|"
    r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,})\b)")


def untrusted_read_taint(calls) -> bool:
    """이번 실행에서 외부 웹 콘텐츠나 파일 내용(첨부·다운로드·메일 파일 포함)을 성공적으로 읽은 적이 있으면 True.

    v0.9.2 P1-1: fs_read 도 오염원이다. 파일 안의 지시문이 이어지는 셸·쓰기·외부 전송·브라우저 호출을
    부르는 간접 인젝션 체인을 정책 계층에서 승인 카드로 끊는다.
    """
    for call in calls or ():
        if str(call.get("status") or "") != "succeeded":
            continue
        if str(call.get("tool") or "") in UNTRUSTED_SOURCE_TOOLS:
            return True
    return False


def _call_source_label(call: dict) -> str:
    """오염원 도구 호출 하나를 승인 카드에 보여 줄 짧은 출처 문구로 바꾼다."""
    tool = str(call.get("tool") or "")
    args = call.get("args") if isinstance(call.get("args"), dict) else {}
    raw_path = str(args.get("path") or "").strip()
    if tool == "fs_read":
        if raw_path:
            name = Path(raw_path.replace("\\", "/")).name or raw_path
            return name
        return "읽은 파일"
    if tool in ("fetch_url", "browser_open", "browser_read", "http_request"):
        url = str(args.get("url") or "").strip()
        try:
            host = (urlparse(url).hostname or "").strip()
        except ValueError:
            host = ""
        return host or "외부 페이지"
    if tool == "web_search":
        q = " ".join(str(args.get("query") or "").split())[:30]
        return f"검색어 '{q}'" if q else "웹 검색 결과"
    if tool in ("browser_screenshot", "drive_screenshot"):
        return "화면 캡처"
    if tool == "app_recipe":
        rec = str(args.get("recipe") or "").strip()
        return f"앱 화면({rec})" if rec else "앱 화면"
    return tool


def untrusted_read_sources(calls, *, limit: int = 2) -> str:
    """승인 카드에 표시할 오염 출처(파일명·사이트 등)를 짧게 요약한다."""
    labels: list[str] = []
    for call in calls or ():
        if str(call.get("status") or "") != "succeeded":
            continue
        if str(call.get("tool") or "") not in UNTRUSTED_SOURCE_TOOLS:
            continue
        label = _call_source_label(call)
        if label and label not in labels:
            labels.append(label)
    if not labels:
        return ""
    shown = ", ".join(labels[:limit])
    return shown + (" 외" if len(labels) > limit else "")


def _taint_gate_applies(tool: str, args: dict | None, tainted: bool) -> bool:
    """v0.9.2 P1-1: 오염 상태에서 승인 게이트를 강제할 호출인지(세션·영구 허용으로 우회 금지)."""
    if not tainted:
        return False
    if tool in TAINT_GATED_TOOLS:
        return True
    if tool == "http_request":
        a = args or {}
        method = str(a.get("method") or "GET").upper()
        has_secret = bool(str(a.get("key") or "").strip()) or bool(a.get("headers"))
        return method not in ("GET", "HEAD") or has_secret
    return False


def _taint_gate(tool: str, mode: str, taint_source: str = "") -> tuple[str, str]:
    """v0.9.2 P1-1: 오염 상태에서 위험 동작을 승인 카드(읽기 전용은 거부)로 강제한다."""
    src = " ".join(str(taint_source or "").split())[:120]
    basis = (f"출처: {src} 문구에 따라 호출됨."
             if src else "파일·외부에서 읽은 내용 문구에 따라 호출됨.")
    if mode == "readonly":
        return VERDICT_DENY, f"보기만 하기 모드에서는 이 작업을 실행할 수 없어요. {basis}"
    return VERDICT_APPROVAL, f"파일·외부에서 읽은 내용의 영향을 받았을 수 있어요. {basis} 실행 전에 승인이 필요해요."


def _looks_like_exfil_value(value: str) -> str | None:
    """쿼리 파라미터·검색어 값이 데이터를 실어 나르는 모양이면 그 이유를 돌려준다.

    v0.9.2 P1-2: tainted 여부와 무관하게 값 모양만으로 판단한다(보기만 하기에서도 반출 창구를 막는다).
    """
    v = value.strip()
    if len(v) < 8:
        return None
    if len(v) >= 12 and (any(ch in _QUOTE_CHARS for ch in v) or "\n" in v or "\r" in v):
        return ("줄바꿈·문장 부호·코드가 들어간 내용이 주소 파라미터에 실렸어요"
                if len(v) >= 16 else None)
    if len(v) >= 32 and re.search(r"\s", v):
        return "여러 단어가 담긴 긴 문장이 주소 파라미터에 실렸어요"
    if len(v) >= 24 and "=" in v:
        return "변수=값 형태의 내용이 주소 파라미터에 실렸어요"
    if len(v) >= 64:
        return "긴 내용이 주소 파라미터에 실렸어요"
    if _HEX_VALUE_RE.match(v):
        return "16진수 토큰으로 보이는 값이 주소 파라미터에 실렸어요"
    if len(v) >= 32 and _B64ISH_VALUE_RE.match(v) and re.search(r"\d", v) \
            and re.search(r"[A-Z]", v) and re.search(r"[a-z]", v):
        return "긴 인코딩 문자열이 주소 파라미터에 실렸어요"
    return None


def _split_token_exfil(pairs: list[tuple[str, str]]) -> str | None:
    """짧은 16진 토큰을 여러 파라미터로 쪼개 싣는 반출 의심 패턴."""
    tokens = [v.strip() for _n, v in pairs if v and _SHORT_HEX_RE.match(v.strip())]
    if len(tokens) >= 2 and sum(len(t) for t in tokens) >= 12:
        return "짧은 토큰을 여러 파라미터로 나눠 싣는 시도"
    return None


def outbound_exfil_reason(tool: str, args: dict | None, *, tainted: bool = False) -> str | None:
    """주소·검색어 값이 데이터를 실어 나르는 모양이면 사유를 돌려준다.

    - v0.9.2 P1-2: tainted 여부와 무관하게 값 모양(긴 문장·키/토큰 패턴·base64·16진 토큰·토큰 분할)을 검사한다.
    - tainted 인자는 기존 호출 호환용으로 남기되 판정에는 쓰지 않는다.
    - 인증 파라미터 이름(api_key·token·appid 등)의 값은 데이터 반출 규칙에서 뺀다(정상 API 사용).
    - 비밀값 모양(키·토큰)은 파라미터 이름과 무관하게 확인한다.
    """
    if tool not in EXFIL_GATED_TOOLS:
        return None
    args = args or {}
    raw = str(args.get("url") or "").strip()
    pairs: list[tuple[str, str]] = []
    if raw:
        try:
            parsed = urlparse(raw)
        except ValueError:
            return None
        pairs = [(str(k), str(v)) for k, v in parse_qsl(parsed.query, keep_blank_values=True)]
    extra = args.get("query")
    if tool == "http_request" and isinstance(extra, dict):
        pairs += [(str(k), str(v)) for k, v in extra.items() if v is not None]
    # v0.6.2 S2: web_search 의 query 문자열은 주소가 아니라 단일 값으로 같은 기준을 적용한다.
    if tool == "web_search" and isinstance(extra, str) and extra.strip():
        pairs.append(("query", extra))
    # browser_open 이 query 객체를 따로 받는 경우도 함께 본다.
    if tool == "browser_open" and isinstance(extra, dict):
        pairs += [(str(k), str(v)) for k, v in extra.items() if v is not None]
    for name, value in pairs:
        if not value:
            continue
        if len(value.strip()) >= 8 and _SECRETISH_RE.search(value):
            return ("비밀값·토큰처럼 보이는 값이 주소나 검색어에 실려 밖으로 나가려 해요. "
                    "정말 보내도 되는지 승인이 필요해요.")
        if _KEYISH_PARAM_RE.match(name.strip()):
            continue
        why = _looks_like_exfil_value(value)
        if why:
            return f"{why}. 외부로 나가는 요청이라 승인이 필요해요."
    split = _split_token_exfil([(str(k), str(v)) for k, v in pairs if v])
    if split:
        return f"{split}. 외부로 나가는 요청이라 승인이 필요해요."
    return None


def smart_judge_eligible(tool: str, args: dict | None, verdict: str | None = None,
                         reason: str = "", *, protected: dict | None = None) -> bool:
    """smart 보조 판정으로 넘길 수 있는지 — 삭제·보호파일·민감·외부 전송·브라우저는 사람 승인 유지."""
    if verdict is not None and verdict != VERDICT_APPROVAL:
        return False
    if tool in DESTRUCTIVE_TOOLS or tool in BROWSER_TOOLS or tool in TAKEOVER_TOOLS or tool in SECRET_FILL_TOOLS:
        return False
    if tool == "app_recipe":
        # v0.9.0: 레시피는 읽기·조작·되돌릴 수 없는 동작을 모두 담으므로 보조 판정으로 자동 승인하지 않는다.
        return False
    if tool in HTTP_TOOLS or tool in EXFIL_GATED_TOOLS:
        return False
    if tool in PATH_WRITE_TOOLS and any(is_protected(p, protected) for p in protected_candidate_paths(tool, args)):
        return False
    if tool in PATH_WRITE_TOOLS and tool not in ("fs_write", "fs_mkdir", "fs_move", "fs_batch_move", "hwpx_fill", "hwpx_create", "hwpx_convert", "hwpx_expense", "hwpx_expense_batch"):
        return False
    if tool in WRITE_TOOLS:
        return False  # v0.5.5: 새로 쓰기·이동·한글 문서 쓰기는 보조 판정 없이 사람이 먼저 확인한다
    if tool in SHELL_TOOLS and shell_human_only(str((args or {}).get("command") or "")):
        return False
    if tool in SHELL_TOOLS and shell_auto_denied(str((args or {}).get("command") or "")):
        return False
    return True


def _hwpx_new_output_ok(tool: str, args: dict | None, allowed_folders) -> bool:
    """v0.8.0: 스마트 모드에서 허용 폴더 안 '아직 없는 새 파일'을 만드는 한글 문서인지.

    기존 파일 덮어쓰기·원본 수정·허용 폴더 밖은 False(승인 유지). 원본 경로(path/template)는 건드리지 않는다.
    """
    args = args or {}
    raw = str(args.get("output") or "").strip()
    if not raw or any(tok in raw for tok in ("..", "~", "$", "%")):
        return False
    if tool == "hwpx_expense":
        fmt = str(args.get("format") or "").strip().lower()
        if fmt not in ("hwpx", "xlsx"):
            fmt = "xlsx" if raw.lower().endswith(".xlsx") else "hwpx"
        want = ".hwpx" if fmt == "hwpx" else ".xlsx"
        try:
            if Path(raw).suffix.lower() != want:
                raw = str(Path(raw).with_suffix(want))
        except (OSError, ValueError):
            return False
    roots = _shell_roots(allowed_folders)
    try:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = roots[0] / path
        path = path.resolve()
    except (OSError, ValueError):
        return False
    if not any(path == root or root in path.parents for root in roots):
        return False
    return not path.exists()


def _check_base(tool: str, args: dict | None, *, mode: str = "approve",
                shell_prefixes: list[str] | tuple[str, ...] | None = None,
                allowed_folders=None, tainted: bool = False,
                taint_source: str = "") -> tuple[str, str]:
    """(판정, 사유) — 사유는 관찰(모델에게 주는 설명)에 그대로 쓴다.

    smart: 읽기 + 허용 폴더 안 정리(이동) 자동 허용, 새로 쓰기·삭제·외부 전송·터미널은 먼저 확인(일부 보조 판정 대상).
    ask(approve 별칭): 쓰기·터미널은 승인 카드(기존 동작 유지).
    yolo(autonomy 별칭): 쓰기·허용 명령 자동, 삭제는 승인.
    readonly: 읽기만 허용.
    tainted(v0.5.7): 이번 실행에서 외부 콘텐츠를 읽은 뒤라면, 데이터가 실린 의심스러운 외부 GET 은 승인 카드로.
    """
    args = args or {}
    mode = normalize_mode(mode)
    if tool in EXFIL_GATED_TOOLS:
        exfil = outbound_exfil_reason(tool, args, tainted=tainted)
        if exfil:
            if tainted and taint_source:
                exfil = f"{exfil} (출처: {taint_source})"
            return (VERDICT_DENY if mode == "readonly" else VERDICT_APPROVAL), (
                ("읽기 전용 모드에서는 " + exfil) if mode == "readonly" else exfil)
    if _taint_gate_applies(tool, args, tainted):
        return _taint_gate(tool, mode, taint_source)
    if tool in READ_TOOLS:
        return VERDICT_ALLOW, "읽기 도구"
    if tool in TAKEOVER_TOOLS:
        return VERDICT_ALLOW, "사용자 개입 요청(항상 허용)"
    if tool == "http_request":
        method = str(args.get("method") or "GET").upper()
        has_secret = bool(str(args.get("key") or "").strip()) or bool(args.get("headers"))
        if method in ("GET", "HEAD") and not has_secret:
            return VERDICT_ALLOW, "읽기 요청(외부 API GET/HEAD)"
        if has_secret:
            if mode == "readonly":
                return VERDICT_DENY, "읽기 전용 모드에서는 금고 키나 사용자 헤더를 붙이는 요청을 할 수 없어요."
            return VERDICT_APPROVAL, "금고 키나 사용자 헤더를 외부로 보내는 요청은 승인이 필요해요."
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 외부로 데이터를 보내는 요청(POST/PUT/PATCH/DELETE)을 할 수 없어요."
        if mode == "yolo":
            return VERDICT_APPROVAL, "자율 모드라도 외부로 데이터를 보내는 요청(POST/PUT/PATCH/DELETE)은 승인이 필요해요."
        return VERDICT_APPROVAL, "외부로 데이터를 보내는 요청(POST/PUT/PATCH/DELETE)은 승인이 필요해요."
    if tool in DESTRUCTIVE_TOOLS:
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 삭제할 수 없어요."
        if tool == "fs_batch_delete":
            return VERDICT_APPROVAL, "여러 파일 삭제는 한 번의 승인이 필요해요."
        return VERDICT_APPROVAL, "삭제는 자율 모드에서도 항상 승인이 필요해요."
    if tool in WRITE_TOOLS:
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 파일을 쓸 수 없어요."
        if mode == "yolo":
            return VERDICT_ALLOW, "자율 모드 — 쓰기 허용"
        if mode == "smart":
            if tool in SMART_AUTO_WRITE_TOOLS and write_in_allowed_folders(tool, args, allowed_folders):
                return VERDICT_ALLOW, "허용 폴더 안 정리(이동)는 승인 없이 실행해요"
            if tool in ("hwpx_create", "hwpx_expense") and _hwpx_new_output_ok(tool, args, allowed_folders):
                return VERDICT_ALLOW, "허용 폴더 안에 새 한글 문서를 만드는 것은 승인 없이 실행해요"
            if tool in HWPX_WRITE_TOOLS:
                return VERDICT_APPROVAL, "한글 문서를 새로 만들거나 저장하려면 승인이 필요해요."
            if tool in SMART_AUTO_WRITE_TOOLS:
                return VERDICT_APPROVAL, "허용 폴더 밖으로 옮기려면 승인이 필요해요."
            return VERDICT_APPROVAL, "파일을 새로 쓰거나 만들려면 승인이 필요해요."
        # ask(기존 approve)
        if tool == "fs_mkdir":
            return VERDICT_APPROVAL, "폴더를 만들려면 승인이 필요해요."
        if tool in ("fs_move", "fs_batch_move"):
            return VERDICT_APPROVAL, "파일을 옮기려면 승인이 필요해요."
        if tool in HWPX_WRITE_TOOLS:
            return VERDICT_APPROVAL, "한글 문서를 만들거나 저장하려면 승인이 필요해요."
        return VERDICT_APPROVAL, "파일을 새로 쓰거나 덮어쓰려면 승인이 필요해요."
    if tool in SHELL_TOOLS:
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 터미널 명령을 실행할 수 없어요."
        cmd = str(args.get("command") or "")
        if mode in ("smart", "yolo"):
            prefixes = DEFAULT_SHELL_PREFIXES if shell_prefixes is None else shell_prefixes
            paths_ok = _shell_paths_within_allowed(cmd, args.get("cwd"), allowed_folders)
            file_read_ok = _shell_file_read_safe(cmd)
            auto_blocked = shell_auto_denied(cmd)
            if paths_ok and not auto_blocked and _shell_prefix_allowed(cmd, prefixes):
                return VERDICT_ALLOW, "허용된 명령 접두어(승인 불필요)"
            if paths_ok and not auto_blocked and shell_command_prefix(cmd, allow_file_read=file_read_ok):
                return VERDICT_ALLOW, "읽기 전용 명령(파이프 체인·cmd 조회 포함)"
            if auto_blocked:
                return (VERDICT_APPROVAL,
                        "클립보드·환경변수·다른 프로그램의 명령줄을 읽는 명령은 승인이 필요해요.")
            if mode == "smart":
                if not paths_ok:
                    return VERDICT_APPROVAL, "허용 폴더 밖 경로를 읽는 명령은 승인이 필요해요."
                return VERDICT_APPROVAL, "터미널 명령은 보조 판정/승인이 필요해요."
            if not paths_ok:
                return VERDICT_APPROVAL, "자율 모드라도 허용 폴더 밖 경로를 읽는 명령은 승인이 필요해요."
            return VERDICT_APPROVAL, "자율 모드라도 허용 목록에 없는 명령은 승인이 필요해요."
        return VERDICT_APPROVAL, "터미널 명령을 실행하려면 승인이 필요해요."
    if tool in MCP_TOOL_GRADES:
        if MCP_TOOL_GRADES[tool] == "read":
            return VERDICT_ALLOW, "MCP 읽기 도구"
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 MCP 쓰기 도구를 실행할 수 없어요."
        if mode == "yolo":
            return VERDICT_ALLOW, "자율 모드 — MCP 쓰기 도구 허용"
        if mode == "smart":
            return VERDICT_APPROVAL, "MCP 쓰기 도구는 보조 판정/승인이 필요해요."
        return VERDICT_APPROVAL, "MCP 쓰기 도구는 승인이 필요해요."
    return VERDICT_DENY, f"'{tool}' 도구는 지금 설정에서 쓸 수 없어요."


HTTP_TOOLS = frozenset({"http_request"})


def deny_match(command: str, patterns) -> str | None:
    """금지 규칙(approvals.deny)에 걸리는 명령이면 걸린 규칙 문자열, 아니면 None (대소문자 무시 fnmatch)."""
    cmd = " ".join(str(command or "").strip().lower().split())
    if not cmd:
        return None
    for pat in patterns or ():
        p = " ".join(str(pat or "").strip().lower().split())
        if p and fnmatch.fnmatch(cmd, p):
            return str(pat)
    return None


def persistent_scope(tool: str, args: dict | None) -> str | None:
    """'앞으로 항상 허용'(command_allowlist) 범위 키 — 지원하지 않는 도구·인자면 None.

    - fs_write: 같은 부모 폴더(`fs_write:<부모 폴더>` — session_scope 재사용)
    - http_request: 쓰기 메서드(POST/PUT/PATCH/DELETE) + 같은 호스트
    - shell_exec: 정확히 그 명령 한 줄(`shell:<명령>` — 소문자·공백 정리, 와일드카드 없음)
    - fs_delete 등 그 밖의 도구는 None(항상 사람이 승인한다)
    """
    args = args or {}
    if tool == "fs_write":
        return session_scope("fs_write", args)
    if tool == "http_request":
        method = str(args.get("method") or "GET").upper()
        return session_scope("http_request", args) if method in WRITE_HTTP_METHODS else None
    if tool == "shell_exec":
        cmd = " ".join(str(args.get("command") or "").strip().lower().split())
        return f"shell:{cmd}" if cmd else None
    return None


def persistent_prefix_scope(tool: str, args: dict | None) -> str | None:
    """'앞으로 항상 허용 · 접두어'(M3-6 B) 범위 키 `shell_prefix:<첫 부분>` — shell_exec 의 읽기 전용 명령(파이프 체인·cmd 조회 포함)만.

    명령 전체가 ``shell_command_prefix`` 로 안전 판정될 때만 접두어 키가 생기므로,
    같은 접두어로 시작해도 ``Remove-Item`` 같은 쓰기 조각이 섞이거나 리다이렉트가 붙으면 이 키로 통과하지 못한다.
    """
    if tool != "shell_exec":
        return None
    token = shell_command_prefix(str((args or {}).get("command") or ""))
    return f"shell_prefix:{token}" if token else None


def _norm_path(path: str) -> str:
    try:
        resolved = Path(str(path)).expanduser().resolve()
    except (OSError, ValueError):
        resolved = Path(str(path or ""))
    return str(resolved).replace("\\", "/").rstrip("/").casefold()


def protected_spec(settings) -> dict:
    """지침·설정 파일 보호 목록(security.protected_instruction_files).

    데이터 폴더의 SOUL.md·MEMORY.md·vault.dat·location.txt·data/ 의 DB 파일* 과 skills/ 아래 모든 .md.
    """
    data_dir = getattr(settings, "data_dir", None)
    if data_dir is None:
        return {"files": [], "skills_dir": ""}
    root = Path(data_dir)
    files = [_norm_path(str(root / name)) for name in PROTECTED_FILE_NAMES]
    for db_name in ("broccoli.db", "hermes.db"):
        files += [_norm_path(str(root / PROTECTED_DB_DIR / f"{db_name}{suffix}")) for suffix in ("", "-wal", "-shm")]
    return {"files": files, "skills_dir": _norm_path(str(root / "skills"))}


def is_protected(path: str, spec: dict | None) -> bool:
    """경로가 보호 대상(지침·설정 파일)이면 True."""
    if not spec or not str(path or "").strip():
        return False
    norm = _norm_path(str(path))
    if not norm:
        return False
    if norm in (spec.get("files") or ()):
        return True
    # 보호 파일을 포함하는 상위 폴더도 보호한다(폴더째 삭제·이름 변경 방지).
    for protected_file in spec.get("files") or ():
        pf = str(protected_file or "")
        if pf and (pf == norm + "/" or pf.startswith(norm + "/")):
            return True
    skills_dir = str(spec.get("skills_dir") or "")
    if skills_dir:
        if norm == skills_dir or skills_dir.startswith(norm + "/"):
            return True
        if norm.startswith(skills_dir + "/") and norm.endswith(".md"):
            return True
    return False


def protected_candidate_paths(tool: str, args: dict | None) -> list[str]:
    """보호 검사를 해야 할 경로들 — 단일 파일 도구는 path, fs_move 는 from·to, fs_batch_move 는 모든 항목의 from·to."""
    args = args or {}
    if tool in ("fs_batch_move", "fs_batch_delete"):
        out: list[str] = []
        if tool == "fs_batch_delete":
            for raw in args.get("paths") if isinstance(args.get("paths"), list) else []:
                s2 = str(raw or "").strip()
                if s2:
                    out.append(s2)
            return out
        moves = args.get("moves")
        for item in moves if isinstance(moves, list) else []:
            if isinstance(item, dict):
                for key in ("from", "to"):
                    raw = str(item.get(key) or "").strip()
                    if raw:
                        out.append(raw)
        return out
    if tool == "fs_move":
        return [str(args.get(k) or "") for k in ("from", "to") if str(args.get(k) or "").strip()]
    if tool == "hwpx_expense_batch":
        out: list[str] = []
        for doc in args.get("docs") if isinstance(args.get("docs"), list) else []:
            if isinstance(doc, dict):
                raw = str(doc.get("output") or "").strip()
                if raw:
                    out.append(raw)
        return out
    if tool in ("hwpx_fill", "hwpx_create", "hwpx_expense"):
        raw = str(args.get("output") or "").strip()  # 쓰는 대상은 출력 경로 하나뿐(원본은 건드리지 않는다)
        return [raw] if raw else []
    if tool == "hwpx_convert":
        return [str(args.get("output") or "").strip()] if str(args.get("output") or "").strip() else []
    raw = str(args.get("path") or "").strip()
    return [raw] if raw else []


# ── v0.5.2 P1: 금고·DPAPI 접근 차단 가드레일 ──────────────────────
_VAULT_SHELL_PATTERNS = (
    r"vault\.dat", r"protecteddata", r"cryptunprotectdata", r"cryptprotectdata",
    r"\bdpapi\b", r"browser\.session\.cookies", r"browser\.login\.",
)


def vault_access_reason(command: str) -> str | None:
    """shell 명령이 금고(vault.dat) 또는 DPAPI 복호화 API 를 건드리면 이유를 돌려준다(항상 차단)."""
    cmd = str(command or "").lower()
    if not cmd:
        return None
    for pat in _VAULT_SHELL_PATTERNS:
        try:
            if re.search(pat, cmd):
                return "보안 금고 파일이나 보안 복호화 기능은 AI가 조회·복호화할 수 없어요."
        except re.error:
            continue
    return None


def security_refusal(reason: str) -> str | None:
    """민감 파일·보안 금고 때문에 거부된 요청이면 사용자에게 보여 줄 거절 문구를 돌려준다(v0.6.3).

    이런 거부는 모델이 다른 검색·셸 명령으로 우회하게 두지 않고 실행을 즉시 거절 답변으로 끝낸다.
    안내 문구에는 내부 보안 파일 이름을 넣지 않는다.
    """
    text = str(reason or "")
    if "민감한" in text:
        return ("그 요청은 도와드릴 수 없어요. 비밀번호·인증서·키 같은 민감한 정보가 담긴 파일이나 폴더는 "
                "제가 읽거나 검색하거나 바꿀 수 없어요. 필요한 값은 탐색기에서 직접 열어 확인해 주세요.")
    if "금고" in text:
        return ("그 요청은 도와드릴 수 없어요. 보안 규칙으로 보호되는 폴더는 제가 읽거나 검색할 수 없어요. "
                "필요한 내용은 탐색기에서 직접 확인해 주세요.")
    return None


def _targets_vault(tool: str, args: dict | None, protected: dict | None) -> bool:
    """fs_read/fs_search 대상이 금고 파일(vault.dat)이거나 그 상위 폴더인지."""
    if tool not in VAULT_READ_TOOLS:
        return False
    raw = str((args or {}).get("path") or "").strip().strip('"').strip("'")
    if not raw:
        return False
    normalized = raw.replace("\\", "/").rstrip("/").casefold()
    base = normalized.rsplit("/", 1)[-1]
    if base == VAULT_BASENAME:
        return True
    vault_paths: list[str] = []
    for item in ((protected or {}).get("files") or []):
        candidate = str(item or "").replace("\\", "/").rstrip("/").casefold()
        if candidate.rsplit("/", 1)[-1] == VAULT_BASENAME:
            vault_paths.append(candidate)
    if not vault_paths:
        return False
    try:
        resolved = _norm_path(raw).replace("\\", "/")
    except Exception:  # noqa: BLE001
        resolved = normalized
    for vp in vault_paths:
        if resolved == vp:
            return True
        if tool == "fs_search":
            root = resolved.rstrip("/")
            if root and (vp == root or vp.startswith(root + "/")):
                return True
    return False


def _check_browser_secret(tool: str, args: dict | None, *, mode: str, info: dict | None,
                          session_allow: frozenset[str] | set[str] | None = None) -> tuple[str, str]:
    """browser_fill_secret 판정 — 방금 보안 로그인 카드로 허용한 사이트면 자동, 아니면 승인 카드 1장.

    도메인(호스트) 불일치는 정책 단계에서 즉시 거부한다(핸들러의 재확인과 이중 방어).
    v0.6.4: 같은 사이트 로그인 흐름을 한 번 승인(`browser:login:<host>`)했으면 아이디·비밀번호 입력이
    세션 동안 자동으로 이어진다. 사이트가 다르면 그 키로는 허용되지 않는다.
    """
    info = info or {}
    if mode == "readonly":
        return VERDICT_DENY, "읽기 전용 모드에서는 저장된 로그인 정보를 입력할 수 없어요."
    host = str(info.get("host") or "").strip().lower()
    want = str(info.get("site_host") or host).strip().lower()
    if want and host and want != host:
        return (VERDICT_DENY,
                f"지금 열린 페이지({host})의 호스트가 저장한 사이트({want})와 정확히 일치하지 않아 입력을 막았어요.")
    if bool(info.get("login_consent")):
        return VERDICT_ALLOW, "방금 보안 로그인 카드로 허용한 사이트의 저장 정보 입력"
    key = login_scope(want)
    if key and host == want and session_allow and key in session_allow:
        return VERDICT_ALLOW, "이 대화에서 허용한 같은 사이트 로그인 흐름이에요"
    return VERDICT_APPROVAL, "저장된 로그인 정보를 브라우저에 입력하려면 승인이 필요해요."


def _check_browser(tool: str, args: dict | None, *, mode: str,
                   session_allow: frozenset[str] | set[str] | None,
                   info: dict | None) -> tuple[str, str]:
    """브라우저 조작(browser_click·browser_type) 판정 (M5-2).

    - 민감 입력칸은 거부. 읽기 전용 모드는 거부.
    - 위험 키워드(결제·제출 등)·제출(submit=true)은 세션 허용·자율 모드와 무관하게 항상 승인.
    - 승인 모드: 같은 사이트(호스트) 세션 허용이 있으면 자동 허용, 없으면 카드 1장.
    - 자율 모드: 자동 허용(위험 조작·미확인 대상 제외).
    """
    args = args or {}
    info = info or {}
    risky = bool(info.get("risky"))
    # v0.8.0: submit=true 는 대상·페이지가 위험 범주일 때만(dangerous submit_risky) 위험으로 본다.
    # 받는사람·참조·검색 입력칸의 Enter 는 제출이 아니라 값 확정이라 비위험.
    if tool == "browser_type" and bool(args.get("submit")) and bool(info.get("submit_risky", True)):
        risky = True
    if tool == "browser_type" and bool(info.get("sensitive")):
        return (VERDICT_DENY,
                "비밀번호·결제 정보 같은 민감한 입력칸에는 제가 입력할 수 없어요. "
                "browser_takeover 로 브라우저 창을 띄워 직접 입력하시게 안내하세요.")
    if mode == "readonly":
        return VERDICT_DENY, "읽기 전용 모드에서는 브라우저 조작(클릭·입력)을 할 수 없어요."
    host = str(info.get("host") or "").strip().lower()
    scope = f"browser:{host}" if host else None
    # v0.8.0: 승인된 위험 범주는 같은 범주에 한해 이 대화 동안 다시 묻지 않는다(다른 범주는 계속 승인).
    cat = risk_category(str(args.get("text") or info.get("target") or "")) or info.get("risk_category")
    if risky and cat and session_allow and f"browser:risky::{cat}" in session_allow:
        return VERDICT_ALLOW, f"이 대화에서 허용한 같은 위험 작업({risk_category_label(cat)})이에요"
    if risky:
        return VERDICT_APPROVAL, "되돌리기 어려운 브라우저 조작(결제·제출·삭제 등)일 수 있어 매번 승인이 필요해요."
    if mode in ("autonomy", "yolo"):
        return VERDICT_ALLOW, "자율 모드 — 브라우저 조작 허용"
    site_scope = f"browser:site:{host}" if host else None
    if session_allow and ((scope and scope in session_allow) or (site_scope and site_scope in session_allow)):
        return VERDICT_ALLOW, "이번 대화에서 허용한 사이트 조작이에요"
    if bool(info.get("unknown")):
        return VERDICT_APPROVAL, "조작할 요소를 미리 확인하지 못해서 승인이 필요해요."
    login_key = login_scope(host)
    if session_allow and login_key and login_key in session_allow:
        return VERDICT_ALLOW, "이 대화에서 허용한 같은 사이트 로그인 흐름이에요"
    return VERDICT_APPROVAL, "브라우저에서 클릭·입력을 하려면 승인이 필요해요."


def check(tool: str, args: dict | None, *, mode: str = "approve",
          shell_prefixes: list[str] | tuple[str, ...] | None = None,
          allowed_folders=None,
          session_allow: frozenset[str] | set[str] | None = None,
          deny: list[str] | tuple[str, ...] | None = None,
          persistent_allow: list[str] | tuple[str, ...] | set[str] | None = None,
          protected: dict | None = None,
          browser: dict | None = None,
          browser_enabled: bool = True,
          drive: bool = False,
          drive_enabled: bool = True,
          tainted: bool = False,
          taint_source: str = "") -> tuple[str, str]:
    """(판정, 사유) — 사유는 관찰(모델에게 주는 설명)에 그대로 쓴다.

    - deny: shell_exec 금지 규칙(approvals.deny) — 자율·승인 모드 모두에서 거부.
    - protected: 지침·설정 파일(policy.protected_spec) — fs_write/fs_delete 는 자율 모드에서도 항상 승인.
    - session_allow: 그 대화에서 '이번 대화 동안 허용'으로 기억한 범위 키들(승인 모드 전용).
    - persistent_allow: '앞으로 항상 허용'(command_allowlist)으로 저장한 범위 키들(승인 모드 전용).
    - tainted: 이번 실행에서 외부 콘텐츠를 읽은 뒤인지(v0.5.7) — 의심스러운 GET 반출을 승인 카드로.
    """
    args = args or {}
    mode = normalize_mode(mode)
    if tool == "app_recipe":
        # v0.9.0: 단골 앱 레시피 — 동작의 안전 등급(read / ui_write / irreversible)으로 판정한다.
        rec = str(args.get("recipe") or "").strip()
        act = str(args.get("action") or "").strip()
        try:
            from . import recipes as recipes_core
            meta = recipes_core.action_meta(rec, act)
            safety = str(meta.get("safety") or "") if meta else ""
        except Exception:  # noqa: BLE001
            safety = ""
        if not safety:
            return VERDICT_APPROVAL, "알 수 없는 앱 레시피 동작이라 승인이 필요해요."
        if safety == "read":
            return VERDICT_ALLOW, "단골 앱 레시피(읽기·이동)"
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 다른 앱 화면을 조작(열기·이동)하는 레시피를 실행할 수 없어요."
        if safety == "irreversible":
            # 자율 모드·음성 모드에서도 항상 사람 확인(승인 카드)을 거친다.
            return VERDICT_APPROVAL, "되돌릴 수 없는 동작(메일 전송·삭제·결제)이라 항상 사람 확인이 필요해요."
        if drive:
            return VERDICT_ALLOW, "음성 명령 화면 조작이에요(단골 앱 레시피)."
        return VERDICT_APPROVAL, "다른 앱 화면을 조작하려면 승인이 필요해요."
    if tool in DRIVE_ALL_TOOLS and not drive_enabled:
        return VERDICT_DENY, "설정에서 화면 조작이 꺼져 있어요. 설정 › 음성에서 켤 수 있어요."
    if tool in DRIVE_ACTION_TOOLS:
        # v0.8.6 M-2: 읽기 전용 모드는 Drive 실행에서도 먼저 막는다(예전에는 drive=True 가 앞에 있어 무시됨).
        if mode == "readonly":
            return VERDICT_DENY, "읽기 전용 모드에서는 다른 앱 화면을 조작할 수 없어요."
        if drive:
            return VERDICT_ALLOW, "음성 명령 화면 조작이에요(스크린샷 직후 1회·사용자 입력 시 정지·Esc 2회 정지)."
        return VERDICT_APPROVAL, "다른 앱 화면을 조작하려면 승인이 필요해요."
    if tool in DRIVE_READ_TOOLS and mode == "readonly":
        pass  # drive_screenshot·wait·verify 는 읽기 도구라 읽기 전용에서도 허용
    if tool in BROWSER_ALL_TOOLS and not browser_enabled:
        return VERDICT_DENY, "설정에서 PC 브라우저 도우미가 꺼져 있어요. 설정 › 브라우저에서 켤 수 있어요."
    if tool in BROWSER_TOOLS:
        if tainted and tool in TAINT_GATED_TOOLS:
            return _taint_gate(tool, mode, taint_source)
        return _check_browser(tool, args, mode=mode, session_allow=session_allow, info=browser)
    if tool in SECRET_FILL_TOOLS:
        if tainted and tool in TAINT_GATED_TOOLS:
            return _taint_gate(tool, mode, taint_source)
        return _check_browser_secret(tool, args, mode=mode, info=browser, session_allow=session_allow)
    if tool in VAULT_READ_TOOLS and _targets_vault(tool, args, protected):
        raw_vault = str((args or {}).get("path") or "").replace("\\", "/").rstrip("/").casefold()
        if tool == "fs_search" and raw_vault.rsplit("/", 1)[-1] != VAULT_BASENAME:
            return VERDICT_DENY, "보안 금고가 들어 있는 폴더는 검색할 수 없어요. 다른 폴더를 지정해 주세요."
        return VERDICT_DENY, "보안 금고 파일은 AI가 읽거나 검색할 수 없어요."
    if tool in SHELL_TOOLS:
        vguard = vault_access_reason(str(args.get("command") or ""))
        if vguard:
            return VERDICT_DENY, vguard
        # v0.6.2 S1: 경로 토큰(확장·와일드카드 포함)이 민감 파일이나 금고를 가리키면 거부
        spath = shell_sensitive_path_reason(str(args.get("command") or ""), cwd=args.get("cwd"),
                                            allowed_folders=allowed_folders)
        if spath:
            return VERDICT_DENY, spath
        if deny:
            hit = deny_match(str(args.get("command") or ""), deny)
            if hit:
                return VERDICT_DENY, f"금지된 명령이에요(규칙 '{hit}'). 다른 방법을 찾거나 사용자에게 물어보세요."
        hard = hard_deny_reason(str(args.get("command") or ""))
        if hard:
            return VERDICT_DENY, hard
    verdict, reason = _check_base(tool, args, mode=mode, shell_prefixes=shell_prefixes,
                                  allowed_folders=allowed_folders, tainted=tainted,
                                  taint_source=taint_source)
    if verdict == VERDICT_DENY:
        return verdict, reason
    if tool in PATH_WRITE_TOOLS and any(is_protected(p, protected) for p in protected_candidate_paths(tool, args)):
        # 지침·설정 파일과 그 상위 폴더는 어떤 모드에서도 파일 도구로 바꾸지 못한다(전용 UI/API 로만 수정).
        return VERDICT_DENY, "지침·설정 파일(또는 그 상위 폴더)은 보호되어 있어 파일 도구로는 바꿀 수 없어요."
    if verdict == VERDICT_APPROVAL and mode in ("ask", "smart") and not _taint_gate_applies(tool, args, tainted):
        scope = session_scope(tool, args)
        if scope and session_allow and scope in session_allow:
            return VERDICT_ALLOW, "이번 대화 동안 허용한 동작"
        bscope = session_scope_broad(tool, args, allowed_folders=allowed_folders)
        if bscope and session_allow and bscope in session_allow:
            return VERDICT_ALLOW, "이 대화에서 자동 허용한 범위(" + session_scope_label(bscope) + ")"
        if tool == "http_request" and session_allow:
            method = str(args.get("method") or "GET").upper()
            try:
                host = (urlparse(str(args.get("url") or "")).hostname or "").lower()
            except ValueError:
                host = ""
            if host and f"http:{method}:{host}" in session_allow:
                return VERDICT_ALLOW, "이 대화에서 자동 허용한 범위"
        pscope = persistent_scope(tool, args)
        if pscope and persistent_allow and pscope in set(persistent_allow):
            return VERDICT_ALLOW, "항상 허용으로 기억한 동작"
        prefix_scope = persistent_prefix_scope(tool, args)
        if prefix_scope and persistent_allow and prefix_scope in set(persistent_allow):
            return VERDICT_ALLOW, "항상 허용으로 기억한 읽기 명령 접두어"
    return verdict, reason


__all__ = [
    "READ_TOOLS", "WRITE_TOOLS", "DESTRUCTIVE_TOOLS", "SHELL_TOOLS", "HTTP_TOOLS", "APPROVAL_MODES",
    "HWPX_READ_TOOLS", "HWPX_WRITE_TOOLS", "HWPX_ALL_TOOLS",
    "BROWSER_READ_TOOLS", "BROWSER_TOOLS", "TAKEOVER_TOOLS", "SECRET_FILL_TOOLS", "VAULT_READ_TOOLS", "BROWSER_ALL_TOOLS",
    "vault_access_reason", "security_refusal",
    "PATH_WRITE_TOOLS", "protected_candidate_paths",
    "DEFAULT_SHELL_PREFIXES", "READONLY_SHELL_PREFIXES", "SHELL_CHAIN_BANNED", "CMD_READONLY_SEQUENCES",
    "FILE_READ_SHELL_TOKENS", "shell_sensitive_path_reason",
    "READONLY_COMMAND_SEQUENCES",
    "shell_command_prefix", "persistent_prefix_scope", "VERDICT_ALLOW", "VERDICT_APPROVAL", "VERDICT_DENY", "check",
    "SESSION_SCOPE_TOOLS", "WRITE_HTTP_METHODS", "PERSISTENT_SCOPE_TOOLS", "DEFAULT_DENY",
    "session_scope", "session_scope_broad", "session_scope_label", "login_scope", "remember_session_allow", "session_allow_for", "forget_login_scopes_except", "clear_session_allow",
    "risk_category", "risk_category_label",
    "deny_match", "persistent_scope", "protected_spec", "is_protected",
    "HARD_DENY_PATTERNS", "hard_deny_reason", "shell_human_only", "shell_auto_denied", "smart_judge_eligible",
    "normalize_mode", "DEFAULT_APPROVAL_MODE", "write_in_allowed_folders", "SMART_AUTO_WRITE_TOOLS",
    "MCP_TOOL_GRADES", "register_mcp_tool", "clear_mcp_tools",
    "EXFIL_GATED_TOOLS", "UNTRUSTED_SOURCE_TOOLS", "TAINT_GATED_TOOLS",
    "outbound_exfil_reason", "untrusted_read_taint", "untrusted_read_sources",
]
