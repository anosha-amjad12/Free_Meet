/**
 * Background service worker — creates offscreen document, relays messages.
 */
console.log('[BG] Service worker loaded');

const DEFAULT_BACKEND_URL = 'ws://localhost:8000';
let creatingOffscreen = null;
let storedLanguages = null;       // array of language codes, or null for all
let storedSpeakers = {};          // { speakerId: languageCode } per-speaker overrides
let storedBackendUrl = DEFAULT_BACKEND_URL;
let storedLicenseKey = '';        // FM-XXXX-XXXX-XXXX (empty if not set)

// Load URL + license from storage at service worker startup
chrome.storage.local.get(['backendUrl', 'licenseKey'], (result) => {
  if (result.backendUrl) {
    storedBackendUrl = result.backendUrl;
    console.log('[BG] Loaded backend URL from storage:', storedBackendUrl);
  }
  if (result.licenseKey) {
    storedLicenseKey = result.licenseKey;
    console.log('[BG] Loaded license key from storage');
  }
});

// Watch for URL or license changes from popup + forward to offscreen
chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== 'local') return;
  if (changes.backendUrl) {
    storedBackendUrl = changes.backendUrl.newValue || DEFAULT_BACKEND_URL;
    console.log('[BG] Backend URL changed to:', storedBackendUrl);
    chrome.runtime.sendMessage({ type: 'set-backend-url', url: storedBackendUrl }).catch(() => {});
  }
  if (changes.licenseKey) {
    storedLicenseKey = changes.licenseKey.newValue || '';
    console.log('[BG] License key changed');
    chrome.runtime.sendMessage({ type: 'set-license-key', key: storedLicenseKey }).catch(() => {});
  }
});

async function ensureOffscreen() {
  if (await chrome.offscreen.hasDocument()) return;
  if (creatingOffscreen) { await creatingOffscreen; return; }

  creatingOffscreen = chrome.offscreen.createDocument({
    url: 'offscreen.html',
    reasons: ['WEB_RTC'],
    justification: 'WebSocket connection to local transcription backend'
  });
  await creatingOffscreen;
  creatingOffscreen = null;
  console.log('[BG] Offscreen document created');
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  // Content script asks to connect WebSocket
  if (msg.type === 'connect-ws' && sender.tab) {
    ensureOffscreen().then(() => {
      chrome.runtime.sendMessage({
        type: 'connect-ws',
        backendUrl: storedBackendUrl,
        codes: storedLanguages,
        speakers: storedSpeakers,
        licenseKey: storedLicenseKey,
      }, (resp) => {
        sendResponse(resp);
      });
    }).catch((e) => {
      sendResponse({ ok: false, error: e.message });
    });
    return true;
  }

  // Popup sets license key — store AND forward to offscreen
  if (msg.type === 'license-key-changed') {
    storedLicenseKey = msg.key || '';
    console.log('[BG] License key updated from popup');
    chrome.runtime.sendMessage({ type: 'set-license-key', key: storedLicenseKey }).catch(() => {});
    return false;
  }

  // Content script sends audio → forward to offscreen
  if (msg.type === 'audio-data' && sender.tab) {
    chrome.runtime.sendMessage({ type: 'audio-data', base64: msg.base64 }).catch(() => {});
    return false;
  }

  // Offscreen sends transcription/status → forward to all Meet tabs
  if (msg.type === 'transcription' || msg.type === 'ws-status') {
    if (!sender.tab) {
      chrome.tabs.query({ url: 'https://meet.google.com/*' }, (tabs) => {
        for (const tab of tabs) {
          chrome.tabs.sendMessage(tab.id, msg).catch(() => {});
        }
      });
    }
    return false;
  }

  // Content script asks to disconnect
  if (msg.type === 'disconnect-ws' && sender.tab) {
    chrome.runtime.sendMessage({ type: 'disconnect-ws' }).catch(() => {});
    return false;
  }

  // Content script sets array of meeting languages — store AND forward
  if (msg.type === 'set-languages' && sender.tab) {
    storedLanguages = Array.isArray(msg.codes) ? msg.codes : null;
    console.log('[BG] Languages stored:', storedLanguages);
    chrome.runtime.sendMessage({ type: 'set-languages', codes: storedLanguages }).catch(() => {});
    return false;
  }

  // Content script sets per-speaker language overrides — store AND forward
  if (msg.type === 'set-speakers' && sender.tab) {
    storedSpeakers = (msg.speakers && typeof msg.speakers === 'object') ? msg.speakers : {};
    console.log('[BG] Speaker overrides stored:', storedSpeakers);
    chrome.runtime.sendMessage({ type: 'set-speakers', speakers: storedSpeakers }).catch(() => {});
    return false;
  }
});
