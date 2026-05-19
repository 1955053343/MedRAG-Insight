import type {
  ChatEvidenceItem,
  ChatKnowledgeMatch,
  ChatReference,
  ChatToolCall,
  ReflectionStatusPayload,
  ReflectionTracePayload,
  PersonalizationRefs,
} from '@/types/chat'

export type ChatStreamEvent =
  | { type: 'metadata'; messageId?: string | null }
  | { type: 'personalization_refs'; refs: PersonalizationRefs }
  | { type: 'memory_candidate'; candidateId: string }
  | { type: 'answer_delta'; delta: string }
  | { type: 'answer_done' }
  | { type: 'tool_call_start'; toolCall: ChatToolCall }
  | { type: 'tool_call_end'; toolCall: ChatToolCall }
  | { type: 'knowledge_matches'; items: ChatKnowledgeMatch[] }
  | { type: 'reference'; reference: ChatReference }
  | { type: 'evidence_map'; items: ChatEvidenceItem[] }
  | { type: 'reflection_status'; status: ReflectionStatusPayload }
  | { type: 'reflection_trace'; trace: ReflectionTracePayload }
  | { type: 'image_result'; imageUrls: string[] }
  | { type: 'error'; message: string }
