# Installation Guide

## Prerequisites

- Python 3.10+
- Chrome browser
- Supabase account (free tier works)
- ~2GB disk space for ML models

## Step 1: Clone the Repository

```bash
git clone https://github.com/your-username/freemeet-transcriber.git
cd freemeet-transcriber
```

## Step 2: Backend Setup

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` with your Supabase credentials:
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-anon-key
```

## Step 3: Database Setup

1. Go to your Supabase project dashboard
2. Open the SQL Editor
3. Run the contents of `database/schema.sql`
4. Optionally run `database/seed.sql` for test data

## Step 4: Download ML Models

```bash
python scripts/install_models.py
```

This downloads:
- Whisper (speech recognition) ~140MB
- Silero VAD (voice activity detection) ~2MB
- Asteroid ConvTasNet (voice separation) ~65MB

## Step 5: Start Backend

```bash
python backend/server.py
```

The server starts at `http://localhost:8000`.

## Step 6: Install Chrome Extension

1. Open `chrome://extensions/`
2. Enable "Developer mode"
3. Click "Load unpacked" → select the `extension/` folder
4. The FreeMeet icon appears in your toolbar

## Step 7: Test

1. Join a Google Meet call
2. Click the extension icon
3. Click "Start Transcribing"
4. Speak — you should see transcriptions in the sidebar

## Troubleshooting

- **Backend not connecting**: Ensure the server is running on port 8000
- **No audio captured**: Check Chrome permissions for the extension
- **Models not loading**: Run `python scripts/install_models.py` again
- **Database errors**: Verify Supabase credentials in `.env`
