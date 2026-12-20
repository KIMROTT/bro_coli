"""M3-7 첨부(이미지·파일) — 업로드 검증·텍스트 추출·메시지 바인딩·모델 전달·내보내기·정리."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from datetime import datetime, timedelta

from broccoli.core import attachments
from broccoli.db import repo
from broccoli.db.connection import connect
from broccoli.db.migrate import init_db, current_version
from broccoli.llm.anthropic import AnthropicProvider
from broccoli.llm.openai_compat import OpenAICompatProvider
from m37_helpers import (db_rows, docx_bytes, empty_pdf_bytes, image_bytes, new_session, pdf_bytes, plan, png_bytes,
                         post_message, pptx_bytes, setup_provider, upload, wait_run, xlsx_bytes)


def _att_dir(settings):
    return attachments.attachments_dir(settings)


def _db_text(settings, att_id):
    rows = db_rows(settings, "SELECT text_content, chars, truncated, kind FROM attachments WHERE id = ?", (att_id,))
    return rows[0] if rows else None


# ── 업로드 · 조회 ────────────────────────────────────────────
def test_upload_png_and_get_roundtrip(client, auth, settings):
    raw = png_bytes(64, 32)
    r = upload(client, auth, raw, "그림.png", "image/png")
    assert r.status_code == 201, r.text
    meta = r.json()
    assert meta["kind"] == "image" and meta["mime"] == "image/png"
    assert (meta["width"], meta["height"]) == (64, 32) and meta["bytes"] == len(raw)
    stored = list(_att_dir(settings).glob(meta["id"] + ".*"))
    assert len(stored) == 1 and stored[0].read_bytes() == raw
    got = client.get(f"/api/attachments/{meta['id']}", headers=auth)
    assert got.status_code == 200 and got.content == raw
    assert got.headers["content-type"].startswith("image/png")
    assert got.headers["x-content-type-options"] == "nosniff"
    assert "inline" in got.headers.get("content-disposition", "")
    # 인증 없으면 401
    assert client.get(f"/api/attachments/{meta['id']}").status_code == 401
    assert client.get("/api/attachments/att_nope", headers=auth).status_code == 404


def test_upload_accepts_jpeg_webp_gif(client, auth):
    for fmt, mime in (("JPEG", "image/jpeg"), ("WEBP", "image/webp"), ("GIF", "image/gif")):
        raw = image_bytes(fmt)
        r = upload(client, auth, raw, "img.bin", "application/octet-stream")
        assert r.status_code == 201, (fmt, r.text)
        meta = r.json()
        assert meta["kind"] == "image" and meta["mime"] == mime
        assert meta["width"] == 48 and meta["height"] == 24


def test_upload_rejects_bad_formats(client, auth):
    cases = [
        (b"this is not a png", "fake.png"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "x.svg"),
        (b"MZ\x90\x00" + b"\x00" * 100, "tool.exe"),
        (b"PK\x03\x04" + b"\x00" * 40, "archive.zip"),
        (b"%PDF-", "bad.pdf") if False else (b"not a pdf", "doc.pdf"),
        (b"", "empty.txt"),
    ]
    for raw, name in cases:
        r = upload(client, auth, raw, name)
        assert r.status_code == 422, (name, r.status_code, r.text)
        assert r.json()["error"]["message"]


def test_upload_image_size_limit(client, auth, monkeypatch):
    monkeypatch.setattr(attachments, "IMAGE_MAX_BYTES", 100)
    r = upload(client, auth, png_bytes(64, 32), "big.png", "image/png")
    assert r.status_code == 422
    assert "최대 10MB" in r.json()["error"]["message"]


def test_upload_file_size_limit(client, auth):
    client.put("/api/settings", headers=auth, json={"attachments.max_file_mb": 1})
    raw = ("가" * 700_000).encode("utf-8")  # > 1MB
    r = upload(client, auth, raw, "big.txt", "text/plain")
    assert r.status_code == 422
    assert "파일이 너무 커요" in r.json()["error"]["message"]


# ── 파일 텍스트 추출 ─────────────────────────────────────────
def test_text_file_utf8_and_cp949(client, auth, settings):
    r1 = upload(client, auth, "안녕 메모 123".encode("utf-8"), "메모.txt")
    assert r1.status_code == 201, r1.text
    m1 = r1.json()
    assert m1["kind"] == "file" and m1["chars"] > 0
    assert "안녕 메모 123" in _db_text(settings, m1["id"])["text_content"]
    r2 = upload(client, auth, "한글 CP949 테스트".encode("cp949"), "old.log")
    assert r2.status_code == 201, r2.text
    assert "한글 CP949 테스트" in _db_text(settings, r2.json()["id"])["text_content"]
    r3 = upload(client, auth, b"def hello():\n    return 1\n", "code.py")
    assert r3.status_code == 201 and "def hello" in _db_text(settings, r3.json()["id"])["text_content"]


def test_pdf_text_extraction_and_scan_pdf_notice(client, auth, settings):
    r = upload(client, auth, pdf_bytes("Hello PDF 4821 Secret"), "doc.pdf", "application/pdf")
    assert r.status_code == 201, r.text
    meta = r.json()
    assert meta["kind"] == "file" and meta["chars"] > 0 and "notice" not in meta
    assert "4821" in _db_text(settings, meta["id"])["text_content"]
    scanned = upload(client, auth, empty_pdf_bytes(), "scan.pdf", "application/pdf")
    assert scanned.status_code == 201, scanned.text
    sm = scanned.json()
    assert sm["chars"] == 0 and "스캔 PDF" in sm.get("notice", "")


def test_office_documents_extraction(client, auth, settings):
    docx = docx_bytes(["보고서 제목", "매출 4,821원"])
    r = upload(client, auth, docx, "report.docx")
    assert r.status_code == 201, r.text
    text = _db_text(settings, r.json()["id"])["text_content"]
    assert "보고서 제목" in text and "4,821" in text
    r = upload(client, auth, xlsx_bytes([["이름", "점수"], ["콜리", "99"]]), "sheet.xlsx")
    assert r.status_code == 201, r.text
    text = _db_text(settings, r.json()["id"])["text_content"]
    assert "[시트 1]" in text and "콜리" in text and "99" in text
    r = upload(client, auth, pptx_bytes(["첫 장 발표", "둘째 장 요약"]), "deck.pptx")
    assert r.status_code == 201, r.text
    text = _db_text(settings, r.json()["id"])["text_content"]
    assert "[슬라이드 1]" in text and "첫 장 발표" in text and "[슬라이드 2]" in text


def test_file_text_truncation(client, auth, settings):
    client.put("/api/settings", headers=auth, json={"attachments.max_file_chars": 2000})
    raw = ("가나다라마" * 2000).encode("utf-8")  # 10,000자
    r = upload(client, auth, raw, "long.txt")
    assert r.status_code == 201, r.text
    meta = r.json()
    assert meta["truncated"] is True and meta["chars"] == 2000
    assert len(_db_text(settings, meta["id"])["text_content"]) == 2000


# ── 메시지 바인딩 · 제한 ─────────────────────────────────────
def test_message_binding_and_listing(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("respond", text="확인했어요")]
    img = upload(client, auth, png_bytes(), "shot.png", "image/png").json()
    doc = upload(client, auth, "계약서 내용 ABC".encode("utf-8"), "contract.txt").json()
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="첨부 확인", attachment_ids=[img["id"], doc["id"]])
    assert r.status_code == 200, r.text
    res = r.json()
    assert len(res["attachments"]) == 2
    status = wait_run(client, auth, res["run_id"])
    assert status["status"] == "completed", status
    msgs = client.get(f"/api/sessions/{sid}/messages", headers=auth).json()
    user = [m for m in msgs if m["role"] == "user"][-1]
    assert [a["kind"] for a in user["attachments"]] == ["image", "file"]
    assert all(a["url"].startswith("/api/attachments/att_") for a in user["attachments"])
    # 같은 첨부를 다시 쓰면 422
    sid2 = new_session(client, auth)
    again = post_message(client, auth, sid2, content="또", attachment_ids=[img["id"]])
    assert again.status_code == 422 and "이미 다른 메시지" in again.json()["error"]["message"]
    # 없는 id 422
    nope = post_message(client, auth, sid2, content="x", attachment_ids=["att_missing"])
    assert nope.status_code == 422
    # 텍스트·첨부 모두 없으면 422
    empty = post_message(client, auth, sid2, content="  ")
    assert empty.status_code == 422 and "비어 있습니다" in empty.json()["error"]["message"]


def test_image_and_file_count_limits(client, auth, fake_llm):
    setup_provider(client, auth, fake_llm)
    client.put("/api/settings", headers=auth, json={"attachments.max_images": 2, "attachments.max_files": 1})
    ids = [upload(client, auth, png_bytes(), f"{i}.png", "image/png").json()["id"] for i in range(3)]
    sid = new_session(client, auth)
    too_many = post_message(client, auth, sid, content="세 장", attachment_ids=ids)
    assert too_many.status_code == 422 and "최대 2장" in too_many.json()["error"]["message"]
    files = [upload(client, auth, b"hello", "a.txt").json()["id"], upload(client, auth, b"world", "b.txt").json()["id"]]
    too_many_files = post_message(client, auth, sid, content="두 파일", attachment_ids=files)
    assert too_many_files.status_code == 422 and "최대 1개" in too_many_files.json()["error"]["message"]


def test_image_only_message_title_and_goal(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("respond", text="비밀 코드는 4821 이에요.")]
    img = upload(client, auth, png_bytes(), "shot.png", "image/png").json()
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="", attachment_ids=[img["id"]])
    assert r.status_code == 200, r.text
    res = r.json()
    status = wait_run(client, auth, res["run_id"])
    assert status["status"] == "completed", status
    session = [s for s in client.get("/api/sessions", headers=auth).json() if s["id"] == sid][0]
    assert session["title"] == "이미지 1장"
    run = db_rows(settings, "SELECT goal, reasoning_level, max_steps FROM runs WHERE id = ?", (res["run_id"],))[0]
    assert run["goal"] == "이미지 1장"
    msgs = db_rows(settings, "SELECT content FROM messages WHERE session_id = ? AND role = 'user'", (sid,))
    assert msgs[-1]["content"] == ""
    # 모델 요청에 실제 이미지 파트가 들어간다
    posts = [req[2] for req in fake_llm.requests if req[0] == "POST"]
    user_parts = [m["content"] for m in posts[-1]["messages"] if m["role"] == "user" and isinstance(m["content"], list)]
    assert user_parts, "이미지 parts 가 모델 요청에 없다"
    image_parts = [p for p in user_parts[-1] if p.get("type") == "image_url"]
    assert image_parts and image_parts[0]["image_url"]["url"].startswith("data:image/png;base64,")
    system = [m["content"] for m in posts[-1]["messages"] if m["role"] == "system"][0]
    assert "## 첨부 이미지·파일" in system and "fs_read 같은 도구를 부르지 않는다" in system


def test_filename_is_not_used_for_storage_path(client, auth, settings):
    r = upload(client, auth, b"hello", "../../evil/../secret name.txt")
    assert r.status_code == 201, r.text
    meta = r.json()
    assert meta["filename"] == "secret name.txt"
    files = list(_att_dir(settings).glob(meta["id"] + ".*"))
    assert len(files) == 1 and files[0].parent == _att_dir(settings)
    assert ".." not in files[0].name and "secret" not in files[0].name


def test_expired_pending_upload_is_rejected(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    img = upload(client, auth, png_bytes(), "old.png", "image/png").json()
    old = (datetime.now(repo.KST) - timedelta(hours=attachments.PENDING_TTL_HOURS + 1)).isoformat(timespec="seconds")
    conn = connect(settings.db_path)
    try:
        conn.execute("UPDATE attachments SET created_at = ? WHERE id = ?", (old, img["id"]))
        conn.commit()
    finally:
        conn.close()
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="늦게", attachment_ids=[img["id"]])
    assert r.status_code == 422 and "만료" in r.json()["error"]["message"]


def test_session_delete_removes_attachment_files_and_rows(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("respond", text="끝")]
    img = upload(client, auth, png_bytes(), "del.png", "image/png").json()
    sid = new_session(client, auth)
    res = post_message(client, auth, sid, content="지울 대화", attachment_ids=[img["id"]]).json()
    wait_run(client, auth, res["run_id"])
    files = list(_att_dir(settings).glob(img["id"] + ".*"))
    assert files
    assert client.delete(f"/api/sessions/{sid}", headers=auth).status_code == 200
    assert not list(_att_dir(settings).glob(img["id"] + ".*"))
    assert db_rows(settings, "SELECT id FROM attachments WHERE id = ?", (img["id"],)) == []


def test_cleanup_expired_orphan_files_and_broken_rows(client, auth, settings):
    # 1) 오래된 미전송 업로드
    old_att = upload(client, auth, png_bytes(), "old.png", "image/png").json()
    old_ts = (datetime.now(repo.KST) - timedelta(hours=attachments.PENDING_TTL_HOURS + 2)).isoformat(timespec="seconds")
    conn = connect(settings.db_path)
    try:
        conn.execute("UPDATE attachments SET created_at = ? WHERE id = ?", (old_ts, old_att["id"]))
        conn.commit()
        # 2) DB 없는 고아 파일
        orphan = _att_dir(settings) / "att_orphanfile.txt"
        orphan.write_text("orphan", encoding="utf-8")
        # 3) 파일 없는 깨진 행
        repo.add_attachment(conn, att_id="att_brokenfile", kind="file", filename="ghost.txt", mime="text/plain",
                            nbytes=5, text_content="ghost", chars=5)
        result = attachments.cleanup(settings, conn)
    finally:
        conn.close()
    assert result["expired"] == 1
    assert not list(_att_dir(settings).glob(old_att["id"] + ".*")) and not orphan.exists()
    assert db_rows(settings, "SELECT id FROM attachments WHERE id IN ('att_brokenfile', ?)", (old_att["id"],)) == []
    assert result["removed_rows"] >= 2


# ── 모델 전달 형식 ───────────────────────────────────────────
def test_openai_wire_messages_and_anthropic_blocks():
    parts = [{"type": "text", "text": "이 사진 설명해줘"},
             {"type": "image", "mime": "image/png", "data": "QUJD"}]
    wire = OpenAICompatProvider.wire_messages([{"role": "user", "content": parts}, {"role": "user", "content": "텍스트"}])
    assert wire[0]["content"][0] == {"type": "text", "text": "이 사진 설명해줘"}
    assert wire[0]["content"][1] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}
    assert wire[1]["content"] == "텍스트"
    system, conv = AnthropicProvider._split_system([
        {"role": "system", "content": "시스템"},
        {"role": "user", "content": parts},
        {"role": "assistant", "content": "좋아요"},
    ])
    assert system == "시스템"
    assert conv[0]["content"][0] == {"type": "text", "text": "이 사진 설명해줘"}
    assert conv[0]["content"][1] == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}
    assert conv[1]["content"] == "좋아요"


def test_history_messages_replay_window(settings):
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "vision.replay_recent_images", 2)
        sid = repo.create_session(conn, "재생 한도")["id"]
        history = []
        att_ids = []
        for i in range(4):
            saved_att = attachments.save_upload(settings, conn, png_bytes(8 + i, 8), f"i{i}.png")
            msg = repo.add_message(conn, sid, "user", f"질문 {i}", run_id=None)
            repo.bind_attachments(conn, [saved_att["id"]], sid, msg["id"])
            history.append(msg)
            att_ids.append(saved_att["id"])
        msgs = attachments.history_messages(conn, settings, history)
        # v0.6.2 T3: 오래된 턴의 첨부는 원문 대신 짧은 참조만 남는다
        assert isinstance(msgs[0]["content"], str) and "앞서 제공된 내용 참조" in msgs[0]["content"]
        assert isinstance(msgs[1]["content"], str) and "앞서 제공된 내용 참조" in msgs[1]["content"]
        for m in msgs[2:]:
            assert isinstance(m["content"], list)
            assert any(p["type"] == "image" for p in m["content"])
            assert any(p["type"] == "text" and p["text"].startswith("질문") for p in m["content"])
        # 텍스트 메시지는 str 그대로
        plain = [{"id": "m_x", "role": "user", "content": "평문"}]
        out = attachments.history_messages(conn, settings, plain)
        assert out == [{"role": "user", "content": "평문"}]
    finally:
        conn.close()


def test_runner_injects_file_text_block(client, auth, fake_llm, settings):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("respond", text="요약했어요")]
    doc = upload(client, auth, "프로젝트 코드명은 ABC-777 이다.".encode("utf-8"), "memo.md").json()
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="이 파일 요약해줘", attachment_ids=[doc["id"]])
    status = wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "completed", status
    posts = [req[2] for req in fake_llm.requests if req[0] == "POST"]
    user_msgs = [m["content"] for m in posts[-1]["messages"] if m["role"] == "user"]
    joined = "\n".join(c if isinstance(c, str) else json.dumps(c, ensure_ascii=False) for c in user_msgs)
    assert "[첨부 파일 1: memo.md" in joined and "ABC-777" in joined and "이 파일 요약해줘" in joined


def test_runner_translates_image_unsupported_error(client, auth, fake_llm):
    setup_provider(client, auth, fake_llm)
    fake_llm.fail_next = [(400, json.dumps({"error": {"message": "image input not supported for this model"}}))]
    img = upload(client, auth, png_bytes(), "a.png", "image/png").json()
    sid = new_session(client, auth)
    r = post_message(client, auth, sid, content="이미지 봐줘", attachment_ids=[img["id"]])
    status = wait_run(client, auth, r.json()["run_id"])
    assert status["status"] == "failed", status
    assert "이미지 입력을 지원하지 않아요" in (status.get("error") or "")


def test_vision_support_from_cache_and_image_mode_validation(client, auth, settings):
    setup_provider(client, auth, None) if False else None
    r = client.put("/api/settings", headers=auth, json={
        "llm.provider": "custom", "llm.primary_model": {"provider": "custom", "model": "fake/model-a"}})
    assert r.status_code == 200
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "providers.custom.models_cache", {"at": "now", "models": [
            {"id": "fake/model-a", "extra": {"modalities": {"input": ["text", "image"], "output": ["text"]}}}]})
    finally:
        conn.close()
    assert client.get("/api/settings", headers=auth).json()["composer"]["image"]["model_vision"] is True
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "providers.custom.models_cache", {"at": "now", "models": [
            {"id": "fake/model-a", "extra": {"modalities": {"input": ["text"], "output": ["text"]}}}]})
    finally:
        conn.close()
    assert client.get("/api/settings", headers=auth).json()["composer"]["image"]["model_vision"] is False
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "providers.custom.models_cache", {"at": "now", "models": [{"id": "fake/model-a", "extra": {}}]})
    finally:
        conn.close()
    assert client.get("/api/settings", headers=auth).json()["composer"]["image"]["model_vision"] is None
    assert client.put("/api/settings", headers=auth, json={"agent.image_input_mode": "maybe"}).status_code == 422
    ok = client.put("/api/settings", headers=auth, json={"agent.image_input_mode": "off"})
    assert ok.status_code == 200 and ok.json()["composer"]["image"]["mode"] == "off"


def test_attachment_settings_validation(client, auth):
    bad_values = [
        {"vision.embed_target_bytes": 1000}, {"vision.embed_target_bytes": 2_000_000},
        {"vision.replay_recent_images": 0}, {"vision.replay_recent_images": 11},
        {"attachments.max_images": 9}, {"attachments.max_files": 11}, {"attachments.max_file_mb": 0},
        {"attachments.max_file_chars": 100}, {"attachments.max_images": "four"},
    ]
    for body in bad_values:
        assert client.put("/api/settings", headers=auth, json=body).status_code == 422, body
    ok = client.put("/api/settings", headers=auth, json={
        "vision.embed_target_bytes": 131072, "vision.replay_recent_images": 5, "attachments.max_images": 2,
        "attachments.max_files": 2, "attachments.max_file_mb": 5, "attachments.max_file_chars": 5000})
    assert ok.status_code == 200, ok.text
    assert ok.json()["composer"]["attach"]["max_images"] == 2


def test_export_zip_includes_attachments(client, auth, fake_llm):
    setup_provider(client, auth, fake_llm)
    fake_llm.script = [plan("respond", text="좋아요")]
    img = upload(client, auth, png_bytes(), "사진.png", "image/png").json()
    doc = upload(client, auth, "문서 본문".encode("utf-8"), "note.txt").json()
    sid = new_session(client, auth)
    res = post_message(client, auth, sid, content="내보내기 확인", attachment_ids=[img["id"], doc["id"]]).json()
    wait_run(client, auth, res["run_id"])
    r = client.get(f"/api/sessions/{sid}/export", headers=auth)
    assert r.status_code == 200, r.text
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        names = zf.namelist()
        manifest_name = [n for n in names if n.endswith("manifest.json")][0]
        manifest = json.loads(zf.read(manifest_name).decode("utf-8"))
        assert manifest["attachment_count"] == 2
        att_entries = [n for n in names if n.startswith("attachments/")]
        assert len(att_entries) == 2 and all(n.startswith("attachments/att_") for n in att_entries)
        md = zf.read([n for n in names if n.endswith(".md")][0]).decode("utf-8")
        assert "![사진.png](attachments/" in md and "[첨부: note.txt](attachments/" in md


# ── DB v8 → v9 마이그레이션 ──────────────────────────────────
def test_v8_to_v9_adds_attachments_and_runs_columns_with_backup(tmp_path):
    db = tmp_path / "data" / "broccoli.db"
    assert init_db(db) == 13
    conn = connect(db)
    try:
        conn.execute("DROP TABLE attachments")
        conn.execute("ALTER TABLE runs DROP COLUMN reasoning_level")
        conn.execute("ALTER TABLE runs DROP COLUMN goal_mode")
        conn.execute("UPDATE schema_version SET version = 8")
        conn.execute("INSERT INTO sessions(id,title,created_at,updated_at) VALUES('s_keep','기존 대화','2026-12-16T00:00:00+09:00','2026-12-16T00:00:00+09:00')")
    finally:
        conn.close()
    assert init_db(db) == 13
    assert list(db.parent.glob("broccoli.db.bak-*")), "v8→v9 업그레이드 전 백업이 있어야 한다"
    conn = connect(db)
    try:
        assert current_version(conn) == 13
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "attachments" in tables
        run_cols = {r[1] for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
        assert {"reasoning_level", "goal_mode"} <= run_cols
        assert conn.execute("SELECT COUNT(*) FROM sessions WHERE id='s_keep'").fetchone()[0] == 1
        idx = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert {"idx_attachments_session", "idx_attachments_message"} <= idx
    finally:
        conn.close()
    assert init_db(db) == 13  # 멱등
