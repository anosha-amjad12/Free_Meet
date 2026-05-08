#!/bin/bash
# Start the FreeMeet Transcriber backend server

cd "$(dirname "$0")/../backend" || exit 1

if [ ! -f ".env" ]; then
    echo "No .env file found. Copying from .env.example..."
    cp .env.example .env
    echo "Please edit backend/.env with your credentials."
fi

echo "Starting FreeMeet Transcriber backend..."
python server.py
