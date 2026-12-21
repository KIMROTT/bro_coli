"""M3-6 승인 마찰 줄이기 — A) 자율 모드 읽기 전용 파이프 체인·접두어 설정 UI, B) '접두어까지 앞으로 항상 허용', D) fs 도구 우선 프롬프트·도구 설명."""

from __future__ import annotations

from pathlib import Path

import json
import os
import time

import pytest

from broccoli.core import policy, prompts
from broccoli.db.connection import connect
from broccoli.tools import get_tool

TERMINAL = ("completed", "failed", "canceled")


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup(client, auth, fake_llm, **extra):
    payload = {
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
    }
    payload.update(extra)
    r = client.put("/api/settings", headers=auth, json=payload)
    assert r.status_code == 200, r.text


def _start(client, auth, text="요청"):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def _wait(client, auth, run_id, statuses=TERMINAL, timeout=10.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status["status"] in statuses:
            return status
        time.sleep(0.04)
    return status


def _db(settings, sql, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _pending_approval(settings, run_id):
    rows = _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'approval' ORDER BY id DESC LIMIT 1",
               (run_id,))
    assert rows, "approval 이벤트가 없습니다"
    return json.loads(rows[0]["payload_json"])


def _notices(settings, run_id):
    return [json.loads(e["payload_json"])["text"] for e in
            _db(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'notice'", (run_id,))]


def _allowlist(settings):
    rows = _db(settings, "SELECT value_json FROM app_settings WHERE key = 'command_allowlist'")
    return json.loads(rows[0]["value_json"]) if rows else []


def _steps_text(settings, run_id):
    rows = _db(settings, "SELECT observation FROM run_steps WHERE run_id = ? ORDER BY step_no", (run_id,))
    return " | ".join(str(r["observation"] or "") for r in rows)


# ── A. 자율 모드 — 읽기 전용 접두어끼리의 파이프 체인 ─────────────────────
def test_autonomy_allows_readonly_pipe_chains_only():
    allowed = [
        r"Get-ChildItem C:\Users -Recurse -Filter *.md | Sort-Object Length -Descending | Select-Object -First 5 | Format-Table -AutoSize",
        r"gci C:\Users -r -filter *.md -ea 0 | sort Length -desc | select -first 5 | ft -auto",
        r"dir C:\Users\*.md /s /b | Select-String foo",
        r"Get-Content a.txt | Measure-Object -Line | Out-String",
        r"gci . | where { $_.Length -gt 10 }",
        r"Get-ChildItem.exe . | Format-List",
        r"gci . | sort | select | ft",
        "dir C:\\Users",
        "gci C:\\Users -r -filter *.md -ea 0",
    ]
    for cmd in allowed:
        verdict, reason = policy.check("shell_exec", {"command": cmd}, mode="autonomy", allowed_folders=["C:\\", "D:\\"])
        assert verdict == policy.VERDICT_ALLOW, (cmd, verdict, reason)
    # 허용 폴더 밖 절대경로 읽기는 자율 모드에서도 승인 필요(감사 H1)
    assert policy.check("shell_exec", {"command": "Get-ChildItem C:\\Windows"}, mode="autonomy", allowed_folders=[str(Path.home())])[0] == policy.VERDICT_APPROVAL
    assert policy.check("shell_exec", {"command": "Get-Content C:\\Windows\\win.ini"}, mode="autonomy", allowed_folders=[str(Path.home())])[0] == policy.VERDICT_APPROVAL
    # 접두어 설정을 비워도 읽기 전용 파이프 체인은 통과한다(별도 화이트리스트)
    assert policy.check("shell_exec", {"command": "gci . | sort Name | ft"}, mode="autonomy", shell_prefixes=[])[0] == policy.VERDICT_ALLOW


def test_autonomy_pipe_redirect_write_and_danger_still_need_approval():
    blocked = [
        "Get-ChildItem . | Remove-Item",
        "Get-ChildItem . | Remove-Item -Recurse -Force",
        "Get-ChildItem . | Out-File x",
        "Get-ChildItem . | Set-Content x",
        "Get-Content a.txt | Add-Content b.txt",
        "Get-ChildItem . | Invoke-Expression",
        "Get-ChildItem . | cmd /c dir",
        "cmd /c dir *.md | Format-Table",
        "Get-ChildItem . > out.txt",
        "Get-ChildItem . 2>$null | Format-Table",
        "Get-ChildItem . >> out.txt",
        "Get-ChildItem . | Tee-Object out.txt",
        "Get-ChildItem . ; Remove-Item x",
        "Get-ChildItem . && whoami",
        "Get-ChildItem . || whoami",
        "Get-ChildItem . & Remove-Item x",
        "echo $(whoami)",
        "gci . | %{ Remove-Item $_ }",
        "gci . |",
        "| gci .",
        "Remove-Item x",
        "Set-Content a.txt hi",
        "Invoke-WebRequest http://x.test",
    ]
    for cmd in blocked:
        verdict, reason = policy.check("shell_exec", {"command": cmd}, mode="autonomy")
        assert verdict == policy.VERDICT_APPROVAL, (cmd, verdict, reason)
    # 금지 규칙(approvals.deny)은 파이프 체인보다 우선한다
    verdict, reason = policy.check("shell_exec", {"command": "git push --force origin main | sort"},
                                   mode="autonomy", deny=list(policy.DEFAULT_DENY))
    assert verdict == policy.VERDICT_DENY and "금지된 명령" in reason
    # 승인 모드·읽기 전용 모드의 기존 동작은 그대로
    assert policy.check("shell_exec", {"command": "gci . | sort"}, mode="approve")[0] == policy.VERDICT_APPROVAL
    assert policy.check("shell_exec", {"command": "gci . | sort"}, mode="readonly")[0] == policy.VERDICT_DENY


def test_shell_autonomy_prefixes_setting_api(client, auth):
    r = client.put("/api/settings", headers=auth, json={"shell_autonomy_prefixes": ["  Write-Output ", "mycmd", "WRITE-OUTPUT", ""]})
    assert r.status_code == 200, r.text
    assert r.json()["settings"]["shell_autonomy_prefixes"] == ["write-output", "mycmd"]
    assert client.get("/api/settings", headers=auth).json()["settings"]["shell_autonomy_prefixes"] == ["write-output", "mycmd"]
    # 공백은 하나로 정리되고 소문자로 저장된다
    r2 = client.put("/api/settings", headers=auth, json={"shell_autonomy_prefixes": ["  Python   --version "]})
    assert r2.status_code == 200 and r2.json()["settings"]["shell_autonomy_prefixes"] == ["python --version"]
    # 빈 목록도 저장 가능(그때는 기본 목록 없이 읽기 전용 화이트리스트만)
    assert client.put("/api/settings", headers=auth, json={"shell_autonomy_prefixes": []}).status_code == 200
    for bad in ("notalist", ["a|b"], ["a;b"], ["a>b"], ["a,b".replace(",", "&&")], ["x" * 41], ["a<b"], ["a`b"], ["$x"], 123):
        assert client.put("/api/settings", headers=auth, json={"shell_autonomy_prefixes": bad}).status_code == 422, bad
    assert client.put("/api/settings", headers=auth, json={"shell_autonomy_prefixes": ["p" + str(i) for i in range(51)]}).status_code == 422


def test_cmd_readonly_sequences_autonomy_and_prefix():
    allowed = [
        "cmd /c dir C:\\ /a /-c",
        "cmd /c dir D:\\ /a /-c",
        "cmd /c wmic logicaldisk get name,size,drivetype",
        "wmic logicaldisk get name,size",
        "cmd /c ipconfig /all",
        "cmd /c systeminfo",
        "CMD /C DIR C:\\",
    ]
    for cmd in allowed:
        verdict, reason = policy.check("shell_exec", {"command": cmd}, mode="autonomy", allowed_folders=["C:\\", "D:\\"])
        assert verdict == policy.VERDICT_ALLOW, (cmd, verdict, reason)
    blocked = [
        "cmd /c del x",
        "cmd /c rd /s /q C:\\x",
        "cmd /c copy a b",
        "cmd /k dir",
        "cmd /c dir C:\\ & del x",
        "cmd /c dir C:\\ ; whoami",
        "cmd /c dir C:\\ && del x",
        "cmd /c dir C:\\ > out.txt",
        "cmd /c dir C:\\ | findstr x",
        "cmd /c wmic process call create calc",
        "wmic process call create calc",
        "cmd /c wmic os delete",
    ]
    for cmd in blocked:
        verdict, reason = policy.check("shell_exec", {"command": cmd}, mode="autonomy")
        assert verdict == policy.VERDICT_APPROVAL, (cmd, verdict, reason)
    # 접두어 기억 — cmd 조회 명령은 토큰 순서 단위로
    assert policy.shell_command_prefix("cmd /c dir D:\\ /a /-c") == "cmd /c dir"
    assert policy.shell_command_prefix("CMD /C WMIC LogicalDisk Get Name,Size") == "cmd /c wmic logicaldisk get"
    assert policy.persistent_prefix_scope("shell_exec", {"command": "cmd /c wmic logicaldisk get name,size,drivetype"}) == "shell_prefix:cmd /c wmic logicaldisk get"
    allow_dir = ["shell_prefix:cmd /c dir"]
    for ok in ("cmd /c dir C:\\ /a /-c", "cmd /c dir D:\\ /a /-c", "cmd /c dir /s /b *.md"):
        assert policy.check("shell_exec", {"command": ok}, mode="approve", persistent_allow=allow_dir)[0] == policy.VERDICT_ALLOW, ok
    for risky in ("cmd /c del x", "cmd /c dir C:\\ & del x", "cmd /c dir C:\\ > out.txt", "cmd /c dir C:\\ && del x", "cmd /c dir C:\\ ; whoami"):
        assert policy.check("shell_exec", {"command": risky}, mode="approve", persistent_allow=allow_dir)[0] == policy.VERDICT_APPROVAL, risky
    wmic_key = ["shell_prefix:cmd /c wmic logicaldisk get"]
    assert policy.check("shell_exec", {"command": "cmd /c wmic logicaldisk get name,size,drivetype"}, mode="approve", persistent_allow=wmic_key)[0] == policy.VERDICT_ALLOW
    assert policy.check("shell_exec", {"command": "cmd /c wmic process call create calc"}, mode="approve", persistent_allow=wmic_key)[0] == policy.VERDICT_APPROVAL
    # 승인 모드는 여전히 카드(차단이 아니라 승인) — 자율 모드와 구분
    assert policy.check("shell_exec", {"command": "cmd /c dir C:\\"}, mode="approve")[0] == policy.VERDICT_APPROVAL
    assert policy.check("shell_exec", {"command": "cmd /c dir C:\\"}, mode="readonly")[0] == policy.VERDICT_DENY


# ── B. '앞으로 항상 허용 · 접두어'(읽기 전용 명령만) ──────────────────────
def test_persistent_prefix_scope_units():
    assert policy.shell_command_prefix("  Get-ChildItem C:\\x | Sort-Object") == "get-childitem"
    assert policy.shell_command_prefix("Get-ChildItem.exe .") == "get-childitem"
    assert policy.shell_command_prefix("gci . | Remove-Item x") is None        # 쓰기 조각이 섞이면 접두어 자격 없음
    assert policy.shell_command_prefix("gci . > out.txt") is None              # 리다이렉트
    assert policy.shell_command_prefix("cmd /c copy a b") is None              # cmd 라도 조회 하위 명령이 아니면 접두어 자격 없음
    assert policy.persistent_prefix_scope("shell_exec", {"command": "Get-ChildItem . | Format-Table"}) == "shell_prefix:get-childitem"
    assert policy.persistent_prefix_scope("fs_write", {"path": "a"}) is None
    assert policy.persistent_prefix_scope("shell_exec", {"command": "Remove-Item x"}) is None
    # 접두어 기억이 있으면 같은 접두어의 읽기 명령·읽기 파이프 체인은 카드 없이 통과
    allow = ["shell_prefix:get-childitem"]
    for ok in ("Get-ChildItem C:\\Users -Recurse -Filter *.md | Sort-Object Length | Format-Table",
               "Get-ChildItem .", "get-childitem . | Measure-Object"):
        assert policy.check("shell_exec", {"command": ok}, mode="approve", persistent_allow=allow)[0] == policy.VERDICT_ALLOW, ok
    # 같은 접두어로 시작해도 쓰기·리다이렉트·연결이 섞이면 통과 못 한다
    for risky in ("Get-ChildItem . | Remove-Item x", "Get-ChildItem . | Out-File x", "Get-ChildItem . > out.txt",
                  "Get-ChildItem .; Remove-Item x", "Get-ChildItem . && whoami", "Get-ChildItem . & Remove-Item x"):
        assert policy.check("shell_exec", {"command": risky}, mode="approve", persistent_allow=allow)[0] == policy.VERDICT_APPROVAL, risky
    # 다른 접두어는 해당 없음 · 정확한 명령 기억은 다른 명령으로 확장되지 않음
    assert policy.check("shell_exec", {"command": "Select-String x a.txt"}, mode="approve", persistent_allow=allow)[0] == policy.VERDICT_APPROVAL
    assert policy.check("shell_exec", {"command": "Get-ChildItem ."}, mode="approve", persistent_allow=["shell:get-childitem ."])[0] == policy.VERDICT_ALLOW
    assert policy.check("shell_exec", {"command": "Get-ChildItem . -Recurse"}, mode="approve", persistent_allow=["shell:get-childitem ."])[0] == policy.VERDICT_APPROVAL
    # 금지 규칙은 접두어 기억보다 우선
    verdict, _ = policy.check("shell_exec", {"command": "git push --force origin main | sort"}, mode="approve",
                              persistent_allow=["shell_prefix:git push"], deny=list(policy.DEFAULT_DENY))
    assert verdict == policy.VERDICT_DENY
    # 자율 모드에서는 영구 허용 목록을 쓰지 않는다(기존 규칙)
    assert policy.check("shell_exec", {"command": "mycmd --x"}, mode="autonomy", persistent_allow=["shell_prefix:mycmd"])[0] == policy.VERDICT_APPROVAL


def test_prefix_always_allow_approval_flow(client, auth, fake_llm, settings):
    _setup(client, auth, fake_llm)                      # 승인 모드
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "Get-ChildItem . | Sort-Object Name"}, thought="목록"),
        _plan("respond", text="봤어요."),
    ]
    sid, run_id = _start(client, auth, "목록 보여줘")
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval"
    payload = _pending_approval(settings, run_id)
    assert payload["allow_for_always"] is True and payload["allow_for_prefix"] is True
    assert payload["prefix_token"] == "get-childitem"
    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved", "always_allow_prefix": True})
    assert r.status_code == 200, r.text
    assert _wait(client, auth, run_id)["status"] == "completed"
    assert _allowlist(settings) == ["shell_prefix:get-childitem"]      # 명령 전체(shell:...)는 저장되지 않는다
    assert any("'get-childitem' 로 시작하는 읽기 명령을 '앞으로 항상 허용'으로 저장했어요" in t for t in _notices(settings, run_id))

    # 새 대화 — 같은 접두어로 시작하는 다른 읽기 명령은 카드 없이 실행된다
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "Get-ChildItem . | Measure-Object"}, thought="세기"),
        _plan("respond", text="또 봤어요."),
    ]
    sid2, run_id2 = _start(client, auth, "다시 목록")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed" and status2["step_no"] == 1
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id2,))

    # 같은 접두어라도 쓰기 조각이 섞이면 카드를 띄운다 (접두어 옵션도 없음)
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "Get-ChildItem . | Remove-Item -Recurse"}, thought="정리"),
        _plan("respond", text="물어봤어요."),
    ]
    sid3, run_id3 = _start(client, auth, "정리해줘")
    status3 = _wait(client, auth, run_id3, ("waiting_approval",) + TERMINAL)
    assert status3["status"] == "waiting_approval"
    payload3 = _pending_approval(settings, run_id3)
    assert payload3["allow_for_prefix"] is False and payload3["prefix_token"] is None
    assert payload3["allow_for_always"] is True                       # 명령 한 줄 기억은 여전히 가능
    client.post(f"/api/runs/{run_id3}/approvals", headers=auth, json={"approval_id": payload3["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run_id3)["status"] == "completed"

    # 다른 읽기 접두어는 여전히 묻는다
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "Select-String foo bar.txt"}, thought="검색"),
        _plan("respond", text="물어봤어요."),
    ]
    sid4, run_id4 = _start(client, auth, "검색해줘")
    status4 = _wait(client, auth, run_id4, ("waiting_approval",) + TERMINAL)
    assert status4["status"] == "waiting_approval"
    payload4 = _pending_approval(settings, run_id4)
    assert payload4["allow_for_prefix"] is True and payload4["prefix_token"] == "select-string"
    client.post(f"/api/runs/{run_id4}/approvals", headers=auth, json={"approval_id": payload4["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run_id4)["status"] == "completed"


# ── 실행기 연동(A) — 설정한 접두어·파이프 체인이 승인 없이 실제 실행 ──────
@pytest.mark.skipif(os.name != "nt", reason="PowerShell 셸 실행은 Windows 에서만 확인한다")
def test_autonomy_custom_prefix_and_pipe_chain_run_without_approval(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.md").write_text("a", encoding="utf-8")
    (work / "b.md").write_text("b", encoding="utf-8")
    _setup(client, auth, fake_llm, approval_mode="autonomy", shell_autonomy_prefixes=["Write-Output"])
    # 1) 사용자가 설정에 넣은 접두어 명령은 자동 실행
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "Write-Output hi-prefix-marker"}, thought="출력"),
        _plan("respond", text="출력했어요."),
    ]
    sid, run_id = _start(client, auth, "출력해줘")
    status = _wait(client, auth, run_id)
    assert status["status"] == "completed" and status["step_no"] == 1
    assert "hi-prefix-marker" in _steps_text(settings, run_id)
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,))

    # 1b) cmd /c dir 같은 Windows 기본 조회 명령도 자율 모드에서 승인 없이 실행 (M3-6 A+)
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "cmd /c dir /b"}, thought="목록"),
        _plan("respond", text="봤어요."),
    ]
    sid_cmd, run_cmd = _start(client, auth, "폴더 목록")
    status_cmd = _wait(client, auth, run_cmd)
    assert status_cmd["status"] == "completed" and status_cmd["step_no"] == 1
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_cmd,))

    # 2) 읽기 전용 명령끼리의 파이프 체인은 승인 없이 실행 (Format-Table 포함 — 하드 블록 오탐 수정분)
    cmd = f"Get-ChildItem '{work}' -Filter *.md | Sort-Object Name -Descending | Format-Table Name -HideTableHeaders"
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": cmd}, thought="목록"),
        _plan("respond", text="목록이에요."),
    ]
    sid2, run_id2 = _start(client, auth, "목록 보여줘")
    status2 = _wait(client, auth, run_id2)
    assert status2["status"] == "completed" and status2["step_no"] == 1
    text = _steps_text(settings, run_id2)
    assert "b.md" in text and "a.md" in text and "하드 블록" not in text
    assert not _db(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id2,))

    # 3) 같은 자율 모드라도 리다이렉트(>)가 붙으면 승인 카드가 뜬다
    out_file = work / "out.txt"
    cmd2 = f"Get-ChildItem '{work}' | Out-String > '{out_file}'"
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": cmd2}, thought="저장"),
        _plan("respond", text="물어봤어요."),
    ]
    sid3, run_id3 = _start(client, auth, "파일에 저장해줘")
    status3 = _wait(client, auth, run_id3, ("waiting_approval",) + TERMINAL)
    assert status3["status"] == "waiting_approval"
    payload3 = _pending_approval(settings, run_id3)
    assert payload3["allow_for_prefix"] is False                      # 자율 모드에는 기억 옵션 없음
    assert payload3["allow_for_always"] is False
    client.post(f"/api/runs/{run_id3}/approvals", headers=auth, json={"approval_id": payload3["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run_id3)["status"] == "completed"
    assert not out_file.exists()

    # 4) 접두어 설정을 바꾸면 예전 접두어는 다시 승인을 묻는다(설정이 기본 목록을 대체)
    _setup(client, auth, fake_llm, approval_mode="autonomy", shell_autonomy_prefixes=["Write-Output"])
    fake_llm.script = [
        _plan("tool", tool="shell_exec", args={"command": "mycmd --not-allowed"}, thought="실행"),
        _plan("respond", text="물어봤어요."),
    ]
    sid4, run_id4 = _start(client, auth, "mycmd 실행")
    status4 = _wait(client, auth, run_id4, ("waiting_approval",) + TERMINAL)
    assert status4["status"] == "waiting_approval"
    payload4 = _pending_approval(settings, run_id4)
    client.post(f"/api/runs/{run_id4}/approvals", headers=auth, json={"approval_id": payload4["approval_id"], "decision": "rejected"})
    assert _wait(client, auth, run_id4)["status"] == "completed"


# ── D. 프롬프트·도구 설명 — 파일 도구 우선 ────────────────────────────────
def test_prompts_and_shell_description_prefer_fs_tools():
    assert "파일 목록·검색·내용 읽기는 shell_exec 대신 fs_list·fs_search·fs_read 를 먼저 쓴다" in prompts.HARD_RULES
    assert "fs_list·fs_search·fs_read 를 먼저 쓰고, shell_exec 는 그것으로 안 되는 일에만 쓴다" in prompts.EXECUTION_GUIDANCE
    spec = get_tool("shell_exec")
    assert spec is not None
    assert spec.description.startswith("파일 목록·검색·내용 읽기는 fs_list·fs_search·fs_read 를 먼저 쓰고")
    assert "읽기 전용 접두어의 파이프 체인만 자동 실행" in spec.description
    # 시스템 프롬프트(기본 인자)에 두 안내가 모두 들어간다
    system = prompts.build_system_prompt()
    assert "fs_list·fs_search·fs_read 를 먼저 쓴다" in system
    assert "shell_exec 는 그것으로 안 되는 일에만 쓴다" in system


# ── UI 정적 가드 ─────────────────────────────────────────────────────────
def test_m36_ui_static(client):
    chat = client.get("/chat.js").text
    for needle in ['data-act="prefix-allow"', "always_allow_prefix", "읽기 명령도 다음에도 묻지 않기",
                   "prefixChkEl", "alwaysChkEl"]:
        assert needle in chat, needle
    st = client.get("/settings.js").text
    for needle in ["set-shell-prefixes", "shell_autonomy_prefixes", "shell_prefix:", "allowLabel",
                   "자율 모드에서 승인 없이 실행할 명령 접두어", "읽기 전용 명령"]:
        assert needle in st, needle
