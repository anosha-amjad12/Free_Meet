#!/usr/bin/env python3
"""Download required ML models for FreeMeet Transcriber."""

import sys


def download_whisper():
    print("[1/3] Downloading Whisper model (base)...")
    import whisper
    whisper.load_model("base")
    print("  Whisper model downloaded.")


def download_vad():
    print("[2/3] Downloading Silero VAD model...")
    import torch
    torch.hub.load("snakers4/silero-vad", "silero_vad", force_reload=False)
    print("  VAD model downloaded.")


def download_separator():
    print("[3/3] Downloading voice separation model...")
    try:
        from asteroid.models import ConvTasNet
        ConvTasNet.from_pretrained("JorisCos/ConvTasNet_Libri2Mix_sepclean_16k")
        print("  Voice separation model downloaded.")
    except ImportError:
        print("  WARNING: asteroid not installed — skipping voice separation model.")
    except Exception as e:
        print(f"  WARNING: Could not download voice separation model: {e}")


def main():
    print("Downloading ML models for FreeMeet Transcriber...")
    print("This may take a few minutes.\n")

    download_whisper()
    download_vad()
    download_separator()

    print("\nAll models downloaded successfully!")


if __name__ == "__main__":
    main()
