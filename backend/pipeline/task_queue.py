"""
TaskQueue - Async task queue for background pipeline jobs.
"""

import asyncio
import uuid
from concurrent.futures import Future
from typing import Any, Callable, Optional
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class Task:
    id: str
    func: Callable
    args: tuple = field(default_factory=tuple)
    kwargs: dict = field(default_factory=dict)
    status: str = "pending"  # pending, running, done, failed
    result: Any = None
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None


class TaskQueue:
    """Async task queue with worker pool."""

    def __init__(self, max_workers: int = 2):
        self.max_workers = max_workers
        self._tasks: dict[str, Task] = {}
        self._running = False
        self._semaphore: Optional[asyncio.Semaphore] = None

    async def start(self):
        self._running = True
        self._semaphore = asyncio.Semaphore(self.max_workers)
        logger.info(f"TaskQueue started with {self.max_workers} workers")

    async def stop(self):
        self._running = False
        logger.info("TaskQueue stopped")

    def submit(self, func: Callable, *args, task_id: Optional[str] = None, **kwargs) -> str:
        """Submit a task and return its ID."""
        task_id = task_id or str(uuid.uuid4())
        task = Task(id=task_id, func=func, args=args, kwargs=kwargs)
        self._tasks[task_id] = task
        asyncio.create_task(self._run_task(task))
        logger.info(f"Task submitted: {task_id}")
        return task_id

    async def _run_task(self, task: Task):
        """Run a single task with semaphore."""
        if not self._running:
            return
        async with self._semaphore:
            task.status = "running"
            try:
                if asyncio.iscoroutinefunction(task.func):
                    result = await task.func(*task.args, **task.kwargs)
                else:
                    result = await asyncio.to_thread(task.func, *task.args, **task.kwargs)
                task.result = result
                task.status = "done"
                task.completed_at = datetime.utcnow()
                logger.info(f"Task done: {task.id}")
            except Exception as e:
                task.error = str(e)
                task.status = "failed"
                task.completed_at = datetime.utcnow()
                logger.error(f"Task failed: {task.id} - {e}")

    def get_status(self, task_id: str) -> Optional[dict]:
        """Get task status."""
        task = self._tasks.get(task_id)
        if not task:
            return None
        return {
            "id": task.id,
            "status": task.status,
            "result": task.result,
            "error": task.error,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "completed_at": task.completed_at.isoformat() if task.completed_at else None,
        }

    def list_tasks(self) -> list:
        """List all tasks."""
        return [self.get_status(tid) for tid in self._tasks]