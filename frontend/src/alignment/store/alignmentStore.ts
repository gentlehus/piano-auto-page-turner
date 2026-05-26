import { create } from 'zustand'
import type {
  AlignmentProject,
  StaffRegion,
  AlignmentPoint,
  PlaybackState,
  TimelineState,
  PdfViewerState,
  AlignmentEditorState,
} from '../types/alignment'

const defaultPlayback: PlaybackState = {
  isPlaying: false,
  currentTime: 0,
  tempo: 120,
  loopStart: null,
  loopEnd: null,
  audioPlaybackUrl: null,
}

const defaultTimeline: TimelineState = {
  zoomLevel: 100,
  viewStartTime: 0,
  viewEndTime: 60,
  scrollPosition: 0,
}

const defaultPdfViewer: PdfViewerState = {
  currentPage: 1,
  totalPages: 1,
  zoom: 1,
  scrollX: 0,
  scrollY: 0,
}

const defaultEditor: AlignmentEditorState = {
  selectedStaffId: null,
  selectedAlignmentId: null,
  hoveredStaffId: null,
  isAddingMode: false,
}

interface AlignmentStore {
  // Project
  project: AlignmentProject | null
  setProject: (project: AlignmentProject | null) => void
  updateProjectMetadata: (updates: Partial<AlignmentProject['metadata']>) => void

  // Staffs
  staffs: StaffRegion[]
  setStaffs: (staffs: StaffRegion[]) => void
  addStaff: (staff: StaffRegion) => void
  removeStaff: (id: string) => void
  sortStaffsByPosition: () => void

  // Alignments
  alignments: AlignmentPoint[]
  addAlignment: (alignment: Omit<AlignmentPoint, 'id' | 'createdAt'>) => string
  updateAlignment: (id: string, updates: Partial<AlignmentPoint>) => void
  removeAlignment: (id: string) => void
  clearAlignments: () => void
  sortAlignmentsByTime: () => void

  // Interpolation
  getInterpolatedTime: (staffId: string) => number | null
  getAllInterpolatedTimes: () => Map<string, number>

  // Auto-alignment
  generateAutoAlignments: (midiDuration: number) => number

  // Playback
  playback: PlaybackState
  setPlaying: (playing: boolean) => void
  setCurrentTime: (time: number) => void
  setTempo: (tempo: number) => void
  setAudioPlaybackUrl: (url: string | null) => void
  togglePlay: () => void

  // Timeline
  timeline: TimelineState
  setZoom: (zoom: number) => void
  setViewRange: (start: number, end: number) => void
  scrollToTime: (time: number) => void

  // PDF Viewer
  pdfViewer: PdfViewerState
  setCurrentPage: (page: number) => void
  setPdfZoom: (zoom: number) => void
  setPdfScroll: (x: number, y: number) => void

  // Editor
  editor: AlignmentEditorState
  selectStaff: (staffId: string | null) => void
  selectAlignment: (id: string | null) => void
  setAddingMode: (enabled: boolean) => void

  // Validation
  validationErrors: any[]
  validate: () => void

  // Persistence
  saveProject: () => Promise<void>
  loadProject: (projectId: string) => Promise<void>
  exportAlignments: () => string
  importAlignments: (json: string) => void
}

// Helper: sort alignments by midiTime
const sortAlignmentsByTime = (alignments: AlignmentPoint[]): AlignmentPoint[] => {
  return [...alignments].sort((a, b) => a.midiTime - b.midiTime)
}

// Helper: linear regression interpolation across staff order
const computeLinearInterpolation = (
  staffs: StaffRegion[],
  alignments: AlignmentPoint[]
): Map<string, number> => {
  const result = new Map<string, number>()

  // Sort staffs by page then y (top to bottom)
  const sortedStaffs = [...staffs].sort((a, b) => {
    if (a.page !== b.page) return a.page - b.page
    return a.bbox.y - b.bbox.y
  })

  // Build map from staffId to index
  const indexMap = new Map<string, number>()
  sortedStaffs.forEach((s, i) => indexMap.set(s.id, i))

  // Direct alignment map
  const alignedMap = new Map<string, number>()
  alignments.forEach(a => alignedMap.set(a.staffId, a.midiTime))

  // Collect points with index
  const points: { index: number; time: number }[] = []
  alignments.forEach(a => {
    const idx = indexMap.get(a.staffId)
    if (idx !== undefined) {
      points.push({ index: idx, time: a.midiTime })
    }
  })

  // If <2 points, just return direct alignments (no interpolation)
  if (points.length < 2) {
    alignedMap.forEach((time, staffId) => result.set(staffId, time))
    return result
  }

  // Linear regression: time = k * index + b
  let sumX = 0, sumY = 0, sumXY = 0, sumXX = 0
  const n = points.length
  points.forEach(p => {
    sumX += p.index
    sumY += p.time
    sumXY += p.index * p.time
    sumXX += p.index * p.index
  })
  const denominator = n * sumXX - sumX * sumX
  // Guard: if all points have same index (denominator=0), fall back to direct alignment
  if (Math.abs(denominator) < 1e-10) {
    alignedMap.forEach((time, staffId) => result.set(staffId, time))
    return result
  }
  const k = (n * sumXY - sumX * sumY) / denominator
  const b = (sumY - k * sumX) / n

  // Assign times for all staffs
  sortedStaffs.forEach(s => {
    if (alignedMap.has(s.id)) {
      result.set(s.id, alignedMap.get(s.id)!)
    } else {
      const time = k * indexMap.get(s.id)! + b
      // Guard: if regression produces NaN/Infinity, fall back to 0
      result.set(s.id, isFinite(time) ? time : 0)
    }
  })

  return result
}

export const useAlignmentStore = create<AlignmentStore>((set, get) => ({
  // Project
  project: null,
  setProject: (project) => set((state) => ({
    project,
    pdfViewer: project
      ? { ...state.pdfViewer, totalPages: project.metadata.totalPages, currentPage: 1 }
      : state.pdfViewer,
  })),
  updateProjectMetadata: (updates) => set((state) => ({
    project: state.project ? { ...state.project, metadata: { ...state.project.metadata, ...updates } } : null,
  })),

  // Staffs
  staffs: [],
  setStaffs: (staffs) => set({ staffs }),
  addStaff: (staff) => set((state) => ({ staffs: [...state.staffs, staff] })),
  removeStaff: (id) => set((state) => ({
    staffs: state.staffs.filter(s => s.id !== id),
    alignments: state.alignments.filter(a => a.staffId !== id),
  })),
  sortStaffsByPosition: () => set((state) => ({
    staffs: [...state.staffs].sort((a, b) => {
      if (a.page !== b.page) return a.page - b.page
      return a.bbox.y - b.bbox.y
    }),
  })),

  // Alignments
  alignments: [],
  addAlignment: (alignment) => {
    const id = `alignment_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`
    const now = new Date().toISOString()
    set((state) => ({
      alignments: [...state.alignments, { ...alignment, id, createdAt: now }],
    }))
    get().validate()
    return id
  },
  updateAlignment: (id, updates) => set((state) => ({
    alignments: state.alignments.map(a =>
      a.id === id ? { ...a, ...updates, updatedAt: new Date().toISOString() } : a
    ),
  })),
  removeAlignment: (id) => set((state) => ({
    alignments: state.alignments.filter(a => a.id !== id),
  })),
  clearAlignments: () => set({ alignments: [] }),
  sortAlignmentsByTime: () => set((state) => ({
    alignments: sortAlignmentsByTime(state.alignments),
  })),

  // Interpolation
  getInterpolatedTime: (staffId) => {
    const { staffs, alignments } = get()
    if (staffs.length === 0) return null
    const interpolated = computeLinearInterpolation(staffs, alignments)
    return interpolated.get(staffId) ?? null
  },

  getAllInterpolatedTimes: () => {
    const { staffs, alignments } = get()
    if (staffs.length === 0) return new Map()
    return computeLinearInterpolation(staffs, alignments)
  },

  // Auto-alignment: distribute staffs evenly across MIDI duration
  generateAutoAlignments: (midiDuration: number) => {
    const { staffs, clearAlignments } = get()
    if (staffs.length === 0 || midiDuration <= 0) return 0

    // Sort staffs by page then y (top to bottom, left to right)
    const sorted = [...staffs].sort((a, b) => {
      if (a.page !== b.page) return a.page - b.page
      if (Math.abs(a.bbox.y - b.bbox.y) > 5) return a.bbox.y - b.bbox.y
      return a.bbox.x - b.bbox.x
    })

    const n = sorted.length
    clearAlignments()

    if (n === 1) {
      get().addAlignment({ staffId: sorted[0].id, midiTime: 0, confidence: 1.0 })
      return 1
    }

    // Evenly space: staff[i] → time = (i / (n-1)) * duration
    // Leave last ~3% as buffer so playback doesn't cut off exactly at the end
    const endBuffer = midiDuration * 0.03
    const usableDuration = midiDuration - endBuffer

    sorted.forEach((staff, i) => {
      const midiTime = i === n - 1
        ? midiDuration - 0.5  // last staff: place slightly before actual end
        : (i / (n - 1)) * usableDuration
      get().addAlignment({ staffId: staff.id, midiTime, confidence: 0.8 })
    })

    return n
  },

  // Playback
  playback: defaultPlayback,
  setPlaying: (isPlaying) => set((state) => ({ playback: { ...state.playback, isPlaying } })),
  setCurrentTime: (currentTime) => set((state) => ({ playback: { ...state.playback, currentTime } })),
  setTempo: (tempo) => set((state) => ({ playback: { ...state.playback, tempo } })),
  setAudioPlaybackUrl: (audioPlaybackUrl) => set((state) => ({ playback: { ...state.playback, audioPlaybackUrl } })),
  togglePlay: () => set((state) => ({ playback: { ...state.playback, isPlaying: !state.playback.isPlaying } })),

  // Timeline
  timeline: defaultTimeline,
  setZoom: (zoomLevel) => set((state) => ({ timeline: { ...state.timeline, zoomLevel } })),
  setViewRange: (viewStartTime, viewEndTime) => set((state) => ({ timeline: { ...state.timeline, viewStartTime, viewEndTime } })),
  scrollToTime: (time) => set((state) => {
    const duration = state.project?.metadata.midiDuration || 300
    const viewWidth = state.timeline.viewEndTime - state.timeline.viewStartTime
    const newStart = Math.max(0, Math.min(time - viewWidth * 0.3, duration - viewWidth))
    return {
      timeline: { ...state.timeline, viewStartTime: newStart, viewEndTime: newStart + viewWidth },
      playback: { ...state.playback, currentTime: time },
    }
  }),

  // PDF Viewer
  pdfViewer: defaultPdfViewer,
  setCurrentPage: (currentPage) => set((state) => ({ pdfViewer: { ...state.pdfViewer, currentPage } })),
  setPdfZoom: (zoom) => set((state) => ({ pdfViewer: { ...state.pdfViewer, zoom } })),
  setPdfScroll: (scrollX, scrollY) => set((state) => ({ pdfViewer: { ...state.pdfViewer, scrollX, scrollY } })),

  // Editor
  editor: defaultEditor,
  selectStaff: (staffId) => set((state) => ({ editor: { ...state.editor, selectedStaffId: staffId } })),
  selectAlignment: (id) => set((state) => ({ editor: { ...state.editor, selectedAlignmentId: id } })),
  setAddingMode: (isAddingMode) => set((state) => ({ editor: { ...state.editor, isAddingMode } })),

  // Validation
  validationErrors: [],
  validate: () => {
    const { alignments } = get()
    const sorted = sortAlignmentsByTime(alignments)
    const errors: any[] = []

    // Check order: each staff should appear only once? Not necessary but check duplicate staffId
    const staffIds = new Set<string>()
    for (const a of sorted) {
      if (staffIds.has(a.staffId)) {
        errors.push({ type: 'duplicate', message: `Duplicate staff ${a.staffId}`, alignmentIds: [a.id] })
      } else {
        staffIds.add(a.staffId)
      }
    }

    // Check time non-decreasing? Actually should be increasing with staff order. Hard without order info.
    set({ validationErrors: errors })
  },

  // Persistence: simple localStorage (key by project.id)
  saveProject: async () => {
    const { project, staffs, alignments } = get()
    if (!project) return
    const data = {
      project: { ...project, staffs, alignments },
    }
    localStorage.setItem(`alignment_${project.id}`, JSON.stringify(data))
  },

  loadProject: async (projectId) => {
    const raw = localStorage.getItem(`alignment_${projectId}`)
    if (raw) {
      try {
        const data = JSON.parse(raw)
        const rawAlignments = data.project.alignments || []
        // Normalize snake_case → camelCase for frontend
        const normalizedAlignments = rawAlignments.map((a: any) => ({
          id: a.id,
          staffId: a.staffId ?? a.staff_id,
          midiTime: a.midiTime ?? a.midi_time,
          confidence: a.confidence ?? 1.0,
          createdAt: a.createdAt ?? a.created_at ?? new Date().toISOString(),
          updatedAt: a.updatedAt ?? a.updated_at,
        }))
        set({
          project: data.project,
          staffs: data.project.staffs || [],
          alignments: normalizedAlignments,
        })
      } catch (e) {
        console.error('Failed to load project', e)
      }
    }
  },

  exportAlignments: () => {
    const { project, staffs, alignments } = get()
    return JSON.stringify({
      scoreId: project?.scoreId,
      pdfUrl: project?.pdfUrl,
      midiUrl: project?.midiUrl,
      staffs,
      alignments,
      exportedAt: new Date().toISOString(),
    }, null, 2)
  },

  importAlignments: (json) => {
    try {
      const data = JSON.parse(json)
      if (data.staffs) set({ staffs: data.staffs })
      if (data.alignments) {
        // Normalize snake_case fields from imported JSON → camelCase for frontend
        const normalized = data.alignments.map((a: any) => ({
          id: a.id,
          staffId: a.staffId ?? a.staff_id,  // camelCase primary, fallback to snake_case
          midiTime: a.midiTime ?? a.midi_time,  // camelCase primary, fallback to snake_case
          confidence: a.confidence ?? 1.0,
          createdAt: a.createdAt ?? a.created_at ?? new Date().toISOString(),
          updatedAt: a.updatedAt ?? a.updated_at,
        }))
        set({ alignments: normalized })
      }
      get().validate()
    } catch (e) {
      console.error('Import failed', e)
    }
  },
}))