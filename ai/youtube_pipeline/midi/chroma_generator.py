"""
Chroma Generator

Generate chroma timeline from MIDI for score following.

This is the bridge between MIDI and real-time audio matching.
"""

import numpy as np
import pretty_midi
import librosa
import logging
from pathlib import Path
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


class ChromaGenerator:
    """
    Generate chroma features from MIDI.

    Produces timeline of 12-dimensional chroma vectors
    matching real-time audio chroma extraction.

    Used for:
    - Score following (DTW matching)
    - Visualization
    - Analysis
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        fps: int = 100,
        n_chroma: int = 12,
    ):
        """
        Initialize generator.

        Args:
            sample_rate: Audio sample rate for reference
            fps: Frames per second for chroma timeline
            n_chroma: Number of chroma bins (typically 12)
        """
        self.sample_rate = sample_rate
        self.fps = fps
        self.n_chroma = n_chroma
        self.hop_length = sample_rate // fps

    def generate(self, midi_path: str) -> np.ndarray:
        """
        Generate chroma timeline from MIDI.

        Args:
            midi_path: Path to MIDI file

        Returns:
            numpy array of shape (n_frames, 12)
        """
        midi = pretty_midi.PrettyMIDI(midi_path)
        duration = midi.get_end_time()
        n_frames = int(duration * self.fps) + 1

        # Initialize chroma timeline
        chroma_timeline = np.zeros((n_frames, self.n_chroma))

        # Process each instrument
        for instrument in midi.instruments:
            if instrument.is_drum:
                continue

            for note in instrument.notes:
                # Convert note to chroma
                pitch_class = note.pitch % self.n_chroma
                velocity_weight = note.velocity / 127.0

                # Find frame range
                start_frame = int(note.start * self.fps)
                end_frame = int(note.end * self.fps)

                # Add to timeline with overlap handling
                for frame in range(start_frame, min(end_frame, n_frames)):
                    chroma_timeline[frame, pitch_class] += velocity_weight

        # Normalize each frame
        norms = np.linalg.norm(chroma_timeline, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        chroma_timeline = chroma_timeline / norms

        logger.info(
            f"Chroma timeline: {n_frames} frames, "
            f"{duration:.2f}s, {self.fps} fps"
        )

        return chroma_timeline

    def generate_with_timestamps(
        self,
        midi_path: str,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Generate chroma timeline with time per frame.

        Args:
            midi_path: Path to MIDI file

        Returns:
            (chroma_timeline, timestamps)
        """
        chroma = self.generate(midi_path)
        n_frames = len(chroma)
        timestamps = np.arange(n_frames) / self.fps

        return chroma, timestamps

    def save_timeline(
        self,
        chroma: np.ndarray,
        timestamps: np.ndarray,
        output_path: str,
    ):
        """
        Save chroma timeline to compressed numpy file.

        Args:
            chroma: Chroma matrix (n_frames x 12)
            timestamps: Array of timestamps
            output_path: Output .npz file path
        """
        np.savez_compressed(
            output_path,
            chroma=chroma,
            timestamps=timestamps,
            fps=self.fps,
        )
        logger.info(f"Chroma timeline saved: {output_path}")

    def load_timeline(self, npz_path: str) -> Tuple[np.ndarray, np.ndarray]:
        """
        Load chroma timeline from cached file.

        Args:
            npz_path: Path to .npz file

        Returns:
            (chroma, timestamps)
        """
        data = np.load(npz_path, allow_pickle=True)
        chroma = data["chroma"]
        timestamps = data["timestamps"]

        logger.info(f"Chroma timeline loaded: {npz_path}")
        return chroma, timestamps