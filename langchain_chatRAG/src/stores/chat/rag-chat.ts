import { defineStore } from 'pinia'
import { adaptMultiChatChunk } from '@/adapters/stream/multi-chat'
import {
  listKnowledgeBases,
  listSearchEngines,
  streamKnowledgeBaseChat,
  uploadTempDocs,
  type KnowledgeBaseOption,
} from '@/api/knowledge-base'
import type { ChatMessage } from '@/types/chat'
import { createId } from '@/utils/ids'
import { readLocalStorage, writeLocalStorage } from '@/utils/local-storage'
import { formatTime } from '@/utils/time'
import { useModelConfigStore } from '../model-config'
import { useSessionManagerStore } from '../session-manager'

type RagMode = 'local_kb' | 'temp_kb' | 'search_engine'

const MESSAGE_STORAGE_KEY = 'chatrag.rag.messages'

const initialMessages = (): Record<string, ChatMessage[]> =>
  readLocalStorage<Record<string, ChatMessage[]>>(MESSAGE_STORAGE_KEY, {})

const serializeHistory = (messages: ChatMessage[], historyLen: number) => {
  const chatMessages = messages.filter(
    (message) => message.role === 'user' || message.role === 'assistant',
  )
  const recentMessages = historyLen > 0 ? chatMessages.slice(-historyLen * 2) : []

  return recentMessages.map((message) => ({
    role: message.role,
    content: message.content,
  }))
}

export const useRagChatStore = defineStore('rag-chat', {
  state: () => ({
    draft: '',
    isStreaming: false,
    lastError: '',
    knowledgeBaseError: '',
    isLoadingKnowledgeBases: false,
    isLoadingSearchEngines: false,
    isUploadingTempDocs: false,
    knowledgeBases: [] as KnowledgeBaseOption[],
    searchEngineOptions: [] as string[],
    mode: 'local_kb' as RagMode,
    selectedKb: '',
    tempKnowledgeId: '',
    tempFileNames: [] as string[],
    searchEngine: 'bing',
    historyLen: 3,
    topK: 5,
    scoreThreshold: 1,
    enableGraph: false,
    graphHops: 2,
    graphContextInPrompt: true,
    graphContextMaxChars: 1600,
    enableRerank: false,
    rerankTopN: 5,
    rerankerModel: '',
    rerankerMaxLength: 512,
    rerankDocMaxChars: 1200,
    answersPerQuestion: 2,
    enableReflectionRag: false,
    maxReflectionRounds: 3,
    reflectionScoreThreshold: 0.75,
    reflectionGraphContextMode: 'auto' as 'off' | 'on' | 'auto',
    returnReflectionTrace: true,
    showReflectionStatus: true,
    returnDirect: false,
    enforceEvidence: true,
    messagesBySession: initialMessages(),
  }),
  getters: {
    currentMessages: (state) => {
      const sessionStore = useSessionManagerStore()
      const activeId = sessionStore.getActiveSessionId('rag')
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
    setMode(value: RagMode) {
      this.mode = value
      this.lastError = ''
    },
    setSelectedKb(value: string) {
      this.selectedKb = value
      this.lastError = ''
    },
    setTempKnowledgeId(value: string) {
      this.tempKnowledgeId = value
      this.lastError = ''
    },
    setSearchEngine(value: string) {
      this.searchEngine = value
      this.lastError = ''
    },
    setHistoryLen(value: number) {
      if (Number.isFinite(value)) {
        this.historyLen = Math.min(20, Math.max(0, Math.round(value)))
      }
    },
    setTopK(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.topK = Math.min(20, Math.max(1, Math.round(value)))
      }
    },
    setScoreThreshold(value: number) {
      if (Number.isFinite(value)) {
        this.scoreThreshold = Math.min(2, Math.max(0, value))
      }
    },
    setEnableGraph(value: boolean) {
      this.enableGraph = value
    },
    setGraphHops(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.graphHops = Math.min(6, Math.max(1, Math.round(value)))
      }
    },
    setGraphContextInPrompt(value: boolean) {
      this.graphContextInPrompt = value
    },
    setGraphContextMaxChars(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.graphContextMaxChars = Math.min(6000, Math.max(200, Math.round(value)))
      }
    },
    setEnableRerank(value: boolean) {
      this.enableRerank = value
    },
    setRerankTopN(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.rerankTopN = Math.min(20, Math.max(1, Math.round(value)))
      }
    },
    setRerankerModel(value: string) {
      this.rerankerModel = value
    },
    setRerankerMaxLength(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.rerankerMaxLength = Math.min(4096, Math.max(64, Math.round(value)))
      }
    },
    setRerankDocMaxChars(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.rerankDocMaxChars = Math.min(6000, Math.max(200, Math.round(value)))
      }
    },
    setAnswersPerQuestion(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.answersPerQuestion = Math.min(20, Math.max(1, Math.round(value)))
      }
    },
    setEnableReflectionRag(value: boolean) {
      this.enableReflectionRag = value
    },
    setMaxReflectionRounds(value: number) {
      if (Number.isFinite(value) && value > 0) {
        this.maxReflectionRounds = Math.min(3, Math.max(1, Math.round(value)))
      }
    },
    setReflectionScoreThreshold(value: number) {
      if (Number.isFinite(value)) {
        this.reflectionScoreThreshold = Math.min(0.95, Math.max(0.5, value))
      }
    },
    setReflectionGraphContextMode(value: 'off' | 'on' | 'auto') {
      this.reflectionGraphContextMode = value
    },
    setReturnReflectionTrace(value: boolean) {
      this.returnReflectionTrace = value
    },
    setShowReflectionStatus(value: boolean) {
      this.showReflectionStatus = value
    },
    setReturnDirect(value: boolean) {
      this.returnDirect = value
    },
    setEnforceEvidence(value: boolean) {
      this.enforceEvidence = value
    },
    async ensureKnowledgeBasesLoaded(force = false) {
      if (this.knowledgeBases.length && !force) {
        return
      }

      this.isLoadingKnowledgeBases = true
      this.knowledgeBaseError = ''
      try {
        const knowledgeBases = await listKnowledgeBases()
        this.knowledgeBases = knowledgeBases
        if (!this.selectedKb && knowledgeBases.length) {
          this.selectedKb = knowledgeBases[0].name
        }
      } catch (error) {
        this.knowledgeBaseError =
          error instanceof Error ? error.message : '知识库列表加载失败。'
      } finally {
        this.isLoadingKnowledgeBases = false
      }
    },
    async ensureSearchEnginesLoaded(force = false) {
      if (this.searchEngineOptions.length && !force) {
        return
      }

      this.isLoadingSearchEngines = true
      try {
        const options = await listSearchEngines()
        this.searchEngineOptions = options
        if (!options.includes(this.searchEngine)) {
          this.searchEngine = options[0] ?? 'bing'
        }
      } catch (error) {
        this.lastError = error instanceof Error ? error.message : '搜索引擎列表加载失败。'
        if (!this.searchEngineOptions.length) {
          this.searchEngineOptions = ['bing', 'duckduckgo']
        }
      } finally {
        this.isLoadingSearchEngines = false
      }
    },
    async uploadTempFiles(files: File[]) {
      if (!files.length) return

      this.isUploadingTempDocs = true
      this.lastError = ''
      try {
        const result = await uploadTempDocs(files)
        this.tempKnowledgeId = result.id
        this.tempFileNames = files.map((file) => file.name)
      } catch (error) {
        this.lastError = error instanceof Error ? error.message : '临时文件上传失败。'
      } finally {
        this.isUploadingTempDocs = false
      }
    },
    clearTempFiles() {
      this.tempFileNames = []
      this.tempKnowledgeId = ''
    },
    clearCurrentSession() {
      const sessionStore = useSessionManagerStore()
      const activeId = sessionStore.ensureScopeSession('rag')
      this.messagesBySession[activeId] = []
      sessionStore.touchSession('rag', activeId)
      this.persistMessages()
    },
    async sendDraft() {
      const content = this.draft.trim()
      if (!content || this.isStreaming) return

      const sessionStore = useSessionManagerStore()
      const modelConfigStore = useModelConfigStore()
      const activeId = sessionStore.ensureScopeSession('rag')
      this.ensureSession(activeId)
      this.lastError = ''

      const target =
        this.mode === 'local_kb'
          ? this.selectedKb
          : this.mode === 'temp_kb'
            ? this.tempKnowledgeId.trim()
            : this.searchEngine.trim()

      if (!target) {
        this.lastError =
          this.mode === 'local_kb'
            ? '请先选择知识库。'
            : this.mode === 'temp_kb'
              ? '请先上传临时文件。'
              : '请先选择搜索引擎。'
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
        knowledgeMatches: [],
        sourceQuery: content,
        reflectionStatus: undefined,
        reflectionTrace: undefined,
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
      sessionStore.touchSession('rag', activeId)

      try {
        let messages = serializeHistory(this.messagesBySession[activeId].slice(0, -1), this.historyLen)

        if (modelConfigStore.config.systemPrompt.trim()) {
          messages = [
            { role: 'system', content: modelConfigStore.config.systemPrompt.trim() },
            ...messages,
          ]
        }

        await streamKnowledgeBaseChat(
          this.mode,
          target,
          {
            messages,
            model: modelConfigStore.config.model,
            stream: true,
            temperature: modelConfigStore.config.temperature,
            max_tokens: modelConfigStore.config.maxTokens,
          },
          {
            history_len: this.historyLen,
            top_k: this.topK,
            score_threshold: this.scoreThreshold,
            answers_per_question: this.answersPerQuestion,
            prompt_name: 'default',
            return_direct: this.returnDirect,
            enforce_evidence: this.enforceEvidence,
            return_evidence_mapping: this.enforceEvidence,
            enable_graph: this.enableGraph,
            graph_hops: this.graphHops,
            graph_context_in_prompt: this.graphContextInPrompt,
            graph_context_max_chars: this.graphContextMaxChars,
            enable_rerank: this.enableRerank,
            rerank_top_n: this.rerankTopN,
            reranker_model: this.rerankerModel || undefined,
            reranker_max_length: this.rerankerMaxLength,
            rerank_doc_max_chars: this.rerankDocMaxChars,
            enable_reflection_rag: this.enableReflectionRag,
            max_reflection_rounds: this.maxReflectionRounds,
            reflection_score_threshold: this.reflectionScoreThreshold,
            return_reflection_trace: this.returnReflectionTrace,
            reflection_graph_context_mode: this.reflectionGraphContextMode,
          },
          {
            onMessage: (chunk) => {
              const events = adaptMultiChatChunk(chunk)
              for (const event of events) {
                if (event.type === 'metadata') {
                  assistantMessage.backendMessageId = event.messageId ?? null
                  this.persistMessages()
                }

                if (event.type === 'answer_delta') {
                  assistantMessage.content += event.delta
                  if (!this.showReflectionStatus) {
                    assistantMessage.reflectionStatus = undefined
                  }
                  this.persistMessages()
                }

                if (event.type === 'knowledge_matches') {
                  assistantMessage.knowledgeMatches = event.items
                  this.persistMessages()
                }

                if (event.type === 'reflection_status') {
                  assistantMessage.reflectionStatus = event.status
                  this.persistMessages()
                }

                if (event.type === 'reflection_trace') {
                  assistantMessage.reflectionTrace = event.trace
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
  },
})
