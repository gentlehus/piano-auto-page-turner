"""
Piano Transcriber

Convert audio to piano note events using AI model.

Supports:
- piano_transcription_inference (onsets_frames, single model)
- Chunked transcription for long audio (avoids CPU timeout)
- Fallback to basic transcription
"""

import logging
from typing import List, Dict, Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class PianoTranscriber:
    """
    Wrapper for piano transcription model.

    Uses piano_transcription_inference package.
    Provides chunked transcription for long audio on CPU.
    Provides fallback when model unavailable.
    """

    # Performance-based constants
    CHUNK_SIZE_SEC: float = 30.0        # Each chunk ~30s (5s audio→12s transcribe, so 30s→72s)
    OVERLAP_SEC: float = 1.0            # 1s overlap between chunks to catch boundary notes
    MAX_CHUNK_DURATION_SEC: float = 60.0  # Hard ceiling for any single chunk

    def __init__(
        self,
        model_type: str = "Note_pedal",
        device: str = "auto",
        chunk_size_sec: float = None,
    ):
        """
        Initialize transcriber.

        Args:
            model_type: Model type - only "Note_pedal" is supported by
                        piano_transcription_inference package.
            device: "cuda", "cpu", or "auto"
            chunk_size_sec: Override chunk size for transcription (default: 30s)
        """
        self.model_type = model_type
        self.device_str = device
        self.device = self._resolve_device(device)

        # Allow override for testing
        if chunk_size_sec is not None:
            PianoTranscriber.CHUNK_SIZE_SEC = chunk_size_sec

        self.model = None
        self._load_model()

    def _resolve_device(self, device: str):
        """Resolve device setting."""
        if device == "auto":
            try:
                import torch
                return torch.device("cuda" if torch.cuda.is_available() else "cpu")
            except ImportError:
                return "cpu"
        if device == "cuda":
            import torch
            return torch.device("cuda")
        return "cpu"

    def _load_model(self):
        """Load transcription model once (reused across chunks)."""
        try:
            import torch
            from piano_transcription_inference import PianoTranscription as PT

            self.model = PT(device=self.device)
            logger.info(f"PianoTranscription model loaded on {self.device}")

        except ImportError as e:
            logger.warning(f"Failed to import piano_transcription_inference: {e}")
            logger.warning("Using fallback transcription (low accuracy)")
            self.model = None

    def transcribe(self, audio_path: str) -> List[Dict]:
        """
        Transcribe audio to note events.

        Automatically uses chunked transcription for long audio (>30s)
        to avoid CPU timeout.

        Args:
            audio_path: Path to WAV audio file

        Returns:
            List of note events with keys:
                - onset_time
                - offset_time
                - midi_note (0-127)
                - velocity (0-127)
        """
        if self.model is not None:
            return self._transcribe_chunked(audio_path)
        else:
            return self._fallback_transcribe(audio_path)

    def _transcribe_chunked(self, audio_path: str) -> List[Dict]:
        """
        Transcribe using pretrained model with chunking for long audio.

        Strategy:
        - Audio > 30s: split into CHUNK_SIZE_SEC chunks with OVERLAP_SEC overlap
        - Each chunk transcribed independently
        - Merge notes, deduplicating overlap regions
        - Model loaded once and reused (expensive operation)
        """
        import soundfile as sf

        # Load full audio once
        audio, sr = sf.read(audio_path, dtype='float32')
        if len(audio.shape) > 1:
            audio = audio.mean(axis=1)
        audio = audio.astype(np.float32)

        total_duration = len(audio) / sr
        logger.info(f"Audio duration: {total_duration:.1f}s, SR: {sr}")

        # Short audio: transcribe in one shot
        if total_duration <= PianoTranscriber.CHUNK_SIZE_SEC:
            return self._transcribe_single_chunk(audio, sr, offset_sec=0.0)

        # Long audio: chunk and merge
        return self._transcribe_and_merge(audio, sr)

    def _transcribe_and_merge(self, audio: np.ndarray, sr: int) -> List[Dict]:
        """
        Split audio into chunks, transcribe each, merge notes.

        Overlap handling:
        - Each chunk includes OVERLAP_SEC of next chunk at the end
        - After transcription, keep only notes where onset >= chunk_start
          and onset < chunk_end - OVERLAP_SEC (discard overlap region)
        - First chunk: onset >= 0
        - Last chunk: onset < total_duration - OVERLAP_SEC (keep all)
        """
        total_duration = len(audio) / sr
        chunk_size = int(PianoTranscriber.CHUNK_SIZE_SEC * sr)
        overlap_samples = int(PianoTranscriber.OVERLAP_SEC * sr)
        step_size = chunk_size - overlap_samples

        all_notes: List[Dict] = []
        chunk_count = 0

        for start_sample in range(0, len(audio), step_size):
            end_sample = min(start_sample + chunk_size, len(audio))
            chunk_audio = audio[start_sample:end_sample]

            chunk_start_sec = start_sample / sr
            chunk_end_sec = end_sample / sr

            # Valid onset range: >= chunk_start, < chunk_end - overlap
            valid_onset_start = chunk_start_sec
            valid_onset_end = chunk_end_sec - PianoTranscriber.OVERLAP_SEC

            # For last chunk, valid region extends to end
            is_last_chunk = (end_sample >= len(audio))
            if is_last_chunk:
                valid_onset_end = total_duration + 1.0  # No upper bound

            logger.info(
                f"Transcribing chunk {chunk_count+1}: "
                f"[{chunk_start_sec:.1f}s - {chunk_end_sec:.1f}s] "
                f"valid onsets: [{valid_onset_start:.1f}, {valid_onset_end:.1f})"
            )

            chunk_notes = self._transcribe_single_chunk(
                chunk_audio, sr, offset_sec=chunk_start_sec
            )

            # Filter to valid onset range
            valid_notes = [
                n for n in chunk_notes
                if valid_onset_start <= n["onset_time"] < valid_onset_end
            ]

            logger.info(
                f"  Chunk {chunk_count+1}: {len(chunk_notes)} notes → "
                f"{len(valid_notes)} after dedup"
            )

            all_notes.extend(valid_notes)
            chunk_count += 1

            if is_last_chunk:
                break

        # Sort by onset time
        all_notes.sort(key=lambda n: n["onset_time"])

        logger.info(f"Total transcribed: {len(all_notes)} notes from {chunk_count} chunks")
        return all_notes

    def _transcribe_single_chunk(
        self, audio: np.ndarray, sr: int, offset_sec: float = 0.0
    ) -> List[Dict]:
        """
        Transcribe a single audio chunk using the model.

        Args:
            audio: Audio numpy array (float32)
            sr: Sample rate
            offset_sec: Time offset to add to note timestamps
        """
        import tempfile
        import os

        # Write temp chunk to disk (model expects file path, not array)
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
            tmp_path = tmp.name

        try:
            import soundfile as sf
            sf.write(tmp_path, audio, sr)

            # Run transcription
            midi_path = tmp_path.replace('.wav', '_chunk.mid')
            result = self.model.transcribe(audio, midi_path)

            # Extract note events
            notes = []
            for evt in result.get('est_note_events', []):
                note = {
                    "onset_time": float(evt['onset_time']) + offset_sec,
                    "offset_time": float(evt['offset_time']) + offset_sec,
                    "midi_note": int(evt['midi_note']),
                    "velocity": int(evt.get('velocity', 80)),
                }
                # Skip invalid notes
                if note["offset_time"] > note["onset_time"]:
                    notes.append(note)

            return notes

        finally:
            # Clean up temp files
            try:
                os.unlink(tmp_path)
                midi_path_chunk = tmp_path.replace('.wav', '_chunk.mid')
                if os.path.exists(midi_path_chunk):
                    os.unlink(midi_path_chunk)
            except Exception:
                pass

    def _fallback_transcribe(self, audio_path: str) -> List[Dict]:
        """
        Fallback transcription using basic onset detection.

        Very low accuracy - only for testing.
        """
        logger.warning("Using fallback transcription - expect poor results")

        import soundfile as sf
        import librosa

        audio, sr = sf.read(audio_path, dtype='float32')
        if len(audio.shape) > 1:
            audio = audio.mean(axis=1)

        # Simple onset detection
        onset_frames = librosa.onset.onset_detect(
            y=audio,
            sr=sr,
            backtrack=True,
            units='time',
        )

        # Rough pitch from chroma
        chroma = librosa.feature.chroma_cqt(y=audio, sr=sr)
        chroma_avg = chroma.mean(axis=1)

        notes = []
        for onset in onset_frames[:100]:
            pitch_class = int(np.argmax(chroma_avg))
            midi_note = pitch_class + 60  # C4 = 60

            notes.append({
                "onset_time": float(onset),
                "offset_time": float(onset + 0.5),
                "midi_note": midi_note,
                "velocity": 80,
            })

        logger.info(f"Fallback transcription: {len(notes)} notes")
        return notes