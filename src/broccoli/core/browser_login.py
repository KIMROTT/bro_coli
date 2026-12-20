"""보안 로그인 자격증명 — AI 비노출 DPAPI 금고 저장 (v0.5.2 P1).

- 사이트(호스트)별 아이디·비밀번호를 기존 내장 DPAPI 금고(`vault.dat`)에 `browser.login.<host>` 이름으로 암호화 저장한다.
- 값은 백엔드에서만 꺼내 브라우저 입력에 쓰며 LLM 컨텍스트·대화 메시지·이벤트·로그·DB 어디에도 남기지 않는다.
- `.env`·외부 도구 없이 기존 금고(`secrets/vault.py`)만 재사용한다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

from ..secrets.vault import Vault, VaultError

KEY_PREFIX = "browser.login."
_HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


class LoginError(ValueError):
    """로그인 자격증명 입력·호스트 형식 오류(값 자체는 메시지에 넣지 않는다)."""


def _vault(data_dir) -> Vault:
    return Vault(Path(data_dir) / "vault.dat")


def normalize_host(value: str) -> str:
    """URL 또는 호스트 문자열 → 소문자 호스트(포트·경로 제거). http/https URL 만 호스트로 인정."""
    raw = str(value or "").strip()
    if not raw:
        raise LoginError("사이트 주소(호스트)가 필요해요.")
    if "://" in raw:
        try:
            parsed = urlparse(raw)
        except ValueError:
            raise LoginError("사이트 주소를 읽지 못했어요.") from None
        if parsed.scheme.lower() not in ("http", "https"):
            raise LoginError("http/https 웹사이트 주소만 로그인을 저장할 수 있어요.")
        host = (parsed.hostname or "").lower()
    else:
        head = raw.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].strip().lower()
        if ":" in head:
            h, _sep, port = head.rpartition(":")
            if not port.isdigit():
                raise LoginError("http/https 웹사이트 주소만 로그인을 저장할 수 있어요.")
            head = h
        host = head
    host = host.strip(".")
    if not host or not _HOST_RE.match(host):
        raise LoginError("사이트 호스트 형식이 올바르지 않아요.")
    return host


def host_of_url(url: str) -> str:
    """URL → 소문자 호스트. http/https 가 아니면 빈 문자열."""
    try:
        parsed = urlparse(str(url or ""))
    except ValueError:
        return ""
    if parsed.scheme.lower() not in ("http", "https"):
        return ""
    return (parsed.hostname or "").lower()


def validate_credentials(username: str, password: str) -> tuple[str, str]:
    """(아이디, 비밀번호) — 앞뒤 공백 정리·길이 제한. 오류 메시지에 값은 넣지 않는다."""
    user = str(username or "").strip()
    pw = str(password or "")
    if len(user) > 200:
        raise LoginError("아이디가 너무 길어요.")
    if len(pw) > 500:
        raise LoginError("비밀번호가 너무 길어요.")
    if not user and not pw:
        raise LoginError("아이디와 비밀번호가 비어 있어요.")
    return user, pw


def save_login(data_dir, host: str, username: str, password: str) -> dict:
    """DPAPI 금고에 저장. 반환값에는 값이 들어가지 않는다(호스트·유무만)."""
    h = normalize_host(host)
    user, pw = validate_credentials(username, password)
    payload = json.dumps({"username": user, "password": pw}, ensure_ascii=False)
    _vault(data_dir).set(KEY_PREFIX + h, payload)
    return {"host": h, "has_username": bool(user), "has_password": bool(pw)}


def get_login(data_dir, host: str) -> dict | None:
    """백엔드 전용 — 금고에서 복호화한 자격증명. 로그·예외에 절대 남기지 않는다."""
    try:
        h = normalize_host(host)
    except LoginError:
        return None
    try:
        raw = _vault(data_dir).get(KEY_PREFIX + h)
    except (VaultError, ValueError, OSError):
        return None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    return {"username": str(data.get("username") or ""), "password": str(data.get("password") or "")}


def has_login(data_dir, host: str) -> bool:
    try:
        h = normalize_host(host)
    except LoginError:
        return False
    try:
        return _vault(data_dir).has(KEY_PREFIX + h)
    except VaultError:
        return False


def delete_login(data_dir, host: str) -> bool:
    try:
        h = normalize_host(host)
    except LoginError:
        return False
    try:
        return bool(_vault(data_dir).delete(KEY_PREFIX + h))
    except (VaultError, OSError):
        return False


def saved_hosts(data_dir) -> list[str]:
    """자격증명이 저장된 호스트 목록(값은 절대 노출하지 않는다)."""
    try:
        names = _vault(data_dir).names()
    except Exception:  # noqa: BLE001
        return []
    return sorted(n[len(KEY_PREFIX):] for n in names if n.startswith(KEY_PREFIX))


def clear_all(data_dir) -> int:
    removed = 0
    for host in saved_hosts(data_dir):
        if delete_login(data_dir, host):
            removed += 1
    return removed


__all__ = [
    "KEY_PREFIX", "LoginError", "normalize_host", "host_of_url", "validate_credentials",
    "save_login", "get_login", "has_login", "delete_login", "saved_hosts", "clear_all",
]
