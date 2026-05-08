/**
 * FreeMeet Transcriber — Content Script
 * UI only: toggle button, sidebar, caption display.
 * Audio capture is handled by offscreen.js (tab audio).
 */
(function () {
  'use strict';

  const CHUNK_MS = 4000;

  let audioStream = null;
  let mediaRecorder = null;
  let isRecording = false;
  let sidebarVisible = false;
  let sidebarHost = null;
  let shadowRoot = null;
  let toggleBtn = null;

  // Transcript history (cleared per meeting, exportable)
  const transcriptEntries = [];
  const sessionStartTime = Date.now();

  console.log('[FM] 1. Extension loaded on', location.href);

  /* ── DETECT GOOGLE MEET ──────────────────────────────────────── */
  function detectMeeting() {
    if (/\/[a-z]{3}-[a-z]{4}-[a-z]{3}/i.test(location.pathname)) return true;
    if (document.querySelector('[data-meeting-code]')) return true;
    if (document.querySelector('[data-unresolved-meeting-id]')) return true;
    return false;
  }

  if (detectMeeting()) {
    console.log('[FM] 2. Google Meet detected immediately');
    onMeetingFound();
  } else {
    const iv = setInterval(() => {
      if (detectMeeting()) {
        clearInterval(iv);
        console.log('[FM] 2. Google Meet detected (polling)');
        onMeetingFound();
      }
    }, 2000);
  }

  function onMeetingFound() {
    injectToggleButton();
  }

  /* ── FLOATING TOGGLE BUTTON ────────────────────────────────────── */
  function injectToggleButton() {
    if (toggleBtn) return;

    toggleBtn = document.createElement('div');
    toggleBtn.id = 'freemeet-toggle';
    toggleBtn.title = 'FreeMeet Transcriber';
    toggleBtn.innerHTML = `
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
        <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
        <line x1="12" y1="19" x2="12" y2="23"/>
        <line x1="8" y1="23" x2="16" y2="23"/>
      </svg>
    `;
    toggleBtn.style.cssText = `
      position: fixed; bottom: 24px; right: 24px; width: 52px; height: 52px;
      border-radius: 50%; background: #1a73e8; color: #fff;
      display: flex; align-items: center; justify-content: center;
      cursor: pointer; z-index: 2147483647;
      box-shadow: 0 4px 12px rgba(0,0,0,0.3);
      transition: background 0.2s, transform 0.2s; user-select: none;
    `;
    toggleBtn.addEventListener('mouseenter', () => { toggleBtn.style.transform = 'scale(1.1)'; });
    toggleBtn.addEventListener('mouseleave', () => { toggleBtn.style.transform = 'scale(1)'; });
    toggleBtn.addEventListener('click', () => {
      sidebarVisible ? hideSidebar() : showSidebar();
    });

    document.body.appendChild(toggleBtn);
    console.log('[FM] 3. Toggle button injected');
  }

  function updateToggleState() {
    if (!toggleBtn) return;
    toggleBtn.style.background = isRecording ? '#ea4335' : '#1a73e8';
    toggleBtn.title = isRecording ? 'Stop transcription' : 'Start FreeMeet Transcriber';
  }

  /* ── SIDEBAR ─────────────────────────────────────────────────── */
  function showSidebar() {
    if (sidebarVisible) return;
    sidebarVisible = true;

    sidebarHost = document.createElement('div');
    sidebarHost.id = 'freemeet-host';
    sidebarHost.style.cssText = 'position:fixed;top:0;right:0;width:400px;height:100vh;z-index:2147483646;';
    document.body.appendChild(sidebarHost);

    shadowRoot = sidebarHost.attachShadow({ mode: 'open' });
    shadowRoot.innerHTML = `
      <style>
        * { margin:0; padding:0; box-sizing:border-box; }
        :host { all:initial; display:block; width:100%; height:100%; }
        .sidebar { width:100%; height:100%; display:flex; flex-direction:column;
          background:#fff; font-family:system-ui,sans-serif;
          box-shadow:-4px 0 12px rgba(0,0,0,.3); color:#333; }
        .hdr { display:flex; align-items:center; justify-content:space-between;
          padding:12px 16px; background:#1a73e8; color:#fff; }
        .title { font-size:16px; font-weight:600; }
        .hdr-btns { display:flex; gap:8px; }
        .hdr-btn { background:none; border:none; color:#fff; font-size:20px; cursor:pointer;
          width:32px; height:32px; display:flex; align-items:center; justify-content:center;
          border-radius:4px; transition:background 0.15s; }
        .hdr-btn:hover { background:rgba(255,255,255,0.2); }
        .lang-row { display:flex; align-items:center; justify-content:space-between;
          gap:8px; padding:8px 16px; background:#e8f0fe; border-bottom:1px solid #ddd; }
        .lang-summary { font-size:12px; color:#1a73e8; font-weight:600; flex:1; }
        .lang-edit-btn { padding:4px 10px; border:1px solid #1a73e8; border-radius:4px;
          background:#1a73e8; color:#fff; font-size:11px; cursor:pointer;
          font-weight:600; }
        .lang-edit-btn:hover { background:#1557b0; }
        .lang-panel { display:none; padding:12px 16px; background:#f8f9fa;
          border-bottom:1px solid #ddd; max-height:240px; overflow-y:auto; }
        .lang-panel.open { display:block; }
        .lang-panel-title { font-size:12px; font-weight:600; color:#333;
          margin-bottom:8px; }
        .lang-panel-hint { font-size:11px; color:#666; margin-bottom:10px;
          line-height:1.4; }
        .lang-grid { display:grid; grid-template-columns:1fr 1fr; gap:4px 10px; }
        .lang-check { display:flex; align-items:center; gap:6px; font-size:12px;
          color:#333; cursor:pointer; padding:3px; border-radius:3px; }
        .lang-check:hover { background:#e8f0fe; }
        .lang-check input { cursor:pointer; }
        .lang-actions { display:flex; gap:8px; margin-top:10px; }
        .lang-action-btn { flex:1; padding:5px 10px; border:1px solid #ccc;
          border-radius:4px; background:#fff; color:#333; font-size:11px;
          cursor:pointer; }
        .lang-action-btn.primary { background:#1a73e8; color:#fff; border-color:#1a73e8; }
        .lang-action-btn:hover { opacity:0.85; }
        .status { padding:8px 16px; background:#f0f0f0; font-size:13px; color:#555; border-bottom:1px solid #ddd; }
        .captions { flex:1; overflow-y:auto; padding:12px 16px; }
        .cap { margin-bottom:10px; padding:8px 12px; border-left:3px solid #1a73e8;
          background:#f8f9fa; border-radius:0 6px 6px 0; }
        .cap-meta { font-size:11px; color:#999; margin-bottom:4px; display:flex;
          align-items:center; gap:6px; flex-wrap:wrap; }
        .cap-text { font-size:15px; font-weight:700; color:#202124; line-height:1.4; }
        .cap-original { font-size:12px; color:#777; margin-top:2px; font-style:italic; }
        .empty { padding:40px 16px; text-align:center; color:#999; font-size:14px; }
        .speaker-pill { display:inline-flex; align-items:center; gap:4px;
          padding:2px 8px; border-radius:10px; font-size:11px; font-weight:600;
          color:#fff; cursor:pointer; user-select:none; }
        .speaker-pill:hover { opacity:0.85; }
        .overlap-badge { display:inline-block; padding:2px 6px; border-radius:4px;
          background:#fff3cd; color:#856404; font-size:10px; font-weight:600; }
        .cap.overlap { border-left-color:#ffc107; background:#fffbf0; }
        .speaker-dialog { position:fixed; top:50%; right:20px; transform:translateY(-50%);
          background:#fff; border:1px solid #ccc; border-radius:8px; padding:16px;
          box-shadow:0 4px 20px rgba(0,0,0,0.2); z-index:2147483647; width:280px; }
        .speaker-dialog h3 { font-size:14px; margin-bottom:10px; color:#1a73e8; }
        .speaker-dialog label { display:block; font-size:12px; color:#555;
          margin-top:8px; margin-bottom:3px; font-weight:600; }
        .speaker-dialog input, .speaker-dialog select { width:100%; padding:6px 8px;
          border:1px solid #ccc; border-radius:4px; font-size:13px; }
        .speaker-dialog .dialog-actions { display:flex; gap:8px; margin-top:12px; }
        .speaker-dialog button { padding:6px 12px; border:1px solid #ccc;
          border-radius:4px; cursor:pointer; font-size:12px; }
        .speaker-dialog button.primary { background:#1a73e8; color:#fff; border-color:#1a73e8; }
        .export-menu { position:absolute; top:52px; right:48px; background:#fff;
          border:1px solid #ccc; border-radius:6px; box-shadow:0 4px 12px rgba(0,0,0,0.15);
          z-index:2147483647; min-width:160px; overflow:hidden; }
        .export-menu button { display:block; width:100%; padding:10px 14px; border:none;
          background:#fff; text-align:left; cursor:pointer; font-size:13px; color:#333;
          border-bottom:1px solid #eee; }
        .export-menu button:last-child { border-bottom:none; }
        .export-menu button:hover { background:#f0f0f0; }
        .export-menu button.danger { color:#ea4335; }
        .backend-error { margin:12px 16px; padding:14px; background:#fef2f2;
          border:1px solid #fca5a5; border-radius:8px; color:#7f1d1d; }
        .backend-error h4 { font-size:13px; margin-bottom:8px; color:#991b1b; }
        .backend-error p { font-size:12px; line-height:1.5; margin-bottom:8px; }
        .backend-error code { background:#fee2e2; padding:2px 6px; border-radius:3px;
          font-family:Consolas,monospace; font-size:11px; color:#7f1d1d; }
        .backend-error button { margin-top:8px; padding:6px 12px; background:#1a73e8;
          color:#fff; border:none; border-radius:4px; cursor:pointer; font-size:12px;
          font-weight:600; }
        .backend-error button:hover { background:#1557b0; }
        .consent-overlay { position:fixed; inset:0; background:rgba(0,0,0,0.6);
          z-index:2147483647; display:flex; align-items:center; justify-content:center; }
        .consent-box { background:#fff; border-radius:12px; padding:24px;
          max-width:440px; width:90%; color:#202124; font-family:system-ui,sans-serif;
          box-shadow:0 8px 40px rgba(0,0,0,0.3); }
        .consent-box h2 { font-size:18px; color:#1a73e8; margin-bottom:10px; }
        .consent-box p { font-size:13px; line-height:1.6; color:#444; margin-bottom:10px; }
        .consent-box .consent-check { display:flex; align-items:flex-start; gap:8px;
          margin:14px 0; font-size:12px; color:#555; line-height:1.5; cursor:pointer; }
        .consent-box .consent-check input { margin-top:3px; cursor:pointer; }
        .consent-box .consent-actions { display:flex; gap:10px; justify-content:flex-end;
          margin-top:16px; }
        .consent-box button { padding:8px 16px; border-radius:6px; font-size:13px;
          cursor:pointer; font-weight:600; border:1px solid #ccc; background:#fff; color:#333; }
        .consent-box button.primary { background:#1a73e8; color:#fff; border-color:#1a73e8; }
        .consent-box button.primary:disabled { background:#b4d3fa; cursor:not-allowed; }
      </style>
      <div class="sidebar">
        <div class="hdr">
          <span class="title">FreeMeet Transcriber</span>
          <div class="hdr-btns">
            <button class="hdr-btn" id="export-btn" title="Export transcript">&#x2913;</button>
            <button class="hdr-btn" id="rec-btn" title="Start recording">&#9679;</button>
            <button class="hdr-btn" id="close-btn" title="Close sidebar">&times;</button>
          </div>
        </div>
        <div class="lang-row">
          <span class="lang-summary" id="lang-summary">Meeting languages: All 14</span>
          <button class="lang-edit-btn" id="lang-edit-btn">Configure</button>
        </div>
        <div class="lang-panel" id="lang-panel">
          <div class="lang-panel-title">Which languages will be spoken in this meeting?</div>
          <div class="lang-panel-hint">Select 2-4 languages for best accuracy. Fewer choices = more accurate detection.</div>
          <div class="lang-grid" id="lang-grid"></div>
          <div class="lang-actions">
            <button class="lang-action-btn" id="lang-none-btn">Clear all</button>
            <button class="lang-action-btn" id="lang-all-btn">Select all</button>
            <button class="lang-action-btn primary" id="lang-done-btn">Done</button>
          </div>
        </div>
        <div class="status" id="status">Ready — press record to start</div>
        <div class="captions" id="captions">
          <div class="empty" id="empty">Press the record button to start transcribing</div>
        </div>
      </div>
    `;

    shadowRoot.getElementById('close-btn').addEventListener('click', hideSidebar);
    shadowRoot.getElementById('rec-btn').addEventListener('click', toggleRecording);
    shadowRoot.getElementById('export-btn').addEventListener('click', (e) => {
      e.stopPropagation();
      toggleExportMenu();
    });

    // ── Language multi-select: pre-meeting language setup ──
    const ALL_LANGS = [
      { code: 'en', name: 'English' },
      { code: 'fr', name: 'French' },
      { code: 'es', name: 'Spanish' },
      { code: 'pt', name: 'Portuguese' },
      { code: 'de', name: 'German' },
      { code: 'ru', name: 'Russian' },
      { code: 'tr', name: 'Turkish' },
      { code: 'ja', name: 'Japanese' },
      { code: 'ko', name: 'Korean' },
      { code: 'zh', name: 'Chinese' },
      { code: 'ar', name: 'Arabic' },
      { code: 'hi', name: 'Hindi' },
      { code: 'ur', name: 'Urdu' },
      { code: 'bn', name: 'Bengali' },
      { code: 'pa', name: 'Punjabi' },
    ];

    // Load saved selection from storage or default to all
    let selectedLangs = new Set();
    try {
      const saved = localStorage.getItem('freemeet-langs');
      if (saved) {
        const arr = JSON.parse(saved);
        if (Array.isArray(arr) && arr.length > 0) {
          selectedLangs = new Set(arr);
        }
      }
    } catch (_) {}
    if (selectedLangs.size === 0) {
      selectedLangs = new Set(ALL_LANGS.map((l) => l.code));
    }

    const grid = shadowRoot.getElementById('lang-grid');
    const summary = shadowRoot.getElementById('lang-summary');
    const panel = shadowRoot.getElementById('lang-panel');
    const editBtn = shadowRoot.getElementById('lang-edit-btn');

    // Render checkboxes
    function renderCheckboxes() {
      grid.innerHTML = '';
      for (const lang of ALL_LANGS) {
        const id = 'cb-' + lang.code;
        const label = document.createElement('label');
        label.className = 'lang-check';
        label.innerHTML = `
          <input type="checkbox" id="${id}" data-code="${lang.code}"
            ${selectedLangs.has(lang.code) ? 'checked' : ''}/>
          <span>${lang.name}</span>
        `;
        grid.appendChild(label);
      }
      grid.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
        cb.addEventListener('change', () => {
          const code = cb.dataset.code;
          if (cb.checked) selectedLangs.add(code);
          else selectedLangs.delete(code);
        });
      });
    }

    function updateSummary() {
      const count = selectedLangs.size;
      if (count === 0) {
        summary.textContent = 'No languages selected (warning: nothing will transcribe)';
        summary.style.color = '#ea4335';
      } else if (count === ALL_LANGS.length) {
        summary.textContent = 'Meeting languages: All ' + count + ' (less accurate)';
        summary.style.color = '#1a73e8';
      } else if (count <= 4) {
        const names = ALL_LANGS.filter((l) => selectedLangs.has(l.code))
          .map((l) => l.name).join(', ');
        summary.textContent = 'Meeting languages: ' + names;
        summary.style.color = '#1a73e8';
      } else {
        summary.textContent = 'Meeting languages: ' + count + ' selected';
        summary.style.color = '#1a73e8';
      }
    }

    function saveAndSend() {
      try {
        localStorage.setItem('freemeet-langs', JSON.stringify([...selectedLangs]));
      } catch (_) {}
      const codes = [...selectedLangs];
      console.log('[FM] Languages set to:', codes);
      chrome.runtime.sendMessage({ type: 'set-languages', codes }).catch(() => {});
      updateSummary();
    }

    renderCheckboxes();
    updateSummary();

    // Edit button toggles panel
    editBtn.addEventListener('click', () => {
      panel.classList.toggle('open');
      editBtn.textContent = panel.classList.contains('open') ? 'Close' : 'Configure';
    });

    // Clear / Select all / Done buttons
    shadowRoot.getElementById('lang-none-btn').addEventListener('click', () => {
      selectedLangs.clear();
      renderCheckboxes();
      updateSummary();
    });
    shadowRoot.getElementById('lang-all-btn').addEventListener('click', () => {
      selectedLangs = new Set(ALL_LANGS.map((l) => l.code));
      renderCheckboxes();
      updateSummary();
    });
    shadowRoot.getElementById('lang-done-btn').addEventListener('click', () => {
      saveAndSend();
      panel.classList.remove('open');
      editBtn.textContent = 'Configure';
    });

    // Send initial selection to backend
    saveAndSend();

    console.log('[FM] 4. Sidebar shown');
    updateToggleState();
  }

  function hideSidebar() {
    if (!sidebarVisible) return;
    if (isRecording) stopRecording();
    if (sidebarHost) { sidebarHost.remove(); sidebarHost = null; }
    shadowRoot = null;
    sidebarVisible = false;
    updateToggleState();
  }

  /* ── RECORDING TOGGLE ──────────────────────────────────────────── */
  async function toggleRecording() {
    try { chrome.runtime.getURL(''); } catch (_) {
      setStatus('Extension updated — please refresh this page (F5)');
      return;
    }

    if (isRecording) {
      stopRecording();
    } else {
      await startRecording();
    }
  }

  // Track the currently-pending connection attempt so we can cancel it on stop
  let pendingConnectionCancel = null;

  // Wait for ws-status: 'connected' (or 'error') from offscreen after sending connect-ws.
  // Times out at 8s to catch hang scenarios.
  function waitForBackendConnection() {
    return new Promise((resolve, reject) => {
      let settled = false;
      const finish = (err) => {
        if (settled) return;
        settled = true;
        chrome.runtime.onMessage.removeListener(listener);
        clearTimeout(timer);
        pendingConnectionCancel = null;
        if (err) reject(err); else resolve();
      };
      const listener = (msg) => {
        if (msg?.type === 'ws-status') {
          if (msg.status === 'connected') finish();
          else if (msg.status === 'error' || msg.status === 'disconnected') {
            finish(new Error(msg.error || 'Cannot connect to backend'));
          }
        }
      };
      chrome.runtime.onMessage.addListener(listener);
      const timer = setTimeout(() => finish(new Error('Backend not responding (timeout)')), 8000);

      // Expose a cancel function so stopRecording can abort a pending wait
      pendingConnectionCancel = () => finish(new Error('cancelled'));

      // Fire the request — don't await its callback, which is unreliable
      chrome.runtime.sendMessage({ type: 'connect-ws' }).catch(() => {
        // If messaging itself fails (service worker not ready), let timeout handle it
      });
    });
  }

  function needsConsent() {
    try {
      return localStorage.getItem('freemeet-consent-v1') !== 'accepted';
    } catch (_) {
      return true;
    }
  }

  function recordConsent() {
    try { localStorage.setItem('freemeet-consent-v1', 'accepted'); } catch (_) {}
  }

  function showConsentModal() {
    return new Promise((resolve) => {
      if (!shadowRoot) return resolve(false);

      const overlay = document.createElement('div');
      overlay.className = 'consent-overlay';
      overlay.innerHTML = `
        <div class="consent-box">
          <h2>\ud83d\udd12 Recording Consent</h2>
          <p>FreeMeet will transcribe audio from this meeting on your local computer. Before you start:</p>
          <p><b>Legal notice:</b> Recording conversations may require consent from all participants in your jurisdiction. Many regions (including most of the EU, and "two-party consent" US states like California, Washington, Pennsylvania) require you to inform and get consent from everyone being recorded.</p>
          <p><b>Privacy:</b> Audio is processed locally on your computer. Transcripts stay on your device unless you explicitly export or share them.</p>
          <label class="consent-check">
            <input type="checkbox" id="consent-check"/>
            <span>I confirm that I have the right to transcribe this meeting and will comply with applicable recording consent laws in my jurisdiction.</span>
          </label>
          <div class="consent-actions">
            <button id="consent-cancel">Cancel</button>
            <button id="consent-accept" class="primary" disabled>Start Transcribing</button>
          </div>
        </div>
      `;
      shadowRoot.appendChild(overlay);

      const checkbox = overlay.querySelector('#consent-check');
      const acceptBtn = overlay.querySelector('#consent-accept');
      const cancelBtn = overlay.querySelector('#consent-cancel');

      checkbox.addEventListener('change', () => {
        acceptBtn.disabled = !checkbox.checked;
      });
      cancelBtn.addEventListener('click', () => {
        overlay.remove();
        resolve(false);
      });
      acceptBtn.addEventListener('click', () => {
        if (!checkbox.checked) return;
        recordConsent();
        overlay.remove();
        resolve(true);
      });
    });
  }

  async function startRecording() {
    // Show consent modal on first use only
    if (needsConsent()) {
      const accepted = await showConsentModal();
      if (!accepted) {
        setStatus('Recording cancelled — consent required');
        return;
      }
    }

    try {
      setStatus('Requesting microphone...');
      console.log('[FM] 5. Requesting microphone...');
      audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      console.log('[FM] 6. Microphone granted');

      setStatus('Connecting to backend...');
      // Fire-and-wait-for-status: send connect-ws, then wait for ws-status event.
      // This avoids MV3 sendResponse callback issues when the service worker
      // terminates or the offscreen document isn't fully initialized.
      await waitForBackendConnection();
      console.log('[FM] 7. WebSocket connected');

      isRecording = true;
      const empty = shadowRoot?.getElementById('empty');
      if (empty) empty.style.display = 'none';
      setStatus('Recording — speak now');
      updateRecBtn(true);
      updateToggleState();

      // Start chunked recording
      function recordChunk() {
        if (!isRecording || !audioStream || !audioStream.active) return;

        const rec = new MediaRecorder(audioStream);
        const chunks = [];

        rec.ondataavailable = (e) => {
          if (e.data.size > 0) chunks.push(e.data);
        };

        rec.onstop = async () => {
          if (chunks.length === 0) { recordChunk(); return; }
          const blob = new Blob(chunks, { type: rec.mimeType || 'audio/webm' });
          if (blob.size > 100) {
            const buf = await blob.arrayBuffer();
            const bytes = new Uint8Array(buf);
            let binary = '';
            for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
            const base64 = btoa(binary);
            chrome.runtime.sendMessage({ type: 'audio-data', base64 }).catch(() => {});
          }
          recordChunk();
        };

        mediaRecorder = rec;
        rec.start();
        setTimeout(() => {
          if (rec.state === 'recording') rec.stop();
        }, CHUNK_MS);
      }

      recordChunk();
    } catch (e) {
      // If this was a user-initiated cancel (from stopRecording), don't show an error
      if (e.message === 'cancelled') return;

      console.error('[FM] ERROR:', e.message);
      isRecording = false;
      updateRecBtn(false);
      updateToggleState();

      // Detect "backend not running" scenario and show helpful error panel
      const msg = (e.message || '').toLowerCase();
      if (msg.includes('backend') || msg.includes('cannot connect') || msg.includes('not responding') || msg.includes('timeout')) {
        showBackendError();
      } else {
        setStatus('Error: ' + e.message);
      }
    }
  }

  function showBackendError() {
    const box = shadowRoot?.getElementById('captions');
    if (!box) return;
    setStatus('Backend not running');

    // Remove any existing error panel
    const existing = box.querySelector('.backend-error');
    if (existing) existing.remove();

    const panel = document.createElement('div');
    panel.className = 'backend-error';
    panel.innerHTML = `
      <h4>\u26a0\ufe0f Backend is not running</h4>
      <p>FreeMeet needs a local backend to transcribe audio. To start it:</p>
      <p><b>Windows:</b> Double-click <code>start.bat</code> in the FreeMeet folder.</p>
      <p><b>Mac / Linux:</b> Run <code>./start.sh</code> in a terminal.</p>
      <p>Wait 10-30 seconds for the Whisper model to load, then click "Check again".</p>
      <button id="backend-retry-btn">Check again</button>
    `;
    // Clear empty-state if present
    const empty = box.querySelector('.empty');
    if (empty) empty.style.display = 'none';
    box.insertBefore(panel, box.firstChild);

    panel.querySelector('#backend-retry-btn').addEventListener('click', async () => {
      panel.remove();
      setStatus('Checking backend...');
      // Give a moment then re-attempt recording
      await new Promise((r) => setTimeout(r, 500));
      toggleRecording();
    });
  }

  function stopRecording() {
    isRecording = false;
    // Cancel any in-flight "waiting for connection" so no late timeout fires
    if (pendingConnectionCancel) { try { pendingConnectionCancel(); } catch (_) {} }
    if (mediaRecorder?.state !== 'inactive') try { mediaRecorder.stop(); } catch (_) {}
    if (audioStream) { audioStream.getTracks().forEach(t => t.stop()); audioStream = null; }
    chrome.runtime.sendMessage({ type: 'disconnect-ws' }).catch(() => {});
    // Remove any lingering backend-error panel
    const err = shadowRoot?.querySelector('.backend-error');
    if (err) err.remove();
    setStatus('Stopped');
    updateRecBtn(false);
    updateToggleState();
    console.log('[FM] Recording stopped');
  }

  function updateRecBtn(recording) {
    const btn = shadowRoot?.getElementById('rec-btn');
    if (!btn) return;
    if (recording) {
      btn.innerHTML = '&#9632;';
      btn.title = 'Stop recording';
      btn.style.color = '#ff4444';
    } else {
      btn.innerHTML = '&#9679;';
      btn.title = 'Start recording';
      btn.style.color = '#fff';
    }
  }

  /* ── RECEIVE MESSAGES FROM BACKGROUND ──────────────────────── */
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === 'transcription') {
      const text = msg.data?.text || '';
      const originalText = msg.data?.original_text || '';
      const lang = msg.data?.language || '??';
      const langName = msg.data?.language_name || lang.toUpperCase();
      const badge = lang === 'en' ? 'English' : `${langName}\u2192EN`;
      const speakerId = msg.data?.speaker_id;
      const isOverlap = msg.data?.is_overlap || false;
      console.log(`[FM] Received: [${badge}] spk=${speakerId} overlap=${isOverlap} "${text}"`);
      if (text) displayCaption(badge, text, originalText, speakerId, isOverlap);
    }
    if (msg.type === 'ws-status' && msg.status === 'disconnected' && isRecording) {
      setStatus('Connection lost — reconnecting...');
      // Offscreen auto-reconnects, so just update status
      setTimeout(() => {
        if (isRecording) setStatus('Recording meeting audio — translations will appear below');
      }, 3000);
    }
    if (msg.type === 'ws-status' && msg.status === 'connected' && isRecording) {
      setStatus('Recording meeting audio — translations will appear below');
      // Remove any backend-error panel now that we're connected
      const err = shadowRoot?.querySelector('.backend-error');
      if (err) err.remove();
    }
    if (msg.type === 'ws-status' && msg.status === 'error') {
      showBackendError();
    }
  });

  /* ── SPEAKER PROFILES (localStorage) ──────────────────────────── */
  // Stored as: { "1": { name: "Ali", language: "ur" }, "2": {...} }
  function getSpeakerProfiles() {
    try {
      const s = localStorage.getItem('freemeet-speakers');
      return s ? JSON.parse(s) : {};
    } catch (_) { return {}; }
  }
  function saveSpeakerProfiles(profiles) {
    try {
      localStorage.setItem('freemeet-speakers', JSON.stringify(profiles));
    } catch (_) {}
    // Send updated speaker language overrides to backend
    const langMap = {};
    for (const [sid, p] of Object.entries(profiles)) {
      if (p.language) langMap[sid] = p.language;
    }
    chrome.runtime.sendMessage({ type: 'set-speakers', speakers: langMap }).catch(() => {});
  }

  const SPEAKER_COLORS = [
    '#1a73e8', '#ea4335', '#34a853', '#fbbc04', '#9334e6',
    '#ff6d00', '#00897b', '#d81b60', '#546e7a', '#7cb342',
  ];
  function colorForSpeaker(id) {
    return SPEAKER_COLORS[(id - 1) % SPEAKER_COLORS.length];
  }

  function openSpeakerDialog(speakerId) {
    if (!shadowRoot) return;
    const profiles = getSpeakerProfiles();
    const existing = profiles[String(speakerId)] || {};

    const dialog = document.createElement('div');
    dialog.className = 'speaker-dialog';
    dialog.innerHTML = `
      <h3>Tag Speaker ${speakerId}</h3>
      <label>Name</label>
      <input type="text" id="sp-name" placeholder="e.g. Ali" value="${esc(existing.name || '')}"/>
      <label>Language (for this speaker)</label>
      <select id="sp-lang">
        <option value="">(no override — use meeting languages)</option>
        <option value="en">English</option>
        <option value="fr">French</option>
        <option value="es">Spanish</option>
        <option value="pt">Portuguese</option>
        <option value="de">German</option>
        <option value="ru">Russian</option>
        <option value="tr">Turkish</option>
        <option value="ja">Japanese</option>
        <option value="ko">Korean</option>
        <option value="zh">Chinese</option>
        <option value="ar">Arabic</option>
        <option value="hi">Hindi</option>
        <option value="ur">Urdu</option>
        <option value="bn">Bengali</option>
        <option value="pa">Punjabi</option>
      </select>
      <div class="dialog-actions">
        <button id="sp-cancel">Cancel</button>
        <button id="sp-clear">Remove</button>
        <button id="sp-save" class="primary">Save</button>
      </div>
    `;
    shadowRoot.appendChild(dialog);
    const nameInput = dialog.querySelector('#sp-name');
    const langSelect = dialog.querySelector('#sp-lang');
    if (existing.language) langSelect.value = existing.language;

    const close = () => dialog.remove();
    dialog.querySelector('#sp-cancel').onclick = close;
    dialog.querySelector('#sp-clear').onclick = () => {
      const p = getSpeakerProfiles();
      delete p[String(speakerId)];
      saveSpeakerProfiles(p);
      refreshSpeakerLabels();
      close();
    };
    dialog.querySelector('#sp-save').onclick = () => {
      const p = getSpeakerProfiles();
      p[String(speakerId)] = {
        name: nameInput.value.trim() || null,
        language: langSelect.value || null,
      };
      saveSpeakerProfiles(p);
      refreshSpeakerLabels();
      close();
    };
  }

  function refreshSpeakerLabels() {
    // Update existing speaker pills in transcript after a profile change
    const profiles = getSpeakerProfiles();
    const pills = shadowRoot?.querySelectorAll('.speaker-pill[data-sid]') || [];
    pills.forEach((pill) => {
      const sid = pill.getAttribute('data-sid');
      const profile = profiles[sid];
      pill.textContent = profile?.name || `Speaker ${sid}`;
    });
  }

  /* ── TRANSCRIPT EXPORT ──────────────────────────────────────── */
  function toggleExportMenu() {
    if (!shadowRoot) return;
    const existing = shadowRoot.querySelector('.export-menu');
    if (existing) {
      existing.remove();
      return;
    }
    const menu = document.createElement('div');
    menu.className = 'export-menu';
    const count = transcriptEntries.length;
    menu.innerHTML = `
      <button data-action="txt">Export as TXT (${count})</button>
      <button data-action="srt">Export as SRT (${count})</button>
      <button data-action="json">Export as JSON (${count})</button>
      <button data-action="clear" class="danger">Clear transcript</button>
    `;
    shadowRoot.appendChild(menu);
    menu.addEventListener('click', (e) => {
      const action = e.target.dataset.action;
      if (!action) return;
      if (action === 'clear') {
        if (confirm('Clear all transcript entries? This cannot be undone.')) {
          transcriptEntries.length = 0;
          const captions = shadowRoot.getElementById('captions');
          if (captions) {
            captions.innerHTML = '<div class="empty">Press the record button to start transcribing</div>';
          }
        }
      } else {
        exportTranscript(action);
      }
      menu.remove();
    });
    // Close menu on outside click
    setTimeout(() => {
      const closer = (ev) => {
        if (!menu.contains(ev.composedPath ? ev.composedPath()[0] : ev.target)) {
          menu.remove();
          document.removeEventListener('click', closer);
        }
      };
      document.addEventListener('click', closer);
    }, 0);
  }

  function exportTranscript(format) {
    if (transcriptEntries.length === 0) {
      alert('No transcript to export. Start recording first.');
      return;
    }
    let content, mime, ext;
    const timestamp = new Date().toISOString().split('.')[0].replace(/[:T]/g, '-');

    if (format === 'txt') {
      content = transcriptEntries.map((e) => {
        const t = new Date(e.timestamp).toLocaleTimeString();
        const speaker = e.speakerName || (e.speakerId ? `Speaker ${e.speakerId}` : 'Unknown');
        const original = e.originalText ? `\n    Original: ${e.originalText}` : '';
        return `[${t}] ${speaker} (${e.language.toUpperCase()}): ${e.text}${original}`;
      }).join('\n\n');
      mime = 'text/plain';
      ext = 'txt';
    } else if (format === 'srt') {
      content = transcriptEntries.map((e, i) => {
        const start = e.timestamp - sessionStartTime;
        const end = (transcriptEntries[i + 1]?.timestamp || e.timestamp + 3000) - sessionStartTime;
        return `${i + 1}\n${formatSrtTime(start)} --> ${formatSrtTime(end)}\n${e.text}\n`;
      }).join('\n');
      mime = 'application/x-subrip';
      ext = 'srt';
    } else if (format === 'json') {
      content = JSON.stringify({
        exportedAt: new Date().toISOString(),
        sessionStart: new Date(sessionStartTime).toISOString(),
        meetingUrl: location.href,
        entries: transcriptEntries,
      }, null, 2);
      mime = 'application/json';
      ext = 'json';
    }

    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `freemeet-transcript-${timestamp}.${ext}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    console.log(`[FM] Exported ${transcriptEntries.length} entries as ${format}`);
  }

  function formatSrtTime(ms) {
    const t = Math.max(0, ms);
    const h = Math.floor(t / 3600000);
    const m = Math.floor((t % 3600000) / 60000);
    const s = Math.floor((t % 60000) / 1000);
    const msStr = String(t % 1000).padStart(3, '0');
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${msStr}`;
  }

  /* ── DISPLAY ─────────────────────────────────────────────────── */
  function displayCaption(lang, text, originalText, speakerId, isOverlap) {
    const box = shadowRoot?.getElementById('captions');
    if (!box) return;

    const el = document.createElement('div');
    el.className = 'cap' + (isOverlap ? ' overlap' : '');
    const time = new Date().toLocaleTimeString();

    const profiles = getSpeakerProfiles();
    const profile = speakerId != null ? profiles[String(speakerId)] : null;
    const speakerName = profile?.name || (speakerId != null ? `Speaker ${speakerId}` : null);
    const speakerColor = speakerId != null ? colorForSpeaker(speakerId) : '#999';

    const speakerPill = speakerId != null
      ? `<span class="speaker-pill" data-sid="${speakerId}" style="background:${speakerColor}">${esc(speakerName)}</span>`
      : '';
    const overlapBadge = isOverlap
      ? `<span class="overlap-badge">\u26a0 Multiple speakers detected</span>` : '';
    const originalLine = originalText
      ? `<div class="cap-original">${esc(originalText)}</div>`
      : '';

    el.innerHTML =
      `<div class="cap-meta">${speakerPill}${overlapBadge}<span>${esc(lang.toUpperCase())} &middot; ${esc(time)}</span></div>
       <div class="cap-text">${esc(text)}</div>${originalLine}`;

    // Click speaker pill → open tag dialog
    if (speakerId != null) {
      const pill = el.querySelector('.speaker-pill');
      if (pill) pill.addEventListener('click', () => openSpeakerDialog(speakerId));
    }

    box.appendChild(el);
    box.scrollTop = box.scrollHeight;

    // Save to transcript history for export (reuse `profiles` from above)
    transcriptEntries.push({
      timestamp: Date.now(),
      speakerId: speakerId,
      speakerName: profiles[String(speakerId)]?.name || null,
      language: lang,
      text: text,
      originalText: originalText || null,
      isOverlap: !!isOverlap,
    });
  }

  function esc(s) {
    const d = document.createElement('div');
    d.textContent = s;
    return d.innerHTML;
  }

  function setStatus(t) {
    const e = shadowRoot?.getElementById('status');
    if (e) e.textContent = t;
  }
})();
