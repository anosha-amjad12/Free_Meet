const transcriptArea = document.getElementById('transcriptArea');
const emptyState = document.getElementById('emptyState');
const statusLabel = document.getElementById('statusLabel');
const statusStrip = document.getElementById('statusStrip');
const speakerPills = document.getElementById('speakerPills');
const searchBtn = document.getElementById('searchBtn');
const exportBtn = document.getElementById('exportBtn');
const searchBar = document.getElementById('searchBar');
const searchInput = document.getElementById('searchInput');

const LANG_NAMES = { hi: 'Hindi', ur: 'Urdu', en: 'English', pt: 'Portuguese', fr: 'French' };
const SPEAKER_COLORS = ['#2563eb', '#7c3aed', '#059669', '#d97706', '#dc2626'];

let segments = [];
let knownSpeakers = new Set();
let autoScroll = true;

function addSegment(segment) {
  if (emptyState) emptyState.style.display = 'none';

  // Track speakers
  if (!knownSpeakers.has(segment.speaker)) {
    knownSpeakers.add(segment.speaker);
    updateSpeakerPills();
  }

  segments.push(segment);

  const el = document.createElement('div');
  el.className = 'segment';
  el.dataset.speaker = segment.speaker;

  const speakerNum = parseInt(segment.speaker) || 1;
  const colorIdx = ((speakerNum - 1) % 5) + 1;
  const ts = segment.timestamp || 0;
  const min = Math.floor(ts / 60);
  const sec = Math.floor(ts % 60);

  el.innerHTML = `
    <div class="segment-header">
      <span class="segment-speaker speaker-${colorIdx}">Speaker ${segment.speaker}</span>
      <span class="segment-lang">${LANG_NAMES[segment.language] || segment.language}</span>
      <span class="segment-time">${String(min).padStart(2, '0')}:${String(sec).padStart(2, '0')}</span>
    </div>
    <div class="segment-text ${segment.is_partial ? 'partial' : ''}">${escapeHtml(segment.text)}</div>
  `;

  transcriptArea.appendChild(el);

  if (autoScroll) {
    transcriptArea.scrollTop = transcriptArea.scrollHeight;
  }
}

function updateSpeakerPills() {
  speakerPills.innerHTML = '';
  for (const speaker of knownSpeakers) {
    const num = parseInt(speaker) || 1;
    const colorIdx = ((num - 1) % 5) + 1;
    const pill = document.createElement('span');
    pill.className = 'speaker-pill';
    pill.innerHTML = `<span class="dot dot-${colorIdx}"></span> Speaker ${speaker}`;
    speakerPills.appendChild(pill);
  }
}

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

// Listen for transcript segments from background
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === 'TRANSCRIPT_SEGMENT') {
    addSegment(msg.segment);
  }
  if (msg.type === 'STATE_UPDATE') {
    const dot = statusStrip.querySelector('.recording-dot');
    if (msg.state.isRecording) {
      dot.classList.add('active');
      statusLabel.textContent = `Recording — ${msg.state.speakerCount} speakers`;
    } else {
      dot.classList.remove('active');
      statusLabel.textContent = 'Not recording';
    }
  }
  sendResponse({ ok: true });
  return true;
});

// Auto-scroll management
transcriptArea.addEventListener('scroll', () => {
  const { scrollTop, scrollHeight, clientHeight } = transcriptArea;
  autoScroll = scrollHeight - scrollTop - clientHeight < 50;
});

// Search toggle
searchBtn.addEventListener('click', () => {
  const visible = searchBar.style.display !== 'none';
  searchBar.style.display = visible ? 'none' : 'block';
  if (!visible) searchInput.focus();
});

searchInput.addEventListener('input', () => {
  const query = searchInput.value.toLowerCase();
  const segmentEls = transcriptArea.querySelectorAll('.segment');
  segmentEls.forEach((el) => {
    const text = el.querySelector('.segment-text')?.textContent.toLowerCase() || '';
    el.style.display = text.includes(query) || !query ? 'block' : 'none';
  });
});

// Export
exportBtn.addEventListener('click', () => {
  chrome.runtime.sendMessage({ type: 'GET_STATE' }, (state) => {
    if (state?.meetingId) {
      chrome.runtime.sendMessage({
        type: 'EXPORT',
        meetingId: state.meetingId,
        format: 'txt',
      }, () => {
        if (chrome.runtime.lastError) { /* ignore */ }
      });
    } else {
      // Export current local segments
      const text = segments.map((s) => {
        const ts = s.timestamp || 0;
        const min = Math.floor(ts / 60);
        const sec = Math.floor(ts % 60);
        return `[${String(min).padStart(2, '0')}:${String(sec).padStart(2, '0')}] Speaker ${s.speaker} (${s.language}): ${s.text}`;
      }).join('\n');

      const blob = new Blob([text], { type: 'text/plain' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `transcript_${Date.now()}.txt`;
      a.click();
      URL.revokeObjectURL(url);
    }
  });
});

// Request initial state
chrome.runtime.sendMessage({ type: 'GET_STATE' }, (response) => {
  if (response?.isRecording) {
    const dot = statusStrip.querySelector('.recording-dot');
    dot.classList.add('active');
    statusLabel.textContent = `Recording — ${response.speakerCount} speakers`;
  }
});
