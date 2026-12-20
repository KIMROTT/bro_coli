"""Windows DPAPI 암호화 금고 (vault.dat) — §4.2.

- 키는 CryptProtectData(현재 Windows 사용자 계정에 묶임)로 암호화해 vault.dat(JSON, base64)에만 저장한다.
- 평문 키는 get() 으로 꺼낼 때만 잠깐 메모리에 올라가고, 화면·로그·DB·프롬프트에는 넣지 않는다.
- 테스트: vault.dat 안에 키 문자열이 없어야 한다.
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import threading
import uuid
from pathlib import Path

_ENTROPY = b"broccoli-vault-v1"
_UI_FORBIDDEN = 0x01
_VAULT_LOCK = threading.RLock()


class VaultError(RuntimeError):
    """금고를 읽거나 쓰지 못했을 때(사람이 읽을 수 있는 한국어 메시지)."""


if sys.platform == "win32":
    from ctypes import wintypes

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    def _make_blob(data: bytes):
        buf = ctypes.create_string_buffer(data, len(data))
        blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        return blob, buf  # buf 를 살려 두어야 blob 포인터가 유효하다

    def _protect(data: bytes) -> bytes:
        blob_in, _keep_in = _make_blob(data)
        blob_ent, _keep_ent = _make_blob(_ENTROPY)
        blob_out = _DATA_BLOB()
        ok = _crypt32.CryptProtectData(
            ctypes.byref(blob_in), "broccoli", ctypes.byref(blob_ent),
            None, None, _UI_FORBIDDEN, ctypes.byref(blob_out),
        )
        if not ok:
            raise VaultError(f"키를 암호화하지 못했어요 (DPAPI 오류 {ctypes.get_last_error()})")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(blob_out.pbData)

    def _unprotect(data: bytes) -> bytes:
        blob_in, _keep_in = _make_blob(data)
        blob_ent, _keep_ent = _make_blob(_ENTROPY)
        blob_out = _DATA_BLOB()
        ok = _crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, ctypes.byref(blob_ent),
            None, None, _UI_FORBIDDEN, ctypes.byref(blob_out),
        )
        if not ok:
            raise VaultError(f"키를 복호화하지 못했어요 (DPAPI 오류 {ctypes.get_last_error()})")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            _kernel32.LocalFree(blob_out.pbData)

else:  # pragma: no cover - 이 앱은 Windows 데스크톱 전용
    def _protect(data: bytes) -> bytes:
        raise VaultError("키 금고는 Windows에서만 쓸 수 있어요")

    def _unprotect(data: bytes) -> bytes:
        raise VaultError("키 금고는 Windows에서만 쓸 수 있어요")


class Vault:
    """이름 → 비밀값(API 키) 저장소. 파일에는 DPAPI 암호문만 들어간다."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        self._cache: dict[str, str] = {}

    # ── 파일 ────────────────────────────────────────────
    def _read(self) -> dict:
        if not self.path.exists():
            return {"v": 1, "keys": {}}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise VaultError("금고 파일을 읽지 못했어요. 파일이 손상됐다면 지우고 키를 다시 넣어 주세요.") from exc
        if not isinstance(data, dict) or not isinstance(data.get("keys"), dict):
            raise VaultError("금고 파일 형식이 올바르지 않아요.")
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 동시 저장 시 고정 .tmp 이름 충돌을 막기 위해 고유 임시 파일을 쓰고 원자적으로 교체한다.
        tmp = self.path.with_name(f"{self.path.name}.tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        finally:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass

    # ── 공개 API ─────────────────────────────────────────
    def set(self, name: str, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("빈 값은 저장할 수 없습니다.")
        value = value.strip()
        with _VAULT_LOCK:
            data = self._read()
            data["keys"][name] = base64.b64encode(_protect(value.encode("utf-8"))).decode("ascii")
            self._write(data)
            self._cache[name] = value

    def get(self, name: str) -> str | None:
        with _VAULT_LOCK:
            if name in self._cache:
                return self._cache[name]
            raw = self._read()["keys"].get(name)
            if not raw:
                return None
            try:
                value = _unprotect(base64.b64decode(raw)).decode("utf-8")
            except VaultError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise VaultError("저장된 키를 복호화하지 못했어요. 같은 Windows 사용자로 실행 중인지 확인해 주세요.") from exc
            self._cache[name] = value
            return value

    def delete(self, name: str) -> bool:
        with _VAULT_LOCK:
            data = self._read()
            existed = data["keys"].pop(name, None) is not None
            if existed:
                self._write(data)
            self._cache.pop(name, None)
            return existed

    def has(self, name: str) -> bool:
        try:
            with _VAULT_LOCK:
                return name in self._read()["keys"]
        except VaultError:
            return False

    def last4(self, name: str) -> str | None:
        try:
            value = self.get(name)
        except VaultError:
            return None
        return value[-4:] if value else None

    def names(self) -> list[str]:
        try:
            with _VAULT_LOCK:
                return sorted(self._read()["keys"].keys())
        except VaultError:
            return []
