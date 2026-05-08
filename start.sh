#!/usr/bin/env bash
# ============================================================
#  FreeMeet Transcriber - Launcher (Mac/Linux)
# ============================================================

set -e
cd "$(dirname "$0")"

if [ ! -f "backend/venv/bin/activate" ]; then
    echo ""
    echo "ERROR: FreeMeet is not installed yet."
    echo "Please run ./install.sh first."
    exit 1
fi

# Check if port 8000 is already in use
if lsof -Pi :8000 -sTCP:LISTEN -t >/dev/null 2>&1; then
    echo ""
    echo "NOTE: Something is already running on port 8000."
    echo "If FreeMeet is already started, just open Google Meet."
    echo "Otherwise, close the other app and try again."
    exit 0
fi

echo ""
echo "============================================================"
echo "  FreeMeet Transcriber - Starting Backend"
echo "============================================================"
echo ""
echo "First run takes 10-30 seconds (downloads Whisper model ~140 MB)."
echo "Once ready, open Google Meet and click the microphone icon."
echo ""
echo "KEEP THIS TERMINAL OPEN while using FreeMeet."
echo ""

source backend/venv/bin/activate
cd backend
python server.py
