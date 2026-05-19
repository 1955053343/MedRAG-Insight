<template>
  <PersonalizedSubpageLayout
    badge="History"
    title="个性化历史"
    description="这里只展示已经凝练成记忆来源的对话记录，用于回溯“系统为什么记住这件事”。消息到记忆的手动提炼入口先保留到后续版本。"
    aside-title="历史说明"
    :error="error"
  >
    <div class="space-y-6">
      <section class="grid gap-4 md:grid-cols-[minmax(0,1fr)_14rem_14rem]">
        <input
          v-model="keyword"
          class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          placeholder="搜索会话标题、消息内容或记忆内容"
        />
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">来源会话</div>
          <div class="mt-3 text-3xl font-semibold text-slate-950">{{ filteredConversations.length }}</div>
        </article>
        <article class="surface-panel-soft rounded-[24px] px-5 py-5">
          <div class="text-xs uppercase tracking-[0.18em] text-slate-400">来源记忆数</div>
          <div class="mt-3 text-3xl font-semibold text-blue-600">{{ sourceLinkedMemories.length }}</div>
        </article>
      </section>

      <section class="grid gap-6 xl:grid-cols-[18rem_minmax(0,1fr)]">
        <aside class="surface-panel-soft rounded-[28px] p-4">
          <div class="flex items-center justify-between gap-3">
            <div class="text-base font-semibold text-slate-900">来源会话</div>
            <button class="text-xs text-slate-400 transition hover:text-slate-700" @click="loadSourceHistory">刷新</button>
          </div>

          <div class="mt-4 space-y-2">
            <button
              v-for="conversation in filteredConversations"
              :key="conversation.id"
              type="button"
              class="w-full rounded-[18px] px-3 py-3 text-left transition"
              :class="selectedConversationId === conversation.id ? 'bg-blue-50 text-blue-700' : 'bg-white text-slate-700 hover:bg-slate-50'"
              @click="selectedConversationId = conversation.id"
            >
              <div class="truncate text-sm font-medium">{{ conversation.name || conversation.id }}</div>
              <div class="mt-1 text-xs text-slate-400">{{ conversation.memoryCount }} 条记忆来源消息</div>
            </button>
          </div>
        </aside>

        <div class="surface-panel-soft rounded-[28px] p-5">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div class="text-base font-semibold text-slate-900">记忆来源消息</div>
              <p class="mt-1 text-sm text-slate-500">仅保留那些已经对应到正式或候选记忆的历史问答。</p>
            </div>

            <button
              v-if="selectedConversation"
              class="rounded-full border border-slate-200 px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
              @click="jumpToPersonalizedChat"
            >
              回到个性化主聊天
            </button>
          </div>

          <div v-if="!selectedConversation" class="mt-5 rounded-[22px] bg-slate-50 px-5 py-6 text-sm text-slate-500">
            当前没有匹配的来源会话。
          </div>

          <div v-else class="mt-5 space-y-4">
            <article
              v-for="message in selectedConversation.messages"
              :key="message.id"
              class="rounded-[24px] border border-slate-200 bg-white px-5 py-5"
            >
              <div class="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div class="text-sm font-medium text-slate-900">{{ selectedConversation.name || selectedConversation.id }}</div>
                  <div class="mt-1 text-xs text-slate-400">{{ message.create_time || '-' }}</div>
                </div>
                <div class="flex flex-wrap gap-2">
                  <span
                    v-for="memory in message.memories"
                    :key="memory.id"
                    class="rounded-full px-3 py-1 text-xs"
                    :class="memory.confirmed ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'"
                  >
                    {{ memory.confirmed ? '正式记忆' : '候选记忆' }}
                  </span>
                </div>
              </div>

              <div class="mt-4 grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                <div class="rounded-[20px] bg-slate-50 px-4 py-4">
                  <div class="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">用户提问</div>
                  <div class="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-700">{{ message.query || '-' }}</div>
                </div>
                <div class="rounded-[20px] bg-slate-50 px-4 py-4">
                  <div class="text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">系统回答</div>
                  <div class="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-700">{{ message.response || '-' }}</div>
                </div>
              </div>

              <div class="mt-4 rounded-[20px] border border-slate-200/70 bg-white px-4 py-4">
                <div class="text-sm font-medium text-slate-900">从这条消息提炼出的记忆</div>
                <div class="mt-3 space-y-3">
                  <div v-for="memory in message.memories" :key="memory.id" class="rounded-[18px] bg-slate-50 px-4 py-4">
                    <div class="flex flex-wrap items-center gap-2 text-xs text-slate-400">
                      <span>{{ categoryLabel(memory.category) }}</span>
                      <span>{{ sourceTypeLabel(memory.source_type) }}</span>
                      <span>重要度 {{ memory.importance ?? 1 }}</span>
                    </div>
                    <div class="mt-2 text-sm leading-6 text-slate-700">{{ memory.content }}</div>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </div>
      </section>
    </div>

    <template #aside>
      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">当前页定位</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>只看“已经变成记忆来源”的历史消息</div>
          <div>强调系统可回溯性，而不是全部会话堆积</div>
          <div>手动提炼记忆入口后续再补</div>
        </div>
      </div>
    </template>
  </PersonalizedSubpageLayout>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import PersonalizedSubpageLayout from '@/components/personalized/PersonalizedSubpageLayout.vue'
import { listPersonalizedMemories } from '@/api/personalized-rag'
import {
  listPersonalizedConversationMessages,
  listPersonalizedConversations,
  type PersonalizedConversation,
  type PersonalizedConversationMessage,
  type PersonalizedMemoryItem,
} from '@/api/personalized-admin'

interface SourceConversation extends PersonalizedConversation {
  memoryCount: number
  messages: Array<PersonalizedConversationMessage & { memories: PersonalizedMemoryItem[] }>
}

const router = useRouter()
const error = ref('')
const keyword = ref('')
const selectedConversationId = ref('')
const sourceConversations = ref<SourceConversation[]>([])

const categoryLabelMap: Record<string, string> = {
  fact: '长期事实',
  preference: '偏好设定',
  context: '任务上下文',
  conclusion: '阶段结论',
  plan: '任务上下文',
}

const sourceTypeLabelMap: Record<string, string> = {
  manual: '手动填写',
  chat_round: '系统提炼',
  history_message: '历史消息',
}

const categoryLabel = (value?: string) => categoryLabelMap[value || ''] || value || '未分类'
const sourceTypeLabel = (value?: string) => sourceTypeLabelMap[value || ''] || value || '未知来源'

const sourceLinkedMemories = computed(() =>
  sourceConversations.value.flatMap((conversation) => conversation.messages.flatMap((message) => message.memories)),
)

const filteredConversations = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  if (!query) return sourceConversations.value
  return sourceConversations.value.filter((conversation) => {
    const title = `${conversation.name || ''} ${conversation.id}`.toLowerCase()
    const hitTitle = title.includes(query)
    const hitMessage = conversation.messages.some((message) =>
      `${message.query || ''} ${message.response || ''} ${message.memories.map((item) => item.content).join(' ')}`
        .toLowerCase()
        .includes(query),
    )
    return hitTitle || hitMessage
  })
})

const selectedConversation = computed(
  () => filteredConversations.value.find((item) => item.id === selectedConversationId.value) ?? null,
)

const loadSourceHistory = async () => {
  error.value = ''
  try {
    const [conversations, memories] = await Promise.all([
      listPersonalizedConversations(),
      listPersonalizedMemories(),
    ])

    const memoryMap = new Map<string, PersonalizedMemoryItem[]>()
    memories.forEach((memory) => {
      if (!memory.source_ref) return
      const current = memoryMap.get(memory.source_ref) || []
      current.push(memory as PersonalizedMemoryItem)
      memoryMap.set(memory.source_ref, current)
    })

    const conversationDetails = await Promise.all(
      conversations.map(async (conversation) => {
        const messages = await listPersonalizedConversationMessages(conversation.id)
        const sourceMessages = messages
          .map((message) => ({
            ...message,
            memories: memoryMap.get(message.id) || [],
          }))
          .filter((message) => message.memories.length > 0)

        return {
          ...conversation,
          memoryCount: sourceMessages.length,
          messages: sourceMessages,
        } as SourceConversation
      }),
    )

    sourceConversations.value = conversationDetails.filter((item) => item.messages.length > 0)
    if (!selectedConversationId.value && sourceConversations.value.length) {
      selectedConversationId.value = sourceConversations.value[0].id
    }
    if (
      selectedConversationId.value &&
      !sourceConversations.value.some((item) => item.id === selectedConversationId.value)
    ) {
      selectedConversationId.value = sourceConversations.value[0]?.id || ''
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : '个性化历史加载失败。'
  }
}

const jumpToPersonalizedChat = async () => {
  await router.push('/personalized-rag')
}

void loadSourceHistory()
</script>
