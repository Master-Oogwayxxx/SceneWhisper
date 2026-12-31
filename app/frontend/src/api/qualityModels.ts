import { API_BASE } from './client'

export interface QualityModelStatus {
  id: string
  name: string
  source_url: string
  downloadable: boolean
  downloaded: boolean
  runner_installed: boolean
  state: 'idle' | 'downloading' | 'completed' | 'failed'
  percent: number | null
  error: string | null
}

export const qualityModelsApi = {
  async list(): Promise<QualityModelStatus[]> {
    const response = await fetch(`${API_BASE}/settings/quality-models`)
    if (!response.ok) throw new Error('Could not load quality model status')
    return response.json()
  },
  async download(id: string): Promise<void> {
    const response = await fetch(`${API_BASE}/settings/quality-models/${encodeURIComponent(id)}/download`, { method: 'POST' })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      throw new Error(body.detail || 'Could not start model download')
    }
  },
}
