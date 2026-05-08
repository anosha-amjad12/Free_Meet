@echo off
REM ============================================================
REM  FreeMeet Transcriber - Launcher (Windows)
REM ============================================================
REM  Starts the backend server. Keep this window open while using FreeMeet.
REM ============================================================

cd /d "%~dp0"

if not exist "backend\venv\Scripts\activate.bat" (
    echo.
    echo ERROR: FreeMeet is not installed yet.
    echo Please run install.bat first.
    echo.
    pause
    exit /b 1
)

REM Check if port 8000 is already in use
netstat -ano | findstr ":8000" | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo NOTE: Something is already running on port 8000.
    echo If FreeMeet is already started, just open Google Meet.
    echo Otherwise, close the other app using port 8000 and try again.
    echo.
    pause
    exit /b 0
)

echo.
echo ============================================================
echo   FreeMeet Transcriber - Starting Backend
echo ============================================================
echo.
echo The backend is loading. First run takes 10-30 seconds
echo as it downloads the Whisper model (one-time ~140 MB).
echo.
echo Once you see "Uvicorn running on http://0.0.0.0:8000",
echo open Google Meet and click the microphone icon.
echo.
echo KEEP THIS WINDOW OPEN while using FreeMeet.
echo Close it when you're done.
echo.
echo ============================================================
echo.

call backend\venv\Scripts\activate.bat
cd backend
python server.py

REM If we reach here, server stopped
echo.
echo FreeMeet backend stopped.
pause
