<template>
  <PersonalizedSubpageLayout
    badge="Plan"
    title="计划管理"
    description="围绕长期任务组织计划、子任务与工作日志。这里强调的不只是任务记录，而是让系统知道你当前在做什么、卡在哪、下一步要推进什么。"
    :error="error"
  >
    <div class="space-y-6">
      <section class="grid gap-4 md:grid-cols-4">
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">计划总数</div>
          <div class="mt-3 text-3xl font-semibold text-slate-950">{{ plans.length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">进行中</div>
          <div class="mt-3 text-3xl font-semibold text-blue-600">{{ plans.filter((item) => item.status === 'doing').length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">已完成</div>
          <div class="mt-3 text-3xl font-semibold text-emerald-600">{{ plans.filter((item) => item.status === 'done').length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">日志条目</div>
          <div class="mt-3 text-3xl font-semibold text-amber-600">{{ selectedPlanLogs.length }}</div>
        </article>
      </section>

      <section class="surface-panel-soft rounded-[28px] p-5">
        <div class="flex items-center justify-between gap-3">
          <div class="text-base font-semibold text-slate-900">计划列表</div>
          <button class="text-xs text-slate-400 transition hover:text-slate-700" @click="loadPlans">刷新</button>
        </div>

        <div class="mt-4 space-y-3">
          <article
            v-for="plan in plans"
            :key="plan.id"
            class="cursor-pointer rounded-[22px] border border-slate-200 bg-white px-4 py-4 transition hover:border-slate-300"
            :class="selectedPlanId === plan.id ? 'ring-2 ring-blue-200' : ''"
            @click="selectPlan(plan.id)"
          >
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <div class="truncate text-sm font-medium text-slate-900">{{ plan.title }}</div>
                <div class="mt-1 truncate text-xs text-slate-400">{{ plan.project || '未设置项目' }}</div>
              </div>
              <span class="rounded-full px-2.5 py-1 text-xs" :class="statusBadgeClass(plan.status)">
                {{ planStatusLabel(plan.status) }}
              </span>
            </div>

            <div class="mt-4 h-2 overflow-hidden rounded-full bg-slate-100">
              <div class="h-full rounded-full bg-gradient-to-r from-blue-500 to-indigo-500" :style="{ width: `${planProgressMap[plan.id] || 0}%` }"></div>
            </div>
            <div class="mt-2 text-xs text-slate-400">进度 {{ planProgressMap[plan.id] || 0 }}%</div>
          </article>
        </div>
      </section>

      <section class="surface-panel-soft overflow-hidden rounded-[28px] border border-slate-200/70">
        <button
          type="button"
          class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
          @click="sections.summary = !sections.summary"
        >
          <div>
            <div class="text-base font-semibold text-slate-900">任务建议与计划摘要</div>
            <div class="mt-1 text-sm text-slate-500">合并展示系统建议、当前计划摘要和最近日志概况。</div>
          </div>
          <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">
            {{ sections.summary ? '收起' : '展开' }}
          </span>
        </button>

        <div v-if="sections.summary" class="border-t border-slate-200/70 px-5 py-5">
          <div class="grid gap-4 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
            <article class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
              <div class="text-sm font-medium text-slate-900">任务建议</div>
              <div class="mt-3 text-sm leading-7 text-slate-600">
                {{ planSuggestion }}
              </div>
            </article>

            <article class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
              <div class="text-sm font-medium text-slate-900">计划摘要</div>
              <div class="mt-3 space-y-3 text-sm text-slate-500">
                <div>当前计划：{{ selectedPlan?.title || '未选择' }}</div>
                <div>子任务完成度：{{ selectedPlan ? `${planProgressMap[selectedPlan.id] || 0}%` : '-' }}</div>
                <div>最近截止：{{ nearestDueText }}</div>
                <div>最近日志：{{ latestLogText }}</div>
              </div>
            </article>
          </div>
        </div>
      </section>

      <form class="surface-panel-soft rounded-[28px] p-5" @submit.prevent="savePlan">
        <div class="flex items-center justify-between gap-3">
          <div class="text-lg font-semibold text-slate-900">{{ selectedPlan ? '编辑计划' : '新建计划' }}</div>
          <button
            v-if="selectedPlan"
            type="button"
            class="text-xs text-slate-400 transition hover:text-slate-700"
            @click="resetPlanEditor"
          >
            新建模式
          </button>
        </div>

        <div class="mt-5 grid gap-4 md:grid-cols-2">
          <label class="space-y-2 md:col-span-2">
            <span class="text-sm font-medium text-slate-700">计划标题</span>
            <input v-model="planEditor.title" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" />
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">所属项目</span>
            <input v-model="planEditor.project" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" />
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">优先级</span>
            <select v-model="planEditor.priority" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
              <option value="low">低</option>
              <option value="medium">中</option>
              <option value="high">高</option>
              <option value="critical">关键</option>
            </select>
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">状态</span>
            <select v-model="planEditor.status" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
              <option value="todo">待开始</option>
              <option value="doing">进行中</option>
              <option value="blocked">阻塞中</option>
              <option value="done">已完成</option>
            </select>
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">开始时间</span>
            <input v-model="planEditor.start_time" type="datetime-local" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" />
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">截止时间</span>
            <input v-model="planEditor.due_date" type="datetime-local" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" />
          </label>

          <label class="space-y-2 md:col-span-2">
            <span class="text-sm font-medium text-slate-700">计划描述</span>
            <textarea v-model="planEditor.description" rows="4" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"></textarea>
          </label>
        </div>

        <div class="mt-6 flex flex-wrap gap-3">
          <button class="rounded-full bg-slate-900 px-5 py-2.5 text-sm font-medium text-white">
            {{ selectedPlan ? '保存计划' : '创建计划' }}
          </button>
          <button
            v-if="selectedPlan"
            type="button"
            class="rounded-full border border-rose-200 px-5 py-2.5 text-sm text-rose-600"
            @click="removePlan(selectedPlan.id)"
          >
            删除计划
          </button>
        </div>
      </form>

      <section class="surface-panel-soft overflow-hidden rounded-[28px] border border-slate-200/70">
        <button
          type="button"
          class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
          @click="sections.subPlans = !sections.subPlans"
        >
          <div>
            <div class="text-base font-semibold text-slate-900">子任务拆解</div>
            <div class="mt-1 text-sm text-slate-500">针对当前选中的计划维护可执行的小步骤。</div>
          </div>
          <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">
            {{ selectedPlanSubPlans.length }} 项
          </span>
        </button>

        <div v-if="sections.subPlans" class="border-t border-slate-200/70 px-5 py-5">
          <div v-if="selectedPlan" class="space-y-3">
            <article
              v-for="subPlan in selectedPlanSubPlans"
              :key="subPlan.id"
              class="rounded-[20px] border border-slate-200 bg-white px-4 py-4"
            >
              <div class="flex items-start justify-between gap-3">
                <div class="min-w-0">
                  <div class="text-sm font-medium text-slate-900">{{ subPlan.title }}</div>
                  <div class="mt-1 text-xs text-slate-400">{{ subPlanStatusLabel(subPlan.status) }}</div>
                </div>
                <div class="flex gap-2">
                  <button class="rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-600" @click="fillSubPlanEditor(subPlan)">
                    编辑
                  </button>
                  <button class="rounded-full border border-rose-200 px-3 py-1 text-xs text-rose-600" @click="removeSubPlan(subPlan.id)">
                    删除
                  </button>
                </div>
              </div>
              <p class="mt-3 text-sm leading-6 text-slate-500">{{ subPlan.note || '暂无备注' }}</p>
            </article>
          </div>
          <div v-else class="rounded-[22px] bg-slate-50 px-4 py-5 text-sm text-slate-500">请先选择一条计划后管理子任务。</div>

          <form v-if="selectedPlan" class="mt-5 rounded-[22px] border border-slate-200 bg-slate-50/80 px-4 py-4" @submit.prevent="saveSubPlan">
            <div class="text-sm font-medium text-slate-900">{{ selectedSubPlanId ? '编辑子任务' : '新增子任务' }}</div>
            <div class="mt-4 space-y-3">
              <input v-model="subPlanEditor.title" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" placeholder="子任务标题" />
              <select v-model="subPlanEditor.status" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
                <option value="todo">待开始</option>
                <option value="doing">进行中</option>
                <option value="done">已完成</option>
              </select>
              <textarea v-model="subPlanEditor.note" rows="3" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" placeholder="备注 / 细化说明"></textarea>
              <div class="flex flex-wrap gap-3">
                <button class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white">
                  {{ selectedSubPlanId ? '保存子任务' : '创建子任务' }}
                </button>
                <button
                  v-if="selectedSubPlanId"
                  type="button"
                  class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
                  @click="resetSubPlanEditor"
                >
                  取消编辑
                </button>
              </div>
            </div>
          </form>
        </div>
      </section>

      <section class="surface-panel-soft overflow-hidden rounded-[28px] border border-slate-200/70">
        <button
          type="button"
          class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
          @click="sections.workLogs = !sections.workLogs"
        >
          <div>
            <div class="text-base font-semibold text-slate-900">工作日志</div>
            <div class="mt-1 text-sm text-slate-500">记录当前进展、遇到的问题和下一步计划。</div>
          </div>
          <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">
            {{ selectedPlanLogs.length }} 条
          </span>
        </button>

        <div v-if="sections.workLogs" class="border-t border-slate-200/70 px-5 py-5">
          <div v-if="selectedPlan" class="space-y-3">
            <article
              v-for="log in selectedPlanLogs"
              :key="log.id"
              class="rounded-[20px] border border-slate-200 bg-white px-4 py-4"
            >
              <div class="flex items-center justify-between gap-3">
                <div class="text-xs text-slate-400">{{ formatDateText(log.created_at) }}</div>
                <div class="flex gap-2">
                  <button class="rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-600" @click="fillWorkLogEditor(log)">
                    编辑
                  </button>
                  <button class="rounded-full border border-rose-200 px-3 py-1 text-xs text-rose-600" @click="removeWorkLog(log.id)">
                    删除
                  </button>
                </div>
              </div>
              <div class="mt-3 space-y-3 text-sm text-slate-600">
                <div><span class="font-medium text-slate-800">当前进展：</span>{{ log.progress || '未填写' }}</div>
                <div><span class="font-medium text-slate-800">遇到的问题：</span>{{ log.problem || '未填写' }}</div>
                <div><span class="font-medium text-slate-800">下一步：</span>{{ log.next_step || '未填写' }}</div>
                <div><span class="font-medium text-slate-800">日志内容：</span>{{ log.content || '未填写' }}</div>
              </div>
            </article>
          </div>
          <div v-else class="rounded-[22px] bg-slate-50 px-4 py-5 text-sm text-slate-500">请先选择一条计划后查看工作日志。</div>

          <form v-if="selectedPlan" class="mt-5 rounded-[22px] border border-slate-200 bg-slate-50/80 px-4 py-4" @submit.prevent="saveWorkLog">
            <div class="text-sm font-medium text-slate-900">{{ selectedWorkLogId ? '编辑日志' : '新增日志' }}</div>
            <div class="mt-4 space-y-3">
              <textarea v-model="workLogEditor.progress" rows="2" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" placeholder="当前进展"></textarea>
              <textarea v-model="workLogEditor.problem" rows="2" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" placeholder="遇到的问题"></textarea>
              <textarea v-model="workLogEditor.next_step" rows="2" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" placeholder="下一步计划"></textarea>
              <textarea v-model="workLogEditor.content" rows="3" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none" placeholder="补充日志内容"></textarea>
              <div class="flex flex-wrap gap-3">
                <button class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white">
                  {{ selectedWorkLogId ? '保存日志' : '创建日志' }}
                </button>
                <button
                  v-if="selectedWorkLogId"
                  type="button"
                  class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600"
                  @click="resetWorkLogEditor"
                >
                  取消编辑
                </button>
              </div>
            </div>
          </form>
        </div>
      </section>
    </div>

    <template #aside>
      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">计划使用建议</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>1. 先建主计划，再拆子任务。</div>
          <div>2. 用日志持续记录进展与问题。</div>
          <div>3. 让主聊天页按需召回这些任务上下文。</div>
        </div>
      </div>
    </template>
  </PersonalizedSubpageLayout>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import PersonalizedSubpageLayout from '@/components/personalized/PersonalizedSubpageLayout.vue'
import { listPersonalizedPlans, type PersonalizedPlan } from '@/api/personalized-rag'
import {
  createPersonalizedPlan,
  createPersonalizedSubPlan,
  createPersonalizedWorkLog,
  deletePersonalizedPlan,
  deletePersonalizedSubPlan,
  deletePersonalizedWorkLog,
  listPersonalizedSubPlans,
  listPersonalizedWorkLogs,
  updatePersonalizedPlan,
  updatePersonalizedSubPlan,
  updatePersonalizedWorkLog,
  type PersonalizedPlanItem,
  type PersonalizedSubPlanItem,
  type PersonalizedWorkLogItem,
} from '@/api/personalized-admin'
import { usePersonalizedRagChatStore } from '@/stores/chat/personalized-rag-chat'

const error = ref('')
const chatStore = usePersonalizedRagChatStore()
const plans = ref<PersonalizedPlanItem[]>([])
const subPlansByPlan = ref<Record<string, PersonalizedSubPlanItem[]>>({})
const workLogsByPlan = ref<Record<string, PersonalizedWorkLogItem[]>>({})
const selectedPlanId = ref('')
const selectedSubPlanId = ref('')
const selectedWorkLogId = ref('')
const sections = reactive({
  summary: true,
  subPlans: true,
  workLogs: true,
})

const planEditor = reactive({
  title: '',
  project: '',
  description: '',
  priority: 'medium',
  status: 'todo',
  start_time: '',
  due_date: '',
})

const subPlanEditor = reactive({
  title: '',
  status: 'todo',
  note: '',
})

const workLogEditor = reactive({
  content: '',
  progress: '',
  problem: '',
  next_step: '',
})

const normalizePlan = (plan: PersonalizedPlan): PersonalizedPlanItem => ({
  id: plan.id,
  title: plan.title || '',
  project: plan.project || '',
  description: plan.description || '',
  priority: plan.priority || 'medium',
  status: plan.status || 'todo',
  start_time: plan.start_time ?? null,
  due_date: plan.due_date ?? null,
  created_at: plan.created_at,
  updated_at: plan.updated_at,
})

const selectedPlan = computed(() => plans.value.find((item) => item.id === selectedPlanId.value) ?? null)
const selectedPlanSubPlans = computed(() => subPlansByPlan.value[selectedPlanId.value] ?? [])
const selectedPlanLogs = computed(() => workLogsByPlan.value[selectedPlanId.value] ?? [])

const planStatusLabel = (status?: string) =>
  ({
    todo: '待开始',
    doing: '进行中',
    blocked: '阻塞中',
    done: '已完成',
  })[status || ''] || status || '未设置'

const subPlanStatusLabel = (status?: string) =>
  ({
    todo: '待开始',
    doing: '进行中',
    done: '已完成',
  })[status || ''] || status || '未设置'

const statusBadgeClass = (status?: string) => {
  if (status === 'done') return 'bg-emerald-50 text-emerald-700'
  if (status === 'doing') return 'bg-blue-50 text-blue-700'
  if (status === 'blocked') return 'bg-rose-50 text-rose-600'
  return 'bg-slate-100 text-slate-500'
}

const planProgressMap = computed<Record<string, number>>(() => {
  const result: Record<string, number> = {}
  plans.value.forEach((plan) => {
    const subPlans = subPlansByPlan.value[plan.id] ?? []
    if (!subPlans.length) {
      result[plan.id] = plan.status === 'done' ? 100 : plan.status === 'doing' ? 35 : 0
      return
    }
    const doneCount = subPlans.filter((item) => item.status === 'done').length
    result[plan.id] = Math.round((doneCount / subPlans.length) * 100)
  })
  return result
})

const nearestDueText = computed(() => {
  const dates = plans.value
    .map((item) => ({ title: item.title, due: item.due_date }))
    .filter((item) => item.due)
    .sort((a, b) => String(a.due).localeCompare(String(b.due)))
  return dates.length ? `${dates[0].title} - ${formatDateText(dates[0].due)}` : '暂无'
})

const latestLogText = computed(() => {
  const latest = selectedPlanLogs.value[0]
  if (!latest) return '暂无'
  return latest.progress || latest.next_step || latest.content || '暂无'
})

const planSuggestion = computed(() => {
  if (!selectedPlan.value) {
    return '先选中或新建一条计划，再继续拆解子任务和记录工作日志。'
  }

  if (selectedPlan.value.status === 'blocked') {
    return '当前计划处于阻塞状态，建议优先在工作日志中补充“问题”和“下一步计划”，便于后续问答时给出更有针对性的建议。'
  }

  if (!selectedPlanSubPlans.value.length) {
    return '当前计划还没有子任务，建议至少拆成 2 到 3 个可执行的小步骤，这样系统后续更容易结合进度给出建议。'
  }

  if (!selectedPlanLogs.value.length) {
    return '当前计划已经拆解了子任务，但还没有日志。建议每次推进后写一条“进展 / 问题 / 下一步”，这样个性化 RAG 才能真正结合任务上下文回答。'
  }

  return '这条计划已经具备“计划 + 子任务 + 日志”三层信息，后续可以直接在主聊天页询问下一步建议、阶段总结或进度概括。'
})

const formatDateText = (value?: string | null) => {
  if (!value) return '未设置'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

const toDatetimeLocal = (value?: string | null) => {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const offset = date.getTimezoneOffset()
  const local = new Date(date.getTime() - offset * 60_000)
  return local.toISOString().slice(0, 16)
}

const resetPlanEditor = () => {
  selectedPlanId.value = ''
  planEditor.title = ''
  planEditor.project = ''
  planEditor.description = ''
  planEditor.priority = 'medium'
  planEditor.status = 'todo'
  planEditor.start_time = ''
  planEditor.due_date = ''
  resetSubPlanEditor()
  resetWorkLogEditor()
}

const resetSubPlanEditor = () => {
  selectedSubPlanId.value = ''
  subPlanEditor.title = ''
  subPlanEditor.status = 'todo'
  subPlanEditor.note = ''
}

const resetWorkLogEditor = () => {
  selectedWorkLogId.value = ''
  workLogEditor.content = ''
  workLogEditor.progress = ''
  workLogEditor.problem = ''
  workLogEditor.next_step = ''
}

const loadPlanRelated = async (planId: string) => {
  const [subPlans, logs] = await Promise.all([
    listPersonalizedSubPlans(planId),
    listPersonalizedWorkLogs(planId),
  ])
  subPlansByPlan.value = { ...subPlansByPlan.value, [planId]: subPlans }
  workLogsByPlan.value = { ...workLogsByPlan.value, [planId]: logs }
}

const loadPlans = async () => {
  error.value = ''
  try {
    plans.value = (await listPersonalizedPlans()).map(normalizePlan)
    await Promise.all(plans.value.map((plan) => loadPlanRelated(plan.id)))
    if (selectedPlanId.value && !plans.value.some((item) => item.id === selectedPlanId.value)) {
      resetPlanEditor()
    }
    if (!selectedPlanId.value && plans.value.length) {
      selectPlan(plans.value[0].id)
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '计划列表加载失败。'
  }
}

const selectPlan = (planId: string) => {
  selectedPlanId.value = planId
  const plan = plans.value.find((item) => item.id === planId)
  if (!plan) return
  planEditor.title = plan.title
  planEditor.project = plan.project || ''
  planEditor.description = plan.description || ''
  planEditor.priority = plan.priority || 'medium'
  planEditor.status = plan.status || 'todo'
  planEditor.start_time = toDatetimeLocal(plan.start_time)
  planEditor.due_date = toDatetimeLocal(plan.due_date)
  resetSubPlanEditor()
  resetWorkLogEditor()
}

const savePlan = async () => {
  error.value = ''
  const payload = {
    ...planEditor,
    start_time: planEditor.start_time || null,
    due_date: planEditor.due_date || null,
  }
  try {
    if (selectedPlan.value) {
      await updatePersonalizedPlan(selectedPlan.value.id, payload)
    } else {
      await createPersonalizedPlan(payload)
    }
    await Promise.all([loadPlans(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '计划保存失败。'
  }
}

const removePlan = async (planId: string) => {
  const confirmed = window.confirm('确定删除这条计划及其子任务、工作日志吗？')
  if (!confirmed) return
  try {
    await deletePersonalizedPlan(planId)
    delete subPlansByPlan.value[planId]
    delete workLogsByPlan.value[planId]
    resetPlanEditor()
    await Promise.all([loadPlans(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '计划删除失败。'
  }
}

const fillSubPlanEditor = (subPlan: PersonalizedSubPlanItem) => {
  selectedSubPlanId.value = subPlan.id
  subPlanEditor.title = subPlan.title
  subPlanEditor.status = subPlan.status || 'todo'
  subPlanEditor.note = subPlan.note || ''
}

const saveSubPlan = async () => {
  if (!selectedPlanId.value) return
  error.value = ''
  try {
    if (selectedSubPlanId.value) {
      await updatePersonalizedSubPlan(selectedSubPlanId.value, { ...subPlanEditor })
    } else {
      await createPersonalizedSubPlan(selectedPlanId.value, { ...subPlanEditor })
    }
    resetSubPlanEditor()
    await Promise.all([loadPlanRelated(selectedPlanId.value), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '子任务保存失败。'
  }
}

const removeSubPlan = async (subPlanId: string) => {
  const confirmed = window.confirm('确定删除这条子任务吗？')
  if (!confirmed) return
  try {
    await deletePersonalizedSubPlan(subPlanId)
    if (selectedSubPlanId.value === subPlanId) resetSubPlanEditor()
    if (selectedPlanId.value) {
      await Promise.all([loadPlanRelated(selectedPlanId.value), chatStore.ensureContextLoaded(true)])
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '子任务删除失败。'
  }
}

const fillWorkLogEditor = (log: PersonalizedWorkLogItem) => {
  selectedWorkLogId.value = log.id
  workLogEditor.content = log.content || ''
  workLogEditor.progress = log.progress || ''
  workLogEditor.problem = log.problem || ''
  workLogEditor.next_step = log.next_step || ''
}

const saveWorkLog = async () => {
  if (!selectedPlanId.value) return
  error.value = ''
  try {
    if (selectedWorkLogId.value) {
      await updatePersonalizedWorkLog(selectedWorkLogId.value, { ...workLogEditor })
    } else {
      await createPersonalizedWorkLog({
        plan_id: selectedPlanId.value,
        ...workLogEditor,
      })
    }
    resetWorkLogEditor()
    await Promise.all([loadPlanRelated(selectedPlanId.value), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '工作日志保存失败。'
  }
}

const removeWorkLog = async (workLogId: string) => {
  const confirmed = window.confirm('确定删除这条工作日志吗？')
  if (!confirmed) return
  try {
    await deletePersonalizedWorkLog(workLogId)
    if (selectedWorkLogId.value === workLogId) resetWorkLogEditor()
    if (selectedPlanId.value) {
      await Promise.all([loadPlanRelated(selectedPlanId.value), chatStore.ensureContextLoaded(true)])
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '工作日志删除失败。'
  }
}

void loadPlans()
</script>
