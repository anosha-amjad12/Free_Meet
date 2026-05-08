# API Documentation

Base URL: `http://localhost:8000`

## WebSocket

### `WS /ws/transcribe/{meeting_id}?user_id={user_id}`

Real-time audio transcription.

**Connection**: Send raw 16-bit 16kHz mono PCM audio as binary frames.

**Server → Client Messages**:

```json
{
  "type": "session_start",
  "meeting_id": "meet_123",
  "max_speakers": 5,
  "tier": "free"
}
```

```json
{
  "type": "transcript",
  "speaker": "1",
  "text": "Hello everyone",
  "language": "en",
  "timestamp": 3.0,
  "is_partial": false
}
```

**Client → Server Messages**:

```json
{ "type": "stop" }
```

## REST Endpoints

All require `user_id` query parameter.

### `GET /api/meetings?user_id={user_id}`

List all meetings for a user.

**Response**:
```json
{
  "meetings": [
    {
      "id": "meet_123",
      "user_id": "user_1",
      "duration": 1800,
      "speaker_count": 3,
      "languages": ["en", "hi"],
      "created_at": "2026-01-15T10:30:00Z"
    }
  ]
}
```

### `GET /api/meetings/{meeting_id}?user_id={user_id}`

Get meeting details.

### `GET /api/meetings/{meeting_id}/transcript?user_id={user_id}`

Get full transcript.

**Response**:
```json
{
  "transcript": [
    {
      "speaker": "1",
      "text": "Hello everyone",
      "language": "en",
      "timestamp": 0
    }
  ]
}
```

### `GET /api/search?user_id={user_id}&q={query}`

Full-text search across all transcripts.

### `GET /api/meetings/{meeting_id}/export/{format}?user_id={user_id}`

Export transcript. Format: `txt` or `docx`. Returns file download.

### `GET /api/subscription?user_id={user_id}`

Get subscription info.

**Response**:
```json
{
  "tier": "free",
  "max_speakers": 5,
  "price": 0
}
```

### `GET /health`

Health check. Returns `{"status": "ok"}`.
