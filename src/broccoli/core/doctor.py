"""상태 진단 — 앱이 제대로 동작할 환경인지 점검한다(M3-4 D5).

- 로컬 점검(항상): 데이터·로그·스킬 폴더 쓰기, DB 열림 + 스키마 버전, 금고 읽기 + 키가 저장된 공급자 수,
  주 모델 설정, 허용 폴더 존재(없는 폴더는 fail 이 아닌 warn).
- live=True: 주 공급자에 실제 연결 테스트(`registry.test_connection`)를 **별도 데몬 스레드**로 돌리고
  `doctor.live_probe_timeout`(기본 10초) 안에 끝나지 않으면 실패로 표시한다.
  자동으로 불리지 않는다 — 설정 화면의 [진단 실행] 버튼(POST /api/doctor)으로만 실행된다.
- 키 원문·last4 는 결과에 절대 넣지 않는다(공급자 수만).
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

from ..config import SCHEMA_VERSION, Settings
from ..db import repo
from ..db.connection import connect
from ..db.migrate import current_version
from ..llm import registry
from ..secrets.vault import Vault, VaultError
from . import skills

DEFAULT_LIVE_TIMEOUT = 10.0

# v0.5.0 확장 1차: 선택 외부 도구 점검 대상(번들 kordoc·Node 는 제외). 없어도 앱은 정상 — warn 으로만 알린다.
EXTERNAL_CLI_TOOLS = ("gh", "himalaya", "gws", "ffmpeg", "pygount", "claude", "codex", "soffice")
EXTERNAL_PY_MODULES = ("docx", "pptx", "openpyxl", "reportlab", "pdfplumber", "pypdfium2",
                       "youtube_transcript_api", "pygount", "rapidocr")


def _external_tools() -> dict:
    """CLI 는 shutil.which, 파이썬 모듈은 importlib.util.find_spec(import 실행 금지)으로만 확인한다."""
    cli = {name: bool(shutil.which(name)) for name in EXTERNAL_CLI_TOOLS}
    modules: dict[str, bool] = {}
    for name in EXTERNAL_PY_MODULES:
        try:
            modules[name] = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            modules[name] = False
    return {"cli": cli, "modules": modules}


def _external_tools_check() -> dict:
    """외부 도구(선택) — 모두 있으면 level ok, 일부 없으면 level warn. ok 는 항상 True(전체 판정 유지)."""
    found = _external_tools()
    missing = [name for name, ok in found["cli"].items() if not ok] + \
              [name for name, ok in found["modules"].items() if not ok]
    total = len(found["cli"]) + len(found["modules"])
    if not missing:
        return _check("external_tools", "외부 도구(선택)", True, "모두 있음", level="ok")
    shown = ", ".join(missing[:6]) + (f" 외 {len(missing) - 6}개" if len(missing) > 6 else "")
    return _check("external_tools", "외부 도구(선택)", True, f"설치됨 {total - len(missing)}/{total} · 없음: {shown}", level="warn")


def _check(cid: str, label: str, ok: bool, detail: str, *, level: str | None = None) -> dict:
    return {"id": cid, "label": label, "ok": bool(ok), "level": level or ("ok" if ok else "fail"), "detail": detail}


def _writable(folder: Path, label: str) -> tuple[bool, str]:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".diag-", dir=str(folder))
        os.close(fd)
        os.unlink(name)
        return True, f"쓰기 가능 ({folder})"
    except OSError as exc:
        return False, f"쓰기 실패: {exc}"


def _vault(settings: Settings, vault: Vault | None = None) -> Vault:
    return vault or Vault(Path(settings.data_dir) / "vault.dat")


def local_checks(settings: Settings, conn, vault: Vault | None = None) -> list[dict]:
    checks: list[dict] = []
    ok, detail = _writable(Path(settings.data_dir), "데이터 폴더")
    checks.append(_check("data_dir", "데이터 폴더", ok, detail))
    ok, detail = _writable(Path(settings.logs_dir), "로그 폴더")
    checks.append(_check("logs_dir", "로그 폴더", ok, detail))
    ok, detail = _writable(skills.skills_dir(settings), "스킬 폴더")
    checks.append(_check("skills_dir", "스킬 폴더", ok, detail))

    try:
        conn.execute("SELECT 1").fetchone()
        version = current_version(conn)
        if version == SCHEMA_VERSION:
            checks.append(_check("db", "데이터베이스", True, f"스키마 v{version}"))
        else:
            checks.append(_check("db", "데이터베이스", False, f"스키마 v{version} (앱은 v{SCHEMA_VERSION} 필요)"))
    except Exception as exc:  # noqa: BLE001 — 진단은 어떤 오류도 결과로 보여 준다
        checks.append(_check("db", "데이터베이스", False, f"열 수 없음: {exc}"))

    try:
        names = set(_vault(settings, vault).names())
        with_key = [pid for pid in registry.PROVIDERS if registry.key_ref(pid) in names]
        checks.append(_check("vault", "API 키 금고", True, f"읽기 가능 · 키가 저장된 공급자 {len(with_key)}개"))
    except (VaultError, OSError) as exc:
        checks.append(_check("vault", "API 키 금고", False, f"읽을 수 없음: {exc}"))

    target = registry.default_target(conn)
    if target:
        checks.append(_check("model", "기본 모델", True, f"{target['provider']} / {target['model']}"))
    else:
        checks.append(_check("model", "기본 모델", False, "설정에서 AI 연결을 먼저 해 주세요."))

    folders = repo.get_setting(conn, "allowed_folders", []) or []
    if not folders:
        checks.append(_check("folders", "허용 폴더", True, "설정 없음 — 사용자 홈 폴더 기준으로 동작합니다.", level="warn"))
    else:
        missing = [str(f) for f in folders if not Path(str(f)).expanduser().is_dir()]
        if missing:
            checks.append(_check("folders", "허용 폴더", True, f"없는 폴더 {len(missing)}개: {', '.join(missing[:2])}", level="warn"))
        else:
            checks.append(_check("folders", "허용 폴더", True, f"{len(folders)}개 폴더 정상"))
    checks.append(_external_tools_check())
    return checks


def live_check(settings: Settings, conn, vault: Vault | None = None, timeout: float = DEFAULT_LIVE_TIMEOUT) -> dict:
    """주 공급자에 실제 연결 요청 1회 — timeout 초 안에 끝나지 않으면 실패(데몬 스레드라 앱 종료를 막지 않는다)."""
    target = registry.default_target(conn)
    label = "공급자 연결 (실측)"
    if not target:
        return _check("provider_live", label, False, "주 모델이 정해지지 않았어요.")
    provider_id = target["provider"]
    v = _vault(settings, vault)
    box: dict = {}
    started = time.monotonic()

    def worker() -> None:
        probe_conn = None
        try:
            probe_conn = connect(settings.db_path)
            box["result"] = registry.test_connection(probe_conn, v, provider_id)
        except Exception as exc:  # noqa: BLE001
            box["error"] = str(exc)
        finally:
            if probe_conn is not None:
                probe_conn.close()

    thread = threading.Thread(target=worker, name="doctor-live", daemon=True)
    thread.start()
    thread.join(max(0.1, float(timeout)))
    if thread.is_alive():
        return _check("provider_live", label, False, f"{float(timeout):g}초 안에 응답이 없어요 ({provider_id}).")
    ms = int((time.monotonic() - started) * 1000)
    if "error" in box:
        return _check("provider_live", label, False, f"진단 실패 ({provider_id}): {box['error']}")
    result = box.get("result") or {}
    ok = bool(result.get("ok"))
    detail = f"{result.get('message') or ''} · {ms}ms ({provider_id})".strip()
    return _check("provider_live", label, ok, detail)


def run(settings: Settings, conn, *, live: bool = False, live_timeout: float | None = None,
        vault: Vault | None = None) -> dict:
    if live_timeout is None:
        value = repo.get_setting(conn, "doctor.live_probe_timeout", DEFAULT_LIVE_TIMEOUT)
        try:
            live_timeout = float(value)
        except (TypeError, ValueError):
            live_timeout = DEFAULT_LIVE_TIMEOUT
    checks = local_checks(settings, conn, vault)
    if live:
        checks.append(live_check(settings, conn, vault, live_timeout))
    ok = all(c["ok"] and c["level"] != "fail" for c in checks)
    return {"ok": ok, "live": bool(live), "checks": checks}


__all__ = ["DEFAULT_LIVE_TIMEOUT", "local_checks", "live_check", "run"]
