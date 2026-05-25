"""
Score Follower

Real-time score following using sliding window chroma matching.

Matches incoming chroma vectors against MIDI timeline to estimate
current position. Designed for real-time use with forward-only tracking.
"""

import numpy as np
import logging
from typing import Optional, Dict
from collections import deque

from services.midi_timeline import MidiTimelineEngine

logger = logging.getLogger(__name__)


class ScoreFollower:
    """
    Online score follower using sliding window chroma matching.

    Algorithm:
    1. Receive chroma vector from audio (40fps)
    2. Search for best matching position in timeline (with forward bias)
    3. Advance position only forward (never backward)
    4. Smooth output to reduce jitter
    5. Track confidence based on match quality

    Key properties:
    - Forward-only tracking (can't rewind, user can seek manually)
    - Warmup phase: first N frames search forward progressively with jump cap
    - After warmup: search window = current_position ± search_window
    - Large forward lookahead (3 seconds) to handle tempo variation

    Chroma-only limitation: repeated chord patterns (e.g. same B-major chord
    at measures 1 and 50) have near-identical chroma and cannot be distinguished
    by chroma alone. Real systems need rhythm/amplitude/octave features.
    """

    def __init__(
        self,
        timeline: Optional[MidiTimelineEngine] = None,
        search_window: int = 200,
        lookahead_window: int = 300,
        warmup_frames: int = 40,
        warmup_max_jump: int = 100,
        confidence_threshold: float = 0.3,
    ):
        """
        Initialize score follower.

        Args:
            timeline: MIDI timeline engine
            search_window: ±frames for local search around current position
            lookahead_window: Max frames to search ahead from current position
            warmup_frames: Number of frames to use progressive forward search
            warmup_max_jump: Maximum jump during warmup phase (frames)
            confidence_threshold: Minimum confidence to update position
        """
        self.timeline = timeline
        self.search_window = search_window
        self.lookahead_window = lookahead_window
        self.warmup_frames = warmup_frames
        self.warmup_max_jump = warmup_max_jump
        self.confidence_threshold = confidence_threshold

        # State
        self.current_frame: int = 0
        self.total_updates: int = 0

        # Smoothing
        self.position_history: deque = deque(maxlen=10)
        self.smooth_alpha: float = 0.4  # EMA smoothing factor

        # Confidence
        self.confidence: float = 0.0

    def set_timeline(self, timeline: MidiTimelineEngine):
        """Set MIDI timeline to follow."""
        self.timeline = timeline
        self.reset()

    def reset(self):
        """Reset follower state."""
        self.current_frame = 0
        self.total_updates = 0
        self.position_history.clear()
        self.confidence = 0.0

    def update(self, chroma: np.ndarray) -> Optional[Dict]:
        """
        Process incoming chroma vector and estimate current position.

        Args:
            chroma: 12-dimensional chroma vector from audio

        Returns:
            Position dict: {time, frame, confidence, smoothed_time} or None
        """
        self.total_updates += 1

        if self.timeline is None or not self.timeline.is_loaded:
            logger.warning("No timeline loaded")
            return None

        if self.timeline.chroma_timeline is None:
            return None

        if chroma is None or len(chroma) != 12:
            return None

        # Find best matching frame
        best_frame, best_cost = self._find_best_frame(chroma)

        # Update confidence
        self._update_confidence(best_frame, best_cost)

        # Update position (forward only, with jump limit during warmup)
        self._advance_position(best_frame)

        # Smooth position
        smoothed_frame = self._smooth_position()

        # Convert frame to time
        time = self._frame_to_time(smoothed_frame)

        return {
            "time": float(time),
            "frame": int(smoothed_frame),
            "raw_frame": int(best_frame),
            "confidence": float(self.confidence),
            "cost": float(best_cost),
        }

    def _find_best_frame(self, chroma: np.ndarray) -> tuple:
        """
        Find best matching frame in timeline using cosine similarity.

        Warmup strategy: search forward progressively with max jump limit.
        This prevents jumping to a wrong position when the same chord
        appears at multiple places in the MIDI (chroma-only ambiguity).

        After warmup: forward-only windowed search.
        """
        timeline = self.timeline.chroma_timeline
        n_frames = len(timeline)

        if self.total_updates <= self.warmup_frames:
            # === WARMUP PHASE ===
            # Search forward from 0, but cap max jump from current position.
            # This prevents the algorithm from jumping to a repeated chord
            # pattern that appears much later in the MIDI.
            search_start = 0
            search_end = min(n_frames, self.current_frame + self.warmup_max_jump + 1)

            logger.debug(f"[warmup {self.total_updates}/{self.warmup_frames}] "
                         f"searching [{search_start}, {search_end})")

        else:
            # === NORMAL PHASE ===
            # Forward-only windowed search: never search behind current position
            search_start = max(0, self.current_frame)
            search_end = min(n_frames, self.current_frame + self.lookahead_window + 1)

        # Compute cosine similarity for all frames in range
        best_idx = search_start
        best_sim = -1.0

        for i in range(search_start, search_end):
            frame_vec = timeline[i]
            # Skip zero frames (no notes at this position)
            if frame_vec.sum() < 0.01:
                continue
            sim = float(np.dot(chroma, frame_vec))
            if sim > best_sim:
                best_sim = sim
                best_idx = i

        # Convert similarity to cost (lower is better)
        cost = 1.0 - best_sim

        logger.debug(f"Best frame: {best_idx} (sim={best_sim:.3f}, cost={cost:.3f}, "
                     f"range=[{search_start}, {search_end}), updates={self.total_updates})")

        return best_idx, cost

    def _advance_position(self, best_frame: int):
        """
        Advance position to best_frame, but only forward (never backward).
        During warmup, also respect max jump limit to prevent huge mis-matches.
        """
        if best_frame > self.current_frame:
            self.current_frame = best_frame
            logger.debug(f"Advanced to frame {best_frame}")
        else:
            # Backward or same: don't go backward (forward-only tracking)
            # During warmup this might keep us at frame 0 — that's intentional
            # to prevent wrong jumps to repeated chord patterns
            logger.debug(f"Best frame {best_frame} <= current {self.current_frame}, "
                          f"Staying put (forward-only)")

    def _update_confidence(self, best_frame: int, cost: float):
        """
        Update confidence based on match quality.
        """
        raw_confidence = max(0.0, min(1.0, 1.0 - cost))
        forward_move = 1.0 if best_frame >= self.current_frame else 0.5
        warmup_bonus = 0.0 if self.total_updates <= self.warmup_frames else 0.2
        self.confidence = min(1.0, raw_confidence * forward_move + warmup_bonus)

    def _smooth_position(self) -> int:
        """
        Smooth position using exponential moving average.
        """
        self.position_history.append(self.current_frame)

        if len(self.position_history) == 0:
            return self.current_frame

        alpha = self.smooth_alpha
        smoothed = self.position_history[0]
        for frame in list(self.position_history)[1:]:
            smoothed = alpha * frame + (1 - alpha) * smoothed

        return int(round(smoothed))

    def _frame_to_time(self, frame: int) -> float:
        """Convert frame index to time in seconds."""
        if self.timeline is None or self.timeline.frame_to_time is None:
            return frame / 100.0
        frame = max(0, min(frame, len(self.timeline.frame_to_time) - 1))
        return float(self.timeline.frame_to_time[frame])

    def get_current_time(self) -> float:
        """Get current estimated time in seconds."""
        return self._frame_to_time(self.current_frame)

    def get_status(self) -> Dict:
        """Get current follower status."""
        return {
            "is_loaded": self.timeline is not None and self.timeline.is_loaded,
            "current_frame": self.current_frame,
            "current_time": self.get_current_time(),
            "confidence": self.confidence,
            "total_updates": self.total_updates,
            "warmup_complete": self.total_updates > self.warmup_frames,
        }