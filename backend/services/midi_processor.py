"""
MIDI Processor Service

Utilities for MIDI file processing and analysis.
"""

import logging
from typing import List, Dict, Optional

import numpy as np


logger = logging.getLogger(__name__)


class MidiProcessor:
    """Process and analyze MIDI files."""

    def __init__(self):
        pass

    def load_midi(self, midi_path: str) -> Dict:
        """
        Load and analyze a MIDI file.

        Returns:
            dict with notes, tempo, time_signature, etc.
        """
        import pretty_midi

        midi = pretty_midi.PrettyMIDI(midi_path)

        notes = []
        for instrument in midi.instruments:
            if not instrument.is_drum:
                for note in instrument.notes:
                    notes.append({
                        "pitch": note.pitch,
                        "start": note.start,
                        "end": note.end,
                        "velocity": note.velocity,
                    })

        # Get tempo changes - get_tempo_changes returns (times, values)
        tempo_times, tempo_values = midi.get_tempo_changes()
        tempo = int(tempo_values[0]) if len(tempo_values) > 0 else 120

        # Get time signature
        time_signatures = midi.time_signature_changes

        return {
            "notes": notes,
            "duration": midi.get_end_time(),
            "tempo": tempo,
            "time_signature": (
                time_signatures[0].numerator,
                time_signatures[0].denominator,
            ) if time_signatures else (4, 4),
            "instrument": self._get_program_name(midi),
        }

    def extract_chroma_timeline(
        self,
        midi_path: str,
        fps: int = 100,
        sigma: float = 3.0,
    ) -> np.ndarray:
        """
        Extract chroma features from MIDI at given fps.

        Uses overlap-add with Gaussian window to create a dense chroma timeline
        where note energy spreads to neighboring frames. This avoids sparse
        zero-frames that cause DTW to match audio noise to silent MIDI regions.

        Args:
            midi_path: Path to MIDI file
            fps: Frames per second
            sigma: Gaussian kernel std in frames (sigma=3 → ±9 frame spread, ~185ms at 100fps)

        Returns:
            numpy array of shape (time_frames, 12) for chroma features
        """
        import pretty_midi
        from scipy.ndimage import gaussian_filter1d

        midi = pretty_midi.PrettyMIDI(midi_path)
        duration = midi.get_end_time()
        num_frames = int(duration * fps)

        # Initialize chroma timeline with small epsilon to prevent all-zeros
        chroma_timeline = np.zeros((num_frames, 12)) + 1e-8

        for instrument in midi.instruments:
            if instrument.is_drum:
                continue

            for note in instrument.notes:
                start_frame = int(note.start * fps)
                end_frame = int(note.end * fps)
                pitch_class = note.pitch % 12
                velocity = note.velocity / 127.0

                # Use note duration to determine spread: at minimum cover the note,
                # but also apply Gaussian smoothing to fill inter-note gaps
                note_frames = max(1, end_frame - start_frame)
                # Spread: make Gaussian window cover at least note duration, or 2*sigma if longer
                spread = max(note_frames, int(sigma * 4)) // 2

                for frame in range(max(0, start_frame - spread), min(num_frames, end_frame + spread)):
                    # Gaussian weight based on distance from note center
                    center = (start_frame + end_frame) / 2
                    distance = abs(frame - center)
                    weight = np.exp(-0.5 * (distance / sigma) ** 2)
                    chroma_timeline[frame, pitch_class] += velocity * weight

        # Global normalize — keeps chroma direction, removes magnitude variation
        row_norms = np.linalg.norm(chroma_timeline, axis=1, keepdims=True)
        row_norms[row_norms < 1e-7] = 1.0  # avoid div by zero
        chroma_timeline = chroma_timeline / row_norms

        return chroma_timeline

    def notes_to_piano_roll(
        self,
        notes: List[Dict],
        fps: int = 100,
        num_pitches: int = 128,
    ) -> np.ndarray:
        """
        Convert note events to piano roll.

        Args:
            notes: List of note dicts with start, end, pitch
            fps: Frames per second
            num_pitches: Number of pitch values

        Returns:
            numpy array of shape (time_frames, num_pitches)
        """
        if not notes:
            return np.zeros((1, num_pitches))

        max_end = max(n["end"] for n in notes)
        num_frames = int(max_end * fps)

        piano_roll = np.zeros((num_frames, num_pitches))

        for note in notes:
            start_frame = int(note["start"] * fps)
            end_frame = int(note["end"] * fps)
            pitch = min(max(note["pitch"], 0), num_pitches - 1)

            for frame in range(start_frame, min(end_frame, num_frames)):
                piano_roll[frame, pitch] = note.get("velocity", 80) / 127.0

        return piano_roll

    def _get_program_name(self, midi: "pretty_midi.PrettyMIDI") -> str:
        """Get the name of the first instrument program."""
        for instrument in midi.instruments:
            if not instrument.is_drum:
                return instrument.program
        return "Unknown"