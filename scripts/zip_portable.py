"""dist/Broccoli 폴더를 포터블 zip 하나로 묶는다(Broccoli/Broccoli.exe … 상대 경로 유지).

사용: uv run python scripts/zip_portable.py
"""
from __future__ import annotations

import zipfile
from pathlib import Path

from broccoli import __version__

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "dist" / "Broccoli"
OUT = ROOT / "dist" / f"Broccoli-portable-{__version__}.zip"


def main() -> None:
    if not (SRC / "Broccoli.exe").is_file():
        raise SystemExit("dist/Broccoli/Broccoli.exe 가 없어요. 먼저 PyInstaller 빌드를 하세요.")
    if OUT.exists():
        OUT.unlink()
    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(SRC.rglob("*")):
            if path.is_file():
                zf.write(path, "Broccoli/" + path.relative_to(SRC).as_posix())
                count += 1
    size_mb = OUT.stat().st_size / (1024 * 1024)
    print(f"portable zip: {OUT} ({size_mb:.1f} MB, files={count})")


if __name__ == "__main__":
    main()
