#!/usr/bin/env python3
"""One-time setup script for FreeMeet Transcriber."""

import os
import sys
import subprocess
import shutil


def check_python():
    v = sys.version_info
    if v.major < 3 or (v.major == 3 and v.minor < 10):
        print(f"ERROR: Python 3.10+ required, found {v.major}.{v.minor}")
        sys.exit(1)
    print(f"Python {v.major}.{v.minor}.{v.micro} — OK")


def install_dependencies():
    print("\nInstalling Python dependencies...")
    req_path = os.path.join(os.path.dirname(__file__), "..", "backend", "requirements.txt")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", req_path])
    print("Dependencies installed.")


def setup_env():
    backend_dir = os.path.join(os.path.dirname(__file__), "..", "backend")
    env_file = os.path.join(backend_dir, ".env")
    example_file = os.path.join(backend_dir, ".env.example")

    if not os.path.exists(env_file):
        shutil.copy2(example_file, env_file)
        print(f"\nCreated .env from .env.example")
        print("Please edit backend/.env with your Supabase credentials.")
    else:
        print("\n.env file already exists — skipping.")


def download_models():
    print("\nDownloading ML models...")
    script = os.path.join(os.path.dirname(__file__), "install_models.py")
    subprocess.check_call([sys.executable, script])


def main():
    print("=" * 50)
    print("FreeMeet Transcriber — Setup")
    print("=" * 50)

    check_python()
    install_dependencies()
    setup_env()

    print("\nDownload ML models now? This requires ~2GB of disk space.")
    answer = input("Download models? [y/N]: ").strip().lower()
    if answer == "y":
        download_models()
    else:
        print("Skipping model download. Run 'python scripts/install_models.py' later.")

    print("\n" + "=" * 50)
    print("Setup complete!")
    print("Next steps:")
    print("  1. Edit backend/.env with your Supabase credentials")
    print("  2. Run the database schema: database/schema.sql")
    print("  3. Start the backend: python backend/server.py")
    print("  4. Load the extension in Chrome: chrome://extensions")
    print("=" * 50)


if __name__ == "__main__":
    main()
