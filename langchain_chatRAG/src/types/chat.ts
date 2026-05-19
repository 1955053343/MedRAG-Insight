export type ChatScope = 'multi' | 'rag' | 'personalized'

export type ChatRole = 'user' | 'assistant' | 'system'

export interface ChatCitation {
  id: string
  title: string
  description: string
}

export interface ChatReference {
  id: string
  title: string
  content: string
}

export interface ChatKnowledgeMatch {
  id: string
  rank: number
  fileName: string
  fileType?: string
  fileExt?: string
  relativePath?: string
  downloadUrl: string
  excerpt: string
  score?: number
}

export interface ChatEvidenceItem {
  conclusion: string
  evidenceIds: string[]
}

export interface PersonalizationProfileRef {
  id?: number | string
  identity?: string
  major?: string
  research_interest?: string
  language_preference?: string
  answer_style?: string
  coding_preference?: boolean
  point_preference?: boolean
  long_term_goal?: string
  extra_info?: string
  created_at?: string | null
  updated_at?: string | null
}

export interface PersonalizationMemoryRef {
  id: string
  content: string
  category?: string
}

export interface PersonalizationPlanRef {
  id: string
  title: string
  status?: string
  priority?: string
  due_date?: string | null
}

export interface PersonalizationWorkLogRef {
  id: string
  plan_id: string
  content?: string
  progress?: string
  problem?: string
  next_step?: string
  created_at?: string | null
}

export interface PersonalizationRefs {
  profile?: PersonalizationProfileRef
  memories?: PersonalizationMemoryRef[]
  plans?: PersonalizationPlanRef[]
  workLogs?: PersonalizationWorkLogRef[]
}

export interface ChatToolCall {
  id: string
  name: string
  arguments: string
  output?: string
  status: 'running' | 'done' | 'error'
}

export interface ReflectionStatusPayload {
  stage: string
  roundIndex?: number
  message: string
  query?: string
  retrievalMode?: string
  enableGraph?: boolean
  score?: number | null
}

export interface ReflectionTraceRound {
  roundIndex: number
  query: string
  retrievalMode: string
  enableGraph: boolean
  overallScore: number
  reason: string
  rewrittenQuery?: string | null
  suggestedActions?: string[]
  selectedAsFinal?: boolean
  calibrated?: boolean
  calibrationNotes?: string[]
  matchedEntities?: string[]
  missingEntities?: string[]
  graphRelations?: string[]
  strongGraphRelations?: string[]
}

export interface ReflectionTracePayload {
  bestRoundIndex?: number
  bestScore?: number
  totalRounds?: number
  useGraphContext?: boolean
  rounds: ReflectionTraceRound[]
}

export interface ChatMessage {
  id: string
  role: ChatRole
  content: string
  createdAt: string
  citations?: ChatCitation[]
  references?: ChatReference[]
  knowledgeMatches?: ChatKnowledgeMatch[]
  evidenceMapping?: ChatEvidenceItem[]
  toolCalls?: ChatToolCall[]
  imageUrls?: string[]
  personalizationRefs?: PersonalizationRefs
  memoryCandidateId?: string | null
  backendMessageId?: string | null
  backendConversationId?: string | null
  memoryExtractState?: 'idle' | 'extracting' | 'done' | 'error'
  memoryExtractSummary?: string | null
  isStreaming?: boolean
  sourceQuery?: string
  reflectionStatus?: ReflectionStatusPayload
  reflectionTrace?: ReflectionTracePayload
}

export interface ChatDraftPayload {
  content: string
}
