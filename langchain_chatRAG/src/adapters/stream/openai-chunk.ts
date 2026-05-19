export interface OpenAIChunkLike {
  type?: string
  data?: unknown
  error?: string
  status?: number | null
  message_id?: string | null
  docs?: string[]
  knowledge_matches?: Array<Record<string, unknown>>
  memory_candidate_id?: string | null
  personalization_refs?: {
    profile?: Record<string, unknown>
    memories?: Array<Record<string, unknown>>
    plans?: Array<Record<string, unknown>>
    work_logs?: Array<Record<string, unknown>>
  }
  message_type?: number
  is_ref?: boolean
  tool_call?: string
  tool_output?: unknown
  evidence_mapping?: Array<{ conclusion: string; evidence_ids: string[] }>
  choices?: Array<{
    role?: string
    delta?: {
      content?: string
      tool_calls?: Array<Record<string, unknown>>
    }
  }>
}

export const normalizeOpenAIChunk = (raw: unknown): OpenAIChunkLike => {
  if (!raw || typeof raw !== 'object') {
    return {}
  }

  const direct = raw as OpenAIChunkLike

  if (direct.error) {
    return direct
  }

  if (direct.type && typeof direct.data === 'object' && direct.data !== null) {
    return direct
  }

  if (typeof direct.data === 'string') {
    try {
      const parsed = JSON.parse(direct.data)
      return parsed as OpenAIChunkLike
    } catch {
      return { error: direct.data }
    }
  }

  return direct
}
