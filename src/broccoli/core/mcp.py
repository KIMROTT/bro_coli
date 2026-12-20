"""MCP(Model Context Protocol) 서버 연결 — stdio 우선, Streamable HTTP 2순위 (M2-8).

- 사용자가 등록한 서버만 실행한다(등록 자체가 승인). 발견된 도구는 **기본 꺼짐**.
- 사용자가 도구별로 켜고 승인 등급(읽기 자동 `read` / 쓰기 승인 `write`)을 정한다.
- 켠 도구는 이름 `mcp_<서버별칭>_<도구>` 로 TOOLS 레지스트리에 등록되고(플래너 프롬프트에 자동 포함),
  policy 에는 등급이 기록된다(읽기=자동 허용, 쓰기=승인 카드·자율 모드 허용·읽기 전용 거부).
- 호출은 공식 `mcp` 파이썬 SDK(stdio_client / streamable_http_client + ClientSession)로 하고,
  매 호출마다 연결 → initialize → 호출 → 종료(프로세스 정리)한다. 결과는 redact 후 MAX_RESULT_CHARS 로 자른다.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from ..config import Settings
from ..db import repo
from ..db.connection import connect
from ..secrets.redact import redact
from ..secrets.vault import Vault, VaultError
from ..tools.base import TOOLS, ToolError, ToolSpec, register
from . import policy

REGISTERED_PREFIX = "mcp_"
ALIAS_RE = re.compile(r"^[a-z][a-z0-9_]{1,19}$")
TOOL_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
TRANSPORTS = ("stdio", "http")
APPROVALS = ("read", "write")
MAX_RESULT_CHARS = 20000
PROBE_TIMEOUT_S = 30.0
CALL_TIMEOUT_S = 60.0
MAX_ARGS = 30

_DEVNULL: Any = None


class McpError(Exception):
    """MCP 등록·연결·호출 오류(사용자에게 보여 줄 한국어 메시지)."""


# ── v0.6.2 S5: MCP 비밀값은 금고(named:<이름>)에만 두고 DB·API 에는 참조만 남긴다 ──
SECRET_REF_PREFIX = "vaultref:"
_SECRET_FLAG_WORDS = frozenset({
    "key", "apikey", "token", "secret", "password", "passwd", "pass", "pwd",
    "auth", "credential", "credentials",
})


def _short_id(server_id: str) -> str:
    text = re.sub(r"[^A-Za-z0-9]", "", str(server_id or ""))
    return text[-12:] or "srv"


def _ref_name(server_id: str, suffix: str) -> str:
    return f"mcp_{_short_id(server_id)}_{suffix}"


def _make_ref(name: str) -> str:
    return SECRET_REF_PREFIX + name


def _vault_for(conn, vault=None):
    """금고 객체 — 인자로 받거나 DB 경로 옆(<data_dir>/vault.dat)에서 찾는다."""
    if vault is not None:
        return vault
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        db_file = row["file"] if row is not None and "file" in row.keys() else (row[2] if row else "")
        if db_file:
            path = Path(str(db_file))
            data_dir = path.parent.parent if path.parent.name == "data" else path.parent
            return Vault(data_dir / "vault.dat")
    except Exception:  # noqa: BLE001
        return None
    return None


def _store_secret(vault, name: str, value: str) -> str:
    if vault is None:
        raise McpError("MCP 비밀값은 금고(vault)에 저장해야 해요. 금고를 열 수 없어요.")
    try:
        vault.set("named:" + name, value)
    except (VaultError, ValueError) as exc:
        raise McpError(f"MCP 비밀값을 금고에 저장하지 못했어요: {exc}") from None
    return _make_ref(name)


def _lookup_secret(vault, ref: str) -> str:
    name = ref[len(SECRET_REF_PREFIX):] if ref.startswith(SECRET_REF_PREFIX) else ref
    secret = None
    if vault is not None:
        try:
            secret = vault.get("named:" + name)
        except VaultError as exc:
            raise McpError(f"MCP 비밀값을 금고에서 읽지 못했어요: {exc}") from None
    if secret is None:
        raise McpError("MCP 비밀값을 금고에서 찾을 수 없어요. 설정에서 다시 등록해 주세요.")
    return secret


def _is_secret_flag(token: str) -> bool:
    t = str(token or "").strip()
    if not t.startswith("-"):
        return False
    name = t.lstrip("-").split("=", 1)[0].strip().lower().replace("_", "-")
    if not name:
        return False
    parts = [seg for seg in re.split(r"[-.]", name) if seg]
    return any(part in _SECRET_FLAG_WORDS for part in parts)


def _sanitize_url(server_id: str, url: str, vault) -> str:
    """URL userinfo(user:pass@)를 금고 참조로 바꾼다 — DB 에는 참조만 남는다."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw
    netloc = parts.netloc
    if "@" not in netloc:
        return raw
    userinfo, hostport = netloc.rsplit("@", 1)
    if not userinfo or userinfo.startswith(SECRET_REF_PREFIX):
        return raw
    ref = _store_secret(vault, _ref_name(server_id, "url"), userinfo)
    return urlunsplit((parts.scheme, ref + "@" + hostport, parts.path, parts.query, parts.fragment))


def _sanitize_args(server_id: str, args: list[str], vault) -> list[str]:
    """args 의 --api-key/--token/--password 값(또는 --flag=값)을 금고 참조로 바꾼다."""
    out = [str(a) for a in args or []]
    idx = 0
    i = 0
    while i < len(out):
        tok = out[i]
        if tok.startswith("-") and "=" in tok:
            flag, val = tok.split("=", 1)
            if _is_secret_flag(flag) and val and not val.startswith(SECRET_REF_PREFIX):
                ref = _store_secret(vault, _ref_name(server_id, f"a{idx}"), val)
                idx += 1
                out[i] = f"{flag}={ref}"
            i += 1
            continue
        if _is_secret_flag(tok) and i + 1 < len(out):
            val = out[i + 1]
            if val and not val.startswith("-") and not val.startswith(SECRET_REF_PREFIX):
                ref = _store_secret(vault, _ref_name(server_id, f"a{idx}"), val)
                idx += 1
                out[i + 1] = ref
            i += 2
            continue
        i += 1
    return out


def _resolve_url(url: str, vault) -> str:
    raw = str(url or "").strip()
    if SECRET_REF_PREFIX not in raw:
        return raw
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw
    if "@" not in parts.netloc:
        return raw
    userinfo, hostport = parts.netloc.rsplit("@", 1)
    if userinfo.startswith(SECRET_REF_PREFIX):
        secret = _lookup_secret(vault, userinfo)
        return urlunsplit((parts.scheme, secret + "@" + hostport, parts.path, parts.query, parts.fragment))
    return raw


def _resolve_args(args: list, vault) -> list[str]:
    out: list[str] = []
    for token in args or []:
        s = str(token)
        if SECRET_REF_PREFIX in s:
            if s.startswith(SECRET_REF_PREFIX):
                out.append(_lookup_secret(vault, s))
                continue
            if "=" in s:
                flag, val = s.split("=", 1)
                if val.startswith(SECRET_REF_PREFIX):
                    out.append(flag + "=" + _lookup_secret(vault, val))
                    continue
        out.append(s)
    return out


def _resolve_server(server: dict, vault) -> dict:
    """연결 직전에 금고 참조를 실제 값으로 되돌린 사본을 만든다(원본·로그에는 남기지 않는다)."""
    out = dict(server)
    out["url"] = _resolve_url(str(server.get("url") or ""), vault)
    args = server.get("args") if isinstance(server.get("args"), list) else []
    out["args"] = _resolve_args(args, vault)
    return out


def _mask_ref_text(text: str) -> str:
    if SECRET_REF_PREFIX in text:
        return text.split(SECRET_REF_PREFIX, 1)[0] + "***"
    return text


def _public_url(url: str) -> str:
    """API 목록·응답에는 userinfo 를 통째로 지운 주소만 보여 준다."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw
    if "@" not in parts.netloc:
        return raw
    hostport = parts.netloc.rsplit("@", 1)[1]
    return urlunsplit((parts.scheme, hostport, parts.path, parts.query, parts.fragment))


def _public_args(args: list) -> list[str]:
    """비밀 플래그 값·금고 참조 값을 *** 로 가린다."""
    out: list[str] = []
    items = [str(a) for a in args or []]
    i = 0
    while i < len(items):
        tok = items[i]
        if tok.startswith("-") and "=" in tok:
            flag, val = tok.split("=", 1)
            if _is_secret_flag(flag):
                out.append(f"{flag}=***")
            else:
                out.append(_mask_ref_text(tok))
            i += 1
            continue
        if _is_secret_flag(tok) and i + 1 < len(items) and not items[i + 1].startswith("-"):
            out.append(tok)
            out.append("***")
            i += 2
            continue
        out.append(_mask_ref_text(tok))
        i += 1
    return out


def _has_secret_ref(url: str, args: list) -> bool:
    if SECRET_REF_PREFIX in str(url or ""):
        return True
    return any(SECRET_REF_PREFIX in str(a) for a in args or [])


def _secret_ref_names(url: str, args: list) -> list[str]:
    names: list[str] = []
    texts = [str(url or "")] + [str(a) for a in args or []]
    for text in texts:
        for match in re.finditer(re.escape(SECRET_REF_PREFIX) + r"([A-Za-z0-9_-]+)", text):
            name = match.group(1)
            if name not in names:
                names.append(name)
    return names


# ── DB ───────────────────────────────────────────────────────
def _server_dict(row, *, public: bool = True) -> dict:
    try:
        args = json.loads(row["args_json"] or "[]")
    except (TypeError, ValueError):
        args = []
    args = args if isinstance(args, list) else []
    raw_url = row["url"] or ""
    try:
        url_has_at = bool(raw_url) and "@" in urlsplit(raw_url).netloc
    except ValueError:
        url_has_at = bool(raw_url) and "@" in raw_url
    has_secret = _has_secret_ref(raw_url, args) or url_has_at
    if public:
        return {
            "id": row["id"], "alias": row["alias"], "transport": row["transport"],
            "command": row["command"] or "", "args": _public_args(args),
            "url": _public_url(raw_url), "enabled": bool(row["enabled"]),
            "has_secret": bool(has_secret),
            "status": row["last_status"], "last_error": redact(row["last_error"]) if row["last_error"] else row["last_error"],
            "last_checked_at": row["last_checked_at"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        }
    return {
        "id": row["id"], "alias": row["alias"], "transport": row["transport"],
        "command": row["command"] or "", "args": args,
        "url": raw_url, "enabled": bool(row["enabled"]),
        "has_secret": bool(has_secret),
        "status": row["last_status"], "last_error": row["last_error"],
        "last_checked_at": row["last_checked_at"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def full_name(alias: str, tool_name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_\-]", "_", str(tool_name))
    return f"mcp_{alias}_{safe}"[:80]


def _tool_rows(conn, server_id: str, alias: str) -> list[dict]:
    rows = conn.execute("SELECT * FROM mcp_tools WHERE server_id = ? ORDER BY name", (server_id,)).fetchall()
    out = []
    for row in rows:
        try:
            schema = json.loads(row["input_schema_json"] or "{}")
        except (TypeError, ValueError):
            schema = {}
        out.append({
            "name": row["name"], "full_name": full_name(alias, row["name"]),
            "description": row["description"] or "", "input_schema": schema if isinstance(schema, dict) else {},
            "enabled": bool(row["enabled"]), "approval": row["approval"],
            "discovered_at": row["discovered_at"],
        })
    return out


def list_servers(conn) -> list[dict]:
    out = []
    for row in conn.execute("SELECT * FROM mcp_servers ORDER BY created_at, rowid").fetchall():
        item = _server_dict(row)
        item["tools"] = _tool_rows(conn, row["id"], row["alias"])
        out.append(item)
    return out


def _get_server_raw(conn, server_id: str) -> dict | None:
    """내부용 — 금고 참조가 그대로 든 원본 서버 레코드(API 응답에는 쓰지 않는다)."""
    row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
    if row is None:
        return None
    return _server_dict(row, public=False)


def get_server(conn, server_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
    if row is None:
        return None
    item = _server_dict(row)
    item["tools"] = _tool_rows(conn, server_id, row["alias"])
    return item


def _parse_args(args) -> list[str]:
    if args is None or args == "":
        return []
    if isinstance(args, str):
        try:
            parts = shlex.split(args, posix=True)
        except ValueError:
            parts = args.split()
    elif isinstance(args, (list, tuple)):
        parts = [str(a) for a in args]
    else:
        raise McpError("args 는 문자열 또는 문자열 목록이어야 해요.")
    parts = [p.replace("\x00", "") for p in parts if str(p).strip() != ""][:MAX_ARGS]
    return [p[:500] for p in parts]


def add_server(conn, *, alias, transport: str = "stdio", command: str = "", args=None, url: str = "",
               vault=None) -> dict:
    alias = str(alias or "").strip().lower()
    if not ALIAS_RE.match(alias):
        raise McpError("서버 별칭은 영문 소문자로 시작하는 2~20자(영문 소문자·숫자·밑줄)여야 해요. 예: notes")
    transport = str(transport or "stdio").strip().lower()
    if transport not in TRANSPORTS:
        raise McpError("transport 는 stdio 또는 http 여야 해요.")
    if conn.execute("SELECT 1 FROM mcp_servers WHERE alias = ?", (alias,)).fetchone():
        raise McpError(f"별칭 '{alias}' 인 서버가 이미 있어요.")
    if transport == "stdio":
        command = str(command or "").strip().strip('"')
        if not command:
            raise McpError("stdio 서버는 실행 명령(command)이 필요해요. 예: uv")
        if "\x00" in command:
            raise McpError("command 에 쓸 수 없는 문자가 들어 있어요.")
        arg_list = _parse_args(args)
        url_clean = ""
    else:
        url = str(url or "").strip()
        if not re.match(r"^https?://\S+$", url, flags=re.I):
            raise McpError("http 서버는 http:// 또는 https:// 로 시작하는 주소가 필요해요.")
        command, arg_list, url_clean = "", [], url[:500]
    server_id = repo.new_id("mcp")
    vault_obj = _vault_for(conn, vault)
    if transport == "stdio":
        arg_list = _sanitize_args(server_id, arg_list, vault_obj)
    else:
        url_clean = _sanitize_url(server_id, url_clean, vault_obj)
    now = repo.now_iso()
    conn.execute(
        "INSERT INTO mcp_servers(id, alias, transport, command, args_json, url, enabled, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,1,?,?)",
        (server_id, alias, transport, command, json.dumps(arg_list, ensure_ascii=False), url_clean, now, now),
    )
    return get_server(conn, server_id)


def update_server(conn, server_id: str, *, alias=None, enabled=None, command=None, args=None,
                  url=None, vault=None) -> dict | None:
    existing = get_server(conn, server_id)
    if existing is None:
        return None
    raw_existing = _get_server_raw(conn, server_id) or {}
    sets, params = [], []
    if alias is not None:
        new_alias = str(alias).strip().lower()
        if not ALIAS_RE.match(new_alias):
            raise McpError("서버 별칭은 영문 소문자로 시작하는 2~20자(영문 소문자·숫자·밑줄)여야 해요.")
        other = conn.execute("SELECT id FROM mcp_servers WHERE alias = ? AND id <> ?", (new_alias, server_id)).fetchone()
        if other:
            raise McpError(f"별칭 '{new_alias}' 인 서버가 이미 있어요.")
        sets.append("alias = ?")
        params.append(new_alias)
    if enabled is not None:
        sets.append("enabled = ?")
        params.append(1 if enabled else 0)
    if command is not None or args is not None or url is not None:
        transport = raw_existing.get("transport") or "stdio"
        vault_obj = _vault_for(conn, vault)
        if transport == "http" and url is not None:
            new_url = str(url).strip()
            if not re.match(r"^https?://\S+$", new_url, flags=re.I):
                raise McpError("http 서버는 http:// 또는 https:// 로 시작하는 주소가 필요해요.")
            sets.append("url = ?")
            params.append(_sanitize_url(server_id, new_url[:500], vault_obj))
        elif transport == "stdio":
            if command is not None:
                new_cmd = str(command).strip().strip('"')
                if not new_cmd or "\x00" in new_cmd:
                    raise McpError("stdio 서버는 실행 명령(command)이 필요해요. 예: uv")
                sets.append("command = ?")
                params.append(new_cmd)
            if args is not None:
                parsed = _parse_args(args)
                sets.append("args_json = ?")
                params.append(json.dumps(_sanitize_args(server_id, parsed, vault_obj), ensure_ascii=False))
    if not sets:
        return existing
    sets.append("updated_at = ?")
    params.append(repo.now_iso())
    params.append(server_id)
    conn.execute(f"UPDATE mcp_servers SET {', '.join(sets)} WHERE id = ?", params)
    return get_server(conn, server_id)


def delete_server(conn, server_id: str, *, vault=None) -> bool:
    raw = _get_server_raw(conn, server_id)
    cur = conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
    if cur.rowcount > 0 and raw:
        vault_obj = _vault_for(conn, vault)
        if vault_obj is not None:
            for name in _secret_ref_names(raw.get("url") or "", raw.get("args") or []):
                try:
                    vault_obj.delete("named:" + name)
                except Exception:  # noqa: BLE001 — 금고 정리 실패가 삭제를 막지 않는다
                    pass
    return cur.rowcount > 0


def set_tool(conn, server_id: str, tool_name: str, *, enabled=None, approval=None) -> dict | None:
    srv = get_server(conn, server_id)
    if srv is None:
        return None
    target = next((t for t in srv["tools"] if t["name"] == tool_name), None)
    if target is None:
        return None
    sets, params = [], []
    if enabled is not None:
        sets.append("enabled = ?")
        params.append(1 if enabled else 0)
    if approval is not None:
        grade = str(approval).strip().lower()
        if grade not in APPROVALS:
            raise McpError("approval 은 read(읽기 자동) 또는 write(쓰기 승인) 여야 해요.")
        sets.append("approval = ?")
        params.append(grade)
    if sets:
        params.extend([server_id, tool_name])
        conn.execute(f"UPDATE mcp_tools SET {', '.join(sets)} WHERE server_id = ? AND name = ?", params)
        conn.execute("UPDATE mcp_servers SET updated_at = ? WHERE id = ?", (repo.now_iso(), server_id))
    fresh = get_server(conn, server_id)
    return next((t for t in fresh["tools"] if t["name"] == tool_name), None) if fresh else None


def _clean_schema(schema) -> dict:
    if hasattr(schema, "model_dump"):
        schema = schema.model_dump()
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    return {"type": "object", "properties": props, "required": [str(r) for r in required][:20]}


def save_discovered_tools(conn, server_id: str, discovered: list[dict]) -> list[dict]:
    """발견한 도구를 저장한다 — 이미 있던 도구의 켜짐/승인 등급은 유지, 새 도구는 기본 꺼짐·쓰기 승인."""
    srv = get_server(conn, server_id)
    if srv is None:
        return []
    now = repo.now_iso()
    seen: set[str] = set()
    for raw in discovered or []:
        name = str(raw.get("name") or "").strip()
        if not name or not TOOL_NAME_RE.match(name) or name in seen:
            continue
        seen.add(name)
        description = " ".join(str(raw.get("description") or "").split())[:300]
        schema = _clean_schema(raw.get("inputSchema") or raw.get("input_schema"))
        conn.execute(
            "INSERT INTO mcp_tools(server_id, name, description, input_schema_json, enabled, approval, discovered_at) "
            "VALUES (?,?,?,?,0,'write',?) "
            "ON CONFLICT(server_id, name) DO UPDATE SET description = excluded.description, "
            "  input_schema_json = excluded.input_schema_json, discovered_at = excluded.discovered_at",
            (server_id, name, description, json.dumps(schema, ensure_ascii=False), now),
        )
    for row in conn.execute("SELECT name FROM mcp_tools WHERE server_id = ?", (server_id,)).fetchall():
        if row["name"] not in seen:
            conn.execute("DELETE FROM mcp_tools WHERE server_id = ? AND name = ?", (server_id, row["name"]))
    return _tool_rows(conn, server_id, srv["alias"])


# ── MCP 클라이언트(SDK) ──────────────────────────────────────
def _errlog():
    global _DEVNULL
    if sys.stderr is not None:
        return sys.stderr
    if _DEVNULL is None:
        _DEVNULL = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 — 프로세스 수명 동안 재사용
    return _DEVNULL


@asynccontextmanager
async def _connect(server: dict):
    from mcp import ClientSession

    if server.get("transport") == "http":
        from mcp.client.streamable_http import streamable_http_client

        async with streamable_http_client(server["url"]) as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                yield session
    else:
        from mcp.client.stdio import StdioServerParameters, stdio_client

        params = StdioServerParameters(command=server["command"], args=list(server.get("args") or []))
        async with stdio_client(params, errlog=_errlog()) as (read, write):
            async with ClientSession(read, write) as session:
                yield session


def _flatten_errors(exc: BaseException) -> str:
    parts: list[str] = []
    stack: list[BaseException] = [exc]
    while stack:
        cur = stack.pop(0)
        groups = getattr(cur, "exceptions", None)
        if groups:
            stack.extend(list(groups))
        else:
            text = str(cur).strip()
            if text and text not in parts:
                parts.append(text)
    return "; ".join(parts)[:300] or exc.__class__.__name__


def _run_coro(coro, timeout: float):
    async def guarded():
        return await asyncio.wait_for(coro, timeout)

    try:
        return asyncio.run(guarded())
    except asyncio.TimeoutError:
        raise McpError(f"시간이 초과됐어요({int(timeout)}초). 서버가 응답하지 않아요.") from None
    except McpError:
        raise
    except BaseException as exc:  # noqa: BLE001 — ExceptionGroup 포함해 메시지로 바꾼다
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        raise McpError(_flatten_errors(exc)) from None


async def _probe(server: dict) -> list[dict]:
    async with _connect(server) as session:
        await session.initialize()
        resp = await session.list_tools()
        out = []
        for tool in getattr(resp, "tools", None) or []:
            schema = getattr(tool, "input_schema", None)
            if schema is None:
                schema = getattr(tool, "inputSchema", None)
            out.append({
                "name": str(getattr(tool, "name", "")),
                "description": str(getattr(tool, "description", "") or ""),
                "inputSchema": _clean_schema(schema),
            })
        return out


async def _call(server: dict, tool_name: str, arguments: dict) -> dict:
    async with _connect(server) as session:
        await session.initialize()
        res = await session.call_tool(tool_name, arguments or {})
        parts: list[str] = []
        for item in (getattr(res, "content", None) or []):
            text = getattr(item, "text", None)
            if text is None:
                data = item.model_dump() if hasattr(item, "model_dump") else {}
                text = json.dumps(data, ensure_ascii=False, default=str)
            parts.append(str(text))
        if not parts:
            structured = getattr(res, "structured_content", None)
            if structured is None:
                structured = getattr(res, "structuredContent", None)
            if structured is not None:
                parts.append(json.dumps(structured, ensure_ascii=False, default=str))
        is_error = bool(getattr(res, "is_error", False) or getattr(res, "isError", False))
        return {"text": "\n".join(parts), "is_error": is_error}


def probe_server(server: dict, *, vault=None) -> list[dict]:
    """서버에 연결해 initialize → tools/list 를 확인하고 도구 목록을 돌려준다."""
    target = _resolve_server(server, vault) if vault is not None else server
    return _run_coro(_probe(target), PROBE_TIMEOUT_S)


def call_server_tool(server: dict, tool_name: str, arguments: dict, *, vault=None) -> dict:
    """도구 하나를 호출한다 — 매 호출마다 연결→initialize→tools/call→종료(프로세스 정리)."""
    target = _resolve_server(server, vault) if vault is not None else server
    return _run_coro(_call(target, tool_name, arguments), CALL_TIMEOUT_S)


def probe_and_save(conn, settings: Settings, server: dict) -> dict:
    """연결 테스트: 도구 목록을 발견해 저장(켜짐/등급은 유지)하고 상태를 기록한 뒤 레지스트리를 갱신한다."""
    now = repo.now_iso()
    if server.get("transport") == "http":
        from ..tools.web import is_private_host
        # 로컬 주소 HTTP MCP 도 허용하지만, 사용자가 등록한 서버라는 점만 확인(별도 차단 없음)
        _ = is_private_host  # noqa: F841 — 문서화 목적 import
    raw = _get_server_raw(conn, str(server.get("id") or "")) or server
    try:
        resolved = _resolve_server(raw, _vault_for(conn))
        discovered = probe_server(resolved)
    except McpError as exc:
        message = redact(_flatten_errors(exc))
        conn.execute("UPDATE mcp_servers SET last_status='error', last_error=?, last_checked_at=?, updated_at=? WHERE id=?",
                     (message, now, now, server["id"]))
        sync_tool_registry(settings, conn)
        fresh = get_server(conn, server["id"])
        return {"ok": False, "error": message, "tools": [], "count": 0, "server": fresh}
    tools = save_discovered_tools(conn, server["id"], discovered)
    conn.execute("UPDATE mcp_servers SET last_status='ok', last_error=NULL, last_checked_at=?, updated_at=? WHERE id=?",
                 (now, now, server["id"]))
    sync_tool_registry(settings, conn)
    fresh = get_server(conn, server["id"])
    return {"ok": True, "error": None, "tools": tools, "count": len(tools), "server": fresh}


# ── 레지스트리 연동 ──────────────────────────────────────────
def _make_handler(settings: Settings, server_id: str, tool_name: str):
    def handler(args: dict, ctx) -> dict:
        conn = connect(settings.db_path)
        try:
            srv = get_server(conn, server_id)
            raw = _get_server_raw(conn, server_id)
            vault_obj = _vault_for(conn)
            if raw is not None:
                raw["tools"] = _tool_rows(conn, server_id, raw["alias"])
                srv = raw
        finally:
            conn.close()
        if srv is None or not srv["enabled"]:
            raise ToolError("이 MCP 서버는 꺼져 있거나 삭제됐어요.", "policy")
        tool = next((t for t in srv["tools"] if t["name"] == tool_name), None)
        if tool is None or not tool["enabled"]:
            raise ToolError("이 MCP 도구는 꺼져 있어요.", "policy")
        try:
            resolved = _resolve_server(srv, vault_obj)
            res = call_server_tool(resolved, tool_name, args or {})
        except McpError as exc:
            raise ToolError(f"MCP 서버 '{srv['alias']}' 호출 실패: {exc}", "transient") from None
        text = redact(str(res.get("text") or ""))
        truncated = len(text) > MAX_RESULT_CHARS
        if truncated:
            text = text[:MAX_RESULT_CHARS] + f"\n…(결과가 길어 {MAX_RESULT_CHARS:,}자에서 잘랐어요)"
        if res.get("is_error"):
            raise ToolError(f"MCP 도구가 오류를 돌려줬어요: {text[:500]}", "permanent")
        return {"ok": True, "text": text, "truncated": truncated, "server": srv["alias"], "tool": tool_name}
    return handler


def sync_tool_registry(settings: Settings, conn=None) -> int:
    """DB 의 '켜진' MCP 도구를 TOOLS 레지스트리·정책 등급에 다시 반영한다. 반환: 등록된 도구 수."""
    own = conn is None
    if own:
        conn = connect(settings.db_path)
    try:
        for name in [n for n in list(TOOLS) if n.startswith(REGISTERED_PREFIX)]:
            TOOLS.pop(name, None)
        policy.clear_mcp_tools()
        count = 0
        for srv in list_servers(conn):
            if not srv["enabled"]:
                continue
            for tool in srv["tools"]:
                if not tool["enabled"]:
                    continue
                name = tool["full_name"]
                if name in TOOLS:  # 같은 이름 중복 방지(별칭이 다르면 겹치지 않지만 안전하게)
                    continue
                grade = tool["approval"] if tool["approval"] in APPROVALS else "write"
                schema = _clean_schema(tool["input_schema"])
                register(ToolSpec(
                    name=name,
                    description=(f"[MCP {srv['alias']}] {tool['description'] or tool['name']}")[:500],
                    input_schema=schema,
                    side_effect="read" if grade == "read" else "write",
                    handler=_make_handler(settings, srv["id"], tool["name"]),
                    summarize=lambda a, _s=srv["alias"], _n=tool["name"]: f"MCP {_s} · {_n} 호출",
                    timeout_s=CALL_TIMEOUT_S,
                    idempotent=(grade == "read"),
                ))
                policy.register_mcp_tool(name, grade)
                count += 1
        return count
    finally:
        if own:
            conn.close()


__all__ = [
    "McpError", "TRANSPORTS", "APPROVALS", "MAX_RESULT_CHARS", "REGISTERED_PREFIX",
    "full_name", "list_servers", "get_server", "add_server", "update_server", "delete_server",
    "set_tool", "save_discovered_tools", "probe_server", "call_server_tool", "probe_and_save",
    "sync_tool_registry",
]
