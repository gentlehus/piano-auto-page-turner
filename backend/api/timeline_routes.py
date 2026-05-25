"""
Timeline REST API — debug/query endpoints for MIDI timeline.

Registered in main.py alongside websocket routes.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/timeline", tags=["timeline"])

# Global timeline reference (set via set_timeline)
_midi_timeline = None


def set_timeline(timeline) -> None:
    """Inject the MidiTimelineEngine instance from main.py."""
    global _midi_timeline
    _midi_timeline = timeline


class TimeQuery(BaseModel):
    time: float


@router.get("/status")
def get_status():
    """Get current timeline load status and basic info."""
    if _midi_timeline is None:
        raise HTTPException(status_code=503, detail="Timeline service not initialized")
    return _midi_timeline.get_summary()


@router.get("/position/{time_seconds}")
def get_position(time_seconds: float):
    """
    Get full position info for a given time in seconds:
    - Beat index, measure number, beat within measure
    - Tempo, time signature
    """
    if _midi_timeline is None:
        raise HTTPException(status_code=503, detail="Timeline service not initialized")
    if not _midi_timeline.is_loaded:
        raise HTTPException(status_code=400, detail="No MIDI loaded")

    pos = _midi_timeline.get_position_info(time_seconds)
    return {"ok": True, "position": pos}


@router.get("/chroma/{time_seconds}")
def get_chroma_at(time_seconds: float, window: float = 0.0):
    """Get chroma vector at a specific time."""
    if _midi_timeline is None:
        raise HTTPException(status_code=503, detail="Timeline service not initialized")
    if not _midi_timeline.is_loaded:
        raise HTTPException(status_code=400, detail="No MIDI loaded")

    chroma = _midi_timeline.get_chroma_at_time(time_seconds, window=window)
    if chroma is None:
        raise HTTPException(status_code=404, detail=f"No chroma at time {time_seconds}")
    return {"ok": True, "time": time_seconds, "chroma": chroma.tolist()}


@router.get("/notes")
def get_notes(start: float = 0.0, end: float = 10.0):
    """Get note events in a time range (for debugging)."""
    if _midi_timeline is None:
        raise HTTPException(status_code=503, detail="Timeline service not initialized")
    if not _midi_timeline.is_loaded:
        raise HTTPException(status_code=400, detail="No MIDI loaded")

    notes = _midi_timeline.get_note_events_in_range(start, end)
    return {"ok": True, "start": start, "end": end, "count": len(notes), "notes": notes}


@router.get("/beats")
def get_beats():
    """Get all beat times (for debugging)."""
    if _midi_timeline is None:
        raise HTTPException(status_code=503, detail="Timeline service not initialized")
    if not _midi_timeline.is_loaded or _midi_timeline.beat_times is None:
        raise HTTPException(status_code=400, detail="No MIDI loaded")

    return {
        "ok": True,
        "beats": _midi_timeline.beat_times.tolist(),
        "measures": _midi_timeline.measure_starts.tolist(),
        "tempo": _midi_timeline.tempo,
        "time_signature": _midi_timeline.time_signature,
    }