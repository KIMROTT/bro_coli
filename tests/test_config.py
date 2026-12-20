"""설정·경로·토큰·포트 도우미."""

from __future__ import annotations

from pathlib import Path

from broccoli import config


def test_default_data_dir_honors_env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BROCCOLI_DATA_DIR", str(tmp_path))
    assert config.default_data_dir() == tmp_path.resolve()


def test_default_data_dir_without_env_ends_with_Broccoli(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BROCCOLI_DATA_DIR", raising=False)
    monkeypatch.setenv("BROCCOLI_BASE_DIR", str(tmp_path / "Broccoli"))
    assert config.default_data_dir() == (tmp_path / "Broccoli").resolve()


def test_data_dir_pointer_file_and_env_priority(tmp_path: Path, monkeypatch):
    base = tmp_path / "Broccoli"
    alt = tmp_path / "other-data"
    monkeypatch.setenv("BROCCOLI_BASE_DIR", str(base))
    monkeypatch.delenv("BROCCOLI_DATA_DIR", raising=False)
    assert config.default_data_dir() == base.resolve() and config.data_dir_source() == "default"
    base.mkdir(parents=True)
    (base / config.POINTER_FILE_NAME).write_text(str(alt), encoding="utf-8")
    assert config.default_data_dir() == alt.resolve() and config.data_dir_source() == "pointer"
    # 환경변수가 포인터보다 우선
    monkeypatch.setenv("BROCCOLI_DATA_DIR", str(tmp_path / "envdir"))
    assert config.default_data_dir() == (tmp_path / "envdir").resolve() and config.data_dir_source() == "env"
    monkeypatch.delenv("BROCCOLI_DATA_DIR")
    # 빈 포인터는 무시하고 기본 폴더
    (base / config.POINTER_FILE_NAME).write_text("   ", encoding="utf-8")
    assert config.default_data_dir() == base.resolve() and config.data_dir_source() == "default"


def test_pick_port_skips_busy(monkeypatch):
    monkeypatch.setattr(config, "port_is_free", lambda host, port: port == 9002)
    assert config.pick_port("127.0.0.1", 9000) == 9002


def test_pick_port_falls_back_to_os_port(monkeypatch):
    monkeypatch.setattr(config, "port_is_free", lambda host, port: False)
    port = config.pick_port("127.0.0.1", 9000)
    assert 1 <= port <= 65535


def test_new_token_is_long_and_unique():
    a, b = config.new_token(), config.new_token()
    assert a != b and len(a) >= 32


def test_settings_paths_follow_data_dir(tmp_path: Path):
    s = config.Settings(data_dir=tmp_path, token="t")
    assert s.db_path == tmp_path / "data" / "broccoli.db"
    assert s.logs_dir == tmp_path / "logs"
    assert s.web_dir.name == "web" and s.web_dir.is_dir()
