<template>
  <TransitionGroup name="message-list" tag="div" class="space-y-4">
    <MessageItem
      v-for="message in messages"
      :key="message.id"
      :message="message"
      :enable-memory-extract="enableMemoryExtract"
      @edit="$emit('edit', $event)"
      @retry="$emit('retry', $event)"
      @extract-memory="$emit('extract-memory', $event)"
    />
  </TransitionGroup>
</template>

<script setup lang="ts">
import type { ChatMessage } from '@/types/chat'
import MessageItem from './MessageItem.vue'

defineProps<{
  messages: ChatMessage[]
  enableMemoryExtract?: boolean
}>()

defineEmits<{
  edit: [messageId: string]
  retry: [messageId: string]
  'extract-memory': [messageId: string]
}>()
</script>
