from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import os
import sys
from pathlib import Path

# Add project root to sys.path so 'ai' package can be imported
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.routes import router as api_router
from api.websocket import router as ws_router
from api.staff_routes import router as staff_router          # Staff detection (must register first!)
from api.alignment_routes import router as alignment_router  # Alignment persistence
from api.timeline_routes import router as timeline_router    # Timeline debug API
from services.audio_listener import AudioListener
from services.midi_timeline import MidiTimelineEngine
from services.score_follower import ScoreFollower

# Phase 1 imports
try:
    from ai.youtube_pipeline.pipeline.youtube_to_midi_pipeline import YouTubeToMidiPipeline
    from ai.youtube_pipeline.pipeline.task_queue import TaskQueue
    from ai.youtube_pipeline.pipeline.progress_tracker import ProgressTracker
    from ai.youtube_pipeline.pipeline.job_manager import JobManager
    PHASE1_AVAILABLE = True
except ImportError as e:
    print(f"[WARN] Phase 1 pipeline not available: {e}")
    PHASE1_AVAILABLE = False

# Global services
audio_listener = None
midi_timeline = None
score_follower = None
youtube_pipeline = None
task_queue = None
job_manager = None
progress_tracker = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global audio_listener, midi_timeline, score_follower
    global youtube_pipeline, task_queue, job_manager, progress_tracker

    print("[API] Starting up...")

    # Phase 0 services
    audio_listener = AudioListener()
    midi_timeline = MidiTimelineEngine()
    score_follower = ScoreFollower()

    from api.websocket import set_services as set_ws_services
    set_ws_services(audio_listener, midi_timeline, score_follower)

    # Timeline REST API
    from api.timeline_routes import set_timeline as set_tl_timeline
    set_tl_timeline(midi_timeline)

    # Phase 1 services (if available)
    if PHASE1_AVAILABLE:
        try:
            youtube_pipeline = YouTubeToMidiPipeline(
                cache_dir="data/cache/pipeline",
                output_dir="data/midi",
                use_async=True,
            )
            task_queue = TaskQueue(max_workers=2)
            job_manager = JobManager(task_queue)
            progress_tracker = ProgressTracker()

            await task_queue.start()
            print("[API] Task queue started")

            from api.routes import set_task_manager
            set_task_manager(task_queue, job_manager, progress_tracker)

            from api.websocket import set_progress_tracker as set_ws_progress_tracker
            set_ws_progress_tracker(progress_tracker)

            from api.websocket import set_services as set_ws_services
            set_ws_services(audio_listener, midi_timeline, score_follower)

            print("[API] Phase 1 pipeline initialized")
        except Exception as e:
            print(f"[ERROR] Failed to initialize Phase 1: {e}")

    print("[API] All services initialized")

    yield

    # Cleanup
    try:
        if audio_listener is not None and hasattr(audio_listener, 'stop'):
            await audio_listener.stop()
    except Exception:
        pass
    try:
        if task_queue is not None and hasattr(task_queue, 'stop'):
            await task_queue.stop()
    except Exception:
        pass
    print("[API] Shutdown complete")

app = FastAPI(
    title="Piano Auto Page Turner API",
    description="Real-time piano score following with automatic page turning",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers (order matters - more specific routes first)
app.include_router(api_router, prefix="/api")
app.include_router(staff_router, prefix="/api")     # Staff detection at /api/staffs/
app.include_router(alignment_router, prefix="/api") # Alignment at /api/alignment/
app.include_router(timeline_router, prefix="/api")  # Timeline debug at /api/timeline/
app.include_router(ws_router, prefix="")  # WebSocket at /ws

# Serve uploaded score files and cached data
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.getcwd(), "data"))
if os.path.isdir(DATA_DIR):
    app.mount("/data", StaticFiles(directory=DATA_DIR), name="data")
else:
    print(f"[WARN] DATA_DIR not found: {DATA_DIR}")

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "services": {
            "audio_listener": audio_listener is not None,
            "midi_timeline": midi_timeline is not None,
            "score_follower": score_follower is not None,
            "youtube_pipeline": youtube_pipeline is not None,
            "task_queue": task_queue is not None,
            "phase1_available": PHASE1_AVAILABLE,
        },
    }