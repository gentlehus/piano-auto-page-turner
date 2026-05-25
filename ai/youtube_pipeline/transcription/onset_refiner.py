"""
Onset Refiner

Improve onset timing using onset strength envelope.
"""

import numpy as np
import librosa
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class OnsetRefiner:
    """
    Refine onset times using onset strength envelope.

    Can add sub-frame accuracy by examining onset envelope.
    """

    def __init__(self, hop_length: int = 512):
        self.hop_length = hop_length

    def refine(self, audio_path: str, notes: List[Dict]) -> List[Dict]:
        """
        Refine onset times.

        Args:
            audio_path: Path to original audio
            notes: List of note events with approximate onsets

        Returns:
            Notes with refined onset times
        """
        try:
            y, sr = librosa.load(audio_path, sr=16000, mono=True)
            onset_env = librosa.onset.onset_strength(
                y=y, sr=sr, hop_length=self.hop_length
            )
            onset_times = librosa.frames_to_time(
                np.arange(len(onset_env)), sr=sr, hop_length=self.hop_length
            )

            refined = []
            for note in notes:
                original_onset = note["onset_time"]

                # Find peak in onset envelope near original onset
                refined_onset = self._find_peak(onset_times, onset_env, original_onset)

                note = note.copy()
                note["onset_time"] = refined_onset
                refined.append(note)

            return refined

        except Exception as e:
            logger.warning(f"Onset refinement failed: {e}, using original onsets")
            return notes

    def _find_peak(
        self, times: np.ndarray, envelope: np.ndarray, target_time: float, window: float = 0.1
    ) -> float:
        """Find onset peak near target time."""
        center_idx = np.argmin(np.abs(times - target_time))
        search_radius = int(window * (1 / (self.hop_length / 16000)))

        start = max(0, center_idx - search_radius)
        end = min(len(envelope), center_idx + search_radius + 1)

        if start >= end:
            return target_time

        window_env = envelope[start:end]
        if len(window_env) == 0:
            return target_time

        peak_idx_rel = np.argmax(window_env)
        peak_idx = start + peak_idx_rel

        return float(times[peak_idx])