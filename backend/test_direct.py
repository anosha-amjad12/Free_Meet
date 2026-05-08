"""Direct test: TTS → WAV → Whisper. No server involved."""
import subprocess
import tempfile
import os
import time

FFMPEG = r"C:\Users\Home\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1-full_build\bin\ffmpeg.exe"

tmp = tempfile.gettempdir()
wav_path = os.path.join(tmp, "tts_direct.wav")
webm_path = os.path.join(tmp, "tts_direct.webm")
converted_wav = os.path.join(tmp, "tts_converted.wav")

# Step 1: Generate speech
print("Step 1: Generating TTS...")
ps_cmd = (
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    f"$s.SetOutputToWaveFile('{wav_path}'); "
    "$s.Speak('Hello world testing one two three'); "
    "$s.Dispose()"
)
subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=30)
print(f"   WAV: {os.path.getsize(wav_path)} bytes")

# Step 2: Convert to webm then back to 16kHz wav (simulating the full pipeline)
print("Step 2: Converting WAV -> WebM -> 16kHz WAV...")
subprocess.run([FFMPEG, "-y", "-i", wav_path, "-c:a", "libopus", webm_path], capture_output=True, timeout=10)
print(f"   WebM: {os.path.getsize(webm_path)} bytes")

r = subprocess.run(
    [FFMPEG, "-y", "-i", webm_path, "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", "-f", "wav", converted_wav],
    capture_output=True, timeout=10,
)
if r.returncode != 0:
    print(f"   FFMPEG ERROR: {r.stderr.decode()[:300]}")
else:
    print(f"   Converted WAV: {os.path.getsize(converted_wav)} bytes")

# Step 3: Load Whisper and transcribe
print("Step 3: Loading Whisper model...")
from faster_whisper import WhisperModel
model = WhisperModel("small", device="cpu", compute_type="int8")
print("   Model loaded")

# Step 4: Transcribe
print("Step 4: Transcribing (task=transcribe)...")
t0 = time.time()
segments, info = model.transcribe(converted_wav, task="transcribe", beam_size=5, condition_on_previous_text=False)
texts = [s.text.strip() for s in segments]
elapsed = time.time() - t0
print(f"   Language: {info.language} ({info.language_probability:.0%})")
print(f"   Text: {texts}")
print(f"   Time: {elapsed:.1f}s")

# Step 5: Translate
if info.language != "en":
    print(f"Step 5: Translating from {info.language} to English...")
    t0 = time.time()
    segments2, _ = model.transcribe(converted_wav, task="translate", beam_size=5, language=info.language, condition_on_previous_text=False)
    texts2 = [s.text.strip() for s in segments2]
    elapsed = time.time() - t0
    print(f"   Translation: {texts2}")
    print(f"   Time: {elapsed:.1f}s")
else:
    print("Step 5: Already English, no translation needed")

# Cleanup
for p in [wav_path, webm_path, converted_wav]:
    if os.path.exists(p):
        os.unlink(p)

print("\nDone!")
