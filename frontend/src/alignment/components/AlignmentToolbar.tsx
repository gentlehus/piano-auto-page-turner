import React from 'react'
import { useAlignmentStore } from '../store/alignmentStore'

export const AlignmentToolbar: React.FC = () => {
  const { editor, alignments, setAddingMode, clearAlignments } = useAlignmentStore()
  const isAdding = editor.isAddingMode

  return (
    <div style={{
      display: 'flex',
      alignItems: 'center',
      gap: 8,
      padding: '8px 12px',
      background: '#16213e',
      borderBottom: '1px solid #0f3460',
      flexShrink: 0,
    }}>
      {/* Add Alignment toggle */}
      <button
        onClick={() => setAddingMode(!isAdding)}
        style={{
          padding: '6px 14px',
          background: isAdding ? '#f97316' : '#1e40af',
          color: 'white',
          border: 'none',
          borderRadius: 6,
          cursor: 'pointer',
          fontSize: '0.8rem',
          fontWeight: 600,
        }}
      >
        {isAdding ? '✓ Adding...' : '+ Add Alignment'}
      </button>

      {/* Clear all */}
      <button
        onClick={clearAlignments}
        disabled={alignments.length === 0}
        style={{
          padding: '6px 14px',
          background: 'transparent',
          color: alignments.length > 0 ? '#f87171' : '#4b5563',
          border: '1px solid #4b5563',
          borderRadius: 6,
          cursor: alignments.length > 0 ? 'pointer' : 'not-allowed',
          fontSize: '0.8rem',
        }}
      >
        Clear All ({alignments.length})
      </button>

      {/* Instruction hint */}
      <span style={{
        marginLeft: 8,
        color: isAdding ? '#fbbf24' : '#64748b',
        fontSize: '0.75rem',
        fontStyle: 'italic',
      }}>
        {isAdding
          ? '▶ Play MIDI then click a staff region to map it to the current time'
          : alignments.length < 2
          ? 'Add ≥2 alignment points for linear interpolation'
          : `${alignments.length} mappings active`}
      </span>
    </div>
  )
}