"""성격(SOUL.md) — 프리셋 6종(개편 4종 + 친근한 비서형 + 직접 입력) 원문·편집·덮어쓰기 확인·[기본값으로] (§4.5).

v0.5.3: 기존 3종을 전면 개편하고 초보자용 '친절한 쉬운 설명'을 추가했다. 본문은 지시서 원문 그대로이며
아래 SHA-256(앞 16자리)으로 원문이 바뀌지 않았는지 고정한다.
v0.7.0 C4: '친근한 비서형'(friendly)을 새 기본 프리셋으로 추가했다. 기존 4종 원문은 그대로다.
"""

from __future__ import annotations

import hashlib

from broccoli.core import prompts, soul
from broccoli.db.connection import connect

# 지시서 원문 그대로의 본문 해시(sha256 앞 16자리) — 문구를 임의로 다듬지 않는다.
EXPECTED_HASHES = {
    "secretary": "b82397874718c306",
    "friend": "23e819e9fe7c83c2",
    "concise": "48b0d61e95d479e5",
    "easy": "b8f44f907266646c",
}


def test_presets_have_spec_labels_descriptions_and_exact_bodies():
    labels = [p["label"] for p in prompts.preset_list()]
    assert labels == ["친근한 비서형", "정중한 비서체", "친근한 친구 반말", "간결한 실무형", "친절한 쉬운 설명", "직접 입력"]
    assert prompts.DEFAULT_PRESET == "friendly"                       # v0.7.0 C4: 기본값은 친근한 비서형
    assert list(prompts.PRESET_ORDER) == ["friendly", "secretary", "friend", "concise", "easy", "custom"]
    descs = {p["id"]: p["description"] for p in prompts.preset_list()}
    assert descs["friendly"] == "해요체로 짧고 다정하게, 확인·정리·다음 행동 순서로 답하기"
    assert descs["secretary"] == "존댓말, 결론 먼저, 유능하고 자연스러운 비서 말투"
    assert descs["friend"] == "편한 반말, 담백하고 센스 있는 동료 느낌"
    assert descs["concise"] == "군더더기 없이 핵심 수치·결과·다음 할 일만 딱 정리"
    assert descs["easy"] == "IT·전문 용어를 풀어서 설명, 초보자 눈높이 안내"
    assert descs["custom"] == "빈 템플릿에서 시작해 직접 씁니다"
    # 원문 4종은 지시서 본문 그대로(해시 고정) · 새 프리셋 easy 포함
    for key, digest in EXPECTED_HASHES.items():
        content = prompts.SOUL_PRESETS[key]["content"]
        assert hashlib.sha256(content.encode("utf-8")).hexdigest()[:16] == digest, key
        assert content.startswith("# 정체성과 태도\n") and "# 말투\n" in content and "# 일하는 방식\n" in content
        assert "# 말투 예시\n" in content and len(content) < 2000, key
    assert "브로콜리다" in prompts.SOUL_PRESETS["secretary"]["content"] and "해요체와 합니다체" in prompts.SOUL_PRESETS["secretary"]["content"]
    assert "반말" in prompts.SOUL_PRESETS["friend"]["content"] and "든든한 친구 브로콜리" in prompts.SOUL_PRESETS["friend"]["content"]
    assert "실무 파트너 브로콜리" in prompts.SOUL_PRESETS["concise"]["content"]
    easy = prompts.SOUL_PRESETS["easy"]["content"]
    assert "친절한 안내자 브로콜리" in easy and "쿠키" in easy and "`1, 2, 3`" in easy
    assert "어떤 비서인지" in prompts.SOUL_PRESETS["custom"]["content"]
    assert "콜리" in prompts.SOUL_PRESETS["custom"]["content"] and "브로콜리" in prompts.SOUL_PRESETS["custom"]["content"]
    friendly = prompts.SOUL_PRESETS["friendly"]["content"]
    assert friendly.startswith("# 정체성과 태도\n") and "# 말투\n" in friendly and "# 말투 예시\n" in friendly
    assert "브로콜리" in friendly and "콜리" in friendly and "해요체" in friendly
    assert len(friendly) < prompts.SOUL_WARN_CHARS


def test_ensure_and_write_soul(settings):
    text = soul.read_soul(settings)
    assert text == prompts.SOUL_PRESETS["friendly"]["content"]      # 첫 실행 기본값 = 친근한 비서형
    assert (settings.data_dir / "SOUL.md").exists()

    res = soul.write_soul(settings, "# 성격\n나만의 성격 " + ("가" * 2100))
    assert res["ok"] is True and res["warn"] is True and res["chars"] > 2000
    assert soul.read_soul(settings).startswith("# 성격\n나만의 성격")

    res2 = soul.write_soul(settings, "# 성격\n짧게")
    assert res2["warn"] is False


def test_preset_overwrite_needs_confirm_when_modified(settings):
    conn = connect(settings.db_path)
    try:
        first = soul.apply_preset(settings, conn, "concise")
        assert first["ok"] is True and "실무 파트너 브로콜리" in first["content"]
        assert (settings.data_dir / "SOUL.md").read_text(encoding="utf-8") == prompts.SOUL_PRESETS["concise"]["content"]

        soul.write_soul(settings, "# 내가 고친 성격\n반말로")
        blocked = soul.apply_preset(settings, conn, "secretary")
        assert blocked == {"ok": False, "needs_confirm": True, "preset": "secretary", "current_preset": "concise"}
        assert soul.read_soul(settings).startswith("# 내가 고친 성격")  # 덮어쓰지 않았다

        forced = soul.apply_preset(settings, conn, "secretary", overwrite=True)
        assert forced["ok"] is True and "개인 비서 브로콜리" in forced["content"]
        assert soul.read_soul(settings).strip() == prompts.SOUL_PRESETS["secretary"]["content"].strip()

        soul.write_soul(settings, "# 또 고침")
        reset = soul.reset_to_current_preset(settings, conn)
        assert reset["ok"] is True and reset["preset"] == "secretary"
        assert soul.read_soul(settings).strip() == prompts.SOUL_PRESETS["secretary"]["content"].strip()
    finally:
        conn.close()


def test_soul_api_flow(client, auth):
    r = client.get("/api/soul", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["chars"] > 50 and body["warn"] is False and body["modified"] is False
    assert [p["id"] for p in body["presets"]] == ["friendly", "secretary", "friend", "concise", "easy", "custom"]
    assert body["preset"] == "friendly" and body["default_preset"] == "friendly"

    r = client.put("/api/soul", headers=auth, json={"content": "# 성격\n차분하게"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert client.get("/api/soul", headers=auth).json()["modified"] is True

    # 다른 프리셋 선택 → 사용자가 고쳐 둔 내용이 있으므로 확인만
    r = client.post("/api/soul/preset", headers=auth, json={"preset": "concise"})
    assert r.status_code == 200 and r.json()["needs_confirm"] is True
    assert client.get("/api/soul", headers=auth).json()["content"] == "# 성격\n차분하게"

    # overwrite=True → 적용
    r = client.post("/api/soul/preset", headers=auth, json={"preset": "concise", "overwrite": True})
    assert r.json()["ok"] is True and "실무 파트너 브로콜리" in r.json()["content"]
    state = client.get("/api/soul", headers=auth).json()
    assert state["preset"] == "concise" and state["modified"] is False

    # 신규 프리셋 '친절한 쉬운 설명' 적용
    r = client.post("/api/soul/preset", headers=auth, json={"preset": "easy", "overwrite": True})
    assert r.status_code == 200 and r.json()["ok"] is True and "친절한 안내자 브로콜리" in r.json()["content"]
    state = client.get("/api/soul", headers=auth).json()
    assert state["preset"] == "easy" and state["modified"] is False
    assert "쿠키" in state["content"]

    # 알 수 없는 프리셋 → 422
    assert client.post("/api/soul/preset", headers=auth, json={"preset": "pirate"}).status_code == 422

    # [기본값으로] — 지금 고른 프리셋(easy) 원문 복원
    client.put("/api/soul", headers=auth, json={"content": "# 망침"})
    r = client.post("/api/soul/reset", headers=auth)
    assert r.json()["ok"] is True and "친절한 안내자 브로콜리" in r.json()["content"]


def test_preset_list_endpoint_has_six_with_custom(client, auth):
    r = client.get("/api/soul/presets", headers=auth)
    assert r.status_code == 200
    presets = r.json()["presets"]
    assert [p["id"] for p in presets] == ["friendly", "secretary", "friend", "concise", "easy", "custom"]
    assert presets[4]["content"] == prompts.SOUL_PRESETS["easy"]["content"]
    assert presets[0]["content"] == prompts.SOUL_PRESETS["friendly"]["content"]
    assert all(p.get("description") for p in presets)
