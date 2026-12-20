"""브라우저 로그인 세션(쿠키) 보존 — v0.5.2 P0.

- CDP `Storage.getCookies` 로 브라우저 전체 쿠키(세션 쿠키 포함)를 읽어 **DPAPI 금고**(`vault.dat`)에
  암호화해 저장하고, 다음 기동 때 `Storage.setCookies` 로 되돌린다. 강제 종료·재시작 뒤에도 쿠키가 남는다.
- 저장·복원 대상은 사용자가 '기억하기'로 동의한 사이트(`browser.remember_hosts`, 호스트 목록)와
  그 상위 도메인 쿠키로 한정한다. 동의한 사이트가 없으면 아무것도 저장하지 않는다.
- 쿠키 값은 로그·예외 메시지·응답에 남기지 않는다(개수만 돌려준다). 금고 파일에는 DPAPI 암호문만 들어간다.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from ..secrets.vault import Vault, VaultError

COOKIES_KEY = "browser.session.cookies"
HOSTS_SETTING = "browser.remember_hosts"
SKIPPED_SETTING = "browser.login_consent_skipped"   # '이번만'을 고른 호스트 — 같은 사이트를 다시 묻지 않는다
_DB_REL = ("data", "broccoli.db")


def _norm_host(value) -> str:
    return str(value or "").strip().lower().rstrip(".")


def _db_path(data_dir) -> Path:
    return Path(data_dir).joinpath(*_DB_REL)


def _vault(data_dir) -> Vault:
    return Vault(Path(data_dir) / "vault.dat")


# ── 동의한 사이트(remember_hosts) ──────────────────────────────
def remembered_hosts(data_dir) -> list[str]:
    """`browser.remember_hosts` 설정(호스트 목록). DB 가 없거나 못 읽으면 '동의 없음'으로 본다."""
    path = _db_path(data_dir)
    if not path.is_file():
        return []
    try:
        from ..db import repo
        from ..db.connection import connect

        conn = connect(path)
        try:
            raw = repo.get_setting(conn, HOSTS_SETTING, [])
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 — 동의 여부를 못 읽으면 안전하게 '없음'
        return []
    out: list[str] = []
    for item in (raw if isinstance(raw, list) else []):
        host = _norm_host(item)
        if host and host not in out:
            out.append(host)
    return out


def list_setting(data_dir, setting: str) -> list[str]:
    path = _db_path(data_dir)
    if not path.is_file():
        return []
    try:
        from ..db import repo
        from ..db.connection import connect

        conn = connect(path)
        try:
            raw = repo.get_setting(conn, setting, [])
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for item in (raw if isinstance(raw, list) else []):
        host = _norm_host(item)
        if host and host not in out:
            out.append(host)
    return out


def set_list_setting(data_dir, setting: str, hosts) -> list[str]:
    clean: list[str] = []
    for item in hosts or []:
        host = _norm_host(item)
        if host and host not in clean:
            clean.append(host)
    from ..db import repo
    from ..db.connection import connect

    conn = connect(_db_path(data_dir))
    try:
        repo.set_setting(conn, setting, clean)
    finally:
        conn.close()
    return clean


def skipped_hosts(data_dir) -> list[str]:
    """'이번만'을 골라 다시 묻지 않기로 한 호스트 목록."""
    return list_setting(data_dir, SKIPPED_SETTING)


def skip_host(data_dir, host: str) -> list[str]:
    host = _norm_host(host)
    hosts = skipped_hosts(data_dir)
    if host and host not in hosts:
        hosts.append(host)
    return set_list_setting(data_dir, SKIPPED_SETTING, hosts)


def set_remembered_hosts(data_dir, hosts) -> list[str]:
    return set_list_setting(data_dir, HOSTS_SETTING, hosts)


def remember_host(data_dir, host: str, remember: bool = True) -> list[str]:
    host = _norm_host(host)
    hosts = remembered_hosts(data_dir)
    if remember and host and host not in hosts:
        hosts.append(host)
    if not remember and host in hosts:
        hosts.remove(host)
    return set_remembered_hosts(data_dir, hosts)


def domain_allowed(domain: str, hosts: list[str]) -> bool:
    """쿠키 도메인(`.naver.com` 등)이 동의한 호스트 또는 그 상위 도메인인지."""
    d = _norm_host(str(domain or "").lstrip("."))
    if not d:
        return False
    for host in hosts:
        h = _norm_host(host)
        if h and (h == d or h.endswith("." + d)):
            return True
    return False


def host_exact(host: str, hosts: list[str]) -> bool:
    """정확한 호스트 일치 — `browser_fill_secret` 도메인 검증용."""
    h = _norm_host(host)
    return bool(h) and h in {_norm_host(x) for x in hosts}


# ── 금고 저장/읽기 (DPAPI) ────────────────────────────────────
def _load_cookies(data_dir) -> list[dict]:
    try:
        raw = _vault(data_dir).get(COOKIES_KEY)
    except (VaultError, ValueError, OSError):
        return []
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    items = data.get("cookies") if isinstance(data, dict) else None
    return [c for c in items if isinstance(c, dict)] if isinstance(items, list) else []


def _store_cookies(data_dir, cookies: list[dict]) -> bool:
    if not cookies:
        return False
    payload = json.dumps({"v": 1, "cookies": cookies}, ensure_ascii=False, separators=(",", ":"))
    try:
        _vault(data_dir).set(COOKIES_KEY, payload)
        return True
    except (VaultError, ValueError, OSError):
        return False


def clear(data_dir) -> bool:
    """금고에 백업된 쿠키를 지운다(브라우저 세션 초기화)."""
    try:
        return bool(_vault(data_dir).delete(COOKIES_KEY))
    except (VaultError, OSError):
        return False


def prune_host(data_dir, host: str) -> int:
    """특정 호스트(및 그 상위 도메인)에 속한 백업 쿠키만 지운다('이번만' 선택 시). 남은 개수를 돌려준다."""
    host = _norm_host(host)
    if not host:
        return len(_load_cookies(data_dir))
    keep = [c for c in _load_cookies(data_dir) if not domain_allowed(str(c.get("domain") or ""), [host])]
    if not keep:
        try:
            _vault(data_dir).delete(COOKIES_KEY)
        except (VaultError, OSError):
            pass
        return 0
    _store_cookies(data_dir, keep)
    return len(keep)


def has_saved(data_dir) -> bool:
    return bool(_load_cookies(data_dir))


def saved_count(data_dir) -> int:
    return len(_load_cookies(data_dir))


def _clean_cookie(c: dict) -> dict | None:
    """CDP CookieParam 으로 되돌릴 수 있는 필드만 추린다."""
    name = str(c.get("name") or "")
    domain = str(c.get("domain") or "")
    if not name or not domain:
        return None
    out: dict = {
        "name": name, "value": str(c.get("value") or ""), "domain": domain,
        "path": str(c.get("path") or "/"), "secure": bool(c.get("secure")),
        "httpOnly": bool(c.get("httpOnly")),
    }
    expires = c.get("expires")
    if expires not in (None, -1, 0):
        try:
            exp = float(expires)
        except (TypeError, ValueError):
            exp = 0.0
        if exp > 0:
            out["expires"] = exp
    if c.get("sameSite") in ("Strict", "Lax", "None"):
        out["sameSite"] = c["sameSite"]
    return out


# ── CDP 연동 (mgr.call 사용) ─────────────────────────────────
def snapshot_via(mgr, data_dir) -> int:
    """브라우저 쿠키를 읽어 동의한 사이트 것만 금고에 저장한다(변경 없으면 다시 쓰지 않는다)."""
    hosts = remembered_hosts(data_dir)
    if not hosts:
        return 0
    try:
        res = mgr.call("Storage.getCookies", {}, timeout=4.0)
    except Exception:  # noqa: BLE001 — CDP 미지원·종료 중이면 조용히 건너뜀
        return 0
    cookies = res.get("cookies") if isinstance(res, dict) else None
    if not isinstance(cookies, list):
        return 0
    keep: list[dict] = []
    for c in cookies:
        if not isinstance(c, dict):
            continue
        if not domain_allowed(str(c.get("domain") or ""), hosts):
            continue
        item = _clean_cookie(c)
        if item:
            keep.append(item)
    if not keep:
        return 0
    if keep == _load_cookies(data_dir):
        return len(keep)
    _store_cookies(data_dir, keep)
    return len(keep)


def restore_via(mgr, data_dir) -> int:
    """금고에 백업된 쿠키(동의한 사이트·미만료)를 브라우저에 되돌린다."""
    hosts = remembered_hosts(data_dir)
    if not hosts:
        return 0
    now = time.time()
    cookies: list[dict] = []
    for c in _load_cookies(data_dir):
        if not domain_allowed(str(c.get("domain") or ""), hosts):
            continue
        expires = c.get("expires")
        if expires not in (None, 0):
            try:
                if float(expires) <= now:
                    continue
            except (TypeError, ValueError):
                pass
        item = _clean_cookie(c)
        if item:
            cookies.append(item)
    if not cookies:
        return 0
    try:
        mgr.call("Storage.setCookies", {"cookies": cookies}, timeout=4.0)
    except Exception:  # noqa: BLE001
        return 0
    return len(cookies)


__all__ = [
    "COOKIES_KEY", "HOSTS_SETTING", "SKIPPED_SETTING", "remembered_hosts", "set_remembered_hosts", "remember_host",
    "list_setting", "set_list_setting", "skipped_hosts", "skip_host",
    "domain_allowed", "host_exact", "clear", "prune_host", "has_saved", "saved_count", "snapshot_via", "restore_via",
]
