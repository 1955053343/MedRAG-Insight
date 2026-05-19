import { apiBaseUrl, apiFetch, ensureJsonResponse } from './client'

interface BaseResponse<T> {
  code?: number
  msg?: string
  data?: T
}

interface KnowledgeBaseCreateOptionsResponse {
  object?: string
  data?: {
    vector_store_types?: string[]
    embed_models?: string[]
  }
}

export interface KnowledgeBaseSummary {
  id?: number
  kb_name: string
  kb_info?: string
  kb_type?: 'generic_file' | 'qa_separated'
  vs_type?: string
  embed_model?: string
  file_count?: number
  create_time?: string
}

export interface KnowledgeBaseFileItem {
  file_name?: string
  file_role?: 'generic' | 'question' | 'answer'
  document_loader?: string
  text_splitter?: string
  docs_count?: number
  create_time?: string
  in_folder?: boolean
  in_db?: boolean
  custom_docs?: boolean
}

export interface KnowledgeBaseDocItem {
  id?: string
  page_content: string
  type?: string
  metadata?: Record<string, unknown>
}

export interface GraphBuildPayload {
  knowledge_base_name: string
  neo4j_uri: string
  neo4j_user: string
  neo4j_password: string
  neo4j_database: string
  graph_mode: 'auto' | 'generic' | 'medical_qa'
  split_mode: 'sentence' | 'window'
  relation_extractor_mode: 'rule' | 'hybrid' | 'cblue'
  relation_confidence_threshold?: number
  graph_chunk_size: number
  graph_chunk_overlap: number
  min_unit_chars: number
  top_entities_per_chunk: number
  min_cooccur: number
  relation_window: number
  answer_sentence_max_chars?: number
  max_answers_per_question?: number
  relation_model_path?: string
  relation_schema_path?: string
  cblue_root_path?: string
  ner_model_path?: string
  enable_global_entity_pruning: boolean
  max_entity_unit_coverage_ratio: number
  max_entity_unit_coverage_count?: number | null
  clear_existing?: boolean
  batch_size?: number
  max_source_chunks?: number
  template_terms?: string
  stopwords?: string
}

export interface GraphPreviewPayload {
  knowledge_base_name: string
  neo4j_uri: string
  neo4j_user: string
  neo4j_password: string
  neo4j_database: string
  chunk_limit?: number
  entity_limit?: number
  relation_limit?: number
  triple_limit?: number
}

export const listKnowledgeBaseFiles = async (knowledgeBaseName: string) => {
  const response = await apiFetch(
    `/knowledge_base/list_files?knowledge_base_name=${encodeURIComponent(knowledgeBaseName)}`,
  )
  const payload = await ensureJsonResponse<BaseResponse<KnowledgeBaseFileItem[]>>(response)
  return payload.data ?? []
}

export const getKnowledgeBaseCreateOptions = async () => {
  const response = await apiFetch('/server/kb_options')
  const payload = await ensureJsonResponse<KnowledgeBaseCreateOptionsResponse>(response)
  return {
    vectorStoreTypes: payload.data?.vector_store_types ?? ['faiss', 'milvus', 'pg', 'chromadb', 'es', 'zilliz', 'relyt'],
    embedModels: payload.data?.embed_models ?? [],
  }
}

export const createKnowledgeBase = async (payload: {
  knowledge_base_name: string
  vector_store_type: string
  kb_info: string
  embed_model: string
  kb_type?: 'generic_file' | 'qa_separated'
}) => {
  const response = await apiFetch('/knowledge_base/create_knowledge_base', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return ensureJsonResponse<BaseResponse<unknown>>(response)
}

export const uploadQaKnowledgeBaseDoc = async (payload: {
  knowledge_base_name: string
  file: File
  file_role: 'question' | 'answer'
  override?: boolean
  to_vector_store?: boolean
  not_refresh_vs_cache?: boolean
}) => {
  const formData = new FormData()
  formData.append('file', payload.file)
  formData.append('knowledge_base_name', payload.knowledge_base_name)
  formData.append('file_role', payload.file_role)
  formData.append('override', String(payload.override ?? true))
  formData.append('to_vector_store', String(payload.to_vector_store ?? true))
  formData.append('not_refresh_vs_cache', String(payload.not_refresh_vs_cache ?? false))

  const response = await apiFetch('/knowledge_base/upload_qa_docs', {
    method: 'POST',
    body: formData,
  })
  return ensureJsonResponse<BaseResponse<{ failed_files?: Record<string, string> }>>(response)
}

export const deleteKnowledgeBase = async (knowledgeBaseName: string) => {
  const response = await apiFetch('/knowledge_base/delete_knowledge_base', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ knowledge_base_name: knowledgeBaseName }),
  })
  return ensureJsonResponse<BaseResponse<unknown>>(response)
}

export const updateKnowledgeBaseInfo = async (knowledgeBaseName: string, kbInfo: string) => {
  const response = await apiFetch('/knowledge_base/update_info', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      knowledge_base_name: knowledgeBaseName,
      kb_info: kbInfo,
    }),
  })
  return ensureJsonResponse<BaseResponse<{ kb_info: string }>>(response)
}

export const uploadKnowledgeBaseDocs = async (payload: {
  knowledge_base_name: string
  files: File[]
  override?: boolean
  to_vector_store?: boolean
  chunk_size?: number
  chunk_overlap?: number
  zh_title_enhance?: boolean
}) => {
  const formData = new FormData()
  payload.files.forEach((file) => formData.append('files', file))
  formData.append('knowledge_base_name', payload.knowledge_base_name)
  formData.append('override', String(payload.override ?? false))
  formData.append('to_vector_store', String(payload.to_vector_store ?? true))
  formData.append('chunk_size', String(payload.chunk_size ?? 750))
  formData.append('chunk_overlap', String(payload.chunk_overlap ?? 150))
  formData.append('zh_title_enhance', String(payload.zh_title_enhance ?? false))

  const response = await apiFetch('/knowledge_base/upload_docs', {
    method: 'POST',
    body: formData,
  })
  return ensureJsonResponse<BaseResponse<{ failed_files?: Record<string, string> }>>(response)
}

export const deleteKnowledgeBaseDocs = async (payload: {
  knowledge_base_name: string
  file_names: string[]
  delete_content: boolean
}) => {
  const response = await apiFetch('/knowledge_base/delete_docs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return ensureJsonResponse<BaseResponse<{ failed_files?: Record<string, string> }>>(response)
}

export const updateKnowledgeBaseDocs = async (payload: {
  knowledge_base_name: string
  file_names: string[]
  chunk_size?: number
  chunk_overlap?: number
  zh_title_enhance?: boolean
  override_custom_docs?: boolean
  docs?: Record<string, Array<Record<string, unknown>>>
}) => {
  const response = await apiFetch('/knowledge_base/update_docs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...payload,
      docs: payload.docs ? JSON.stringify(payload.docs) : '',
    }),
  })
  return ensureJsonResponse<BaseResponse<{ failed_files?: Record<string, string> }>>(response)
}

export const recreateKnowledgeBaseVectorStore = async (payload: {
  knowledge_base_name: string
  allow_empty_kb?: boolean
  vs_type?: string
  embed_model?: string
  chunk_size?: number
  chunk_overlap?: number
  zh_title_enhance?: boolean
}) => {
  const response = await apiFetch('/knowledge_base/recreate_vector_store', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
  })
  return response.text()
}

export const recreateQaKnowledgeBaseVectorStore = async (payload: {
  knowledge_base_name: string
  not_refresh_vs_cache?: boolean
}) => {
  const response = await apiFetch('/knowledge_base/recreate_qa_vector_store', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return ensureJsonResponse<BaseResponse<unknown>>(response)
}

export const searchKnowledgeBaseDocs = async (payload: {
  knowledge_base_name: string
  file_name: string
}) => {
  const response = await apiFetch('/knowledge_base/search_docs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      query: '',
      knowledge_base_name: payload.knowledge_base_name,
      file_name: payload.file_name,
      metadata: {},
    }),
  })
  return ensureJsonResponse<KnowledgeBaseDocItem[]>(response)
}

export const getKnowledgeGraphRecommendation = async () => {
  const response = await apiFetch('/knowledge_base/graph/config/recommendation')
  return ensureJsonResponse<BaseResponse<Record<string, unknown>>>(response)
}

export const buildKnowledgeGraph = async (payload: GraphBuildPayload) => {
  const response = await apiFetch('/knowledge_base/graph/build', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
  })
  return response.text()
}

export const previewKnowledgeGraph = async (payload: GraphPreviewPayload) => {
  const response = await apiFetch('/knowledge_base/graph/preview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return ensureJsonResponse<BaseResponse<Record<string, unknown>>>(response)
}

export const getKnowledgeBaseDownloadUrl = (knowledgeBaseName: string, fileName: string, preview = false) => {
  const query = new URLSearchParams({
    knowledge_base_name: knowledgeBaseName,
    file_name: fileName,
    preview: String(preview),
  })
  return `${apiBaseUrl}/knowledge_base/download_doc?${query.toString()}`
}
