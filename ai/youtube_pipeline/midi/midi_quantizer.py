"""
MIDI Quantizer

Quantize note timings to a musical grid.
"""

import numpy as np
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class MidiQuantizer:
    """
    Quantize MIDI note timings to musical grid.

    Useful for:
    - Cleaning up transcription jitter
    - Making MIDI more readable
    - Aligning to beat grid
    """

    def __init__(self, grid_resolution: float = 0.01):
        """
        Initialize quantizer.

        Args:
            grid_resolution: Grid size in seconds (0.01 = 10ms)
        """
        self.grid_resolution = grid_resolution

    def quantize_notes(self, notes: List[Dict]) -> List[Dict]:
        """
        Quantize note onset and offset times.

        Args:
            notes: List of note events

        Returns:
            Quantized notes
        """
        quantized = []

        for note in notes:
            q_note = note.copy()

            # Quantize onset
            q_note["onset_time"] = round(note["onset_time"] / self.grid_resolution) * self.grid_resolution

            # Quantize offset
            q_note["offset_time"] = round(note["offset_time"] / self.grid_resolution) * self.grid_resolution

            # Ensure offset >= onset
            if q_note["offset_time"] < q_note["onset_time"]:
                q_note["offset_time"] = q_note["onset_time"] + self.grid_resolution

            quantized.append(q_note)

        return quantized

    def quantize_to_grid(self, time: float) -> float:
        """Quantize a single time value."""
        return round(time / self.grid_resolution) * self.grid_resolution