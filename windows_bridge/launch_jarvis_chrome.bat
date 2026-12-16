@echo off
setlocal
set "CHROME_EXE="

if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if "%CHROME_EXE%"=="" if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if "%CHROME_EXE%"=="" if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "CHROME_EXE=%LocalAppData%\Google\Chrome\Application\chrome.exe"

if "%CHROME_EXE%"=="" (
    echo [ERROR] Google Chrome executable not found in standard Program Files / LocalAppData paths.
    pause
    exit /b 1
)

set "PROFILE_DIR=%LOCALAPPDATA%\JarvisChromeProfile"
if not exist "%PROFILE_DIR%" mkdir "%PROFILE_DIR%"

echo Launching Chrome with Remote Debugging on port 9222...
echo Persistent Profile: %PROFILE_DIR%
start "" "%CHROME_EXE%" --remote-debugging-port=9222 --user-data-dir="%PROFILE_DIR%" --no-first-run --no-default-browser-check
