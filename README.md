# Piano Auto Page Turner (PAPT)

A real-time piano score following system with automatic page turning.

## Architecture

```
┌─────────────────┐     WebSocket      ┌─────────────────┐
│   React UI      │◄─────────────────►│   FastAPI WS    │
│  (Canvas/PDF)   │                    │  Score Engine   │
└─────────────────┘                    └────────┬────────┘
                                                │
              ┌─────────────────────────────────┼─────────────────┐
              │                                 │                 │
              ▼                                 ▼                 ▼
    ┌─────────────────┐             ┌─────────────────┐  ┌─────────────────┐
    │  YouTube → MIDI │             │  Realtime DTW   │  │  MIDI Timeline  │
    │    Pipeline     │             │  Score Following│  │    Engine      │
    └─────────────────┘             └─────────────────┘  └─────────────────┘
                                                               ▲
                                                               │
                                                     ┌─────────────────┐
                                                     │  MIDI Files     │
                                                     └─────────────────┘
```

## Development Phases

| Phase | Name | Duration | Status |
|-------|------|----------|--------|
| 0 | Project Infrastructure | 1 week | ✅ In Progress |
| 1 | YouTube → MIDI Pipeline | 2 weeks | ⏳ Pending |
| 2 | MIDI Timeline Engine | 1 week | ⏳ Pending |
| 3 | Realtime Audio Listening | 2 weeks | ⏳ Pending |
| 4 | Real-time DTW Following | 3 weeks | ⏳ Pending |
| 5 | Score Display & Auto-scroll | 2 weeks | ⏳ Pending |
| 6 | Auto Page Turning | 1 week | ⏳ Pending |
| 7 | Electron Linux Build | 1 week | ⏳ Pending |

## Tech Stack

- **Frontend**: React + Vite + TypeScript + Konva.js
- **Backend**: FastAPI + Python 3.12
- **AI/DSP**: PyTorch + librosa + piano_transcription_inference
- **Desktop**: Electron
- **Audio**: FFmpeg + sounddevice + PortAudio

## Quick Start

### Development Mode

```bash
# Start backend
cd backend
uv sync
uv run uvicorn api.main:app --reload --port 8000

# Start frontend (new terminal)
cd frontend
pnpm install
pnpm dev
```

### Docker Mode

```bash
docker compose up --build
```

## Project Structure

```
piano-auto-page-turner/
├── frontend/          # React UI
├── backend/           # FastAPI API
├── ai/                # AI pipelines
├── data/              # Score/MIDI cache
├── scripts/           # Utility scripts
└── docs/              # Documentation
```

## Performance Targets

| Metric | Target |
|--------|--------|
| Audio Latency | < 100ms |
| Score Following Latency | < 150ms |
| Page Turn Advance | 1-2 seconds |
| CPU Usage | < 30% |
| Memory | < 2GB |

## License

MIT