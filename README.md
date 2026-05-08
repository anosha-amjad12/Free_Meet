# FreeMeet Transcriber

**Free, private, multilingual transcription for Google Meet.** Runs 100% on your computer. Audio never leaves your device.

![Chrome Extension](https://img.shields.io/badge/Chrome-Extension-blue) ![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue) ![License MIT](https://img.shields.io/badge/License-MIT-green) ![Platform](https://img.shields.io/badge/Platform-Windows%20|%20macOS%20|%20Linux-lightgrey)

---

## What it does

- **Transcribes Google Meet audio in real time** using OpenAI Whisper (runs locally)
- **Translates 13 languages to English:** French, Spanish, Portuguese, German, Russian, Turkish, Japanese, Korean, Chinese, Arabic, Hindi, Urdu, Bengali, Punjabi
- **Pre-meeting language multi-select** for much higher accuracy (~90%) versus auto-detect (~30%)
- **Speaker identification** with voice fingerprinting — tag each speaker once, their language is remembered
- **Overlap detection** warns you when multiple people speak simultaneously
- **Export transcripts** to TXT, SRT, or JSON
- **GPU auto-detection** — automatically uses your NVIDIA GPU if available for faster, better transcription

## Why use FreeMeet vs. Otter.ai / Fireflies / Google Meet captions?

|  | FreeMeet | Otter / Fireflies | Google Meet Captions |
|--|--------|----------------|----------------------|
| Price | Free forever | Paid / limited tier | Free |
| Multi-language in one meeting | ✅ 13 langs | Paid-only | ❌ One at a time |
| 100% local (private) | ✅ | ❌ Cloud | ❌ Cloud |
| Works offline | ✅ | ❌ | ❌ |
| No account | ✅ | ❌ | Google account |
| Open source | ✅ | ❌ | ❌ |

---

## Quick Start

### Windows
1. Download or clone this repo.
2. Double-click **`install.bat`** — it sets up Python, dependencies, and creates a desktop shortcut.
3. Double-click the **FreeMeet** desktop shortcut to start the backend (keep the window open).
4. Open **`chrome://extensions`** in Chrome, enable **Developer mode** (top-right), click **Load unpacked**, and select the **`extension`** folder.
5. Open Google Meet. Click the blue mic icon (bottom-right) to open the sidebar. Configure languages. Click record.

### macOS / Linux
```bash
./install.sh
./start.sh
```
Then load the extension in Chrome as above.

### Requirements
- Python 3.10 or newer
- FFmpeg (`winget install Gyan.FFmpeg` on Windows, `brew install ffmpeg` on Mac, `apt install ffmpeg` on Linux)
- 4+ GB RAM
- Google Chrome

**Optional but recommended:** NVIDIA GPU with 3+ GB VRAM. FreeMeet auto-detects it and uses a larger, more accurate model.

---

## Cloud deployment (alternative to local install)

If you'd rather run the backend in the cloud (so your users don't need to install Python), deploy with Docker:

```bash
docker build -t freemeet .
docker run -p 8000:8000 freemeet
```

For hosted options with 1-click deploy:

| Provider | Setup time | Cost |
|----------|-----------|------|
| **Railway** (recommended) | 5 min | ~$5/month |
| **Render** | 5 min | Free tier or $7/month |
| **Fly.io** | 10 min | ~$5/month |
| **Self-hosted VPS** | 30 min | $5-20/month |
| **RunPod GPU** | 15 min | ~$0.20/hr spot pricing |

Full step-by-step instructions: **[docs/DEPLOY.md](docs/DEPLOY.md)**

Once deployed, open the extension popup and switch to **Cloud** mode:
- Paste your URL (e.g. `wss://your-app.railway.app`)
- Click **Test**, then **Save**
- Refresh your Google Meet tab

**Security note:** the backend has no built-in auth. If you expose it publicly, at minimum set the `CORS_ORIGINS` env var to restrict origins, and consider adding API-key auth before putting this in front of real users.

---

## Architecture

```
┌─────────────────┐      ┌──────────────────┐       ┌───────────────────┐
│ Chrome Extension│ ─ws→ │ Local Python API │ ───→  │ faster-whisper    │
│ (content script │      │ (FastAPI, local  │       │ (base/small/      │
│  in Meet sidebar)│     │  port 8000)      │       │  medium/large-v3) │
└─────────────────┘      └──────────────────┘       └───────────────────┘
      │                           │
      │                           └──→ voice_fingerprint (speaker ID, overlap)
      │
      └── localStorage: transcripts, speaker profiles, language preferences
```

Everything runs on `localhost`. No external servers. No cloud APIs.

---

## Features

### Pre-meeting language setup
Click **Configure** in the sidebar, check the languages that will be spoken. FreeMeet only considers those languages during auto-detection. Fewer options = much higher accuracy.

### Speaker identification + one-tap language memory
Each caption shows a colored "Speaker N" pill. Click it to:
- Name the speaker ("Ali")
- Set their language ("Urdu")

Next time that voice is heard, FreeMeet automatically uses their language. No more dropdown switching.

### Overlap detection
When multiple people speak at once, the caption shows a yellow "Multiple speakers detected" badge so you know to double-check that segment.

### Transcript export
Click the download icon in the sidebar header. Choose TXT (plain text), SRT (subtitles), or JSON (structured).

### Hardware auto-scaling
- **No GPU:** Uses `base` Whisper model on CPU — fast, works everywhere
- **NVIDIA 3-5 GB VRAM:** Uses `small` model
- **NVIDIA 5-10 GB VRAM:** Uses `medium` model
- **NVIDIA 10+ GB VRAM:** Uses `large-v3` — best accuracy, best speed

No configuration needed. The backend detects and picks the best option at startup.

---

## What's in this repo

```
freemeet-transcriber/
├── backend/                     # Python FastAPI + Whisper
│   ├── server.py                # Entry point with GPU auto-detection
│   ├── websocket_handler.py     # Audio → Whisper → English pipeline
│   ├── voice_fingerprint.py     # Speaker ID + overlap detection
│   ├── speaker_identification.py # (optional) pyannote embeddings
│   ├── speaker_separator.py     # (optional) ConvTasNet source separation
│   └── requirements.txt
├── extension/                   # Chrome Manifest V3 extension
│   ├── manifest.json
│   ├── content.js               # Sidebar UI, transcript display, export
│   ├── background.js            # Service worker
│   ├── offscreen.js             # WebSocket to backend
│   └── popup.html / popup.js
├── landing-page/                # Marketing site (host with Netlify/Vercel)
│   ├── index.html
│   ├── privacy.html             # Privacy policy template
│   └── terms.html               # Terms of service template
├── install.bat / install.sh     # One-click installer
├── start.bat   / start.sh       # Backend launcher
├── LICENSE
└── README.md
```

---

## Configuration

Set environment variables before starting the backend to override defaults:

```bash
# Force a specific Whisper model size
WHISPER_MODEL=small python backend/server.py   # or: base, medium, large-v3

# Change the listen port (useful in cloud deployments)
PORT=3000 python backend/server.py

# Lock down CORS (highly recommended for cloud)
CORS_ORIGINS=https://meet.google.com,chrome-extension://YOUR_EXT_ID python backend/server.py
```

---

## Known limitations (honest)

- **Speaker fingerprinting is simple.** Two similar voices (e.g. two men with similar pitch) may be merged into one speaker. Very distinct voices (different gender/pitch) work reliably.
- **True simultaneous separation is hard on CPU.** If 3 people actually talk over each other, Whisper picks the dominant voice. Real simultaneous separation requires a GPU + ConvTasNet/pyannote, which is coded but not fully wired up due to CPU performance constraints.
- **First run downloads the model** (~140 MB for `base`, ~1.5 GB for `medium`). Be patient on the first launch.
- **Recording consent laws vary by jurisdiction.** FreeMeet shows a consent reminder but doesn't verify consent — that's your responsibility.

---

## Roadmap / what's not done yet

**Code quality / technical:**
- [ ] Wire up pyannote for professional-grade speaker diarization (currently stub)
- [ ] Wire up ConvTasNet source separation when GPU is detected
- [ ] Publish pre-built installers (.exe, .dmg) so users don't need Python setup at all
- [ ] Auto-update mechanism

**Distribution:**
- [ ] Publish extension to Chrome Web Store ($5 one-time Google fee + ~1 week review)
- [ ] Host landing page on a real domain
- [ ] Demo video

**Business / legal:**
- [ ] Have a lawyer review the Privacy Policy and Terms templates in `landing-page/`
- [ ] Set up support email
- [ ] Decide on pricing model (currently free open-source)

---

## Selling as a product — what you still need to do

This section is for the project owner. If you want to turn this into a product:

### ✅ Already done (in this repo)
- Working end-to-end system (CPU + GPU paths)
- One-click installers for Windows / Mac / Linux
- Transcript export (TXT / SRT / JSON)
- Recording consent flow
- Friendly error recovery when backend is down
- Landing page HTML (static — drop on Netlify/Vercel)
- Privacy Policy + Terms templates (need lawyer review)

### ❌ Still required for a "sellable product"
1. **Chrome Web Store listing** — $5 Google developer fee + ~1 week review
2. **Domain** — buy via Namecheap/Cloudflare (~$10-15/year), point to hosted landing page
3. **Legal review** — have an attorney in your jurisdiction review the provided `privacy.html` and `terms.html` templates
4. **Support channel** — support email (e.g. `support@yourdomain.com`) + simple docs/FAQ
5. **Pricing decision** — free forever? Donations (Buy Me a Coffee)? Paid Pro tier with cloud backend?
6. **Marketing** — ProductHunt launch, Reddit posts (r/sideproject, r/opensource, r/privacy), Hacker News Show HN, YouTube demo video

### ⚠️ Hardware realities (can't fix with code)
- CPU-only transcription uses the `base` model — good enough for turn-taking meetings but hallucinates on some languages
- Real multi-speaker simultaneous separation needs a GPU or cloud compute
- You cannot run a 24/7 backend for multiple users on free cloud GPUs. If you want hosted service, budget $50-200/month on RunPod/Lambda/etc.

---

## Contributing

Pull requests welcome. Areas where help is needed:
- Wiring up `speaker_identification.py` (pyannote) with proper diarization
- Mac installer polish (test on Apple Silicon)
- Additional language packs
- UI/UX improvements
- Bug reports from real meetings

---

## License

MIT — see LICENSE file.

## Acknowledgements

- [OpenAI Whisper](https://github.com/openai/whisper) — the transcription model
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — optimized inference
- [FFmpeg](https://ffmpeg.org/) — audio processing
- [pyannote-audio](https://github.com/pyannote/pyannote-audio) — speaker embeddings (optional)

**Not affiliated with Google, OpenAI, or any of the services named above.**
