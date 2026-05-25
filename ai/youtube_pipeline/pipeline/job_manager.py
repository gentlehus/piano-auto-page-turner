"""
Job Manager

High-level job lifecycle management.

Features:
- Job submission and tracking
- Status queries
- Automatic cleanup
- Result storage
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class JobManager:
    """
    Manage long-running pipeline jobs.

    Stores:
    - Job metadata
    - Results
    - Progress history
    """

    def __init__(
        self,
        task_queue,
        results_dir: str = "data/cache/jobs",
        retention_days: int = 7,
    ):
        """
        Initialize job manager.

        Args:
            task_queue: TaskQueue instance
            results_dir: Directory for job results
            retention_days: Days to retain completed jobs
        """
        self.task_queue = task_queue
        self.results_dir = Path(results_dir)
        self.retention_days = retention_days
        self.results_dir.mkdir(parents=True, exist_ok=True)

        # In-memory job state
        self.jobs: Dict[str, Dict[str, Any]] = {}

    async def submit(self, url: str) -> str:
        """
        Submit new job.

        Args:
            url: YouTube URL

        Returns:
            job_id
        """
        job_id = await self.task_queue.submit(url)

        # Record job metadata
        self.jobs[job_id] = {
            "job_id": job_id,
            "url": url,
            "submitted_at": datetime.utcnow().isoformat(),
            "status": "pending",
        }

        return job_id

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """
        Get job status and result.

        Args:
            job_id: Job identifier

        Returns:
            Job data dict or None
        """
        # Check memory first
        if job_id in self.jobs:
            job = self.jobs[job_id].copy()

            # Check task status from queue
            task = self.task_queue.get_task(job_id)
            if task:
                job["status"] = task.status.value
                job["progress"] = task.progress
                if task.result:
                    job["result"] = task.result
                if task.error:
                    job["error"] = task.error

            return job

        # Check disk cache
        job_file = self.results_dir / f"{job_id}.json"
        if job_file.exists():
            with open(job_file, 'r') as f:
                return json.load(f)

        return None

    async def cleanup_old_jobs(self):
        """Clean up jobs older than retention period."""
        cutoff = datetime.utcnow() - timedelta(days=self.retention_days)

        to_remove = []
        for job_id, job in self.jobs.items():
            submitted = datetime.fromisoformat(job["submitted_at"])
            if submitted < cutoff:
                to_remove.append(job_id)

        for job_id in to_remove:
            del self.jobs[job_id]
            job_file = self.results_dir / f"{job_id}.json"
            if job_file.exists():
                job_file.unlink()

        logger.info(f"Cleaned up {len(to_remove)} old jobs")

    def save_result(self, job_id: str, result: Dict[str, Any]):
        """Save job result to disk."""
        job_file = self.results_dir / f"{job_id}.json"
        with open(job_file, 'w') as f:
            json.dump(result, f, indent=2)
        logger.info(f"Job result saved: {job_file}")

    async def cancel(self, job_id: str) -> bool:
        """
        Cancel a job if still pending.

        Returns True if cancelled, False if already processing/completed.
        """
        return await self.task_queue.cancel(job_id)

    def list_jobs(self) -> list:
        """
        Return all jobs (in-memory only, not disk).

        Returns list of job dicts with current status from task queue.
        """
        result = []
        for job_id, job in self.jobs.items():
            task = self.task_queue.get_task(job_id)
            entry = job.copy()
            if task:
                entry["status"] = task.status.value
                entry["progress"] = task.progress
                entry["stage"] = task.stage
            result.append(entry)
        return result