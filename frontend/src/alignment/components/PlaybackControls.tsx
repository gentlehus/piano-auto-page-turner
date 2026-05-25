import React from 'react'
import { useAlignmentStore } from '../store/alignmentStore'

export const PlaybackControls: React.FC = () => {
  const { playback, togglePlay } = useAlignmentStore()

  return (
    <div style={{ marginBottom: 10, display: 'flex', alignItems: 'center', gap: 8 }}>
      <button
        onClick={togglePlay}
        style={{
          padding: '6px 12px',
          background: playback.isPlaying ? '#f44336' : '#4CAF50',
          color: 'white',
          border: 'none',
          borderRadius: 4,
          cursor: 'pointer',
        }}
      >
        {playback.isPlaying ? '⏸ Pause' : '▶ Play'}
      </button>

      <span style={{ color: '#ccc', fontSize: 12 }}>
        {playback.currentTime.toFixed(1)}s
      </span>

      <span style={{ color: '#ccc', fontSize: 12 }}>
        Tempo: {playback.tempo} BPM
      </span>
    </div>
  )
}