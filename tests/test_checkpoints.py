"""파일 체크포인트·되돌리기·승인 카드 미리보기(diff) + /api/runs/{id}/rollback."""

from __future__ import annotations

import json
import time
from pathlib import Path

from broccoli.core import checkpoints
from broccoli.db.connection import connect
from broccoli.tools import ToolContext, get_tool


def _ctx(settings, conn, work: Path, run_id: str = "run-ckpt") -> ToolContext:
    return ToolContext(settings=settings, conn=conn, run_id=run_id, allowed_folders=[str(work)])


def test_fs_write_and_delete_rollback_restores_original_state(tmp_path: Path, settings):
    work = tmp_path / "work"; work.mkdir()
    original_bytes = "원래 내용\n둘째 줄".encode("utf-8")
    a = work / "a.txt"; a.write_bytes(original_bytes)   # 이진 쓰기(Windows CRLF 번역 없이)
    c = work / "c.txt"; c.write_bytes("지울 파일".encode("utf-8"))
    b = work / "b.txt"
    conn = connect(settings.db_path)
    try:
        ctx = _ctx(settings, conn, work)
        write, delete = get_tool("fs_write").handler, get_tool("fs_delete").handler
        write({"path": str(a), "content": "바뀐 내용\n새 줄", "mode": "overwrite"}, ctx)
        assert a.read_text(encoding="utf-8").replace("\r\n", "\n") == "바뀐 내용\n새 줄"
        write({"path": str(b), "content": "새 파일"}, ctx)
        assert b.exists()
        write({"path": str(a), "content": "두 번째 내용", "mode": "overwrite"}, ctx)
        delete({"path": str(c)}, ctx)
        assert not c.exists()

        rows = checkpoints.list_for_run(conn, "run-ckpt")
        assert len(rows) == 4 and rows[0]["tool"] == "fs_write" and rows[3]["tool"] == "fs_delete"
        assert rows[0]["existed"] == 1 and rows[1]["existed"] == 0 and rows[3]["existed"] == 1
        assert rows[0]["backup_rel"] and rows[0]["backup_bytes"] == len(original_bytes)
        assert checkpoints.restorable_count(conn, "run-ckpt") == 3  # 파일 3개(a,b,c)

        result = checkpoints.restore_run(settings, conn, "run-ckpt")
        assert result["failed"] == []
        assert sorted(result["restored"]) == sorted([str(a), str(c)])
        assert result["removed"] == [str(b)]
        assert a.read_bytes() == original_bytes                      # 처음 상태로(바이트 그대로)
        assert c.read_text(encoding="utf-8") == "지울 파일"
        assert not b.exists()                                        # 이번에 만든 파일은 삭제
        assert checkpoints.restorable_count(conn, "run-ckpt") == 0
        again = checkpoints.restore_run(settings, conn, "run-ckpt")
        assert again == {"restored": [], "removed": [], "failed": []}
    finally:
        conn.close()


def test_dir_delete_and_outside_run_are_not_checkpointed(tmp_path: Path, settings):
    work = tmp_path / "work"; work.mkdir()
    folder = work / "sub"; folder.mkdir(); (folder / "x.txt").write_text("x", encoding="utf-8")
    conn = connect(settings.db_path)
    try:
        ctx = _ctx(settings, conn, work, run_id="run-dir")
        get_tool("fs_delete").handler({"path": str(folder)}, ctx)
        assert not folder.exists()
        assert checkpoints.list_for_run(conn, "run-dir") == []        # 폴더 삭제는 백업하지 않는다

        # run 밖(run_id 없음)에서 쓴 파일은 체크포인트를 만들지 않는다
        no_run_ctx = ToolContext(settings=settings, conn=conn, run_id="", allowed_folders=[str(work)])
        get_tool("fs_write").handler({"path": str(work / "plain.txt"), "content": "그냥 쓰기"}, no_run_ctx)
        assert conn.execute("SELECT COUNT(*) FROM file_checkpoints").fetchone()[0] == 0
    finally:
        conn.close()


def test_preview_functions_for_write_and_delete(tmp_path: Path, settings):
    work = tmp_path / "work"; work.mkdir()
    existing = work / "memo.txt"; existing.write_text("첫 줄\n둘째 줄\n셋째 줄", encoding="utf-8")
    conn = connect(settings.db_path)
    try:
        ctx = _ctx(settings, conn, work)
        write_preview = get_tool("fs_write").preview
        # 새 파일 → "+ " 줄 미리보기
        new_preview = write_preview({"path": str(work / "new.txt"), "content": "안녕\n콜리"}, ctx)
        assert "새 파일" in new_preview and "+ 안녕" in new_preview and "+ 콜리" in new_preview
        # 덮어쓰기 → 지금 내용과의 차이(diff)
        diff = write_preview({"path": str(existing), "content": "첫 줄\n바뀐 둘째 줄\n셋째 줄"}, ctx)
        assert "덮어쓰기" in diff and "-둘째 줄" in diff and "+바뀐 둘째 줄" in diff and "첫 줄" in diff
        # 똑같은 내용이면 변경 없음
        assert "변경 없음" in write_preview({"path": str(existing), "content": "첫 줄\n둘째 줄\n셋째 줄"}, ctx)

        delete_preview = get_tool("fs_delete").preview
        text = delete_preview({"path": str(existing)}, ctx)
        assert "휴지통으로 옮깁니다" in text and "앞부분" in text and "첫 줄" in text
        assert "완전히 지웁니다" in delete_preview({"path": str(existing), "permanent": True}, ctx)
        folder = work / "box"; folder.mkdir(); (folder / "in.txt").write_text("x", encoding="utf-8")
        dir_text = delete_preview({"path": str(folder)}, ctx)
        assert "폴더를" in dir_text and "파일 1개" in dir_text
    finally:
        conn.close()


# ── 실행기·API 통합 ─────────────────────────────────────────
def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup(client, auth, fake_llm, **extra):
    payload = {"llm.provider": "custom", "providers.custom.base_url": fake_llm.openai_base,
               "llm.primary_model": {"provider": "custom", "model": "fake/model-a"}}
    payload.update(extra)
    assert client.put("/api/settings", headers=auth, json=payload).status_code == 200


def _wait(client, auth, run_id, statuses, timeout=8.0):
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in statuses:
            return status
        time.sleep(0.04)
    return status


def _start(client, auth, text):
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    run_id = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text}).json()["run_id"]
    return sid, run_id


def test_approval_card_carries_diff_preview_and_rollback_api(client, auth, fake_llm, tmp_path):
    work = tmp_path / "work"; work.mkdir()
    target = work / "report.txt"; target.write_text("원래 보고서 내용", encoding="utf-8")
    _setup(client, auth, fake_llm, allowed_folders=[str(work)])
    fake_llm.script = [
        _plan("tool", tool="fs_write", args={"path": str(target), "content": "바뀐 보고서 내용", "mode": "overwrite"}),
        _plan("respond", text="보고서를 고쳤어요."),
    ]
    sid, run_id = _start(client, auth, "보고서를 바뀐 내용으로 고쳐 줘")
    status = _wait(client, auth, run_id, ("waiting_approval", "completed", "failed", "canceled"))
    assert status["status"] == "waiting_approval"

    from broccoli.db.connection import connect as _connect
    conn = _connect(client.app.state.settings.db_path)
    try:
        rows = conn.execute("SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,)).fetchall()
    finally:
        conn.close()
    assert rows, "approval 이벤트가 없습니다"
    payload = json.loads(rows[-1]["payload_json"])
    preview = payload.get("preview", "")
    assert "덮어쓰기" in preview and "-원래 보고서 내용" in preview and "+바뀐 보고서 내용" in preview
    assert payload["tool"] == "fs_write"

    approved = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                           json={"approval_id": payload["approval_id"], "decision": "approved"})
    assert approved.status_code == 200
    status = _wait(client, auth, run_id, ("completed", "failed", "canceled"))
    assert status["status"] == "completed", status
    assert target.read_text(encoding="utf-8") == "바뀐 보고서 내용"
    assert status["restorable"] == 1

    # 실행 중에는 되돌리기를 막는다(완료 상태에서만)
    assert client.post(f"/api/runs/{run_id}/rollback").status_code == 401
    rolled = client.post(f"/api/runs/{run_id}/rollback", headers=auth)
    assert rolled.status_code == 200
    body = rolled.json()
    assert body["ok"] is True and body["restored"] == [str(target)] and body["removed"] == [] and body["failed"] == []
    assert target.read_text(encoding="utf-8") == "원래 보고서 내용"
    assert client.get(f"/api/runs/{run_id}", headers=auth).json()["restorable"] == 0
    assert client.post(f"/api/runs/{run_id}/rollback", headers=auth).json()["restored"] == []
    assert client.post("/api/runs/없는id/rollback", headers=auth).status_code == 404
