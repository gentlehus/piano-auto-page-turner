import { useMemo } from 'react'
import { useAlignmentStore } from '../store/alignmentStore'

export const useTimeline = () => {
  const { timeline, project, setZoom, setViewRange, scrollToTime } = useAlignmentStore()

  const duration = useMemo(() => 
    project?.metadata.midiDuration || 300, 
    [project]
  )

  // Convert time (seconds) to pixels
  const timeToPixels = (time: number) => {
    return (time - timeline.viewStartTime) * timeline.zoomLevel
  }

  // Convert pixels to time (seconds)
  const pixelsToTime = (pixels: number) => {
    return timeline.viewStartTime + pixels / timeline.zoomLevel
  }

  // Zoom factor (e.g. 1.2 = +20%)
  const zoom = (factor: number) => {
    setZoom(timeline.zoomLevel * factor)
  }

  // Pan by pixels (delta)
  const pan = (deltaPixels: number) => {
    const deltaTime = deltaPixels / timeline.zoomLevel
    const newStart = timeline.viewStartTime + deltaTime
    const newEnd = timeline.viewEndTime + deltaTime

    // Clamp to [0, duration]
    if (newStart < 0) {
      setViewRange(0, newEnd - newStart)
    } else if (newEnd > duration) {
      setViewRange(duration - (newEnd - newStart), duration)
    } else {
      setViewRange(newStart, newEnd)
    }
  }

  // Fit entire duration
  const fitToDuration = () => {
    setViewRange(0, duration)
  }

  return {
    ...timeline,
    duration,
    timeToPixels,
    pixelsToTime,
    zoom,
    pan,
    fitToDuration,
    scrollToTime,
  }
}