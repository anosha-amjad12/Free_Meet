# Backend

FastAPI server with real-time audio processing pipeline.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials
python server.py
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| WS | `/ws/transcribe/{meeting_id}` | Real-time audio streaming |
| GET | `/api/meetings` | List user meetings |
| GET | `/api/meetings/{id}` | Get meeting details |
| GET | `/api/meetings/{id}/transcript` | Get transcript |
| GET | `/api/search?q=...` | Search transcripts |
| GET | `/api/meetings/{id}/export/{format}` | Export (docx/txt) |
| GET | `/api/subscription` | Get subscription info |

All endpoints require `user_id` query parameter.

## Audio Pipeline

1. **VAD** (Silero) — Detect speech segments
2. **Voice Separation** (Asteroid ConvTasNet) — Separate overlapping speakers
3. **Transcription** (Whisper) — Language detection + speech-to-text
4. **Speaker ID** (Pyannote) — Identify and track speakers
