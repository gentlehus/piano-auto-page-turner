"""
JobManager - Manages YouTube transcription jobs.
"""

import uuid
import logging
from typing import Optional
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class Job:
    id: str
    job_type: str
    status: str = "pending"  # pending, downloading, transcribing, done, failed
    progress: float = 0.0
    result: Optional[dict] = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


class JobManager:
    """Manages background transcription jobs."""

    def __init__(self, task_queue):
        self.task_queue = task_queue
        self._jobs: dict[str, Job] = {}

    def create_job(self, job_type: str, **kwargs) -> str:
        """Create a new job."""
        job_id = str(uuid.uuid4())
        job = Job(id=job_id, job_type=job_type)
        self._jobs[job_id] = job
        logger.info(f"Job created: {job_id} ({job_type})")
        return job_id

    def update_job(self, job_id: str, status: str = None, progress: float = None,
                   result: dict = None, error: str = None):
        """Update job status."""
        job = self._jobs.get(job_id)
        if not job:
            return
        if status:
            job.status = status
        if progress is not None:
            job.progress = progress
        if result is not None:
            job.result = result
        if error is not None:
            job.error = error
        job.updated_at = datetime.utcnow()

    def get_job(self, job_id: str) -> Optional[dict]:
        """Get job info."""
        job = self._jobs.get(job_id)
        if not job:
            return None
        return {
            "id": job.id,
            "job_type": job.job_type,
            "status": job.status,
            "progress": job.progress,
            "result": job.result,
            "error": job.error,
            "created_at": job.created_at.isoformat(),
            "updated_at": job.updated_at.isoformat(),
        }

    def list_jobs(self) -> list:
        """List all jobs."""
        return [self.get_job(jid) for jid in self._jobs]