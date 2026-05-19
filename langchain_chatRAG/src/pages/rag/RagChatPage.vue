<template>
  <ChatPageLayout
    mode-label="RAG Chat"
    title="你今天想问点什么？"
    description=" "
    :model-name="modelConfigStore.config.model"
    :chips="[]"
    :messages="chatStore.currentMessages"
    :insights="insights"
    :draft="chatStore.draft"
    :loading="chatStore.isStreaming"
    :sessions="sessionStore.getScopeSessions('rag')"
    :active-session-id="sessionStore.getActiveSessionId('rag')"
    :collapsed="sessionStore.collapsed.rag"
    settings-title="检索与生成配置"
    @toggle-session-collapse="sessionStore.toggleCollapsed('rag')"
    @create-session="handleCreateSession"
    @select-session="handleSelectSession"
    @rename-session="handleRenameSession"
    @export-session="handleExportSession"
    @clear-session="handleClearSession"
    @delete-session="handleDeleteSession"
    @update:draft="chatStore.setDraft"
    @submit="chatStore.sendDraft"
    @open-model-config="modelConfigStore.setOpen(true)"
  >
    <template #sidebar-extra>
      <RagSettingsPanel
        :mode="chatStore.mode"
        :selected-kb="chatStore.selectedKb"
        :selected-kb-type="((chatStore.knowledgeBases.find((item) => item.name === chatStore.selectedKb)?.raw as Record<string, unknown> | undefined)?.kb_type as 'generic_file' | 'qa_separated' | undefined)"
        :temp-knowledge-id="chatStore.tempKnowledgeId"
        :temp-file-names="chatStore.tempFileNames"
        :search-engine="chatStore.searchEngine"
        :search-engine-options="chatStore.searchEngineOptions"
        :history-len="chatStore.historyLen"
        :top-k="chatStore.topK"
        :score-threshold="chatStore.scoreThreshold"
        :enable-graph="chatStore.enableGraph"
        :graph-hops="chatStore.graphHops"
        :graph-context-in-prompt="chatStore.graphContextInPrompt"
        :graph-context-max-chars="chatStore.graphContextMaxChars"
        :enable-rerank="chatStore.enableRerank"
        :rerank-top-n="chatStore.rerankTopN"
        :reranker-model="chatStore.rerankerModel"
        :reranker-max-length="chatStore.rerankerMaxLength"
        :rerank-doc-max-chars="chatStore.rerankDocMaxChars"
        :answers-per-question="chatStore.answersPerQuestion"
        :enable-reflection-rag="chatStore.enableReflectionRag"
        :max-reflection-rounds="chatStore.maxReflectionRounds"
        :reflection-score-threshold="chatStore.reflectionScoreThreshold"
        :reflection-graph-context-mode="chatStore.reflectionGraphContextMode"
        :return-reflection-trace="chatStore.returnReflectionTrace"
        :show-reflection-status="chatStore.showReflectionStatus"
        :return-direct="chatStore.returnDirect"
        :enforce-evidence="chatStore.enforceEvidence"
        :loading-knowledge-bases="chatStore.isLoadingKnowledgeBases"
        :loading-search-engines="chatStore.isLoadingSearchEngines"
        :uploading-temp-docs="chatStore.isUploadingTempDocs"
        :knowledge-bases="chatStore.knowledgeBases"
        :error="chatStore.knowledgeBaseError || chatStore.lastError"
        @update:mode="chatStore.setMode"
        @update:selected-kb="chatStore.setSelectedKb"
        @update:search-engine="chatStore.setSearchEngine"
        @update:history-len="chatStore.setHistoryLen"
        @update:top-k="chatStore.setTopK"
        @update:score-threshold="chatStore.setScoreThreshold"
        @update:enable-graph="chatStore.setEnableGraph"
        @update:graph-hops="chatStore.setGraphHops"
        @update:graph-context-in-prompt="chatStore.setGraphContextInPrompt"
        @update:graph-context-max-chars="chatStore.setGraphContextMaxChars"
        @update:enable-rerank="chatStore.setEnableRerank"
        @update:rerank-top-n="chatStore.setRerankTopN"
        @update:reranker-model="chatStore.setRerankerModel"
        @update:reranker-max-length="chatStore.setRerankerMaxLength"
        @update:rerank-doc-max-chars="chatStore.setRerankDocMaxChars"
        @update:answers-per-question="chatStore.setAnswersPerQuestion"
        @update:enable-reflection-rag="chatStore.setEnableReflectionRag"
        @update:max-reflection-rounds="chatStore.setMaxReflectionRounds"
        @update:reflection-score-threshold="chatStore.setReflectionScoreThreshold"
        @update:reflection-graph-context-mode="chatStore.setReflectionGraphContextMode"
        @update:return-reflection-trace="chatStore.setReturnReflectionTrace"
        @update:show-reflection-status="chatStore.setShowReflectionStatus"
        @update:return-direct="chatStore.setReturnDirect"
        @update:enforce-evidence="chatStore.setEnforceEvidence"
        @upload-temp-files="chatStore.uploadTempFiles"
      />
    </template>
  </ChatPageLayout>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import ChatPageLayout from '@/components/chat/ChatPageLayout.vue'
import RagSettingsPanel from '@/components/settings/RagSettingsPanel.vue'
import { useRagChatStore } from '@/stores/chat/rag-chat'
import { useModelConfigStore } from '@/stores/model-config'
import { useSessionManagerStore } from '@/stores/session-manager'
import { downloadTextFile } from '@/utils/download'
import { messagesToMarkdown } from '@/utils/export-chat'

const insights = [
  {
    title: '检索模式',
    description: '支持知识库问答、文件对话与搜索引擎问答三种入口。',
  },
  {
    title: '证据映射',
    description: '回答下方会展示来源引用，以及结论到证据的映射关系。',
  },
  {
    title: '模型复用',
    description: '当前页面直接复用全局模型配置弹窗中的平台与模型选择。',
  },
]

const chatStore = useRagChatStore()
const modelConfigStore = useModelConfigStore()
const sessionStore = useSessionManagerStore()

onMounted(() => {
  void chatStore.ensureKnowledgeBasesLoaded()
  void chatStore.ensureSearchEnginesLoaded()
  void modelConfigStore.ensureAvailableModels().catch((error) => {
    chatStore.lastError = error instanceof Error ? error.message : '模型列表加载失败。'
  })
})

const handleCreateSession = () => {
  const session = sessionStore.createSession('rag')
  chatStore.ensureSession(session.id)
}

const handleSelectSession = (sessionId: string) => {
  sessionStore.setActiveSession('rag', sessionId)
  chatStore.ensureSession(sessionId)
}

const handleRenameSession = (sessionId: string) => {
  const current = sessionStore.getScopeSessions('rag').find((item) => item.id === sessionId)
  const nextTitle = window.prompt('请输入新的会话名称', current?.title ?? '')
  if (nextTitle) {
    sessionStore.renameSession('rag', sessionId, nextTitle)
  }
}

const handleExportSession = (sessionId: string) => {
  const session = sessionStore.getScopeSessions('rag').find((item) => item.id === sessionId)
  if (!session) return
  const markdown = messagesToMarkdown(session.title, chatStore.messagesBySession[sessionId] ?? [])
  downloadTextFile(`${session.title}.md`, markdown)
}

const handleClearSession = (sessionId: string) => {
  chatStore.messagesBySession[sessionId] = []
  chatStore.persistMessages()
  sessionStore.touchSession('rag', sessionId)
}

const handleDeleteSession = (sessionId: string) => {
  const nextActive = sessionStore.deleteSession('rag', sessionId)
  chatStore.removeSession(sessionId)
  if (nextActive) {
    chatStore.ensureSession(nextActive)
  }
}
</script>
