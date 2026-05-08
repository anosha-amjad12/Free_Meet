#!/usr/bin/env bash
# ============================================================
#  FreeMeet Transcriber - One-Click Installer (Mac/Linux)
# ============================================================

set -e
cd "$(dirname "$0")"

echo ""
echo "============================================================"
echo "  FreeMeet Transcriber - Setup"
echo "============================================================"
echo ""

# --- Step 1: Check Python ---
echo "[1/4] Checking for Python 3.10 or newer..."
if ! command -v python3 >/dev/null 2>&1; then
    echo ""
    echo "ERROR: Python 3 is not installed."
    echo "Install from: https://www.python.org/downloads/"
    exit 1
fi
PYVER=$(python3 --version | awk '{print $2}')
echo "   Found Python $PYVER"

# --- Step 2: Create venv ---
echo ""
echo "[2/4] Creating virtual environment..."
if [ -f "backend/venv/bin/python" ]; then
    echo "   Virtual environment already exists. Skipping."
else
    python3 -m venv backend/venv
    echo "   Virtual environment created."
fi

# --- Step 3: Install dependencies ---
echo ""
echo "[3/4] Installing Python packages (this may take a few minutes)..."
source backend/venv/bin/activate
python -m pip install --upgrade pip --quiet
python -m pip install -r backend/requirements.txt --quiet
echo "   Dependencies installed."

# --- Step 4: Check ffmpeg ---
echo ""
echo "[4/4] Checking ffmpeg..."
if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "   WARNING: ffmpeg not found."
    echo "   FreeMeet needs ffmpeg to convert audio."
    echo ""
    if [[ "$OSTYPE" == "darwin"* ]]; then
        echo "   Install with: brew install ffmpeg"
    else
        echo "   Install with: sudo apt install ffmpeg  (Debian/Ubuntu)"
        echo "               or sudo dnf install ffmpeg  (Fedora)"
    fi
    echo ""
else
    echo "   ffmpeg found."
fi

echo ""
echo "============================================================"
echo "  INSTALLATION COMPLETE!"
echo "============================================================"
echo ""
echo "Next steps:"
echo "  1. Run ./start.sh to launch FreeMeet backend"
echo "  2. Load the Chrome extension:"
echo "     - Open chrome://extensions"
echo "     - Enable 'Developer mode' (top right)"
echo "     - Click 'Load unpacked' and select the 'extension' folder"
echo "  3. Open Google Meet and click the mic icon"
echo ""
