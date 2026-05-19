<template>
  <div class="markdown-body" v-html="rendered"></div>
</template>

<script setup lang="ts">
import { markdown } from '@/utils/markdown'
import { computed } from 'vue'

const props = defineProps<{
  content: string
}>()

const rendered = computed(() => markdown.render(props.content))
</script>

<style scoped>
.markdown-body :deep(p) {
  margin: 0 0 0.8rem;
}

.markdown-body :deep(p:last-child) {
  margin-bottom: 0;
}

.markdown-body :deep(pre) {
  overflow: auto;
  border-radius: 1rem;
  padding: 1rem;
  background: #0f172a;
  color: #e2e8f0;
}

.markdown-body :deep(code) {
  border-radius: 0.4rem;
  background: rgba(148, 163, 184, 0.16);
  padding: 0.15rem 0.4rem;
  font-size: 0.92em;
}

.markdown-body :deep(pre code) {
  background: transparent;
  padding: 0;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 1.2rem;
}

.markdown-body :deep(blockquote) {
  margin: 0;
  border-left: 3px solid rgba(63, 119, 255, 0.35);
  padding-left: 1rem;
  color: #475569;
}

.markdown-body :deep(table) {
  width: 100%;
  border-collapse: collapse;
}

.markdown-body :deep(th),
.markdown-body :deep(td) {
  border: 1px solid rgba(148, 163, 184, 0.3);
  padding: 0.6rem 0.8rem;
  text-align: left;
}
</style>
