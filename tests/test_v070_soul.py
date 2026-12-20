"""v0.7.0 C4 — 기본 SOUL 성격 프리셋 '친근한 비서형' 추가·기본 적용.

새 프리셋(friendly)이 기본값이 되고, v0.7.0 말투 지침의 모든 규칙을 담으며,
기존 프리셋 원문과 'SOUL.md 가 있으면 덮어쓰지 않는다'는 동작은 그대로임을 고정한다.
"""

from __future__ import annotations

import hashlib

from broccoli.core import prompts, soul
from broccoli.db.connection import connect

# v0.5.3 원문 4종 해시(sha256 앞 16자리) — 프리셋을 추가해도 바이트 그대로여야 한다.
LEGACY_HASHES = {
    "secretary": "b82397874718c306",
    "friend": "23e819e9fe7c83c2",
    "concise": "48b0d61e95d479e5",
    "easy": "b8f44f907266646c",
}


def test_default_preset_is_friendly_secretary_style():
    assert prompts.DEFAULT_PRESET == "friendly"
    assert prompts.PRESET_ORDER[0] == "friendly"
    assert "friendly" in prompts.PRESET_ORDER
    assert set(prompts.PRESET_ORDER) == set(prompts.SOUL_PRESETS)  # 순서 목록이 모든 프리셋을 덮는다
    preset = prompts.SOUL_PRESETS["friendly"]
    assert preset["label"] == "친근한 비서형"
    assert preset["description"].strip()
    listed = prompts.preset_list()
    assert listed[0]["id"] == "friendly" and listed[0]["label"] == "친근한 비서형"


def test_friendly_preset_covers_all_v070_style_rules():
    text = prompts.SOUL_PRESETS["friendly"]["content"]
    # 기본 종결: 해요체 어미
    for token in ("해요체", "-어요", "-아요", "-이에요", "-예요", "-거예요", "-네요", "-ㄹ게요"):
        assert token in text, token
    # 문장 호흡: 평균 15~25음절, 콜론 목록, 짧은 괄호 보충
    assert "15~25음절" in text
    assert "콜론(:)" in text and "괄호" in text
    # 화법 구조: 확인/공감 → 핵심 정리 → 선택지 또는 다음 행동
    for token in ("확인/공감", "핵심 정리", "선택지", "다음 행동"):
        assert token in text, token
    # 존대 일관·완곡 표현·행동 예고
    for token in ("-시-", "제가", "제 쪽에서", "솔직히", "아쉽지만", "단,",
                  "확인해 볼게요", "정리해서 드릴게요"):
        assert token in text, token
    # 문맥 분리: 일반 대화=해요체 / 표·사실 인용=합니다체 허용 / 작업 지시문=명령형 혼용 허용
    assert "일반 대화는 해요체" in text
    assert "합니다체 허용" in text
    assert "명령형 혼용 허용" in text
    # 과용 방지
    for token in ("과용 금지", "느낌표(!)", "깔끔하게", "딱", "바로", "이모지", "ㅋㅋ", "ㅎㅎ"):
        assert token in text, token
    # 정직·검증 규칙 유지
    assert "확인하지 않은 사실을 사실처럼 말하지 않는다" in text
    assert "실행 결과는 실제로 확인한 것만 간결하게 보고한다" in text
    # 제품·페르소나 이름은 기존과 동일
    assert "브로콜리" in text and "콜리" in text


def test_friendly_preset_is_concise_and_examples_do_not_overuse():
    text = prompts.SOUL_PRESETS["friendly"]["content"]
    assert 600 <= len(text) <= 1200
    # 예시 문장은 과용 금지 규칙을 스스로 지킨다(느낌표·과한 수식어 없음).
    examples = text.split("# 말투 예시", 1)[1].strip().splitlines()
    example_lines = [line for line in examples if line.strip().startswith("- ")]
    assert 1 <= len(example_lines) <= 2
    for line in example_lines:
        assert "!" not in line, line
        for word in ("깔끔하게", "딱 ", "바로"):
            assert word not in line, (word, line)
    # 규칙 설명에 쓴 '느낌표(!)' 표기 1개 외에는 느낌표를 쓰지 않는다.
    assert text.count("!") == 1


def test_legacy_presets_are_unchanged():
    for key, digest in LEGACY_HASHES.items():
        content = prompts.SOUL_PRESETS[key]["content"]
        assert hashlib.sha256(content.encode("utf-8")).hexdigest()[:16] == digest, key
    labels = {p["id"]: p["label"] for p in prompts.preset_list()}
    assert labels["secretary"] == "정중한 비서체"
    assert labels["friend"] == "친근한 친구 반말"
    assert labels["concise"] == "간결한 실무형"
    assert labels["easy"] == "친절한 쉬운 설명"
    assert labels["custom"] == "직접 입력"
    assert "개인 비서 브로콜리" in prompts.SOUL_PRESETS["secretary"]["content"]
    assert "어떤 비서인지" in prompts.SOUL_PRESETS["custom"]["content"]


def test_ensure_soul_creates_new_default_only_when_missing(settings):
    path = settings.data_dir / "SOUL.md"
    assert not path.exists()
    created = soul.ensure_soul(settings)
    assert path.exists()
    assert created == prompts.SOUL_PRESETS["friendly"]["content"]
    assert "해요체" in created and "친근한 비서형" not in created  # 본문에는 라벨이 아니라 말투 규칙이 들어간다

    # 이미 있는 SOUL.md 는 기본값으로 덮어쓰지 않는다(기존 사용자 보존).
    path.write_text("# 내 성격\n반말로", encoding="utf-8")
    assert soul.ensure_soul(settings) == "# 내 성격\n반말로"
    assert soul.read_soul(settings) == "# 내 성격\n반말로"
    assert path.read_text(encoding="utf-8") == "# 내 성격\n반말로"


def test_soul_state_reports_friendly_default(settings):
    conn = connect(settings.db_path)
    try:
        state = soul.soul_state(settings, conn)
    finally:
        conn.close()
    assert state["default_preset"] == "friendly"
    assert state["preset"] == "friendly"
    assert state["modified"] is False
    assert state["content"] == prompts.SOUL_PRESETS["friendly"]["content"]
    assert [p["id"] for p in state["presets"]] == list(prompts.PRESET_ORDER)
    assert state["presets"][0]["label"] == "친근한 비서형"
    assert "정중한 비서체" in [p["label"] for p in state["presets"]]


def test_soul_api_defaults_to_friendly_on_new_install(client, auth):
    body = client.get("/api/soul", headers=auth).json()
    assert body["default_preset"] == "friendly" and body["preset"] == "friendly"
    assert body["content"] == prompts.SOUL_PRESETS["friendly"]["content"]
    assert body["modified"] is False
    listing = client.get("/api/soul/presets", headers=auth).json()
    assert listing["default_preset"] == "friendly"
    assert listing["presets"][0]["id"] == "friendly"
    assert listing["presets"][0]["label"] == "친근한 비서형"
