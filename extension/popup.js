// FreeMeet popup — configure backend URL + test connectivity + license key
const DEFAULT_LOCAL = 'ws://localhost:8000';

const statusEl       = document.getElementById('status');
const urlInput       = document.getElementById('backend-url');
const testBtn        = document.getElementById('test-btn');
const saveBtn        = document.getElementById('save-btn');
const resetBtn       = document.getElementById('reset-btn');
const tabs           = document.querySelectorAll('.mode-tab');
const licenseInput   = document.getElementById('license-key');
const verifyLicBtn   = document.getElementById('verify-license-btn');
const licenseStatus  = document.getElementById('license-status');
const getProLink     = document.getElementById('get-pro-link');

let currentMode = 'local';

// ── Helpers ────────────────────────────────────────────────
function wsToHttp(wsUrl) {
  if (wsUrl.startsWith('wss://')) return wsUrl.replace(/^wss:\/\//, 'https://');
  if (wsUrl.startsWith('ws://')) return wsUrl.replace(/^ws:\/\//, 'http://');
  return wsUrl;
}

function setStatus(text, kind) {
  statusEl.textContent = text;
  statusEl.className = 'card ' + (kind || '');
}

function detectModeFromUrl(url) {
  return (url && url.startsWith('wss://')) ? 'cloud' : 'local';
}

function activateTab(mode) {
  currentMode = mode;
  tabs.forEach((t) => {
    t.classList.toggle('active', t.dataset.mode === mode);
  });
}

// ── Load stored URL + license key ──────────────────────────
chrome.storage.local.get(['backendUrl', 'licenseKey'], (result) => {
  const url = result.backendUrl || DEFAULT_LOCAL;
  urlInput.value = url;
  activateTab(detectModeFromUrl(url));
  checkBackend(url);
  if (result.licenseKey) {
    licenseInput.value = result.licenseKey;
  }
});

// ── License key auto-save on input ─────────────────────────
licenseInput.addEventListener('change', () => {
  const key = licenseInput.value.trim().toUpperCase();
  licenseInput.value = key;
  chrome.storage.local.set({ licenseKey: key }, () => {
    chrome.runtime.sendMessage({ type: 'license-key-changed', key }).catch(() => {});
  });
});

// ── Verify license button ──────────────────────────────────
verifyLicBtn.addEventListener('click', () => {
  const key = licenseInput.value.trim().toUpperCase();
  const url = urlInput.value.trim();
  if (!key) {
    showLicenseStatus('Enter a license key first', 'err');
    return;
  }
  if (!url) {
    showLicenseStatus('Configure backend URL first', 'err');
    return;
  }
  showLicenseStatus('Verifying…', '');
  const httpUrl = wsToHttp(url) + '/license/verify?key=' + encodeURIComponent(key);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);

  fetch(httpUrl, { signal: controller.signal })
    .then((r) => r.json())
    .then((d) => {
      clearTimeout(timer);
      if (d.valid) {
        showLicenseStatus('✓ License is valid', 'ok');
        // Persist the verified key
        chrome.storage.local.set({ licenseKey: key });
        chrome.runtime.sendMessage({ type: 'license-key-changed', key }).catch(() => {});
      } else {
        showLicenseStatus('✗ ' + (d.reason || 'Invalid license'), 'err');
      }
    })
    .catch(() => {
      clearTimeout(timer);
      showLicenseStatus('Could not reach backend to verify', 'err');
    });
});

// ── "Get a license" link → triggers Stripe Checkout via backend ──
getProLink.addEventListener('click', (e) => {
  e.preventDefault();
  const url = urlInput.value.trim();
  if (!url) {
    showLicenseStatus('Configure a cloud backend URL first', 'err');
    return;
  }
  const httpUrl = wsToHttp(url) + '/billing/checkout';
  fetch(httpUrl, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
    .then((r) => r.ok ? r.json() : r.json().then(j => Promise.reject(j)))
    .then((d) => {
      if (d.url) {
        chrome.tabs.create({ url: d.url });
      } else {
        showLicenseStatus('Backend did not return a checkout URL', 'err');
      }
    })
    .catch((err) => {
      const msg = (err && err.detail) ? err.detail : 'Stripe is not configured on this backend';
      showLicenseStatus(msg, 'err');
    });
});

function showLicenseStatus(text, kind) {
  licenseStatus.textContent = text;
  licenseStatus.className = 'card ' + (kind || '');
  licenseStatus.style.display = 'block';
}

// ── Tab switching prefills URL ─────────────────────────────
tabs.forEach((t) => {
  t.addEventListener('click', () => {
    const mode = t.dataset.mode;
    activateTab(mode);
    if (mode === 'local' && !urlInput.value.startsWith('ws://localhost')) {
      urlInput.value = DEFAULT_LOCAL;
    } else if (mode === 'cloud' && !urlInput.value.startsWith('wss://')) {
      urlInput.value = 'wss://';
    }
    urlInput.focus();
  });
});

// ── Test button ────────────────────────────────────────────
testBtn.addEventListener('click', () => {
  const url = urlInput.value.trim();
  if (!url) { setStatus('Please enter a URL', 'err'); return; }
  setStatus('Testing connection…', '');
  checkBackend(url);
});

// ── Save button ────────────────────────────────────────────
saveBtn.addEventListener('click', () => {
  const url = urlInput.value.trim().replace(/\/$/, ''); // strip trailing slash
  if (!url || (!url.startsWith('ws://') && !url.startsWith('wss://'))) {
    setStatus('URL must start with ws:// or wss://', 'err');
    return;
  }
  chrome.storage.local.set({ backendUrl: url }, () => {
    setStatus('Saved! Refresh any Google Meet tab to apply.', 'ok');
    // Tell offscreen + background to reload URL
    chrome.runtime.sendMessage({ type: 'backend-url-changed', url }).catch(() => {});
  });
});

// ── Reset button ───────────────────────────────────────────
resetBtn.addEventListener('click', () => {
  urlInput.value = DEFAULT_LOCAL;
  activateTab('local');
  chrome.storage.local.set({ backendUrl: DEFAULT_LOCAL }, () => {
    setStatus('Reset to local backend.', 'ok');
    chrome.runtime.sendMessage({ type: 'backend-url-changed', url: DEFAULT_LOCAL }).catch(() => {});
    checkBackend(DEFAULT_LOCAL);
  });
});

// ── Health check via corresponding http(s) URL ─────────────
function checkBackend(wsUrl) {
  const httpUrl = wsToHttp(wsUrl) + '/health';
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);

  fetch(httpUrl, { signal: controller.signal })
    .then((r) => r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)))
    .then((d) => {
      clearTimeout(timer);
      const gpu = d.gpu ? ` · GPU: ${d.gpu}` : ' · CPU';
      setStatus(`✓ Running — ${d.model}${gpu}`, 'ok');
    })
    .catch((e) => {
      clearTimeout(timer);
      if (wsUrl.startsWith('ws://localhost')) {
        setStatus('Backend offline. Run start.bat or ./start.sh', 'err');
      } else {
        setStatus('Cannot reach backend. Check URL + deployment.', 'err');
      }
    });
}
