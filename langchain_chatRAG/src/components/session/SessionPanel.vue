<template>
  <section class="surface-panel-soft rounded-[30px] p-4">
    <div class="flex items-center justify-between gap-3">
      <button
        type="button"
        class="flex items-center gap-2 text-left text-sm font-semibold text-slate-800"
        @click="$emit('toggle-collapse')"
      >
        <ChevronRight class="size-4 transition" :class="collapsed ? '' : 'rotate-90'" />
        <span>会话设置</span>
      </button>

      <button
        type="button"
        class="inline-flex size-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 transition hover:border-blue-200 hover:text-blue-600"
        title="新建会话"
        @click="$emit('create-session')"
      >
        <Plus class="size-4" />
      </button>
    </div>

    <div v-if="!collapsed" class="mt-4 max-h-[18rem] space-y-4 overflow-auto pr-1">
      <button
        type="button"
        class="flex w-full items-center gap-2 rounded-2xl border border-dashed border-slate-300 bg-white/70 px-3 py-3 text-sm text-slate-600 transition hover:border-blue-200 hover:text-blue-600"
        @click="$emit('create-session')"
      >
        <Plus class="size-4" />
        <span>新建对话</span>
      </button>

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
  </section>
</template>

<script setup lang="ts">
import type { SessionItem } from '@/types/session'
import { ChevronRight, Plus } from 'lucide-vue-next'
import SessionList from './SessionList.vue'

defineProps<{
  sessions: SessionItem[]
  activeSessionId: string
  collapsed: boolean
}>()

defineEmits<{
  'toggle-collapse': []
  'create-session': []
  'select-session': [sessionId: string]
  'rename-session': [sessionId: string]
  'export-session': [sessionId: string]
  'clear-session': [sessionId: string]
  'delete-session': [sessionId: string]
}>()
</script>
