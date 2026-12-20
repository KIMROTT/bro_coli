# -*- mode: python ; coding: utf-8 -*-
"""브로콜리 PyInstaller 스펙 — onedir(dist/Broccoli/Broccoli.exe), 창 모드(콘솔 없음), 아이콘 assets/broccoli.ico.

데이터 파일: src/broccoli/web → _internal/broccoli/web, src/broccoli/db/schema.sql → _internal/broccoli/db/schema.sql
(앱 코드의 Settings.web_dir / migrate.SCHEMA_PATH 가 __file__ 기준으로 찾는다).
"""
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"

from PyInstaller.utils.hooks import collect_data_files

datas = [
    (str(SRC / "broccoli" / "web"), "broccoli/web"),
    (str(SRC / "broccoli" / "db" / "schema.sql"), "broccoli/db"),
    (str(SRC / "broccoli" / "skills_bundled"), "broccoli/skills_bundled"),  # 기본 스킬 번들 40개(매니페스트 v7, hwpx-docs 템플릿 4종)
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),  # M4 감사: 제3자 라이선스 고지를 배포물에 포함
    (str(ROOT / "LICENSE"), "."),                 # 앱 자체 라이선스(MIT) — build.ps1 이 최상위로도 복사한다
    (str(ROOT / "licenses"), "licenses"),         # 제3자 라이선스 원문 모음(폰트 OFL·상류 스킬 MIT·Python 패키지·CPython·kordoc·Node)
    (str(ROOT / "assets" / "broccoli.ico"), "assets"),             # v0.7.2: 창·작업표시줄 아이콘(실행 중 native.Icon 로도 적용)
    (str(ROOT / "assets" / "broccoli-tray-white.ico"), "assets"),  # v0.7.2: 어두운 작업표시줄용 흰색 트레이 아이콘
    (str(ROOT / "assets" / "broccoli-tray-ink.ico"), "assets"),    # v0.7.2: 밝은 작업표시줄용 먹색 트레이 아이콘
]
# v0.2 kordoc A안: 내장 Node 24 LTS(node.exe) + HWP/HWPX 커스텀 번들 → _internal/kordoc/
_kordoc_bundle = ROOT / "build" / "kordoc-bundle"
if not (_kordoc_bundle / "node.exe").is_file() or not (_kordoc_bundle / "kordoc_broccoli.mjs").is_file():
    raise SystemExit("build/kordoc-bundle 이 없습니다 — 먼저 `python scripts/build_kordoc_bundle.py` 를 실행하세요")
datas.append((str(_kordoc_bundle), "kordoc"))
datas += collect_data_files("tzdata")  # M3-4: Windows 에는 시스템 tz 데이터베이스가 없어 zoneinfo 가 tzdata 패키지를 찾는다
binaries = []

hiddenimports = [
    "tzdata",  # 시간대(timezone) 설정 검증 — zoneinfo.ZoneInfo
    # uvicorn 은 동적 import 가 많아 직접 챙긴다(루프·프로토콜·lifespan)
    "uvicorn.logging", "uvicorn.loops", "uvicorn.loops.auto", "uvicorn.loops.asyncio",
    "uvicorn.protocols", "uvicorn.protocols.http", "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl", "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto", "uvicorn.lifespan", "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    # 창 모드(pywebview 6 · Edge WebView2 · pythonnet)
    "webview", "webview.platforms.edgechromium", "webview.platforms.winforms",
    "clr_loader", "clr",
    # v0.7.0: hangeul-gosu 엔진(동결 앱에서는 같은 프로세스에서 실행)이 쓰는 라이브러리
    "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageOps", "PIL.ImageFilter",
    "numpy", "lxml", "lxml.etree", "resvg_py", "qrcode",
    "olefile", "xlrd", "openpyxl", "xlsxwriter",
    # v0.7.1: 서드파티 `hwpx`(python-hwpx)는 넣지 않는다 — 번들 gosu 엔진의 `hwpx.py` 와 이름이 같아
    # 동결 앱에서 `from hwpx import Doc` 이 엉뚱한 패키지로 잡히면 문서 생성이 깨진다.
]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pandas", "matplotlib", "pytest", "IPython", "notebook", "hwpx"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Broccoli",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "broccoli.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Broccoli",
)
