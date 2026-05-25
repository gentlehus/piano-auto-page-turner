/**
 * Alignment System Types
 * PDF ↔ MIDI 映射关系系统
 */

/**
 * 乐谱中的谱行区域
 */
export interface StaffRegion {
  id: string
  page: number
  bbox: {
    x: number
    y: number
    width: number
    height: number
  }
  name?: string
}

/**
 * Alignment Point: 将特定的 staff 与 MIDI 时间对齐
 */
export interface AlignmentPoint {
  id: string
  staffId: string
  midiTime: number  // 单位：秒
  confidence: number  // 0.0 - 1.0，对齐的可信度
  createdAt: string
  updatedAt?: string
}

/**
 * Alignment Project 完整数据结构
 */
export interface AlignmentProject {
  id: string
  scoreId: string
  pdfUrl: string
  midiUrl: string
  chromaUrl?: string  // chroma timeline 缓存
  staffs: StaffRegion[]
  alignments: AlignmentPoint[]
  metadata: {
    totalPages: number
    midiDuration: number
    createdAt: string
    updatedAt: string
    version: string
  }
}

/**
 * 插值方法
 */
export enum InterpolationMethod {
  LINEAR = 'linear',
  NEAREST = 'nearest',
  CUBIC = 'cubic',
}

/**
 * 播放器状态
 */
export interface PlaybackState {
  isPlaying: boolean
  currentTime: number
  tempo: number
  loopStart: number | null
  loopEnd: number | null
  /** Blob URL of the original uploaded audio file for playback */
  audioPlaybackUrl: string | null
}

/**
 * Timeline 视图状态
 */
export interface TimelineState {
  zoomLevel: number  // 像素/秒
  viewStartTime: number
  viewEndTime: number
  scrollPosition: number
}

/**
 * PDF 查看器状态
 */
export interface PdfViewerState {
  currentPage: number
  totalPages: number
  zoom: number
  scrollX: number
  scrollY: number
}

/**
 * Alignment Editor 状态
 */
export interface AlignmentEditorState {
  selectedStaffId: string | null
  selectedAlignmentId: string | null
  hoveredStaffId: string | null
  isAddingMode: boolean
}

/**
 * 映射建议（AI 辅助）
 */
export interface AlignmentSuggestion {
  staffId: string
  suggestedTime: number
  confidence: number
  reason: string
}

/**
 * 验证错误
 */
export interface ValidationError {
  type: 'reverse_order' | 'overlap' | 'out_of_range' | 'duplicate'
  message: string
  alignmentIds: string[]
}

/**
 * WebSocket 消息类型
 */
export type WSMessageType =
  | 'playback_position'
  | 'alignment_updated'
  | 'staff_detected'
  | 'error'
  | 'progress'

export interface WSMessage {
  type: WSMessageType
  payload: any
}

/**
 * API 响应
 */
export interface ApiResponse<T = any> {
  success: boolean
  data?: T
  error?: string
}

/**
 * 任务状态
 */
export enum JobStatus {
  PENDING = 'pending',
  PROCESSING = 'processing',
  COMPLETED = 'completed',
  FAILED = 'failed',
}

export interface JobInfo {
  jobId: string
  status: JobStatus
  progress: number
  stage: string
  result?: AlignmentProject
  error?: string
}