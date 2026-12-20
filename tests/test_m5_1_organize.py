"""M5-1 폴더 정리 비서 — fs_mkdir·fs_move·fs_batch_move·fs_plan_organize, 승인 카드 1장, 되돌리기, 정책."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest

from broccoli.config import Settings
from broccoli.core import checkpoints, policy, prompts
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db
from broccoli.tools import ToolContext, ToolError, get_tool, validate_args

TERMINAL = ("completed", "failed", "canceled")


def _settings(tmp_path) -> Settings:
    s = Settings(data_dir=tmp_path / "Broccoli", token="test-launch-token-1234567890",
                 reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    init_db(s.db_path)
    return s


def _ctx(s: Settings, work: Path, *, conn=None, run_id: str = "") -> ToolContext:
    return ToolContext(settings=s, conn=conn, run_id=run_id, allowed_folders=[str(work)])


def _call(name: str, args: dict, ctx: ToolContext):
    return get_tool(name).handler(args, ctx)


def _make_run(conn) -> str:
    sess = repo.create_session(conn, "정리 테스트")
    run = repo.create_run(conn, sess["id"], "폴더 정리해 줘")
    return run["id"]


def _plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _setup(client, auth, fake_llm, work: Path):
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom",
        "providers.custom.base_url": fake_llm.openai_base,
        "llm.primary_model": {"provider": "custom", "model": "fake/model-a"},
        "allowed_folders": [str(work)],
    })
    assert r.status_code == 200, r.text


def _start(client, auth, text="다운로드 폴더 정리해 줘") -> str:
    sid = client.post("/api/sessions", headers=auth, json={}).json()["id"]
    r = client.post(f"/api/sessions/{sid}/messages", headers=auth, json={"content": text})
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def _wait_approval(settings: Settings, run_id: str, timeout=3.0):
    """승인 이벤트가 DB에 기록될 때까지 기다린다(run 상태가 먼저 waiting_approval 로 바뀔 수 있다)."""
    deadline = time.time() + timeout
    rows = []
    while time.time() < deadline:
        rows = _db_query(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,))
        if rows:
            return rows
        time.sleep(0.02)
    return rows


def _wait(client, auth, run_id: str, statuses=TERMINAL, timeout=10.0):
    deadline = time.time() + timeout
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/runs/{run_id}", headers=auth).json()
        if status.get("status") in statuses:
            return status
        time.sleep(0.04)
    return status


def _db_query(settings: Settings, sql: str, params=()):
    conn = connect(settings.db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


# ── fs_mkdir ────────────────────────────────────────────────
def test_fs_mkdir_creates_nested_and_is_idempotent(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    ctx = _ctx(s, work)
    res = _call("fs_mkdir", {"path": str(work / "문서" / "2026")}, ctx)
    assert res["created"] is True and (work / "문서" / "2026").is_dir()
    again = _call("fs_mkdir", {"path": str(work / "문서" / "2026")}, ctx)
    assert again["created"] is False and again["existed"] is True
    (work / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ToolError, match="같은 이름의 파일이 이미 있어요"):
        _call("fs_mkdir", {"path": str(work / "file.txt")}, ctx)
    outside = tmp_path / "outside"
    with pytest.raises(ToolError) as err:
        _call("fs_mkdir", {"path": str(outside / "x")}, ctx)
    assert err.value.error_class == "policy"


# ── fs_move ─────────────────────────────────────────────────
def test_fs_move_basic_and_into_existing_folder(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    conn = connect(s.db_path)
    try:
        run_id = _make_run(conn)
        ctx = _ctx(s, work, conn=conn, run_id=run_id)
        (work / "a.txt").write_text("A", encoding="utf-8")
        res = _call("fs_move", {"from": str(work / "a.txt"), "to": str(work / "문서" / "a.txt")}, ctx)
        assert res["moved"] is True and res["renamed"] is False
        assert (work / "문서" / "a.txt").read_text(encoding="utf-8") == "A"
        assert not (work / "a.txt").exists()
        # to 가 이미 있는 폴더 → 그 안으로 원래 이름 유지
        (work / "문서2").mkdir()
        (work / "b.txt").write_text("B", encoding="utf-8")
        res2 = _call("fs_move", {"from": str(work / "b.txt"), "to": str(work / "문서2")}, ctx)
        assert res2["moved"] is True and Path(res2["to"]) == work / "문서2" / "b.txt"
        assert (work / "문서2" / "b.txt").exists()
        assert repo.move_restorable_count(conn, run_id) == 2
    finally:
        conn.close()


def test_fs_move_conflict_rename_skip_fail_never_overwrites(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    (work / "dest").mkdir(parents=True)
    (work / "dest" / "보고서.pdf").write_text("기존", encoding="utf-8")
    ctx = _ctx(s, work)
    # rename(기본): 보고서 (1).pdf — 기존 파일 내용은 그대로
    (work / "보고서.pdf").write_text("새1", encoding="utf-8")
    res = _call("fs_move", {"from": str(work / "보고서.pdf"), "to": str(work / "dest" / "보고서.pdf")}, ctx)
    assert res["moved"] is True and res["renamed"] is True and res["conflict"] is True
    assert Path(res["to"]).name == "보고서 (1).pdf"
    assert (work / "dest" / "보고서.pdf").read_text(encoding="utf-8") == "기존"
    assert (work / "dest" / "보고서 (1).pdf").read_text(encoding="utf-8") == "새1"
    # rename 번호는 첫 빈 번호: 두 번째는 (2)
    (work / "보고서.pdf").write_text("새2", encoding="utf-8")
    res2 = _call("fs_move", {"from": str(work / "보고서.pdf"), "to": str(work / "dest" / "보고서.pdf")}, ctx)
    assert Path(res2["to"]).name == "보고서 (2).pdf"
    # skip: 옮기지 않음
    (work / "보고서.pdf").write_text("새3", encoding="utf-8")
    res3 = _call("fs_move", {"from": str(work / "보고서.pdf"), "to": str(work / "dest" / "보고서.pdf"),
                             "on_conflict": "skip"}, ctx)
    assert res3["moved"] is False and res3["skipped"] is True
    assert (work / "보고서.pdf").exists() and (work / "보고서.pdf").read_text(encoding="utf-8") == "새3"
    # fail: 거부 + 기존 파일 보존
    with pytest.raises(ToolError, match="덮어쓰지 않았어요"):
        _call("fs_move", {"from": str(work / "보고서.pdf"), "to": str(work / "dest" / "보고서.pdf"),
                          "on_conflict": "fail"}, ctx)
    assert (work / "보고서.pdf").exists()
    assert (work / "dest" / "보고서.pdf").read_text(encoding="utf-8") == "기존"


def test_fs_move_rejects_root_self_descendant_and_outside(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    sub = work / "sub"
    sub.mkdir(parents=True)
    (sub / "x.txt").write_text("x", encoding="utf-8")
    ctx = _ctx(s, work)
    with pytest.raises(ToolError, match="허용 폴더 자체는 옮길 수 없어요"):
        _call("fs_move", {"from": str(work), "to": str(work / "sub" / "moved")}, ctx)
    with pytest.raises(ToolError) as err_out:
        _call("fs_move", {"from": str(sub / "x.txt"), "to": str(tmp_path / "work2" / "x.txt")}, ctx)
    assert err_out.value.error_class == "policy"
    with pytest.raises(ToolError, match="출발지와 도착지가 같아요"):
        _call("fs_move", {"from": str(sub / "x.txt"), "to": str(sub / "x.txt")}, ctx)
    with pytest.raises(ToolError, match="하위 폴더로 옮길 수 없어요"):
        _call("fs_move", {"from": str(sub), "to": str(sub / "inner")}, ctx)
    with pytest.raises(ToolError) as err:
        _call("fs_move", {"from": str(sub / "x.txt"), "to": str(tmp_path / "outside" / "x.txt")}, ctx)
    assert err.value.error_class == "policy"
    assert (sub / "x.txt").exists()


def test_fs_move_preview_mentions_conflict_and_no_delete(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    (work / "dest").mkdir(parents=True)
    (work / "dest" / "a.txt").write_text("old", encoding="utf-8")
    (work / "a.txt").write_text("new", encoding="utf-8")
    ctx = _ctx(s, work)
    spec = get_tool("fs_move")
    text = spec.preview({"from": str(work / "a.txt"), "to": str(work / "dest" / "a.txt")}, ctx)
    assert "파일 옮기기" in text and "a (1).txt" in text and "덮어쓰지 않음" in text
    text2 = spec.preview({"from": str(work / "a.txt"), "to": str(work / "dest2" / "a.txt")}, ctx)
    assert "삭제하는 파일은 없어요" in text2


# ── fs_batch_move ───────────────────────────────────────────
def _make_20(work: Path) -> list[dict]:
    moves = []
    for folder, ext, n in (("문서", ".pdf", 8), ("이미지", ".jpg", 9), ("영상", ".mp4", 3)):
        for i in range(1, n + 1):
            src = work / f"{folder}_{i}{ext}"
            src.write_bytes(b"x" * (100 * i))
            moves.append({"from": str(src), "to": str(work / folder / src.name)})
    return moves


def test_fs_batch_move_moves_20_files_and_records_batch(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    moves = _make_20(work)
    conn = connect(s.db_path)
    try:
        run_id = _make_run(conn)
        ctx = _ctx(s, work, conn=conn, run_id=run_id)
        res = _call("fs_batch_move", {"moves": moves}, ctx)
        assert res["total"] == 20 and res["moved"] == 20 and res["failed"] == [] and res["renamed"] == 0
        assert (work / "문서").is_dir() and len(list((work / "문서").glob("*.pdf"))) == 8
        assert len(list((work / "이미지").glob("*.jpg"))) == 9
        assert len(list((work / "영상").glob("*.mp4"))) == 3
        assert not list(work.glob("문서_*.pdf"))  # 원본은 옮겨짐
        assert res["batch_id"] and res["bytes_moved"] > 0
        assert set(res["folders"].values()) == {8, 9, 3}
        assert len(res["samples"][str(work / "이미지")]) == 5
        ops = _db_query(s, "SELECT * FROM move_ops WHERE batch_id = ?", (res["batch_id"],))
        assert len(ops) == 20 and all(o["state"] == "moved" for o in ops)
        batches = _db_query(s, "SELECT * FROM move_batches WHERE run_id = ?", (run_id,))
        assert len(batches) == 1 and batches[0]["undone_at"] is None
        assert repo.move_restorable_count(conn, run_id) == 20
    finally:
        conn.close()


def test_fs_batch_move_conflict_names_within_batch_and_existing(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    (work / "d1").mkdir(parents=True)
    (work / "d2").mkdir(parents=True)
    (work / "dest").mkdir(parents=True)
    (work / "d1" / "a.txt").write_text("d1", encoding="utf-8")
    (work / "d2" / "a.txt").write_text("d2", encoding="utf-8")
    (work / "dest" / "a.txt").write_text("기존", encoding="utf-8")
    ctx = _ctx(s, work)
    moves = [
        {"from": str(work / "d1" / "a.txt"), "to": str(work / "dest" / "a.txt")},
        {"from": str(work / "d2" / "a.txt"), "to": str(work / "dest" / "a.txt")},
    ]
    res = _call("fs_batch_move", {"moves": moves}, ctx)
    assert res["moved"] == 2 and res["renamed"] == 2
    assert (work / "dest" / "a.txt").read_text(encoding="utf-8") == "기존"
    assert (work / "dest" / "a (1).txt").read_text(encoding="utf-8") == "d1"
    assert (work / "dest" / "a (2).txt").read_text(encoding="utf-8") == "d2"


def test_fs_batch_move_skip_and_fail_policies_and_cap(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    (work / "dest").mkdir(parents=True)
    (work / "dest" / "x.txt").write_text("기존", encoding="utf-8")
    (work / "x.txt").write_text("새", encoding="utf-8")
    (work / "y.txt").write_text("와이", encoding="utf-8")
    ctx = _ctx(s, work)
    moves = [
        {"from": str(work / "x.txt"), "to": str(work / "dest" / "x.txt")},
        {"from": str(work / "y.txt"), "to": str(work / "dest" / "y.txt")},
    ]
    # skip: 충돌 항목만 건너뛰고 나머지는 이동
    skip_res = _call("fs_batch_move", {"moves": moves, "on_conflict": "skip"}, ctx)
    assert skip_res["moved"] == 1 and len(skip_res["skipped"]) == 1
    assert (work / "x.txt").exists() and (work / "dest" / "y.txt").exists()
    # fail: 충돌이 1건이라도 있으면 아무것도 옮기지 않는다
    (work / "z.txt").write_text("지", encoding="utf-8")
    moves2 = [
        {"from": str(work / "z.txt"), "to": str(work / "dest" / "z.txt")},
        {"from": str(work / "x.txt"), "to": str(work / "dest" / "x.txt")},
    ]
    with pytest.raises(ToolError, match="같은 이름의 항목이 이미 있어요"):
        _call("fs_batch_move", {"moves": moves2, "on_conflict": "fail"}, ctx)
    assert (work / "z.txt").exists() and not (work / "dest" / "z.txt").exists()
    # 300개 초과 거부
    too_many = [{"from": str(work / "x.txt"), "to": str(work / "dest" / f"x{i}.txt")} for i in range(301)]
    with pytest.raises(ToolError, match="최대 300개"):
        _call("fs_batch_move", {"moves": too_many}, ctx)
    # 빈 목록 거부
    with pytest.raises(ToolError, match="비어 있어요"):
        _call("fs_batch_move", {"moves": []}, ctx)


def test_fs_batch_move_invalid_item_rejects_whole_batch(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "ok.txt").write_text("ok", encoding="utf-8")
    ctx = _ctx(s, work)
    moves = [
        {"from": str(work / "ok.txt"), "to": str(work / "문서" / "ok.txt")},
        {"from": str(work / "없는파일.txt"), "to": str(work / "문서" / "없는파일.txt")},
    ]
    with pytest.raises(ToolError, match="아무것도 옮기지 않았어요") as err:
        _call("fs_batch_move", {"moves": moves}, ctx)
    assert "2번째" in err.value.message
    assert (work / "ok.txt").exists() and not (work / "문서").exists()
    # 항목 형식 오류
    with pytest.raises(ToolError, match="아무것도 옮기지 않았어요"):
        _call("fs_batch_move", {"moves": ["문자열", {"from": "a"}]}, ctx)


def test_fs_batch_move_partial_failure_continues(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    for name in ("a.txt", "b.txt", "c.txt"):
        (work / name).write_text(name, encoding="utf-8")
    conn = connect(s.db_path)
    real_move = shutil.move

    def flaky_move(src, dst, *a, **kw):
        if str(src).endswith("b.txt"):
            raise OSError("다른 프로그램이 사용 중")
        return real_move(src, dst, *a, **kw)

    monkeypatch.setattr("broccoli.tools.fs.shutil.move", flaky_move)
    try:
        run_id = _make_run(conn)
        ctx = _ctx(s, work, conn=conn, run_id=run_id)
        moves = [{"from": str(work / n), "to": str(work / "문서" / n)} for n in ("a.txt", "b.txt", "c.txt")]
        res = _call("fs_batch_move", {"moves": moves}, ctx)
        assert res["moved"] == 2 and len(res["failed"]) == 1
        assert res["failed"][0]["from"].endswith("b.txt")
        assert (work / "b.txt").exists()  # 실패한 항목은 원래 자리에
        assert (work / "문서" / "a.txt").exists() and (work / "문서" / "c.txt").exists()
        states = [o["state"] for o in _db_query(s, "SELECT state FROM move_ops WHERE batch_id = ?",
                                                (res["batch_id"],))]
        assert states.count("moved") == 2 and states.count("failed") == 1
        assert repo.move_restorable_count(conn, run_id) == 2
    finally:
        conn.close()


def test_fs_batch_move_preview_summary(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    moves = _make_20(work)
    (work / "문서").mkdir()
    (work / "문서" / "문서_1.pdf").write_text("기존", encoding="utf-8")
    ctx = _ctx(s, work)
    spec = get_tool("fs_batch_move")
    text = spec.preview({"moves": moves}, ctx)
    assert "파일 20개 정리(이동) — 3개 폴더로" in text
    assert "문서/" in text and "8개" in text and "이미지/" in text and "영상/" in text
    assert "이름 충돌 1건" in text and "문서_1 (1).pdf" in text
    assert "삭제하는 파일은 없어요" in text
    assert "… 외" in text  # 대표 5개 말고 나머지는 개수로
    # 요약 문장
    assert "파일 20개 정리(이동)" in spec.summary({"moves": moves})


# ── fs_plan_organize ─────────────────────────────────────────
def test_fs_plan_organize_type_classification(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    files = {"보고서.pdf": "문서", "사진.jpg": "이미지", "영상.mp4": "영상", "노래.mp3": "음악",
             "압축.zip": "압축", "설치.exe": "설치파일", "main.py": "코드"}
    for name in files:
        (work / name).write_bytes(b"data")
    ctx = _ctx(s, work)
    res = _call("fs_plan_organize", {"folder": str(work)}, ctx)
    assert res["total_candidates"] == 7 and res["group_by"] == "type"
    by_src = {Path(m["from"]).name: m for m in res["moves"]}
    for name, cat in files.items():
        assert by_src[name]["category"] == cat
        assert Path(by_src[name]["to"]) == work / cat / name
    assert res["groups"]["문서"]["count"] == 1 and "보고서.pdf" in res["groups"]["문서"]["samples"]
    assert "아무것도 옮기지 않" in res["note"] and "삭제하는 파일은 없습니다" in res["note"]
    assert (work / "보고서.pdf").exists()  # 아무것도 옮기지 않음


def test_fs_plan_organize_date_and_type_date(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    f1 = work / "a.pdf"
    f1.write_bytes(b"1")
    f2 = work / "b.jpg"
    f2.write_bytes(b"2")
    oct_ts = 1761000000  # 2025-10 (UTC 기준 연-월이 로컬과 같도록 넉넉히 안쪽)
    os.utime(f1, (oct_ts, oct_ts))
    ctx = _ctx(s, work)
    res = _call("fs_plan_organize", {"folder": str(work), "group_by": "date"}, ctx)
    target = Path(res["moves"][0]["to"])
    assert target.parent.parent == work and len(target.parent.name) == 7 and target.parent.name[4] == "-"
    res2 = _call("fs_plan_organize", {"folder": str(work), "group_by": "type_date"}, ctx)
    by_src = {Path(m["from"]).name: m for m in res2["moves"]}
    assert Path(by_src["a.pdf"]["to"]).parent.parent.name == "문서"
    assert Path(by_src["b.jpg"]["to"]).parent.parent.name == "이미지"
    assert all(len(Path(m["to"]).parent.name) == 7 for m in res2["moves"])


def test_fs_plan_organize_skips_hidden_temp_empty_folder_other(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "good.pdf").write_bytes(b"ok")
    (work / ".hidden.pdf").write_bytes(b"h")
    (work / "desktop.ini").write_bytes(b"i")
    (work / "x.tmp").write_bytes(b"t")
    (work / "~$doc.docx").write_bytes(b"w")
    (work / "empty.txt").write_bytes(b"")
    (work / "unknown.xyz").write_bytes(b"u")
    (work / "sub").mkdir()
    (work / "sub" / "nested.pdf").write_bytes(b"n")
    (work / "문서").mkdir()
    (work / "문서" / "already.pdf").write_bytes(b"a")
    ctx = _ctx(s, work)
    res = _call("fs_plan_organize", {"folder": str(work)}, ctx)
    assert [Path(m["from"]).name for m in res["moves"]] == ["good.pdf"]
    reasons = res["skipped"]["reasons"]
    assert reasons["hidden"] >= 1 and reasons["system"] == 1 and reasons["temp"] == 2
    assert reasons["empty"] == 1 and reasons["other"] == 1 and reasons["folder"] == 2
    # include_other + include_subfolders
    res2 = _call("fs_plan_organize", {"folder": str(work), "include_other": True, "include_subfolders": True}, ctx)
    names = {Path(m["from"]).name: m["category"] for m in res2["moves"]}
    assert names.get("unknown.xyz") == "기타" and names.get("nested.pdf") == "문서"
    assert "already.pdf" not in names  # 분류 폴더 자신은 건너뜀


def test_fs_plan_organize_categories_conflicts_and_roundtrip(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    (work / "계약서").mkdir(parents=True)
    (work / "계약서" / "계약.pdf").write_bytes(("기존").encode("utf-8"))
    (work / "계약.pdf").write_bytes(("새").encode("utf-8"))
    (work / "메모.pdf").write_bytes(("메모").encode("utf-8"))
    ctx = _ctx(s, work)
    res = _call("fs_plan_organize", {"folder": str(work), "categories": {"pdf": "계약서"}}, ctx)
    assert res["total_candidates"] == 2
    assert all(m["category"] == "계약서" for m in res["moves"])
    assert res["conflicts"]["count"] == 1 and "계약.pdf" in res["conflicts"]["samples"]
    # 계획의 moves 를 그대로 fs_batch_move 에 넘기는 라운드트립(이름 충돌은 번호)
    out = _call("fs_batch_move", {"moves": res["moves"]}, ctx)
    assert out["moved"] == 2 and out["renamed"] == 1
    assert (work / "계약서" / "계약.pdf").read_bytes() == "기존".encode("utf-8")
    assert (work / "계약서" / "계약 (1).pdf").read_bytes() == "새".encode("utf-8")
    assert (work / "계약서" / "메모.pdf").exists()
    # 잘못된 분류 이름(경로 문자) 거부
    with pytest.raises(ToolError, match="쓸 수 없는 문자"):
        _call("fs_plan_organize", {"folder": str(work), "categories": {"pdf": "../evil"}}, ctx)
    with pytest.raises(ToolError, match="group_by"):
        _call("fs_plan_organize", {"folder": str(work), "group_by": "size"}, ctx)


def test_fs_plan_organize_truncated_and_limits(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    for i in range(5):
        (work / f"f{i}.pdf").write_bytes(b"x")
    monkeypatch.setattr("broccoli.tools.fs.PLAN_MAX_FILES", 3)
    ctx = _ctx(s, work)
    res = _call("fs_plan_organize", {"folder": str(work)}, ctx)
    assert res["scan"]["truncated"] is True and res["scan"]["max_files"] == 3
    assert res["total_candidates"] == 3
    monkeypatch.setattr("broccoli.tools.fs.PLAN_MAX_FILES", 5000)
    monkeypatch.setattr("broccoli.tools.fs.MAX_BATCH_MOVES", 2)
    res2 = _call("fs_plan_organize", {"folder": str(work)}, ctx)
    assert len(res2["moves"]) == 2 and res2["moves_truncated"] is True and res2["total_candidates"] == 5


# ── 정책 ────────────────────────────────────────────────────
def test_policy_move_grades_and_protected_paths(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("a", encoding="utf-8")
    move_args = {"from": str(work / "a.txt"), "to": str(work / "문서" / "a.txt")}
    batch_args = {"moves": [move_args]}
    for tool, args in (("fs_mkdir", {"path": str(work / "새폴더")}),
                       ("fs_move", move_args), ("fs_batch_move", batch_args)):
        assert policy.check(tool, args, mode="approve")[0] == policy.VERDICT_APPROVAL
        assert policy.check(tool, args, mode="autonomy")[0] == policy.VERDICT_ALLOW
        assert policy.check(tool, args, mode="readonly")[0] == policy.VERDICT_DENY
        assert tool in policy.WRITE_TOOLS and tool in policy.PATH_WRITE_TOOLS
    assert policy.check("fs_plan_organize", {"folder": str(work)}, mode="readonly")[0] == policy.VERDICT_ALLOW
    assert "fs_plan_organize" in policy.READ_TOOLS
    # 보호 파일: 출발지·도착지·배치 항목 어느 쪽이든 DENY
    spec = policy.protected_spec(s)
    soul = s.data_dir / "SOUL.md"
    soul.write_text("성격", encoding="utf-8")
    verdict, reason = policy.check("fs_move", {"from": str(soul), "to": str(work / "SOUL.md")},
                                   mode="autonomy", protected=spec)
    assert verdict == policy.VERDICT_DENY and "보호" in reason
    verdict2, _ = policy.check("fs_batch_move", {"moves": [
        {"from": str(work / "a.txt"), "to": str(work / "문서" / "a.txt")},
        {"from": str(work / "b.txt"), "to": str(s.data_dir / "SOUL.md")},
    ]}, mode="approve", protected=spec)
    assert verdict2 == policy.VERDICT_DENY
    verdict3, _ = policy.check("fs_mkdir", {"path": str(s.data_dir / "skills")}, mode="approve", protected=spec)
    assert verdict3 == policy.VERDICT_DENY
    # 이동 도구에는 세션/영구 허용 범위가 없다
    assert policy.session_scope("fs_move", move_args) is None
    assert policy.persistent_scope("fs_move", move_args) is None
    assert policy.session_scope("fs_batch_move", batch_args) is None
    # 프롬프트 불변 규칙
    assert "fs_plan_organize로 계획하고 fs_batch_move로 승인 한 번에" in prompts.HARD_RULES
    assert "정리 과정에서 파일을 삭제하지 않는다" in prompts.HARD_RULES


def test_m5_1_tool_contracts_and_arg_validation():
    names = ["fs_batch_move", "fs_mkdir", "fs_move", "fs_plan_organize"]
    for name in names:
        spec = get_tool(name)
        assert spec is not None and spec.description and spec.summary({}).strip()
        assert spec.side_effect in ("read", "write")
        assert "shell_exec" in spec.description  # 셸 대신 이 도구를 쓰라고 안내
    assert validate_args(get_tool("fs_move"), {"from": "a"})  # to 필수
    assert any("중 하나여야" in e for e in validate_args(get_tool("fs_move"),
                                                         {"from": "a", "to": "b", "on_conflict": "overwrite"}))
    assert validate_args(get_tool("fs_batch_move"), {})  # moves 필수
    assert validate_args(get_tool("fs_plan_organize"), {})  # folder 필수
    assert validate_args(get_tool("fs_plan_organize"), {"folder": "x", "group_by": "size"})


# ── 되돌리기 ────────────────────────────────────────────────
def test_undo_moves_restores_in_reverse_and_is_idempotent(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    moves = _make_20(work)
    conn = connect(s.db_path)
    try:
        run_id = _make_run(conn)
        ctx = _ctx(s, work, conn=conn, run_id=run_id)
        res = _call("fs_batch_move", {"moves": moves}, ctx)
        assert res["moved"] == 20 and repo.move_restorable_count(conn, run_id) == 20
        restored = checkpoints.undo_moves(s, conn, run_id)
        assert len(restored["restored"]) == 20 and restored["failed"] == []
        assert all(Path(m["from"]).exists() for m in moves)
        assert not (work / "문서").exists() or not list((work / "문서").iterdir())
        assert repo.move_restorable_count(conn, run_id) == 0
        batches = repo.list_move_batches_for_run(conn, run_id)
        assert batches == [] and repo.list_move_batches_for_run(conn, run_id, only_pending=False)[0]["undone_at"]
        again = checkpoints.undo_moves(s, conn, run_id)
        assert again["restored"] == [] and again["failed"] == []
    finally:
        conn.close()


def test_undo_moves_conflict_and_missing_reported_not_overwritten(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.txt").write_text("원본A", encoding="utf-8")
    (work / "b.txt").write_text("원본B", encoding="utf-8")
    (work / "c.txt").write_text("원본C", encoding="utf-8")
    conn = connect(s.db_path)
    try:
        run_id = _make_run(conn)
        ctx = _ctx(s, work, conn=conn, run_id=run_id)
        moves = [{"from": str(work / n), "to": str(work / "문서" / n)} for n in ("a.txt", "b.txt", "c.txt")]
        _call("fs_batch_move", {"moves": moves}, ctx)
        # a: 원래 자리에 같은 이름이 새로 생김 → 덮어쓰지 않고 실패
        (work / "a.txt").write_text("새 파일", encoding="utf-8")
        # c: 옮긴 파일이 사라짐 → 실패
        (work / "문서" / "c.txt").unlink()
        out = checkpoints.undo_moves(s, conn, run_id)
        assert [Path(r["to"]).name for r in out["restored"]] == ["b.txt"]
        assert (work / "b.txt").read_text(encoding="utf-8") == "원본B"
        errs = {Path(f["path"]).name: f["error"] for f in out["failed"]}
        assert "덮어쓰지 않았어요" in errs["a.txt"] and "찾을 수 없어요" in errs["c.txt"]
        assert (work / "a.txt").read_text(encoding="utf-8") == "새 파일"     # 새 파일 보존
        assert (work / "문서" / "a.txt").read_text(encoding="utf-8") == "원본A"  # 옮긴 파일도 그대로
        assert repo.move_restorable_count(conn, run_id) == 2  # 성공한 b만 복원됨
    finally:
        conn.close()


def test_undo_moves_pending_recovery(tmp_path):
    s = _settings(tmp_path)
    work = tmp_path / "work"
    (work / "dest").mkdir(parents=True)
    conn = connect(s.db_path)
    try:
        run_id = _make_run(conn)
        batch = repo.create_move_batch(conn, run_id, None)
        # 1) pending 인데 dst 만 존재(src 없음) → 이동한 것으로 보고 되돌린다
        repo.add_move_op(conn, batch["id"], 0, str(work / "moved.txt"), str(work / "dest" / "moved.txt"), state="pending")
        (work / "dest" / "moved.txt").write_text("m", encoding="utf-8")
        # 2) pending 인데 src 만 존재(dst 없음) → 이동 전 중단, 건너뜀
        repo.add_move_op(conn, batch["id"], 1, str(work / "never.txt"), str(work / "dest" / "never.txt"), state="pending")
        (work / "never.txt").write_text("n", encoding="utf-8")
        # 3) skipped 는 무시
        repo.add_move_op(conn, batch["id"], 2, str(work / "skip.txt"), str(work / "dest" / "skip.txt"), state="skipped")
        (work / "skip.txt").write_text("s", encoding="utf-8")
        out = checkpoints.undo_moves(s, conn, run_id)
        assert [Path(r["to"]).name for r in out["restored"]] == ["moved.txt"]
        assert (work / "moved.txt").read_text(encoding="utf-8") == "m"
        assert out["failed"] == []
        assert (work / "never.txt").exists() and (work / "skip.txt").exists()
        ops = repo.list_move_ops(conn, batch["id"])
        assert ops[1]["state"] == "skipped" and ops[0]["restored_at"]
    finally:
        conn.close()


# ── 실행기 통합: 승인 카드 1장 + 되돌리기 API ────────────────
def test_runner_batch_move_single_approval_card(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "Downloads"
    work.mkdir()
    moves = _make_20(work)
    _setup(client, auth, fake_llm, work)
    fake_llm.script = [
        _plan("tool", tool="fs_plan_organize", args={"folder": str(work)}, thought="계획"),
        _plan("tool", tool="fs_batch_move", args={"moves": moves}, thought="한 번에 옮기기"),
        _plan("respond", text="파일 20개를 정리했어요."),
    ]
    run_id = _start(client, auth)
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval"
    approvals = _wait_approval(settings, run_id)
    assert len(approvals) == 1
    payload = json.loads(approvals[0]["payload_json"])
    assert payload["tool"] == "fs_batch_move"
    assert "파일 20개 정리(이동) — 3개 폴더로" in payload["preview"]
    assert "삭제하는 파일은 없어요" in payload["preview"] and "문서/" in payload["preview"]
    assert payload["allow_for_session"] is True and payload["allow_for_always"] is False  # D3: 허용 폴더 파일 수정 전체
    assert not (work / "문서").exists()  # 승인 전에는 아무것도 옮기지 않는다

    r = client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                    json={"approval_id": payload["approval_id"], "decision": "approved"})
    assert r.status_code == 200, r.text
    done = _wait(client, auth, run_id)
    assert done["status"] == "completed" and done["move_restorable"] == 20
    assert len(list((work / "문서").glob("*.pdf"))) == 8
    assert len(list((work / "이미지").glob("*.jpg"))) == 9
    assert len(list((work / "영상").glob("*.mp4"))) == 3
    # 승인 카드는 정확히 1장
    assert len(_db_query(settings, "SELECT id FROM run_events WHERE run_id = ? AND type = 'approval'", (run_id,))) == 1
    assert len(_db_query(settings, "SELECT id FROM approvals")) == 1


def test_undo_moves_api_flow_and_guards(client, auth, fake_llm, settings, tmp_path):
    work = tmp_path / "Downloads"
    work.mkdir()
    moves = _make_20(work)
    _setup(client, auth, fake_llm, work)
    fake_llm.script = [
        _plan("tool", tool="fs_batch_move", args={"moves": moves}, thought="정리"),
        _plan("respond", text="정리했어요."),
    ]
    run_id = _start(client, auth)
    status = _wait(client, auth, run_id, ("waiting_approval",) + TERMINAL)
    assert status["status"] == "waiting_approval"
    payload = json.loads(_wait_approval(settings, run_id)[0]["payload_json"])
    client.post(f"/api/runs/{run_id}/approvals", headers=auth,
                json={"approval_id": payload["approval_id"], "decision": "approved"})
    done = _wait(client, auth, run_id)
    assert done["status"] == "completed" and done["move_restorable"] == 20

    r = client.post(f"/api/runs/{run_id}/undo-moves", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and len(body["restored"]) == 20 and body["failed"] == []
    assert all(Path(m["from"]).exists() for m in moves)
    st = client.get(f"/api/runs/{run_id}", headers=auth).json()
    assert st["move_restorable"] == 0
    notices = [json.loads(e["payload_json"])["text"] for e in
               _db_query(settings, "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'notice'", (run_id,))]
    assert any("정리한 파일을 되돌렸어요: 원위치 20개" in t for t in notices)
    # 다시 호출해도 안전(멱등)
    r2 = client.post(f"/api/runs/{run_id}/undo-moves", headers=auth)
    assert r2.status_code == 200 and r2.json()["restored"] == []
    # 없는 실행 404
    assert client.post("/api/runs/r_missing/undo-moves", headers=auth).status_code == 404
    # 진행 중인 실행은 409
    conn = connect(settings.db_path)
    try:
        sess = repo.create_session(conn, "진행 중")
        running = repo.create_run(conn, sess["id"], "정리", status="running")
    finally:
        conn.close()
    assert client.post(f"/api/runs/{running['id']}/undo-moves", headers=auth).status_code == 409
    # 인증 없으면 401
    assert client.post(f"/api/runs/{run_id}/undo-moves").status_code == 401


# ── 기본 스킬 folder-organizer · 번들 v7 · 정적 UI 가드 ─────────
def test_folder_organizer_bundled_skill_v5():
    from broccoli.core import skills
    manifest = skills.bundled_manifest()
    assert manifest["bundle_version"] == 8 and manifest["count"] == 43
    entries = {e["slug"]: e for e in manifest["skills"]}
    assert "folder-organizer" in entries
    entry = entries["folder-organizer"]
    assert entry["files"] == [] and entry["name"] == "folder-organizer"
    path = skills.bundled_dir() / "folder-organizer.md"
    text = path.read_text(encoding="utf-8")
    meta, body = skills.parse_skill_text(text)
    assert meta["source"] == "builtin" and meta["name"] == "folder-organizer"
    assert "정리" in meta["description"] and any("폴더 정리" in tr for tr in meta["triggers"])
    assert len(body) <= skills.BODY_MAX and len(path.read_bytes()) <= skills.SKILL_MAX_BYTES
    for needle in ("fs_plan_organize", "fs_batch_move", "다운로드", "바탕화면", "문서", "shell_exec", "삭제",
                   "되돌리기", "덮어쓰기", "계획", "## 준비물", "## 브로콜리 도구 이름", "승인 카드"):
        assert needle in body, needle
    assert "hermes-agent" not in text and ".hermes" not in text and "HERMES_" not in text


def test_folder_organizer_passes_bundle_checker():
    import importlib.util
    root = Path(__file__).resolve().parents[1]
    path = root / "scripts" / "check_skills_bundle.py"
    spec = importlib.util.spec_from_file_location("check_skills_bundle_m51", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.EXPECTED_COUNT == 43
    errors, stats = mod.check_main(root / "src" / "broccoli" / "skills_bundled" / "folder-organizer.md",
                                   "folder-organizer")
    assert errors == [], errors
    assert stats["hangul_ratio"] >= 0.45 and stats["chars"] <= 7000 and stats["bytes"] <= 24576


def test_folder_organizer_seeded_into_existing_data(tmp_path):
    from broccoli.core import skills
    s = _settings(tmp_path)
    conn = connect(s.db_path)
    try:
        res = skills.seed_bundled(s, conn)
        assert res.get("copied", 0) >= 1 or (skills.skills_dir(s) / "folder-organizer.md").exists()
        target = skills.skills_dir(s) / "folder-organizer.md"
        assert target.exists()
        state = json.loads((skills.skills_dir(s) / skills.BUNDLED_STATE_FILE).read_text(encoding="utf-8"))
        assert "folder-organizer" in state["installed"]
        rows = [r for r in skills.list_skills(s, conn) if r["slug"] == "folder-organizer"]
        assert len(rows) == 1 and rows[0]["source"] == "builtin"
        # 사용자가 고친 기본 스킬은 다음 시드에서도 보존된다
        extra = chr(10) + "## 내 추가 절" + chr(10) + "- 메모" + chr(10)
        target.write_text(target.read_text(encoding="utf-8") + extra, encoding="utf-8")
        again = skills.seed_bundled(s, conn)
        assert again.get("kept_edited", 0) >= 1 or "내 추가 절" in target.read_text(encoding="utf-8")
        assert "내 추가 절" in target.read_text(encoding="utf-8")
        # 되돌리기(reset)하면 번들 원본으로 복원
        skills.reset_builtin(s, conn, "folder-organizer")
        assert "내 추가 절" not in target.read_text(encoding="utf-8")
    finally:
        conn.close()


def test_m5_1_static_ui_guards():
    root = Path(__file__).resolve().parents[1]
    chat = (root / "src" / "broccoli" / "web" / "chat.js").read_text(encoding="utf-8")
    for needle in ("fs_mkdir: \"폴더 만들기\"", "fs_move: \"파일 옮기기\"", "fs_batch_move: \"파일 정리(이동)\"",
                   "fs_plan_organize: \"정리 계획\"", "showUndoMovesNote", "/undo-moves", "정리 되돌리기",
                   "move_restorable", "undoShown"):
        assert needle in chat, needle
    settings = (root / "src" / "broccoli" / "web" / "settings.js").read_text(encoding="utf-8")
    assert "스키마 v13" in settings and "스키마 v11" not in settings
    # 뷰 JS 가드(기존 규칙) 유지
    assert "viewBox=" not in chat
