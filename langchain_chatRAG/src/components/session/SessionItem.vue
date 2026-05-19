<template>
  <div
    class="group flex items-center gap-2 rounded-[16px] px-2 py-2 transition"
    :class="active ? 'bg-blue-50 text-blue-700' : 'text-slate-700 hover:bg-white/80'"
  >
    <button type="button" class="min-w-0 flex-1 text-left" @click="$emit('select')">
      <div class="truncate text-sm font-medium">{{ session.title }}</div>
      <div class="mt-1 text-xs" :class="active ? 'text-blue-500' : 'text-slate-400'">
        {{ session.updatedAt }}
      </div>
    </button>

    <div class="shrink-0" :class="active ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'">
      <SessionActionMenu
        @rename="$emit('rename')"
        @export="$emit('export')"
        @clear="$emit('clear')"
        @delete="$emit('delete')"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { SessionItem as SessionItemType } from '@/types/session'
import SessionActionMenu from './SessionActionMenu.vue'

defineProps<{
  session: SessionItemType
  active: boolean
}>()

defineEmits<{
  select: []
  rename: []
  export: []
  clear: []
  delete: []
}>()
</script>
