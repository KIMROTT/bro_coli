"""경로·포트·기본값. 환경변수로 바꿀 수 있다.

- ``BROCCOLI_DATA_DIR`` : 데이터 폴더. 비우면 배포 기본값(%LOCALAPPDATA%\\Broccoli)
- ``BROCCOLI_PORT``     : 기본 포트(기본 8765). 사용 중이면 다음 빈 포트를 찾는다
- ``BROCCOLI_NO_BROWSER=1`` : 실행할 때 브라우저 자동 열기 끄기
(옛 ``HERMES_KR_*`` 환경변수는 마이그레이션 호환으로만 읽는다.)
"""

from __future__ import annotations

import os
import secrets
import socket
import sys
from dataclasses import dataclass
from pathlib import Path

from . import __version__

APP_NAME = "브로콜리"
# v0.7.5: 버전은 __init__.py 한 곳에서만 관리한다(업데이트 안내가 이전 버전을 캐시해 보여 주던 문제).
APP_VERSION = __version__
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
SCHEMA_VERSION = 13
POINTER_FILE_NAME = "location.txt"     # 기본 데이터 폴더 안의 '데이터 폴더 위치' 포인터 파일(M2-6)
DB_FILENAME = "broccoli.db"
# 마이그레이션 호환 전용 — 옛 파일/환경변수 이름은 이 상수와 db.migrate 만 알고 쓴다.
LEGACY_DB_FILENAME = "hermes.db"
_LEGACY_ENV_PREFIX = "HERMES_KR_"
ENV_PREFIX = "BROCCOLI_"


def env_get(name: str, default: str = "") -> str:
    """새 환경변수(BROCCOLI_*) 우선, 없으면 옛 환경변수(HERMES_KR_*)를 한 번만 읽는다(마이그레이션 호환)."""
    val = os.environ.get(name)
    if val is not None and val.strip() != "":
        return val
    if name.startswith(ENV_PREFIX):
        legacy = _LEGACY_ENV_PREFIX + name[len(ENV_PREFIX):]
        old = os.environ.get(legacy)
        if old is not None and old.strip() != "":
            return old
    return default


def env_flag(name: str) -> bool:
    """환경변수가 1/true/yes/on 이면 True(옛 이름도 호환)."""
    return env_get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def default_base_dir() -> Path:
    """기본 데이터 폴더(%LOCALAPPDATA%\\Broccoli). BROCCOLI_BASE_DIR 로만 바꿀 수 있다(개발·테스트용)."""
    env = env_get("BROCCOLI_BASE_DIR").strip()
    if env:
        return Path(env).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Broccoli"
    return Path.home() / ".broccoli"


def pointer_file() -> Path:
    """데이터 폴더 포인터 파일 경로(기본 폴더 안 location.txt)."""
    return default_base_dir() / POINTER_FILE_NAME


def read_data_dir_pointer() -> Path | None:
    """포인터 파일이 가리키는 데이터 폴더. 없거나 깨졌으면 None."""
    pointer = pointer_file()
    try:
        if pointer.is_file():
            raw = pointer.read_text(encoding="utf-8").strip()
            if raw:
                return Path(raw).expanduser().resolve()
    except OSError:
        return None
    return None


def data_dir_source() -> str:
    """지금 데이터 폴더를 무엇이 정했는지: env | pointer | default."""
    if env_get("BROCCOLI_DATA_DIR").strip():
        return "env"
    if read_data_dir_pointer() is not None:
        return "pointer"
    return "default"


def default_data_dir() -> Path:
    """데이터 폴더. 우선순위: BROCCOLI_DATA_DIR 환경변수 → 기본 폴더의 location.txt 포인터 → 기본 폴더."""
    env = env_get("BROCCOLI_DATA_DIR").strip()
    if env:
        return Path(env).expanduser().resolve()
    pointed = read_data_dir_pointer()
    if pointed is not None:
        return pointed
    return default_base_dir()


def has_existing_db(data_dir: Path | str) -> bool:
    """그 폴더에 지금 쓰는 DB 또는 옛 이름 DB가 있는지(마이그레이션 전 포함)."""
    base = Path(data_dir) / "data"
    return (base / DB_FILENAME).is_file() or (base / LEGACY_DB_FILENAME).is_file()


def data_dir_info(settings: "Settings") -> dict:
    """마법사·설정 화면에 보여 줄 데이터 폴더 상태."""
    base = default_base_dir()
    current = Path(settings.data_dir).resolve()
    return {
        "path": str(current),
        "default_path": str(base),
        "source": data_dir_source(),
        "customized": current != base,
        "env_override": bool(env_get("BROCCOLI_DATA_DIR").strip()),
        "has_existing_data": has_existing_db(current),
    }


def env_port() -> int:
    try:
        return int(env_get("BROCCOLI_PORT", str(DEFAULT_PORT)))
    except ValueError:
        return DEFAULT_PORT


def new_token() -> str:
    """앱을 켤 때마다 새로 만드는 로컬 API 인증 토큰(다른 프로그램이 API를 못 부르게)."""
    return secrets.token_urlsafe(32)


def port_is_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def pick_port(host: str, preferred: int, tries: int = 20) -> int:
    """preferred 부터 tries 개 범위에서 비어 있는 포트를 고른다. 없으면 OS가 준 임의 포트."""
    for port in range(preferred, preferred + tries):
        if port_is_free(host, port):
            return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


@dataclass(frozen=True)
class Settings:
    """앱 전체 설정(경로·호스트·포트·실행 토큰)."""

    data_dir: Path
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    token: str = ""
    # run 이 끝난 뒤 백그라운드 기억·스킬 정리(reflection)를 돌릴지. 테스트 기본은 꺼 둔다.
    reflection_enabled: bool = True
    # M3-5: 예약 작업 스케줄러 스레드(15초 tick)를 앱 시작 때 띄울지. 테스트 기본은 꺼 둔다(conftest).
    scheduler_enabled: bool = True
    # M3-7: 앱 시작 뒤 백그라운드로 로컬 LLM 서버(루프백)를 한 번 감지할지. 테스트 기본은 꺼 둔다(conftest).
    local_runtime_enabled: bool = False
    # M4-1: 앱 시작 때 기본 스킬 번들 39개를 새 데이터 폴더에 시드할지(테스트 기본은 꺼 둔다).
    seed_builtin_skills: bool = True
    # v0.5.4: 앱 시작 직후 백그라운드로 7일 지난 임시 파일·오래된 로그를 정리할지(테스트 기본은 꺼 둔다).
    background_cleanup_enabled: bool = False
    # v0.8.1: 전역 단축키 훅·마이크·말풍선 오버레이를 실제로 띄울지(테스트 기본은 꺼 둔다).
    voice_enabled: bool = False

    @property
    def db_path(self) -> Path:
        return self.data_dir / "data" / DB_FILENAME

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def web_dir(self) -> Path:
        """정적 화면 폴더(패키지 안 web/)."""
        return Path(__file__).resolve().parent / "web"
