<template>
  <Transition name="modal-fade">
    <div
      v-if="open"
      class="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/28 px-4 py-8 backdrop-blur-sm"
      @click.self="emit('close')"
    >
      <section
        class="surface-panel-strong flex max-h-[82vh] w-full max-w-5xl flex-col overflow-hidden rounded-[32px] border border-slate-200/80 bg-white/95 shadow-[0_24px_80px_rgba(15,23,42,0.18)]"
      >
        <header class="flex items-start justify-between gap-4 border-b border-slate-200/80 px-6 py-5">
          <div>
            <div class="text-lg font-semibold text-slate-900">个性化概览</div>
            <p class="mt-1 text-sm leading-6 text-slate-500">
              这里展示的是当前个性化数据准备情况和系统预期会使用的信息源说明，不直接等于 prompt 原文。
            </p>
          </div>

          <button
            type="button"
            class="inline-flex size-10 items-center justify-center rounded-2xl border border-slate-200 bg-white text-slate-400 transition hover:border-slate-300 hover:text-slate-700"
            aria-label="关闭个性化概览"
            @click="emit('close')"
          >
            <X class="size-4.5" />
          </button>
        </header>

        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-6">
          <div class="space-y-4">
            <div class="grid gap-4 md:grid-cols-4">
              <article class="rounded-[24px] border border-slate-200/80 bg-white/90 px-5 py-4 shadow-[0_12px_30px_rgba(148,163,184,0.08)]">
                <div class="text-xs uppercase tracking-[0.18em] text-slate-400">画像完整度</div>
                <div class="mt-3 text-3xl font-semibold text-slate-950">{{ profileScore }}%</div>
                <div class="mt-2 text-xs text-slate-500">{{ profileHint }}</div>
              </article>
              <article class="rounded-[24px] border border-slate-200/80 bg-white/90 px-5 py-4 shadow-[0_12px_30px_rgba(148,163,184,0.08)]">
                <div class="text-xs uppercase tracking-[0.18em] text-slate-400">已启用记忆</div>
                <div class="mt-3 text-3xl font-semibold text-blue-600">{{ enabledMemoryCount }}</div>
                <div class="mt-2 text-xs text-slate-500">候选 {{ candidateMemoryCount }} 条，置顶 {{ pinnedMemoryCount }} 条</div>
              </article>
              <article class="rounded-[24px] border border-slate-200/80 bg-white/90 px-5 py-4 shadow-[0_12px_30px_rgba(148,163,184,0.08)]">
                <div class="text-xs uppercase tracking-[0.18em] text-slate-400">活跃计划</div>
                <div class="mt-3 text-3xl font-semibold text-indigo-600">{{ activePlanCount }}</div>
                <div class="mt-2 text-xs text-slate-500">阻塞 {{ blockedPlanCount }} 条，知识库 {{ selectedKb || '未选择' }}</div>
              </article>
              <article class="rounded-[24px] border border-slate-200/80 bg-white/90 px-5 py-4 shadow-[0_12px_30px_rgba(148,163,184,0.08)]">
                <div class="text-xs uppercase tracking-[0.18em] text-slate-400">近期日志</div>
                <div class="mt-3 text-3xl font-semibold text-amber-600">{{ workLogs.length }}</div>
                <div class="mt-2 text-xs text-slate-500">
                  {{ autoMemoryCandidate ? '自动提炼候选记忆已开启' : '候选记忆需要手动提炼或确认' }}
                </div>
              </article>
            </div>

            <article class="rounded-[28px] border border-slate-200/80 bg-white/90 px-5 py-5 shadow-[0_18px_40px_rgba(148,163,184,0.08)]">
              <div class="flex items-start justify-between gap-4">
                <div>
                  <div class="text-base font-semibold text-slate-900">个性化能力概览</div>
                  <p class="mt-2 text-sm leading-6 text-slate-500">
                    {{ enablePersonalization ? '当前对话会同时参考知识库、画像、记忆、计划和近期日志。' : '当前关闭个性化，只保留知识库回答链路。' }}
                  </p>
                </div>
                <span
                  class="rounded-full px-3 py-1 text-xs"
                  :class="enablePersonalization ? 'bg-blue-50 text-blue-700' : 'bg-slate-100 text-slate-500'"
                >
                  {{ enablePersonalization ? 'Personalization On' : 'Knowledge Only' }}
                </span>
              </div>

              <div v-if="enablePersonalization" class="mt-5 grid gap-4 md:grid-cols-2">
                <div class="rounded-[22px] bg-slate-50 px-4 py-4">
                  <div class="text-sm font-medium text-slate-900">画像与风格</div>
                  <div class="mt-3 space-y-2 text-sm text-slate-600">
                    <div>身份：{{ profile.identity || '未设置' }}</div>
                    <div>方向：{{ profile.research_interest || '未设置' }}</div>
                    <div>风格：{{ answerStyleLabel }}</div>
                    <div>输出偏好：{{ outputPreference }}</div>
                  </div>
                </div>

                <div class="rounded-[22px] bg-slate-50 px-4 py-4">
                  <div class="text-sm font-medium text-slate-900">系统预期重点</div>
                  <div class="mt-3 space-y-2 text-sm text-slate-600">
                    <div>知识库：{{ selectedKb || '未选择' }}</div>
                    <div>记忆：优先召回置顶和高重要度内容</div>
                    <div>计划：优先召回进行中 / 阻塞中的任务</div>
                    <div>日志：优先召回近期进展、问题和下一步计划</div>
                  </div>
                </div>
              </div>

              <div v-if="enablePersonalization" class="mt-5 space-y-4">
                <div class="rounded-[22px] border border-slate-200/80 bg-white px-4 py-4">
                  <div class="text-sm font-medium text-slate-900">优先记忆</div>
                  <div v-if="topMemories.length" class="mt-3 flex flex-wrap gap-2">
                    <span
                      v-for="memory in topMemories"
                      :key="memory.id"
                      class="rounded-full bg-blue-50 px-3 py-1.5 text-xs text-blue-700"
                    >
                      {{ categoryLabel(memory.category) }} · {{ memory.content }}
                    </span>
                  </div>
                  <div v-else class="mt-3 text-sm text-slate-500">当前没有已确认并启用的记忆。</div>
                </div>

                <div class="grid gap-4 md:grid-cols-2">
                  <div class="rounded-[22px] border border-slate-200/80 bg-white px-4 py-4">
                    <div class="text-sm font-medium text-slate-900">活跃计划</div>
                    <div v-if="topPlans.length" class="mt-3 space-y-2">
                      <div
                        v-for="plan in topPlans"
                        :key="plan.id"
                        class="rounded-2xl bg-slate-50 px-3 py-3 text-sm text-slate-600"
                      >
                        <div class="font-medium text-slate-900">{{ plan.title || '未命名计划' }}</div>
                        <div class="mt-1 text-xs text-slate-400">{{ statusLabel(plan.status) }} · {{ priorityLabel(plan.priority) }}</div>
                      </div>
                    </div>
                    <div v-else class="mt-3 text-sm text-slate-500">当前没有活跃计划。</div>
                  </div>

                  <div class="rounded-[22px] border border-slate-200/80 bg-white px-4 py-4">
                    <div class="text-sm font-medium text-slate-900">近期日志</div>
                    <div v-if="latestLogs.length" class="mt-3 space-y-2">
                      <div
                        v-for="log in latestLogs"
                        :key="log.id"
                        class="rounded-2xl bg-slate-50 px-3 py-3 text-sm text-slate-600"
                      >
                        <div class="font-medium text-slate-900">{{ log.progress || '记录了一条阶段性进展' }}</div>
                        <div class="mt-1 text-xs text-slate-400">{{ log.next_step || log.problem || '无额外说明' }}</div>
                      </div>
                    </div>
                    <div v-else class="mt-3 text-sm text-slate-500">当前没有近期工作日志。</div>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </div>
      </section>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import type { PersonalizedWorkLogItem } from '@/api/personalized-admin'
import type { PersonalizedMemory, PersonalizedPlan, PersonalizedProfile } from '@/api/personalized-rag'
import { computed, onBeforeUnmount, watch } from 'vue'
import { X } from 'lucide-vue-next'

const props = defineProps<{
  open: boolean
  selectedKb: string
  enablePersonalization: boolean
  autoMemoryCandidate: boolean
  profile: PersonalizedProfile
  memories: PersonalizedMemory[]
  plans: PersonalizedPlan[]
  workLogs: PersonalizedWorkLogItem[]
}>()

const emit = defineEmits<{
  close: []
}>()

const styleLabelMap: Record<string, string> = {
  structured: '结构化',
  concise: '简洁',
  detailed: '详细',
  academic: '学术化',
  engineering: '工程化',
}

const profileScore = computed(() => {
  const checks = [
    props.profile.identity,
    props.profile.major,
    props.profile.research_interest,
    props.profile.language_preference,
    props.profile.answer_style,
    props.profile.long_term_goal,
    props.profile.extra_info,
  ]
  const completed = checks.filter((item) => String(item || '').trim()).length
  return Math.round((completed / checks.length) * 100)
})

const profileHint = computed(() => {
  if (profileScore.value >= 85) return '画像信息较完整，足以稳定影响回答。'
  if (profileScore.value >= 55) return '建议继续补充长期目标与补充说明。'
  return '建议先补充身份、方向和表达偏好。'
})

const answerStyleLabel = computed(
  () => styleLabelMap[props.profile.answer_style || ''] || props.profile.answer_style || '未设置',
)

const outputPreference = computed(() => {
  const parts: string[] = []
  if (props.profile.coding_preference) parts.push('偏好代码示例')
  if (props.profile.point_preference) parts.push('偏好分点表达')
  return parts.length ? parts.join(' / ') : '未设置特殊偏好'
})

const enabledMemories = computed(() =>
  props.memories.filter((memory) => memory.confirmed && memory.enabled),
)
const candidateMemoryCount = computed(() => props.memories.filter((memory) => !memory.confirmed).length)
const enabledMemoryCount = computed(() => enabledMemories.value.length)
const pinnedMemoryCount = computed(() => props.memories.filter((memory) => memory.pinned).length)
const topMemories = computed(() =>
  [...enabledMemories.value]
    .sort((a, b) => Number(b.importance ?? 0) - Number(a.importance ?? 0))
    .slice(0, 4),
)

const activePlans = computed(() =>
  props.plans.filter((plan) => plan.status === 'todo' || plan.status === 'doing' || plan.status === 'blocked'),
)
const topPlans = computed(() => activePlans.value.slice(0, 3))
const activePlanCount = computed(() => activePlans.value.length)
const blockedPlanCount = computed(() => props.plans.filter((plan) => plan.status === 'blocked').length)
const latestLogs = computed(() => props.workLogs.slice(0, 3))

const categoryLabel = (value?: string) =>
  ({
    fact: '长期事实',
    preference: '偏好设定',
    context: '任务上下文',
    conclusion: '阶段结论',
    plan: '任务上下文',
  })[value || ''] || value || '未分类'

const statusLabel = (value?: string) =>
  ({
    todo: '待开始',
    doing: '进行中',
    blocked: '阻塞中',
    done: '已完成',
  })[value || ''] || value || '未设置'

const priorityLabel = (value?: string) =>
  ({
    low: '低优先级',
    medium: '中优先级',
    high: '高优先级',
    critical: '关键优先级',
  })[value || ''] || value || '未设置'

const handleKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Escape' && props.open) {
    emit('close')
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      window.addEventListener('keydown', handleKeydown)
    } else {
      window.removeEventListener('keydown', handleKeydown)
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<style scoped>
.modal-fade-enter-active,
.modal-fade-leave-active {
  transition: all 0.24s ease;
}

.modal-fade-enter-from,
.modal-fade-leave-to {
  opacity: 0;
  transform: scale(0.97);
}
</style>
