<template>
  <div>
  <div
    v-if="appStore.sidebarOpen"
    class="fixed inset-0 z-30 bg-slate-950/18 backdrop-blur-sm lg:hidden"
    @click="appStore.closeSidebar"
  ></div>

  <button
    v-if="!appStore.sidebarOpen"
    type="button"
    class="absolute left-8 top-8 z-50 inline-flex size-10 items-center justify-center rounded-2xl border border-slate-200 bg-white/90 text-slate-500 shadow-sm transition hover:bg-white hover:text-slate-900"
    @click="appStore.toggleSidebar"
  >
    <PanelLeftClose class="size-4.5 rotate-180" />
  </button>

  <aside
    v-if="appStore.sidebarOpen"
    class="fixed left-0 top-0 z-40 flex h-[calc(100vh-2rem)] w-[22rem] max-w-[88vw] flex-col p-0 transition-transform duration-300 lg:static lg:w-[22rem] lg:max-w-none lg:translate-x-0"
  >
      <div class="surface-panel-strong flex h-full min-h-0 flex-col overflow-y-auto rounded-[32px] px-4 pb-4 pt-5 sm:px-5">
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
            @click="appStore.closeSidebar"
          >
            <PanelLeftClose class="size-4.5" />
          </button>
        </div>

        <button
          v-if="showConversationControls"
          type="button"
          class="mt-6 flex items-center justify-between rounded-[20px] border border-slate-200/70 bg-white/90 px-4 py-4 text-left shadow-[0_10px_30px_rgba(148,163,184,0.12)] transition hover:border-blue-200"
          @click="handleCreateConversation"
        >
          <span class="flex items-center gap-3 text-sm font-medium text-slate-800">
            <Plus class="size-4" />
            <span>新建对话</span>
          </span>
          <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">Ctrl+N</span>
        </button>

        <div class="mt-6 grid grid-cols-3 gap-2 rounded-[22px] bg-white/65 p-2">
          <button
            v-for="item in navGridItems"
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

        <div v-if="showWorkspaceSummary" class="mt-5 rounded-[24px] border border-slate-200/70 bg-white/75 p-4">
          <div class="flex items-center justify-between gap-3">
            <div class="text-sm font-semibold text-slate-800">{{ currentSectionTitle }}</div>
            <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">
              {{ currentSectionBadge }}
            </span>
          </div>
          <p class="mt-3 text-xs leading-5 text-slate-500">
            {{ currentSectionDescription }}
          </p>
        </div>

        <div v-if="managementInsights.length" class="mt-5 space-y-3">
          <div
            v-for="insight in managementInsights"
            :key="insight.title"
            class="rounded-[22px] border border-slate-200/70 bg-white/75 px-4 py-4"
          >
            <div class="text-sm font-semibold text-slate-800">{{ insight.title }}</div>
            <p class="mt-2 text-xs leading-5 text-slate-500">{{ insight.description }}</p>
          </div>
        </div>

        <div v-if="showPersonalizedNav" class="mt-5 rounded-[24px] border border-slate-200/70 bg-white/75 p-3">
          <div class="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
            个性化子页
          </div>
          <div class="mt-3 grid grid-cols-2 gap-2">
            <RouterLink
              v-for="item in personalizedNavItems"
              :key="item.to"
              :to="item.to"
              class="rounded-2xl border border-white/55 bg-white/70 px-3 py-3 text-sm text-slate-600 transition hover:border-blue-100 hover:text-slate-900"
              @click="appStore.closeSidebar"
            >
              <component :is="item.icon" class="mb-2 size-4 text-slate-500" />
              <div class="font-medium text-slate-800">{{ item.label }}</div>
              <div class="mt-1 line-clamp-2 text-[11px] text-slate-400">
                {{ item.description }}
              </div>
            </RouterLink>
          </div>
        </div>

        <div v-if="showConversationControls" class="mt-6 flex min-h-0 flex-1 flex-col">
          <div class="flex items-center justify-between px-1">
            <div class="text-sm font-semibold text-slate-800">最近对话</div>
            <button
              type="button"
              class="inline-flex size-8 items-center justify-center rounded-xl text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            >
              <Search class="size-4" />
            </button>
          </div>

          <div class="mt-3 min-h-0 flex-1 overflow-y-auto pr-1">
            <div class="space-y-2">
              <button
                v-for="session in recentSessions"
                :key="session.id"
                type="button"
                class="w-full rounded-[18px] px-3 py-3 text-left transition"
                :class="
                  activeScope && session.id === activeSessionId
                    ? 'bg-slate-900 text-white shadow-lg shadow-slate-900/10'
                    : 'bg-white/70 text-slate-700 hover:bg-white'
                "
                @click="goToSession(session)"
              >
                <div class="truncate text-sm font-medium">{{ session.title }}</div>
                <div
                  class="mt-1 flex items-center justify-between text-xs"
                  :class="activeScope && session.id === activeSessionId ? 'text-white/70' : 'text-slate-400'"
                >
                  <span>{{ session.scopeLabel }}</span>
                  <span>{{ session.updatedAt }}</span>
                </div>
              </button>
            </div>
          </div>
        </div>
      </div>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { personalizedNavItems, primaryNavItems } from '@/config/navigation'
import { useAppStore } from '@/stores/app'
import { useSessionManagerStore } from '@/stores/session-manager'
import { routeToScope } from '@/utils/scope'
import { PanelLeftClose, Plus, Search, Sparkles } from 'lucide-vue-next'
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()
const appStore = useAppStore()
const sessionManagerStore = useSessionManagerStore()

const activeScope = computed(() => routeToScope(route.path))
const activeSessionId = computed(() =>
  activeScope.value ? sessionManagerStore.getActiveSessionId(activeScope.value) : '',
)

const navGridItems = computed(() =>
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

const currentNavItem = computed(
  () =>
    primaryNavItems.find((item) =>
      item.to === '/personalized-rag'
        ? route.path.startsWith('/personalized-rag')
        : route.path === item.to,
    ) ?? null,
)

const currentSectionTitle = computed(() => currentNavItem.value?.label || '工作区')
const currentSectionDescription = computed(
  () => currentNavItem.value?.description || '当前页面的主要操作会在这里展开。',
)
const currentSectionBadge = computed(() =>
  currentNavItem.value?.to === '/knowledge-base'
    ? 'KB'
    : currentNavItem.value?.to === '/mcp'
      ? 'MCP'
      : activeScope.value === 'multi'
        ? 'CHAT'
        : activeScope.value === 'rag'
          ? 'RAG'
          : activeScope.value === 'personalized'
            ? 'PRAG'
            : 'VIEW',
)

const showConversationControls = computed(() => activeScope.value !== null)
const showWorkspaceSummary = computed(() => activeScope.value !== null)

const managementInsights = computed(() => {
  if (route.path === '/knowledge-base') {
    return [
      {
        title: '文档与向量库',
        description: '支持新建知识库、上传文件、重新入库、从向量库删除，以及按源文件重建向量库。',
      },
      {
        title: '图谱能力',
        description: '可以查看推荐配置、刷新图谱预览，并直接触发图谱索引构建任务。',
      },
    ]
  }

  if (route.path === '/mcp') {
    return [
      {
        title: 'Profile 默认值',
        description: '统一管理超时、工作目录和环境变量，作为所有连接器的默认配置来源。',
      },
      {
        title: '连接器状态',
        description: '已启用连接器会参与对话页工具调用，未启用连接器仅保留配置不会进入聊天链路。',
      },
    ]
  }

  return []
})

const recentSessions = computed(() => {
  const scopeLabels = {
    multi: '多功能对话',
    rag: 'RAG 对话',
    personalized: '个性化 RAG',
  } as const

  return (['multi', 'rag', 'personalized'] as const)
    .flatMap((scope) =>
      sessionManagerStore.getScopeSessions(scope).map((item) => ({
        ...item,
        scope,
        scopeLabel: scopeLabels[scope],
      })),
    )
    .slice(0, 8)
})

const showPersonalizedNav = computed(() => route.path.startsWith('/personalized-rag'))

const isActive = (target: string) => {
  if (target === '/personalized-rag') {
    return route.path.startsWith('/personalized-rag')
  }
  return route.path === target
}

const navigate = (target: string) => {
  appStore.closeSidebar()
  void router.push(target)
}

const handleCreateConversation = () => {
  const session = sessionManagerStore.createSession('multi')
  sessionManagerStore.setActiveSession('multi', session.id)
  appStore.closeSidebar()
  void router.push('/chat')
}

const goToSession = (session: { id: string; scope: 'multi' | 'rag' | 'personalized' }) => {
  sessionManagerStore.setActiveSession(session.scope, session.id)
  appStore.closeSidebar()
  const target =
    session.scope === 'multi'
      ? '/chat'
      : session.scope === 'rag'
        ? '/rag'
        : '/personalized-rag'
  void router.push(target)
}
</script>
