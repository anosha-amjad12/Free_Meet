# Architecture

## System Overview

```
┌─────────────────┐    WebSocket     ┌──────────────────┐    SQL     ┌──────────┐
│ Chrome Extension │ ◄─────────────► │  FastAPI Backend  │ ◄────────► │ Supabase │
│ (Manifest V3)   │   Audio + JSON   │  (Python)         │            │ Postgres │
└─────────────────┘                  └──────────────────┘            └──────────┘
```

## Chrome Extension

- **background.js**: Service worker that manages WebSocket connection and audio capture via `tabCapture` API
- **content.js**: Injected into Google Meet pages to detect meeting state
- **sidebar**: Side panel component showing live transcript with speaker colors
- **popup**: Quick controls for start/stop and status display

## Backend Pipeline

Audio is processed in 3-5 second chunks through a 4-stage pipeline:

### Stage 1: Voice Activity Detection (Silero VAD)
- Detects speech vs silence
- Filters out non-speech audio
- Runs on CPU, very fast

### Stage 2: Voice Separation (Asteroid ConvTasNet)
- Separates overlapping speakers into individual audio streams
- Pre-trained on Libri2Mix dataset
- Handles up to 2 simultaneous speakers per separation pass

### Stage 3: Transcription (OpenAI Whisper)
- Detects language from supported set (en, hi, ur, pt, fr)
- Transcribes each separated audio stream
- Model size configurable (tiny/base/small/medium/large)

### Stage 4: Speaker Identification (Pyannote)
- Extracts speaker embeddings from audio
- Cosine similarity matching against known speakers
- Running average updates for robust tracking
- Falls back to energy-based heuristic if model unavailable

## Data Flow

1. Extension captures tab audio via `chrome.tabCapture.capture()`
2. Audio resampled to 16kHz mono 16-bit PCM in browser
3. Raw bytes sent over WebSocket to backend
4. Backend buffers 3 seconds of audio per chunk
5. Each chunk goes through the 4-stage pipeline
6. Results streamed back as JSON via WebSocket
7. On meeting end, full transcript saved to Supabase

## Database

- **subscriptions**: User tier (free/paid)
- **meetings**: Meeting metadata (duration, speakers, languages)
- **transcript_segments**: Individual transcript entries with speaker, text, language, timestamp
- Full-text search via PostgreSQL trigram index
