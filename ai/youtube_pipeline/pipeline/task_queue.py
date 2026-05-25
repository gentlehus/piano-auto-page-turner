"""
Task Queue

Simple async task queue for pipeline jobs.
"""

import asyncio
import uuid
import logging
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from enum import Enum

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Task:
    """Task data structure."""
    id: str
    url: str
    source_type: str = "youtube"  # "youtube" or "audio_file"
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    progress: int = 0
    stage: str = ""


class TaskQueue:
    """
    In-memory task queue with async processing.

    Features:
    - Simple FIFO queue
    - Status tracking
    - Progress updates
    """

    def __init__(self, max_workers: int = 2):
        """
        Initialize task queue.

        Args:
            max_workers: Maximum concurrent tasks
        """
        self.max_workers = max_workers
        self.tasks: Dict[str, Task] = {}
        self.queue: asyncio.Queue = asyncio.Queue()
        self.workers: list = []
        self.running = False
        self._cancelled: set = set()  # job_ids to cancel

    async def start(self):
        """Start worker tasks."""
        self.running = True
        for i in range(self.max_workers):
            worker = asyncio.create_task(self._worker(f"worker-{i}"))
            self.workers.append(worker)
        logger.info(f"TaskQueue started with {self.max_workers} workers")

    async def stop(self):
        """Stop all workers."""
        self.running = False
        for worker in self.workers:
            worker.cancel()
        logger.info("TaskQueue stopped")

    async def submit(self, url: str, source_type: str = "youtube", original_filename: str = "") -> str:
        """
        Submit a new task.

        Args:
            url: YouTube URL or local audio file path
            source_type: "youtube" or "audio_file"
            original_filename: Original filename (for audio_file jobs)

        Returns:
            task_id
        """
        task_id = str(uuid.uuid4())
        task = Task(id=task_id, url=url, source_type=source_type)
        self.tasks[task_id] = task

        await self.queue.put(task_id)
        logger.info(f"Task submitted: {task_id} (source={source_type})")
        return task_id

    async def _worker(self, name: str):
        """Worker coroutine."""
        logger.info(f"Worker {name} started")

        while self.running:
            try:
                task_id = await asyncio.wait_for(self.queue.get(), timeout=1.0)
                task = self.tasks[task_id]

                logger.info(f"Worker {name} processing {task_id}")
                await self._process_task(task)

                self.queue.task_done()

            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Worker {name} error: {e}")

    async def _process_task(self, task: Task):
        """Process a single task."""
        # Check if cancelled before starting
        if self.is_cancelled(task.id):
            task.status = TaskStatus.FAILED
            task.error = "Cancelled by user"
            return

        task.status = TaskStatus.PROCESSING

        try:
            # Import with full package path to ensure it resolves from any CWD
            import sys
            from pathlib import Path
            proj_root = Path(__file__).resolve().parent.parent.parent
            if str(proj_root) not in sys.path:
                sys.path.insert(0, str(proj_root))

            from ai.youtube_pipeline.pipeline.youtube_to_midi_pipeline import YouTubeToMidiPipeline

            pipeline = YouTubeToMidiPipeline(use_async=False)

            def progress_callback(percent, stage=None):
                task.progress = percent
                if stage:
                    task.stage = stage

            result = pipeline.process(
                task.url,
                job_id=task.id,
                progress_callback=progress_callback,
            )

            if result["status"] == "completed":
                task.status = TaskStatus.COMPLETED
                task.result = result
            else:
                task.status = TaskStatus.FAILED
                task.error = result.get("error")

        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = str(e)
            logger.exception(f"Task {task.id} failed")

    def get_task(self, task_id: str) -> Optional[Task]:
        """Get task by ID."""
        return self.tasks.get(task_id)

    async def cancel(self, task_id: str) -> bool:
        """
        Cancel a task if still pending.

        Returns True if cancelled, False if already processing/completed.
        """
        task = self.tasks.get(task_id)
        if task is None:
            return False
        if task.status == TaskStatus.PENDING:
            self._cancelled.add(task_id)
            task.status = TaskStatus.FAILED
            task.error = "Cancelled by user"
            return True
        # Already processing or done — can't cancel
        return False

    def is_cancelled(self, task_id: str) -> bool:
        """Check if task has been cancelled."""
        return task_id in self._cancelled