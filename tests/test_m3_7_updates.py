"""M3-7 업데이트 확인 — 버전 비교 · GitHub Releases 확인(가짜) · 캐시/오류 유지 · API · 설정 검증."""

from __future__ import annotations

from datetime import datetime, timedelta

from broccoli.config import APP_VERSION
from broccoli.core import updates
from broccoli.db import repo
from broccoli.db.connection import connect


def _conn(settings):
    return connect(settings.db_path)


def test_parse_version_and_is_newer():
    assert updates.parse_version("v0.2.0") == (0, 2, 0)
    assert updates.parse_version("1.2.3-beta") == (1, 2, 3)
    assert updates.parse_version("2") == (2, 0, 0)
    assert updates.parse_version("v0.8.4.1") == (0, 8, 4, 1)
    assert updates.parse_version("abc") is None
    assert updates.is_newer("v0.2.0", "0.1.0") is True
    assert updates.is_newer("0.1.0", "0.1.0") is False
    assert updates.is_newer("v0.0.9", "0.1.0") is False
    assert updates.is_newer("v0.8.4.1", "0.8.4") is True
    assert updates.is_newer("v0.8.4", "0.8.4.1") is False
    assert updates.is_newer("v0.8.4.1", "0.8.4.1") is False
    assert updates.is_newer("v0.8.4.2", "0.8.4.1") is True
    assert updates.is_newer("garbage", "0.1.0") is False


def test_valid_repo_format():
    assert updates.valid_repo("owner/broccoli") and updates.valid_repo("a.b/c-d_e")
    for bad in ("", "owner", "owner/repo/extra", "owner repo", "https://github.com/a/b", None, 3):
        assert not updates.valid_repo(bad)


def test_empty_repo_falls_back_to_default_repo(settings, monkeypatch):
    calls = []
    def fake_fetch(repo_id, etag=""):
        calls.append(repo_id)
        return {"tag_name": "v0.2.0", "html_url": "https://github.com/KIMROTT/bro_coli/releases/tag/v0.2.0",
                "name": "v0.2.0", "published_at": "2026-12-17T00:00:00Z", "body": ""}
    monkeypatch.setattr(updates, "_fetch_latest", fake_fetch)
    conn = _conn(settings)
    try:
        repo.set_setting(conn, "updates.repo", "")   # 빈 값 저장분도 기본 배포 저장소로 해석
        st = updates.check(conn, force=True)
        assert st["configured"] is True and st["repo"] == updates.DEFAULT_REPO
        assert st["releases_url"].endswith("/releases")
        assert calls == [updates.DEFAULT_REPO]
        assert updates.status(conn)["configured"] is True
    finally:
        conn.close()


def test_default_repo_is_public_release_repo(settings, client, auth):
    """업데이트 저장소 기본값 = 공개 저장소 KIMROTT/bro_coli (MIT 소스 + 소개 페이지 + 설치 파일 Releases)."""
    assert updates.DEFAULT_REPO == "KIMROTT/bro_coli" and updates.valid_repo(updates.DEFAULT_REPO)
    conn = _conn(settings)
    try:
        assert repo.get_setting(conn, "updates.repo", None) is None   # DB 에 저장하지 않고 기본값으로 동작
        st = updates.status(conn)                                     # status 는 네트워크를 부르지 않는다
        assert st["configured"] is True and st["repo"] == "KIMROTT/bro_coli"
    finally:
        conn.close()
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["updates.repo"] == "KIMROTT/bro_coli"   # 설정 화면에도 기본값이 보인다


def test_check_newer_release_and_cache(settings, monkeypatch):
    calls = []

    def fake_fetch(repo_id, etag=""):
        calls.append(repo_id)
        return {"tag_name": "v9.9.9", "html_url": "https://github.com/owner/broccoli/releases/tag/v9.9.9",
                "name": "Broccoli 9.9.9", "published_at": "2026-12-01T00:00:00Z", "body": "새 기능"}

    monkeypatch.setattr(updates, "_fetch_latest", fake_fetch)
    conn = _conn(settings)
    try:
        repo.set_setting(conn, "updates.repo", "owner/broccoli")
        st = updates.check(conn, force=True)
        assert st["configured"] is True and st["has_update"] is True
        assert st["latest"] == "9.9.9" and st["url"].endswith("/v9.9.9")
        assert "새 버전 v9.9.9" in st["message"] and st["error"] == ""
        assert calls == ["owner/broccoli"]
        # 캐시 — force 아니면 다시 부르지 않는다
        st2 = updates.check(conn)
        assert len(calls) == 1 and st2["has_update"] is True and st2["latest"] == "9.9.9"
        # status 도 같은 캐시
        st3 = updates.status(conn)
        assert st3["has_update"] is True and st3["checked_at"]
        # 24시간이 지나면 다시 확인
        cache = repo.get_setting(conn, updates.LAST_CHECK_KEY)
        cache["checked_at"] = (datetime.now(repo.KST) - timedelta(hours=25)).isoformat(timespec="seconds")
        repo.set_setting(conn, updates.LAST_CHECK_KEY, cache)
        updates.check(conn)
        assert len(calls) == 2
    finally:
        conn.close()


def test_check_same_or_older_version_is_latest(settings, monkeypatch):
    monkeypatch.setattr(updates, "_fetch_latest", lambda repo_id, etag="": {"tag_name": f"v{APP_VERSION}", "html_url": "u"})
    conn = _conn(settings)
    try:
        repo.set_setting(conn, "updates.repo", "owner/broccoli")
        st = updates.check(conn, force=True)
        assert st["has_update"] is False and st["latest"] == APP_VERSION
        assert "최신 버전이에요" in st["message"]
    finally:
        conn.close()


def test_failure_keeps_last_successful_result(settings, monkeypatch):
    state = {"fail": False}

    def fake_fetch(repo_id, etag=""):
        if state["fail"]:
            raise updates.UpdateError("업데이트를 확인하지 못했어요 — 인터넷 연결을 확인해 주세요.")
        return {"tag_name": "v2.0.0", "html_url": "https://github.com/owner/broccoli/releases/tag/v2.0.0"}

    monkeypatch.setattr(updates, "_fetch_latest", fake_fetch)
    conn = _conn(settings)
    try:
        repo.set_setting(conn, "updates.repo", "owner/broccoli")
        first = updates.check(conn, force=True)
        assert first["latest"] == "2.0.0" and first["has_update"] is True
        state["fail"] = True
        second = updates.check(conn, force=True)
        assert second["latest"] == "2.0.0" and second["has_update"] is True  # 마지막 성공 결과 유지
        assert second["error"] and "지난 확인 결과" in second["message"]
        assert second["url"].endswith("/v2.0.0")
    finally:
        conn.close()


def test_failure_without_previous_result_sets_error_message(settings, monkeypatch):
    def fail(repo_id, etag=""):
        raise updates.UpdateError("저장소를 찾을 수 없어요 — 업데이트 저장소(owner/repo) 값을 확인해 주세요.")
    monkeypatch.setattr(updates, "_fetch_latest", fail)
    conn = _conn(settings)
    try:
        repo.set_setting(conn, "updates.repo", "owner/none")
        st = updates.check(conn, force=True)
        assert st["latest"] is None and st["has_update"] is False
        assert "저장소를 찾을 수 없어요" in st["message"]
    finally:
        conn.close()


def test_fetch_latest_maps_http_and_network_errors(monkeypatch):
    import urllib.error

    def raise_http(code):
        def _f(url, timeout=None):
            raise urllib.error.HTTPError(url, code, "err", hdrs=None, fp=None)
        return _f

    monkeypatch.setattr(updates.urllib.request, "urlopen", raise_http(404))
    try:
        updates._fetch_latest("a/b")
        raise AssertionError("UpdateError 가 나야 한다")
    except updates.UpdateError as exc:
        assert "저장소를 찾을 수 없어요" in str(exc)

    monkeypatch.setattr(updates.urllib.request, "urlopen", raise_http(403))
    try:
        updates._fetch_latest("a/b")
        raise AssertionError("UpdateError 가 나야 한다")
    except updates.UpdateError as exc:
        assert "너무 잦아요" in str(exc)

    def raise_url(url, timeout=None):
        raise urllib.error.URLError("no internet")
    monkeypatch.setattr(updates.urllib.request, "urlopen", raise_url)
    try:
        updates._fetch_latest("a/b")
        raise AssertionError("UpdateError 가 나야 한다")
    except updates.UpdateError as exc:
        assert "인터넷 연결" in str(exc)


def test_updates_api_and_settings_validation(client, auth, settings, monkeypatch):
    monkeypatch.setattr(updates, "_fetch_latest",
                        lambda repo_id, etag="": {"tag_name": "v3.1.0", "html_url": "https://github.com/owner/broccoli/releases/tag/v3.1.0"})
    assert client.put("/api/settings", headers=auth, json={"updates.repo": "not a repo"}).status_code == 422
    assert client.put("/api/settings", headers=auth, json={"updates.check": "yes"}).status_code == 422
    r = client.put("/api/settings", headers=auth, json={"updates.repo": "owner/broccoli", "updates.check": True})
    assert r.status_code == 200 and r.json()["settings"]["updates.repo"] == "owner/broccoli"
    initial = client.get("/api/updates", headers=auth).json()
    assert initial["configured"] is True and initial["latest"] is None
    assert "아직 확인하지 않았어요" in initial["message"]
    checked = client.post("/api/updates/check", headers=auth, json={}).json()
    assert checked["has_update"] is True and checked["latest"] == "3.1.0"
    assert client.get("/api/updates", headers=auth).json()["has_update"] is True
