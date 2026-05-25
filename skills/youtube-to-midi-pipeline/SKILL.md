---
name: youtube-to-midi-pipeline
description: >-
  Complete pipeline for converting YouTube videos to MIDI with async
  task queue, progress tracking via WebSocket, and multi-stage caching.
  Includes audio preprocessing, piano transcription, and chroma timeline
  generation for real-time score following.
tags: [audio, midi, youtube, transcription, async]
---

# YouTube → MIDI Pipeline Skill

## When to Use

Use this skill when you need to:
- Build a multi-stage AI/audio pipeline (download → preprocess → inference → output)
- Support long-running background jobs with WebSocket progress updates
- Implement cache-per-stage to avoid redundant work
- Integrate a complex new subsystem into an existing FastAPI backend
- Handle YouTube video download and audio extraction

## Architecture Pattern

### Stage Isolation

Each processing stage is independent with clear contracts:

```
Stage 1: Downloader (yt-dlp)         →  audio_file, metadata
Stage 2: Audio Converter (FFmpeg)    →  wav_file (16kHz mono)
Stage 3: Preprocessor (librosa)      →  normalized_audio
Stage 4: Transcriber (AI model)      →  note_events
Stage 5: Post-processor              →  cleaned_notes
Stage 6: MIDI Writer (pretty_midi)   →  output.mid
Stage 7: Chroma Generator            →  timeline.npz
```

Each stage should:
- Check for cached output before running
- Accept explicit input path, produce explicit output path
- Raise exceptions on failure (don't silently degrade)
- Log progress with stage name

### Cache Directory Structure

```
cache/
├── youtube/          # Downloaded audio (by video_id)
│   ├── {id}.json    # Metadata
│   └── {id}.m4a
├── wav/              # Converted WAV files
│   └── {id}.wav
├── normalized/       # Preprocessed audio
│   └── {id}_norm.wav
├── midi/             # Generated MIDI
│   └── {id}.mid
├── chroma/           # Chroma timelines
│   └── {id}.npz
└── pipeline/         # Intermediate stage outputs
    └── {stage}/
```

**Key Insight:** Cache at stage boundaries. Never re-run a stage if its output exists and is newer than input.

### Async Task Queue with Progress

For operations taking >5 seconds:
1. **Submit** → immediate return of `job_id`
2. **Queue** → asyncio.Queue with worker pool
3. **Track** → in-memory progress dict per job
4. **Push** → WebSocket callback on progress change
5. **Query** → `GET /jobs/{id}` endpoint

```python
class TaskQueue:
    async def submit(url) -> str: ...
    async def _worker(): ...  # consume queue

class ProgressTracker:
    async def update(job_id, percent, stage): ...
    def set_websocket(callback): ...  # push updates

class JobManager:
    def get_job(job_id) -> dict: ...
    async def cleanup_old_jobs(): ...
```

**Common Pitfall:** Don't store large results (like chroma arrays) in memory job dict. Store file paths and load on demand.

### Wrapper Pattern for Integration

When you have an existing FastAPI app and want to add a new complex subsystem:

```python
# In main.py lifespan
if MODULE_AVAILABLE:
    pipeline = FullPipeline()
    task_queue = TaskQueue()
    job_manager = JobManager(task_queue)
    progress_tracker = ProgressTracker()
    
    # Inject into routers
    from api.routes import set_managers
    set_managers(task_queue, job_manager, progress_tracker)
    
    from api.websocket import set_progress_tracker
    set_progress_tracker(progress_tracker)
```

In `routes.py`:

```python
# Global placeholders
task_queue = None
job_manager = None

def set_managers(tq, jm, pt):
    global task_queue, job_manager, progress_tracker
    task_queue = tq
    job_manager = jm
    progress_tracker = pt

@router.post("/endpoint")
async def handler(request):
    if job_manager:
        job_id = await job_manager.submit(request.url)
        return {"job_id": job_id}  # 202 Accepted
    else:
        # Fallback to sync
        return await legacy_handler(request)
```

### Common Gotchas

#### 1. Python Import Paths

When your package structure is:

```
project/
├── backend/
│   └── services/
│       └── wrapper.py
└── ai/
    └── youtube_pipeline/
        └── pipeline/
            └── core.py
```

**Wrong:**
```python
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "ai" / "youtube_pipeline"))
```

**Right:**
```python
pipeline_dir = Path(__file__).parents[2] / "ai" / "youtube_pipeline"
sys.path.insert(0, str(pipeline_dir))
```

`parents[0]` = immediate parent, `parents[1]` = grandparent, `parents[2]` = great-grandparent.

#### 2. Audio Sample Rate Mismatch

**Always** convert to 16kHz mono before feeding to piano_transcription_inference. The model was trained on 16kHz.

```python
ffmpeg_args = [
    '-i', input_path,
    '-ac', '1',      # mono
    '-ar', '16000',  # 16kHz
    output_path
]
```

#### 3. FFmpeg Silent Failures

FFmpeg returns non-zero but `subprocess.Popen` without `communicate()` hangs. Always:

```python
proc = await asyncio.create_subprocess_exec(
    *cmd,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
)
stdout, stderr = await proc.communicate()
if proc.returncode != 0:
    raise RuntimeError(f"FFmpeg failed: {stderr.decode()}")
```

#### 4. Librosa Load Returns Float32

Don't assume int16. Piano transcription expects float32 in [-1, 1].

```python
y, sr = librosa.load(path, sr=16000, mono=True)  # Returns float32 already normalized
```

#### 5. Progress Updates from Thread Pool

If using `loop.run_in_executor`, you cannot update async progress from the sync callback directly. Wrap with `asyncio.create_task`:

```python
def progress_callback(percent):
    if websocket_send:
        asyncio.create_task(websocket_send({
            "type": "progress_update",
            "payload": {"progress": percent}
        }))
```

## Dependencies

```toml
# pyproject.toml
dependencies = [
    "fastapi>=0.111.0",
    "uvicorn[standard]>=0.30.0",
    "websockets>=12.0",
    "pydantic>=2.7.0",
    "librosa>=0.10.2",
    "pretty-midi>=0.2.10",
    "numpy>=1.26.4",
    "scipy>=1.13.0",
    "yt-dlp>=2024.5.27",
    "soundfile>=0.12.1",
    "matplotlib>=3.8.0",
    "scikit-learn>=1.4.0",
]
```

External tools:
- `ffmpeg` (system package)
- `piano-transcription-inference` (pip install)

## Directory Layout

```
ai/youtube_pipeline/
├── __init__.py
├── downloader/
│   ├── __init__.py
│   └── youtube_downloader.py
├── audio/
│   ├── __init__.py
│   ├── ffmpeg_converter.py
│   ├── audio_normalizer.py
│   ├── silence_detector.py
│   └── waveform_generator.py
├── transcription/
│   ├── __init__.py
│   ├── piano_transcriber.py
│   ├── note_event_parser.py
│   ├── onset_refiner.py
│   └── pedal_processor.py
├── midi/
│   ├── __init__.py
│   ├── midi_writer.py
│   ├── midi_quantizer.py
│   ├── chroma_generator.py
│   └── midi_metadata.py
├── pipeline/
│   ├── __init__.py
│   ├── youtube_to_midi_pipeline.py
│   ├── task_queue.py
│   ├── progress_tracker.py
│   └── job_manager.py
└── tests/
```

## Performance Targets

| Metric | Target |
|--------|--------|
| Download + Convert + Transcribe (5min video) | < 2x realtime |
| Memory peak | < 4GB |
| Chroma generation (per minute of MIDI) | < 1 second |
| Cache hit speed | < 100ms |

## Example Usage

### Synchronous (simple)

```python
from ai.youtube_pipeline.pipeline.youtube_to_midi_pipeline import YouTubeToMidiPipeline

pipeline = YouTubeToMidiPipeline(
    cache_dir="data/cache",
    output_dir="data/midi"
)
result = pipeline.process("https://youtube.com/watch?v=...")
print(result["midi_path"], result["chroma_path"])
```

### Async with WebSocket Progress

```python
# In FastAPI route
job_id = await job_manager.submit(url)
return {"job_id": job_id}  # 202 Accepted

# Client subscribes via WS:
# {"type": "subscribe_job", "payload": {"job_id": "..."}}
# Server pushes: {"type": "progress_update", "payload": {"progress": 65, "stage": "Transcribing"}}
```

## Maintenance Notes

- **Model updates:** `piano_transcription_inference` releases new model sizes (tiny/small/medium/large). Update `PianoTranscriber.__init__` to change.
- **Cache invalidation:** Delete `data/cache/pipeline/*` to force reprocessing.
- **GPU support:** Model auto-detects CUDA. Ensure torch with CUDA is installed for speed.
- **Audio quality:** YouTube audio is often noisy. Consider adding denoising (e.g., `noisereduce` library) if transcription quality is poor.

## Related Skills

- `pdf-generation-v3-debugging` (similar multi-stage pipeline pattern)
- `annual-filing-api-debugging` (FastAPI integration pattern)
