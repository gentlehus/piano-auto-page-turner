"""
Progress Tracker

Track and report pipeline progress via WebSocket.
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class ProgressEvent:
    """Progress event data."""
    job_id: str
    timestamp: str
    progress: int
    stage: str
    message: str = ""


class ProgressTracker:
    """
    Track job progress and broadcast via WebSocket.

    Features:
    - Store progress per job
    - WebSocket callback support
    - History retention
    """

    def __init__(self, max_history: int = 1000):
        """
        Initialize tracker.

        Args:
            max_history: Max events to retain in memory
        """
        self.max_history = max_history
        self.progress: Dict[str, Dict[str, Any]] = {}  # job_id -> progress data
        self.history: list = []
        self.websocket_callback: Optional[Callable] = None
        self.lock = asyncio.Lock()

    def set_websocket(self, callback: Callable):
        """Set WebSocket callback for instant updates."""
        self.websocket_callback = callback

    async def update(
        self,
        job_id: str,
        progress: int,
        stage: str = "",
        message: str = "",
    ):
        """
        Update progress for a job.

        Args:
            job_id: Job identifier
            progress: 0-100 percentage
            stage: Current stage name
            message: Optional message
        """
        async with self.lock:
            self.progress[job_id] = {
                "job_id": job_id,
                "progress": progress,
                "stage": stage,
                "message": message,
                "timestamp": datetime.utcnow().isoformat(),
            }

            # Add to history
            event = ProgressEvent(
                job_id=job_id,
                timestamp=self.progress[job_id]["timestamp"],
                progress=progress,
                stage=stage,
                message=message,
            )
            self.history.append(event)

            # Trim history
            if len(self.history) > self.max_history:
                self.history = self.history[-self.max_history:]

        # Send WebSocket update
        if self.websocket_callback:
            try:
                await self.websocket_callback({
                    "type": "progress_update",
                    "payload": self.progress[job_id],
                })
            except Exception as e:
                logger.error(f"Failed to send WS update: {e}")

    def get_progress(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get current progress for job."""
        return self.progress.get(job_id)

    def clear_job(self, job_id: str):
        """Remove job from progress tracking."""
        if job_id in self.progress:
            del self.progress[job_id]