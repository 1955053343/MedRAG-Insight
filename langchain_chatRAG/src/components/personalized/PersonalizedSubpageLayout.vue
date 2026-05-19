<template>
  <section class="grid h-full min-h-0 gap-5 xl:grid-cols-[22rem_minmax(0,1fr)]">
    <aside
      class="surface-panel-strong flex h-full min-h-0 flex-col overflow-hidden rounded-[32px] px-4 pb-4 pt-5 sm:px-5 shadow-[0_20px_70px_rgba(148,163,184,0.14)]"
    >
      <div class="flex items-center gap-3">
        <div
          class="flex size-10 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-500/15 to-indigo-500/10 text-blue-600"
        >
          <Sparkles class="size-5" />
        </div>
        <div>
          <div class="text-[18px] font-semibold text-slate-900">个性化 RAG</div>
          <div class="mt-0.5 text-xs text-slate-400">{{ badge }}</div>
        </div>
      </div>

      <div class="mt-4 grid grid-cols-2 gap-2 rounded-[24px] bg-white/65 p-2">
        <RouterLink
          v-for="item in sideNavItems"
          :key="item.to"
          :to="item.to"
          class="rounded-2xl border px-3 py-3 text-sm transition"
          :class="
            isActive(item.to)
              ? 'border-blue-100 bg-white text-blue-600 shadow-[0_12px_22px_rgba(148,163,184,0.14)]'
              : 'border-white/55 bg-white/70 text-slate-600 hover:border-blue-100 hover:text-slate-900'
          "
        >
          <component :is="item.icon" class="mb-2 size-4" :class="isActive(item.to) ? 'text-blue-500' : 'text-slate-500'" />
          <div class="font-medium">{{ item.label }}</div>
          <div class="mt-1 line-clamp-2 text-[11px] text-slate-400">
            {{ item.description }}
          </div>
        </RouterLink>
      </div>

      <div class="mt-4 min-h-0 flex-1 overflow-y-auto pr-1">
        <div class="space-y-3">
          <slot name="aside">
            <div class="rounded-[22px] border border-slate-200/70 bg-white/75 px-4 py-4">
              <div class="text-sm font-semibold text-slate-800">{{ title }}</div>
              <p class="mt-2 text-xs leading-5 text-slate-500">{{ description }}</p>
            </div>
          </slot>
        </div>
      </div>
    </aside>

    <div class="min-w-0 min-h-0 h-full overflow-y-auto">
      <div class="mx-auto flex min-h-full w-full max-w-[1100px] flex-col gap-6 pb-6">
        <div v-if="error" class="rounded-[18px] bg-rose-50 px-4 py-3 text-sm text-rose-600">
          {{ error }}
        </div>
        <slot />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { BrainCircuit, LayoutGrid, Route, Sparkles, UserRound } from 'lucide-vue-next'
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

defineProps<{
  badge: string
  title: string
  description: string
  asideTitle?: string
  error?: string
}>()

const route = useRoute()

const sideNavItems = computed(() => [
  {
    label: '主聊',
    to: '/personalized-rag',
    description: '回到个性化主对话页',
    icon: BrainCircuit,
  },
  {
    label: '画像',
    to: '/personalized-rag/profile',
    description: '长期身份与偏好',
    icon: UserRound,
  },
  {
    label: '记忆',
    to: '/personalized-rag/memory',
    description: '记忆列表与来源消息',
    icon: LayoutGrid,
  },
  {
    label: '计划',
    to: '/personalized-rag/plan',
    description: '计划与工作日志',
    icon: Route,
  },
])

const isActive = (target: string) => {
  if (target === '/personalized-rag') {
    return route.path === '/personalized-rag'
  }
  return route.path === target
}
</script>
