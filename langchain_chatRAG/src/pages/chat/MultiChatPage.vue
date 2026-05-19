<template>
  <ChatPageLayout
    mode-label="Multi-Chat"
    title="你今天想问点什么？"
    description=" "
    :model-name="modelConfigStore.config.model"
    :messages="chatStore.currentMessages"
    :insights="insights"
    :draft="chatStore.draft"
    :loading="chatStore.isStreaming"
    :image-preview-url="chatStore.attachedImagePreviewUrl"
    :image-name="chatStore.attachedImageFile?.name"
    :image-disabled="chatStore.useAgent || Boolean(chatStore.attachedFile)"
    :file-name="chatStore.attachedFile?.name"
    :file-disabled="chatStore.useAgent || Boolean(chatStore.attachedImageFile)"
    :sessions="sessionStore.getScopeSessions('multi')"
    :active-session-id="sessionStore.getActiveSessionId('multi')"
    :collapsed="sessionStore.collapsed.multi"
    settings-title="模型与工具设置"
    @toggle-session-collapse="sessionStore.toggleCollapsed('multi')"
    @create-session="handleCreateSession"
    @select-session="handleSelectSession"
    @rename-session="handleRenameSession"
    @export-session="handleExportSession"
    @clear-session="handleClearSession"
    @delete-session="handleDeleteSession"
    @retry-message="handleRetryMessage"
    @edit-message="handleEditMessage"
    @update:draft="chatStore.setDraft"
    @submit="chatStore.sendDraft"
    @open-model-config="modelConfigStore.setOpen(true)"
    @select-image="chatStore.setAttachedImage"
    @clear-image="chatStore.clearAttachedImage"
    @select-file="chatStore.setAttachedFile"
    @clear-file="chatStore.clearAttachedFile"
  >
    <template #sidebar-extra>
      <ToolSettingsPanel
        :use-agent="chatStore.useAgent"
        :use-mcp="chatStore.useMcp"
        :loading="chatStore.isLoadingTools"
        :error="chatStore.toolsError || chatStore.lastError"
        :tools="chatStore.tools"
        :selected-tools="chatStore.selectedTools"
        :attached-image-preview-url="chatStore.attachedImagePreviewUrl"
        @update:use-agent="chatStore.setUseAgent"
        @update:use-mcp="chatStore.setUseMcp"
        @update:selected-tools="chatStore.setSelectedTools"
      />
    </template>
  </ChatPageLayout>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import ChatPageLayout from '@/components/chat/ChatPageLayout.vue'
import ToolSettingsPanel from '@/components/settings/ToolSettingsPanel.vue'
import { useMultiChatStore } from '@/stores/chat/multi-chat'
import { useModelConfigStore } from '@/stores/model-config'
import { useSessionManagerStore } from '@/stores/session-manager'
import { downloadTextFile } from '@/utils/download'
import { messagesToMarkdown } from '@/utils/export-chat'

const chatStore = useMultiChatStore()
const modelConfigStore = useModelConfigStore()
const sessionStore = useSessionManagerStore()

const insights = [
  {
    title: '真实链路',
    description: '普通聊天走 /v1；开启 Agent 后切到 /chat/chat/completions。',
  },
  {
    title: '工具调用',
    description: '工具执行状态、参数和输出会直接挂在回答下方展示。',
  },
  {
    title: '附件策略',
    description: '图片走多模态聊天；普通文件会先转成临时知识库，再进入检索增强问答。',
  },
]

onMounted(() => {
  void chatStore.ensureToolsLoaded().catch((error) => {
    chatStore.lastError = error instanceof Error ? error.message : '工具列表加载失败。'
  })
  void modelConfigStore.ensureAvailableModels().catch((error) => {
    chatStore.lastError = error instanceof Error ? error.message : '模型列表加载失败。'
  })
})

const handleRetryMessage = (messageId: string) => {
  const messages = chatStore.currentMessages
  const index = messages.findIndex((item) => item.id === messageId)
  if (index <= 0) return

  const previousUserMessage = [...messages]
    .slice(0, index)
    .reverse()
    .find((item) => item.role === 'user')

  if (!previousUserMessage) return

  chatStore.setDraft(previousUserMessage.content)
  void chatStore.sendDraft()
}

const handleEditMessage = (messageId: string) => {
  const message = chatStore.currentMessages.find((item) => item.id === messageId)
  if (!message) return
  chatStore.setDraft(message.content)
}

const handleCreateSession = () => {
  const session = sessionStore.createSession('multi')
  chatStore.ensureSession(session.id)
}

const handleSelectSession = (sessionId: string) => {
  sessionStore.setActiveSession('multi', sessionId)
  chatStore.ensureSession(sessionId)
}

const handleRenameSession = (sessionId: string) => {
  const current = sessionStore.getScopeSessions('multi').find((item) => item.id === sessionId)
  const nextTitle = window.prompt('请输入新的会话名称', current?.title ?? '')
  if (nextTitle) {
    sessionStore.renameSession('multi', sessionId, nextTitle)
  }
}

const handleExportSession = (sessionId: string) => {
  const session = sessionStore.getScopeSessions('multi').find((item) => item.id === sessionId)
  if (!session) return
  const markdown = messagesToMarkdown(session.title, chatStore.messagesBySession[sessionId] ?? [])
  downloadTextFile(`${session.title}.md`, markdown)
}

const handleClearSession = (sessionId: string) => {
  chatStore.messagesBySession[sessionId] = []
  chatStore.persistMessages()
  sessionStore.touchSession('multi', sessionId)
}

const handleDeleteSession = (sessionId: string) => {
  const nextActive = sessionStore.deleteSession('multi', sessionId)
  chatStore.removeSession(sessionId)
  if (nextActive) {
    chatStore.ensureSession(nextActive)
  }
}
</script>
