# 개발 실행: 데이터 폴더를 프로젝트의 .\data 로 두고 앱을 켠다
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:BROCCOLI_DATA_DIR = Join-Path $root "data"
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "가상환경(.venv)이 없습니다. 먼저 실행하세요: uv venv ; uv pip install -e '.[dev]'"
    exit 1
}
uv run python -m broccoli --no-browser
