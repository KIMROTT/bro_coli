"""v0.5.0 확장 1차(파트 C) — 외부 도구(선택) 진단 점검: cli `which`·파이썬 모듈 `find_spec`."""

from __future__ import annotations

from broccoli.core import doctor
from broccoli.db import repo
from broccoli.db.connection import connect


def _patch_tools(monkeypatch, present: set[str]):
    """present 에 든 이름만 '설치됨'으로 보이게 한다(CLI=which, 모듈=find_spec)."""
    monkeypatch.setattr(doctor.shutil, "which", lambda name: (f"/fake/bin/{name}" if name in present else None))

    def fake_find_spec(name, package=None):
        return object() if name in present else None

    monkeypatch.setattr(doctor.importlib.util, "find_spec", fake_find_spec)


def test_external_tools_partial_install_is_warn_with_missing_list(monkeypatch):
    _patch_tools(monkeypatch, {"gh", "docx", "rapidocr"})
    check = doctor._external_tools_check()
    assert check["id"] == "external_tools" and check["label"] == "외부 도구(선택)"
    assert check["ok"] is True and check["level"] == "warn"
    assert "설치됨 3/17" in check["detail"] and "없음:" in check["detail"]
    assert "gh," not in check["detail"].split("없음:")[1].split(",")[0]   # gh 는 설치됨이라 없음 목록에 없다
    assert "ffmpeg" in check["detail"] and "rapidocr" not in check["detail"].split("없음:")[1].split(", ")


def test_external_tools_all_present_is_ok(monkeypatch):
    _patch_tools(monkeypatch, set(doctor.EXTERNAL_CLI_TOOLS) | set(doctor.EXTERNAL_PY_MODULES))
    check = doctor._external_tools_check()
    assert check["ok"] is True and check["level"] == "ok" and check["detail"] == "모두 있음"


def test_external_tools_none_installed_keeps_overall_ok(settings, monkeypatch):
    _patch_tools(monkeypatch, set())
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.provider", "gemini")
        repo.set_setting(conn, "llm.primary_model", {"provider": "gemini", "model": "gemini-2.5-flash"})
        repo.set_setting(conn, "allowed_folders", [str(settings.data_dir)])
        result = doctor.run(settings, conn)
        assert result["ok"] is True, [c for c in result["checks"] if not c["ok"]]
        tools = [c for c in result["checks"] if c["id"] == "external_tools"][0]
        assert tools["ok"] is True and tools["level"] == "warn"
        assert "설치됨 0/17" in tools["detail"]
    finally:
        conn.close()


def test_local_checks_keep_existing_checks_and_add_external_tools(settings, monkeypatch):
    _patch_tools(monkeypatch, set())
    conn = connect(settings.db_path)
    try:
        checks = doctor.local_checks(settings, conn)
        ids = [c["id"] for c in checks]
        assert ids == ["data_dir", "logs_dir", "skills_dir", "db", "vault", "model", "folders", "external_tools"]
        for c in checks:
            assert set(c) == {"id", "label", "ok", "level", "detail"}
    finally:
        conn.close()


def test_api_doctor_includes_external_tools_and_ui_renders_generically(client, auth, monkeypatch, settings):
    _patch_tools(monkeypatch, {"gh"})
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "llm.provider", "gemini")
        repo.set_setting(conn, "llm.primary_model", {"provider": "gemini", "model": "gemini-2.5-flash"})
    finally:
        conn.close()
    res = client.get("/api/doctor", headers=auth).json()
    assert "checks" in res
    tools = [c for c in res["checks"] if c["id"] == "external_tools"]
    assert len(tools) == 1 and tools[0]["label"] == "외부 도구(선택)" and tools[0]["level"] == "warn"
    # 진단 화면은 기존 렌더러(checks 배열을 그대로 그림) — 새 화면 없이 external_tools 가 자동 표시된다
    js = client.get("/settings.js").text
    assert 'id="m34-doctor"' in js and "checks.map(function (c)" in js
    assert "c.level === \"warn\"" in js
