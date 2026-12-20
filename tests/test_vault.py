"""DPAPI 금고(vault.py)와 마스킹(redact.py)."""

from __future__ import annotations

import pytest

from broccoli.secrets.redact import redact, redact_obj
from broccoli.secrets.vault import Vault, VaultError

KEY = "sk-ant-TESTKEY-" + "0123456789abcdef"


def test_vault_roundtrip_and_no_plaintext_on_disk(tmp_path):
    v = Vault(tmp_path / "vault.dat")
    assert not v.has("provider.openai.api_key")
    v.set("provider.openai.api_key", KEY)
    assert v.has("provider.openai.api_key")
    assert v.get("provider.openai.api_key") == KEY
    assert v.last4("provider.openai.api_key") == "cdef"

    raw = (tmp_path / "vault.dat").read_bytes()
    assert KEY.encode() not in raw and b"TESTKEY" not in raw  # 평문 키가 파일에 없다

    v2 = Vault(tmp_path / "vault.dat")  # 새 인스턴스로 다시 읽어도 같은 Windows 사용자면 복호화된다
    assert v2.get("provider.openai.api_key") == KEY
    assert v2.names() == ["provider.openai.api_key"]

    assert v2.delete("provider.openai.api_key") is True
    assert not v2.has("provider.openai.api_key") and v2.get("provider.openai.api_key") is None
    assert KEY.encode() not in (tmp_path / "vault.dat").read_bytes()


def test_vault_rejects_empty_and_corrupt(tmp_path):
    v = Vault(tmp_path / "vault.dat")
    with pytest.raises(ValueError):
        v.set("k", "   ")
    (tmp_path / "vault.dat").write_text("not json", encoding="utf-8")
    with pytest.raises(VaultError):
        v.get("k")


def test_redact_masks_keys_cards_rrn():
    text = (
        "Authorization: Bearer sk-abcdef1234567890 / card 1234-5678-9012-3456 / "
        "rrn 900101-1234567 / AIzaSyA1234567890abcdefghijklmnop / api_key=mysecretvalue123"
    )
    out = redact(text)
    for leaked in ("abcdef1234567890", "1234-5678", "900101-1234567", "AIzaSy", "mysecretvalue123"):
        assert leaked not in out, leaked
    assert "[KEY]" in out and "[CARD]" in out and "[RRN]" in out
    assert redact_obj({"a": ["Bearer sk-abcdef1234567890"]})["a"][0] == "Bearer [KEY]"
