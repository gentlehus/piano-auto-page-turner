/**
 * useAutoScroll
 *
 * Auto-scrolls a container to keep the current staff visible during playback.
 * Triggers when playback.currentTime changes to a new staff region.
 */

import { useEffect, useRef, useCallback } from 'react'
import { useAlignmentStore } from '../store/alignmentStore'

export function useAutoScroll(containerRef: React.RefObject<HTMLDivElement>) {
  const { staffs, alignments, playback } = useAlignmentStore()
  const lastActiveRef = useRef<string | null>(null)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const scrollToStaff = useCallback((staffId: string) => {
    const container = containerRef.current
    if (!container) return

    const staff = staffs.find(s => s.id === staffId)
    if (!staff) return

    // Konva stage offset (20px margin)
    const MARGIN = 20
    const { x, y, height } = staff.bbox

    const containerHeight = container.clientHeight
    const staffTop = y + MARGIN
    const staffBottom = staffTop + height

    // Scroll if staff is not fully visible in viewport
    const viewTop = container.scrollTop
    const viewBottom = viewTop + containerHeight

    const shouldScrollUp = staffTop < viewTop + height / 2
    const shouldScrollDown = staffBottom > viewBottom - height / 2

    if (shouldScrollUp) {
      container.scrollTo({ top: Math.max(0, staffTop - height), behavior: 'smooth' })
    } else if (shouldScrollDown) {
      container.scrollTo({ top: staffTop - containerHeight / 2, behavior: 'smooth' })
    }
  }, [containerRef, staffs])

  useEffect(() => {
    const currentTime = playback.currentTime
    if (!currentTime) return

    // Find current active staff
    const sortedAlignments = [...alignments].sort((a, b) => a.midiTime - b.midiTime)
    let activeStaffId: string | null = null
    for (const ap of sortedAlignments) {
      if (ap.midiTime <= currentTime) {
        activeStaffId = ap.staffId
      } else {
        break
      }
    }

    if (!activeStaffId || activeStaffId === lastActiveRef.current) return
    lastActiveRef.current = activeStaffId

    // Debounce rapid changes
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => {
      scrollToStaff(activeStaffId!)
    }, 150)

    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current)
    }
  }, [playback.currentTime, alignments, scrollToStaff])
}