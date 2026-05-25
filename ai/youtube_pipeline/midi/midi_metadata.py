"""
MIDI Metadata

Extract and store metadata from MIDI files.
"""

import pretty_midi
from pathlib import Path
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class MidiMetadata:
    """Extract metadata from MIDI files."""

    @staticmethod
    def extract(midi_path: str) -> Dict[str, Any]:
        """
        Extract comprehensive metadata from MIDI.

        Args:
            midi_path: Path to MIDI file

        Returns:
            Metadata dictionary
        """
        midi = pretty_midi.PrettyMIDI(midi_path)

        # Basic info
        duration = midi.get_end_time()
        tempo_changes = midi.get_tempo_changes()

        # Count notes
        note_count = 0
        pitch_range = [128, 0]
        instruments = []

        for instrument in midi.instruments:
            note_count += len(instrument.notes)
            if instrument.notes:
                pitches = [n.pitch for n in instrument.notes]
                pitch_range[0] = min(pitch_range[0], min(pitches))
                pitch_range[1] = max(pitch_range[1], max(pitches))

            instruments.append({
                "program": int(instrument.program),
                "name": pretty_midi.program_to_instrument_name(instrument.program),
                "is_drum": instrument.is_drum,
                "note_count": len(instrument.notes),
            })

        # Time signatures
        time_sigs = [
            {"numerator": ts.numerator, "denominator": ts.denominator, "time": ts.time}
            for ts in midi.time_signature_changes
        ]

        # Key signatures (if present)
        key_sigs = []
        for ks in midi.key_signature_changes:
            # Convert key number to name
            key_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
            key_name = key_names[ks.key_number % 12]
            if ks.key_number >= 12:
                key_name += " major"
            else:
                key_name += " minor"
            key_sigs.append({"key": key_name, "time": ks.time})

        metadata = {
            "path": midi_path,
            "filename": Path(midi_path).name,
            "duration": duration,
            "note_count": note_count,
            "tempo": float(tempo_changes[1][0]) if tempo_changes[1].size > 0 else 120.0,
            "instruments": instruments,
            "time_signatures": time_sigs,
            "key_signatures": key_sigs,
            "pitch_range": pitch_range if note_count > 0 else [0, 0],
            "is_drum_only": all(instr.is_drum for instr in midi.instruments),
        }

        return metadata