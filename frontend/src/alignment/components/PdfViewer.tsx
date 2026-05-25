import React, { useRef, useEffect, useCallback } from 'react'
import { Stage, Layer } from 'react-konva'
import { usePdfRender } from '../hooks/usePdfRender'
import { useAlignmentStore } from '../store/alignmentStore'
import { useAutoScroll } from '../hooks/useAutoScroll'
import { StaffOverlay } from './StaffOverlay'

interface PdfViewerProps {
  // width/height are now deprecated — component auto-sizes via ResizeObserver
  width?: number
  height?: number
  /** Called when a staff region is clicked in adding mode */
  onStaffClick?: (staffId: string) => void
}

export const PdfViewer: React.FC<PdfViewerProps> = ({ width: _w, height: _h, onStaffClick }) => {
  const scrollRef = useRef<HTMLDivElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  const { pdfViewer, setCurrentPage } = useAlignmentStore()
  const project = useAlignmentStore(s => s.project)

  const pdfUrl = project?.pdfUrl || ''
  const pageNum = pdfViewer.currentPage
  const totalPages = pdfViewer.totalPages
  const zoom = pdfViewer.zoom

  const {
    canvasRef,
    renderedSize,
    loading,
    error,
    totalPages: pdfTotalPages,
  } = usePdfRender({ pdfUrl, pageNum, zoom })

  // Sync totalPages from pdf into store once known
  useEffect(() => {
    if (pdfTotalPages > 0) {
      setCurrentPage(Math.min(pageNum, pdfTotalPages))
    }
  }, [pdfTotalPages])

  // ── ResizeObserver: auto-fit to container ─────────────────────────────
  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const observer = new ResizeObserver(entries => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect
        // container is 100% of parent; let CSS handle sizing
        void width; void height
      }
    })
    observer.observe(container)
    return () => observer.disconnect()
  }, [])

  // ── Auto-scroll to current staff during playback ──────────────────────
  useAutoScroll(scrollRef)

  const containerStyle: React.CSSProperties = {
    width: '100%',
    height: '100%',
    overflow: 'auto',
    background: '#1a1a2e',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    position: 'relative',
  }

  const canvasStyle: React.CSSProperties = {
    margin: '20px auto',
    display: 'block',
    boxShadow: '0 4px 24px rgba(0,0,0,0.6)',
    minWidth: '200px',
  }

  // ── Render states ────────────────────────────────────────────────────
  if (!pdfUrl) {
    return (
      <div ref={containerRef} style={containerStyle}>
        <div style={{ color: '#64748b', marginTop: 80, textAlign: 'center' }}>
          No score loaded
        </div>
      </div>
    )
  }

  if (loading) {
    return (
      <div ref={containerRef} style={containerStyle}>
        <div style={{ color: '#93c5fd', marginTop: 80 }}>Loading PDF…</div>
      </div>
    )
  }

  if (error) {
    return (
      <div ref={containerRef} style={containerStyle}>
        <div style={{ color: '#fca5a5', marginTop: 80 }}>Error: {error}</div>
      </div>
    )
  }

  const canvasW = renderedSize?.width ?? 800
  const canvasH = renderedSize?.height ?? 1100
  const marginLeft = 20

  return (
    <div ref={containerRef} style={containerStyle}>
      <div ref={scrollRef} style={{ width: '100%', height: '100%', overflow: 'auto' }}>
        <div
          style={{
            display: 'inline-block',
            position: 'relative',
            padding: `${canvasH}px ${marginLeft}px 40px`,
            minWidth: canvasW + marginLeft * 2,
          }}
        >
          {/* PDF page canvas — always rendered so the ref is available before first render */}
          <canvas
            ref={canvasRef}
            width={renderedSize?.width ?? 800}
            height={renderedSize?.height ?? 1100}
            style={{
              ...canvasStyle,
              position: 'absolute',
              top: 20,
              left: marginLeft,
            }}
          />

          {/* Konva overlay for staff regions */}
          <Stage
            width={canvasW}
            height={canvasH}
            x={marginLeft}
            y={20}
            style={{
              position: 'absolute',
              top: 20,
              left: marginLeft,
              pointerEvents: 'auto',
            }}
          >
            <Layer>
              <StaffOverlay page={pageNum} renderedSize={renderedSize ?? { width: canvasW, height: canvasH }} onStaffClick={onStaffClick} />
            </Layer>
          </Stage>

          {/* Page navigation bar */}
          <div style={{
            position: 'absolute',
            bottom: 0,
            left: marginLeft,
            right: marginLeft,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '1rem',
            background: 'rgba(0,0,0,0.7)',
            padding: '6px 16px',
            borderRadius: '8px',
          }}>
            <button
              disabled={pageNum <= 1}
              onClick={() => setCurrentPage(pageNum - 1)}
              style={{
                padding: '4px 12px',
                background: pageNum <= 1 ? '#374151' : '#1e40af',
                color: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: pageNum <= 1 ? 'not-allowed' : 'pointer',
                fontSize: '0.85rem',
              }}
            >
              ← Prev
            </button>

            <span style={{ color: 'white', fontSize: '0.85rem' }}>
              Page <strong>{pageNum}</strong> / {totalPages || pdfTotalPages}
            </span>

            <button
              disabled={pageNum >= (totalPages || pdfTotalPages)}
              onClick={() => setCurrentPage(pageNum + 1)}
              style={{
                padding: '4px 12px',
                background: pageNum >= (totalPages || pdfTotalPages) ? '#374151' : '#1e40af',
                color: 'white',
                border: 'none',
                borderRadius: '4px',
                cursor: pageNum >= (totalPages || pdfTotalPages) ? 'not-allowed' : 'pointer',
                fontSize: '0.85rem',
              }}
            >
              Next →
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}