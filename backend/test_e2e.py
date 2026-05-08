"""End-to-end test: TTS → WebM → WebSocket → Whisper → response."""
import asyncio
import websockets
import json
import subprocess
import tempfile
import os

FFMPEG = r"C:\Users\Home\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1-full_build\bin\ffmpeg.exe"


async def test():
    tmp = tempfile.gettempdir()
    wav_path = os.path.join(tmp, "tts_test.wav")
    webm_path = os.path.join(tmp, "tts_test.webm")

    # Generate speech via Windows TTS with longer timeout
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{wav_path}'); "
        "$s.Speak('Hello world testing one two three'); "
        "$s.Dispose()"
    )
    r = subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=30)
    if r.returncode != 0:
        print(f"TTS failed: {r.stderr.decode()}")
        return

    print(f"TTS WAV: {os.path.getsize(wav_path)} bytes")

    # Convert to webm like the extension does
    subprocess.run(
        [FFMPEG, "-y", "-i", wav_path, "-c:a", "libopus", webm_path],
        capture_output=True, timeout=10,
    )
    print(f"WebM: {os.path.getsize(webm_path)} bytes")

    with open(webm_path, "rb") as f:
        audio_data = f.read()

    async with websockets.connect("ws://localhost:8000/ws/transcribe") as ws:
        print("Connected, sending speech audio...")
        await ws.send(audio_data)
        print("Sent, waiting for response (up to 60s)...")
        try:
            resp = await asyncio.wait_for(ws.recv(), timeout=30)
            data = json.loads(resp)
            print(f"SUCCESS: {json.dumps(data, indent=2)}")
        except asyncio.TimeoutError:
            print("TIMEOUT - no response in 30s")

    for p in [wav_path, webm_path]:
        if os.path.exists(p):
            os.unlink(p)


if __name__ == "__main__":
    asyncio.run(test())
