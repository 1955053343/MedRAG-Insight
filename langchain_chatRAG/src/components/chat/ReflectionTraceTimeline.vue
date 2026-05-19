<template>
  <div class="space-y-4">
    <section class="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
      <div class="text-xs uppercase tracking-[0.18em] text-slate-400">原始问题</div>
      <div class="mt-2 text-sm leading-7 text-slate-800">{{ originalQuestion || '未记录' }}</div>
    </section>

    <section
      v-for="round in reflectionTrace.rounds"
      :key="`timeline-${round.roundIndex}`"
      class="relative rounded-2xl border border-slate-200 bg-white px-4 py-4 shadow-sm"
    >
      <div class="absolute left-4 top-0 h-full w-px bg-slate-100"></div>
      <div class="absolute left-[11px] top-6 h-3 w-3 rounded-full border-2 border-white bg-blue-500 shadow"></div>

      <div class="pl-6">
        <div class="flex flex-wrap items-center gap-2">
          <div class="text-sm font-semibold text-slate-900">第 {{ round.roundIndex }} 轮</div>
          <span
            class="rounded-full px-2.5 py-1 text-xs"
            :class="round.overallScore >= threshold ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'"
          >
            {{ round.overallScore >= threshold ? '已达标' : '证据不足' }}
          </span>
          <span v-if="round.selectedAsFinal" class="rounded-full bg-blue-100 px-2.5 py-1 text-xs text-blue-700">最终采用</span>
          <span v-if="round.calibrated" class="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">已校准</span>
        </div>

        <div class="mt-3 grid gap-2 text-sm leading-6 text-slate-600">
          <div><span class="font-medium text-slate-800">检索问题：</span>{{ round.query }}</div>
          <div><span class="font-medium text-slate-800">检索模式：</span>{{ round.retrievalMode }}</div>
          <div><span class="font-medium text-slate-800">启用图谱：</span>{{ round.enableGraph ? '是' : '否' }}</div>
          <div><span class="font-medium text-slate-800">综合评分：</span>{{ formatScore(round.overallScore) }}</div>
          <div><span class="font-medium text-slate-800">评价原因：</span>{{ round.reason || '无' }}</div>
          <div v-if="round.suggestedActions?.length">
            <span class="font-medium text-slate-800">建议动作：</span>{{ formatActions(round.suggestedActions) }}
          </div>
          <div v-if="round.rewrittenQuery">
            <span class="font-medium text-slate-800">改写后的问题：</span>{{ round.rewrittenQuery }}
          </div>
          <div v-if="round.calibrationNotes?.length">
            <span class="font-medium text-slate-800">校准说明：</span>{{ round.calibrationNotes.join('；') }}
          </div>
          <div v-if="round.matchedEntities?.length">
            <span class="font-medium text-slate-800">命中实体：</span>{{ round.matchedEntities.slice(0, 5).join('、') }}
          </div>
          <div v-if="round.missingEntities?.length">
            <span class="font-medium text-slate-800">缺失实体：</span>{{ round.missingEntities.slice(0, 5).join('、') }}
          </div>
          <div v-if="round.graphRelations?.length">
            <span class="font-medium text-slate-800">图谱关系：</span>{{ round.graphRelations.slice(0, 5).join('、') }}
          </div>
          <div v-if="round.strongGraphRelations?.length">
            <span class="font-medium text-slate-800">强语义关系：</span>{{ round.strongGraphRelations.slice(0, 5).join('、') }}
          </div>
        </div>
      </div>
    </section>

    <section class="rounded-2xl border border-slate-200 bg-blue-50 px-4 py-4">
      <div class="text-sm font-semibold text-slate-900">生成答案</div>
      <div class="mt-2 text-sm text-slate-600">系统将使用评分最高且最终采用的一轮检索结果生成答案。</div>
    </section>
  </div>
</template>

<script setup lang="ts">
import type { ReflectionTracePayload } from '@/types/chat'

const props = defineProps<{
  reflectionTrace: ReflectionTracePayload
  originalQuestion?: string
  threshold: number
  formatActions: (actions: string[]) => string
}>()

const formatScore = (score?: number) => {
  if (typeof score !== 'number' || Number.isNaN(score)) return '--'
  return score.toFixed(2)
}
</script>
