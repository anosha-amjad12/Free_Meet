"""Voice separation — splits mixed audio into individual speaker tracks.

Uses Asteroid ConvTasNet (2-source separator) applied recursively to
handle up to 5 simultaneous speakers.
"""
import logging
import math
import numpy as np

logger = logging.getLogger("freemeet")

_model = None
_has_torch = False

try:
    import torch
    _has_torch = True
except ImportError:
    logger.warning("torch not installed — speaker separation disabled")


def load_separator():
    """Load ConvTasNet model (call once at startup)."""
    global _model
    if not _has_torch:
        return
    try:
        from asteroid.models import ConvTasNet
        logger.info("Loading ConvTasNet voice separator…")
        _model = ConvTasNet.from_pretrained(
            "JorisCos/ConvTasNet_Libri2Mix_sepclean_16k"
        )
        _model.eval()
        logger.info("ConvTasNet loaded")
    except Exception as e:
        logger.warning(f"Voice separator unavailable: {e}")


def separate_speakers(audio: np.ndarray, max_speakers: int = 5) -> list[np.ndarray]:
    """Separate mixed audio into individual speaker tracks.

    Args:
        audio: float32 numpy array, 16 kHz mono, range [-1, 1]
        max_speakers: maximum number of speakers to separate

    Returns:
        List of numpy arrays, one per detected speaker
    """
    if _model is None or not _has_torch:
        return [audio]  # no separation available

    return _recursive_separate(audio, max_speakers, depth=0)


def _recursive_separate(audio: np.ndarray, max_speakers: int, depth: int) -> list[np.ndarray]:
    """Recursively apply 2-source separation to find up to max_speakers."""
    # Max depth: ceil(log2(max_speakers)) = 3 for 5 speakers
    if depth >= 3:
        return [audio] if _has_speech(audio) else []

    # Try splitting into 2
    sources = _split_two(audio)
    if len(sources) <= 1:
        return sources

    # Check if the two are actually different
    if _are_similar(sources[0], sources[1]):
        return [audio]  # same speaker, don't split further

    # Recurse into each source
    results = []
    for src in sources:
        if len(results) >= max_speakers:
            break
        sub = _recursive_separate(src, max_speakers, depth + 1)
        for s in sub:
            if len(results) >= max_speakers:
                break
            results.append(s)

    return results if results else [audio]


def _split_two(audio: np.ndarray) -> list[np.ndarray]:
    """Split audio into 2 sources using ConvTasNet."""
    try:
        with torch.no_grad():
            tensor = torch.from_numpy(audio).unsqueeze(0).float()
            separated = _model(tensor)
            sources = []
            for i in range(separated.shape[1]):
                src = separated[0, i].numpy()
                if _has_speech(src):
                    sources.append(src)
            return sources if sources else [audio]
    except Exception as e:
        logger.error(f"Separation error: {e}")
        return [audio]


def _has_speech(audio: np.ndarray, threshold: float = 0.005) -> bool:
    """Check if audio contains meaningful signal."""
    if len(audio) < 1600:  # < 100ms at 16kHz
        return False
    return float(np.abs(audio).mean()) > threshold


def _are_similar(a: np.ndarray, b: np.ndarray, threshold: float = 0.7) -> bool:
    """Check if two sources are essentially the same speaker (high correlation)."""
    min_len = min(len(a), len(b))
    if min_len < 1600:
        return True
    a_n = a[:min_len]
    b_n = b[:min_len]
    a_std = np.std(a_n)
    b_std = np.std(b_n)
    if a_std < 1e-8 or b_std < 1e-8:
        return True
    a_n = (a_n - np.mean(a_n)) / a_std
    b_n = (b_n - np.mean(b_n)) / b_std
    corr = float(np.abs(np.mean(a_n * b_n)))
    return corr > threshold
