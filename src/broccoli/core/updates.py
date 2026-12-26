"""업데이트 확인 + 인앱 원클릭 자동 업데이트 — GitHub Releases 최신 릴리스와 앱 버전 비교 (M3-7 · v0.5.3).

- `updates.check`(기본 true) · `updates.repo`("owner/repo", 기본 `KIMROTT/bro_coli`)
- 업데이트 저장소는 공개 저장소(KIMROTT/bro_coli)다 — MIT 라이선스로 소스 코드와 소개 페이지(GitHub Pages),
  설치 파일(Releases)을 함께 공개한다. Releases 의 최신 비초안·비사전 배포 릴리스에서 설치 파일과 SHA-256 을 읽는다.
- repo 를 비워 두면 네트워크를 부르지 않고 "배포 저장소가 아직 설정되지 않았어요" 안내만 돌려준다.
- 하루 1회 앱 시작 뒤 백그라운드 확인 + 설정 [지금 확인]. 결과는 `updates.last_check` 에 캐시.
- v0.5.3: 새 버전이 있고 릴리스에 `Broccoli-Setup-*.exe` + SHA-256 이 있으면 설정 화면에 [지금 업데이트] 를 띄운다.
  누르면 ① %TEMP%\\broccoli-update 로 설치 파일을 내려받아 SHA-256 검증 → ② 도우미 PowerShell 스크립트를 분리 실행
  (실행 중 Broccoli 종료 → Inno Setup 무음 설치 /VERYSILENT /SUPPRESSMSGBOXES /NORESTART → 임시 설치 파일 삭제 →
  새 Broccoli.exe 실행) → ③ 앱은 스스로 종료한다. 사용자 데이터(%LOCALAPPDATA%\\Broccoli)는 설치 대상이 아니다.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from ..config import APP_VERSION
from ..db import repo

LAST_CHECK_KEY = "updates.last_check"
DEFAULT_REPO = "KIMROTT/bro_coli"   # 공개 저장소(MIT 소스 + 소개 페이지 GitHub Pages + 설치 파일 Releases)
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
CACHE_TTL_MINUTES = 10
CACHE_TTL_HOURS = CACHE_TTL_MINUTES / 60  # 옛 이름 호환(시간 단위)
CHECK_INTERVAL_S = 600
API_URL = "https://api.github.com/repos/{repo}/releases/latest"
FETCH_TIMEOUT = 8.0
NOT_CONFIGURED_MESSAGE = ("배포 저장소가 아직 설정되지 않았어요 — 설정 › 앱 정보에서 업데이트 저장소"
                          "(owner/repo)를 넣으면 새 버전을 확인해요.")
# ── v0.5.3: 자동 업데이트 ─────────────────────────────────────
INSTALLER_NAME_RE = re.compile(r"^Broccoli-Setup-[0-9A-Za-z._-]+\.exe$", re.I)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SHA256_RE = re.compile(r"\b([0-9a-fA-F]{64})\b")
MAX_INSTALLER_BYTES = 300 * 1024 * 1024          # 300MB — 비정상 응답으로 디스크를 채우지 않게
UPDATE_DIR_NAME = "broccoli-update"              # %TEMP% 아래 임시 폴더
# v0.8.6 M-3: 자동 업데이트 설치 파일을 내려받을 수 있는 https 호스트(GitHub Releases 자산 호스트만).
ALLOWED_ASSET_HOSTS = frozenset({"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"})
HELPER_SCRIPT_NAME = "broccoli-update-helper.ps1"
HELPER_LOG_NAME = "broccoli-update-helper.log"
INSTALLER_ARGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/FORCECLOSEAPPLICATIONS"]
_urlopen = urllib.request.urlopen                  # 테스트에서 갈아끼우는 지점


class UpdateError(Exception):
    """네트워크·응답 오류(한국어 메시지)."""


def valid_repo(value) -> bool:
    return isinstance(value, str) and bool(REPO_RE.fullmatch(value.strip()))


def parse_version(text) -> tuple[int, ...] | None:
    raw = str(text or "").strip().lstrip("vV")
    match = re.match(r"^(\d+(?:\.\d+)*)(?:[-+].*)?$", raw)
    if not match:
        return None
    labels = match.group(1).split(".")
    # v0.8.6 L-1: 초장문 숫자 라벨은 int() 변환 전에 거른다(4,300자리 제한 예외 방지).
    if len(labels) > 4 or any(len(part) > 9 for part in labels):
        return None
    try:
        parts = tuple(int(part) for part in labels)
    except (ValueError, OverflowError):
        return None
    # v0.8.4.1 같은 4단계 핫픽스 버전을 지원한다. 기존 3단계 비교 결과는 그대로 유지한다.
    return parts if len(parts) >= 3 else parts + (0,) * (3 - len(parts))


def is_newer(latest, current) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if a is None or b is None:
        return False
    size = max(len(a), len(b))
    a = a + (0,) * (size - len(a))
    b = b + (0,) * (size - len(b))
    return a > b


def _fetch_latest(repo_id: str, etag: str = "") -> dict:
    """GitHub Releases latest API 호출(인증 없음). ETag 가 있으면 If-None-Match 로 조건부 요청한다.

    304(변경 없음)면 {"__not_modified__": True} 를 돌려준다. 실패하면 UpdateError.
    """
    url = API_URL.format(repo=repo_id)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"Broccoli/{APP_VERSION}"}
    if str(etag or "").strip():
        headers["If-None-Match"] = str(etag).strip()
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:  # noqa: S310 — 고정 https 주소
            raw = resp.read().decode("utf-8", "replace") or "{}"
            payload = json.loads(raw)
            tag = str(getattr(resp, "headers", {}).get("ETag") or "")
            if isinstance(payload, dict) and tag:
                payload["__etag__"] = tag
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return {"__not_modified__": True}
        if exc.code == 404:
            raise UpdateError("저장소를 찾을 수 없어요 — 업데이트 저장소(owner/repo) 값을 확인해 주세요.") from None
        if exc.code == 403:
            raise UpdateError("확인 요청이 너무 잦아요. 잠시 뒤 다시 시도해 주세요.") from None
        raise UpdateError(f"업데이트 서버가 오류를 돌려줬어요(HTTP {exc.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise UpdateError("업데이트를 확인하지 못했어요 — 인터넷 연결을 확인해 주세요.") from None
    if not isinstance(payload, dict):
        raise UpdateError("업데이트 서버 응답을 이해하지 못했어요.")
    return payload


def _cached(conn) -> dict | None:
    raw = repo.get_setting(conn, LAST_CHECK_KEY, None)
    return raw if isinstance(raw, dict) else None


def _fresh(cache: dict | None, repo_id: str, now: datetime) -> bool:
    if not isinstance(cache, dict) or cache.get("repo") != repo_id:
        return False
    try:
        at = datetime.fromisoformat(str(cache.get("checked_at")))
    except (TypeError, ValueError):
        return False
    return 0 <= (now - at).total_seconds() < CACHE_TTL_MINUTES * 60


def configured_repo(conn) -> str:
    """비어 있거나 공백뿐인 저장값은 항상 기본 배포 저장소(KIMROTT/bro_coli)로 해석한다."""
    raw = str(repo.get_setting(conn, "updates.repo", DEFAULT_REPO) or "").strip()
    return raw or DEFAULT_REPO


def releases_url(repo_id: str) -> str:
    return f"https://github.com/{repo_id}/releases" if valid_repo(repo_id) else ""


def _status_from(conn, cache: dict | None, *, error: str = "") -> dict:
    repo_id = configured_repo(conn)
    enabled = bool(repo.get_setting(conn, "updates.check", True))
    out = {"configured": valid_repo(repo_id), "enabled": enabled, "current": APP_VERSION, "repo": repo_id,
           "releases_url": releases_url(repo_id),
           "latest": None, "has_update": False, "url": "", "name": "", "published_at": "", "notes": "",
           "checked_at": None, "error": error, "message": "",
           # v0.5.3: 인앱 원클릭 자동 업데이트 — 설치 파일 자산·SHA-256·설치 EXE 여부
           "asset": None, "installable": is_installed_app(), "can_self_update": False}
    if not out["configured"]:
        out["message"] = NOT_CONFIGURED_MESSAGE
        return out
    if isinstance(cache, dict) and cache.get("repo") == repo_id and cache.get("latest"):
        for key in ("latest", "has_update", "url", "name", "published_at", "notes", "checked_at", "asset"):
            if key in cache:
                out[key] = cache[key]
        out["has_update"] = bool(out["has_update"]) and is_newer(out["latest"], APP_VERSION)
    asset = out.get("asset") if isinstance(out.get("asset"), dict) else None
    out["asset"] = asset if (asset and asset.get("name") and asset.get("url")) else None
    out["can_self_update"] = bool(
        out["has_update"] and out["installable"] and out["asset"]
        and safe_asset_url(str(out["asset"].get("url") or ""))
        and bool(HEX64_RE.fullmatch(str(out["asset"].get("sha256") or "").lower() or ""))
    )
    if error:
        out["message"] = error if not out["latest"] else "업데이트를 확인하지 못했어요 — 지난 확인 결과를 보여 줘요."
    elif out["latest"]:
        out["message"] = (f"새 버전 v{out['latest']} 가 나왔어요 (지금 v{APP_VERSION})" if out["has_update"]
                          else f"최신 버전이에요 (v{APP_VERSION})")
    else:
        out["message"] = "아직 확인하지 않았어요 — [업데이트 확인]을 눌러 주세요."
    return out


def _sync_cache_version(conn, cache: dict | None) -> dict | None:
    """캐시가 다른 앱 버전에서 만들어진 것이면 현재 버전 기준으로 다시 계산해 저장한다.

    v0.7.5: 업데이트 후에도 예전 버전 기준 has_update 가 남지 않게 하고, 앱 시작 시
    새 버전 기준으로 현재 버전·새 버전 여부를 다시 맞춘다.
    """
    if not isinstance(cache, dict) or cache.get("app_version") == APP_VERSION:
        return cache
    updated = dict(cache)
    updated["app_version"] = APP_VERSION
    latest = updated.get("latest")
    updated["has_update"] = bool(latest) and is_newer(latest, APP_VERSION)
    try:
        repo.set_setting(conn, LAST_CHECK_KEY, updated)
    except Exception:  # noqa: BLE001 — 캐시 저장 실패가 상태 조회를 막지 않게
        pass
    return updated


def status(conn) -> dict:
    cache = _cached(conn)
    repo_id = configured_repo(conn)
    cache = cache if isinstance(cache, dict) and cache.get("repo") == repo_id else None
    cache = _sync_cache_version(conn, cache)
    return _status_from(conn, cache, error=str(cache.get("error") or "") if cache else "")


def check(conn, *, force: bool = False) -> dict:
    """확인(캐시 24h 재사용, force 면 재조회). 네트워크 실패는 마지막 성공 결과를 유지한다."""
    repo_id = configured_repo(conn)
    if not valid_repo(repo_id):
        return _status_from(conn, None)
    now = datetime.now(repo.KST)
    cache = _cached(conn)
    cache = cache if isinstance(cache, dict) and cache.get("repo") == repo_id else None
    cache = _sync_cache_version(conn, cache)
    if not force and _fresh(cache, repo_id, now):
        return _status_from(conn, cache, error=str(cache.get("error") or ""))
    etag = str((cache or {}).get("etag") or "")
    try:
        payload = _fetch_latest(repo_id, etag=etag)
    except UpdateError as exc:
        # 실패해도 마지막 성공 결과(있으면)는 남긴다 — error 만 덧붙여 저장
        kept = dict(cache) if cache else {"repo": repo_id, "checked_at": None, "latest": None}
        kept["error"] = str(exc)
        repo.set_setting(conn, LAST_CHECK_KEY, kept)
        return _status_from(conn, kept, error=str(exc))
    if isinstance(payload, dict) and payload.get("__not_modified__"):
        # 304: 내용은 그대로, 확인 시각만 갱신해 10분 캐시를 유지한다(본문 0, GitHub 한도 절약).
        if cache:
            kept = dict(cache)
            kept["checked_at"] = now.isoformat(timespec="seconds")
            kept["app_version"] = APP_VERSION
            kept["error"] = ""
            kept["etag"] = etag
            repo.set_setting(conn, LAST_CHECK_KEY, kept)
            return _status_from(conn, kept, error="")
        payload = {}
    new_etag = str(payload.pop("__etag__", "") or "") if isinstance(payload, dict) else ""
    tag = str(payload.get("tag_name") or "").strip()
    latest = tag.lstrip("vV") if parse_version(tag) else None
    record = {
        "repo": repo_id, "app_version": APP_VERSION,
        "checked_at": now.isoformat(timespec="seconds"), "latest": latest,
        "has_update": bool(latest and is_newer(latest, APP_VERSION)),
        "url": str(payload.get("html_url") or ""), "name": str(payload.get("name") or tag),
        "published_at": str(payload.get("published_at") or ""),
        "notes": str(payload.get("body") or "")[:500], "error": "",
        "etag": new_etag or etag,
        # v0.5.3: 자동 업데이트용 설치 파일 자산(Broccoli-Setup-*.exe)과 SHA-256
        "asset": _resolve_asset(payload, latest),
    }
    repo.set_setting(conn, LAST_CHECK_KEY, record)
    return _status_from(conn, record, error="")


# ── v0.5.3: 인앱 원클릭 자동 업데이트 ────────────────────────────
def is_installed_app() -> bool:
    """설치된 EXE(PyInstaller 번들)로 실행 중인지 — EXE 자기 교체·재실행은 이때만 허용한다."""
    return bool(getattr(sys, "frozen", False))


def app_exe_path() -> str:
    """지금 실행 중인 앱 EXE 경로(설치판일 때). 설치 후 도우미가 다시 실행할 경로다."""
    return str(Path(sys.executable).resolve()) if is_installed_app() else ""


def safe_asset_url(url: str) -> bool:
    """다운로드 주소는 https 만 — 로컬 루프백(http://127.0.0.1·localhost·::1)은 테스트용으로만 허용한다.

    v0.6.2 S7: urlparse 로 scheme·hostname 을 정확히 비교한다(`http://localhost.evil.example` 거부).
    """
    from urllib.parse import urlparse

    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if scheme == "https":
        return host in ALLOWED_ASSET_HOSTS  # v0.8.6 M-3: GitHub 배포 호스트만 허용
    if scheme == "http":
        return host in ("127.0.0.1", "localhost", "::1")
    return False


def update_dir() -> Path:
    """임시 다운로드 폴더 — %TEMP%\\broccoli-update."""
    return Path(tempfile.gettempdir()) / UPDATE_DIR_NAME


def _asset_sha_from_digest(asset: dict) -> str:
    digest = str(asset.get("digest") or "").strip().lower()
    if digest.startswith("sha256:"):
        digest = digest[7:]
    return digest if HEX64_RE.fullmatch(digest or "") else ""


def _sha_from_text(text: str, filename: str) -> str:
    """`sha256sum` 형식("해시  파일명") 우선 → 없으면 첫 64자리 hex."""
    fname = str(filename or "").lower()
    for line in str(text or "").splitlines():
        m = SHA256_RE.search(line)
        if m and fname and fname in line.lower():
            return m.group(1).lower()
    m = SHA256_RE.search(str(text or ""))
    return m.group(1).lower() if m else ""


def _http_get_text(url: str, timeout: float = FETCH_TIMEOUT) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": f"Broccoli/{APP_VERSION}", "Accept": "text/plain, */*"})
    with _urlopen(req, timeout=timeout) as resp:  # noqa: S310 — GitHub Releases 주소(https)
        return resp.read(65536).decode("utf-8", "replace")


def _resolve_asset(payload: dict, version: str | None) -> dict | None:
    """릴리스 자산에서 설치 파일(Broccoli-Setup-*.exe)과 SHA-256 을 찾는다.

    SHA-256 우선순위: ① 자산 digest("sha256:…" — GitHub Releases API) ② `<파일>.sha256`·`SHA256SUMS.txt` 자산
    ③ 릴리스 노트 본문의 64자리 hex. 못 찾으면 sha256="" → 자동 업데이트 불가(수동 내려받기 안내).
    """
    assets = [a for a in (payload.get("assets") or []) if isinstance(a, dict)]
    exes = [a for a in assets if INSTALLER_NAME_RE.match(str(a.get("name") or ""))
            and safe_asset_url(str(a.get("browser_download_url") or ""))]
    if not exes:
        return None
    want = f"broccoli-setup-{version}.exe".lower() if version else ""
    exes.sort(key=lambda a: (str(a.get("name") or "").lower() != want, str(a.get("name") or "").lower()))
    chosen = exes[0]
    name = str(chosen.get("name") or "")
    sha = _asset_sha_from_digest(chosen)
    if not sha:
        side_names = {f"{name}.sha256".lower(), "sha256sums.txt", "sha256sums"}
        for a in assets:
            if str(a.get("name") or "").lower() in side_names and safe_asset_url(str(a.get("browser_download_url") or "")):
                try:
                    sha = _sha_from_text(_http_get_text(str(a["browser_download_url"])), name)
                except Exception:  # noqa: BLE001 — 보조 해시 파일을 못 받으면 다음 방법으로
                    sha = ""
                if sha:
                    break
    if not sha:
        sha = _sha_from_text(str(payload.get("body") or ""), name)
    try:
        size = int(chosen.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return {"name": name, "url": str(chosen.get("browser_download_url") or ""), "size": size, "sha256": sha}


def download_installer(st: dict, *, dest_dir: Path | None = None, timeout: float = 180.0) -> dict:
    """최신 `Broccoli-Setup-*.exe` 를 %TEMP%\\broccoli-update 로 내려받고 SHA-256 을 검증한다.

    - 해시가 없거나 내려받은 파일의 SHA-256 이 릴리스와 다르면 파일을 지우고 UpdateError(설치 중단).
    - 반환: {"ok", "path", "name", "sha256", "size", "version"}
    """
    asset = st.get("asset") if isinstance(st.get("asset"), dict) else {}
    url = str(asset.get("url") or "")
    sha = str(asset.get("sha256") or "").lower()
    name = str(asset.get("name") or "")
    if not safe_asset_url(url) or not HEX64_RE.fullmatch(sha or ""):
        raise UpdateError("업데이트 파일의 SHA-256 해시를 확인할 수 없어요. 릴리스 페이지에서 직접 내려받아 주세요.")
    if "/" in name or "\\" in name or not INSTALLER_NAME_RE.match(name):
        raise UpdateError("업데이트 파일 이름이 올바르지 않아 설치하지 않았어요.")
    folder = Path(dest_dir) if dest_dir else update_dir()
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name
    part = folder / (name + ".part")
    digest = hashlib.sha256()
    size = 0
    req = urllib.request.Request(url, headers={"User-Agent": f"Broccoli/{APP_VERSION}", "Accept": "application/octet-stream"})
    try:
        with _urlopen(req, timeout=timeout) as resp, open(part, "wb") as fh:  # noqa: S310 — safe_asset_url 확인
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_INSTALLER_BYTES:
                    raise UpdateError("업데이트 파일이 너무 커요 — 내려받기를 중단했어요.")
                digest.update(chunk)
                fh.write(chunk)
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    except Exception:  # noqa: BLE001 — 네트워크 오류는 한국어 안내로
        part.unlink(missing_ok=True)
        raise UpdateError("업데이트 파일을 내려받지 못했어요 — 인터넷 연결을 확인해 주세요.") from None
    got = digest.hexdigest()
    if got != sha:
        part.unlink(missing_ok=True)
        raise UpdateError("내려받은 업데이트 파일의 SHA-256 이 릴리스와 달라 설치를 중단했어요. 다시 시도해 주세요.")
    part.replace(dest)
    for old in folder.glob("Broccoli-Setup-*.exe"):   # 예전에 받아 둔 다른 버전 설치 파일 정리
        if old != dest:
            try:
                old.unlink()
            except OSError:
                pass
    return {"ok": True, "path": str(dest), "name": name, "sha256": got, "size": size, "version": str(st.get("latest") or "")}


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified_installer(st: dict) -> dict | None:
    """%TEMP%\\broccoli-update 에 이미 내려받은 설치 파일이 있고 SHA-256 이 릴리스와 같으면 반환한다(아니면 None)."""
    asset = st.get("asset") if isinstance(st.get("asset"), dict) else {}
    name = os.path.basename(str(asset.get("name") or ""))
    sha = str(asset.get("sha256") or "").lower()
    if not INSTALLER_NAME_RE.match(name) or not HEX64_RE.fullmatch(sha or ""):
        return None
    dest = update_dir() / name
    if not dest.is_file():
        return None
    if _file_sha256(dest) != sha:
        return None
    return {"ok": True, "path": str(dest), "name": name, "sha256": sha, "size": dest.stat().st_size,
            "version": str(st.get("latest") or "")}


def build_helper_script(*, installer_path: str, install_exe: str, app_pid: int, log_path: str) -> str:
    """설치 도우미 PowerShell 스크립트 — ① 실행 중 Broccoli 종료 → ② Inno Setup 무음 설치 →
    ③ 임시 설치 파일 삭제 → ④ 새 Broccoli.exe 실행(실패 시 기존 EXE 있으면 다시 실행).

    경로·PID 는 PowerShell 작은따옴표 리터럴로 스크립트 안에 박는다(인자 따옴표 문제 회피).
    """
    def lit(value) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    # 지금 실행 중인 EXE 가 있는 폴더에 그대로 덮어쓴다(기본 설치 폴더와 같고, 사용자가 다른 폴더에 설치했어도 그 자리에서 교체)
    dir_arg = '/DIR="' + str(Path(install_exe).parent) + '"'
    args_literal = ", ".join(lit(a) for a in (INSTALLER_ARGS + [dir_arg]))
    return "\r\n".join([
        "# broccoli auto-update helper (v0.5.3) — 앱이 스스로 종료된 뒤 실행 중인 EXE 를 바꾸고 다시 실행한다.",
        "$ErrorActionPreference = 'SilentlyContinue'",
        f"$Installer = {lit(installer_path)}",
        f"$InstallExe = {lit(install_exe)}",
        f"$AppPid = {int(app_pid)}",
        f"$LogPath = {lit(log_path)}",
        "function Write-Log([string]$Message) {",
        "  try { Add-Content -LiteralPath $LogPath -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $Message) -Encoding UTF8 } catch {}",
        "}",
        "Write-Log ('helper start pid=' + $AppPid + ' installer=' + $Installer)",
        "# 1) 실행 중인 Broccoli 종료 — 먼저 창을 닫아 정상 종료를 기다리고, 남으면 강제 종료한다",
        "$proc = Get-Process -Id $AppPid -ErrorAction SilentlyContinue",
        "if ($proc) {",
        "  try { $proc.CloseMainWindow() | Out-Null; if (-not $proc.WaitForExit(8000)) { $proc.Kill() } } catch { try { $proc.Kill() } catch {} }",
        "}",
        "Start-Sleep -Milliseconds 600",
        "Get-Process -Name 'Broccoli' -ErrorAction SilentlyContinue | ForEach-Object { try { $_.Kill() } catch {} }",
        "Start-Sleep -Milliseconds 500",
        "# 2) Inno Setup 무음 설치 — 기존 프로그램(이전 EXE 포함)을 덮어쓴다. 사용자 데이터 폴더는 건드리지 않는다",
        "Write-Log 'install start'",
        f"$argsList = @({args_literal})",
        "try { $inst = Start-Process -FilePath $Installer -ArgumentList $argsList -PassThru -Wait; $code = $inst.ExitCode } catch { $code = -1; Write-Log ('install error: ' + $_.Exception.Message) }",
        "Write-Log ('install exit=' + $code)",
        "# 3) 임시 설치 파일 자동 삭제(성공·실패와 무관하게 남기지 않는다)",
        "try { Remove-Item -LiteralPath $Installer -Force } catch {}",
        "# 4) 새 버전 실행 — 설치가 실패했어도 기존 EXE 가 있으면 다시 열어 준다",
        "if (($code -eq 0 -or $code -eq 3010) -and (Test-Path -LiteralPath $InstallExe)) {",
        "  Write-Log ('start new app ' + $InstallExe)",
        "  try { Start-Process -FilePath $InstallExe -WorkingDirectory (Split-Path -Parent $InstallExe) } catch { Write-Log ('start failed: ' + $_.Exception.Message) }",
        "} else {",
        "  Write-Log ('install not completed (exit=' + $code + ') — reopening existing app if present')",
        "  if (Test-Path -LiteralPath $InstallExe) { try { Start-Process -FilePath $InstallExe -WorkingDirectory (Split-Path -Parent $InstallExe) } catch {} }",
        "}",
        "Write-Log 'helper done'",
        "try { Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force } catch {}",
        "",
    ])


def launch_helper(script_path: Path, *, log_path: Path | None = None) -> int:
    """도우미 스크립트를 숨김·분리 실행한다(앱이 곧 종료돼도 계속 실행). 반환: 도우미 PID."""
    if os.name != "nt":
        raise UpdateError("자동 업데이트는 Windows 에서만 지원해요.")
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script_path)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags, startupinfo=si, close_fds=True, cwd=str(Path(script_path).parent))
    return int(proc.pid)


_EXIT_HOOK = None


def set_exit_hook(fn) -> None:
    """창 모드 앱이 스스로 종료할 때 쓰는 훅(창 닫기). 없으면 os._exit."""
    global _EXIT_HOOK
    _EXIT_HOOK = fn


def request_exit(delay: float = 0.7) -> None:
    """설치 도우미가 EXE 를 바꿀 수 있게 앱을 스스로 종료한다(훅이 안 끝나면 2초 뒤 즉시 종료)."""
    def run() -> None:
        time.sleep(delay)
        hook = _EXIT_HOOK
        try:
            if callable(hook):
                hook()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2.0)
        os._exit(0)

    threading.Thread(target=run, name="update-exit", daemon=True).start()


def install_downloaded(downloaded: dict, *, app_pid: int | None = None, install_exe: str | None = None,
                       tmp_dir: Path | None = None, dry_run: bool = False) -> dict:
    """SHA-256 검증을 마친 설치 파일로 자동 업데이트를 시작한다.

    - 도우미 스크립트를 %TEMP%\\broccoli-update 에 만들고 분리 실행한 뒤 앱 종료를 예약한다.
    - dry_run=True 면 스크립트만 만들고 실행·종료하지 않는다(테스트·진단용).
    """
    installer = Path(str(downloaded.get("path") or ""))
    if not installer.is_file() or not INSTALLER_NAME_RE.match(installer.name):
        raise UpdateError("내려받은 설치 파일을 찾을 수 없어요. 다시 시도해 주세요.")
    exe = str(install_exe or app_exe_path())
    if not (is_installed_app() and exe) and not install_exe:
        raise UpdateError("자동 업데이트는 설치된 앱(EXE)에서만 동작해요. 릴리스 페이지에서 설치 파일을 내려받아 주세요.")
    if not exe.lower().endswith(".exe"):
        raise UpdateError("자동 업데이트는 설치된 앱(EXE)에서만 동작해요. 릴리스 페이지에서 설치 파일을 내려받아 주세요.")
    folder = Path(tmp_dir) if tmp_dir else installer.parent
    folder.mkdir(parents=True, exist_ok=True)
    log_path = folder / HELPER_LOG_NAME
    script_path = folder / HELPER_SCRIPT_NAME
    script = build_helper_script(installer_path=str(installer), install_exe=exe,
                                 app_pid=int(app_pid if app_pid is not None else os.getpid()), log_path=str(log_path))
    script_path.write_text(script, encoding="utf-8-sig")   # PowerShell 5.1 이 한글 경로·주석을 UTF-8 로 읽도록 BOM
    helper_pid = 0 if dry_run else launch_helper(script_path, log_path=log_path)
    if not dry_run:
        request_exit()
    return {"ok": True, "version": str(downloaded.get("version") or ""), "helper_pid": helper_pid,
            "script": str(script_path), "log": str(log_path), "installer": str(installer), "install_exe": exe}


def start_check_async(settings, *, interval: float = CHECK_INTERVAL_S,
                      stop_event: threading.Event | None = None) -> threading.Thread | None:
    """앱 시작 뒤 10분마다 백그라운드 확인한다(ETag 조건부 요청, 304 면 캐시 유지).

    stop_event 를 주면 set() 될 때 대기 중 즉시 끝난다(테스트·종료용).
    """
    def run() -> None:
        while True:
            try:
                from ..db.connection import connect
                conn = connect(settings.db_path)
                try:
                    check(conn)
                finally:
                    conn.close()
            except Exception:  # noqa: BLE001
                pass
            if stop_event is not None:
                if stop_event.wait(max(1.0, float(interval))):
                    return
            else:
                time.sleep(max(1.0, float(interval)))

    thread = threading.Thread(target=run, name="update-check", daemon=True)
    thread.start()
    return thread


__all__ = ["LAST_CHECK_KEY", "DEFAULT_REPO", "CACHE_TTL_MINUTES", "CACHE_TTL_HOURS", "CHECK_INTERVAL_S", "API_URL", "NOT_CONFIGURED_MESSAGE", "UpdateError",
           "INSTALLER_NAME_RE", "HEX64_RE", "MAX_INSTALLER_BYTES", "UPDATE_DIR_NAME", "HELPER_SCRIPT_NAME",
           "HELPER_LOG_NAME", "INSTALLER_ARGS",
           "configured_repo", "releases_url", "valid_repo", "parse_version", "is_newer", "status", "check", "start_check_async",
           "is_installed_app", "app_exe_path", "safe_asset_url", "update_dir", "download_installer", "verified_installer",
           "build_helper_script", "launch_helper", "set_exit_hook", "request_exit", "install_downloaded"]
