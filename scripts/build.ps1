param([switch]$Installer)
# Broccoli build: icon -> PyInstaller onedir -> legal files at app root -> portable zip [-> Inno Setup installer]
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 [-Installer]
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "No .venv. Run: uv sync --dev"
    exit 1
}

Write-Host "[1/4] icon (assets\broccoli.ico — brand kit v1.1, prebuilt)"
$iconPath = Join-Path $root "assets\broccoli.ico"
if (-not (Test-Path $iconPath)) {
    Write-Host "Missing icon: assets\broccoli.ico"
    exit 1
}

Write-Host "[2/4] check bundle + pyinstaller (onedir, windowed, icon)"
# compileall 등으로 skills_bundled 안에 __pycache__ 가 생기면 번들 검증/빌드가 오염되므로 먼저 정리한다.
Get-ChildItem -Path "src\broccoli" -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force
uv run python scripts\check_skills_bundle.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv run pyinstaller --noconfirm --clean packaging\broccoli.spec
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$exe = Join-Path $root "dist\Broccoli\Broccoli.exe"
if (-not (Test-Path $exe)) {
    Write-Host "Build failed: dist\Broccoli\Broccoli.exe not found"
    exit 1
}

Write-Host "[3/4] legal files at app root (LICENSE, THIRD_PARTY_NOTICES.md, licenses\)"
# PyInstaller onedir 은 datas 를 모두 _internal 로 넣으므로, 사용자가 바로 볼 수 있게 최상위에도 복사한다(portable zip · 설치 파일에 함께 포함).
$appDir = Join-Path $root "dist\Broccoli"
$internalDir = Join-Path $appDir "_internal"
Copy-Item (Join-Path $internalDir "THIRD_PARTY_NOTICES.md") (Join-Path $appDir "THIRD_PARTY_NOTICES.md") -Force
Copy-Item (Join-Path $internalDir "LICENSE") (Join-Path $appDir "LICENSE") -Force
$licDst = Join-Path $appDir "licenses"
if (Test-Path $licDst) { Remove-Item -Recurse -Force $licDst }
Copy-Item (Join-Path $internalDir "licenses") $licDst -Recurse -Force

Write-Host "[4/4] portable zip"
uv run python scripts\zip_portable.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$folderMb = [math]::Round(((Get-ChildItem (Join-Path $root "dist\Broccoli") -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), 1)
$exeKb = [math]::Round((Get-Item $exe).Length / 1KB, 1)
$zip = Get-ChildItem (Join-Path $root "dist") -Filter "Broccoli-portable-*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1
Write-Host ""
Write-Host "BUILD OK"
Write-Host "  exe    : $exe ($exeKb KB)"
Write-Host "  folder : dist\Broccoli ($folderMb MB)"
Write-Host "  zip    : $($zip.FullName) ($([math]::Round($zip.Length / 1MB, 1)) MB)"

if ($Installer) {
    Write-Host ""
    Write-Host "[installer] Inno Setup (packaging\installer.iss)"
    $isccCandidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    $iscc = $isccCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $iscc) {
        Write-Host "ISCC.exe not found. Install Inno Setup 6 first: winget install --id JRSoftware.InnoSetup -e"
        exit 1
    }
    & $iscc (Join-Path $root "packaging\installer.iss")
    if ($LASTEXITCODE -ne 0) { Write-Host "ISCC failed: $LASTEXITCODE"; exit $LASTEXITCODE }
    $setup = Get-ChildItem (Join-Path $root "dist") -Filter "Broccoli-Setup-*.exe" | Sort-Object LastWriteTime | Select-Object -Last 1
    if ($setup) { Write-Host "  setup  : $($setup.FullName) ($([math]::Round($setup.Length / 1MB, 1)) MB)" }
}
