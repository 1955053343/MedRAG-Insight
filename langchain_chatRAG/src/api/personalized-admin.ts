import { apiFetch, ensureJsonResponse } from './client'

interface BaseResponse<T> {
  code?: number
  msg?: string
  data?: T
}

export interface PersonalizedConversation {
  id: string
  name?: string
  chat_type?: string
  create_time?: string
  message_count?: number
}

export interface PersonalizedConversationMessage {
  id: string
  query?: string
  response?: string
  meta_data?: Record<string, unknown>
  feedback_score?: number | null
  feedback_reason?: string | null
  create_time?: string
}

export interface PersonalizedMemoryItem {
  id: string
  content: string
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

export interface PersonalizedMemoryDraftItem {
  content: string
  category?: string
  importance?: number
  reason?: string | null
  source_summary?: string | null
  source_type?: string
  source_ref?: string
  enabled?: boolean
  pinned?: boolean
  confirmed?: boolean
}

export interface PersonalizedExtractMemoryPayload {
  conversation_id?: string
  query?: string
  answer?: string
  knowledge_matches?: Array<Record<string, unknown>>
  personalization_refs?: Record<string, unknown>
  kb_name?: string
}

export interface PersonalizedExtractMemoryResult {
  message_id: string
  conversation_id?: string
  items: PersonalizedMemoryDraftItem[]
}

export interface PersonalizedPlanItem {
  id: string
  title: string
  project?: string
  description?: string
  priority?: string
  status?: string
  start_time?: string | null
  due_date?: string | null
  created_at?: string
  updated_at?: string
}

export interface PersonalizedSubPlanItem {
  id: string
  plan_id: string
  title: string
  status?: string
  note?: string
  created_at?: string
  updated_at?: string
}

export interface PersonalizedWorkLogItem {
  id: string
  plan_id: string
  content?: string
  progress?: string
  problem?: string
  next_step?: string
  created_at?: string
}

export interface PersonalizedProfilePayload {
  identity: string
  major: string
  research_interest: string
  language_preference: string
  answer_style: string
  coding_preference: boolean
  point_preference: boolean
  long_term_goal: string
  extra_info: string
}

export interface PersonalizedMemoryPayload {
  content: string
  category: string
  source_type: string
  source_ref: string
  importance: number
  confirmed: boolean
  enabled: boolean
  pinned: boolean
  use_count: number
}

export interface PersonalizedPlanPayload {
  title: string
  project: string
  description: string
  priority: string
  status: string
  start_time?: string | null
  due_date?: string | null
}

export interface PersonalizedSubPlanPayload {
  title: string
  status: string
  note: string
}

export interface PersonalizedWorkLogPayload {
  plan_id: string
  content: string
  progress: string
  problem: string
  next_step: string
}

const requestJson = async <T>(path: string, init?: RequestInit) => {
  const response = await apiFetch(path, init)
  const payload = await ensureJsonResponse<BaseResponse<T>>(response)
  return payload.data as T
}

export const updatePersonalizedProfile = async (payload: PersonalizedProfilePayload) => {
  return requestJson('/api/v1/personalized_rag/profile', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const listPersonalizedConversations = async () => {
  return requestJson<PersonalizedConversation[]>('/api/v1/personalized_rag/conversations')
}

export const listPersonalizedConversationMessages = async (conversationId: string) => {
  return requestJson<PersonalizedConversationMessage[]>(
    `/api/v1/personalized_rag/conversations/${encodeURIComponent(conversationId)}/messages`,
  )
}

export const deletePersonalizedConversation = async (conversationId: string) => {
  return requestJson(`/api/v1/personalized_rag/conversations/${encodeURIComponent(conversationId)}`, {
    method: 'DELETE',
  })
}

export const extractPersonalizedMessageMemory = async (messageId: string, category = 'fact') => {
  return requestJson(`/api/v1/personalized_rag/messages/${encodeURIComponent(messageId)}/extract_memory`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category }),
  })
}

export const extractPersonalizedMessageMemoryWithLlm = async (
  messageId: string,
  payload: PersonalizedExtractMemoryPayload,
) => {
  const response = await apiFetch(
    `/api/v1/personalized_rag/messages/${encodeURIComponent(messageId)}/extract_memory_with_llm`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )

  if (!response.ok) {
    let errorMessage = `HTTP ${response.status}: ${response.statusText}`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload?.detail) {
        errorMessage = payload.detail
      }
    } catch {
      // ignore malformed error body
    }
    throw new Error(errorMessage)
  }

  const payloadJson = await ensureJsonResponse<BaseResponse<PersonalizedExtractMemoryResult>>(response)
  return payloadJson.data as PersonalizedExtractMemoryResult
}

export const createPersonalizedMemory = async (payload: PersonalizedMemoryPayload) => {
  return requestJson('/api/v1/personalized_rag/memories', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const updatePersonalizedMemory = async (
  memoryId: string,
  payload: Partial<PersonalizedMemoryPayload>,
) => {
  return requestJson(`/api/v1/personalized_rag/memories/${encodeURIComponent(memoryId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const deletePersonalizedMemory = async (memoryId: string) => {
  return requestJson(`/api/v1/personalized_rag/memories/${encodeURIComponent(memoryId)}`, {
    method: 'DELETE',
  })
}

export const confirmPersonalizedMemory = async (memoryId: string) => {
  return requestJson(`/api/v1/personalized_rag/memories/${encodeURIComponent(memoryId)}/confirm`, {
    method: 'POST',
  })
}

export const togglePersonalizedMemory = async (memoryId: string, enabled: boolean) => {
  return requestJson(`/api/v1/personalized_rag/memories/${encodeURIComponent(memoryId)}/toggle`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  })
}

export const createPersonalizedPlan = async (payload: PersonalizedPlanPayload) => {
  return requestJson('/api/v1/personalized_rag/plans', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const updatePersonalizedPlan = async (
  planId: string,
  payload: Partial<PersonalizedPlanPayload>,
) => {
  return requestJson(`/api/v1/personalized_rag/plans/${encodeURIComponent(planId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const deletePersonalizedPlan = async (planId: string) => {
  return requestJson(`/api/v1/personalized_rag/plans/${encodeURIComponent(planId)}`, {
    method: 'DELETE',
  })
}

export const listPersonalizedSubPlans = async (planId: string) => {
  return requestJson<PersonalizedSubPlanItem[]>(
    `/api/v1/personalized_rag/plans/${encodeURIComponent(planId)}/sub_plans`,
  )
}

export const createPersonalizedSubPlan = async (
  planId: string,
  payload: PersonalizedSubPlanPayload,
) => {
  return requestJson(`/api/v1/personalized_rag/plans/${encodeURIComponent(planId)}/sub_plans`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const updatePersonalizedSubPlan = async (
  subPlanId: string,
  payload: Partial<PersonalizedSubPlanPayload>,
) => {
  return requestJson(`/api/v1/personalized_rag/sub_plans/${encodeURIComponent(subPlanId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const deletePersonalizedSubPlan = async (subPlanId: string) => {
  return requestJson(`/api/v1/personalized_rag/sub_plans/${encodeURIComponent(subPlanId)}`, {
    method: 'DELETE',
  })
}

export const createPersonalizedWorkLog = async (payload: PersonalizedWorkLogPayload) => {
  return requestJson('/api/v1/personalized_rag/work_logs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const listPersonalizedWorkLogs = async (planId = '') => {
  const query = planId ? `?plan_id=${encodeURIComponent(planId)}` : ''
  return requestJson<PersonalizedWorkLogItem[]>(`/api/v1/personalized_rag/work_logs${query}`)
}

export const updatePersonalizedWorkLog = async (
  workLogId: string,
  payload: Partial<PersonalizedWorkLogPayload>,
) => {
  return requestJson(`/api/v1/personalized_rag/work_logs/${encodeURIComponent(workLogId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const deletePersonalizedWorkLog = async (workLogId: string) => {
  return requestJson(`/api/v1/personalized_rag/work_logs/${encodeURIComponent(workLogId)}`, {
    method: 'DELETE',
  })
}
