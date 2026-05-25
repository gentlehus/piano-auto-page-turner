"""
ProgressTracker - Track and broadcast progress updates via WebSocket.
"""

import uuid
import logging
from typing import Optional, Callable, Any
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class ProgressEvent:
    event_id: str
    event_type: str  # job_started, job_progress, job_done, job_failed
    job_id: str
    job_type: str
    progress: float
    message: str
    data: Optional[dict] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


class ProgressTracker:
    """Track progress and notify subscribers."""

    def __init__(self):
        self._events: list[ProgressEvent] = []
        self._max_events = 1000
        self._listeners: list[Callable] = []

    def add_listener(self, callback: Callable[[ProgressEvent], None]):
        """Add a progress listener callback."""
        self._listeners.append(callback)

    def remove_listener(self, callback: Callable):
        """Remove a progress listener."""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def emit(self, event_type: str, job_id: str, job_type: str,
             progress: float, message: str, data: dict = None):
        """Emit a progress event."""
        event = ProgressEvent(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            job_id=job_id,
            job_type=job_type,
            progress=progress,
            message=message,
            data=data,
        )
        self._events.append(event)
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events:]

        # Notify listeners
        for listener in self._listeners:
            try:
                listener(event)
            except Exception as e:
                logger.error(f"Progress listener error: {e}")

        logger.debug(f"Progress: [{job_id}] {progress:.0%} - {message}")

    def get_events(self, job_id: Optional[str] = None, limit: int = 100) -> list:
        """Get recent events, optionally filtered by job_id."""
        events = self._events
        if job_id:
            events = [e for e in events if e.job_id == job_id]
        return events[-limit:]

    def get_job_summary(self, job_id: str) -> Optional[dict]:
        """Get the latest state summary for a job."""
        events = self.get_events(job_id=job_id, limit=100)
        if not events:
            return None
        latest = events[-1]
        return {
            "job_id": job_id,
            "status": latest.event_type,
            "progress": latest.progress,
            "message": latest.message,
            "data": latest.data,
            "timestamp": latest.timestamp.isoformat(),
        }