import { defineStore } from 'pinia'
import { adaptMultiChatChunk } from '@/adapters/stream/multi-chat'
import { listKnowledgeBases, type KnowledgeBaseOption } from '@/api/knowledge-base'
import {
  extractPersonalizedMessageMemoryWithLlm,
  type PersonalizedExtractMemoryResult,
} from '@/api/personalized-admin'
import {
  getPersonalizedProfile,
  listPersonalizedMemories,
  listPersonalizedPlans,
  streamPersonalizedChat,
  type PersonalizedMemory,
  type PersonalizedPlan,
  type PersonalizedProfile,
} from '@/api/personalized-rag'
import { listPersonalizedWorkLogs, type PersonalizedWorkLogItem } from '@/api/personalized-admin'
import type { ChatMessage } from '@/types/chat'
import { createId } from '@/utils/ids'
import { readLocalStorage, writeLocalStorage } from '@/utils/local-storage'
import { formatTime } from '@/utils/time'
import { router } from '@/router'
import { useModelConfigStore } from '../model-config'
import { usePersonalizedDraftStore } from '../personalized-draft'
import { useSessionManagerStore } from '../session-manager'

const MESSAGE_STORAGE_KEY = 'chatrag.personalized.messages'

const initialMessages = (): Record<string, ChatMessage[]> =>
  readLocalStorage<Record<string, ChatMessage[]>>(MESSAGE_STORAGE_KEY, {})

const serializeHistory = (messages: ChatMessage[]) =>
  messages
    .filter((message) => message.role === 'user' || message.role === 'assistant')
    .map((message) => ({
      role: message.role,
      content: message.content,
    }))

export const usePersonalizedRagChatStore = defineStore('personalized-rag-chat', {
  state: () => ({
    draft: '',
    isStreaming: false,
    isLoadingKnowledgeBases: false,
    isLoadingContext: false,
    lastError: '',
    contextError: '',
    selectedKb: '',
    knowledgeBases: [] as KnowledgeBaseOption[],
    profile: {} as PersonalizedProfile,
    memories: [] as PersonalizedMemory[],
    plans: [] as PersonalizedPlan[],
    workLogs: [] as PersonalizedWorkLogItem[],
    enablePersonalization: true,
    autoMemoryCandidate: true,
    messagesBySession: initialMessages(),
  }),
  getters: {
    currentMessages: (state) => {
      const sessionStore = useSessionManagerStore()
      const activeId = sessionStore.getActiveSessionId('personalized')
      return state.messagesBySession[activeId] ?? []
    },
  },
  actions: {
    persistMessages() {
      writeLocalStorage(MESSAGE_STORAGE_KEY, this.messagesBySession)
    },
    ensureSession(sessionId: string) {
      if (!this.messagesBySession[sessionId]) {
        this.messagesBySession[sessionId] = []
        this.persistMessages()
      }
    },
    setDraft(value: string) {
      this.draft = value
    },
    setSelectedKb(value: string) {
      this.selectedKb = value
      this.lastError = ''
    },
    setEnablePersonalization(value: boolean) {
      this.enablePersonalization = value
    },
    setAutoMemoryCandidate(value: boolean) {
      this.autoMemoryCandidate = value
    },
    async ensureKnowledgeBasesLoaded(force = false) {
      if (this.knowledgeBases.length && !force) {
        return
      }

      this.isLoadingKnowledgeBases = true
      this.contextError = ''
      try {
        const knowledgeBases = await listKnowledgeBases()
        this.knowledgeBases = knowledgeBases
        if (!this.selectedKb && knowledgeBases.length) {
          this.selectedKb = knowledgeBases[0].name
        }
      } catch (error) {
        this.contextError = error instanceof Error ? error.message : '知识库列表加载失败。'
      } finally {
        this.isLoadingKnowledgeBases = false
      }
    },
    async ensureContextLoaded(force = false) {
      if (!force && (this.profile.identity || this.memories.length || this.plans.length || this.workLogs.length)) {
        return
      }

      this.isLoadingContext = true
      this.contextError = ''
      try {
        const [profile, memories, plans, workLogs] = await Promise.all([
          getPersonalizedProfile(),
          listPersonalizedMemories(),
          listPersonalizedPlans(),
          listPersonalizedWorkLogs(),
        ])
        this.profile = profile
        this.memories = memories
        this.plans = plans
        this.workLogs = workLogs
      } catch (error) {
        this.contextError = error instanceof Error ? error.message : '个性化上下文加载失败。'
      } finally {
        this.isLoadingContext = false
      }
    },
    clearCurrentSession() {
      const sessionStore = useSessionManagerStore()
      const activeId = sessionStore.ensureScopeSession('personalized')
      this.messagesBySession[activeId] = []
      sessionStore.touchSession('personalized', activeId)
      this.persistMessages()
    },
    async sendDraft() {
      const content = this.draft.trim()
      if (!content || this.isStreaming) return

      const sessionStore = useSessionManagerStore()
      const modelConfigStore = useModelConfigStore()
      const activeId = sessionStore.ensureScopeSession('personalized')
      this.ensureSession(activeId)
      this.lastError = ''

      if (!this.selectedKb) {
        this.lastError = '请先选择知识库。'
        return
      }

      const userMessage: ChatMessage = {
        id: createId('msg'),
        role: 'user',
        content,
        createdAt: formatTime(),
      }
      const assistantSeed: ChatMessage = {
        id: createId('msg'),
        role: 'assistant',
        content: '',
        createdAt: formatTime(),
        isStreaming: true,
        references: [],
      }

      this.messagesBySession[activeId] = [...this.messagesBySession[activeId], userMessage, assistantSeed]
      this.persistMessages()
      const assistantMessage =
        this.messagesBySession[activeId][this.messagesBySession[activeId].length - 1]

      if (!assistantMessage) {
        throw new Error('Assistant message slot was not created.')
      }

      this.draft = ''
      this.isStreaming = true
      sessionStore.touchSession('personalized', activeId)

      try {
        let messages = serializeHistory(this.messagesBySession[activeId].slice(0, -1))

        if (modelConfigStore.config.systemPrompt.trim()) {
          messages = [
            { role: 'system', content: modelConfigStore.config.systemPrompt.trim() },
            ...messages,
          ]
        }

        await streamPersonalizedChat(
          {
            messages,
            model: modelConfigStore.config.model,
            stream: true,
            temperature: modelConfigStore.config.temperature,
            max_tokens: modelConfigStore.config.maxTokens,
          },
          {
            mode: 'local_kb',
            kb_name: this.selectedKb,
            conversation_id: activeId,
            top_k: 5,
            score_threshold: 1,
            prompt_name: 'default',
            enable_personalization: this.enablePersonalization,
            auto_memory_candidate: this.autoMemoryCandidate,
          },
          {
            onMessage: (chunk) => {
              const events = adaptMultiChatChunk(chunk)
              for (const event of events) {
                if (event.type === 'metadata') {
                  assistantMessage.backendMessageId = event.messageId ?? null
                  this.persistMessages()
                }

                if (event.type === 'personalization_refs') {
                  assistantMessage.personalizationRefs = event.refs
                  this.persistMessages()
                }

                if (event.type === 'knowledge_matches') {
                  assistantMessage.knowledgeMatches = event.items
                  this.persistMessages()
                }

                if (event.type === 'memory_candidate') {
                  assistantMessage.memoryCandidateId = event.candidateId
                  this.persistMessages()
                }

                if (event.type === 'answer_delta') {
                  assistantMessage.content += event.delta
                  this.persistMessages()
                }

                if (event.type === 'reference') {
                  assistantMessage.references = [...(assistantMessage.references ?? []), event.reference]
                  this.persistMessages()
                }

                if (event.type === 'evidence_map') {
                  assistantMessage.evidenceMapping = event.items
                  this.persistMessages()
                }

                if (event.type === 'error') {
                  assistantMessage.content = assistantMessage.content || event.message
                  assistantMessage.isStreaming = false
                  this.lastError = event.message
                  this.isStreaming = false
                  this.persistMessages()
                }

                if (event.type === 'answer_done') {
                  assistantMessage.isStreaming = false
                  this.isStreaming = false
                  this.persistMessages()
                }
              }
            },
          },
        )
      } catch (error) {
        const message = error instanceof Error ? error.message : '发送消息失败。'
        assistantMessage.content = assistantMessage.content || message
        assistantMessage.isStreaming = false
        this.lastError = message
      } finally {
        assistantMessage.isStreaming = false
        this.isStreaming = false
        this.persistMessages()
      }
    },
    removeSession(sessionId: string) {
      delete this.messagesBySession[sessionId]
      this.persistMessages()
    },
    async extractMemoryDrafts(messageId: string) {
      const sessionStore = useSessionManagerStore()
      const draftStore = usePersonalizedDraftStore()
      const activeId = sessionStore.getActiveSessionId('personalized')
      const messages = this.messagesBySession[activeId] ?? []
      const targetIndex = messages.findIndex((item) => item.id === messageId)
      const target = targetIndex >= 0 ? messages[targetIndex] : null
      if (!target || target.role !== 'assistant') {
        throw new Error('未找到可提炼的回答消息。')
      }
      if (target.memoryExtractState === 'extracting') {
        return
      }
      if (!target.backendMessageId) {
        throw new Error('当前回答尚未同步到后端，暂时无法提炼记忆。')
      }

      const sourceQuery =
        [...messages.slice(0, targetIndex)]
          .reverse()
          .find((item) => item.role === 'user')?.content || target.sourceQuery || ''

      target.memoryExtractState = 'extracting'
      target.memoryExtractSummary = null
      this.lastError = ''

      try {
        const result = await extractPersonalizedMessageMemoryWithLlm(target.backendMessageId, {
          conversation_id: activeId,
          query: sourceQuery,
          answer: target.content,
          knowledge_matches: (target.knowledgeMatches ?? []).map((item) => ({ ...item })),
          personalization_refs: (target.personalizationRefs ?? {}) as Record<string, unknown>,
          kb_name: this.selectedKb,
        })

        const items = (result as PersonalizedExtractMemoryResult).items ?? []
        if (!items.length) {
          target.memoryExtractState = 'done'
          target.memoryExtractSummary = '本轮没有适合长期沉淀的记忆。'
          return
        }

        draftStore.setPendingExtraction({
          items,
          sourceConversationId: result.conversation_id || activeId,
          sourceMessageContext: {
            messageId: target.backendMessageId,
            conversationId: result.conversation_id || activeId,
            query: sourceQuery,
            answer: target.content,
            kbName: this.selectedKb,
            knowledgeMatches: target.knowledgeMatches ?? [],
            personalizationRefs: target.personalizationRefs ?? null,
          },
        })
        target.memoryExtractState = 'done'
        target.memoryExtractSummary = `已生成 ${items.length} 条候选记忆草稿。`
        await router.push('/personalized-rag/memory')
      } catch (error) {
        const message = error instanceof Error ? error.message : '提炼记忆失败。'
        target.memoryExtractState = 'error'
        target.memoryExtractSummary = message
        this.lastError = message
        throw error instanceof Error ? error : new Error(message)
      }
    },
  },
})
