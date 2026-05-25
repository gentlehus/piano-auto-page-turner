"""
Silence Detector

Detect silent regions in audio.
"""

import numpy as np
import librosa
from typing import Tuple, List


class SilenceDetector:
    """Detect silent sections in audio."""

    def __init__(
        self,
        top_db: int = 30,
        frame_length: int = 2048,
        hop_length: int = 512,
    ):
        self.top_db = top_db
        self.frame_length = frame_length
        self.hop_length = hop_length

    def detect(self, audio: np.ndarray, sr: int) -> List[Tuple[float, float]]:
        """
        Detect non-silent intervals.

        Args:
            audio: Audio signal
            sr: Sample rate

        Returns:
            List of (start_time, end_time) for non-silent intervals
        """
        intervals = librosa.effects.split(
            audio,
            top_db=self.top_db,
            frame_length=self.frame_length,
            hop_length=self.hop_length,
        )

        # Convert frame indices to time
        times = []
        for start_frame, end_frame in intervals:
            start_time = start_frame * self.hop_length / sr
            end_time = end_frame * self.hop_length / sr
            times.append((start_time, end_time))

        return times

    def is_mostly_silent(self, audio: np.ndarray, sr: int, threshold: float = 0.7) -> bool:
        """
        Check if audio is mostly silent.

        Args:
            audio: Audio signal
            sr: Sample rate
            threshold: Fraction of duration that must be non-silent

        Returns:
            True if audio is mostly silent
        """
        intervals = self.detect(audio, sr)

        total_duration = len(audio) / sr
        non_silent_duration = sum(end - start for start, end in intervals)

        if total_duration == 0:
            return True

        silent_ratio = 1 - (non_silent_duration / total_duration)
        return silent_ratio > (1 - threshold)