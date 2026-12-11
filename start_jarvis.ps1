# Launch Jarvis Backend (+ optional Windows Bridge) in separate PowerShell windows
$ErrorActionPreference = "Stop"

Write-Host "Starting Jarvis FastAPI Backend on http://0.0.0.0:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location d:\jarves\backend; .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000"
)

if (-not (Get-NetTCPConnection -LocalPort 3001 -State Listen -ErrorAction SilentlyContinue)) {
    Write-Host "Starting Jarvis Frontend PWA on http://0.0.0.0:3001 ..." -ForegroundColor Cyan
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "Set-Location d:\jarves\frontend; npm run dev"
    )
} else {
    Write-Host "Frontend already listening on port 3001." -ForegroundColor Green
}

if (Test-Path "d:\jarves\windows_bridge\.env") {
    Write-Host "Starting Windows 11 Bridge..." -ForegroundColor Cyan
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "Set-Location d:\jarves\windows_bridge; .\.venv\Scripts\jarvis-bridge.exe"
    )
}
