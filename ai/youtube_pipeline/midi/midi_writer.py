"""
MIDI Writer

Convert note events to standard MIDI file.
"""

import pretty_midi
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class MidiWriter:
    """Write note events to MIDI file."""

    def __init__(self, program: int = 0, is_drum: bool = False):
        """
        Initialize MIDI writer.

        Args:
            program: MIDI program number (0 = Acoustic Grand Piano)
            is_drum: Whether this is a drum channel
        """
        self.program = program
        self.is_drum = is_drum

    def write(self, notes: List[Dict], output_path: str, tempo: float = 120.0):
        """
        Write notes to MIDI file.

        Args:
            notes: List of note events
            output_path: Output .mid file path
            tempo: Tempo in BPM
        """
        # Create MIDI object
        midi = pretty_midi.PrettyMIDI(initial_tempo=tempo)

        # Create instrument
        instrument = pretty_midi.Instrument(
            program=self.program,
            is_drum=self.is_drum,
        )

        # Add notes
        for note_data in notes:
            # Ensure times are float
            start = float(note_data["onset_time"])
            end = float(note_data["offset_time"])

            # Skip invalid notes
            if end <= start:
                continue

            note = pretty_midi.Note(
                velocity=int(note_data.get("velocity", 80)),
                pitch=int(note_data["midi_note"]),
                start=start,
                end=end,
            )
            instrument.notes.append(note)

        midi.instruments.append(instrument)

        # Save
        midi.write(output_path)
        logger.info(f"MIDI written: {output_path} ({len(notes)} notes)")

    def write_from_track(self, tracks: List[List[Dict]], output_path: str, tempo: float = 120.0):
        """
        Write multiple tracks to MIDI file.

        Args:
            tracks: List of note lists, one per instrument
            output_path: Output .mid file
            tempo: Tempo in BPM
        """
        midi = pretty_midi.PrettyMIDI(initial_tempo=tempo)

        for i, notes in enumerate(tracks):
            instrument = pretty_midi.Instrument(
                program=self.program + i if not self.is_drum else 0,
                is_drum=self.is_drum,
            )

            for note_data in notes:
                note = pretty_midi.Note(
                    velocity=int(note_data.get("velocity", 80)),
                    pitch=int(note_data["midi_note"]),
                    start=float(note_data["onset_time"]),
                    end=float(note_data["offset_time"]),
                )
                instrument.notes.append(note)

            midi.instruments.append(instrument)

        midi.write(output_path)
        logger.info(f"Multi-track MIDI written: {output_path}")