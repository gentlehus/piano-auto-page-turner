from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Dict, Set
import asyncio
import json
import logging

from services.audio_listener import AudioListener
from services.midi_timeline import MidiTimelineEngine
from services.score_follower import ScoreFollower

# Phase 1 imports (optional)
try:
    from ai.youtube_pipeline.pipeline.progress_tracker import ProgressTracker
    PHASE1_AVAILABLE = True
except ImportError:
    PHASE1_AVAILABLE = False
    ProgressTracker = None

logger = logging.getLogger(__name__)

router = APIRouter()


class ConnectionManager:
    """Manages WebSocket connections."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        # job_id -> set of WebSocket connections subscribed to that job
        self.job_subscriptions: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info(f"Client connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        # Remove from job subscriptions
        for job_id, subscribers in list(self.job_subscriptions.items()):
            if websocket in subscribers:
                subscribers.discard(websocket)
            if not subscribers:
                self.job_subscriptions.pop(job_id, None)
        logger.info(f"Client disconnected. Total: {len(self.active_connections)}")

    async def send_to_client(self, websocket: WebSocket, message: dict):
        """Send message to specific client."""
        try:
            await websocket.send_json(message)
        except Exception:
            self.disconnect(websocket)

    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients."""
        if self.active_connections:
            dead_connections = set()
            for connection in self.active_connections:
                try:
                    await connection.send_json(message)
                except Exception:
                    dead_connections.add(connection)
            self.active_connections -= dead_connections

    def subscribe_job(self, job_id: str, websocket: WebSocket):
        """Subscribe a WebSocket to job progress updates."""
        if job_id not in self.job_subscriptions:
            self.job_subscriptions[job_id] = set()
        self.job_subscriptions[job_id].add(websocket)
        logger.debug(f"Subscribed WebSocket to job {job_id}")

    def unsubscribe_job(self, job_id: str, websocket: WebSocket):
        """Unsubscribe from job updates."""
        if job_id in self.job_subscriptions:
            self.job_subscriptions[job_id].discard(websocket)
            if not self.job_subscriptions[job_id]:
                self.job_subscriptions.pop(job_id, None)

    async def broadcast_to_job(self, job_id: str, message: dict):
        """Broadcast message to all subscribers of a job."""
        if job_id in self.job_subscriptions:
            dead_subscribers = set()
            for ws in self.job_subscriptions[job_id]:
                try:
                    await ws.send_json(message)
                except Exception:
                    dead_subscribers.add(ws)
            self.job_subscriptions[job_id] -= dead_subscribers
            if not self.job_subscriptions[job_id]:
                self.job_subscriptions.pop(job_id, None)


manager = ConnectionManager()

# Global services
audio_listener: AudioListener | None = None
midi_timeline: MidiTimelineEngine | None = None
score_follower: ScoreFollower | None = None

# Phase 1 services
progress_tracker: ProgressTracker | None = None
job_manager = None


def set_services(audio: AudioListener, timeline: MidiTimelineEngine, follower: ScoreFollower):
    """Set global service instances from main.py. Also links follower to timeline."""
    global audio_listener, midi_timeline, score_follower
    audio_listener = audio
    midi_timeline = timeline
    score_follower = follower
    # Link follower to timeline so score_follower.timeline is not None
    if follower is not None and timeline is not None:
        follower.set_timeline(timeline)


def set_progress_tracker(tracker: ProgressTracker):
    """Set global progress tracker for job updates."""
    global progress_tracker
    progress_tracker = tracker


def set_job_manager(jm):
    """Set global job manager."""
    global job_manager
    job_manager = jm


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time communication.

    Message Types:
    === Client → Server ===
    - start_listening: Start audio capture
    - stop_listening: Stop audio capture
    - load_midi: Load a MIDI file
    - audio_data: Send chroma vector for score following
    - subscribe_job: Subscribe to job progress updates
    - get_job_status: Query job status

    === Server → Client ===
    - audio_state: Audio listening status
    - midi_loaded: MIDI timeline loaded
    - position_update: Score following position
    - progress_update: Job progress (for subscribed jobs)
    - error: Error notification
    """
    await manager.connect(websocket)

    try:
        while True:
            data = await websocket.receive_json()
            message_type = data.get("type")
            payload = data.get("payload", {})

            logger.info(f"Received WS: {message_type}")

            # === Job-related messages ===
            if message_type == "subscribe_job":
                job_id = payload.get("job_id")
                if job_id and PHASE1_AVAILABLE:
                    manager.subscribe_job(job_id, websocket)
                    # Send current progress if available
                    if progress_tracker:
                        current = progress_tracker.get_progress(job_id)
                        if current:
                            await manager.send_to_client(websocket, {
                                "type": "progress_update",
                                "payload": current,
                            })

            elif message_type == "get_job_status":
                job_id = payload.get("job_id")
                if job_id and job_manager:
                    job_info = job_manager.get_job(job_id)
                    if job_info:
                        await manager.send_to_client(websocket, {
                            "type": "job_status",
                            "payload": job_info,
                        })
                    else:
                        await manager.send_to_client(websocket, {
                            "type": "error",
                            "payload": {"message": f"Job {job_id} not found"},
                        })

            # === Audio listening ===
            elif message_type == "start_listening":
                if audio_listener:
                    # Push chroma + volume + stability to the client
                    async def push_chroma(chroma, volume, stability):
                        await manager.send_to_client(websocket, {
                            "type": "chroma_update",
                            "payload": {
                                "chroma": chroma.tolist() if hasattr(chroma, 'tolist') else list(chroma),
                                "volume": float(volume),
                                "stability": float(stability),
                            }
                        })

                    # Feed chroma to score follower (uses 2-arg .update interface)
                    def follower_chroma_callback(chroma, volume, stability):
                        if score_follower:
                            result = score_follower.update(chroma)
                            if result:
                                asyncio.create_task(manager.broadcast({
                                    "type": "position_update",
                                    "payload": result,
                                }))

                    # Broadcast audio state to all clients (includes stability)
                    _last_stability = 0.0

                    def combined_callback(chroma, volume, stability):
                        nonlocal _last_stability
                        _last_stability = stability
                        try:
                            loop = asyncio.get_running_loop()
                            loop.call_soon_threadsafe(
                                lambda: asyncio.create_task(
                                    push_chroma(chroma, volume, stability)
                                )
                            )
                        except RuntimeError:
                            pass
                        follower_chroma_callback(chroma, volume, stability)

                    await audio_listener.start_async(combined_callback)
                    await manager.broadcast({
                        "type": "audio_state",
                        "payload": {"isListening": True},
                    })

            elif message_type == "stop_listening":
                if audio_listener:
                    await audio_listener.stop_async()
                    await manager.broadcast({
                        "type": "audio_state",
                        "payload": {"isListening": False},
                    })

            # === MIDI loading ===
            elif message_type == "load_midi":
                midi_path = payload.get("path")
                if midi_path and midi_timeline:
                    success = midi_timeline.load_midi(midi_path)
                    await manager.broadcast({
                        "type": "midi_loaded" if success else "error",
                        "payload": {
                            "path": midi_path,
                            "totalPages": 1,
                            "success": success,
                        } if success else {"message": "Failed to load MIDI"},
                    })

            # === Score following ===
            elif message_type == "audio_data":
                if score_follower and payload.get("chroma"):
                    position = score_follower.update(payload["chroma"])
                    if position:
                        # Send only to sender to avoid flooding
                        await manager.send_to_client(websocket, {
                            "type": "position_update",
                            "payload": position,
                        })

            else:
                logger.warning(f"Unknown message type: {message_type}")

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)