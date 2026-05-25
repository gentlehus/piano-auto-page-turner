from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Literal, Optional
import os
import uuid
import aiofiles

from services.youtube_pipeline import YouTubePipeline
from services.midi_processor import MidiProcessor
from services.audio_file_pipeline import AudioFilePipeline

from typing import TYPE_CHECKING

# Phase 1 async support - separate flag from type import
PHASE1_ASYNC_AVAILABLE = False
if TYPE_CHECKING:
    from ai.youtube_pipeline.pipeline.task_queue import TaskQueue
    from ai.youtube_pipeline.pipeline.job_manager import JobManager
    from ai.youtube_pipeline.pipeline.progress_tracker import ProgressTracker
else:
    # Try real import at runtime to set flag
    try:
        from ai.youtube_pipeline.pipeline.task_queue import TaskQueue
        from ai.youtube_pipeline.pipeline.job_manager import JobManager
        from ai.youtube_pipeline.pipeline.progress_tracker import ProgressTracker
        PHASE1_ASYNC_AVAILABLE = True
    except ImportError:
        pass

# Type aliases for runtime use (avoid NameError when PHASE1_ASYNC_AVAILABLE=False)
if PHASE1_ASYNC_AVAILABLE:
    from ai.youtube_pipeline.pipeline.task_queue import TaskQueue
    from ai.youtube_pipeline.pipeline.job_manager import JobManager
    from ai.youtube_pipeline.pipeline.progress_tracker import ProgressTracker
else:
    TaskQueue = None  # type: ignore
    JobManager = None  # type: ignore
    ProgressTracker = None  # type: ignore

router = APIRouter()

# Initialize pipelines
youtube_pipeline = YouTubePipeline()
midi_processor = MidiProcessor()
audio_pipeline = AudioFilePipeline()

# Phase 1: Async task manager (set from main.py)
task_queue: Optional[TaskQueue] = None
job_manager: Optional[JobManager] = None
progress_tracker: Optional[ProgressTracker] = None


def set_task_manager(tq: TaskQueue, jm: JobManager, pt: ProgressTracker):
    """Set task manager from main.py."""
    global task_queue, job_manager, progress_tracker
    task_queue = tq
    job_manager = jm
    progress_tracker = pt


class YouTubeTranscribeRequest(BaseModel):
    url: str


class YouTubeTranscribeResponse(BaseModel):
    job_id: str | None = None
    status: Literal["submitted", "processing", "done", "error"]
    midi: str | None = None
    metadata: dict | None = None
    error: str | None = None


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress: int = 0
    stage: str = ""
    result: Optional[dict] = None
    error: Optional[str] = None


@router.post("/youtube/transcribe")
async def transcribe_youtube(request: YouTubeTranscribeRequest):
    """
    Transcribe a YouTube video to MIDI.

    If async pipeline is available, submit as background job and return job_id.
    Otherwise, process synchronously (legacy mode).
    """
    try:
        # Use async task queue if available
        if PHASE1_ASYNC_AVAILABLE and job_manager:
            job_id = await job_manager.submit(request.url)
            return YouTubeTranscribeResponse(
                status="submitted",
                job_id=job_id,
            )
        else:
            # Synchronous processing (legacy)
            result = await youtube_pipeline.transcribe(request.url)
            return YouTubeTranscribeResponse(
                status="done",
                midi=result.get("midi_path"),
                metadata=result.get("metadata"),
            )

    except Exception as e:
        return YouTubeTranscribeResponse(
            status="error",
            error=str(e),
        )


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str) -> JobStatusResponse:
    """
    Get status of a background job.

    Returns job info including progress and result if completed.
    """
    if job_manager:
        job = job_manager.get_job(job_id)
        if job:
            return JobStatusResponse(**job)

    raise HTTPException(status_code=404, detail="Job not found")


@router.get("/jobs")
async def list_jobs():
    """List all jobs with current status."""
    if job_manager:
        return {"jobs": job_manager.list_jobs()}
    return {"jobs": []}


@router.post("/youtube/cancel/{job_id}")
async def cancel_job(job_id: str):
    """Cancel a pending or running transcription job."""
    if job_manager and task_queue:
        cancelled = await task_queue.cancel(job_id)
        if cancelled:
            return {"status": "cancelled", "job_id": job_id}
        # Check if job exists but is already running/processing
        task = task_queue.get_task(job_id) if task_queue else None
        if task:
            return {"status": "cannot_cancel", "job_id": job_id, "reason": "already_running_or_completed"}
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    raise HTTPException(status_code=503, detail="Job manager not available")


@router.post("/scores/upload")
async def upload_score(file: UploadFile = File(...)):
    """
    Upload a score file (PDF or image).

    Returns metadata about the uploaded file for rendering.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    score_id = str(uuid.uuid4())
    ext = os.path.splitext(file.filename)[1].lower()

    if ext == ".pdf":
        file_type = "pdf"
    elif ext in [".png", ".jpg", ".jpeg", ".webp"]:
        file_type = "image"
    else:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Use PDF or image (PNG/JPG/WebP)"
        )

    scores_base = os.environ.get("DATA_DIR", os.path.join(os.getcwd(), "data"))
    upload_dir = os.path.join(scores_base, "scores", score_id)
    os.makedirs(upload_dir, exist_ok=True)

    file_path = os.path.join(upload_dir, f"score{ext}")
    async with aiofiles.open(file_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    return JSONResponse({
        "id": score_id,
        "type": file_type,
        "filename": file.filename,
        "url": f"/data/scores/{score_id}/score{ext}",
    })


@router.get("/scores/{score_id}")
async def get_score(score_id: str):
    """Get metadata for a score."""
    # TODO: Implement score metadata lookup
    return {"id": score_id, "status": "not_implemented"}


@router.delete("/scores/{score_id}")
async def delete_score(score_id: str):
    """Delete a score."""
    # TODO: Implement score deletion
    return {"status": "deleted", "id": score_id}


@router.post("/audio/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """
    Transcribe a local audio file (WAV, MP3, FLAC, M4A, OGG, AAC) to MIDI.

    Accepts audio file upload and processes through the audio pipeline.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    ext = os.path.splitext(file.filename)[1].lower()
    supported_formats = ['.wav', '.mp3', '.flac', '.m4a', '.ogg', '.aac', '.opus']
    if ext not in supported_formats:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format. Use: {', '.join(supported_formats)}"
        )

    # Save uploaded file to temp location
    audio_id = str(uuid.uuid4())
    scores_base = os.environ.get("DATA_DIR", os.path.join(os.getcwd(), "data"))
    upload_dir = os.path.join(scores_base, "audio", audio_id)
    os.makedirs(upload_dir, exist_ok=True)

    file_path = os.path.join(upload_dir, f"audio{ext}")
    async with aiofiles.open(file_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    try:
        # Process through audio pipeline
        result = audio_pipeline.process(
            audio_path=str(file_path),
            job_id=audio_id,
            original_filename=file.filename,
        )

        if result.get("status") == "completed":
            return JSONResponse({
                "status": "done",
                "midi_path": result.get("midi_path"),
                "metadata": result.get("metadata"),
            })
        else:
            raise HTTPException(status_code=500, detail=result.get("error", "Processing failed"))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))