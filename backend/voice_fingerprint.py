"""Simple voice fingerprinting for speaker tracking.

No external dependencies beyond numpy + wave (both already present).
Uses spectral energy distribution as a voice signature.

How it works:
- Split audio into 1-second windows
- Compute FFT, aggregate into ~20 frequency bands
- Normalize → "voice fingerprint" vector
- Compare fingerprints via cosine similarity
- If similar to existing speaker → same speaker; else new speaker
- Detect overlap: if sub-windows within a chunk have dissimilar fingerprints → multiple speakers

This is not as accurate as pyannote embeddings, but works with zero dependencies
and is good enough for "recognize this speaker next time."
"""
import logging
import numpy as np
import wave
from typing import Optional

logger = logging.getLogger("freemeet")

# Global speaker registry (per-connection would be better but keeping simple for now)
# In production, this would be scoped per meeting.
_speaker_registry = {}  # {speaker_id: {"fingerprint": np.ndarray, "last_seen": timestamp}}
_next_speaker_id = 1

# Similarity threshold — above this = same speaker
SIMILARITY_THRESHOLD = 0.85
OVERLAP_DIFFERENCE_THRESHOLD = 0.30  # if sub-window fingerprints differ by > this, overlap

NUM_BANDS = 20  # frequency bands in the fingerprint


def reset_registry():
    """Call when a new meeting starts."""
    global _speaker_registry, _next_speaker_id
    _speaker_registry = {}
    _next_speaker_id = 1
    logger.info("Speaker registry reset")


def _load_wav(wav_path: str):
    """Load WAV file and return (samples, sample_rate)."""
    with wave.open(wav_path, 'rb') as wf:
        sr = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        return samples, sr


def _fingerprint_from_samples(samples: np.ndarray, sr: int) -> Optional[np.ndarray]:
    """Compute a normalized spectral fingerprint from audio samples."""
    if len(samples) < sr // 2:  # need at least 0.5s
        return None

    # Apply a Hann window and compute FFT magnitude
    windowed = samples * np.hanning(len(samples))
    fft = np.fft.rfft(windowed)
    mag = np.abs(fft)

    # Focus on speech frequency range (100-4000 Hz)
    low_bin = int(100 * len(mag) / (sr / 2))
    high_bin = int(4000 * len(mag) / (sr / 2))
    speech_mag = mag[low_bin:high_bin]

    # Aggregate into bands
    bands = np.array_split(speech_mag, NUM_BANDS)
    features = np.array([b.mean() for b in bands])

    # Log-scale to reduce impact of volume differences
    features = np.log1p(features)

    # L2 normalize → cosine similarity becomes dot product
    norm = np.linalg.norm(features)
    if norm < 1e-8:
        return None
    return features / norm


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity of two normalized fingerprint vectors."""
    if a is None or b is None:
        return 0.0
    return float(np.clip(np.dot(a, b), -1.0, 1.0))


def analyze_chunk(wav_path: str) -> dict:
    """Analyze an audio chunk. Returns:
    {
        "speaker_id": int | None,      # assigned speaker ID (1, 2, 3, ...)
        "is_overlap": bool,            # True if multiple speakers detected in chunk
        "confidence": float,           # similarity to matched speaker (0..1)
    }
    """
    global _next_speaker_id

    try:
        samples, sr = _load_wav(wav_path)
    except Exception as e:
        logger.warning(f"Voice fingerprint: couldn't load WAV: {e}")
        return {"speaker_id": None, "is_overlap": False, "confidence": 0.0}

    # ── Overlap detection: split chunk into 1s sub-windows, compare fingerprints ──
    window_size = sr  # 1 second
    sub_prints = []
    for start in range(0, len(samples) - window_size + 1, window_size // 2):  # 50% overlap
        sub = samples[start:start + window_size]
        fp = _fingerprint_from_samples(sub, sr)
        if fp is not None:
            sub_prints.append(fp)

    is_overlap = False
    if len(sub_prints) >= 2:
        # Compute pairwise similarities; if any pair is very different, flag overlap
        similarities = []
        for i in range(len(sub_prints)):
            for j in range(i + 1, len(sub_prints)):
                similarities.append(_cosine_similarity(sub_prints[i], sub_prints[j]))
        if similarities:
            min_sim = min(similarities)
            if min_sim < (1.0 - OVERLAP_DIFFERENCE_THRESHOLD):
                is_overlap = True
                logger.info(f"   Overlap detected (min sub-window similarity: {min_sim:.2f})")

    # ── Main fingerprint for speaker matching (full chunk) ──
    main_fp = _fingerprint_from_samples(samples, sr)
    if main_fp is None:
        return {"speaker_id": None, "is_overlap": is_overlap, "confidence": 0.0}

    # Match against registry
    best_id = None
    best_sim = -1.0
    for sid, info in _speaker_registry.items():
        sim = _cosine_similarity(main_fp, info["fingerprint"])
        if sim > best_sim:
            best_sim = sim
            best_id = sid

    if best_id is not None and best_sim >= SIMILARITY_THRESHOLD:
        # Same speaker — update running average (decay old, add new)
        old_fp = _speaker_registry[best_id]["fingerprint"]
        merged = 0.8 * old_fp + 0.2 * main_fp
        merged = merged / (np.linalg.norm(merged) + 1e-8)
        _speaker_registry[best_id]["fingerprint"] = merged
        return {"speaker_id": best_id, "is_overlap": is_overlap, "confidence": best_sim}

    # New speaker
    if len(_speaker_registry) >= 10:  # cap at 10 speakers per meeting
        return {"speaker_id": best_id or 1, "is_overlap": is_overlap, "confidence": best_sim}

    new_id = _next_speaker_id
    _next_speaker_id += 1
    _speaker_registry[new_id] = {"fingerprint": main_fp}
    logger.info(f"   New speaker detected: Speaker {new_id} (sim to existing: {best_sim:.2f})")
    return {"speaker_id": new_id, "is_overlap": is_overlap, "confidence": 1.0}
