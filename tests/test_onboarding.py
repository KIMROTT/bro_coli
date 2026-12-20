"""M2-6 첫 실행 마법사 — 온보딩 상태(테마·언어·데이터 폴더)와 데이터 폴더 위치 바꾸기."""

from __future__ import annotations

from broccoli import config
from broccoli.db.connection import connect


def test_onboarding_state_includes_theme_language_and_data_dir(client, auth, settings, monkeypatch, tmp_path):
    monkeypatch.delenv("BROCCOLI_DATA_DIR", raising=False)
    monkeypatch.setenv("BROCCOLI_BASE_DIR", str(tmp_path / "base"))
    state = client.get("/api/onboarding", headers=auth).json()
    assert state["theme"] == "system" and state["language"] == "ko"
    assert state["languages"] == [{"code": "ko", "label": "한국어 (기본)"}]
    info = state["data_dir"]
    assert info["path"] == str(settings.data_dir.resolve())
    assert info["default_path"] == str((tmp_path / "base").resolve())
    assert info["source"] == "default" and info["env_override"] is False and info["has_existing_data"] is True

    # 테마를 바꾸면 온보딩 상태에도 반영(설정 저장)
    assert client.put("/api/settings", headers=auth, json={"theme": "dark"}).status_code == 200
    assert client.get("/api/onboarding", headers=auth).json()["theme"] == "dark"
    assert client.get("/api/onboarding").status_code == 401


def test_data_dir_change_copies_current_data_and_writes_pointer(client, auth, settings, monkeypatch, tmp_path):
    base = tmp_path / "base"
    new_dir = tmp_path / "newdata"
    monkeypatch.delenv("BROCCOLI_DATA_DIR", raising=False)
    monkeypatch.setenv("BROCCOLI_BASE_DIR", str(base))
    client.post("/api/sessions", headers=auth, json={"title": "원본 대화"})
    (settings.data_dir / "SOUL.md").write_text("원본 성격", encoding="utf-8")
    (settings.data_dir / "logs").mkdir(exist_ok=True)
    (settings.data_dir / "logs" / "x.log").write_text("log", encoding="utf-8")
    (settings.data_dir / "trash").mkdir(exist_ok=True)
    (settings.data_dir / "trash" / "t.txt").write_text("t", encoding="utf-8")

    r = client.post("/api/onboarding/data-dir", headers=auth, json={"path": "  " + str(new_dir) + "  "})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True and data["changed"] is True and data["existing_data"] is False
    assert data["restart_required"] is True and "복사" in data["message"]
    assert (new_dir / "data" / "broccoli.db").is_file()
    assert (new_dir / "SOUL.md").read_text(encoding="utf-8") == "원본 성격"
    assert not (new_dir / "logs").exists() and not (new_dir / "trash").exists()
    assert (base / config.POINTER_FILE_NAME).read_text(encoding="utf-8") == str(new_dir.resolve())
    assert config.default_data_dir() == new_dir.resolve()
    conn = connect(new_dir / "data" / "broccoli.db")
    try:
        assert conn.execute("SELECT title FROM sessions").fetchone()["title"] == "원본 대화"
    finally:
        conn.close()

    # 이미 데이터가 있는 폴더를 다시 가리키면 복사하지 않고 '기존 데이터를 찾았어요'
    before = (new_dir / "data" / "broccoli.db").read_bytes()
    r2 = client.post("/api/onboarding/data-dir", headers=auth, json={"path": str(new_dir)})
    assert r2.status_code == 200 and r2.json()["existing_data"] is True
    assert "기존 데이터를 찾았어요" in r2.json()["message"]
    assert (new_dir / "data" / "broccoli.db").read_bytes() == before

    # 지금 쓰는 폴더를 그대로 넣으면 변화 없음
    r3 = client.post("/api/onboarding/data-dir", headers=auth, json={"path": str(settings.data_dir)})
    assert r3.status_code == 200 and r3.json()["changed"] is False
    assert "지금 쓰는 폴더" in r3.json()["message"]

    # 기본 폴더로 되돌리기 → 포인터 삭제
    r4 = client.post("/api/onboarding/data-dir", headers=auth, json={"path": str(base)})
    assert r4.status_code == 200 and r4.json()["ok"] is True
    assert not (base / config.POINTER_FILE_NAME).exists()
    assert config.default_data_dir() == base.resolve()


def test_data_dir_switch_rejects_bad_input_and_env_override(client, auth, monkeypatch, tmp_path):
    monkeypatch.delenv("BROCCOLI_DATA_DIR", raising=False)
    monkeypatch.setenv("BROCCOLI_BASE_DIR", str(tmp_path / "base"))
    assert client.post("/api/onboarding/data-dir", headers=auth, json={"path": "   "}).status_code == 422
    a_file = tmp_path / "file.txt"
    a_file.write_text("x", encoding="utf-8")
    r = client.post("/api/onboarding/data-dir", headers=auth, json={"path": str(a_file)})
    assert r.status_code == 422 and "폴더가 아니에요" in r.json()["error"]["message"]
    root = tmp_path.resolve().anchor  # 드라이브 맨 위(예: C:\)
    r_root = client.post("/api/onboarding/data-dir", headers=auth, json={"path": root})
    assert r_root.status_code == 422 and "맨 위" in r_root.json()["error"]["message"]

    monkeypatch.setenv("BROCCOLI_DATA_DIR", str(tmp_path / "envdata"))
    r_env = client.post("/api/onboarding/data-dir", headers=auth, json={"path": str(tmp_path / "another")})
    assert r_env.status_code == 422 and "환경변수" in r_env.json()["error"]["message"]
    assert client.post("/api/onboarding/data-dir", json={"path": "x"}).status_code == 401
