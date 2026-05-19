<template>
  <section class="mx-auto w-full max-w-[1120px] space-y-6 pb-4 pl-20 pr-20">
    <section class="surface-panel-soft rounded-[30px] border border-slate-200/70 px-6 py-6">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 class="text-xl font-semibold text-slate-900">对话历史</h2>
          <p class="mt-2 text-sm leading-6 text-slate-500">
            集中查看多功能对话、RAG 对话、个性化 RAG 对话的全部历史记录。双击任意记录可直接跳转到对应聊天页面。
          </p>
        </div>

        <div class="flex flex-wrap gap-3">
          <button
            type="button"
            class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
            @click="expandAll"
          >
            全部展开
          </button>
          <button
            type="button"
            class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
            @click="collapseAll"
          >
            全部收起
          </button>
        </div>
      </div>

      <div class="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1fr)_13rem_13rem_13rem]">
        <label class="space-y-2">
          <span class="text-sm font-medium text-slate-700">搜索历史记录</span>
          <input
            v-model="searchKeyword"
            class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
            placeholder="按标题或更新时间筛选"
          />
        </label>

        <article class="rounded-[22px] border border-slate-200/70 bg-white/80 px-4 py-4">
          <div class="text-xs uppercase tracking-[0.2em] text-slate-400">总记录数</div>
          <div class="mt-3 text-3xl font-semibold text-slate-950">{{ totalHistoryCount }}</div>
        </article>

        <article class="rounded-[22px] border border-slate-200/70 bg-white/80 px-4 py-4">
          <div class="text-xs uppercase tracking-[0.2em] text-slate-400">当前活跃</div>
          <div class="mt-3 text-base font-semibold text-slate-950">{{ activeScopeLabel }}</div>
          <div class="mt-1 text-xs text-slate-500">{{ activeSessionTitle }}</div>
        </article>

        <article class="rounded-[22px] border border-slate-200/70 bg-white/80 px-4 py-4">
          <div class="text-xs uppercase tracking-[0.2em] text-slate-400">筛选后结果</div>
          <div class="mt-3 text-3xl font-semibold text-slate-950">{{ filteredHistoryCount }}</div>
        </article>
      </div>
    </section>

    <section
      v-for="section in historySections"
      :key="section.scope"
      class="surface-panel-soft overflow-hidden rounded-[30px] border border-slate-200/70"
    >
      <button
        type="button"
        class="flex w-full items-center justify-between gap-4 px-6 py-5 text-left"
        @click="toggleSection(section.scope)"
      >
        <div class="flex min-w-0 items-center gap-4">
          <div
            class="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-500/15 to-indigo-500/10 text-blue-600"
          >
            <component :is="section.icon" class="size-5" />
          </div>
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-3">
              <h3 class="text-base font-semibold text-slate-900">{{ section.title }}</h3>
              <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">
                {{ section.items.length }} 条
              </span>
            </div>
            <p class="mt-1 text-sm text-slate-500">{{ section.description }}</p>
          </div>
        </div>

        <ChevronDown class="size-5 shrink-0 text-slate-400 transition" :class="collapsed[section.scope] ? '-rotate-90' : ''" />
      </button>

      <div v-if="!collapsed[section.scope]" class="border-t border-slate-200/70 px-6 pb-6 pt-5">
        <div class="mb-4 flex flex-wrap gap-3">
          <button
            type="button"
            class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white"
            @click="createAndOpen(section.scope)"
          >
            新建该类型会话
          </button>
          <button
            v-if="section.activeItem"
            type="button"
            class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
            @click="openSession(section.scope, section.activeItem.id)"
          >
            打开当前活跃会话
          </button>
        </div>

        <div v-if="section.items.length" class="overflow-hidden rounded-[24px] border border-slate-200/70 bg-white/85">
          <div class="grid grid-cols-[minmax(0,1.4fr)_9rem_9rem_18rem] border-b border-slate-200/70 bg-slate-50/90 px-4 py-3 text-sm font-medium text-slate-600">
            <div>会话标题</div>
            <div>更新时间</div>
            <div>状态</div>
            <div>操作</div>
          </div>

          <div class="max-h-[26rem] overflow-y-auto">
            <div
              v-for="item in section.items"
              :key="item.id"
              class="grid grid-cols-[minmax(0,1.4fr)_9rem_9rem_18rem] items-center gap-3 border-t border-slate-100 px-4 py-4 text-sm transition first:border-t-0 hover:bg-slate-50/80"
              @dblclick="openSession(section.scope, item.id)"
            >
              <div class="min-w-0">
                <div class="truncate font-medium text-slate-900">{{ item.title }}</div>
                <div class="mt-1 text-xs text-slate-400">ID: {{ item.id }}</div>
              </div>

              <div class="text-slate-500">{{ item.updatedAt }}</div>

              <div>
                <span
                  class="rounded-full px-3 py-1 text-xs"
                  :class="item.id === section.activeId ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'"
                >
                  {{ item.id === section.activeId ? '当前活跃' : '历史记录' }}
                </span>
              </div>

              <div class="flex flex-wrap gap-2">
                <button
                  type="button"
                  class="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                  @click="openSession(section.scope, item.id)"
                >
                  打开
                </button>
                <button
                  type="button"
                  class="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                  @click="copyTitle(item.title)"
                >
                  复制标题
                </button>
                <button
                  type="button"
                  class="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                  @click="renameSession(section.scope, item)"
                >
                  重命名
                </button>
                <button
                  type="button"
                  class="rounded-full border border-rose-200 bg-white px-3 py-1.5 text-xs text-rose-600 transition hover:bg-rose-50"
                  @click="deleteSession(section.scope, item)"
                >
                  删除
                </button>
              </div>
            </div>
          </div>
        </div>

        <div v-else class="rounded-[24px] bg-blue-50/80 px-5 py-6 text-sm text-blue-700">
          当前分组没有匹配的历史记录。
        </div>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { useSessionManagerStore } from '@/stores/session-manager'
import type { ChatScope } from '@/types/chat'
import type { SessionItem } from '@/types/session'
import { BrainCircuit, ChevronDown, MessageSquareText, Sparkles } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const sessionStore = useSessionManagerStore()
const searchKeyword = ref('')

const collapsed = reactive<Record<ChatScope, boolean>>({
  multi: false,
  rag: false,
  personalized: false,
})

const scopeConfig: Record<
  ChatScope,
  {
    title: string
    description: string
    path: string
    icon: typeof Sparkles
  }
> = {
  multi: {
    title: '多功能对话历史',
    description: '包含普通聊天、Agent、工具调用与图片输入会话。',
    path: '/chat',
    icon: Sparkles,
  },
  rag: {
    title: 'RAG 对话历史',
    description: '包含知识库检索、多文档问答与证据引用相关会话。',
    path: '/rag',
    icon: MessageSquareText,
  },
  personalized: {
    title: '个性化 RAG 历史',
    description: '包含画像、记忆、计划联动相关的个性化会话。',
    path: '/personalized-rag',
    icon: BrainCircuit,
  },
}

const searchText = computed(() => searchKeyword.value.trim().toLowerCase())

const historySections = computed(() =>
  (Object.keys(scopeConfig) as ChatScope[]).map((scope) => {
    const rawItems = sessionStore.getScopeSessions(scope)
    const activeId = sessionStore.getActiveSessionId(scope)
    const items = rawItems.filter((item) => {
      if (!searchText.value) return true
      return `${item.title} ${item.updatedAt}`.toLowerCase().includes(searchText.value)
    })

    return {
      scope,
      ...scopeConfig[scope],
      items,
      activeId,
      activeItem: rawItems.find((item) => item.id === activeId) ?? null,
    }
  }),
)

const totalHistoryCount = computed(() =>
  (Object.keys(scopeConfig) as ChatScope[]).reduce((sum, scope) => sum + sessionStore.getScopeSessions(scope).length, 0),
)

const filteredHistoryCount = computed(() =>
  historySections.value.reduce((sum, section) => sum + section.items.length, 0),
)

const activeScopeLabel = computed(() => {
  const matched = (Object.keys(scopeConfig) as ChatScope[]).find(
    (scope) => sessionStore.getScopeSessions(scope).some((item) => item.id === sessionStore.getActiveSessionId(scope)),
  )
  return matched ? scopeConfig[matched].title : '无'
})

const activeSessionTitle = computed(() => {
  const matched = (Object.keys(scopeConfig) as ChatScope[]).find(
    (scope) => sessionStore.getScopeSessions(scope).some((item) => item.id === sessionStore.getActiveSessionId(scope)),
  )
  if (!matched) return '暂无活跃会话'
  return sessionStore.getActiveSession(matched)?.title || '暂无活跃会话'
})

const toggleSection = (scope: ChatScope) => {
  collapsed[scope] = !collapsed[scope]
}

const expandAll = () => {
  ;(Object.keys(collapsed) as ChatScope[]).forEach((scope) => {
    collapsed[scope] = false
  })
}

const collapseAll = () => {
  ;(Object.keys(collapsed) as ChatScope[]).forEach((scope) => {
    collapsed[scope] = true
  })
}

const openSession = async (scope: ChatScope, sessionId: string) => {
  sessionStore.setActiveSession(scope, sessionId)
  await router.push(scopeConfig[scope].path)
}

const createAndOpen = async (scope: ChatScope) => {
  const session = sessionStore.createSession(scope, `新建${scopeConfig[scope].title}`)
  sessionStore.setActiveSession(scope, session.id)
  await router.push(scopeConfig[scope].path)
}

const renameSession = (scope: ChatScope, item: SessionItem) => {
  const nextTitle = window.prompt('请输入新的会话标题', item.title)
  if (nextTitle === null) return
  sessionStore.renameSession(scope, item.id, nextTitle)
}

const deleteSession = (scope: ChatScope, item: SessionItem) => {
  const confirmed = window.confirm(`确定删除会话“${item.title}”吗？`)
  if (!confirmed) return
  sessionStore.deleteSession(scope, item.id)
}

const copyTitle = async (title: string) => {
  try {
    await navigator.clipboard.writeText(title)
  } catch {
    window.prompt('复制以下标题', title)
  }
}
</script>
