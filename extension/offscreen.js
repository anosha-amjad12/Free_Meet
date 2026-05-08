/**
 * Offscreen document — handles WebSocket to ws://localhost:8000
 * Receives base64 audio from content.js via background, sends to backend.
 * Auto-reconnects when connection drops.
 */
// NOTE: Offscreen documents in Chrome MV3 can only use chrome.runtime.
// chrome.storage is NOT available here — the URL must be passed in via messages.
const DEFAULT_WS_BASE = 'ws://localhost:8000';
let wsUrl = DEFAULT_WS_BASE + '/ws/transcribe';
let ws = null;

let meetingLanguages = null; // array of codes, or null for all
let speakerLanguages = {};    // { speakerId: langCode } per-speaker overrides
let licenseKey = '';          // optional FM-XXXX license key
let connecting = false;
let shouldBeConnected = false;

function setBackendUrl(base) {
  const clean = (base || DEFAULT_WS_BASE).replace(/\/$/, '');
  const newUrl = clean + '/ws/transcribe';
  if (newUrl !== wsUrl) {
    wsUrl = newUrl;
    console.log('[Offscreen] Backend URL set to:', wsUrl);
    // Close any existing connection so next audio triggers reconnect to new URL
    if (ws && ws.readyState === WebSocket.OPEN) {
      try { ws.close(1000, 'backend-url-changed'); } catch (_) {}
    }
  }
}

function connectWS() {
  if (ws && ws.readyState === WebSocket.OPEN) return Promise.resolve();
  if (connecting) return Promise.resolve();
  connecting = true;
  shouldBeConnected = true;

  return new Promise((resolve, reject) => {
    console.log('[Offscreen] Connecting to', wsUrl);

    // Track if we've already settled the promise — so we don't double-resolve/reject
    let settled = false;
    const safeResolve = (val) => { if (!settled) { settled = true; resolve(val); } };
    const safeReject = (err) => { if (!settled) { settled = true; reject(err); } };

    let socket;
    try {
      socket = new WebSocket(wsUrl);
    } catch (e) {
      connecting = false;
      safeReject(new Error('Invalid backend URL: ' + wsUrl));
      return;
    }
    ws = socket;
    ws.binaryType = 'arraybuffer';

    ws.onopen = () => {
      connecting = false;
      console.log('[Offscreen] Connected');
      // Always send config with current state (languages + speakers + license)
      const cfg = { type: 'config' };
      if (meetingLanguages && meetingLanguages.length > 0) cfg.codes = meetingLanguages;
      if (speakerLanguages && Object.keys(speakerLanguages).length > 0) cfg.speakers = speakerLanguages;
      if (licenseKey) cfg.license_key = licenseKey;
      if (cfg.codes || cfg.speakers || cfg.license_key) {
        ws.send(JSON.stringify(cfg));
        console.log('[Offscreen] Sent config:', cfg);
      }
      chrome.runtime.sendMessage({ type: 'ws-status', status: 'connected' }).catch(() => {});
      safeResolve();
    };

    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        if (data.text) {
          console.log('[Offscreen] Result:', data.text);
        }
        chrome.runtime.sendMessage({ type: 'transcription', data }).catch(() => {});
      } catch (e) {
        console.error('[Offscreen] Parse error:', e);
      }
    };

    ws.onclose = (evt) => {
      connecting = false;
      ws = null;
      console.log('[Offscreen] Disconnected:', evt.code);
      // If we never connected successfully (promise still pending) → reject
      if (!settled) {
        safeReject(new Error('Cannot connect to backend at ' + wsUrl));
        chrome.runtime.sendMessage({ type: 'ws-status', status: 'error' }).catch(() => {});
        return;
      }
      // Already had a successful connection — handle reconnect or final disconnect
      if (shouldBeConnected && evt.code !== 1000) {
        console.log('[Offscreen] Auto-reconnecting in 1s...');
        setTimeout(() => {
          if (shouldBeConnected) connectWS().catch(() => {});
        }, 1000);
      } else {
        chrome.runtime.sendMessage({ type: 'ws-status', status: 'disconnected', code: evt.code }).catch(() => {});
      }
    };

    ws.onerror = (ev) => {
      connecting = false;
      console.error('[Offscreen] Connection error to', wsUrl, ev);
      // If initial connection failed, reject so content.js gets the error
      if (!settled) {
        safeReject(new Error('Cannot connect to backend at ' + wsUrl));
        chrome.runtime.sendMessage({ type: 'ws-status', status: 'error' }).catch(() => {});
      }
      // If already connected, let onclose handle cleanup + reconnect
    };

    setTimeout(() => {
      if (!settled && ws && ws.readyState !== WebSocket.OPEN) {
        try { ws.close(); } catch (_) {}
        safeReject(new Error('Backend did not respond at ' + wsUrl + ' within 5s'));
        chrome.runtime.sendMessage({ type: 'ws-status', status: 'error' }).catch(() => {});
      }
    }, 5000);
  });
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === 'connect-ws') {
    if (msg.backendUrl) setBackendUrl(msg.backendUrl);
    if (msg.codes !== undefined) meetingLanguages = msg.codes;
    if (msg.speakers !== undefined) speakerLanguages = msg.speakers || {};
    if (msg.licenseKey !== undefined) licenseKey = msg.licenseKey || '';
    connectWS()
      .then(() => sendResponse({ ok: true }))
      .catch((e) => sendResponse({ ok: false, error: e.message }));
    return true;
  }

  if (msg.type === 'set-backend-url') {
    setBackendUrl(msg.url);
  }

  if (msg.type === 'set-license-key') {
    licenseKey = msg.key || '';
    console.log('[Offscreen] License key updated');
    // If currently connected, send new license to backend
    if (ws && ws.readyState === WebSocket.OPEN && licenseKey) {
      ws.send(JSON.stringify({ type: 'config', license_key: licenseKey }));
    }
  }

  if (msg.type === 'audio-data') {
    if (ws && ws.readyState === WebSocket.OPEN) {
      const binary = atob(msg.base64);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      ws.send(bytes.buffer);
      console.log('[Offscreen] Sent', bytes.length, 'bytes');
    } else if (shouldBeConnected) {
      // Only reconnect if the user is actively recording
      console.warn('[Offscreen] WS not open while recording, reconnecting...');
      connectWS().catch(() => {});
    }
    // else: user stopped recording — drop stray audio silently
  }

  if (msg.type === 'disconnect-ws') {
    shouldBeConnected = false;
    if (ws) { ws.close(1000); ws = null; }
  }

  if (msg.type === 'set-languages') {
    meetingLanguages = Array.isArray(msg.codes) ? msg.codes : null;
    console.log('[Offscreen] Meeting languages set to:', meetingLanguages);
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'config', codes: meetingLanguages, speakers: speakerLanguages }));
    }
  }

  if (msg.type === 'set-speakers') {
    speakerLanguages = (msg.speakers && typeof msg.speakers === 'object') ? msg.speakers : {};
    console.log('[Offscreen] Speaker overrides set to:', speakerLanguages);
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'config', codes: meetingLanguages, speakers: speakerLanguages }));
    }
  }
});

console.log('[Offscreen] Ready');
