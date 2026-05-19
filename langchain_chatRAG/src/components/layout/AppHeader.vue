<template>
  <header class="flex items-center justify-end gap-2 px-4 py-0 text-sm text-slate-500">
    <button
      type="button"
      class="inline-flex size-11 items-center justify-center rounded-2xl border border-white/50 bg-white/70 text-slate-700 shadow-sm transition hover:bg-white lg:hidden"
      @click="appStore.toggleSidebar"
    >
      <PanelLeft class="size-5" />
    </button>

    <div class="flex items-center gap-2">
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
  </header>
</template>

<script setup lang="ts">
import { useAppStore } from '@/stores/app'
import { BookOpenText, Boxes, History, PanelLeft } from 'lucide-vue-next'
import { RouterLink } from 'vue-router'

const appStore = useAppStore()
</script>
