"""도구 29종 — 레지스트리·인자 검증·파일 도구·shell 하드블록·웹 도우미(파서는 monkeypatch)."""

from __future__ import annotations

from pathlib import Path

import json

import pytest

from broccoli.config import Settings
from broccoli.tools import ToolContext, ToolError, all_tools, get_tool, validate_args
from broccoli.tools import web as web_tools
from broccoli.tools.shell import hard_blocked

ALL_NAMES = ["app_recipe", "browser_click", "browser_close", "browser_fill_secret", "browser_login_request", "browser_open", "browser_read", "browser_screenshot", "browser_takeover", "browser_type", "drive_find", "drive_keys", "drive_mouse", "drive_screenshot", "drive_type", "drive_verify", "drive_wait", "fetch_url", "fs_batch_delete", "fs_batch_move", "fs_delete", "fs_disk_usage", "fs_large_files", "fs_list", "fs_mkdir", "fs_move", "fs_plan_organize", "fs_read", "fs_search", "fs_write", "http_request", "hwpx_check", "hwpx_convert", "hwpx_create", "hwpx_expense", "hwpx_expense_batch", "hwpx_fill", "hwpx_read", "kb_search", "session_search", "shell_exec", "skill_search", "system_info", "tool_load", "web_search"]


def _ctx(tmp_path, roots, **kw) -> ToolContext:
    settings = Settings(data_dir=tmp_path / "data", token="t")
    return ToolContext(settings=settings, conn=None, allowed_folders=[str(r) for r in roots], **kw)


def test_registry_has_twelve_tools_with_contract_fields():
    specs = all_tools()
    assert [s.name for s in specs] == ALL_NAMES
    for spec in specs:
        assert spec.description and isinstance(spec.input_schema, dict)
        assert spec.side_effect in ("read", "write", "destructive", "shell")
        assert spec.summary({}).strip()


def test_validate_args_catches_common_mistakes():
    spec = get_tool("fs_read")
    assert validate_args(spec, {"path": "a.txt"}) == []
    assert any("path" in e for e in validate_args(spec, {}))
    assert any("string" in e for e in validate_args(spec, {"path": 123}))
    assert any("알 수 없는 인자" in e for e in validate_args(spec, {"path": "a", "bogus": 1}))
    assert any("이하여야" in e for e in validate_args(spec, {"path": "a", "max_chars": 999999}))
    assert validate_args(spec, ["not", "a", "dict"])  # dict 아님
    write = get_tool("fs_write")
    assert any("중 하나여야" in e for e in validate_args(write, {"path": "a", "content": "x", "mode": "append"}))
    assert any("필수 인자 'content'" in e for e in validate_args(write, {"path": "a"}))


def test_fs_tools_roundtrip_and_allowed_folder_boundary(tmp_path):
    work = tmp_path / "work"
    (work / "sub").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (work / "note.md").write_text("# 제목\n브로콜리에 대한 메모\n둘째 줄", encoding="utf-8")
    (work / "sub" / "a.txt").write_text("alpha", encoding="utf-8")
    ctx = _ctx(tmp_path, [work])

    listed = get_tool("fs_list").handler({"path": str(work)}, ctx)
    assert [i["name"] for i in listed["items"]] == ["sub", "note.md"]
    assert listed["items"][0]["type"] == "dir" and listed["items"][1]["size"] > 0

    read = get_tool("fs_read").handler({"path": str(work / "note.md")}, ctx)
    assert "브로콜리" in read["text"] and read["truncated"] is False

    found = get_tool("fs_search").handler({"pattern": "브로콜리", "path": str(work)}, ctx)
    assert found["count"] == 1 and found["hits"][0]["lines"][0]["line"] == 2
    by_name = get_tool("fs_search").handler({"pattern": "a.txt", "path": str(work)}, ctx)
    assert by_name["hits"][0]["name_match"] is True
    by_regex = get_tool("fs_search").handler({"pattern": "re:브로콜리.*메모", "path": str(work)}, ctx)
    assert by_regex["count"] == 1

    with pytest.raises(ToolError) as excinfo:
        get_tool("fs_list").handler({"path": str(outside)}, ctx)
    assert excinfo.value.error_class == "policy"
    with pytest.raises(ToolError):
        get_tool("fs_read").handler({"path": str(tmp_path / "nope.txt")}, ctx)

    created = get_tool("fs_write").handler({"path": str(work / "new" / "out.txt"), "content": "안녕\n콜리"}, ctx)
    assert created["created"] is True and created["bytes"] > 0
    assert (work / "new" / "out.txt").read_text(encoding="utf-8") == "안녕\n콜리"
    with pytest.raises(ToolError):
        get_tool("fs_write").handler({"path": str(work / "new" / "out.txt"), "content": "x"}, ctx)
    replaced = get_tool("fs_write").handler({"path": str(work / "new" / "out.txt"), "content": "바뀜", "mode": "overwrite"}, ctx)
    assert replaced["created"] is False
    assert (work / "new" / "out.txt").read_text(encoding="utf-8") == "바뀜"

    trashed = get_tool("fs_delete").handler({"path": str(work / "new" / "out.txt")}, ctx)
    assert trashed["permanent"] is False and not (work / "new" / "out.txt").exists()
    assert Path(trashed["trashed_to"]).exists()

    (work / "gone.txt").write_text("x", encoding="utf-8")
    purged = get_tool("fs_delete").handler({"path": str(work / "gone.txt"), "permanent": True}, ctx)
    assert purged["deleted"] is True and not (work / "gone.txt").exists()

    with pytest.raises(ToolError):
        get_tool("fs_delete").handler({"path": str(work), "permanent": True}, ctx)  # 허용 폴더 자체는 못 지운다


def test_shell_hard_block_and_execution(tmp_path):
    for bad in ("format c:", "format.com D: /q", "cmd /c format d:", "format", "shutdown /s /t 0", "reg delete HKLM\\Software\\x",
                "Remove-Item C:\\ -Recurse", "diskpart"):
        assert hard_blocked(bad), bad
    assert hard_blocked("Write-Output hello") is None
    # PowerShell 서식 cmdlet(Format-Table/Format-List)·경로 속 'format' 은 하드 블록이 아니다(오탐 수정)
    for ok in ("Get-ChildItem C:\\Users -Recurse -Filter *.md | Sort-Object Length | Format-Table -AutoSize",
               "cmd /c dir C:\\Users\\*.md /s /b 2>$null | %{ Get-Item $_ } | Format-List",
               "Get-ChildItem C:\\Format\\notes.md", "dir .\\format"):
        assert hard_blocked(ok) is None, ok

    ctx = _ctx(tmp_path, [tmp_path])
    with pytest.raises(ToolError) as excinfo:
        get_tool("shell_exec").handler({"command": "shutdown /s"}, ctx)
    assert excinfo.value.error_class == "policy"

    ok = get_tool("shell_exec").handler({"command": "Write-Output hello-broccoli"}, ctx)
    assert ok["exit_code"] == 0 and "hello-broccoli" in ok["stdout"]

    slow = get_tool("shell_exec").handler({"command": "Start-Sleep -Seconds 3", "timeout_s": 1}, ctx) if False else None
    with pytest.raises(ToolError) as excinfo2:
        get_tool("shell_exec").handler({"command": "Start-Sleep -Seconds 3", "timeout_s": 1}, ctx)
    assert excinfo2.value.error_class == "transient" and "끝나지 않아" in excinfo2.value.message


def test_web_helpers_parse_and_block_private_hosts(tmp_path, monkeypatch):
    title, text = web_tools.html_to_text(
        "<html><head><title>제목</title><style>x{}</style></head>"
        "<body><p>안녕 <b>콜리</b></p><script>alert(1)</script></body></html>"
    )
    assert title == "제목" and "안녕" in text and "콜리" in text and "alert" not in text

    assert web_tools.is_private_host("http://127.0.0.1:8765/")
    assert web_tools.is_private_host("http://localhost/")
    assert web_tools.is_private_host("http://192.168.0.10/")
    assert not web_tools.is_private_host("http://93.184.216.34/")

    ctx = _ctx(tmp_path, [tmp_path])
    with pytest.raises(ToolError) as excinfo:
        get_tool("fetch_url").handler({"url": "http://127.0.0.1:9/x"}, ctx)
    assert excinfo.value.error_class == "policy"
    with pytest.raises(ToolError):
        get_tool("fetch_url").handler({"url": "ftp://example.com/x"}, ctx)

    page = (
        '<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">첫 결과</a>'
        '<a class="result__snippet" href="x">첫 요약 <b>콜리</b></a>'
        '<a rel="nofollow" class="result__a" href="https://example.com/b">둘째 결과</a>'
        '<a class="result__snippet" href="x">둘째 요약</a>'
        '<a rel="nofollow" class="result__a" href="https://example.com/c">셋째 결과</a>'
    )
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (page.encode("utf-8"), "text/html; charset=utf-8"))
    results = web_tools.search_duckduckgo("브로콜리", 2)
    assert [r["url"] for r in results] == ["https://example.com/a", "https://example.com/b"]
    assert results[0]["title"] == "첫 결과" and "첫 요약" in results[0]["snippet"] and "콜리" in results[0]["snippet"]

    out = get_tool("web_search").handler({"query": "브로콜리", "max_results": 2}, ctx)
    assert out["count"] == 2

    def fake_fetch(url, **kw):
        html_doc = "<html><head><title>페이지</title></head><body><p>" + ("가" * 900) + "</p></body></html>"
        return html_doc.encode("utf-8"), "text/html"

    monkeypatch.setattr(web_tools, "_fetch", fake_fetch)
    fetched = get_tool("fetch_url").handler({"url": "https://example.com/doc", "max_chars": 500}, ctx)
    assert fetched["title"] == "페이지" and fetched["truncated"] is True and len(fetched["text"]) == 500


def test_search_chain_order_fallback_and_provider(tmp_path, monkeypatch):
    """검색은 keenable → bing → duckduckgo 순서. 실패·0건이면 다음 엔진으로 넘어가고 답한 엔진을 남긴다."""
    ctx = _ctx(tmp_path, [tmp_path])
    calls = []

    def boom(query, max_results=5):
        calls.append("keenable")
        raise ToolError("HTTP 503", "transient")

    def empty(query, max_results=5):
        calls.append("bing")
        return []

    def good(query, max_results=5):
        calls.append("ddg")
        return [{"title": "결과", "url": "https://example.com/", "snippet": "요약"}][:max_results]

    monkeypatch.setattr(web_tools, "SEARCH_PROVIDERS", (("keenable", boom), ("bing", empty), ("duckduckgo", good)))
    out = get_tool("web_search").handler({"query": "콜리", "max_results": 3}, ctx)
    assert calls == ["keenable", "bing", "ddg"]
    assert out["count"] == 1 and out["provider"] == "duckduckgo" and out["note"] == ""

    # keenable 이 바로 성공하면 뒤 엔진은 부르지 않는다
    calls.clear()
    def keen(query, max_results=5):
        calls.append("keenable")
        return [{"title": "K", "url": "https://example.com/k", "snippet": "s"}]

    monkeypatch.setattr(web_tools, "SEARCH_PROVIDERS", (("keenable", keen), ("bing", empty), ("duckduckgo", good)))
    out = get_tool("web_search").handler({"query": "콜리"}, ctx)
    assert calls == ["keenable"] and out["provider"] == "keenable"

    # 모두 실패 → count 0 + 안내 + 시도별 오류 메모
    monkeypatch.setattr(web_tools, "SEARCH_PROVIDERS", (("keenable", boom), ("bing", empty)))
    out = get_tool("web_search").handler({"query": "콜리"}, ctx)
    assert out["count"] == 0 and out["provider"] == "" and "다시 시도" in out["note"]
    assert any("keenable" in e and "503" in e for e in out["errors"])


def test_keenable_search_parsing(monkeypatch):
    payload = {
        "query": "파이썬", "mode": "pro",
        "results": [
            {"title": "파이썬 공식", "url": "https://python.org/", "snippet": "**최신** 버전\n설명", "description": "d"},
            {"title": "", "url": "https://docs.python.org/", "description": "설명만 있음"},
            {"title": "중복", "url": "https://python.org/", "snippet": "중복"},
            {"title": "주소 없음", "snippet": "버림"},
        ],
    }
    captured = {}

    def fake_fetch(url, **kw):
        captured.update(url=url, **kw)
        return json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json"

    monkeypatch.setattr(web_tools, "_fetch", fake_fetch)
    results = web_tools.search_keenable("파이썬", 5)
    assert [r["url"] for r in results] == ["https://python.org/", "https://docs.python.org/"]
    assert results[0]["title"] == "파이썬 공식" and results[0]["snippet"] == "**최신** 버전 설명"
    assert results[1]["title"] == "https://docs.python.org/" and results[1]["snippet"] == "설명만 있음"
    assert captured["url"].startswith("https://api.keenable.ai/v1/search/public")
    assert captured["headers"]["X-Keenable-Title"]
    assert json.loads(captured["data"].decode("utf-8"))["query"] == "파이썬"

    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (b"<html>not json</html>", "text/html"))
    with pytest.raises(ToolError):
        web_tools.search_keenable("파이썬", 3)


def test_bing_search_parsing(monkeypatch):
    page = (
        '<ol id="b_results">'
        '<li class="b_algo"><h2><a href="https://example.com/a">첫 <strong>결과</strong></a></h2>'
        '<p class="b_lineclamp2">첫째 <b>요약</b> 입니다</p></li>'
        '<li class="b_algo"><h2><a href="/relative">상대 주소</a></h2></li>'
        '<li class="b_algo"><h2><a href="https://example.com/b">둘째 결과</a></h2></li>'
        '</ol>'
    )
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (page.encode("utf-8"), "text/html"))
    results = web_tools.search_bing("콜리", 5)
    assert [r["url"] for r in results] == ["https://example.com/a", "https://example.com/b"]
    assert results[0]["title"] == "첫 결과" and "요약" in results[0]["snippet"]
    assert results[1]["snippet"] == ""


def test_fetch_url_falls_back_to_extractor_when_body_thin(tmp_path, monkeypatch):
    """직접 받은 본문이 너무 짧으면(JS 페이지) keenable → jina 추출기로 한 번 더 시도한다."""
    ctx = _ctx(tmp_path, [tmp_path])
    thin = "<html><head><title>앱</title></head><body><div id=root></div></body></html>"
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (thin.encode("utf-8"), "text/html"))

    called = []

    def fake_keenable(url, **kw):
        called.append("keenable")
        raise ToolError("HTTP 429", "transient")

    long_text = "본문 " * 120
    def fake_jina(url, **kw):
        called.append("jina")
        return {"title": "제대로 된 제목", "text": "Title: x\n\nMarkdown Content:\n" + long_text}

    monkeypatch.setattr(web_tools, "EXTRACT_PROVIDERS", (("keenable", fake_keenable), ("jina", fake_jina)))
    out = get_tool("fetch_url").handler({"url": "https://example.com/spa"}, ctx)
    assert called == ["keenable", "jina"]
    assert out["via"] == "jina" and out["title"] == "제대로 된 제목" and out["chars"] > 300

    # 직접 받은 본문이 충분히 길면 바깥 추출기는 부르지 않는다
    called.clear()
    rich = "<html><head><title>문서</title></head><body><p>" + ("가" * 600) + "</p></body></html>"
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (rich.encode("utf-8"), "text/html"))
    out = get_tool("fetch_url").handler({"url": "https://example.com/doc"}, ctx)
    assert called == [] and out["via"] == "direct"

    # 내 PC 주소(허용된 경우)는 바깥 추출기로 절대 보내지 않는다
    ctx_local = _ctx(tmp_path, [tmp_path])
    ctx_local.allow_local_fetch = True
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (thin.encode("utf-8"), "text/html"))
    sent = []
    monkeypatch.setattr(web_tools, "EXTRACT_PROVIDERS", (("jina", lambda url, **kw: sent.append(url) or {"text": ""}),))
    get_tool("fetch_url").handler({"url": "http://127.0.0.1:8765/"}, ctx_local)
    assert sent == []


def test_jina_and_keenable_fetch_parsing(monkeypatch):
    jina_body = "Title: Jina 제목\n\nURL Source: https://example.com\n\nMarkdown Content:\n# 제목\n본문".encode("utf-8")
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (jina_body, "text/plain"))
    got = web_tools.fetch_jina("https://example.com")
    assert got["title"] == "Jina 제목" and got["text"].startswith("# 제목")

    kee = {"url": "https://example.com", "title": "케이", "content": "## 본문"}
    monkeypatch.setattr(web_tools, "_fetch", lambda url, **kw: (json.dumps(kee, ensure_ascii=False).encode("utf-8"), "application/json"))
    got = web_tools.fetch_keenable("https://example.com")
    assert got == {"title": "케이", "text": "## 본문"}
