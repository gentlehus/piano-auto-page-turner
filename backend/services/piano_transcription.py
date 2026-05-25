"""
Piano Transcription Service

Wraps piano_transcription_inference for audio-to-note conversion.
"""

import logging
from typing import List, Dict

import numpy as np

logger = logging.getLogger(__name__)


class PianoTranscription:
    """
    Piano transcription using pretrained models via piano_transcription_inference.

    API: transcribe(audio: np.ndarray, sr: int) -> dict
         Returns {'est_note_events': [...], 'est_pedal_events': [...]}
    """

    def __init__(self, device: str = "cpu"):
        """
        Initialize transcription model.

        Args:
            device: "cpu" or "cuda". Defaults to "cpu".
        """
        self.device = device
        self.model = None
        self._load_model()

    def _load_model(self):
        """Load the transcription model."""
        try:
            import torch
            from piano_transcription_inference import PianoTranscription as PT

            self.model = PT(
                device=torch.device(self.device),
            )
            logger.info(f"Piano transcription model loaded on {self.device}")

        except ImportError:
            logger.warning(
                "piano_transcription_inference not installed. "
                "Using fallback basic transcription."
            )
            self.model = None

    def transcribe(self, audio_path: str) -> List[Dict]:
        """
        Transcribe audio file to note events.

        Args:
            audio_path: Path to WAV audio file

        Returns:
            List of note events with pitch, start, end, velocity
        """
        if self.model is None:
            return self._fallback_transcription(audio_path)

        import soundfile as sf
        import torch

        # Load audio using soundfile (avoids librosa compatibility issues)
        audio, sr = sf.read(audio_path, dtype='float32')
        if len(audio.shape) > 1:
            audio = audio.mean(axis=1)
        audio = audio.astype(np.float32)

        # Transcribe - saves MIDI to temp path and returns frame outputs
        midi_path = audio_path.replace('.wav', '_transcribed.mid')
        result = self.model.transcribe(audio, midi_path)

        # Extract note events from est_note_events
        notes = []
        for evt in result.get('est_note_events', []):
            notes.append({
                "pitch": int(evt['midi_note']),
                "start": float(evt['onset_time']),
                "end": float(evt['offset_time']),
                "velocity": int(evt.get('velocity', 80)),
            })

        logger.info(f"Transcribed {len(notes)} notes, MIDI saved to {midi_path}")
        return notes

    def _fallback_transcription(self, audio_path: str) -> List[Dict]:
        """
        Fallback transcription when piano_transcription_inference is unavailable.

        Uses basic onset detection and chroma pitch estimation.
        """
        logger.warning("Using fallback transcription - results may be inaccurate")

        import soundfile as sf
        import librosa

        # Load audio
        audio, sr = sf.read(audio_path, dtype='float32')
        if len(audio.shape) > 1:
            audio = audio.mean(axis=1)

        # Simple onset detection
        onset_frames = librosa.onset.onset_detect(
            y=audio,
            sr=sr,
            backtrack=True,
        )
        onset_times = librosa.frames_to_time(onset_frames, sr=sr)

        # Basic pitch estimation
        chroma = librosa.feature.chroma_stft(y=audio, sr=sr)
        chroma_avg = chroma.mean(axis=1)

        notes = []
        for onset in onset_times[:50]:
            pitch = int(np.argmax(chroma_avg) + 48)
            notes.append({
                "pitch": pitch,
                "start": float(onset),
                "end": float(onset + 0.5),
                "velocity": 80,
            })

        return notes