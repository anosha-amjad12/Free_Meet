@echo off
echo Starting FreeMeet Backend (small model)...
cd /d "%~dp0backend"
set WHISPER_MODEL=small
"C:\Users\Home\AppData\Local\Programs\Python\Python313\python.exe" server.py
pause
