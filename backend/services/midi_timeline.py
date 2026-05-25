"""
MIDI Timeline Engine

Creates searchable timeline from MIDI with chroma features.
"""

import numpy as np
import logging
from typing import Optional, List, Tuple, Dict
from pathlib import Path

from services.midi_processor import MidiProcessor


logger = logging.getLogger(__name__)


class MidiTimelineEngine:
    """
    Builds a searchable timeline from MIDI for fast DTW matching.

    Capabilities:
    - Load MIDI and extract notes
    - Generate chroma timeline at specified fps
    - Save/load timeline cache (.npy + metadata)
    - Time to position mapping
    - Supports tempo changes
    """

    def __init__(self, fps: int = 100):
        """
        Initialize timeline engine.

        Args:
            fps: Frames per second for chroma timeline
        """
        self.fps = fps
        self.midi_processor = MidiProcessor()

        self.midi_path: Optional[str] = None
        self.chroma_timeline: Optional[np.ndarray] = None
        self.time_to_frame: Optional[np.ndarray] = None
        self.frame_to_time: Optional[np.ndarray] = None
        self.note_events: Optional[List[dict]] = None
        self.beat_times: Optional[np.ndarray] = None        # times of each beat
        self.measure_starts: Optional[np.ndarray] = None   # start time of each measure
        self.beats_per_measure: int = 4
        self.time_signature: Tuple[int, int] = (4, 4)
        self.tempo: int = 120

        self.is_loaded = False

    def load_midi(self, midi_path: str) -> bool:
        """
        Load MIDI file and build timeline.

        Args:
            midi_path: Path to MIDI file

        Returns:
            True if successful
        """
        try:
            logger.info(f"Loading MIDI: {midi_path}")

            # Check for cached timeline
            cache_path = self._get_cache_path(midi_path)
            if cache_path.exists():
                if self._load_cache(cache_path):
                    logger.info(f"Timeline loaded from cache: {cache_path}")
                    self.midi_path = midi_path
                    self.is_loaded = True
                    return True

            # Load MIDI and process
            midi_data = self.midi_processor.load_midi(midi_path)
            self.note_events = midi_data["notes"]

            # Extract chroma timeline
            logger.info("Building chroma timeline...")
            self.chroma_timeline = self.midi_processor.extract_chroma_timeline(
                midi_path,
                fps=self.fps,
            )

            # Build time mappings
            duration = midi_data["duration"]
            num_frames = len(self.chroma_timeline)
            self.time_to_frame = np.linspace(0, num_frames, int(duration * self.fps) + 1)
            self.frame_to_time = np.linspace(0, duration, num_frames)

            # Extract beat / measure positions
            self._extract_beat_positions(midi_path)

            # Save cache
            self._save_cache(cache_path)

            self.midi_path = midi_path
            self.is_loaded = True
            logger.info(f"Timeline built: {num_frames} frames, {len(self.note_events)} notes")
            return True

        except Exception as e:
            logger.error(f"Failed to load MIDI: {e}")
            return False

    def get_chroma_at_time(self, time: float, window: float = 0.0) -> Optional[np.ndarray]:
        """
        Get chroma vector at a specific time by computing from active note events.

        Uses note_events to find all notes overlapping the query time, then
        sums their pitch-class contributions weighted by time overlap fraction.
        This always returns meaningful chroma even in sparse regions.

        Fallback: if no notes overlap and window > 0, averages over a window
        of the sparse timeline.

        Args:
            time: Time in seconds
            window: Fallback window size in seconds (0 = use nearest note only)

        Returns:
            12-dimensional chroma vector (L2-normalized), or None
        """
        if not self.is_loaded or self.note_events is None:
            return None

        # Compute chroma from note events overlapping this time
        chroma = np.zeros(12)
        has_note = False

        for note in self.note_events:
            end = note.get("end") or (note["start"] + 0.5)
            # Does this note overlap the query time?
            if note["start"] <= time <= end:
                pitch_class = note["pitch"] % 12
                velocity = note.get("velocity", 80) / 127.0
                # Weight by overlap fraction (1.0 for long notes, smaller for brief attacks)
                overlap_frac = min(1.0, (end - time) / max(0.01, end - note["start"]))
                chroma[pitch_class] += velocity * overlap_frac
                has_note = True

        if has_note:
            norm = np.linalg.norm(chroma)
            if norm > 1e-7:
                return (chroma / norm).astype(np.float32)

        # No notes at this exact time — fall back to nearest notes
        if window > 0:
            return self._get_chroma_near_time(time, window)

        return None

    def _get_chroma_near_time(self, time: float, window: float) -> Optional[np.ndarray]:
        """Average chroma over a window around time, using sparse timeline."""
        if self.chroma_timeline is None:
            return None

        frame = float(np.interp(time, self.frame_to_time,
                                np.arange(len(self.frame_to_time))))
        frame_int = int(round(frame))
        window_frames = max(1, int(window * self.fps / 2))
        start = max(0, frame_int - window_frames)
        end = min(len(self.chroma_timeline), frame_int + window_frames + 1)

        if start >= end:
            return None

        chroma_window = self.chroma_timeline[start:end]
        avg = chroma_window.mean(axis=0)
        norm = np.linalg.norm(avg)
        if norm > 1e-7:
            return (avg / norm).astype(np.float32)
        return None

    def time_to_position(self, time: float) -> float:
        """Convert timeline time to MIDI time."""
        return time

    def time_to_beat(self, time: float) -> int:
        """
        Convert time (seconds) to nearest beat index.

        Returns:
            Beat index (0-based), or -1 if not available.
        """
        if self.beat_times is None:
            return -1
        # Find nearest beat
        idx = np.searchsorted(self.beat_times, time)
        if idx == 0:
            return 0
        if idx >= len(self.beat_times):
            return len(self.beat_times) - 1
        # Pick whichever is closer
        if abs(self.beat_times[idx - 1] - time) <= abs(self.beat_times[idx] - time):
            return idx - 1
        return idx

    def time_to_measure(self, time: float) -> int:
        """
        Convert time (seconds) to measure number (1-based).

        Returns:
            Measure number (1-based), or -1 if not available.
        """
        if self.measure_starts is None:
            return -1
        idx = np.searchsorted(self.measure_starts, time, side="right") - 1
        return max(0, idx) + 1  # 1-based

    def get_position_info(self, time: float) -> Dict:
        """
        Get full position info for a given time:
        beat index, measure number, beat within measure, etc.
        """
        beat = self.time_to_beat(time)
        measure = self.time_to_measure(time)

        beat_in_measure = -1
        if beat >= 0 and self.beats_per_measure > 0:
            beat_in_measure = beat % self.beats_per_measure

        return {
            "time": time,
            "beat": beat,
            "measure": measure,
            "beat_in_measure": beat_in_measure,
            "tempo": self.tempo,
            "time_signature": self.time_signature,
            "is_loaded": self.is_loaded,
        }

    def _extract_beat_positions(self, midi_path: str):
        """
        Extract beat and measure positions from MIDI using pretty_midi.

        Populates:
        - beat_times: 1D array of beat times
        - measure_starts: 1D array of measure start times
        - beats_per_measure: from time signature
        - time_signature: (numerator, denominator)
        - tempo: initial tempo
        """
        import pretty_midi

        midi = pretty_midi.PrettyMIDI(midi_path)

        # Tempo
        tempo_times, tempo_values = midi.get_tempo_changes()
        self.tempo = int(tempo_values[0]) if len(tempo_values) > 0 else 120

        # Time signature
        time_sigs = midi.time_signature_changes
        if time_sigs:
            self.time_signature = (time_sigs[0].numerator, time_sigs[0].denominator)
            self.beats_per_measure = time_sigs[0].numerator
        else:
            self.time_signature = (4, 4)
            self.beats_per_measure = 4

        # Beat times (quarter-note grid by default)
        self.beat_times = midi.get_beats()
        if len(self.beat_times) == 0:
            # Fallback: generate from tempo
            duration = midi.get_end_time()
            self.beat_times = np.arange(0, duration, 60.0 / self.tempo)

        # Measure starts (downbeats)
        downbeats = midi.get_downbeats()
        self.measure_starts = downbeats

        logger.info(
            f"Beat positions: {len(self.beat_times)} beats, "
            f"{len(self.measure_starts)} measures, "
            f"ts={self.time_signature}, tempo={self.tempo}"
        )

    def get_note_events_in_range(
        self,
        start_time: float,
        end_time: float,
    ) -> List[dict]:
        """Get all note events within time range."""
        if not self.note_events:
            return []

        return [
            n for n in self.note_events
            if n["start"] >= start_time and n["start"] <= end_time
        ]

    def _get_cache_path(self, midi_path: str) -> Path:
        """Generate cache file path for MIDI."""
        midi_file = Path(midi_path)
        cache_dir = midi_file.parent / f"{midi_file.stem}.timeline"
        return cache_dir / "timeline.npz"

    def _save_cache(self, cache_path: Path):
        """Save timeline to cache."""
        cache_path.parent.mkdir(parents=True, exist_ok=True)

        np.savez_compressed(
            cache_path,
            chroma_timeline=self.chroma_timeline,
            time_to_frame=self.time_to_frame,
            frame_to_time=self.frame_to_time,
            note_events=self.note_events,
            fps=self.fps,
            beat_times=self.beat_times,
            measure_starts=self.measure_starts,
            beats_per_measure=self.beats_per_measure,
            time_signature=self.time_signature,
            tempo=self.tempo,
        )
        logger.info(f"Timeline cached to {cache_path}")

    def _load_cache(self, cache_path: Path) -> bool:
        """Load timeline from cache. Falls back to rebuild if cache is outdated."""
        try:
            data = np.load(cache_path, allow_pickle=True)

            self.chroma_timeline = data["chroma_timeline"]
            self.time_to_frame = data["time_to_frame"]
            self.frame_to_time = data["frame_to_time"]
            self.note_events = data["note_events"].tolist()
            self.fps = int(data["fps"])

            # Beat / measure positions (added in Phase 2)
            # If not in cache, mark as missing so load_midi will rebuild
            self.beat_times = data["beat_times"] if "beat_times" in data else None
            self.measure_starts = data["measure_starts"] if "measure_starts" in data else None
            self.beats_per_measure = int(data["beats_per_measure"]) if "beats_per_measure" in data else 4
            self.time_signature = tuple(data["time_signature"]) if "time_signature" in data else (4, 4)
            self.tempo = int(data["tempo"]) if "tempo" in data else 120

            # If cache is missing beat data, it was built before Phase 2 — reject it
            if self.beat_times is None or self.measure_starts is None:
                logger.warning(f"Cache {cache_path} is outdated (no beat/measure data) — will rebuild")
                return False  # causes load_midi to rebuild from scratch

            return True
        except Exception as e:
            logger.error(f"Failed to load cache: {e}")
            return False

    def get_summary(self) -> dict:
        """Get timeline summary."""
        if not self.is_loaded:
            return {"status": "not_loaded"}

        return {
            "status": "loaded",
            "midi_path": self.midi_path,
            "duration": (
                float(self.frame_to_time[-1])
                if self.frame_to_time is not None
                else 0
            ),
            "frames": len(self.chroma_timeline) if self.chroma_timeline is not None else 0,
            "notes": len(self.note_events) if self.note_events is not None else 0,
            "fps": self.fps,
            "beats": len(self.beat_times) if self.beat_times is not None else 0,
            "measures": len(self.measure_starts) if self.measure_starts is not None else 0,
            "tempo": self.tempo,
            "time_signature": self.time_signature,
        }