@echo off
REM Start the FreeMeet Transcriber backend server

cd /d "%~dp0\..\backend"

if not exist ".env" (
    echo No .env file found. Copying from .env.example...
    copy .env.example .env
    echo Please edit backend\.env with your credentials.
)

echo Starting FreeMeet Transcriber backend...

REM Try py launcher first (uses correct Python version), fall back to python
where py >nul 2>&1
if %ERRORLEVEL% equ 0 (
    py -3 server.py
) else (
    python server.py
)
