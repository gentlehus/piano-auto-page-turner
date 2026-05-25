"""
YouTube to MIDI Pipeline Orchestrator

Coordinates the entire conversion process:
YouTube -> Audio -> Transcription -> MIDI -> Chroma
"""

import os
import uuid
import logging
import numpy as np
from pathlib import Path
from typing import Dict, Any, Optional, Callable

from .task_queue import TaskQueue, TaskStatus
from .progress_tracker import ProgressTracker
from .job_manager import JobManager

from ..downloader.youtube_downloader import YouTubeDownloader
from ..audio.ffmpeg_converter import FFmpegConverter
from ..audio.audio_normalizer import AudioNormalizer
from ..transcription.piano_transcriber import PianoTranscriber
from ..transcription.note_event_parser import NoteEventParser
from ..transcription.onset_refiner import OnsetRefiner
from ..midi.midi_writer import MidiWriter
from ..midi.chroma_generator import ChromaGenerator
from ..midi.midi_quantizer import MidiQuantizer
from ..midi.midi_metadata import MidiMetadata

logger = logging.getLogger(__name__)


class YouTubeToMidiPipeline:
    """
    Main pipeline orchestrator.

    Converts YouTube video to MIDI with chroma timeline.
    Supports async processing with progress reporting.
    """

    def __init__(
        self,
        cache_dir: str = "data/cache/pipeline",
        output_dir: str = "data/midi",
        use_async: bool = True,
    ):
        """
        Initialize pipeline.

        Args:
            cache_dir: Cache directory for intermediates
            output_dir: Final output directory
            use_async: Whether to run in async mode
        """
        self.cache_dir = Path(cache_dir)
        self.output_dir = Path(output_dir)
        self.use_async = use_async

        # Create directories
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Initialize components
        self.downloader = YouTubeDownloader(cache_dir=str(self.cache_dir / "youtube"))
        self.converter = FFmpegConverter()
        self.normalizer = AudioNormalizer()
        self.transcriber = PianoTranscriber()
        self.parser = NoteEventParser()
        self.onset_refiner = OnsetRefiner()
        self.quantizer = MidiQuantizer()
        self.midi_writer = MidiWriter()
        self.chroma_gen = ChromaGenerator()
        self.metadata_extractor = MidiMetadata()

        # Job management (if async)
        if use_async:
            self.queue = TaskQueue()
            self.job_manager = JobManager(self.queue)
            self.progress_tracker = ProgressTracker()

    def process(
        self,
        url: str,
        job_id: Optional[str] = None,
        progress_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Process YouTube URL to MIDI (synchronous).

        Args:
            url: YouTube video URL
            job_id: Optional job ID for tracking
            progress_callback: Optional callback(progress_percent)

        Returns:
            Result dict with midi_path, chroma_path, metadata
        """
        job_id = job_id or str(uuid.uuid4())
        logger.info(f"[{job_id}] Starting pipeline")

        try:
            # Stage 1: Download
            self._update_progress(job_id, 10, "Downloading", progress_callback)
            download_result = self.downloader.download_audio(url)

            video_id = download_result["video_id"]
            audio_path = download_result["audio_path"]

            logger.info(f"[{job_id}] Downloaded: {audio_path}")

            # Stage 2: Convert to WAV
            self._update_progress(job_id, 20, "Converting audio", progress_callback)
            wav_path = self.cache_dir / "wav" / f"{video_id}.wav"
            wav_path.parent.mkdir(parents=True, exist_ok=True)

            if not wav_path.exists():
                success = self.converter.convert_to_wav(audio_path, str(wav_path))
                if not success:
                    raise RuntimeError("FFmpeg conversion failed")

            # Stage 3: Normalize
            self._update_progress(job_id, 30, "Normalizing audio", progress_callback)
            norm_wav_path = self.cache_dir / "wav" / f"{video_id}_norm.wav"
            if not norm_wav_path.exists():
                success = self.normalizer.process_file(str(wav_path), str(norm_wav_path))
                if not success:
                    logger.warning(f"[{job_id}] Normalization failed, using original")
                    norm_wav_path = wav_path

            # Stage 4: Transcribe
            self._update_progress(job_id, 40, "Transcribing", progress_callback)
            raw_notes = self.transcriber.transcribe(str(norm_wav_path))

            # Stage 5: Parse and refine notes
            self._update_progress(job_id, 60, "Processing notes", progress_callback)
            parsed_notes = self.parser.parse(raw_notes)

            # Optional: refine onsets
            refined_notes = self.onset_refiner.refine(str(norm_wav_path), parsed_notes)

            # Quantize
            quantized_notes = self.quantizer.quantize_notes(refined_notes)

            # Stage 6: Generate MIDI
            self._update_progress(job_id, 70, "Generating MIDI", progress_callback)
            midi_filename = f"{video_id}.mid"
            midi_path = self.output_dir / midi_filename
            self.midi_writer.write(quantized_notes, str(midi_path))

            # Metadata extraction
            metadata = self.metadata_extractor.extract(str(midi_path))
            metadata.update(download_result["metadata"])
            metadata["note_count"] = len(quantized_notes)

            # Stage 7: Generate chroma timeline
            self._update_progress(job_id, 80, "Generating chroma", progress_callback)
            chroma = self.chroma_gen.generate(str(midi_path))
            timestamps = np.arange(len(chroma)) / self.chroma_gen.fps

            chroma_npz = self.cache_dir / "chroma" / f"{video_id}.npz"
            chroma_npz.parent.mkdir(parents=True, exist_ok=True)
            self.chroma_gen.save_timeline(chroma, timestamps, str(chroma_npz))

            # Stage 8: Finalize
            self._update_progress(job_id, 100, "Complete", progress_callback)

            result = {
                "status": "completed",
                "job_id": job_id,
                "video_id": video_id,
                "midi_path": str(midi_path),
                "chroma_path": str(chroma_npz),
                "metadata": metadata,
                "note_count": len(quantized_notes),
                "duration": metadata["duration"],
            }

            logger.info(f"[{job_id}] Pipeline completed")
            return result

        except Exception as e:
            logger.error(f"[{job_id}] Pipeline failed: {e}")
            return {
                "status": "failed",
                "job_id": job_id,
                "error": str(e),
            }

    async def process_async(
        self,
        url: str,
        job_id: Optional[str] = None,
        webSocket_send: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Process with WebSocket progress updates.

        Args:
            url: YouTube URL
            job_id: Job ID
            webSocket_send: Async function to send progress

        Returns:
            Result dict
        """
        job_id = job_id or str(uuid.uuid4())

        def progress_callback(stage: str, percent: int):
            if webSocket_send:
                import asyncio
                asyncio.create_task(webSocket_send({
                    "job_id": job_id,
                    "stage": stage,
                    "progress": percent,
                }))

        # Wrap sync process with async callback
        return self.process(url, job_id, progress_callback)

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