"""
Audio Normalizer

Preprocess audio to improve transcription quality.

Processing steps:
1. Loudness normalization
2. High-pass filtering
3. Silence trimming
4. Optional denoising
"""

import numpy as np
import librosa
import logging
from typing import Tuple

logger = logging.getLogger(__name__)


class AudioNormalizer:
    """
    Normalize and preprocess audio for piano transcription.

    Rationale:
    - YouTube audio has variable loudness
    - May contain silence at start/end
    - May have low-frequency noise
    """

    def __init__(
        self,
        target_loudness: float = -20.0,
        hp_filter: bool = True,
        trim_silence: bool = True,
        sample_rate: int = 16000,
    ):
        """
        Initialize normalizer.

        Args:
            target_loudness: Target LUFS (approx dB)
            hp_filter: Apply high-pass filter (cut 80Hz)
            trim_silence: Trim leading/trailing silence
            sample_rate: Audio sample rate
        """
        self.target_loudness = target_loudness
        self.hp_filter = hp_filter
        self.trim_silence = trim_silence
        self.sample_rate = sample_rate

    def process(self, audio: np.ndarray) -> np.ndarray:
        """
        Apply normalization pipeline.

        Args:
            audio: 1D numpy array of audio samples

        Returns:
            Normalized audio
        """
        result = audio.copy()

        # 1. Trim silence
        if self.trim_silence:
            result, _ = librosa.effects.trim(
                result,
                top_db=30,
                frame_length=2048,
                hop_length=512,
            )

        # 2. High-pass filter (remove low freq noise)
        if self.hp_filter:
            result = self._apply_highpass(result)

        # 3. Loudness normalization
        result = self._normalize_loudness(result)

        # 4. Peak normalize to avoid clipping
        result = self._peak_normalize(result)

        return result

    def _apply_highpass(self, audio: np.ndarray, cutoff: float = 80.0) -> np.ndarray:
        """Apply Butterworth high-pass filter."""
        from scipy.signal import butter, filtfilt

        nyquist = self.sample_rate / 2
        normalized_cutoff = cutoff / nyquist
        b, a = butter(4, normalized_cutoff, btype='high', analog=False)

        return filtfilt(b, a, audio)

    def _normalize_loudness(self, audio: np.ndarray) -> np.ndarray:
        """
        Normalize to target loudness using RMS approximation.
        """
        rms = np.sqrt(np.mean(audio ** 2))

        if rms > 0:
            # Convert RMS to approximate dB
            current_db = 20 * np.log10(rms)
            gain = self.target_loudness - current_db
            gain_linear = 10 ** (gain / 20)

            audio = audio * gain_linear

        return audio

    def _peak_normalize(self, audio: np.ndarray, max_peak: float = 0.99) -> np.ndarray:
        """Normalize to prevent clipping."""
        peak = np.max(np.abs(audio))

        if peak > max_peak:
            audio = audio * (max_peak / peak)

        return audio

    def process_file(self, input_path: str, output_path: str) -> bool:
        """
        Load, process, and save audio file.

        Args:
            input_path: Input audio file
            output_path: Output processed file

        Returns:
            True if successful
        """
        try:
            audio, sr = librosa.load(input_path, sr=self.sample_rate, mono=True)

            logger.info(f"Loaded audio: {len(audio)/sr:.2f}s @ {sr}Hz")

            processed = self.process(audio)

            import soundfile as sf
            sf.write(output_path, processed, self.sample_rate)

            logger.info(f"Saved normalized audio to {output_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to process audio: {e}")
            return False