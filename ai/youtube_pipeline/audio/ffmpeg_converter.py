"""
FFmpeg Audio Converter

Convert audio files to standard format:
- 16kHz sample rate
- Mono channel
- WAV format
"""

import subprocess
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class FFmpegConverter:
    """Audio conversion using FFmpeg."""

    def __init__(self):
        self.sample_rate = 16000
        self.channels = 1
        self.format = 'wav'

    def convert_to_wav(self, input_path: str, output_path: str) -> bool:
        """
        Convert audio to WAV with standard parameters.

        Args:
            input_path: Input audio file path
            output_path: Output WAV file path

        Returns:
            True if successful
        """
        input_path = Path(input_path)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            'ffmpeg',
            '-y',  # Overwrite output
            '-i', str(input_path),
            '-ac', str(self.channels),
            '-ar', str(self.sample_rate),
            '-loglevel', 'error',
            str(output_path),
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0:
                logger.error(f"FFmpeg conversion failed: {result.stderr}")
                return False

            logger.info(f"Converted: {input_path} -> {output_path}")
            return True

        except FileNotFoundError:
            logger.error("FFmpeg not installed or not in PATH")
            return False
        except Exception as e:
            logger.error(f"Conversion error: {e}")
            return False

    def get_duration(self, audio_path: str) -> Optional[float]:
        """Get audio duration in seconds."""
        cmd = [
            'ffprobe',
            '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            audio_path,
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                return float(result.stdout.strip())
        except:
            pass

        return None