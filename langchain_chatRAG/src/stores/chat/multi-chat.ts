import { defineStore } from 'pinia'
import { adaptMultiChatChunk } from '@/adapters/stream/multi-chat'
import { streamKnowledgeBaseChat, uploadTempDocs } from '@/api/knowledge-base'
import { getOpenAIFileContentUrl, streamChatCompletion, uploadOpenAIFile } from '@/api/openai'
import { listTools } from '@/api/tools'
import type { ChatMessage } from '@/types/chat'
import type { ToolDefinition } from '@/types/tool'
import { createId } from '@/utils/ids'
import { readLocalStorage, writeLocalStorage } from '@/utils/local-storage'
import { formatTime } from '@/utils/time'
import { useModelConfigStore } from '../model-config'
import { useSessionManagerStore } from '../session-manager'

const MESSAGE_STORAGE_KEY = 'chatrag.multi.messages'

const initialMessages = (): Record<string, ChatMessage[]> =>
  readLocalStorage<Record<string, ChatMessage[]>>(MESSAGE_STORAGE_KEY, {})

const serializeHistory = (messages: ChatMessage[]) =>
  messages
    .filter((message) => message.role === 'user' || message.role === 'assistant')
    .map((message) => ({
      role: message.role,
      content: message.content,
    }))

export const useMultiChatStore = defineStore('multi-chat', {
  state: () => ({
    draft: '',
    isStreaming: false,
    isLoadingTools: false,
    toolsError: '',
    messagesBySession: initialMessages(),
    tools: [] as ToolDefinition[],
    useAgent: false,
    useMcp: false,
    selectedTools: [] as string[],
    attachedImageFile: null as File | null,
    attachedImagePreviewUrl: '' as string,
    attachedFile: null as File | null,
    lastError: '',
  }),
  getters: {
    currentMessages: (state) => {
      const sessionStore = useSessionManagerStore()
      const activeId = sessionStore.getActiveSessionId('multi')
      return state.messagesBySession[activeId] ?? []
    },
  },
  actions: {
    persistMessages() {
      writeLocalStorage(MESSAGE_STORAGE_KEY, this.messagesBySession)
    },
    upsertToolCall(message: ChatMessage, nextToolCall: NonNullable<ChatMessage['toolCalls']>[number]) {
      const currentToolCalls = [...(message.toolCalls ?? [])]
      const existingIndex = currentToolCalls.findIndex(
        (item) =>
          item.id === nextToolCall.id ||
          (item.name === nextToolCall.name && item.arguments === nextToolCall.arguments),
      )

      if (existingIndex >= 0) {
        currentToolCalls[existingIndex] = {
          ...currentToolCalls[existingIndex],
          ...nextToolCall,
        }
      } else {
        currentToolCalls.push(nextToolCall)
      }

      message.toolCalls = currentToolCalls
    },
    appendAssistantDelta(message: ChatMessage, delta: string) {
      if (!delta) return

      const current = message.content || ''
      if (!current) {
        message.content = delta
        return
      }

      if (delta.startsWith(current)) {
        message.content += delta.slice(current.length)
        return
      }

      if (!current.endsWith(delta)) {
        message.content += delta
      }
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
    setUseAgent(value: boolean) {
      this.useAgent = value
      if (!value) {
        this.useMcp = false
        this.selectedTools = []
      }
    },
    setUseMcp(value: boolean) {
      this.useMcp = value
    },
    setSelectedTools(values: string[]) {
      this.selectedTools = values
    },
    async ensureToolsLoaded(force = false) {
      if (this.tools.length && !force) {
        return
      }

      this.isLoadingTools = true
      this.toolsError = ''
      try {
        const toolMap = await listTools()
        this.tools = Object.values(toolMap)
      } catch (error) {
        this.toolsError = error instanceof Error ? error.message : '工具列表加载失败。'
      } finally {
        this.isLoadingTools = false
      }
    },
    setAttachedImage(file: File | null) {
      if (this.attachedImagePreviewUrl) {
        URL.revokeObjectURL(this.attachedImagePreviewUrl)
      }

      this.attachedImageFile = file
      this.attachedImagePreviewUrl = file ? URL.createObjectURL(file) : ''
    },
    clearAttachedImage() {
      if (this.attachedImagePreviewUrl) {
        URL.revokeObjectURL(this.attachedImagePreviewUrl)
      }
      this.attachedImageFile = null
      this.attachedImagePreviewUrl = ''
    },
    setAttachedFile(file: File | null) {
      this.attachedFile = file
    },
    clearAttachedFile() {
      this.attachedFile = null
    },
    clearCurrentSession() {
      const sessionStore = useSessionManagerStore()
      const activeId = sessionStore.ensureScopeSession('multi')
      this.messagesBySession[activeId] = []
      sessionStore.touchSession('multi', activeId)
      this.persistMessages()
    },
    async sendDraft() {
      const content = this.draft.trim()
      if (!content || this.isStreaming) return

      if (this.useAgent && this.attachedImageFile) {
        this.lastError = '当前版本暂不支持 Agent 模式下同时发送图片，请先关闭 Agent 或移除图片。'
        return
      }
      if (this.useAgent && this.attachedFile) {
        this.lastError = '普通文件附件会转成临时知识库问答，请先关闭 Agent 后再发送。'
        return
      }
      if (this.attachedImageFile && this.attachedFile) {
        this.lastError = '当前版本暂不支持图片和普通文件同时上传，请保留其中一种附件。'
        return
      }

      const sessionStore = useSessionManagerStore()
      const modelConfigStore = useModelConfigStore()
      const activeId = sessionStore.ensureScopeSession('multi')
      this.ensureSession(activeId)
      this.lastError = ''

      const userMessage: ChatMessage = {
        id: createId('msg'),
        role: 'user',
        content,
        createdAt: formatTime(),
        imageUrls: this.attachedImagePreviewUrl ? [this.attachedImagePreviewUrl] : undefined,
      }
      const assistantSeed: ChatMessage = {
        id: createId('msg'),
        role: 'assistant',
        content: '',
        createdAt: formatTime(),
        isStreaming: true,
        toolCalls: [],
        references: [],
        knowledgeMatches: [],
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
      sessionStore.touchSession('multi', activeId)

      try {
        let messages: Array<Record<string, unknown>>
        if (this.attachedImageFile) {
          const uploaded = await uploadOpenAIFile(this.attachedImageFile)
          messages = [
            {
              role: 'user',
              content: [
                { type: 'text', text: content },
                { type: 'image_url', image_url: { url: getOpenAIFileContentUrl(uploaded.id) } },
              ],
            },
          ]
        } else {
          messages = serializeHistory(this.messagesBySession[activeId].slice(0, -1))
        }

        if (!this.attachedImageFile && modelConfigStore.config.systemPrompt.trim()) {
          messages = [
            { role: 'system', content: modelConfigStore.config.systemPrompt.trim() },
            ...messages,
          ]
        }

        const handleChunk = (chunk: unknown) => {
          const events = adaptMultiChatChunk(chunk)
          for (const event of events) {
            if (event.type === 'metadata') {
              assistantMessage.backendMessageId = event.messageId ?? null
            }

            if (event.type === 'answer_delta') {
              this.appendAssistantDelta(assistantMessage, event.delta)
            }

            if (event.type === 'tool_call_start') {
              this.upsertToolCall(assistantMessage, event.toolCall)
            }

            if (event.type === 'tool_call_end') {
              this.upsertToolCall(assistantMessage, event.toolCall)
            }

            if (event.type === 'reference') {
              assistantMessage.references = [...(assistantMessage.references ?? []), event.reference]
            }

            if (event.type === 'knowledge_matches') {
              assistantMessage.knowledgeMatches = event.items
            }

            if (event.type === 'evidence_map') {
              assistantMessage.evidenceMapping = event.items
            }

            if (event.type === 'image_result') {
              assistantMessage.imageUrls = [...(assistantMessage.imageUrls ?? []), ...event.imageUrls]
            }

            if (event.type === 'error') {
              assistantMessage.content = assistantMessage.content || event.message
              assistantMessage.isStreaming = false
              this.lastError = event.message
              this.isStreaming = false
            }

            if (event.type === 'answer_done') {
              assistantMessage.createdAt = formatTime()
              assistantMessage.isStreaming = false
              this.isStreaming = false
            }
          }
          this.persistMessages()
        }

        if (this.attachedFile) {
          const uploadResult = await uploadTempDocs([this.attachedFile])
          await streamKnowledgeBaseChat(
            'temp_kb',
            uploadResult.id,
            {
              messages,
              model: modelConfigStore.config.model,
              stream: true,
              temperature: modelConfigStore.config.temperature,
              max_tokens: modelConfigStore.config.maxTokens,
            },
            {
              history_len: 3,
              top_k: 5,
              score_threshold: 1,
              prompt_name: 'default',
              return_direct: false,
              enforce_evidence: true,
              return_evidence_mapping: true,
            },
            { onMessage: handleChunk },
          )
        } else {
          await streamChatCompletion(
            this.useAgent ? '/chat/chat/completions' : '/v1/chat/completions',
            {
              messages,
              model: modelConfigStore.config.model,
              stream: true,
              temperature: modelConfigStore.config.temperature,
              ...(this.useAgent
                ? {
                    extra_body: {
                      metadata: {},
                      conversation_id: activeId,
                      use_mcp: this.useMcp,
                    },
                    ...(this.selectedTools.length ? { tools: this.selectedTools } : {}),
                    ...(this.selectedTools.length === 1 ? { tool_choice: this.selectedTools[0] } : {}),
                  }
                : {}),
            },
            { onMessage: handleChunk },
          )
        }
      } catch (error) {
        const message = error instanceof Error ? error.message : '发送消息失败。'
        assistantMessage.content = assistantMessage.content || message
        assistantMessage.createdAt = formatTime()
        assistantMessage.isStreaming = false
        this.lastError = message
      } finally {
        if (assistantMessage.isStreaming) {
          assistantMessage.createdAt = formatTime()
        }
        assistantMessage.isStreaming = false
        this.isStreaming = false
        this.persistMessages()
        this.clearAttachedImage()
        this.clearAttachedFile()
      }
    },
    removeSession(sessionId: string) {
      delete this.messagesBySession[sessionId]
      this.persistMessages()
    },
  },
})
