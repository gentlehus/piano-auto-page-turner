import React from 'react'
import { useTimeline } from '../hooks/useTimeline'
import { useAlignmentStore } from '../store/alignmentStore'

export const MidiTimeline: React.FC = () => {
  const { timeline, duration, timeToPixels, pixelsToTime } = useTimeline()
  const { playback, alignments } = useAlignmentStore()

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const x = e.clientX - rect.left
    const time = pixelsToTime(x)
    // Could emit an event or call a store action
    // For now, we'll just log
    console.log('Timeline clicked, time:', time)
  }

  // Generate tick marks every 10 seconds
  const ticks = []
  for (let t = 0; t <= duration; t += 10) {
    const x = timeToPixels(t)
    ticks.push(
      <div
        key={t}
        style={{
          position: 'absolute',
          left: x,
          top: 0,
          bottom: 0,
          width: 1,
          background: '#666',
        }}
      >
        <span style={{
          position: 'absolute',
          top: 2,
          left: 2,
          fontSize: 10,
          color: '#aaa',
          transform: 'translateX(-50%)',
        }}>
          {t}s
        </span>
      </div>
    )
  }

  return (
    <div
      className="midi-timeline"
      style={{
        height: 60,
        background: '#1a1a1a',
        position: 'relative',
        cursor: 'pointer',
        overflow: 'hidden',
        marginTop: 8,
        border: '1px solid #333',
      }}
      onClick={handleClick}
    >
      {/* Ticks */}
      {ticks}

      {/* Alignment markers */}
      {alignments.map(a => {
        const x = timeToPixels(a.midiTime)
        return (
          <div
            key={a.id}
            style={{
              position: 'absolute',
              left: x,
              top: 0,
              bottom: 0,
              width: 2,
              background: 'rgba(255, 215, 0, 0.7)',
              zIndex: 1,
            }}
            title={`Staff ${a.staffId} at ${a.midiTime.toFixed(2)}s`}
          />
        )
      })}

      {/* Playhead */}
      <div
        style={{
          position: 'absolute',
          left: timeToPixels(playback.currentTime),
          top: 0,
          bottom: 0,
          width: 2,
          background: 'red',
          zIndex: 2,
        }}
      />

      {/* Current time label */}
      <div style={{
        position: 'absolute',
        top: 4,
        left: timeToPixels(playback.currentTime) + 6,
        fontSize: 10,
        color: 'red',
        whiteSpace: 'nowrap',
      }}>
        {playback.currentTime.toFixed(2)}s
      </div>
    </div>
  )
}