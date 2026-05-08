const BACKEND_URL = 'http://localhost:8000';

async function getUserId() {
  const result = await chrome.storage.local.get('userId');
  return result.userId || '';
}

export async function exportTranscript(meetingId, format = 'txt') {
  const userId = await getUserId();
  const url = `${BACKEND_URL}/api/meetings/${encodeURIComponent(meetingId)}/export/${format}?user_id=${encodeURIComponent(userId)}`;

  const resp = await fetch(url);
  if (!resp.ok) throw new Error(`Export failed: ${resp.status}`);

  const blob = await resp.blob();
  const ext = format === 'docx' ? 'docx' : 'txt';
  const filename = `transcript_${meetingId}.${ext}`;

  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(blobUrl);
}

export function exportLocal(segments, filename = 'transcript.txt') {
  const lines = segments.map((s) => {
    const ts = s.timestamp || 0;
    const min = Math.floor(ts / 60);
    const sec = Math.floor(ts % 60);
    return `[${String(min).padStart(2, '0')}:${String(sec).padStart(2, '0')}] Speaker ${s.speaker} (${s.language}): ${s.text}`;
  });

  const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
