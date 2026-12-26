"""M2-7 포장 점검(빌드 산출물 없이 정적 확인) — 스펙·스크립트·아이콘·엔트리·창 모드 플래그."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_packaging_files_exist_and_spec_is_complete():
    spec = (ROOT / "packaging" / "broccoli.spec").read_text(encoding="utf-8")
    for needle in ['"broccoli/web"', '"broccoli/db"', "schema.sql", "console=False", "broccoli.ico",
                   "webview.platforms.edgechromium", "uvicorn.protocols.http.h11_impl", 'name="Broccoli"']:
        assert needle in spec, needle
    entry = (ROOT / "packaging" / "entry.py").read_text(encoding="utf-8")
    assert "from broccoli.app import main" in entry and "raise SystemExit(main())" in entry
    build = (ROOT / "scripts" / "build.ps1").read_text(encoding="utf-8")
    for needle in ["brand kit v1.1", "assets\\broccoli.ico", "pyinstaller", "packaging\\broccoli.spec", "zip_portable.py", "Broccoli.exe"]:
        assert needle in build, needle
    zip_script = (ROOT / "scripts" / "zip_portable.py").read_text(encoding="utf-8")
    assert "Broccoli-portable-" in zip_script and "Broccoli/" in zip_script


def test_icon_is_valid_and_app_has_window_mode():
    ico = (ROOT / "assets" / "broccoli.ico").read_bytes()
    assert ico[:4] == b"\x00\x00\x01\x00" and len(ico) > 5000   # ICO magic + 여러 크기
    assert len(ico) > 100000  # 브랜드 키트 v1.1: 9프레임·클레이 프레임 포함
    for tray in ("broccoli-tray-white.ico", "broccoli-tray-ink.ico"):
        tray_raw = (ROOT / "assets" / tray).read_bytes()
        assert tray_raw[:4] == b"\x00\x00\x01\x00" and len(tray_raw) > 3000, tray
    sidecar = (ROOT / "scripts" / "make_icon.py").read_text(encoding="utf-8")
    assert "검증" in sidecar and "EXPECTED_SIZES" in sidecar and "ImageDraw" not in sidecar

    from broccoli import app as app_mod
    assert app_mod.WINDOW_TITLE == "브로, 콜리"
    assert app_mod._is_frozen() is False
    assert callable(app_mod._run_window) and callable(app_mod._serve_in_thread)
    src = (ROOT / "src" / "broccoli" / "app.py").read_text(encoding="utf-8")
    for needle in ['"--window"', '"--no-window"', "webview.create_window", "args.window", "args.no_window",
                   "_is_frozen()", "log_config=None"]:
        assert needle in src, needle


def test_license_and_third_party_license_texts_complete_and_bundled():
    """L1·L2: 앱 자체 LICENSE + licenses/ 원문 모음이 저장소·스펙·최상위 복사에 모두 있다."""
    lic = (ROOT / "LICENSE").read_text(encoding="utf-8-sig")
    assert "MIT License" in lic and "Permission is hereby granted" in lic
    assert "Copyright (c) 2026 Broccoli" in lic and "All rights reserved" not in lic
    notices_text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "MIT License" in notices_text and "licenses/" in notices_text

    needed = [
        "licenses/Apache-2.0.txt",
        "licenses/README.md",
        "licenses/fonts/OFL-NemoBandeut.txt",
        "licenses/fonts/OFL-Paperlogy.txt",
        "licenses/fonts/OFL-PixelKkwakchan13.txt",
        "licenses/web/phosphor-LICENSE.txt",
        "licenses/skills-upstream/hermes-agent-LICENSE.txt",
        "licenses/skills-upstream/architecture-diagram-generator-LICENSE.txt",
        "licenses/skills-upstream/baoyu-skills-LICENSE.txt",
        "licenses/skills-upstream/humanizer-LICENSE.txt",
        "licenses/skills-upstream/get-shit-done-LICENSE.txt",
        "licenses/kordoc/LICENSE",
        "licenses/kordoc/NOTICE",
        "licenses/hangeul-gosu/LICENSE.txt",
        "licenses/hangeul-gosu/README.md",
        "licenses/kordoc/AUDIT.md",
        "licenses/node/LICENSE",
        "licenses/python/fastapi/LICENSE",
        "licenses/python/pydantic/LICENSE",
        "licenses/python/uvicorn/LICENSE.md",
        "licenses/python/fastapi/LICENSE",
        "licenses/python-runtime/LICENSE-Python-3.14.txt",
    ]
    for rel in needed:
        p = ROOT / rel
        assert p.is_file() and p.stat().st_size > 200, rel

    # Apache-2.0 + NOTICE(한글과컴퓨터 공개 문서 참고 문구) + 상류 MIT 저작권 고지가 실제로 들어 있다
    assert "Apache License" in (ROOT / "licenses/Apache-2.0.txt").read_text(encoding="utf-8")
    assert "한글과컴퓨터" in notices_text and ".hwp" in notices_text
    for rel, needle in [
        ("licenses/skills-upstream/hermes-agent-LICENSE.txt", "Copyright (c) 2025 Nous Research"),
        ("licenses/skills-upstream/architecture-diagram-generator-LICENSE.txt", "Cocoon AI"),
        ("licenses/skills-upstream/baoyu-skills-LICENSE.txt", "Jim Liu"),
        ("licenses/skills-upstream/humanizer-LICENSE.txt", "Siqi Chen"),
        ("licenses/skills-upstream/get-shit-done-LICENSE.txt", "Lex Christopherson"),
        ("licenses/web/phosphor-LICENSE.txt", "Phosphor Icons"),
    ]:
        assert needle in (ROOT / rel).read_text(encoding="utf-8"), rel

    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for needle in ["licenses/", "Copyright (c) 2025 Nous Research", "Cocoon AI", "baoyu-skills",
                   "blader/humanizer", "get-shit-done", "Python Software Foundation",
                   "한글과컴퓨터", "PyInstaller"]:
        assert needle in notices, needle
    # 화면 라이브러리에서 걷어낸 벤더 자산은 고지·라이선스에도 남기지 않는다
    assert "html2canvas" not in notices and "liquid-glass" not in notices
    assert not (ROOT / "licenses" / "web" / "html2canvas-MIT.txt").exists()
    assert not (ROOT / "licenses" / "web" / "liquid-glass-LICENSE.txt").exists()

    spec = (ROOT / "packaging" / "broccoli.spec").read_text(encoding="utf-8")
    for needle in ['str(ROOT / "THIRD_PARTY_NOTICES.md")', 'str(ROOT / "LICENSE")',
                   '(str(ROOT / "licenses"), "licenses")']:
        assert needle in spec, needle
    build = (ROOT / "scripts" / "build.ps1").read_text(encoding="utf-8")
    for needle in ["THIRD_PARTY_NOTICES.md", "LICENSE", "licenses", "Join-Path $internalDir"]:
        assert needle in build, needle

    # 언어별 패키지 라이선스는 dist-info 메타데이터 기준으로 런타임 폐포 전부를 갖는다
    py = ROOT / "licenses" / "python"
    names = {p.name for p in py.iterdir() if p.is_dir()}
    for must in ["fastapi", "uvicorn", "pydantic", "pydantic-core", "starlette", "mcp",
                 "tzdata", "croniter", "pywebview", "pypdf"]:
        assert must in names, must
    for d in py.iterdir():
        if d.is_dir():
            assert any(f.stat().st_size > 0 for f in d.iterdir() if f.is_file()), d.name


def test_inno_setup_installer_script_contract():
    """D1~D10 A안: 사용자 단위 설치·버전 일치·고지 표시·데이터 보존·바로가기·-Installer 스위치."""
    from broccoli import __version__

    iss_path = ROOT / "packaging" / "installer.iss"
    assert iss_path.is_file()
    iss = iss_path.read_text(encoding="utf-8")
    for needle in [
        f'#define AppVersion "{__version__}"',
        '#define AppName "브로, 콜리"',
        '#define AppExe "Broccoli.exe"',
        "PrivilegesRequired=lowest",
        "DefaultDirName={autopf}\\Broccoli",
        "ArchitecturesAllowed=x64compatible",
        "OutputDir=..\\dist",
        "OutputBaseFilename=Broccoli-Setup-{#AppVersion}",
        "SetupIconFile=..\\assets\\broccoli.ico",
        "UninstallDisplayIcon={app}\\{#AppExe}",
        "LicenseFile=..\\LICENSE",
        "Compression=lzma2/max",
        "SolidCompression=yes",
        "WizardStyle=modern",
        "Name: \"korean\"; MessagesFile: \"compiler:Languages\\Korean.isl\"",
        "[Tasks]",
        'Name: "desktopicon"',
        "[Icons]",
        'Name: "{group}\\{#AppName}"',
        'Name: "{autodesktop}\\{#AppName}"',
        "Flags: nowait postinstall skipifsilent",
        'Source: "{#SourceDir}\\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs',
    ]:
        assert needle in iss, needle
    # 사용자 데이터(%LOCALAPPDATA%\Broccoli) 보존 — [UninstallDelete] 섹션을 두지 않는다
    assert not any(line.strip().lower() == "[uninstalldelete]" for line in iss.splitlines())

    build = (ROOT / "scripts" / "build.ps1").read_text(encoding="utf-8")
    assert "param([switch]$Installer)" in build
    assert "ISCC.exe" in build and "packaging\\installer.iss" in build and "-Installer" in build


def test_landing_download_buttons_point_to_github_release():
    """소개 페이지의 다운로드 버튼 3곳(상단 내비·히어로·하단 카드)은 공개 배포 저장소의 최신 설치 파일 직통 주소를 쓴다."""
    from broccoli import __version__
    from broccoli.core import updates

    import re

    html = (ROOT / "docs" / "landing" / "index.html").read_text(encoding="utf-8")
    # v0.9.1: 앱 핫픽스가 소개 페이지 개편보다 먼저 나가는 동안 페이지 링크가 한 버전 뒤처질 수 있다.
    # 그래도 3곳이 모두 같은 저장소의 같은 설치 파일 버전을 가리켜야 하고, 앱보다 앞선(없는) 버전이면 안 된다.
    found = re.findall(
        r'href="https://github\.com/KIMROTT/bro_coli/releases/latest/download/Broccoli-Setup-(\d+\.\d+\.\d+)\.exe"', html)
    assert len(found) == 3, f"다운로드 버튼 3곳이 모두 설치 파일 직통 주소여야 합니다: {found}"
    assert len(set(found)) == 1, f"다운로드 버튼 주소가 서로 달라요: {found}"

    def _ver(text: str) -> tuple[int, ...]:
        return tuple(int(x) for x in text.split("."))

    assert _ver(found[0]) <= _ver(__version__), f"소개 페이지가 앱({__version__})보다 앞선 버전({found[0]})을 가리킵니다"
    assert "data-placeholder" not in html and "준비 중" not in html
    js = (ROOT / "docs" / "landing" / "assets" / "landing.js").read_text(encoding="utf-8")
    assert "data-placeholder" not in js
    # 앱 업데이트 확인 기본 저장소(updates.repo)와 배포 저장소가 같아야 한다
    assert updates.DEFAULT_REPO == "KIMROTT/bro_coli"
    assert f"https://github.com/{updates.DEFAULT_REPO}/releases/latest/download/Broccoli-Setup-{found[0]}.exe" in html
    # 소개 페이지 폴더(docs/landing)에는 앱 코드/테스트가 없어야 한다
    landing = ROOT / "docs" / "landing"
    assert not any(landing.rglob("*.py"))
    assert not (landing / "src").exists()
