import React from 'react'
import { Rect, Text } from 'react-konva'
import { useAlignmentStore } from '../store/alignmentStore'

interface StaffOverlayProps {
  /** Current page number */
  page: number
  /** Physical pixel dimensions of the rendered PDF page */
  renderedSize: { width: number; height: number } | null
  /** Called when a staff region is clicked (only in adding mode) */
  onStaffClick?: (staffId: string) => void
}

export const StaffOverlay: React.FC<StaffOverlayProps> = ({ page, renderedSize, onStaffClick }) => {
  const { staffs, alignments, editor, playback, selectStaff } = useAlignmentStore()

  const pageStaffs = staffs.filter(s => s.page === page)

  // ── Active staff from playback time ─────────────────────────────────────
  const currentTime = playback.currentTime
  const sortedAlignments = [...alignments].sort((a, b) => a.midiTime - b.midiTime)
  let activeStaffId: string | null = null
  for (const ap of sortedAlignments) {
    if (ap.midiTime <= currentTime) {
      activeStaffId = ap.staffId
    }
  }

  const isAddingMode = editor.isAddingMode

  if (!renderedSize) return null

  return (
    <>
      {pageStaffs.map((staff) => {
        const isActive = staff.id === activeStaffId
        const isSelected = editor.selectedStaffId === staff.id
        const isClickable = isAddingMode || isSelected

        const bbox = staff.bbox
        const fill = isActive
          ? 'rgba(249, 115, 22, 0.20)'   // orange
          : isSelected
          ? 'rgba(59, 130, 246, 0.25)'  // blue
          : 'rgba(34, 197, 94, 0.10)'   // green

        const stroke = isActive
          ? '#f97316'
          : isSelected
          ? '#3b82f6'
          : '#22c55e'

        return (
          <Rect
            key={staff.id}
            x={bbox.x}
            y={bbox.y}
            width={bbox.width}
            height={bbox.height}
            fill={fill}
            stroke={stroke}
            strokeWidth={isActive ? 2.5 : isSelected ? 2 : 1}
            dash={isAddingMode && !isSelected ? [6, 3] : undefined}
            cornerRadius={3}
            onClick={() => {
              if (isClickable) {
                selectStaff(staff.id)
                if (isAddingMode && onStaffClick) {
                  onStaffClick(staff.id)
                }
              }
            }}
            opacity={0.85}
          />
        )
      })}

      {/* Page label */}
      <Text
        x={8}
        y={8}
        text={`p.${page}`}
        fontSize={12}
        fill="rgba(255,255,255,0.5)"
      />
    </>
  )
}