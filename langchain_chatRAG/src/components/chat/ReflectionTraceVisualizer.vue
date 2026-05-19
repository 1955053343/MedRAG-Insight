<template>
  <Teleport to="body">
    <div v-if="open" class="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/35 px-4 py-8" @click.self="$emit('close')">
      <div class="flex max-h-[88vh] w-full max-w-6xl flex-col overflow-hidden rounded-[28px] border border-slate-200 bg-white shadow-[0_30px_80px_rgba(15,23,42,0.28)]">
        <div class="flex items-start justify-between gap-4 border-b border-slate-100 px-6 py-5">
          <div>
            <div class="text-xl font-semibold text-slate-900">检索优化路径</div>
            <div class="mt-2 text-sm text-slate-500">
              原始问题：{{ originalQuestion || '未记录' }}
            </div>
            <div class="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span class="rounded-full bg-slate-100 px-2.5 py-1">最终采用：第 {{ reflectionTrace.bestRoundIndex ?? '--' }} 轮</span>
              <span class="rounded-full bg-slate-100 px-2.5 py-1">最佳评分：{{ formatScore(reflectionTrace.bestScore) }}</span>
              <span class="rounded-full bg-slate-100 px-2.5 py-1">检索轮数：{{ reflectionTrace.totalRounds ?? reflectionTrace.rounds.length }}</span>
              <span class="rounded-full bg-slate-100 px-2.5 py-1">图谱上下文：{{ reflectionTrace.useGraphContext ? '已使用' : '未使用' }}</span>
            </div>
          </div>

          <button
            type="button"
            class="rounded-full border border-slate-200 bg-white p-2 text-slate-500 transition hover:border-slate-300 hover:text-slate-900"
            @click="$emit('close')"
          >
            <X class="size-5" />
          </button>
        </div>

        <div class="flex items-center gap-2 border-b border-slate-100 px-6 py-4">
          <button
            type="button"
            class="rounded-full px-4 py-2 text-sm font-medium transition"
            :class="viewMode === 'flow' ? 'bg-blue-600 text-white shadow' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'"
            @click="viewMode = 'flow'"
          >
            流程图
          </button>
          <button
            type="button"
            class="rounded-full px-4 py-2 text-sm font-medium transition"
            :class="viewMode === 'timeline' ? 'bg-blue-600 text-white shadow' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'"
            @click="viewMode = 'timeline'"
          >
            时间线
          </button>
        </div>

        <div class="flex-1 overflow-y-auto px-6 py-6">
          <ReflectionTraceFlow
            v-if="viewMode === 'flow'"
            :reflection-trace="reflectionTrace"
            :original-question="originalQuestion"
            :threshold="threshold"
            :format-actions="formatActions"
          />
          <ReflectionTraceTimeline
            v-else
            :reflection-trace="reflectionTrace"
            :original-question="originalQuestion"
            :threshold="threshold"
            :format-actions="formatActions"
          />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { X } from 'lucide-vue-next'
import type { ReflectionTracePayload } from '@/types/chat'
import ReflectionTraceFlow from './ReflectionTraceFlow.vue'
import ReflectionTraceTimeline from './ReflectionTraceTimeline.vue'

defineEmits<{
  close: []
}>()

defineProps<{
  open: boolean
  reflectionTrace: ReflectionTracePayload
  originalQuestion?: string
  threshold: number
  formatActions: (actions: string[]) => string
}>()

const viewMode = ref<'flow' | 'timeline'>('flow')

const formatScore = (score?: number) => {
  if (typeof score !== 'number' || Number.isNaN(score)) return '--'
  return score.toFixed(2)
}
</script>
