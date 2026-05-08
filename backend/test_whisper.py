"""Standalone test: does Whisper work at all on this machine?
Usage: python test_whisper.py [optional_audio_file.wav]

If no file provided, generates a short silent WAV to verify Whisper loads and runs.
"""
import sys
import os
import tempfile
import struct
import wave

def make_test_wav(path, duration_s=2, sample_rate=16000):
    """Create a silent WAV file for testing."""
    n_samples = duration_s * sample_rate
    with wave.open(path, 'w') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(b'\x00\x00' * n_samples)
    print(f"Created test WAV: {path} ({os.path.getsize(path)} bytes)")

def main():
    print("1. Loading Whisper model (base)...")
    import whisper
    model = whisper.load_model("base")
    print("2. Model loaded successfully")

    # Get audio file
    if len(sys.argv) > 1:
        audio_file = sys.argv[1]
        if not os.path.exists(audio_file):
            print(f"ERROR: File not found: {audio_file}")
            sys.exit(1)
        print(f"3. Using provided file: {audio_file} ({os.path.getsize(audio_file)} bytes)")
    else:
        audio_file = os.path.join(tempfile.gettempdir(), "whisper_test.wav")
        make_test_wav(audio_file)
        print("3. Using generated silent WAV (expect no speech detected)")

    print("4. Calling whisper.transcribe()...")
    result = model.transcribe(audio_file, language=None, task="transcribe", fp16=False)
    print("5. Whisper returned successfully")
    print(f"   Language: {result.get('language', '?')}")
    print(f"   Text: \"{result.get('text', '').strip()}\"")
    print(f"   Segments: {len(result.get('segments', []))}")

    if not result.get('text', '').strip():
        print("\n   (No speech detected — expected for silent audio)")

    print("\nWhisper is working correctly.")

if __name__ == "__main__":
    main()
