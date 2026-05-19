<template>
  <PersonalizedSubpageLayout
    badge="Memory"
    title="记忆管理"
    description="管理系统已记住的长期事实、偏好设定、任务上下文与阶段结论。候选记忆与正式记忆分开展示，并可在每条记忆内查看来源与回溯。"
    :error="error"
  >
    <div class="space-y-6">
      <section v-if="draftStore.hasPendingDrafts" class="surface-panel-soft rounded-[28px] p-5">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 class="text-lg font-semibold text-slate-900">本轮提炼结果</h3>
            <p class="mt-2 text-sm leading-6 text-slate-500">
              已从最近一轮个性化回答中提炼出 {{ draftStore.pendingExtractedMemories.length }} 条候选记忆草稿。
              你可以先修改，再保存为候选记忆。
            </p>
            <div v-if="draftStore.sourceMessageContext" class="mt-3 text-xs leading-5 text-slate-400">
              来源消息：{{ draftStore.sourceMessageContext.messageId }}
              <span v-if="draftStore.sourceMessageContext.kbName"> · 知识库：{{ draftStore.sourceMessageContext.kbName }}</span>
            </div>
          </div>
          <div class="flex flex-wrap gap-2">
            <button
              type="button"
              class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white"
              @click="saveAllPendingDrafts"
            >
              全部保存为候选记忆
            </button>
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600"
              @click="discardPendingDrafts"
            >
              清空草稿
            </button>
          </div>
        </div>

        <div class="mt-5 space-y-4">
          <article
            v-for="(draft, index) in draftStore.pendingExtractedMemories"
            :key="`${draft.source_ref || 'draft'}-${index}`"
            class="rounded-[24px] border border-slate-200 bg-white px-4 py-4"
          >
            <div class="flex items-start justify-between gap-3">
              <div>
                <div class="text-sm font-medium text-slate-900">候选草稿 {{ index + 1 }}</div>
                <div v-if="draft.reason || draft.source_summary" class="mt-1 text-xs leading-5 text-slate-500">
                  {{ draft.reason || draft.source_summary }}
                </div>
              </div>
              <button
                type="button"
                class="rounded-full border border-rose-200 px-3 py-1.5 text-xs text-rose-600"
                @click="removePendingDraft(index)"
              >
                删除
              </button>
            </div>

            <div class="mt-4 space-y-4">
              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">记忆内容</span>
                <textarea
                  v-model="draft.content"
                  rows="4"
                  class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                  placeholder="提炼后的记忆内容"
                ></textarea>
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">记忆分类</span>
                <select v-model="draft.category" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
                  <option v-for="option in categoryOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
                </select>
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">重要度</span>
                <input
                  v-model.number="draft.importance"
                  type="number"
                  min="1"
                  max="5"
                  class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                  placeholder="1-5"
                />
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">来源引用</span>
                <input
                  v-model="draft.source_ref"
                  class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                  placeholder="来源 message_id"
                />
              </label>

              <div class="space-y-3">
                <label class="block rounded-[18px] border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
                  <div class="font-medium text-slate-800">保存后启用</div>
                  <input v-model="draft.enabled" type="checkbox" class="mt-3 size-4 accent-blue-600" />
                </label>
                <label class="block rounded-[18px] border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
                  <div class="font-medium text-slate-800">保存后置顶</div>
                  <input v-model="draft.pinned" type="checkbox" class="mt-3 size-4 accent-blue-600" />
                </label>
              </div>

              <div class="flex flex-wrap gap-2">
                <button
                  type="button"
                  class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white"
                  @click="savePendingDraft(index)"
                >
                  保存这一条
                </button>
              </div>
            </div>
          </article>
        </div>
      </section>

      <section class="grid gap-4 md:grid-cols-4">
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">总记忆数</div>
          <div class="mt-3 text-3xl font-semibold text-slate-950">{{ memories.length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">候选记忆</div>
          <div class="mt-3 text-3xl font-semibold text-amber-600">{{ candidateMemories.length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">已启用正式记忆</div>
          <div class="mt-3 text-3xl font-semibold text-emerald-600">{{ enabledConfirmedMemories.length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">置顶记忆</div>
          <div class="mt-3 text-3xl font-semibold text-blue-600">{{ pinnedMemories.length }}</div>
        </article>
      </section>

      <section class="surface-panel-soft rounded-[28px] p-5">
        <div class="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h3 class="text-lg font-semibold text-slate-900">筛选与召回视角</h3>
            <p class="mt-2 text-sm leading-6 text-slate-500">
              从分类、状态和来源类型三个维度观察哪些记忆会参与个性化召回。
            </p>
          </div>
          <button
            type="button"
            class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
            @click="resetFilters"
          >
            重置筛选
          </button>
        </div>

        <div class="mt-5 grid gap-4 lg:grid-cols-[minmax(0,1.3fr)_12rem_12rem_12rem]">
          <input
            v-model="filters.keyword"
            class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
            placeholder="搜索记忆内容、来源或更新时间"
          />
          <select v-model="filters.category" class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
            <option value="">全部分类</option>
            <option v-for="option in categoryOptions" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
          <select v-model="filters.status" class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
            <option value="">全部状态</option>
            <option value="candidate">候选记忆</option>
            <option value="confirmed">正式记忆</option>
            <option value="enabled">已启用</option>
            <option value="disabled">已停用</option>
          </select>
          <select v-model="filters.sourceType" class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
            <option value="">全部来源</option>
            <option value="manual">手动填写</option>
            <option value="chat_round">系统提炼</option>
            <option value="history_message">历史消息</option>
            <option value="llm_extracted">LLM 手动提炼</option>
          </select>
        </div>
      </section>

      <section class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <div class="space-y-5">
          <section class="surface-panel-soft overflow-hidden rounded-[28px] border border-slate-200/70">
            <button
              type="button"
              class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
              @click="sections.candidate = !sections.candidate"
            >
              <div>
                <div class="text-base font-semibold text-slate-900">候选记忆</div>
                <div class="mt-1 text-sm text-slate-500">尚未确认，不会默认参与个性化召回。</div>
              </div>
              <span class="rounded-full bg-amber-50 px-3 py-1 text-xs text-amber-700">{{ filteredCandidateMemories.length }} 条</span>
            </button>

            <div v-if="sections.candidate" class="border-t border-slate-200/70 px-5 py-5">
              <div v-if="filteredCandidateMemories.length" class="space-y-3">
                <article
                  v-for="memory in filteredCandidateMemories"
                  :key="memory.id"
                  class="rounded-[22px] border border-slate-200 bg-white px-4 py-4 transition hover:border-slate-300"
                  :class="selectedMemoryId === memory.id ? 'ring-2 ring-blue-200' : ''"
                >
                  <div class="flex items-start justify-between gap-3">
                    <div class="min-w-0">
                      <div class="text-sm font-medium leading-6 text-slate-900">{{ memory.content }}</div>
                    </div>
                    <span class="shrink-0 self-start whitespace-nowrap rounded-full bg-amber-50 px-3 py-1 text-xs text-amber-700">待确认</span>
                  </div>

                  <div class="mt-4 flex flex-wrap items-center justify-between gap-3">
                    <div class="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>{{ categoryLabel(memory.category) }}</span>
                      <span>{{ sourceTypeLabel(memory.source_type) }}</span>
                      <span>重要度 {{ memory.importance ?? 1 }}</span>
                    </div>
                    <div class="ml-auto flex flex-wrap items-center justify-end gap-2">
                      <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="toggleSourceTrace(memory.id)">
                        来源与回溯
                      </button>
                      <button class="rounded-full bg-slate-900 px-3 py-1.5 text-xs font-medium text-white" @click="confirmMemory(memory.id)">
                        确认并启用
                      </button>
                      <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="selectMemory(memory.id)">
                        编辑
                      </button>
                      <button class="rounded-full border border-rose-200 px-3 py-1.5 text-xs text-rose-600" @click="removeMemory(memory.id)">
                        删除
                      </button>
                    </div>
                  </div>

                  <div v-if="isSourceTraceOpen(memory.id)" class="mt-4 rounded-[20px] border border-slate-200/70 bg-slate-50 px-4 py-4">
                    <MemorySourceTrace :snapshot="memorySourceOf(memory.source_ref)" :category-label="categoryLabel" />
                  </div>
                </article>
              </div>
              <div v-else class="rounded-[22px] bg-slate-50 px-4 py-5 text-sm text-slate-500">当前没有匹配的候选记忆。</div>
            </div>
          </section>

          <section class="surface-panel-soft overflow-hidden rounded-[28px] border border-slate-200/70">
            <button
              type="button"
              class="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
              @click="sections.formal = !sections.formal"
            >
              <div>
                <div class="text-base font-semibold text-slate-900">正式记忆</div>
                <div class="mt-1 text-sm text-slate-500">已确认，可根据启用状态和重要度参与召回。</div>
              </div>
              <span class="rounded-full bg-emerald-50 px-3 py-1 text-xs text-emerald-700">{{ filteredFormalMemories.length }} 条</span>
            </button>

            <div v-if="sections.formal" class="border-t border-slate-200/70 px-5 py-5">
              <div v-if="filteredFormalMemories.length" class="space-y-3">
                <article
                  v-for="memory in filteredFormalMemories"
                  :key="memory.id"
                  class="rounded-[22px] border border-slate-200 bg-white px-4 py-4 transition hover:border-slate-300"
                  :class="selectedMemoryId === memory.id ? 'ring-2 ring-blue-200' : ''"
                >
                  <div class="flex items-start justify-between gap-3">
                    <div class="min-w-0">
                      <div class="text-sm font-medium leading-6 text-slate-900">{{ memory.content }}</div>
                    </div>
                    <span
                      class="shrink-0 self-start whitespace-nowrap rounded-full px-3 py-1 text-xs"
                      :class="memory.enabled ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'"
                    >
                      {{ memory.enabled ? '已启用' : '已停用' }}
                    </span>
                  </div>

                  <div class="mt-4 flex flex-wrap items-center justify-between gap-3">
                    <div class="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>{{ categoryLabel(memory.category) }}</span>
                      <span>{{ sourceTypeLabel(memory.source_type) }}</span>
                      <span>重要度 {{ memory.importance ?? 1 }}</span>
                      <span>使用 {{ memory.use_count ?? 0 }}</span>
                      <span v-if="memory.pinned" class="text-blue-600">已置顶</span>
                    </div>
                    <div class="ml-auto flex flex-wrap items-center justify-end gap-2">
                      <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="toggleSourceTrace(memory.id)">
                        来源与回溯
                      </button>
                      <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="selectMemory(memory.id)">
                        编辑
                      </button>
                      <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="toggleEnabled(memory)">
                        {{ memory.enabled ? '停用' : '启用' }}
                      </button>
                      <button class="rounded-full border border-slate-200 px-3 py-1.5 text-xs text-slate-600" @click="togglePinned(memory)">
                        {{ memory.pinned ? '取消置顶' : '置顶' }}
                      </button>
                      <button class="rounded-full border border-rose-200 px-3 py-1.5 text-xs text-rose-600" @click="removeMemory(memory.id)">
                        删除
                      </button>
                    </div>
                  </div>

                  <div v-if="isSourceTraceOpen(memory.id)" class="mt-4 rounded-[20px] border border-slate-200/70 bg-slate-50 px-4 py-4">
                    <MemorySourceTrace :snapshot="memorySourceOf(memory.source_ref)" :category-label="categoryLabel" />
                  </div>
                </article>
              </div>
              <div v-else class="rounded-[22px] bg-slate-50 px-4 py-5 text-sm text-slate-500">当前没有匹配的正式记忆。</div>
            </div>
          </section>
        </div>

        <div class="space-y-5">
          <form class="surface-panel-soft rounded-[28px] p-5" @submit.prevent="submitMemoryForm">
            <div class="flex items-center justify-between gap-3">
              <div class="text-base font-semibold text-slate-900">{{ selectedMemory ? '编辑记忆' : '新建记忆' }}</div>
              <button
                v-if="selectedMemory"
                type="button"
                class="text-xs text-slate-400 transition hover:text-slate-700"
                @click="resetEditor"
              >
                取消编辑
              </button>
            </div>

            <div class="mt-4 space-y-4">
              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">记忆内容</span>
                <textarea
                  v-model="editor.content"
                  rows="5"
                  class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                  placeholder="输入一条希望系统长期记住的信息"
                ></textarea>
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">记忆分类</span>
                <select v-model="editor.category" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
                  <option v-for="option in categoryOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
                </select>
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">记忆来源</span>
                <select v-model="editor.source_type" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
                  <option value="manual">手动填写</option>
                  <option value="chat_round">系统提炼</option>
                  <option value="history_message">历史消息</option>
                  <option value="llm_extracted">LLM 手动提炼</option>
                </select>
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">重要度</span>
                <input
                  v-model.number="editor.importance"
                  type="number"
                  min="1"
                  max="5"
                  class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                  placeholder="1-5"
                />
              </label>

              <label class="block space-y-2">
                <span class="text-sm font-medium text-slate-700">来源引用</span>
                <input
                  v-model="editor.source_ref"
                  class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
                  placeholder="来源 message_id（可选）"
                />
              </label>

              <div class="space-y-3">
                <label class="block rounded-[20px] border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                  <div class="font-medium text-slate-800">立即启用</div>
                  <input v-model="editor.enabled" type="checkbox" class="mt-3 size-4 accent-blue-600" />
                </label>
                <label class="block rounded-[20px] border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                  <div class="font-medium text-slate-800">置顶优先</div>
                  <input v-model="editor.pinned" type="checkbox" class="mt-3 size-4 accent-blue-600" />
                </label>
              </div>

              <button class="w-full rounded-full bg-slate-900 px-5 py-3 text-sm font-medium text-white">
                {{ selectedMemory ? '保存修改' : '创建记忆' }}
              </button>
            </div>
          </form>
        </div>
      </section>
    </div>

    <template #aside>
      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">分类建议</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>长期事实：稳定背景信息</div>
          <div>偏好设定：回答风格与输出习惯</div>
          <div>任务上下文：当前正在推进的任务</div>
          <div>阶段结论：已经形成的重要判断</div>
        </div>
      </div>

      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">当前统计</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>候选：{{ candidateMemories.length }}</div>
          <div>正式：{{ formalMemories.length }}</div>
          <div>启用：{{ enabledConfirmedMemories.length }}</div>
          <div>置顶：{{ pinnedMemories.length }}</div>
        </div>
      </div>
    </template>
  </PersonalizedSubpageLayout>
</template>

<script setup lang="ts">
import { computed, defineComponent, h, reactive, ref } from 'vue'
import PersonalizedSubpageLayout from '@/components/personalized/PersonalizedSubpageLayout.vue'
import { listPersonalizedMemories, type PersonalizedMemory } from '@/api/personalized-rag'
import {
  confirmPersonalizedMemory,
  createPersonalizedMemory,
  deletePersonalizedMemory,
  listPersonalizedConversationMessages,
  listPersonalizedConversations,
  togglePersonalizedMemory,
  updatePersonalizedMemory,
  type PersonalizedConversationMessage,
  type PersonalizedMemoryDraftItem,
  type PersonalizedMemoryItem,
} from '@/api/personalized-admin'
import { usePersonalizedDraftStore } from '@/stores/personalized-draft'
import { usePersonalizedRagChatStore } from '@/stores/chat/personalized-rag-chat'

type MemoryCategory = 'fact' | 'preference' | 'plan' | 'conclusion'

interface MemorySourceSnapshot {
  conversationId: string
  conversationName?: string
  message: PersonalizedConversationMessage
  memories: PersonalizedMemoryItem[]
}

const MemorySourceTrace = defineComponent({
  name: 'MemorySourceTrace',
  props: {
    snapshot: {
      type: Object as () => MemorySourceSnapshot | null,
      default: null,
    },
    categoryLabel: {
      type: Function as unknown as () => (value?: string) => string,
      required: true,
    },
  },
  setup(props) {
    return () =>
      props.snapshot
        ? h('div', { class: 'space-y-4 text-sm text-slate-600' }, [
            h('div', [
              h('div', { class: 'text-xs font-semibold uppercase tracking-[0.18em] text-slate-400' }, '来源会话'),
              h(
                'div',
                { class: 'mt-2 text-sm font-medium text-slate-900' },
                props.snapshot.conversationName || props.snapshot.conversationId,
              ),
              h('div', { class: 'mt-1 text-xs text-slate-400' }, props.snapshot.message.create_time || '-'),
            ]),
            h('div', [
              h('div', { class: 'text-xs font-semibold uppercase tracking-[0.18em] text-slate-400' }, '用户提问'),
              h('div', { class: 'mt-2 whitespace-pre-wrap leading-6 text-slate-700' }, props.snapshot.message.query || '-'),
            ]),
            h('div', [
              h('div', { class: 'text-xs font-semibold uppercase tracking-[0.18em] text-slate-400' }, '系统回答'),
              h(
                'div',
                { class: 'mt-2 whitespace-pre-wrap leading-6 text-slate-700' },
                props.snapshot.message.response || '-',
              ),
            ]),
            props.snapshot.memories.length
              ? h('div', [
                  h('div', { class: 'text-xs font-semibold uppercase tracking-[0.18em] text-slate-400' }, '同轮关联记忆'),
                  h(
                    'div',
                    { class: 'mt-2 space-y-2' },
                    props.snapshot.memories.map((memory) =>
                      h('div', { key: memory.id, class: 'rounded-[18px] bg-white px-3 py-3 text-sm text-slate-600' }, [
                        h('div', { class: 'font-medium text-slate-900' }, props.categoryLabel(memory.category)),
                        h('div', { class: 'mt-1' }, memory.content),
                      ]),
                    ),
                  ),
                ])
              : null,
          ])
        : h('div', { class: 'text-sm text-slate-500' }, '这条记忆当前没有可回溯的来源消息。')
  },
})

const categoryOptions: Array<{ value: MemoryCategory; label: string }> = [
  { value: 'fact', label: '长期事实' },
  { value: 'preference', label: '偏好设定' },
  { value: 'plan', label: '任务上下文' },
  { value: 'conclusion', label: '阶段结论' },
]

const categoryLabelMap: Record<string, string> = {
  fact: '长期事实',
  preference: '偏好设定',
  context: '任务上下文',
  plan: '任务上下文',
  conclusion: '阶段结论',
}

const sourceTypeLabelMap: Record<string, string> = {
  manual: '手动填写',
  chat_round: '系统提炼',
  history_message: '历史消息',
  llm_extracted: 'LLM 手动提炼',
}

const draftStore = usePersonalizedDraftStore()
const chatStore = usePersonalizedRagChatStore()
const error = ref('')
const memories = ref<PersonalizedMemoryItem[]>([])
const selectedMemoryId = ref('')
const sourceMessageIndex = ref<Record<string, MemorySourceSnapshot>>({})
const sourceTraceOpen = ref<Record<string, boolean>>({})
const sections = reactive({
  candidate: true,
  formal: true,
})

const filters = reactive({
  keyword: '',
  category: '',
  status: '',
  sourceType: '',
})

const editor = reactive({
  content: '',
  category: 'fact',
  source_type: 'manual',
  source_ref: '',
  importance: 3,
  confirmed: false,
  enabled: true,
  pinned: false,
  use_count: 0,
})

const normalizeMemory = (item: PersonalizedMemory): PersonalizedMemoryItem => ({
  id: item.id,
  content: item.content || '',
  category: item.category === 'context' ? 'plan' : item.category || 'fact',
  source_type: item.source_type || 'manual',
  source_ref: item.source_ref || '',
  importance: item.importance ?? 3,
  confirmed: item.confirmed ?? false,
  enabled: item.enabled ?? true,
  pinned: item.pinned ?? false,
  use_count: item.use_count ?? 0,
  created_at: item.created_at,
  updated_at: item.updated_at,
})

const categoryLabel = (value?: string) => categoryLabelMap[value || ''] || value || '未分类'
const sourceTypeLabel = (value?: string) => sourceTypeLabelMap[value || ''] || value || '未知来源'

const applyFilters = (list: PersonalizedMemoryItem[]) => {
  const keyword = filters.keyword.trim().toLowerCase()
  return list.filter((item) => {
    const keywordMatch =
      !keyword ||
      `${item.content} ${item.source_ref || ''} ${item.updated_at || ''}`.toLowerCase().includes(keyword)
    const categoryMatch = !filters.category || item.category === filters.category
    const sourceMatch = !filters.sourceType || item.source_type === filters.sourceType
    const statusMatch =
      !filters.status ||
      (filters.status === 'candidate' && !item.confirmed) ||
      (filters.status === 'confirmed' && !!item.confirmed) ||
      (filters.status === 'enabled' && !!item.enabled) ||
      (filters.status === 'disabled' && !item.enabled)
    return keywordMatch && categoryMatch && sourceMatch && statusMatch
  })
}

const candidateMemories = computed(() => memories.value.filter((item) => !item.confirmed))
const formalMemories = computed(() => memories.value.filter((item) => item.confirmed))
const enabledConfirmedMemories = computed(() => formalMemories.value.filter((item) => item.enabled))
const pinnedMemories = computed(() => memories.value.filter((item) => item.pinned))
const filteredCandidateMemories = computed(() => applyFilters(candidateMemories.value))
const filteredFormalMemories = computed(() => applyFilters(formalMemories.value))
const selectedMemory = computed(() => memories.value.find((item) => item.id === selectedMemoryId.value) ?? null)

const memorySourceOf = (sourceRef?: string) => {
  if (!sourceRef) return null
  return sourceMessageIndex.value[sourceRef] ?? null
}

const isSourceTraceOpen = (memoryId: string) => sourceTraceOpen.value[memoryId] ?? false

const toggleSourceTrace = (memoryId: string) => {
  sourceTraceOpen.value[memoryId] = !(sourceTraceOpen.value[memoryId] ?? false)
}

const fillEditor = (memory?: PersonalizedMemoryItem | null) => {
  editor.content = memory?.content || ''
  editor.category = (memory?.category as string) || 'fact'
  editor.source_type = memory?.source_type || 'manual'
  editor.source_ref = memory?.source_ref || ''
  editor.importance = memory?.importance ?? 3
  editor.confirmed = memory?.confirmed ?? false
  editor.enabled = memory?.enabled ?? true
  editor.pinned = memory?.pinned ?? false
  editor.use_count = memory?.use_count ?? 0
}

const resetEditor = () => {
  selectedMemoryId.value = ''
  fillEditor(null)
}

const selectMemory = (memoryId: string) => {
  selectedMemoryId.value = memoryId
  fillEditor(selectedMemory.value)
}

const loadSourceIndex = async (memoryList: PersonalizedMemoryItem[]) => {
  const refs = [...new Set(memoryList.map((item) => item.source_ref).filter(Boolean))]
  if (!refs.length) {
    sourceMessageIndex.value = {}
    return
  }

  const memoryMap = new Map<string, PersonalizedMemoryItem[]>()
  memoryList.forEach((memory) => {
    if (!memory.source_ref) return
    const current = memoryMap.get(memory.source_ref) || []
    current.push(memory)
    memoryMap.set(memory.source_ref, current)
  })

  const conversations = await listPersonalizedConversations()
  const entries = await Promise.all(
    conversations.map(async (conversation) => {
      const messages = await listPersonalizedConversationMessages(conversation.id)
      return { conversation, messages }
    }),
  )

  const nextIndex: Record<string, MemorySourceSnapshot> = {}
  entries.forEach(({ conversation, messages }) => {
    messages.forEach((message) => {
      if (!refs.includes(message.id)) return
      nextIndex[message.id] = {
        conversationId: conversation.id,
        conversationName: conversation.name,
        message,
        memories: memoryMap.get(message.id) || [],
      }
    })
  })

  sourceMessageIndex.value = nextIndex
}

const loadMemories = async () => {
  error.value = ''
  try {
    const rawMemories = await listPersonalizedMemories()
    const normalized = rawMemories.map(normalizeMemory)
    memories.value = normalized
    await loadSourceIndex(normalized)
    if (selectedMemoryId.value) {
      const current = memories.value.find((item) => item.id === selectedMemoryId.value)
      if (current) {
        fillEditor(current)
      } else {
        resetEditor()
      }
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '记忆列表加载失败。'
  }
}

const submitMemoryForm = async () => {
  error.value = ''
  try {
    if (selectedMemoryId.value) {
      await updatePersonalizedMemory(selectedMemoryId.value, { ...editor })
    } else {
      await createPersonalizedMemory({ ...editor })
    }
    resetEditor()
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '记忆保存失败。'
  }
}

const confirmMemory = async (memoryId: string) => {
  try {
    await confirmPersonalizedMemory(memoryId)
    await updatePersonalizedMemory(memoryId, { enabled: true })
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '记忆确认失败。'
  }
}

const toggleEnabled = async (memory: PersonalizedMemoryItem) => {
  try {
    await togglePersonalizedMemory(memory.id, !memory.enabled)
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '记忆状态更新失败。'
  }
}

const togglePinned = async (memory: PersonalizedMemoryItem) => {
  try {
    await updatePersonalizedMemory(memory.id, { pinned: !memory.pinned })
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '置顶状态更新失败。'
  }
}

const removeMemory = async (memoryId: string) => {
  const confirmed = window.confirm('确定删除这条记忆吗？')
  if (!confirmed) return
  try {
    await deletePersonalizedMemory(memoryId)
    if (selectedMemoryId.value === memoryId) {
      resetEditor()
    }
    delete sourceTraceOpen.value[memoryId]
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '记忆删除失败。'
  }
}

const resetFilters = () => {
  filters.keyword = ''
  filters.category = ''
  filters.status = ''
  filters.sourceType = ''
}

const toMemoryPayload = (draft: PersonalizedMemoryDraftItem) => ({
  content: (draft.content || '').trim(),
  category: draft.category === 'context' ? 'plan' : draft.category || 'fact',
  source_type: draft.source_type || 'llm_extracted',
  source_ref: draft.source_ref || draftStore.sourceMessageContext?.messageId || '',
  importance: draft.importance ?? 2,
  confirmed: false,
  enabled: draft.enabled ?? true,
  pinned: draft.pinned ?? false,
  use_count: 0,
})

const savePendingDraft = async (index: number) => {
  const draft = draftStore.pendingExtractedMemories[index]
  if (!draft) return
  const payload = toMemoryPayload(draft)
  if (!payload.content) {
    error.value = '记忆内容不能为空。'
    return
  }
  try {
    await createPersonalizedMemory(payload)
    draftStore.removePendingDraft(index)
    if (!draftStore.pendingExtractedMemories.length) {
      draftStore.clearPendingExtraction()
    }
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '保存提炼草稿失败。'
  }
}

const saveAllPendingDrafts = async () => {
  const drafts = [...draftStore.pendingExtractedMemories]
  if (!drafts.length) return
  try {
    for (const draft of drafts) {
      const payload = toMemoryPayload(draft)
      if (!payload.content) continue
      await createPersonalizedMemory(payload)
    }
    draftStore.clearPendingExtraction()
    await Promise.all([loadMemories(), chatStore.ensureContextLoaded(true)])
  } catch (err) {
    error.value = err instanceof Error ? err.message : '批量保存提炼草稿失败。'
  }
}

const removePendingDraft = (index: number) => {
  draftStore.removePendingDraft(index)
  if (!draftStore.pendingExtractedMemories.length) {
    draftStore.clearPendingExtraction()
  }
}

const discardPendingDrafts = () => {
  draftStore.clearPendingExtraction()
}

void loadMemories()
</script>
