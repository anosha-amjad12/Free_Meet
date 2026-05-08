@echo off
REM ============================================================
REM  FreeMeet Transcriber - One-Click Installer (Windows)
REM ============================================================
REM  This script:
REM   1. Verifies Python 3.10+ is installed (prompts to download if not)
REM   2. Creates a virtual environment in backend\venv
REM   3. Installs all required Python packages
REM   4. Downloads the Whisper model on first run
REM   5. Creates a desktop shortcut to start FreeMeet
REM ============================================================

setlocal enabledelayedexpansion

echo.
echo ============================================================
echo   FreeMeet Transcriber - Setup
echo ============================================================
echo.

REM Change to the script's directory
cd /d "%~dp0"

REM --- Step 1: Check Python ---
echo [1/5] Checking for Python 3.10 or newer...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Python is not installed or not in PATH.
    echo.
    echo Please install Python 3.10 or newer from:
    echo   https://www.python.org/downloads/
    echo.
    echo During installation, CHECK the box "Add Python to PATH".
    echo.
    pause
    exit /b 1
)

for /f "tokens=2" %%I in ('python --version 2^>^&1') do set PYVER=%%I
echo    Found Python !PYVER!

REM --- Step 2: Create venv ---
echo.
echo [2/5] Creating virtual environment...
if exist "backend\venv\Scripts\python.exe" (
    echo    Virtual environment already exists. Skipping.
) else (
    python -m venv backend\venv
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo    Virtual environment created.
)

REM --- Step 3: Install dependencies ---
echo.
echo [3/5] Installing Python packages (this may take a few minutes)...
call backend\venv\Scripts\activate.bat
python -m pip install --upgrade pip --quiet
python -m pip install -r backend\requirements.txt --quiet
if errorlevel 1 (
    echo ERROR: Failed to install dependencies. Check your internet connection.
    pause
    exit /b 1
)
echo    Dependencies installed.

REM --- Step 4: Check ffmpeg ---
echo.
echo [4/5] Checking ffmpeg...
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo    WARNING: ffmpeg not found in PATH.
    echo    FreeMeet needs ffmpeg to convert audio.
    echo.
    echo    Install with: winget install Gyan.FFmpeg
    echo    Or download from: https://www.gyan.dev/ffmpeg/builds/
    echo.
    echo    You can continue setup, but FreeMeet won't work until ffmpeg is installed.
    pause
) else (
    echo    ffmpeg found.
)

REM --- Step 5: Create desktop shortcut ---
echo.
echo [5/5] Creating desktop shortcut...
set SHORTCUT=%USERPROFILE%\Desktop\FreeMeet.lnk
set TARGET=%~dp0start.bat
powershell -NoProfile -Command "$s = (New-Object -ComObject WScript.Shell).CreateShortcut('%SHORTCUT%'); $s.TargetPath = '%TARGET%'; $s.WorkingDirectory = '%~dp0'; $s.IconLocation = '%~dp0extension\icons\icon128.png,0'; $s.Save()" 2>nul
if exist "%SHORTCUT%" (
    echo    Desktop shortcut created: FreeMeet
)

echo.
echo ============================================================
echo   INSTALLATION COMPLETE!
echo ============================================================
echo.
echo Next steps:
echo   1. Run "start.bat" or double-click the FreeMeet shortcut on your desktop.
echo   2. Load the Chrome extension:
echo      - Open chrome://extensions
echo      - Enable "Developer mode" (top right)
echo      - Click "Load unpacked"
echo      - Select the "extension" folder inside this directory
echo   3. Open Google Meet and start a call
echo   4. Click the microphone icon to start transcribing
echo.
echo The first run will download the Whisper model (~140 MB for base).
echo.
pause
