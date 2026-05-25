"""
Realtime Audio Listener

Captures audio from microphone and extracts chroma features in real-time.
Phase 3: Low latency 48kHz, 4096-sample frame (~85ms context),
high-pass noise filtering, silence detection, rolling stability metric.
"""

import asyncio
import threading
import logging
from typing import Optional
from collections import deque

import numpy as np
import sounddevice as sd
from scipy.signal import butter, lfilter

from services.chroma_extractor import ChromaExtractor

logger = logging.getLogger(__name__)


def _butter_highpass(cutoff: float, fs: float, order: int = 4) -> tuple:
    """Design a high-pass Butterworth filter."""
    nyq = 0.5 * fs
    normal_cutoff = cutoff / nyq
    b, a = butter(order, normal_cutoff, btype='high', analog=False)
    return b, a


class AudioListener:
    """
    Real-time audio capture and feature extraction.

    Features:
    - Low latency audio capture (48kHz, 4096-sample frame ≈ 85ms context)
    - Ring buffer for overlapping frames
    - Chroma feature extraction (CQT-based)
    - High-pass noise filter (80Hz cutoff)
    - Silence detection (energy-based VAD)
    - Rolling stability metric (RMS std over recent window)
    """

    # Silence threshold (RMS below this is considered silence)
    SILENCE_RMS_THRESHOLD = 0.005
    # Minimum silence duration in frames before declaring "silence state"
    SILENCE_FRAMES_TO_CONFIRM = 3

    def __init__(
        self,
        sample_rate: int = 48000,
        frame_size: int = 4096,   # was 2048 → now ~85ms context
        hop_size: int = 1024,     # 50% overlap
        channels: int = 1,
    ):
        """
        Initialize audio listener.

        Args:
            sample_rate: Audio sample rate (default 48kHz)
            frame_size: Frame size in samples for chroma extraction (default 4096)
            hop_size: Hop between analysis frames (default 1024)
            channels: Number of audio channels (mono)
        """
        self.sample_rate = sample_rate
        self.frame_size = frame_size
        self.hop_size = hop_size
        self.channels = channels

        self.is_running = False
        self.thread: Optional[threading.Thread] = None
        self.stream: Optional[sd.InputStream] = None

        # Ring buffer for overlap-add
        self.buffer = deque(maxlen=frame_size * 3)
        self.chroma_extractor = ChromaExtractor(sample_rate)

        # High-pass filter (remove low-frequency rumble < 80Hz)
        self._hp_b, self._hp_a = _butter_highpass(80, sample_rate, order=4)

        # Rolling RMS history for stability metric
        self._rms_window = deque(maxlen=30)  # ~0.6s at 50fps
        self._rms_avg: float = 0.0
        self._rms_std: float = 0.0
        self._silence_counter = 0  # consecutive silent frames
        self._is_silent = False

        # Callbacks
        self.on_chroma: Optional[callable] = None
        self.on_volume: Optional[callable] = None

    # ─── Public API ────────────────────────────────────────────────────────────

    def start(self, callback=None):
        """
        Start audio capture (blocking, runs in its own thread).

        Args:
            callback: Optional callback(audio_chunk, volume, is_silent, stability)
                      called for each processed frame.
        """
        if self.is_running:
            logger.warning("Audio listener already running")
            return

        self.on_chroma = callback
        self.is_running = True

        self.stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype='float32',
            blocksize=self.hop_size,
            callback=self._audio_callback,
        )

        self.stream.start()
        logger.info(
            f"Audio listener started: sr={self.sample_rate}Hz, "
            f"frame={self.frame_size} ({self.frame_size/self.sample_rate*1000:.0f}ms), "
            f"hop={self.hop_size}"
        )

    def stop(self):
        """Stop audio capture."""
        if not self.is_running:
            return

        self.is_running = False

        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None

        logger.info("Audio listener stopped")

    async def start_async(self, callback=None):
        """Start audio capture in async context (non-blocking)."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self.start, callback)

    async def stop_async(self):
        """Stop audio capture from async context."""
        # Give the audio thread a chance to finish cleanly
        await asyncio.sleep(0.05)
        self.stop()

    def get_status(self) -> dict:
        """Get current listener status."""
        return {
            "is_running": self.is_running,
            "sample_rate": self.sample_rate,
            "buffer_size": len(self.buffer),
            "is_silent": self._is_silent,
            "rms_avg": round(self._rms_avg, 5),
            "rms_std": round(self._rms_std, 5),
        }

    # ─── Internal ──────────────────────────────────────────────────────────────

    def _audio_callback(self, indata, frames, time_info, status):
        """Called from audio I/O thread — must not block."""
        if status:
            logger.warning(f"Audio callback status: {status}")

        # Convert to mono
        if self.channels > 1:
            audio = indata.mean(axis=1)
        else:
            audio = indata[:, 0]

        # Extend ring buffer
        self.buffer.extend(audio)

        # Need full frame before processing
        if len(self.buffer) < self.frame_size:
            return

        # Pull most recent frame (last frame_size samples)
        # Use numpy directly from buffer without Python list conversion
        frame = np.frombuffer(bytes(np.array(list(self.buffer)[-self.frame_size:])), dtype=np.float32)

        # ── Noise reduction: high-pass filter ─────────────────────────────────
        try:
            frame = self._apply_highpass(frame)
        except Exception:
            pass  # Skip filter on error

        # ── Volume & silence detection ───────────────────────────────────────
        rms = float(np.sqrt(np.mean(frame ** 2)))
        self._rms_window.append(rms)

        # Rolling statistics
        if len(self._rms_window) >= 5:
            self._rms_avg = float(np.mean(self._rms_window))
            self._rms_std = float(np.std(self._rms_window))
        else:
            self._rms_avg = rms
            self._rms_std = 0.0

        # Stability: inverse of RMS std (high std = unstable/loud playing, low = quiet)
        stability = float(np.clip(1.0 - self._rms_std * 10, 0.0, 1.0))

        # Silence detection
        if rms < self.SILENCE_RMS_THRESHOLD:
            self._silence_counter += 1
        else:
            self._silence_counter = 0

        is_silent = self._silence_counter >= self.SILENCE_FRAMES_TO_CONFIRM
        self._is_silent = is_silent

        # Skip chroma for silent frames (no piano sound)
        if is_silent:
            if self.on_chroma:
                try:
                    # Pass zero chroma for silent frames
                    zero_chroma = np.zeros(12, dtype=np.float32)
                    self.on_chroma(zero_chroma, 0.0, stability)
                except Exception as e:
                    logger.error(f"Chroma callback error (silent): {e}")
            return

        # ── Chroma extraction ─────────────────────────────────────────────────
        chroma = self.chroma_extractor.extract(frame)

        # ── Dispatch to callbacks ───────────────────────────────────────────
        if self.on_chroma:
            try:
                self.on_chroma(chroma, rms, stability)
            except Exception as e:
                logger.error(f"Chroma callback error: {e}")

    def _apply_highpass(self, audio: np.ndarray) -> np.ndarray:
        """Apply high-pass filter to remove low-frequency noise."""
        # scipy lfilter is faster for short signals than filtfilt (no phase shift)
        return lfilter(self._hp_b, self._hp_a, audio)