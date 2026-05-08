# Chrome Extension

FreeMeet Transcriber Chrome Extension (Manifest V3).

## Installation

1. Open `chrome://extensions/` in Chrome
2. Enable **Developer mode** (toggle in top-right)
3. Click **Load unpacked**
4. Select the `extension/` folder

## Usage

1. Navigate to Google Meet and join a call
2. Click the FreeMeet Transcriber extension icon
3. Click **Start Transcribing**
4. Open the sidebar to see live captions

## Files

| File | Purpose |
|------|---------|
| `manifest.json` | Extension configuration |
| `background.js` | Service worker — manages WebSocket and audio capture |
| `content.js` | Injected into Google Meet — detects meeting state |
| `popup.html/js` | Extension popup — start/stop controls |
| `sidebar.html/js/css` | Side panel — live transcript display |
| `websocket-client.js` | WebSocket communication with backend |
| `auth.js` | Supabase authentication |
| `search.js` | Search past transcripts |
| `export.js` | Export transcript to file |

## Note on Icons

Replace the placeholder icons in `icons/` with actual PNG files:
- `icon16.png` (16x16)
- `icon48.png` (48x48)
- `icon128.png` (128x128)
