<template>
  <article v-if="message.role === 'user'" class="group flex justify-end pr-14">
    <div class="relative max-w-[26rem] rounded-[20px] bg-[#f2f2f2] px-4 py-3 text-slate-800 shadow-[0_10px_30px_rgba(148,163,184,0.08)]">
      <div class="text-base leading-7">{{ message.content }}</div>

      <div
        class="absolute right-1 top-full mt-0 flex translate-y-1 items-center gap-3 bg-transparent text-slate-400 opacity-0 transition-all duration-200 group-hover:translate-y-0 group-hover:opacity-100"
      >
        <button type="button" class="transition hover:text-slate-700" title="复制消息" @click="handleCopy">
          <Copy class="size-4" />
        </button>

        <button type="button" class="transition hover:text-slate-700" title="编辑消息" @click="emit('edit', message.id)">
          <Pencil class="size-4" />
        </button>

        <span class="text-xs">{{ message.createdAt }}</span>
      </div>
    </div>
  </article>

  <article v-else class="flex items-start gap-4 pl-2 pr-14">
    <div class="hidden rounded-full bg-gradient-to-br from-blue-500/20 to-indigo-400/10 p-3 text-blue-600 lg:flex">
      <Sparkles class="size-5" />
    </div>

    <div class="flex-1 px-2 py-0">
      <div class="text-[16px] leading-8 text-slate-800">
        <div
          v-if="showKnowledgeMatches"
          class="mb-5 overflow-hidden rounded-[24px] border border-slate-200/90 bg-white/90 shadow-[0_12px_35px_rgba(148,163,184,0.08)]"
        >
          <button
            type="button"
            class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
            @click="knowledgeOpen = !knowledgeOpen"
          >
            <div class="flex items-center gap-3">
              <div class="rounded-full bg-blue-50 p-2 text-blue-600">
                <Sparkles class="size-4" />
              </div>
              <div>
                <div class="text-sm font-semibold text-slate-900">知识库匹配结果</div>
                <div class="mt-1 text-xs text-slate-500">先展示命中的原始知识片段，再给出最终回答。</div>
              </div>
            </div>
            <div class="flex items-center gap-3">
              <span class="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-500">{{ knowledgeMatchCount }} 条</span>
              <ChevronUp class="size-4 text-slate-400 transition" :class="knowledgeOpen ? '' : 'rotate-180'" />
            </div>
          </button>

          <div v-if="knowledgeOpen" class="border-t border-slate-100 px-5 py-5">
            <div class="space-y-5">
              <section
                v-for="match in props.message.knowledgeMatches"
                :key="match.id"
                class="rounded-[22px] bg-slate-50/90 px-4 py-4"
              >
                <div class="flex items-center gap-3 text-sm">
                  <span class="pt-0.5 text-slate-400">{{ match.rank }}</span>
                  <component :is="fileTypeIcon(match)" class="size-4 shrink-0 text-slate-400" />

                  <div class="min-w-0 flex-1 overflow-x-auto">
                    <div class="flex min-w-max items-center gap-x-3 whitespace-nowrap">
                      <span class="font-semibold text-slate-900">出处 [{{ match.rank }}]</span>
                      <span class="font-medium text-slate-700">{{ match.fileName }}</span>
                      <span class="rounded-full px-2 py-0.5 text-[11px] font-medium" :class="fileTypeBadgeClass(match)">
                        {{ displayFileType(match) }}
                      </span>
                      <span class="text-xs text-slate-400">{{ match.relativePath || match.fileName }}</span>
                    </div>
                  </div>

                  <div class="ml-auto flex shrink-0 items-center gap-3 pl-3">
                    <span class="whitespace-nowrap text-xs text-slate-400">
                      相关度 <span class="font-semibold text-slate-700">{{ formatScore(match.score) }}</span>
                    </span>
                    <a
                      v-if="match.downloadUrl"
                      :href="match.downloadUrl"
                      target="_blank"
                      rel="noreferrer"
                      class="text-slate-400 transition hover:text-slate-700"
                      title="下载原文件"
                    >
                      <ExternalLink class="size-4" />
                    </a>
                    <button
                      type="button"
                      class="text-slate-400 transition hover:text-slate-700"
                      :title="isKnowledgeMatchOpen(match.id) ? '收起命中片段' : '展开命中片段'"
                      @click="toggleKnowledgeMatch(match.id)"
                    >
                      <ChevronUp class="size-4 transition" :class="isKnowledgeMatchOpen(match.id) ? '' : 'rotate-180'" />
                    </button>
                  </div>
                </div>

                <div
                  v-if="isKnowledgeMatchOpen(match.id)"
                  class="mt-3 rounded-2xl border border-slate-200/80 bg-white/80 px-4 py-3 text-[15px] leading-8 text-slate-700"
                  v-html="highlightedExcerpt(match.excerpt)"
                ></div>
              </section>
            </div>
          </div>
        </div>

        <div
          v-if="message.isStreaming && !message.content && message.reflectionStatus"
          class="mb-4 rounded-[20px] border border-blue-100 bg-blue-50/80 px-4 py-3 text-sm text-slate-700"
        >
          <div class="flex items-start gap-3">
            <div class="mt-0.5 rounded-full bg-blue-100 p-2 text-blue-600">
              <Sparkles class="size-4" />
            </div>
            <div class="flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-medium text-slate-900">{{ reflectionStageLabel(message.reflectionStatus.stage) }}</span>
                <span v-if="message.reflectionStatus.roundIndex" class="rounded-full bg-white px-2 py-0.5 text-xs text-slate-500">
                  第 {{ message.reflectionStatus.roundIndex }} 轮
                </span>
                <span
                  v-if="typeof message.reflectionStatus.score === 'number'"
                  class="rounded-full bg-white px-2 py-0.5 text-xs text-slate-500"
                >
                  评分 {{ message.reflectionStatus.score.toFixed(2) }}
                </span>
              </div>
              <div class="mt-2 leading-6 text-slate-700">{{ message.reflectionStatus.message }}</div>
              <div class="mt-3 flex items-center gap-1">
                <span class="thinking-dot"></span>
                <span class="thinking-dot animation-delay-150"></span>
                <span class="thinking-dot animation-delay-300"></span>
              </div>
            </div>
          </div>
        </div>

        <div v-else-if="message.isStreaming && !message.content" class="flex items-center gap-1 py-1">
          <span class="thinking-dot"></span>
          <span class="thinking-dot animation-delay-150"></span>
          <span class="thinking-dot animation-delay-300"></span>
        </div>

        <MarkdownRenderer v-else :content="message.content" />
      </div>

      <div
        v-if="message.reflectionTrace?.rounds?.length"
        class="mt-5 overflow-hidden rounded-[22px] border border-slate-200/90 bg-white/90 shadow-[0_12px_35px_rgba(148,163,184,0.08)]"
      >
        <button
          type="button"
          class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
          @click="reflectionOpen = !reflectionOpen"
        >
          <div>
            <div class="text-sm font-semibold text-slate-900">自反思检索过程</div>
            <div class="mt-1 text-xs text-slate-500">
              最终采用：第 {{ message.reflectionTrace.bestRoundIndex ?? '--' }} 轮
              · 最佳评分：{{ formatReflectionScore(message.reflectionTrace.bestScore) }}
              · 检索轮数：{{ message.reflectionTrace.totalRounds ?? message.reflectionTrace.rounds.length }}
              · 图谱上下文：{{ message.reflectionTrace.useGraphContext ? '已使用' : '未使用' }}
            </div>
          </div>
          <div class="flex items-center gap-3">
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:border-slate-300 hover:text-slate-900"
              @click.stop="reflectionVisualizerOpen = true"
            >
              可视化查看
            </button>
            <ChevronUp class="size-4 text-slate-400 transition" :class="reflectionOpen ? '' : 'rotate-180'" />
          </div>
        </button>

        <div v-if="reflectionOpen" class="border-t border-slate-100 px-5 py-5">
          <div class="space-y-4">
            <section
              v-for="round in message.reflectionTrace.rounds"
              :key="`reflection-${round.roundIndex}`"
              class="rounded-[20px] border border-slate-200/80 bg-slate-50/90 px-4 py-4"
            >
              <div class="flex flex-wrap items-center gap-2">
                <div class="text-sm font-semibold text-slate-900">第 {{ round.roundIndex }} 轮</div>
                <span
                  class="rounded-full px-2.5 py-1 text-xs"
                  :class="round.overallScore >= 0.75 ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'"
                >
                  {{ round.overallScore >= 0.75 ? '已达标' : '证据不足' }}
                </span>
                <span
                  v-if="round.selectedAsFinal"
                  class="rounded-full bg-blue-100 px-2.5 py-1 text-xs text-blue-700"
                >
                  最终采用
                </span>
              </div>

              <div class="mt-3 grid gap-2 text-sm leading-6 text-slate-600">
                <div><span class="font-medium text-slate-800">检索问题：</span>{{ round.query }}</div>
                <div><span class="font-medium text-slate-800">检索模式：</span>{{ round.retrievalMode }}</div>
                <div><span class="font-medium text-slate-800">启用图谱：</span>{{ round.enableGraph ? '是' : '否' }}</div>
                <div><span class="font-medium text-slate-800">综合评分：</span>{{ round.overallScore.toFixed(2) }}</div>
                <div><span class="font-medium text-slate-800">评价原因：</span>{{ round.reason || '无' }}</div>
                <div v-if="round.suggestedActions?.length">
                  <span class="font-medium text-slate-800">建议动作：</span>{{ formatSuggestedActions(round.suggestedActions) }}
                </div>
                <div v-if="round.rewrittenQuery">
                  <span class="font-medium text-slate-800">改写后的问题：</span>{{ round.rewrittenQuery }}
                </div>
                <div><span class="font-medium text-slate-800">是否最终采用：</span>{{ round.selectedAsFinal ? '是' : '否' }}</div>
              </div>
            </section>
          </div>
        </div>
      </div>

      <ReflectionTraceVisualizer
        v-if="message.reflectionTrace?.rounds?.length"
        :open="reflectionVisualizerOpen"
        :reflection-trace="message.reflectionTrace"
        :original-question="message.sourceQuery || message.reflectionTrace.rounds[0]?.query"
        :threshold="0.75"
        :format-actions="formatSuggestedActions"
        @close="reflectionVisualizerOpen = false"
      />

      <div
        v-if="showPersonalizationReference"
        class="mt-5 overflow-hidden rounded-[22px] border border-indigo-100 bg-indigo-50/60 shadow-[0_12px_35px_rgba(129,140,248,0.08)]"
      >
        <button
          type="button"
          class="flex w-full items-center justify-between gap-4 px-4 py-4 text-left"
          @click="personalizationOpen = !personalizationOpen"
        >
          <div class="flex items-center gap-3">
            <div class="rounded-full bg-white/90 p-2 text-indigo-600">
              <Sparkles class="size-4" />
            </div>
            <div>
              <div class="text-sm font-semibold text-slate-900">回答参考</div>
              <div class="mt-1 text-xs text-slate-500">展示本条回答实际注入的画像、记忆、计划和日志来源。</div>
            </div>
          </div>
          <div class="flex items-center gap-3">
            <span class="rounded-full bg-white/90 px-3 py-1 text-xs text-indigo-700">{{ personalizationSummary }}</span>
            <ChevronUp class="size-4 text-slate-400 transition" :class="personalizationOpen ? '' : 'rotate-180'" />
          </div>
        </button>

        <div v-if="personalizationOpen" class="border-t border-indigo-100/70 px-4 py-4">
          <div class="space-y-4">
            <div class="grid gap-3 lg:grid-cols-2">
              <div class="rounded-[18px] bg-white/90 px-4 py-4">
                <div class="text-xs uppercase tracking-[0.18em] text-slate-400">画像</div>
                <div class="mt-2 text-sm font-medium text-slate-900">
                  {{ message.personalizationRefs?.profile?.identity || '未命中画像' }}
                </div>
                <div class="mt-1 text-xs leading-5 text-slate-500">
                  {{
                    message.personalizationRefs?.profile?.research_interest ||
                    message.personalizationRefs?.profile?.long_term_goal ||
                    '本轮没有返回更多画像细节。'
                  }}
                </div>
              </div>

              <div v-if="message.memoryCandidateId" class="rounded-[18px] bg-white/90 px-4 py-4">
                <div class="text-xs uppercase tracking-[0.18em] text-slate-400">候选记忆</div>
                <div class="mt-2 text-sm font-medium text-slate-900">本轮回答已生成新的候选记忆</div>
                <div class="mt-1 text-xs leading-5 text-slate-500">{{ message.memoryCandidateId }}</div>
              </div>
            </div>

            <div class="grid gap-3 xl:grid-cols-3">
              <div class="rounded-[18px] border border-white/70 bg-white/90 px-4 py-4">
                <div class="text-sm font-medium text-slate-900">记忆</div>
                <div v-if="message.personalizationRefs?.memories?.length" class="mt-3 space-y-2">
                  <div
                    v-for="memory in message.personalizationRefs.memories"
                    :key="memory.id"
                    class="rounded-2xl bg-slate-50 px-3 py-3 text-sm leading-6 text-slate-600"
                  >
                    <div class="font-medium text-slate-900">{{ categoryLabel(memory.category) }}</div>
                    <div class="mt-1">{{ memory.content }}</div>
                  </div>
                </div>
                <div v-else class="mt-3 text-sm text-slate-500">本轮没有命中记忆。</div>
              </div>

              <div class="rounded-[18px] border border-white/70 bg-white/90 px-4 py-4">
                <div class="text-sm font-medium text-slate-900">计划</div>
                <div v-if="message.personalizationRefs?.plans?.length" class="mt-3 space-y-2">
                  <div
                    v-for="plan in message.personalizationRefs.plans"
                    :key="plan.id"
                    class="rounded-2xl bg-slate-50 px-3 py-3 text-sm leading-6 text-slate-600"
                  >
                    <div class="font-medium text-slate-900">{{ plan.title }}</div>
                    <div class="mt-1 text-xs text-slate-400">{{ statusLabel(plan.status) }} · {{ priorityLabel(plan.priority) }}</div>
                  </div>
                </div>
                <div v-else class="mt-3 text-sm text-slate-500">本轮没有命中计划。</div>
              </div>

              <div class="rounded-[18px] border border-white/70 bg-white/90 px-4 py-4">
                <div class="text-sm font-medium text-slate-900">日志</div>
                <div v-if="message.personalizationRefs?.workLogs?.length" class="mt-3 space-y-2">
                  <div
                    v-for="log in message.personalizationRefs.workLogs"
                    :key="log.id"
                    class="rounded-2xl bg-slate-50 px-3 py-3 text-sm leading-6 text-slate-600"
                  >
                    <div class="font-medium text-slate-900">{{ log.progress || '阶段进展' }}</div>
                    <div class="mt-1 text-xs text-slate-400">{{ log.next_step || log.problem || log.content || '无更多说明' }}</div>
                  </div>
                </div>
                <div v-else class="mt-3 text-sm text-slate-500">本轮没有命中日志。</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="message.imageUrls?.length" class="mt-4 grid gap-3 sm:grid-cols-2">
        <img
          v-for="imageUrl in message.imageUrls"
          :key="imageUrl"
          :src="imageUrl"
          class="max-h-64 w-full rounded-2xl border border-slate-200 object-cover"
          alt="message image"
        />
      </div>

      <div v-if="message.toolCalls?.length" class="mt-5 space-y-3">
        <div
          v-for="toolCall in message.toolCalls"
          :key="toolCall.id"
          class="rounded-[22px] border border-blue-100 bg-blue-50/70 px-4 py-4"
        >
          <div class="flex items-center justify-between gap-3">
            <div class="text-sm font-semibold text-slate-900">{{ toolCall.name }}</div>
            <span
              class="rounded-full px-2.5 py-1 text-xs"
              :class="
                toolCall.status === 'running'
                  ? 'bg-blue-100 text-blue-700'
                  : toolCall.status === 'error'
                    ? 'bg-rose-100 text-rose-600'
                    : 'bg-emerald-100 text-emerald-700'
              "
            >
              {{ toolCall.status === 'running' ? '运行中' : toolCall.status === 'error' ? '失败' : '完成' }}
            </span>
          </div>

          <pre class="mt-3 overflow-auto rounded-2xl bg-slate-900 px-3 py-3 text-xs leading-6 text-slate-100">{{ toolCall.arguments }}</pre>
          <pre
            v-if="toolCall.output"
            class="mt-3 overflow-auto rounded-2xl bg-white px-3 py-3 text-xs leading-6 text-slate-600"
          >{{ toolCall.output }}</pre>
        </div>
      </div>

      <div v-if="hasSources && !showKnowledgeMatches" class="mt-5 border-t border-slate-100 pt-4">
        <div class="flex items-center justify-between gap-3">
          <div class="text-sm font-semibold text-slate-900">
            引用来源
            <span class="text-slate-400">({{ sourceCount }})</span>
          </div>
          <ChevronUp class="size-4 text-slate-400" />
        </div>

        <div class="mt-3 overflow-hidden rounded-[22px] border border-slate-200/80 bg-white/80">
          <div
            v-for="(reference, index) in normalizedReferences"
            :key="reference.id"
            class="grid grid-cols-[2rem_minmax(0,1fr)_5rem_1.4rem] items-center gap-3 px-4 py-3 text-sm"
            :class="index === 0 ? '' : 'border-t border-slate-100'"
          >
            <div class="text-slate-400">{{ index + 1 }}</div>
            <div class="min-w-0">
              <div class="truncate font-medium text-slate-800">{{ reference.title }}</div>
              <div class="mt-1 truncate text-xs text-slate-400">{{ reference.content }}</div>
            </div>
            <div class="text-right text-xs text-slate-400">
              {{ reference.badge }}
            </div>
            <button type="button" class="text-slate-400 transition hover:text-slate-700">
              <ExternalLink class="size-4" />
            </button>
          </div>
        </div>
      </div>

      <div v-if="message.evidenceMapping?.length" class="mt-4 rounded-[22px] bg-slate-50 px-4 py-4">
        <div class="text-sm font-semibold text-slate-900">结论-证据映射</div>
        <div class="mt-3 space-y-2">
          <div
            v-for="item in message.evidenceMapping"
            :key="item.conclusion"
            class="rounded-2xl bg-white px-3 py-3 text-sm text-slate-600"
          >
            <div class="font-medium text-slate-900">{{ item.conclusion }}</div>
            <div class="mt-1 text-xs text-slate-400">{{ item.evidenceIds.join(', ') }}</div>
          </div>
        </div>
      </div>

      <div v-if="!message.isStreaming" class="mt-4 flex items-center gap-3 text-sm text-slate-400 transition-all duration-200">
        <button type="button" class="transition hover:text-slate-700" title="复制" @click="handleCopy">
          <Copy class="size-4" />
        </button>

        <Transition name="action-slide">
          <button
            v-if="feedback !== 'dislike'"
            type="button"
            class="transition hover:text-slate-700"
            :class="feedback === 'like' ? 'text-slate-900' : ''"
            title="喜欢"
            @click="setFeedback('like')"
          >
            <ThumbsUp class="size-4 transition" :class="feedback === 'like' ? 'fill-current' : ''" />
          </button>
        </Transition>

        <Transition name="action-slide">
          <button
            v-if="feedback !== 'like'"
            type="button"
            class="transition hover:text-slate-700"
            :class="feedback === 'dislike' ? 'text-slate-900' : ''"
            title="不喜欢"
            @click="setFeedback('dislike')"
          >
            <ThumbsDown class="size-4 transition" :class="feedback === 'dislike' ? 'fill-current' : ''" />
          </button>
        </Transition>

        <button type="button" class="transition hover:text-slate-700" title="重新生成" @click="emit('retry', message.id)">
          <RotateCcw class="size-4" />
        </button>

        <button
          v-if="showExtractMemoryButton"
          type="button"
          class="rounded-full border px-3 py-1 text-xs transition"
          :class="
            message.memoryExtractState === 'error'
              ? 'border-rose-200 bg-rose-50 text-rose-600 hover:border-rose-300'
              : message.memoryExtractState === 'done'
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:border-emerald-300'
                : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:text-slate-900'
          "
          :disabled="message.memoryExtractState === 'extracting'"
          @click="emit('extract-memory', message.id)"
        >
          {{
            message.memoryExtractState === 'extracting'
              ? '提炼中...'
              : message.memoryExtractState === 'done'
                ? '已生成草稿'
                : message.memoryExtractState === 'error'
                  ? '重新提炼记忆'
                  : '提炼记忆'
          }}
        </button>

        <span class="text-xs text-slate-400">{{ message.createdAt }}</span>
      </div>
    </div>
  </article>
</template>

<script setup lang="ts">
import type { ChatKnowledgeMatch, ChatMessage } from '@/types/chat'
import {
  ChevronUp,
  Copy,
  ExternalLink,
  File,
  FileCode2,
  FileImage,
  FileJson,
  FileSpreadsheet,
  FileText,
  Pencil,
  RotateCcw,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-vue-next'
import { computed, ref } from 'vue'
import MarkdownRenderer from '../common/MarkdownRenderer.vue'
import ReflectionTraceVisualizer from './ReflectionTraceVisualizer.vue'

const feedback = ref<'like' | 'dislike' | null>(null)
const knowledgeOpen = ref(true)
const openKnowledgeMatches = ref<Record<string, boolean>>({})
const personalizationOpen = ref(false)
const reflectionOpen = ref(false)
const reflectionVisualizerOpen = ref(false)

const emit = defineEmits<{
  edit: [messageId: string]
  retry: [messageId: string]
  'extract-memory': [messageId: string]
}>()

const props = defineProps<{
  message: ChatMessage
  enableMemoryExtract?: boolean
}>()

const setFeedback = (value: 'like' | 'dislike') => {
  feedback.value = feedback.value === value ? null : value
}

const handleCopy = async () => {
  await navigator.clipboard.writeText(props.message.content)
}

const categoryLabel = (value?: string) =>
  ({
    fact: '长期事实',
    preference: '偏好设定',
    context: '任务上下文',
    conclusion: '阶段结论',
    plan: '任务上下文',
  } as Record<string, string>)[value || ''] || value || '未分类'

const statusLabel = (value?: string) =>
  ({
    todo: '待开始',
    doing: '进行中',
    blocked: '阻塞中',
    done: '已完成',
  } as Record<string, string>)[value || ''] || value || '未设置'

const priorityLabel = (value?: string) =>
  ({
    low: '低优先级',
    medium: '中优先级',
    high: '高优先级',
    critical: '关键优先级',
  } as Record<string, string>)[value || ''] || value || '未设置'

const normalizedReferences = computed(() => {
  const references = props.message.references ?? []
  if (references.length) {
    return references.map((reference, index) => ({
      ...reference,
      badge: `相关度 ${(0.92 - index * 0.07).toFixed(2)}`,
    }))
  }

  return (props.message.citations ?? []).map((citation, index) => ({
    id: citation.id,
    title: citation.title,
    content: citation.description,
    badge: `相关度 ${(0.92 - index * 0.07).toFixed(2)}`,
  }))
})

const hasSources = computed(() => normalizedReferences.value.length > 0)
const sourceCount = computed(() => normalizedReferences.value.length)
const knowledgeMatchCount = computed(() => props.message.knowledgeMatches?.length ?? 0)
const showKnowledgeMatches = computed(() => knowledgeMatchCount.value > 0)
const showExtractMemoryButton = computed(
  () =>
    !!props.enableMemoryExtract &&
    props.message.role === 'assistant' &&
    !props.message.isStreaming &&
    !!props.message.content.trim() &&
    !!props.message.backendMessageId,
)
const showPersonalizationReference = computed(
  () =>
    props.message.role === 'assistant' &&
    (!!props.message.personalizationRefs || !!props.message.memoryCandidateId),
)

const reflectionStageLabel = (stage?: string) =>
  ({
    started: '已启用自反思检索',
    retrieving: '检索中',
    evaluating: '检索评估中',
    rewriting: '问题改写中',
    reretrieving: '重新检索中',
    accepted: '结果已达标',
    fallback: '已回退策略',
    generating: '正在生成最终答案',
    error: '自反思流程异常',
  } as Record<string, string>)[stage || ''] || '处理中'

const formatReflectionScore = (score?: number) => {
  if (typeof score !== 'number' || Number.isNaN(score)) return '--'
  return score.toFixed(2)
}

const formatSuggestedActions = (actions: string[]) =>
  actions
    .map((action) =>
      ({
        query_rewrite: '改写问题',
        keyword_expansion: '扩展关键词',
        enable_graph: '启用图谱',
        increase_top_k: '增加检索数量',
        switch_to_hybrid_graph: '切换为图谱增强混合检索',
        fallback_to_hybrid: '退回普通混合检索',
        stop_and_answer: '停止检索并生成答案',
      } as Record<string, string>)[action] || action,
    )
    .join('、')

const escapeHtml = (value: string) =>
  value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

const highlightedExcerpt = (excerpt: string) => {
  const query = props.message.sourceQuery?.trim() || ''
  const safeExcerpt = escapeHtml(excerpt || '')
  if (!query) {
    return safeExcerpt.replace(/\n/g, '<br />')
  }

  const rawTerms = query
    .split(/[\s，。,.：:；;！？!?（）()\[\]【】'"“”‘’]+/)
    .map((item) => item.trim())
    .filter((item) => item.length >= 2)

  const uniqueTerms = Array.from(new Set(rawTerms)).sort((a, b) => b.length - a.length)
  if (!uniqueTerms.length) {
    return safeExcerpt.replace(/\n/g, '<br />')
  }

  let html = safeExcerpt
  uniqueTerms.forEach((term) => {
    const escapedTerm = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    html = html.replace(new RegExp(escapedTerm, 'gi'), '<strong class="font-semibold text-slate-900">$&</strong>')
  })

  return html.replace(/\n/g, '<br />')
}

const personalizationSummary = computed(() => {
  const refs = props.message.personalizationRefs
  if (!refs) {
    return props.message.memoryCandidateId ? '候选记忆 1 条' : '未注入'
  }

  const segments = [
    `画像 ${refs.profile ? 1 : 0}`,
    `记忆 ${refs.memories?.length ?? 0}`,
    `计划 ${refs.plans?.length ?? 0}`,
    `日志 ${refs.workLogs?.length ?? 0}`,
  ]

  if (props.message.memoryCandidateId) {
    segments.push('候选记忆 1 条')
  }

  return segments.join(' · ')
})

const displayFileType = (match: ChatKnowledgeMatch) => {
  const type = (match.fileType || match.fileExt || '').toUpperCase()
  if (type === 'MD' || type === 'MARKDOWN') return '文档'
  if (type === 'TXT') return '文本'
  if (type === 'PDF') return 'PDF'
  if (type === 'DOC' || type === 'DOCX') return '文档'
  if (type === 'XLS' || type === 'XLSX' || type === 'CSV') return '表格'
  if (type === 'JSON' || type === 'JSONL') return 'JSON'
  if (type === 'PNG' || type === 'JPG' || type === 'JPEG' || type === 'GIF' || type === 'WEBP') return '图片'
  return type || 'FILE'
}

const fileTypeBadgeClass = (match: ChatKnowledgeMatch) => {
  const type = displayFileType(match)
  if (type === 'PDF') return 'bg-rose-50 text-rose-600'
  if (type === '文档' || type === '文本') return 'bg-blue-50 text-blue-600'
  if (type === '表格') return 'bg-emerald-50 text-emerald-600'
  if (type === 'JSON') return 'bg-amber-50 text-amber-700'
  if (type === '图片') return 'bg-fuchsia-50 text-fuchsia-600'
  return 'bg-slate-100 text-slate-600'
}

const fileTypeIcon = (match: ChatKnowledgeMatch) => {
  const type = displayFileType(match)
  if (type === 'PDF') return FileText
  if (type === '文档' || type === '文本') return FileText
  if (type === '表格') return FileSpreadsheet
  if (type === 'JSON') return FileJson
  if (type === '图片') return FileImage
  if (type === 'TS' || type === 'JS' || type === 'PY' || type === 'JAVA') return FileCode2
  return File
}

const formatScore = (score?: number) => {
  if (typeof score !== 'number' || Number.isNaN(score)) return '--'
  return score.toFixed(2)
}

const isKnowledgeMatchOpen = (id: string) => openKnowledgeMatches.value[id] ?? true

const toggleKnowledgeMatch = (id: string) => {
  openKnowledgeMatches.value[id] = !(openKnowledgeMatches.value[id] ?? true)
}
</script>

<style scoped>
.action-slide-enter-active,
.action-slide-leave-active {
  transition: all 0.2s ease;
}

.action-slide-enter-from,
.action-slide-leave-to {
  opacity: 0;
  transform: translateX(10px);
}

.thinking-dot {
  width: 6px;
  height: 6px;
  border-radius: 9999px;
  background: #94a3b8;
  display: inline-block;
  animation: thinking-wave 0.9s ease-in-out infinite;
}

.animation-delay-150 {
  animation-delay: 0.15s;
}

.animation-delay-300 {
  animation-delay: 0.3s;
}

@keyframes thinking-wave {
  0%,
  80%,
  100% {
    transform: translateY(0);
    opacity: 0.45;
  }

  40% {
    transform: translateY(-6px);
    opacity: 1;
  }
}
</style>
