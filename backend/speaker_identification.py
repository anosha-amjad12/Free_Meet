import os
import logging
import numpy as np
import torch
from typing import Optional

logger = logging.getLogger(__name__)


class SpeakerIdentifier:
    """Standalone speaker identification module using Pyannote embeddings.
    Used for post-processing and re-identification across meetings."""

    def __init__(self, device: str = None):
        self.device = device or os.getenv("DEVICE", "cpu")
        self.model = None
        self._load_model()

    def _load_model(self):
        try:
            from pyannote.audio import Inference
            self.model = Inference(
                "pyannote/embedding",
                use_auth_token=os.getenv("HF_TOKEN"),
            )
            logger.info("Speaker identification model loaded")
        except Exception as e:
            logger.warning(f"Could not load speaker model: {e}")

    def get_embedding(self, audio: np.ndarray, sample_rate: int = 16000) -> Optional[np.ndarray]:
        if self.model is None:
            return None
        tensor = torch.from_numpy(audio).unsqueeze(0).float()
        if tensor.shape[1] < sample_rate:
            tensor = torch.nn.functional.pad(tensor, (0, sample_rate - tensor.shape[1]))
        embedding = self.model({"waveform": tensor, "sample_rate": sample_rate})
        return embedding.data.numpy().flatten()

    def compute_similarity(self, emb1: np.ndarray, emb2: np.ndarray) -> float:
        norm = np.linalg.norm(emb1) * np.linalg.norm(emb2)
        if norm < 1e-8:
            return 0.0
        return float(np.dot(emb1, emb2) / norm)

    def diarize_segments(
        self, segments: list[dict], audio_chunks: list[np.ndarray], max_speakers: int = 5
    ) -> list[dict]:
        """Re-assign speaker IDs across pre-segmented audio chunks for consistency."""
        embeddings: dict[int, np.ndarray] = {}
        next_id = 1

        for segment, audio in zip(segments, audio_chunks):
            emb = self.get_embedding(audio)
            if emb is None:
                continue

            best_match = None
            best_score = -1.0
            for sid, stored in embeddings.items():
                score = self.compute_similarity(emb, stored)
                if score > best_score:
                    best_score = score
                    best_match = sid

            if best_match is not None and best_score > 0.65:
                segment["speaker"] = str(best_match)
                embeddings[best_match] = 0.8 * embeddings[best_match] + 0.2 * emb
            elif len(embeddings) < max_speakers:
                segment["speaker"] = str(next_id)
                embeddings[next_id] = emb
                next_id += 1
            else:
                segment["speaker"] = str(best_match) if best_match else "1"

        return segments
