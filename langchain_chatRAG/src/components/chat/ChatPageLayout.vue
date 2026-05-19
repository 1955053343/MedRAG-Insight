<template>
<section
  class="relative grid h-full min-h-0 transition-all duration-300"
  :class="
    appStore.sidebarOpen
      ? 'gap-5 xl:grid-cols-[22rem_minmax(0,1fr)]'
      : 'gap-0 grid-cols-[minmax(0,1fr)]'
  "
>
<button
  v-if="!appStore.sidebarOpen"
  type="button"
  class="absolute left-8 top-8 z-50 inline-flex size-10 items-center justify-center rounded-2xl border border-slate-200 bg-white/90 text-slate-500 shadow-sm transition hover:bg-white hover:text-slate-900"
  @click="appStore.toggleSidebar"
>
  <PanelLeftClose class="size-4.5 rotate-180" />
</button>
    <aside
  v-show="appStore.sidebarOpen"
  class="surface-panel-strong flex h-full min-h-0 flex-col overflow-hidden rounded-[32px] px-4 pb-4 pt-5 sm:px-5 shadow-[0_20px_70px_rgba(148,163,184,0.14)]"
>
      <div class="flex items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <div
            class="flex size-10 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-500/15 to-indigo-500/10 text-blue-600"
          >
            <Sparkles class="size-5" />
          </div>
          <div class="text-[18px] font-semibold text-slate-900">ChatServer-RAG</div>
        </div>

        <button
          type="button"
          class="inline-flex size-9 items-center justify-center rounded-2xl text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          @click="appStore.toggleSidebar"
        >
          <PanelLeftClose class="size-4.5" />
        </button>
      </div>

      <button
        type="button"
        class="mt-4 flex items-center justify-between rounded-[20px] border border-slate-200/70 bg-white/90 px-4 py-4 text-left shadow-[0_10px_30px_rgba(148,163,184,0.12)] transition hover:border-blue-200"
        @click="$emit('create-session')"
      >
        <span class="flex items-center gap-3 text-sm font-medium text-slate-800">
          <Plus class="size-4" />
          <span>新建对话</span>
        </span>
        <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">Ctrl+N</span>
      </button>

      <div class="mt-4 grid grid-cols-3 gap-2 rounded-[22px] bg-white/65 p-1.5">
        <button
          v-for="item in quickNavItems"
          :key="item.to"
          type="button"
          class="flex flex-col items-center gap-2 rounded-[18px] px-4 py-5 text-center transition"
          :class="
            isActive(item.to)
              ? 'bg-white text-blue-600 shadow-[0_12px_22px_rgba(148,163,184,0.14)]'
              : 'text-slate-500 hover:text-slate-800'
          "
          @click="navigate(item.to)"
        >
          <component :is="item.icon" class="size-6" />
          <span class="text-[11px] font-medium leading-4">{{ item.shortLabel }}</span>
        </button>
      </div>

      <div class="mt-4 min-h-0 rounded-[24px] border border-slate-200/70 bg-white/75 p-2">
        <button
          type="button"
          class="flex w-full items-center justify-between gap-3 px-2 py-2 text-left"
          @click="$emit('toggle-session-collapse')"
        >
          <div class="text-sm font-semibold text-slate-800">{{ currentSettingsTitle }}</div>
          <ChevronDown
            class="size-4 text-slate-400 transition"
            :class="collapsed ? '-rotate-90' : ''"
          />
        </button>

        <div v-if="!collapsed" class="mt-2 max-h-[28rem] overflow-y-auto pr-1 space-y-3">
          <slot name="sidebar-extra">
            <div class="space-y-2">
              <div
                v-for="insight in insights"
                :key="insight.title"
                class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3"
              >
                <div class="text-sm font-medium text-slate-800">{{ insight.title }}</div>
                <div class="mt-1 text-xs leading-5 text-slate-500">{{ insight.description }}</div>
              </div>
            </div>
          </slot>
        </div>
      </div>

      <div class="mt-4 flex min-h-0 flex-1 flex-col">
        <div class="flex items-center justify-between px-1">
          <div class="text-sm font-semibold text-slate-800">最近对话</div>
          <button
            type="button"
            class="inline-flex size-8 items-center justify-center rounded-xl text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <Search class="size-4" />
          </button>
        </div>

        <div class="mt-3 min-h-0 flex-1 overflow-auto pr-1">
          <SessionList
            :sessions="sessions"
            :active-session-id="activeSessionId"
            @select="$emit('select-session', $event)"
            @rename="$emit('rename-session', $event)"
            @export="$emit('export-session', $event)"
            @clear="$emit('clear-session', $event)"
            @delete="$emit('delete-session', $event)"
          />
        </div>

        <RouterLink
          to="/history"
          class="mt-3 flex items-center justify-between rounded-[18px] px-3 py-3 text-sm text-slate-500 transition hover:bg-white/70 hover:text-slate-800"
        >
          <span>查看全部历史记录</span>
          <ChevronRight class="size-4" />
        </RouterLink>
      </div>
    </aside>

    <div class="min-w-0 min-h-0 h-full overflow-hidden py-0">
<div class="relative surface-panel-strong flex h-full min-h-0 flex-col overflow-hidden rounded-[34px] px-4 pb-1 py-0 pt-0 lg:px-4">
        <div class="flex items-center justify-end gap-2 text-sm text-slate-500">
          <RouterLink
            to="/mcp"
            class="inline-flex items-center gap-2 rounded-full px-3 py-2 transition hover:bg-white/70 hover:text-slate-900"
          >
            <Boxes class="size-4" />
            <span>MCP 管理</span>
          </RouterLink>
          <RouterLink
            to="/knowledge-base"
            class="inline-flex items-center gap-2 rounded-full px-3 py-2 transition hover:bg-white/70 hover:text-slate-900"
          >
            <BookOpenText class="size-4" />
            <span>知识库管理</span>
          </RouterLink>
          <RouterLink
            to="/history"
            class="inline-flex items-center gap-2 rounded-full px-3 py-2 transition hover:bg-white/70 hover:text-slate-900"
          >
            <History class="size-4" />
            <span>对话历史</span>
          </RouterLink>
          <div
            class="ml-2 flex size-11 items-center justify-center rounded-full bg-gradient-to-br from-indigo-100 to-blue-50 text-lg font-semibold text-indigo-600"
          >
            U
          </div>
        </div>

<Transition
  appear
  enter-active-class="transition duration-700 ease-out"
  enter-from-class="opacity-0 translate-y-6 scale-95"
  enter-to-class="opacity-100 translate-y-0 scale-100"
  leave-active-class="transition duration-300 ease-in"
  leave-from-class="opacity-100 translate-y-0 scale-100"
  leave-to-class="opacity-0 -translate-y-4 scale-95"
>
  <div
  v-if="messages.length === 0"
  class="flex flex-col items-center justify-center text-center"
  :class="heroOffsetClass"
>
    <h1 class="text-4xl font-semibold text-slate-900">
      {{ title }}
    </h1>
    <div v-if="$slots['hero-panel']" class="mt-8 w-full" :class="heroPanelClass">
      <slot name="hero-panel" />
    </div>
  </div>
</Transition>

        <div
  v-if="messages.length > 0"
  ref="messageScrollerRef"
  class="mt-2 min-h-0 flex-1 overflow-y-auto px-1"
>
          <div class="mx-auto flex max-w-4xl flex-col gap-5">
<slot name="content-top" />
<ChatMessageList
  :messages="messages"
  :enable-memory-extract="enableMemoryExtract"
  @edit="$emit('edit-message', $event)"
  @retry="$emit('retry-message', $event)"
  @extract-memory="$emit('extract-memory', $event)"
/>
          </div>
        </div>

<div
  class="z-20 mx-auto w-full max-w-3xl shrink-0 bg-white/80 pb-0 pt-2 backdrop-blur-xl transition-all duration-300"
  :class="messages.length === 0 ? 'mt-6' : 'sticky bottom-0 mt-4'"
>
  <div v-if="$slots['composer-prefix']" class="mb-3 flex justify-start">
    <slot name="composer-prefix" />
  </div>
  <div class="rounded-[32px] shadow-[0_-18px_45px_rgba(148,163,184,0.18)]">
    <ChatComposer
    :file-name="fileName"
:file-disabled="fileDisabled"
@select-file="$emit('select-file', $event)"
@clear-file="$emit('clear-file')"
    :model-name="modelName"
      :model-value="draft"
      :loading="loading"
      :disabled="loading || !draft.trim()"
      :image-preview-url="imagePreviewUrl"
      :image-name="imageName"
      :image-disabled="imageDisabled"
      @update:model-value="$emit('update:draft', $event)"
      @submit="$emit('submit')"
      @open-model-config="$emit('open-model-config')"
      @select-image="$emit('select-image', $event)"
      @clear-image="$emit('clear-image')"
    />
  </div>
</div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { primaryNavItems } from '@/config/navigation'
import { useAppStore } from '@/stores/app'
import type { ChatMessage } from '@/types/chat'
import type { SessionItem } from '@/types/session'
import {
  BookOpenText,
  Boxes,
  ChevronDown,
  ChevronRight,
  History,
  PanelLeftClose,
  Plus,
  Search,
  Sparkles,
} from 'lucide-vue-next'
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import SessionList from '../session/SessionList.vue'
import ChatComposer from './ChatComposer.vue'
import ChatMessageList from './ChatMessageList.vue'

interface InsightCard {
  title: string
  description: string
}

const props = defineProps<{
modelName: string
  modeLabel: string
  title: string
  description: string
  heroOffsetClass?: string
  heroPanelClass?: string
  chips?: string[]
  insights: InsightCard[]
  messages: ChatMessage[]
  draft: string
  loading: boolean
  imagePreviewUrl?: string
  imageName?: string
imageDisabled?: boolean
fileName?: string
fileDisabled?: boolean
sessions: SessionItem[]
enableMemoryExtract?: boolean
  activeSessionId: string
  collapsed: boolean
  settingsTitle?: string
}>()

defineEmits<{
'retry-message': [messageId: string]
'edit-message': [messageId: string]
  'extract-memory': [messageId: string]
  'toggle-session-collapse': []
  'create-session': []
  'select-session': [sessionId: string]
  'rename-session': [sessionId: string]
  'export-session': [sessionId: string]
  'clear-session': [sessionId: string]
  'delete-session': [sessionId: string]
  'update:draft': [value: string]
  submit: []
  'open-model-config': []
  'select-image': [file: File]
  'clear-image': []
'select-file': [file: File]
'clear-file': []
}>()

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const messageScrollerRef = ref<HTMLElement | null>(null)

const quickNavItems = computed(() =>
  primaryNavItems
    .filter((item) => item.to === '/chat' || item.to === '/rag' || item.to === '/personalized-rag')
    .map((item) => ({
      ...item,
      shortLabel:
        item.to === '/chat'
          ? '多功能对话'
          : item.to === '/rag'
            ? 'RAG 对话'
            : '个性化 RAG',
    })),
)

const isActive = (target: string) => route.path === target

const navigate = (target: string) => {
  void router.push(target)
}

const scrollToLatest = () => {
  if (!messageScrollerRef.value) return
  messageScrollerRef.value.scrollTo({
    top: messageScrollerRef.value.scrollHeight,
    behavior: 'smooth',
  })
}

const currentSettingsTitle = computed(() => props.settingsTitle || '参数配置')

const heroOffsetClass = computed(() => props.heroOffsetClass || 'pt-[22vh]')
const heroPanelClass = computed(() => props.heroPanelClass || 'max-w-4xl')

watch(
  () => props.messages.length,
  async () => {
    await nextTick()
    scrollToLatest()
  },
)

watch(
  () => props.messages[props.messages.length - 1]?.content,
  async () => {
    await nextTick()
    scrollToLatest()
  },
)
</script>
