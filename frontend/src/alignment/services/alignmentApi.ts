import { ApiResponse } from '../types'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export const alignmentApi = {
  async detectStaffs(scoreId: string, page: number = 1): Promise<ApiResponse<any[]>> {
    return fetch(`${API_BASE}/api/staff-detection`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scoreId, page }),
    }).then(r => r.json())
  },

  async saveAlignment(project: any): Promise<ApiResponse<void>> {
    return fetch(`${API_BASE}/api/alignment/save`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(project),
    }).then(r => r.json())
  },

  async loadAlignment(scoreId: string): Promise<ApiResponse<any>> {
    return fetch(`${API_BASE}/api/alignment/${score_id}`).then(r => r.json())
  },
}