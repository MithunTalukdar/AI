param(
    [switch]$WakeWord
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
    Write-Host "[ERROR] Missing windows_bridge\.env. Copy .env.example to .env first." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[INFO] Installing dependencies via uv..." -ForegroundColor Cyan
    uv sync --extra dev
}

$argsList = @("-m", "windows_bridge.cli", "--log-level", "INFO")
if ($WakeWord) {
    $argsList += "--wakeword"
}

Write-Host "Starting J.A.R.V.I.S Windows 11 Bridge..." -ForegroundColor Cyan
& ".\.venv\Scripts\python.exe" @argsList
