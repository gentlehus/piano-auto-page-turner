"""
Note Event Parser

Parse and refine note events from transcription.
"""

import numpy as np
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class NoteEventParser:
    """
    Parse and clean note events.

    Operations:
    - Remove short notes (< min_duration)
    - Merge overlapping notes
    - Quantize timing to grid
    - Resolve collisions
    """

    def __init__(
        self,
        min_duration: float = 0.05,
        max_duration: float = 5.0,
        quantize_grid: float = 0.01,  # 10ms grid
    ):
        self.min_duration = min_duration
        self.max_duration = max_duration
        self.quantize_grid = quantize_grid

    def parse(self, raw_notes: List[Dict]) -> List[Dict]:
        """
        Clean and refine note events.

        Args:
            raw_notes: List of raw note dicts

        Returns:
            Cleaned and sorted note events
        """
        notes = raw_notes.copy()

        # 1. Filter by duration
        notes = self._filter_by_duration(notes)

        # 2. Quantize timing
        notes = self._quantize_timing(notes)

        # 3. Sort by onset
        notes.sort(key=lambda n: n["onset_time"])

        # 4. Merge overlapping notes (same pitch)
        notes = self._merge_overlaps(notes)

        # 5. Validate velocity range
        for note in notes:
            note["velocity"] = max(1, min(127, int(note.get("velocity", 80))))

        logger.info(f"Parsed: {len(raw_notes)} -> {len(notes)} notes")
        return notes

    def _filter_by_duration(self, notes: List[Dict]) -> List[Dict]:
        """Remove notes that are too short or too long."""
        filtered = []
        for note in notes:
            duration = note["offset_time"] - note["onset_time"]
            if self.min_duration <= duration <= self.max_duration:
                filtered.append(note)
        return filtered

    def _quantize_timing(self, notes: List[Dict]) -> List[Dict]:
        """Quantize onset/offset to grid."""
        for note in notes:
            note["onset_time"] = round(note["onset_time"] / self.quantize_grid) * self.quantize_grid
            note["offset_time"] = round(note["offset_time"] / self.quantize_grid) * self.quantize_grid
        return notes

    def _merge_overlaps(self, notes: List[Dict]) -> List[Dict]:
        """Merge overlapping notes with same pitch."""
        merged = []
        i = 0

        while i < len(notes):
            current = notes[i].copy()
            j = i + 1

            while j < len(notes):
                next_note = notes[j]

                # Check if same pitch and overlapping/adjacent
                pitch_match = next_note["midi_note"] == current["midi_note"]
                overlap = next_note["onset_time"] <= current["offset_time"] + 0.05

                if pitch_match and overlap:
                    # Extend current note
                    current["offset_time"] = max(current["offset_time"], next_note["offset_time"])
                    j += 1
                else:
                    break

            merged.append(current)
            i = j

        return merged