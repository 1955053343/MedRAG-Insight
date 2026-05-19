import { apiBaseUrl, apiFetch, ensureJsonResponse } from './client'
import { streamSseJson } from '@/adapters/stream/sse'

type RagMode = 'local_kb' | 'temp_kb' | 'search_engine'

interface BaseListResponse<T> {
  data?: T[]
}

interface ServerConfigsResponse {
  tool_settings?: {
    search_internet?: {
      search_engine_config?: Record<string, unknown>
      default_search_engine?: string
    }
  }
}

interface UploadTempDocsResponse {
  data?: {
    id?: string
  }
}

export interface KnowledgeBaseItem {
  kb_name?: string
  kb_type?: 'generic_file' | 'qa_separated'
  [key: string]: unknown
}

export interface KnowledgeBaseOption {
  name: string
  raw: KnowledgeBaseItem | string
}

export interface RagChatRequest {
  messages: Array<Record<string, unknown>>
  model: string
  stream: boolean
  temperature?: number
  max_tokens?: number
}

export interface RagChatExtra {
  history_len?: number
  top_k?: number
  score_threshold?: number
  prompt_name?: string
  return_direct?: boolean
  enforce_evidence?: boolean
  return_evidence_mapping?: boolean
  enable_graph?: boolean
  graph_hops?: number
  graph_context_in_prompt?: boolean
  graph_context_max_chars?: number
  enable_rerank?: boolean
  rerank_top_n?: number
  reranker_model?: string
  reranker_max_length?: number
  rerank_doc_max_chars?: number
  answers_per_question?: number
  enable_reflection_rag?: boolean
  max_reflection_rounds?: number
  reflection_score_threshold?: number
  return_reflection_trace?: boolean
  reflection_graph_context_mode?: 'off' | 'on' | 'auto'
}

export interface UploadedTempDocs {
  id: string
}

export const listKnowledgeBases = async () => {
  const response = await apiFetch('/knowledge_base/list_knowledge_bases')
  const payload = await ensureJsonResponse<BaseListResponse<KnowledgeBaseItem | string>>(response)

  return (payload.data ?? []).map((item) => ({
    name: typeof item === 'string' ? item : item.kb_name || '',
    raw: item,
  })).filter((item) => item.name)
}

export const listSearchEngines = async () => {
  const response = await apiFetch('/server/configs', {
    method: 'POST',
  })
  const payload = await ensureJsonResponse<ServerConfigsResponse>(response)

  const configured = payload.tool_settings?.search_internet?.search_engine_config
  const defaultEngine = payload.tool_settings?.search_internet?.default_search_engine
  const options = Object.keys(configured ?? {})

  if (defaultEngine && !options.includes(defaultEngine)) {
    options.unshift(defaultEngine)
  }

  return options.length ? options : ['bing', 'duckduckgo']
}

export const uploadTempDocs = async (files: File[]) => {
  const formData = new FormData()
  for (const file of files) {
    formData.append('files', file)
  }

  const response = await apiFetch('/knowledge_base/upload_temp_docs', {
    method: 'POST',
    body: formData,
  })
  const payload = await ensureJsonResponse<UploadTempDocsResponse>(response)
  const id = payload.data?.id

  if (!id) {
    throw new Error('上传临时文件后未返回知识库 ID。')
  }

  return { id } satisfies UploadedTempDocs
}

export const streamKnowledgeBaseChat = async (
  mode: RagMode,
  param: string,
  body: RagChatRequest,
  extra: RagChatExtra,
  options: {
    signal?: AbortSignal
    onMessage: (chunk: unknown) => void
  },
) => {
  const response = await fetch(
    `${apiBaseUrl}/knowledge_base/${mode}/${encodeURIComponent(param)}/chat/completions`,
    {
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
    },
  )

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(errorText || `HTTP ${response.status}`)
  }

  await streamSseJson(response, options.onMessage)
}
