<template>
  <PersonalizedSubpageLayout
    badge="Profile"
    title="用户画像"
    description="维护长期稳定的身份背景、研究方向、回答偏好与长期目标。这里的数据会直接参与个性化 RAG 的上下文拼装。"
    aside-title="画像摘要"
    :error="error"
  >
    <div class="space-y-6">
      <section class="grid gap-4 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <form class="surface-panel-soft rounded-[28px] p-6" @submit.prevent="saveProfile">
          <div class="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h3 class="text-lg font-semibold text-slate-900">基础信息与偏好</h3>
              <p class="mt-2 text-sm leading-6 text-slate-500">
                采用“结构化字段 + 自由文本补充”的方式，既方便程序化召回，也保留足够的个性表达空间。
              </p>
            </div>

            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                @click="applyPreset('academic')"
              >
                学术写作预设
              </button>
              <button
                type="button"
                class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                @click="applyPreset('engineering')"
              >
                工程实现预设
              </button>
              <button
                type="button"
                class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
                @click="loadProfile"
              >
                刷新
              </button>
            </div>
          </div>

          <div class="mt-6 grid gap-4 md:grid-cols-2">
            <label class="space-y-2">
              <span class="text-sm font-medium text-slate-700">用户身份</span>
              <input
                v-model="form.identity"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                placeholder="如：研究生、工程师、教师"
              />
            </label>

            <label class="space-y-2">
              <span class="text-sm font-medium text-slate-700">所属专业</span>
              <input
                v-model="form.major"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                placeholder="如：计算机科学与技术"
              />
            </label>

            <label class="space-y-2">
              <span class="text-sm font-medium text-slate-700">研究方向</span>
              <input
                v-model="form.research_interest"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                placeholder="如：个性化 RAG、知识图谱、智能问答"
              />
            </label>

            <label class="space-y-2">
              <span class="text-sm font-medium text-slate-700">常用语言</span>
              <select
                v-model="form.language_preference"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              >
                <option value="zh">中文</option>
                <option value="en">English</option>
                <option value="bilingual">中英双语</option>
              </select>
            </label>

            <label class="space-y-2">
              <span class="text-sm font-medium text-slate-700">回答风格</span>
              <select
                v-model="form.answer_style"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              >
                <option value="structured">结构化</option>
                <option value="concise">简洁</option>
                <option value="detailed">详细</option>
                <option value="academic">学术化</option>
                <option value="engineering">工程化</option>
              </select>
            </label>

            <div class="grid grid-cols-2 gap-3">
              <label class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
                <div class="text-sm font-medium text-slate-700">偏好代码示例</div>
                <div class="mt-2 text-xs text-slate-400">回答中是否主动补充代码方案</div>
                <input v-model="form.coding_preference" type="checkbox" class="mt-3 size-4 accent-blue-600" />
              </label>

              <label class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
                <div class="text-sm font-medium text-slate-700">偏好分点回答</div>
                <div class="mt-2 text-xs text-slate-400">回答中是否优先用结构化条目展开</div>
                <input v-model="form.point_preference" type="checkbox" class="mt-3 size-4 accent-blue-600" />
              </label>
            </div>
          </div>

          <label class="mt-5 block space-y-2">
            <span class="text-sm font-medium text-slate-700">长期目标</span>
            <textarea
              v-model="form.long_term_goal"
              rows="3"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              placeholder="例如：完成毕业设计、准备答辩、形成系统展示版本"
            ></textarea>
          </label>

          <label class="mt-5 block space-y-2">
            <span class="text-sm font-medium text-slate-700">补充说明 / 希望系统特别记住的信息</span>
            <textarea
              v-model="form.extra_info"
              rows="5"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
              placeholder="这里写相对自由的背景说明、表达偏好、对系统的特殊要求。"
            ></textarea>
          </label>

          <div class="mt-6 flex flex-wrap items-center gap-3">
            <button type="submit" class="rounded-full bg-slate-900 px-5 py-2.5 text-sm font-medium text-white" :disabled="saving">
              {{ saving ? '保存中...' : '保存画像' }}
            </button>
            <span v-if="successMessage" class="text-sm text-emerald-600">{{ successMessage }}</span>
          </div>
        </form>

        <div class="space-y-4">
          <article class="surface-panel-soft rounded-[28px] px-5 py-5">
            <div class="text-sm font-medium text-slate-900">画像完整度</div>
            <div class="mt-4 flex items-end gap-3">
              <div class="text-4xl font-semibold text-slate-950">{{ completenessScore }}%</div>
              <div class="pb-1 text-xs text-slate-400">{{ completenessHint }}</div>
            </div>
            <div class="mt-4 h-2 overflow-hidden rounded-full bg-slate-100">
              <div class="h-full rounded-full bg-gradient-to-r from-blue-500 to-indigo-500" :style="{ width: `${completenessScore}%` }"></div>
            </div>
          </article>

          <article class="surface-panel-soft rounded-[28px] px-5 py-5">
            <div class="text-sm font-medium text-slate-900">回答影响预览</div>
            <ul class="mt-4 space-y-3 text-sm leading-6 text-slate-600">
              <li>身份背景：{{ form.identity || '未设置' }}</li>
              <li>研究方向：{{ form.research_interest || '未设置' }}</li>
              <li>风格偏好：{{ styleLabel }}</li>
              <li>输出习惯：{{ outputPreferenceSummary }}</li>
            </ul>
          </article>
        </div>
      </section>

      <section class="surface-panel-soft rounded-[28px] p-6">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 class="text-lg font-semibold text-slate-900">个性化注入预览</h3>
            <p class="mt-2 text-sm leading-6 text-slate-500">
              下方文本表示这些画像信息在个性化问答时会如何被拼进系统上下文，用于影响回答的语气、深度和内容侧重点。
            </p>
          </div>
          <span class="rounded-full bg-blue-50 px-3 py-1 text-xs text-blue-700">演示亮点</span>
        </div>

        <div class="mt-5 rounded-[24px] border border-slate-200 bg-slate-50/80 px-5 py-5">
          <pre class="whitespace-pre-wrap text-sm leading-7 text-slate-700">{{ promptPreview }}</pre>
        </div>
      </section>
    </div>

    <template #aside>
      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">当前摘要</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>身份：{{ form.identity || '未设置' }}</div>
          <div>专业：{{ form.major || '未设置' }}</div>
          <div>方向：{{ form.research_interest || '未设置' }}</div>
          <div>目标：{{ form.long_term_goal || '未设置' }}</div>
        </div>
      </div>

      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">推荐填写顺序</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>1. 先补身份、专业、研究方向</div>
          <div>2. 再补回答风格与展示偏好</div>
          <div>3. 最后写长期目标与补充说明</div>
        </div>
      </div>
    </template>
  </PersonalizedSubpageLayout>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import PersonalizedSubpageLayout from '@/components/personalized/PersonalizedSubpageLayout.vue'
import { getPersonalizedProfile } from '@/api/personalized-rag'
import { updatePersonalizedProfile, type PersonalizedProfilePayload } from '@/api/personalized-admin'
import { usePersonalizedRagChatStore } from '@/stores/chat/personalized-rag-chat'

type ProfilePreset = 'academic' | 'engineering'

const form = reactive<PersonalizedProfilePayload>({
  identity: '',
  major: '',
  research_interest: '',
  language_preference: 'zh',
  answer_style: 'structured',
  coding_preference: true,
  point_preference: true,
  long_term_goal: '',
  extra_info: '',
})

const error = ref('')
const successMessage = ref('')
const saving = ref(false)
const chatStore = usePersonalizedRagChatStore()

const styleLabelMap: Record<string, string> = {
  structured: '结构化',
  concise: '简洁',
  detailed: '详细',
  academic: '学术化',
  engineering: '工程化',
}

const styleLabel = computed(() => styleLabelMap[form.answer_style] || form.answer_style || '未设置')

const outputPreferenceSummary = computed(() => {
  const parts = []
  if (form.coding_preference) parts.push('偏好代码示例')
  if (form.point_preference) parts.push('偏好分点表达')
  return parts.length ? parts.join(' / ') : '未设置特殊偏好'
})

const completenessScore = computed(() => {
  const checks = [
    form.identity,
    form.major,
    form.research_interest,
    form.language_preference,
    form.answer_style,
    form.long_term_goal,
    form.extra_info,
  ]
  const completed = checks.filter((item) => String(item || '').trim()).length
  return Math.round((completed / checks.length) * 100)
})

const completenessHint = computed(() => {
  if (completenessScore.value >= 85) return '已具备较强的个性化基础'
  if (completenessScore.value >= 55) return '建议继续补充长期目标与补充说明'
  return '建议先补全核心背景字段'
})

const promptPreview = computed(() => {
  const lines = [
    `Identity: ${form.identity || '未设置'}`,
    `Major: ${form.major || '未设置'}`,
    `Research Interest: ${form.research_interest || '未设置'}`,
    `Language: ${form.language_preference || 'zh'}`,
    `Answer Style: ${styleLabel.value}`,
    `Prefer Code: ${form.coding_preference ? 'true' : 'false'}`,
    `Prefer Bullet Points: ${form.point_preference ? 'true' : 'false'}`,
    `Long Term Goal: ${form.long_term_goal || '未设置'}`,
    `Extra Info: ${form.extra_info || '未设置'}`,
  ]
  return `User Profile:\n${lines.join('\n')}`
})

const applyPreset = (preset: ProfilePreset) => {
  if (preset === 'academic') {
    form.answer_style = 'academic'
    form.point_preference = true
    form.coding_preference = false
    if (!form.extra_info.trim()) {
      form.extra_info = '更偏好较正式、逻辑严谨、适合论文或答辩展示的表达。'
    }
    return
  }

  form.answer_style = 'engineering'
  form.point_preference = true
  form.coding_preference = true
  if (!form.extra_info.trim()) {
    form.extra_info = '更偏好工程实现导向的分析，希望回答包含模块拆分、接口设计和落地建议。'
  }
}

const loadProfile = async () => {
  error.value = ''
  successMessage.value = ''
  try {
    const profile = await getPersonalizedProfile()
    Object.assign(form, {
      identity: profile.identity || '',
      major: profile.major || '',
      research_interest: profile.research_interest || '',
      language_preference: profile.language_preference || 'zh',
      answer_style: profile.answer_style || 'structured',
      coding_preference: profile.coding_preference ?? true,
      point_preference: profile.point_preference ?? true,
      long_term_goal: profile.long_term_goal || '',
      extra_info: profile.extra_info || '',
    })
  } catch (err) {
    error.value = err instanceof Error ? err.message : '画像加载失败。'
  }
}

const saveProfile = async () => {
  saving.value = true
  error.value = ''
  successMessage.value = ''
  try {
    await updatePersonalizedProfile({ ...form })
    await chatStore.ensureContextLoaded(true)
    successMessage.value = '画像已保存，后续个性化问答会直接使用这些信息。'
  } catch (err) {
    error.value = err instanceof Error ? err.message : '画像保存失败。'
  } finally {
    saving.value = false
  }
}

void loadProfile()
</script>
