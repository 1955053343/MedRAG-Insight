import { apiBaseUrl, apiFetch, ensureJsonResponse } from './client'
import { streamSseJson } from '@/adapters/stream/sse'

interface BaseResponse<T> {
  data?: T
}

export interface PersonalizedProfile {
  identity?: string
  major?: string
  research_interest?: string
  language_preference?: string
  answer_style?: string
  coding_preference?: boolean
  point_preference?: boolean
  long_term_goal?: string
  extra_info?: string
}

export interface PersonalizedMemory {
  id: string
  content?: string
  category?: string
  source_type?: string
  source_ref?: string
  importance?: number
  confirmed?: boolean
  enabled?: boolean
  pinned?: boolean
  use_count?: number
  created_at?: string
  updated_at?: string
}

export interface PersonalizedPlan {
  id: string
  title?: string
  project?: string
  description?: string
  priority?: string
  status?: string
  start_time?: string | null
  due_date?: string | null
  created_at?: string
  updated_at?: string
}

export interface PersonalizedChatRequest {
  messages: Array<Record<string, unknown>>
  model: string
  stream: boolean
  temperature?: number
  max_tokens?: number
}

export interface PersonalizedChatExtra {
  mode?: string
  kb_name?: string
  conversation_id?: string
  top_k?: number
  score_threshold?: number
  prompt_name?: string
  return_direct?: boolean
  enable_personalization?: boolean
  auto_memory_candidate?: boolean
}

export const getPersonalizedProfile = async () => {
  const response = await apiFetch('/api/v1/personalized_rag/profile')
  const payload = await ensureJsonResponse<BaseResponse<PersonalizedProfile>>(response)
  return payload.data ?? {}
}

export const listPersonalizedMemories = async () => {
  const response = await apiFetch('/api/v1/personalized_rag/memories')
  const payload = await ensureJsonResponse<BaseResponse<PersonalizedMemory[]>>(response)
  return payload.data ?? []
}

export const listPersonalizedPlans = async () => {
  const response = await apiFetch('/api/v1/personalized_rag/plans')
  const payload = await ensureJsonResponse<BaseResponse<PersonalizedPlan[]>>(response)
  return payload.data ?? []
}

export const streamPersonalizedChat = async (
  body: PersonalizedChatRequest,
  extra: PersonalizedChatExtra,
  options: {
    signal?: AbortSignal
    onMessage: (chunk: unknown) => void
  },
) => {
  const response = await fetch(`${apiBaseUrl}/api/v1/personalized_rag/chat/completions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify({
      ...body,
      ...extra,
    }),
    signal: options.signal,
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(errorText || `HTTP ${response.status}`)
  }

  await streamSseJson(response, options.onMessage)
}
