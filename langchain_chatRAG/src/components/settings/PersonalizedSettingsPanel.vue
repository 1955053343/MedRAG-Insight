<template>
  <div class="space-y-3">
    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="text-sm font-medium text-slate-800">个性化子页</div>
      <div class="mt-3 grid grid-cols-2 gap-2">
        <RouterLink
          v-for="item in quickNavItems"
          :key="item.to"
          :to="item.to"
          class="rounded-2xl border px-3 py-3 text-sm transition"
          :class="
            isActive(item.to)
              ? 'border-blue-100 bg-blue-50 text-blue-700'
              : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-blue-200 hover:bg-white hover:text-slate-900'
          "
        >
          <component :is="item.icon" class="mb-2 size-4" :class="isActive(item.to) ? 'text-blue-500' : 'text-slate-500'" />
          <div class="font-medium">{{ item.label }}</div>
          <div class="mt-1 text-[11px] text-slate-400">{{ item.description }}</div>
        </RouterLink>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-start justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">个性化画像摘要</div>
          <div class="mt-1 text-xs text-slate-400">这里展示长期稳定的背景和表达偏好。</div>
        </div>
        <span class="rounded-full bg-blue-50 px-2.5 py-1 text-xs text-blue-700">{{ profileScore }}%</span>
      </div>
      <div class="mt-3 space-y-2 text-sm text-slate-600">
        <div>
          <div class="text-xs text-slate-400">身份</div>
          <div class="mt-1">{{ profile.identity || '未设置' }}</div>
        </div>
        <div>
          <div class="text-xs text-slate-400">研究方向</div>
          <div class="mt-1">{{ profile.research_interest || '未设置' }}</div>
        </div>
        <div>
          <div class="text-xs text-slate-400">回答风格</div>
          <div class="mt-1">{{ answerStyleLabel }}</div>
        </div>
      </div>
    </div>

    <div class="grid grid-cols-3 gap-2">
      <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
        <div class="text-xs text-slate-400">启用记忆</div>
        <div class="mt-2 text-2xl font-semibold text-slate-900">{{ enabledMemoryCount }}</div>
      </div>
      <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
        <div class="text-xs text-slate-400">活跃计划</div>
        <div class="mt-2 text-2xl font-semibold text-slate-900">{{ activePlanCount }}</div>
      </div>
      <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
        <div class="text-xs text-slate-400">近期日志</div>
        <div class="mt-2 text-2xl font-semibold text-slate-900">{{ workLogCount }}</div>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="text-sm font-medium text-slate-800">知识库范围</div>
      <select
        :value="selectedKb"
        class="mt-3 w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
        :disabled="loadingKnowledgeBases || !knowledgeBases.length"
        @change="$emit('update:selected-kb', ($event.target as HTMLSelectElement).value)"
      >
        <option value="">请选择知识库</option>
        <option v-for="kb in knowledgeBases" :key="kb.name" :value="kb.name">
          {{ kb.name }}
        </option>
      </select>
      <div v-if="loadingKnowledgeBases" class="mt-2 text-xs text-slate-400">正在读取知识库与个性化上下文…</div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">启用个性化</div>
          <div class="mt-1 text-xs text-slate-400">让画像、记忆、计划和日志参与当前回答。</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="enablePersonalization"
            @change="$emit('update:enable-personalization', ($event.target as HTMLInputElement).checked)"
          />
          <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>
      <div class="mt-3 rounded-2xl bg-slate-50 px-3 py-3 text-xs leading-6 text-slate-500">
        {{ enablePersonalization ? '当前会参考个性化信息生成回答，适合做效果展示与长期使用。' : '当前关闭后只保留知识库链路，适合做前后对比演示。' }}
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">自动生成候选记忆</div>
          <div class="mt-1 text-xs text-slate-400">从当前回答后处理里自动抽取可沉淀的候选记忆。</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="autoMemoryCandidate"
            @change="$emit('update:auto-memory-candidate', ($event.target as HTMLInputElement).checked)"
          />
          <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>
    </div>

    <div v-if="error" class="rounded-[18px] bg-rose-50 px-4 py-3 text-sm text-rose-600">
      {{ error }}
    </div>
  </div>
</template>

<script setup lang="ts">
import type { KnowledgeBaseOption } from '@/api/knowledge-base'
import type { PersonalizedProfile } from '@/api/personalized-rag'
import { BrainCircuit, LayoutGrid, Route, UserRound } from 'lucide-vue-next'
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

const props = defineProps<{
  profile: PersonalizedProfile
  enabledMemoryCount: number
  activePlanCount: number
  workLogCount: number
  selectedKb: string
  knowledgeBases: KnowledgeBaseOption[]
  loadingKnowledgeBases: boolean
  enablePersonalization: boolean
  autoMemoryCandidate: boolean
  error: string
}>()

defineEmits<{
  'update:selected-kb': [value: string]
  'update:enable-personalization': [value: boolean]
  'update:auto-memory-candidate': [value: boolean]
}>()

const route = useRoute()

const quickNavItems = [
  { label: '主聊', to: '/personalized-rag', description: '返回主对话页', icon: BrainCircuit },
  { label: '画像', to: '/personalized-rag/profile', description: '长期身份与偏好', icon: UserRound },
  { label: '记忆', to: '/personalized-rag/memory', description: '记忆列表与来源消息', icon: LayoutGrid },
  { label: '计划', to: '/personalized-rag/plan', description: '计划与工作日志', icon: Route },
]

const isActive = (target: string) => route.path === target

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

const answerStyleLabel = computed(
  () =>
    ({
      structured: '结构化',
      concise: '简洁',
      detailed: '详细',
      academic: '学术化',
      engineering: '工程化',
    })[props.profile.answer_style || ''] || props.profile.answer_style || '未设置',
)
</script>
