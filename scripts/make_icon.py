"""앱 아이콘 검증 — scripts/build_brand_assets.py 가 만든 assets/broccoli.ico 를 그대로 쓴다(새로 그리지 않는다).

사용: uv run python scripts/make_icon.py  →  assets/broccoli.ico 존재·ICO 형식 확인
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "broccoli.ico"
EXPECTED_SIZES = 9


def main() -> None:
    if not OUT.is_file():
        raise SystemExit(f"icon missing: {OUT} — 브랜드 키트 v1.1의 02-app-icon/broccoli.ico 를 넣어 주세요")
    raw = OUT.read_bytes()
    if raw[:4] != b"\x00\x00\x01\x00":
        raise SystemExit(f"not an ICO file: {OUT}")
    frames = int.from_bytes(raw[4:6], "little")
    if frames < EXPECTED_SIZES:
        raise SystemExit(f"icon frames {frames} < {EXPECTED_SIZES}: {OUT}")
    print(f"icon: {OUT} ({OUT.stat().st_size:,} bytes) frames={frames}")


if __name__ == "__main__":
    main()
