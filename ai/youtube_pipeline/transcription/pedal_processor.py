"""
Pedal Processor

Handle sustain pedal from MIDI or detect from audio.

Currently: placeholder for future pedal detection.
"""

import logging
from typing import List, Dict

logger = logging.getLogger(__name__)


class PedalProcessor:
    """
    Process sustain pedal information.

    Future:
    - Detect pedal from audio (onset density analysis)
    - Integrate with MIDI
    """

    def __init__(self):
        self.enabled = False

    def detect_from_audio(self, audio_path: str) -> List[Dict]:
        """
        Detect pedal changes from audio.

        Very basic heuristic: increased onset rate likely indicates pedal down.
        """
        # TODO: Implement real pedal detection
        logger.warning("Pedal detection not implemented")
        return []

    def merge_pedal_info(self, notes: List[Dict], pedal_events: List[Dict]) -> List[Dict]:
        """
        Merge pedal events with note list.

        Currently returns notes unchanged.
        """
        return notes