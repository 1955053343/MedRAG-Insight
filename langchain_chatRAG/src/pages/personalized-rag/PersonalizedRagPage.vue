<template>
  <Transition name="toast-fade">
    <div
      v-if="activeToast"
      class="fixed right-8 top-6 z-[90] rounded-2xl border px-4 py-3 text-sm shadow-[0_18px_40px_rgba(15,23,42,0.16)] backdrop-blur-xl"
      :class="
        activeToast.type === 'error'
          ? 'border-rose-200 bg-white/95 text-rose-600'
          : 'border-emerald-200 bg-white/95 text-emerald-700'
      "
    >
      {{ activeToast.message }}
    </div>
  </Transition>

  <ChatPageLayout
    mode-label="Personalized RAG"
    title="让系统结合你的长期背景与当前任务来回答。"
    description="这里不是只查知识库，而是把用户画像、记忆、计划和工作日志一起纳入问答上下文。"
    hero-offset-class="pt-[10vh]"
    :model-name="modelConfigStore.config.model"
    :chips="['Profile', 'Memory', 'Plan', 'Work Log']"
    :messages="chatStore.currentMessages"
    :enable-memory-extract="true"
    :insights="insights"
    :draft="chatStore.draft"
    :loading="chatStore.isStreaming"
    :sessions="sessionStore.getScopeSessions('personalized')"
    :active-session-id="sessionStore.getActiveSessionId('personalized')"
    :collapsed="sessionStore.collapsed.personalized"
    settings-title="个性化设置"
    @toggle-session-collapse="sessionStore.toggleCollapsed('personalized')"
    @create-session="handleCreateSession"
    @select-session="handleSelectSession"
    @rename-session="handleRenameSession"
    @export-session="handleExportSession"
    @clear-session="handleClearSession"
    @delete-session="handleDeleteSession"
    @update:draft="chatStore.setDraft"
    @submit="chatStore.sendDraft"
    @open-model-config="modelConfigStore.setOpen(true)"
    @extract-memory="handleExtractMemory"
  >
    <template #composer-prefix>
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-full border border-blue-200/80 bg-white/90 px-4 py-2 text-sm font-medium text-blue-700 shadow-[0_12px_24px_rgba(148,163,184,0.14)] transition hover:border-blue-300 hover:bg-white hover:text-blue-800"
        @click="overviewOpen = true"
      >
        <Sparkles class="size-4" />
        <span>个性化概览</span>
      </button>
    </template>

    <template #sidebar-extra>
      <PersonalizedSettingsPanel
        :profile="chatStore.profile"
        :enabled-memory-count="enabledMemoryCount"
        :active-plan-count="activePlanCount"
        :work-log-count="chatStore.workLogs.length"
        :selected-kb="chatStore.selectedKb"
        :knowledge-bases="chatStore.knowledgeBases"
        :loading-knowledge-bases="chatStore.isLoadingKnowledgeBases || chatStore.isLoadingContext"
        :enable-personalization="chatStore.enablePersonalization"
        :auto-memory-candidate="chatStore.autoMemoryCandidate"
        :error="chatStore.contextError || chatStore.lastError"
        @update:selected-kb="chatStore.setSelectedKb"
        @update:enable-personalization="chatStore.setEnablePersonalization"
        @update:auto-memory-candidate="chatStore.setAutoMemoryCandidate"
      />
    </template>
  </ChatPageLayout>

  <PersonalizationOverviewModal
    :open="overviewOpen"
    :selected-kb="chatStore.selectedKb"
    :enable-personalization="chatStore.enablePersonalization"
    :auto-memory-candidate="chatStore.autoMemoryCandidate"
    :profile="chatStore.profile"
    :memories="chatStore.memories"
    :plans="chatStore.plans"
    :work-logs="chatStore.workLogs"
    @close="overviewOpen = false"
  />
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import ChatPageLayout from '@/components/chat/ChatPageLayout.vue'
import PersonalizationOverviewModal from '@/components/personalized/PersonalizationOverviewModal.vue'
import PersonalizedSettingsPanel from '@/components/settings/PersonalizedSettingsPanel.vue'
import { usePersonalizedRagChatStore } from '@/stores/chat/personalized-rag-chat'
import { useModelConfigStore } from '@/stores/model-config'
import { useSessionManagerStore } from '@/stores/session-manager'
import { downloadTextFile } from '@/utils/download'
import { messagesToMarkdown } from '@/utils/export-chat'

const insights = [
  {
    title: '多源个性化召回',
    description: '回答时同时参考知识库、画像、记忆、计划和工作日志，而不是只做文档检索。',
  },
  {
    title: '回答级可解释来源',
    description: '每条 assistant 回答下方都会展示本轮实际注入了哪些画像、记忆、计划和日志。',
  },
  {
    title: '候选记忆闭环',
    description: '回答结束后可自动生成候选记忆，后续到记忆管理页确认，再参与下一轮回答。',
  },
]

const chatStore = usePersonalizedRagChatStore()
const modelConfigStore = useModelConfigStore()
const sessionStore = useSessionManagerStore()

const enabledMemoryCount = computed(
  () => chatStore.memories.filter((item) => item.confirmed && item.enabled).length,
)
const activePlanCount = computed(
  () => chatStore.plans.filter((item) => ['todo', 'doing', 'blocked'].includes(item.status || '')).length,
)
const overviewOpen = ref(false)

interface ToastState {
  type: 'success' | 'error'
  message: string
}

const toast = ref<ToastState | null>(null)
const toastTimer = ref<number | null>(null)
const activeToast = computed(() => toast.value)

onMounted(() => {
  void Promise.all([chatStore.ensureKnowledgeBasesLoaded(), chatStore.ensureContextLoaded()])
  void modelConfigStore.ensureAvailableModels().catch((error) => {
    chatStore.lastError = error instanceof Error ? error.message : '模型列表加载失败。'
  })
})

const handleCreateSession = () => {
  const session = sessionStore.createSession('personalized')
  chatStore.ensureSession(session.id)
}

const handleSelectSession = (sessionId: string) => {
  sessionStore.setActiveSession('personalized', sessionId)
  chatStore.ensureSession(sessionId)
}

const handleRenameSession = (sessionId: string) => {
  const current = sessionStore
    .getScopeSessions('personalized')
    .find((item) => item.id === sessionId)
  const nextTitle = window.prompt('请输入新的会话名称', current?.title ?? '')
  if (nextTitle) {
    sessionStore.renameSession('personalized', sessionId, nextTitle)
  }
}

const handleExportSession = (sessionId: string) => {
  const session = sessionStore.getScopeSessions('personalized').find((item) => item.id === sessionId)
  if (!session) return
  const markdown = messagesToMarkdown(session.title, chatStore.messagesBySession[sessionId] ?? [])
  downloadTextFile(`${session.title}.md`, markdown)
}

const handleClearSession = (sessionId: string) => {
  chatStore.messagesBySession[sessionId] = []
  chatStore.persistMessages()
  sessionStore.touchSession('personalized', sessionId)
}

const handleDeleteSession = (sessionId: string) => {
  const nextActive = sessionStore.deleteSession('personalized', sessionId)
  chatStore.removeSession(sessionId)
  if (nextActive) {
    chatStore.ensureSession(nextActive)
  }
}

const pushToast = (type: ToastState['type'], message: string) => {
  toast.value = { type, message }
  if (toastTimer.value !== null) {
    window.clearTimeout(toastTimer.value)
  }
  toastTimer.value = window.setTimeout(() => {
    toast.value = null
    toastTimer.value = null
  }, 2600)
}

const handleExtractMemory = async (messageId: string) => {
  try {
    await chatStore.extractMemoryDrafts(messageId)
  } catch (error) {
    pushToast('error', error instanceof Error ? error.message : '提炼记忆失败。')
  }
}

onBeforeUnmount(() => {
  if (toastTimer.value !== null) {
    window.clearTimeout(toastTimer.value)
  }
})
</script>

<style scoped>
.toast-fade-enter-active,
.toast-fade-leave-active {
  transition: all 0.28s ease;
}

.toast-fade-enter-from,
.toast-fade-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
</style>
