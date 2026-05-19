import { apiFetch, ensureJsonResponse } from './client'
import type { ToolDictionary } from '@/types/tool'

interface ToolListResponse {
  code?: number
  msg?: string
  data: ToolDictionary
}

export const listTools = async () => {
  const response = await apiFetch('/tools')
  const payload = await ensureJsonResponse<ToolListResponse>(response)
  return payload.data ?? {}
}
