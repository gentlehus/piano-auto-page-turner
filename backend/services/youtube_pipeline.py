"""
YouTube to MIDI Pipeline

Wrapper that uses the full pipeline from ai/youtube_pipeline.
"""

import os
import sys
import logging
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


# Add ai/ to path so 'youtube_pipeline' package is importable
PIPELINE_PATH = Path(__file__).parent.parent.parent / "ai"
sys.path.insert(0, str(PIPELINE_PATH))


class YouTubePipeline:
    """
    High-level pipeline wrapper.

    Uses components from ai/youtube_pipeline/.
    """

    def __init__(self):
        # Lazy import to avoid loading on init
        self.pipeline = None

    def _get_pipeline(self):
        """Lazy load pipeline."""
        if self.pipeline is None:
            try:
                from youtube_pipeline.pipeline.youtube_to_midi_pipeline import YouTubeToMidiPipeline
                self.pipeline = YouTubeToMidiPipeline(
                    cache_dir="data/cache/pipeline",
                    output_dir="data/midi",
                    use_async=False,
                )
            except ImportError as e:
                logger.error(f"Failed to import pipeline: {e}")
                raise
        return self.pipeline

    async def transcribe(self, url: str) -> Dict[str, Any]:
        """
        Transcribe YouTube video to MIDI.

        Args:
            url: YouTube video URL

        Returns:
            dict with midi_path and metadata
        """
        pipeline = self._get_pipeline()

        # Run synchronous pipeline in thread pool
        import asyncio
        loop = asyncio.get_event_loop()

        result = await loop.run_in_executor(
            None,
            lambda: pipeline.process(url)
        )

        if result["status"] != "completed":
            raise RuntimeError(f"Pipeline failed: {result.get('error')}")

        return {
            "midi_path": result["midi_path"],
            "metadata": result["metadata"],
            "chroma_path": result["chroma_path"],
        }