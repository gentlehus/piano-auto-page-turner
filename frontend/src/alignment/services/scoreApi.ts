/**
 * Score Upload & Staff Detection API
 *
 * Score upload flow:
 *  1. POST /api/scores/upload  →  { id, type, url }
 *  2. POST /api/staff-detection  →  { staffs: [{ id, page, bbox }] }
 */

export interface ScoreUploadResponse {
  id: string
  type: 'pdf' | 'image'
  filename: string
  url: string
}

export interface StaffDetectionResponse {
  success: boolean
  staffs: Array<{
    id: string
    page: number
    bbox: {
      x: number
      y: number
      width: number
      height: number
    }
  }>
  scoreId: string
  fileType: 'pdf' | 'image'
  totalStaffs: number
}

/** Upload a score file (PDF or image) and return score metadata. */
export async function uploadScore(file: File): Promise<ScoreUploadResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const res = await fetch('/api/scores/upload', {
    method: 'POST',
    body: formData,
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Upload failed' }))
    throw new Error(err.detail || `Upload failed: ${res.status}`)
  }

  return res.json()
}

/**
 * Detect staff regions from an already-uploaded score.
 * Set detectAllPages=true for PDF to process all pages.
 */
export async function detectStaffs(
  scoreId: string,
  detectAllPages: boolean = true
): Promise<StaffDetectionResponse> {
  const page = detectAllPages ? 0 : 1

  const res = await fetch('/api/staff-detection', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scoreId, page }),
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Staff detection failed' }))
    throw new Error(err.detail || `Staff detection failed: ${res.status}`)
  }

  return res.json()
}

/**
 * Detect staffs from a list of image paths already on disk.
 */
export async function detectStaffsFromPaths(
  imagePaths: string[],
  startPage: number = 1
): Promise<StaffDetectionResponse> {
  const res = await fetch('/api/staff-detection/images-path', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ imagePaths, startPage }),
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Staff detection failed' }))
    throw new Error(err.detail || `Staff detection failed: ${res.status}`)
  }

  return res.json()
}