import React from 'react'
import { useAlignmentStore } from '../store/alignmentStore'

export const MappingPanel: React.FC = () => {
  const { alignments, staffs, removeAlignment, selectAlignment, editor } = useAlignmentStore()

  // Sort alignments by time for display
  const displayed = [...alignments].sort((a, b) => a.midiTime - b.midiTime)

  const getStaffLabel = (staffId: string) => {
    const staff = staffs.find(s => s.id === staffId)
    if (!staff) return staffId
    return `Page ${staff.page} Staff #${staffId.split('_')[1]}`
  }

  const handleDelete = (e: React.MouseEvent, id: string) => {
    e.stopPropagation()
    removeAlignment(id)
  }

  return (
    <div style={{ fontSize: 12 }}>
      <h4 style={{ margin: '0 0 8px 0', color: '#aaa' }}>Mappings ({alignments.length})</h4>
      {displayed.length === 0 ? (
        <div style={{ color: '#666', fontStyle: 'italic' }}>No alignments yet</div>
      ) : (
        <ul style={{ listStyle: 'none', padding: 0, margin: 0, maxHeight: 300, overflowY: 'auto' }}>
          {displayed.map(a => (
            <li
              key={a.id}
              style={{
                padding: '4px 8px',
                marginBottom: 4,
                background: editor.selectedAlignmentId === a.id ? '#333' : '#222',
                border: '1px solid #444',
                borderRadius: 3,
                cursor: 'pointer',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
              onClick={() => selectAlignment(a.id)}
            >
              <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                <span style={{ color: '#0af' }}>{getStaffLabel(a.staffId)}</span>
                <span style={{ color: '#aaa', marginLeft: 8 }}>→</span>
                <span style={{ color: '#0f0', marginLeft: 8 }}>{a.midiTime.toFixed(2)}s</span>
              </div>
              <button
                onClick={(e) => handleDelete(e, a.id)}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#f55',
                  cursor: 'pointer',
                  fontSize: 14,
                  padding: 0,
                  width: 20,
                  height: 20,
                }}
                title="Delete"
              >
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}