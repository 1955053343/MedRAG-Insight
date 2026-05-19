import { defineStore } from 'pinia'
import type { PersonalizationRefs, ChatKnowledgeMatch } from '@/types/chat'
import type { PersonalizedMemoryDraftItem } from '@/api/personalized-admin'

export interface PendingMemorySourceContext {
  messageId: string
  conversationId?: string
  query?: string
  answer?: string
  kbName?: string
  knowledgeMatches?: ChatKnowledgeMatch[]
  personalizationRefs?: PersonalizationRefs | null
}

export const usePersonalizedDraftStore = defineStore('personalized-draft', {
  state: () => ({
    pendingExtractedMemories: [] as PersonalizedMemoryDraftItem[],
    sourceMessageContext: null as PendingMemorySourceContext | null,
    sourceConversationId: '',
  }),
  getters: {
    hasPendingDrafts: (state) => state.pendingExtractedMemories.length > 0,
  },
  actions: {
    setPendingExtraction(payload: {
      items: PersonalizedMemoryDraftItem[]
      sourceMessageContext: PendingMemorySourceContext
      sourceConversationId?: string
    }) {
      this.pendingExtractedMemories = payload.items.map((item) => ({
        content: item.content || '',
        category: item.category || 'fact',
        importance: item.importance ?? 2,
        reason: item.reason ?? item.source_summary ?? null,
        source_summary: item.source_summary ?? item.reason ?? null,
        source_type: item.source_type || 'llm_extracted',
        source_ref: item.source_ref || payload.sourceMessageContext.messageId,
        enabled: item.enabled ?? true,
        pinned: item.pinned ?? false,
        confirmed: item.confirmed ?? false,
      }))
      this.sourceMessageContext = payload.sourceMessageContext
      this.sourceConversationId =
        payload.sourceConversationId || payload.sourceMessageContext.conversationId || ''
    },
    updatePendingDraft(index: number, payload: Partial<PersonalizedMemoryDraftItem>) {
      if (!this.pendingExtractedMemories[index]) return
      this.pendingExtractedMemories[index] = {
        ...this.pendingExtractedMemories[index],
        ...payload,
      }
    },
    removePendingDraft(index: number) {
      this.pendingExtractedMemories.splice(index, 1)
    },
    clearPendingExtraction() {
      this.pendingExtractedMemories = []
      this.sourceMessageContext = null
      this.sourceConversationId = ''
    },
  },
})
