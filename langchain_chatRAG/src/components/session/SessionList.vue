<template>
  <div class="space-y-1">
    <SessionItem
      v-for="session in sessions"
      :key="session.id"
      :session="session"
      :active="session.id === activeSessionId"
      @select="$emit('select', session.id)"
      @rename="$emit('rename', session.id)"
      @export="$emit('export', session.id)"
      @clear="$emit('clear', session.id)"
      @delete="$emit('delete', session.id)"
    />
  </div>
</template>

<script setup lang="ts">
import type { SessionItem } from '@/types/session'
import SessionItemView from './SessionItem.vue'

defineProps<{
  sessions: SessionItem[]
  activeSessionId: string
}>()

defineEmits<{
  select: [sessionId: string]
  rename: [sessionId: string]
  export: [sessionId: string]
  clear: [sessionId: string]
  delete: [sessionId: string]
}>()

const SessionItem = SessionItemView
</script>
