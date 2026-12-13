@echo off
setlocal
cd /d "%~dp0"
title J.A.R.V.I.S Windows 11 Bridge

if not exist ".env" (
    echo [ERROR] Missing windows_bridge\.env!
    echo Copy .env.example to .env and configure BRIDGE_SECRET or BRIDGE_ID / BRIDGE_AUTH_TOKEN.
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    echo [INFO] Creating Python virtual environment...
    uv sync --extra dev
    if errorlevel 1 (
        echo [ERROR] Failed to prepare virtual environment. Run: uv sync --extra dev
        pause
        exit /b 1
    )
    set "PY=.venv\Scripts\python.exe"
)

echo ==================================================
echo   Starting J.A.R.V.I.S Windows 11 Bridge Agent...
echo ==================================================
"%PY%" -m windows_bridge.cli --log-level INFO %*
if errorlevel 1 (
    echo.
    echo [WARN] Bridge exited with an error. Check logs above.
    pause
)
