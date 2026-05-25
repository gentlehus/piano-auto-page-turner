"""
Audio File to MIDI Pipeline

Processes locally-uploaded audio files (WAV, MP3, FLAC, etc.)
through the same pipeline as YouTube, but skips the download step.
"""

import os
import uuid
import logging
import numpy as np
from pathlib import Path
from typing import Dict, Any, Optional, Callable

logger = logging.getLogger(__name__)

# Add ai/ to path for imports
import sys
PIPELINE_PATH = Path(__file__).parent.parent.parent / "ai"
if str(PIPELINE_PATH) not in sys.path:
    sys.path.insert(0, str(PIPELINE_PATH))


class AudioFilePipeline:
    """
    Pipeline for converting local audio files to MIDI.

    Reuses components from ai/youtube_pipeline but skips the
    YouTube download step. Accepts WAV, MP3, FLAC, M4A, OGG, AAC.
    """

    def __init__(
        self,
        cache_dir: str = "data/cache/pipeline",
        output_dir: str = "data/midi",
    ):
        self.cache_dir = Path(cache_dir)
        self.output_dir = Path(output_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Import pipeline components
        from ai.youtube_pipeline.audio.ffmpeg_converter import FFmpegConverter
        from ai.youtube_pipeline.audio.audio_normalizer import AudioNormalizer
        from ai.youtube_pipeline.transcription.piano_transcriber import PianoTranscriber
        from ai.youtube_pipeline.transcription.note_event_parser import NoteEventParser
        from ai.youtube_pipeline.transcription.onset_refiner import OnsetRefiner
        from ai.youtube_pipeline.midi.midi_writer import MidiWriter
        from ai.youtube_pipeline.midi.chroma_generator import ChromaGenerator
        from ai.youtube_pipeline.midi.midi_quantizer import MidiQuantizer
        from ai.youtube_pipeline.midi.midi_metadata import MidiMetadata

        self.converter = FFmpegConverter()
        self.normalizer = AudioNormalizer()
        self.transcriber = PianoTranscriber()
        self.parser = NoteEventParser()
        self.onset_refiner = OnsetRefiner()
        self.quantizer = MidiQuantizer()
        self.midi_writer = MidiWriter()
        self.chroma_gen = ChromaGenerator()
        self.metadata_extractor = MidiMetadata()

    def process(
        self,
        audio_path: str,
        job_id: Optional[str] = None,
        original_filename: str = "audio",
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Process a local audio file to MIDI.

        Args:
            audio_path: Path to the uploaded audio file
            job_id: Optional job ID for tracking
            original_filename: Original filename for output naming
            progress_callback: Optional callback(percent, stage)

        Returns:
            Result dict with midi_path, chroma_path, metadata
        """
        job_id = job_id or str(uuid.uuid4())
        logger.info(f"[{job_id}] Starting audio file pipeline: {audio_path}")

        try:
            # Generate a unique ID for this audio file
            audio_id = str(uuid.uuid4())[:8]

            # Stage 1: Convert to WAV (if not already WAV)
            self._update_progress(job_id, 10, "Converting audio", progress_callback)
            wav_path = self.cache_dir / "wav" / f"{audio_id}.wav"
            wav_path.parent.mkdir(parents=True, exist_ok=True)

            # Check if already WAV
            if audio_path.lower().endswith('.wav') and not self._needs_conversion(audio_path):
                import shutil
                shutil.copy(audio_path, str(wav_path))
            else:
                success = self.converter.convert_to_wav(audio_path, str(wav_path))
                if not success:
                    raise RuntimeError("FFmpeg conversion failed")

            # Stage 2: Normalize
            self._update_progress(job_id, 30, "Normalizing audio", progress_callback)
            norm_wav_path = self.cache_dir / "wav" / f"{audio_id}_norm.wav"
            if not norm_wav_path.exists():
                success = self.normalizer.process_file(str(wav_path), str(norm_wav_path))
                if not success:
                    logger.warning(f"[{job_id}] Normalization failed, using original")
                    norm_wav_path = wav_path

            # Stage 3: Transcribe
            self._update_progress(job_id, 40, "Transcribing", progress_callback)
            raw_notes = self.transcriber.transcribe(str(norm_wav_path))

            # Stage 4: Parse and refine notes
            self._update_progress(job_id, 60, "Processing notes", progress_callback)
            parsed_notes = self.parser.parse(raw_notes)
            refined_notes = self.onset_refiner.refine(str(norm_wav_path), parsed_notes)
            quantized_notes = self.quantizer.quantize_notes(refined_notes)

            # Stage 5: Generate MIDI
            self._update_progress(job_id, 70, "Generating MIDI", progress_callback)
            # Use sanitized original name for output
            safe_name = "".join(c if c.isalnum() or c in ('-', '_') else '_' for c in original_filename)
            midi_filename = f"{safe_name}_{audio_id}.mid"
            midi_path = self.output_dir / midi_filename
            self.midi_writer.write(quantized_notes, str(midi_path))

            # Metadata extraction
            metadata = self.metadata_extractor.extract(str(midi_path))
            metadata["source_type"] = "audio_file"
            metadata["original_filename"] = original_filename
            metadata["note_count"] = len(quantized_notes)

            # Stage 6: Generate chroma timeline
            self._update_progress(job_id, 80, "Generating chroma", progress_callback)
            chroma = self.chroma_gen.generate(str(midi_path))
            timestamps = np.arange(len(chroma)) / self.chroma_gen.fps

            chroma_npz = self.cache_dir / "chroma" / f"{audio_id}.npz"
            chroma_npz.parent.mkdir(parents=True, exist_ok=True)
            self.chroma_gen.save_timeline(chroma, timestamps, str(chroma_npz))

            # Stage 7: Finalize
            self._update_progress(job_id, 100, "Complete", progress_callback)

            result = {
                "status": "completed",
                "job_id": job_id,
                "audio_id": audio_id,
                "midi_path": str(midi_path),
                "chroma_path": str(chroma_npz),
                "metadata": metadata,
                "note_count": len(quantized_notes),
                "duration": metadata.get("duration"),
            }

            logger.info(f"[{job_id}] Audio file pipeline completed: {midi_path}")
            return result

        except Exception as e:
            logger.error(f"[{job_id}] Audio file pipeline failed: {e}")
            return {
                "status": "failed",
                "job_id": job_id,
                "error": str(e),
            }

    def _needs_conversion(self, audio_path: str) -> bool:
        """Check if audio file needs WAV conversion (not 16kHz mono WAV)."""
        try:
            from ai.youtube_pipeline.audio.ffmpeg_converter import FFmpegConverter
            converter = FFmpegConverter()
            duration = converter.get_duration(audio_path)
            return duration is None  # If we can't read it, convert it
        except Exception:
            return True

    def _update_progress(
        self,
        job_id: str,
        percent: int,
        stage: str,
        callback: Optional[Callable] = None,
    ):
        """Update progress via callback."""
        logger.info(f"[{job_id}] {stage} - {percent}%")
        if callback:
            callback(percent, stage)