const BACKEND_URL = 'http://localhost:8000';

async function getUserId() {
  const result = await chrome.storage.local.get('userId');
  return result.userId || '';
}

async function searchTranscripts(query) {
  const userId = await getUserId();
  const resp = await fetch(
    `${BACKEND_URL}/api/search?user_id=${encodeURIComponent(userId)}&q=${encodeURIComponent(query)}`
  );
  if (!resp.ok) throw new Error('Search failed');
  const data = await resp.json();
  return data.results;
}

async function loadMeetings() {
  const userId = await getUserId();
  const resp = await fetch(
    `${BACKEND_URL}/api/meetings?user_id=${encodeURIComponent(userId)}`
  );
  if (!resp.ok) throw new Error('Failed to load meetings');
  const data = await resp.json();
  return data.meetings;
}

function renderMeetings(meetings, container) {
  container.innerHTML = '';
  if (!meetings.length) {
    container.innerHTML = '<p class="empty">No transcripts found.</p>';
    return;
  }

  meetings.forEach((m) => {
    const card = document.createElement('div');
    card.className = 'meeting-card';
    const duration = m.duration ? `${Math.floor(m.duration / 60)}m` : 'N/A';
    const date = m.created_at ? new Date(m.created_at).toLocaleDateString() : 'N/A';
    const langs = (m.languages || []).join(', ');
    card.innerHTML = `
      <div class="meeting-header">
        <strong>${date}</strong>
        <span class="duration">${duration}</span>
      </div>
      <div class="meeting-meta">
        ${m.speaker_count || 0} speakers &middot; ${langs}
      </div>
    `;
    card.addEventListener('click', () => viewTranscript(m.id));
    container.appendChild(card);
  });
}

async function viewTranscript(meetingId) {
  const userId = await getUserId();
  const resp = await fetch(
    `${BACKEND_URL}/api/meetings/${meetingId}/transcript?user_id=${encodeURIComponent(userId)}`
  );
  if (!resp.ok) return;
  const data = await resp.json();

  const container = document.getElementById('results');
  container.innerHTML = '<button id="backBtn" class="back-btn">← Back</button>';
  document.getElementById('backBtn').addEventListener('click', () => init());

  data.transcript.forEach((seg) => {
    const el = document.createElement('div');
    el.className = 'segment';
    const ts = seg.timestamp || 0;
    const min = Math.floor(ts / 60);
    const sec = Math.floor(ts % 60);
    el.innerHTML = `
      <span class="time">[${String(min).padStart(2, '0')}:${String(sec).padStart(2, '0')}]</span>
      <strong>Speaker ${seg.speaker}</strong> (${seg.language}): ${seg.text}
    `;
    container.appendChild(el);
  });
}

async function init() {
  const container = document.getElementById('results');
  container.innerHTML = '<p class="loading">Loading...</p>';
  try {
    const meetings = await loadMeetings();
    renderMeetings(meetings, container);
  } catch {
    container.innerHTML = '<p class="error">Could not load meetings. Is the backend running?</p>';
  }
}

// Search handling
document.getElementById('searchForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const query = document.getElementById('searchQuery').value.trim();
  if (!query) return;
  const container = document.getElementById('results');
  container.innerHTML = '<p class="loading">Searching...</p>';
  try {
    const results = await searchTranscripts(query);
    renderMeetings(results, container);
  } catch {
    container.innerHTML = '<p class="error">Search failed.</p>';
  }
});

document.addEventListener('DOMContentLoaded', init);
