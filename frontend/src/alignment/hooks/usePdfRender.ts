import { useEffect, useRef, useState } from 'react'
import * as pdfjsLib from 'pdfjs-dist'

// Vite-compatible pdf.js 4.x worker setup
// The .mjs worker is bundled by Vite and served correctly
console.log('[usePdfRender] Setting up pdf.js worker')
pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url
).href

interface UsePdfRenderResult {
  canvasRef: React.RefObject<HTMLCanvasElement | null>
  /** Physical pixel dimensions of the rendered page */
  renderedSize: { width: number; height: number } | null
  loading: boolean
  error: string | null
  totalPages: number
}

interface UsePdfRenderParams {
  pdfUrl: string
  pageNum: number
  zoom: number
}

export const usePdfRender = ({
  pdfUrl,
  pageNum,
  zoom,
}: UsePdfRenderParams): UsePdfRenderResult => {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null)
  const [totalPages, setTotalPages] = useState(0)
  const [renderedSize, setRenderedSize] = useState<{ width: number; height: number } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // ── Load PDF document ─────────────────────────────────────────────────────
  useEffect(() => {
    if (!pdfUrl) return

    console.log('[usePdfRender] Loading PDF:', pdfUrl)

    let destroyed = false
    const loadingTask = pdfjsLib.getDocument({ url: pdfUrl })

    setLoading(true)
    setError(null)
    setRenderedSize(null)

    loadingTask.promise
      .then((doc) => {
        if (destroyed) { doc.destroy(); return }
        console.log('[usePdfRender] PDF loaded, numPages:', doc.numPages)
        setPdfDoc(doc)
        setTotalPages(doc.numPages)
      })
      .catch((err: unknown) => {
        if (destroyed) return
        const msg = err instanceof Error ? err.message : String(err)
        console.error('[usePdfRender] PDF load failed:', msg)
        setError(msg)
      })
      .finally(() => {
        if (!destroyed) setLoading(false)
      })

    return () => {
      destroyed = true
      loadingTask.destroy()
    }
  }, [pdfUrl])

  // ── Render a single page ───────────────────────────────────────────────────
  useEffect(() => {
    if (!pdfDoc || pageNum < 1 || pageNum > pdfDoc.numPages) {
      console.log('[usePdfRender] Skipping render: missing pdfDoc or invalid page', { pageNum, numPages: pdfDoc?.numPages })
      setRenderedSize(null)
      return
    }

    const canvas = canvasRef.current
    if (!canvas) {
      console.log('[usePdfRender] Canvas ref not available')
      return
    }

    console.log('[usePdfRender] Rendering page', pageNum)
    let cancelled = false

    pdfDoc.getPage(pageNum).then((page) => {
      if (cancelled) return

      const scale = zoom > 0 ? zoom : 1.0
      const viewport = page.getViewport({ scale })

      canvas.width = Math.floor(viewport.width)
      canvas.height = Math.floor(viewport.height)
      console.log('[usePdfRender] Canvas sized to', canvas.width, 'x', canvas.height)

      const renderContext = {
        canvasContext: canvas.getContext('2d')!,
        viewport,
      }

      page.render(renderContext as Parameters<typeof page.render>[0]).promise
        .then(() => {
          if (cancelled) return
          console.log('[usePdfRender] Render complete')
          setRenderedSize({ width: Math.floor(viewport.width), height: Math.floor(viewport.height) })
        })
        .catch((err: unknown) => {
          if (cancelled) return
          const msg = err instanceof Error ? err.message : String(err)
          console.error('[usePdfRender] Render failed:', msg)
          setError(msg)
        })
    })

    return () => { cancelled = true }
  }, [pdfDoc, pageNum, zoom])

  return { canvasRef, renderedSize, loading, error, totalPages }
}