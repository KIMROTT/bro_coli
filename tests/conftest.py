"""테스트 공용 픽스처.

- ``settings`` : 임시 데이터 폴더 + 테스트 토큰으로 만든 Settings(DB 초기화 완료)
- ``client``   : FastAPI TestClient (네트워크 없이 앱 내부 호출)
- ``auth``     : 실행 토큰이 붙은 Authorization 헤더
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from broccoli.api.app import create_app
from broccoli.config import Settings
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db

TEST_TOKEN = "test-launch-token-1234567890"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli", host="127.0.0.1", port=8765, token=TEST_TOKEN,
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    # v0.4.0부터 새 설치는 smart 기본이지만, 기존 테스트는 옛 '항상 승인' 흐름을 검증하므로 ask(approve 별칭)로 시드한다.
    conn = connect(s.db_path)
    try:
        repo.set_setting(conn, "approval_mode", "approve")
    finally:
        conn.close()
    return s


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as c:
        yield c


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_TOKEN}"}


@pytest.fixture(autouse=True)
def _no_real_ocr(monkeypatch):
    """테스트에서는 실제 PowerShell·WinRT OCR 을 부르지 않는다 — 기본은 'OCR 백엔드 없음'.

    OCR 연동을 검증하는 테스트는 `ocr.image_to_text`/`ocr.pdf_to_text` 자체를 monkeypatch 하고,
    백엔드 판정 테스트는 `_detect_backend`·`available` 을 따로 monkeypatch 한다.
    """
    from broccoli.core import ocr

    monkeypatch.setattr(ocr, "available", lambda: None)


@pytest.fixture
def fake_llm():
    """가짜 LLM 공급자(127.0.0.1 임시 포트) — 테스트가 끝나면 서버를 닫는다."""
    from fakes.fake_llm import FakeLLM

    server = FakeLLM()
    try:
        yield server
    finally:
        server.close()


@pytest.fixture
def reflect_client(tmp_path: Path):
    """reflection(기억·스킬 자동 정리)까지 켠 앱 — 테스트가 끝나면 백그라운드 스레드가 멈추도록 잠깐 기다린다."""
    s = Settings(data_dir=tmp_path / "Broccoli-reflect", host="127.0.0.1", port=8765, token=TEST_TOKEN,
                 reflection_enabled=True, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    # M3-4: 제목 자동 짓기는 스크립트 큐를 하나 더 먹으므로 reflection 테스트 기본은 꺼 둔다(제목 전용 테스트가 켠다)
    conn = connect(s.db_path)
    try:
        repo.set_setting(conn, "title.auto", False)
        repo.set_setting(conn, "approval_mode", "approve")
    finally:
        conn.close()
    with TestClient(create_app(s), base_url="http://127.0.0.1") as c:
        yield c, s
