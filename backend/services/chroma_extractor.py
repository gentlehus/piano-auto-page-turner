"""
Chroma Feature Extractor

Extracts chroma features from audio frames using librosa.
"""

import numpy as np
import librosa
import logging

logger = logging.getLogger(__name__)


class ChromaExtractor:
    """
    Efficient chroma feature extraction.

    Optimized for real-time processing:
    - CQT-based chroma for better frequency resolution
    - Pre-allocated buffers
    - Warm-up for first call
    """

    def __init__(self, sample_rate: int = 48000):
        """
        Initialize chroma extractor.

        Args:
            sample_rate: Audio sample rate
        """
        self.sample_rate = sample_rate
        self.hop_length = 512
        self.n_chroma = 12

        # CQT parameters
        self.cqt_bins = 84  # 7 octaves * 12 semitones
        self.cqt_fmin = librosa.note_to_hz('C1')

        self._warmup = True

    def extract(self, audio_frame: np.ndarray) -> np.ndarray:
        """
        Extract chroma vector from audio frame.

        Args:
            audio_frame: 1D numpy array of audio samples

        Returns:
            12-dimensional chroma vector (normalized)
        """
        try:
            # Use CQT for better pitch resolution
            cqt = librosa.cqt(
                audio_frame,
                sr=self.sample_rate,
                hop_length=self.hop_length,
                n_bins=self.cqt_bins,
                fmin=self.cqt_fmin,
            )

            # Convert CQT magnitude to chroma
            chroma = librosa.feature.chroma_cqt(
                C=np.abs(cqt),
                sr=self.sample_rate,
                hop_length=self.hop_length,
                n_chroma=self.n_chroma,
            )

            # Average over time frames (should be 1 frame anyway)
            chroma_avg = chroma.mean(axis=1)

            # Normalize
            norm = np.linalg.norm(chroma_avg)
            if norm > 0:
                chroma_avg = chroma_avg / norm

            # Warm-up: first call may have different output shape
            if self._warmup:
                self._warmup = False
                logger.debug(f"Chroma shape: {chroma_avg.shape}")

            return chroma_avg.astype(np.float32)

        except Exception as e:
            logger.error(f"Chroma extraction failed: {e}")
            # Return zero vector on error
            return np.zeros(self.n_chroma, dtype=np.float32)