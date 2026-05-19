<template>
  <div class="space-y-2.5">
    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="text-sm font-medium text-slate-800">检索模式</div>
      <select
        :value="mode"
        class="mt-3 w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
        @change="$emit('update:mode', ($event.target as HTMLSelectElement).value as RagMode)"
      >
        <option value="local_kb">知识库问答</option>
        <option value="temp_kb">文件对话</option>
        <option value="search_engine">搜索引擎问答</option>
      </select>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="text-sm font-medium text-slate-800">{{ currentTargetLabel }}</div>

      <template v-if="mode === 'local_kb'">
        <select
          :value="selectedKb"
          class="mt-3 w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          :disabled="loadingKnowledgeBases || !knowledgeBases.length"
          @change="$emit('update:selected-kb', ($event.target as HTMLSelectElement).value)"
        >
          <option v-for="kb in knowledgeBases" :key="kb.name" :value="kb.name">
            {{ kb.name }}
          </option>
        </select>
        <div
          v-if="selectedKbType === 'qa_separated'"
          class="mt-3 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-3 py-3"
        >
          <div class="text-sm font-medium text-emerald-800">QA 分离知识库</div>
          <div class="mt-1 text-xs leading-5 text-emerald-700">
            当前会先检索问题向量，再按 <code>question_id</code> 回填答案进入上下文。
          </div>
          <label class="mt-3 block">
            <span class="text-xs font-medium text-emerald-800">每个命中问题扩展答案数</span>
            <div class="mt-2 flex items-center overflow-hidden rounded-2xl border border-emerald-200 bg-white">
              <input
                type="number"
                min="1"
                max="20"
                :value="answersPerQuestion"
                class="w-full bg-transparent px-4 py-3 text-sm outline-none"
                @input="$emit('update:answers-per-question', Number(($event.target as HTMLInputElement).value))"
              />
              <div class="flex border-l border-emerald-200">
                <button type="button" class="px-3 py-3 text-emerald-700 transition hover:bg-emerald-50" @click="$emit('update:answers-per-question', Math.max(1, answersPerQuestion - 1))">-</button>
                <button type="button" class="border-l border-emerald-200 px-3 py-3 text-emerald-700 transition hover:bg-emerald-50" @click="$emit('update:answers-per-question', Math.min(20, answersPerQuestion + 1))">+</button>
              </div>
            </div>
          </label>
        </div>
      </template>

      <template v-else-if="mode === 'temp_kb'">
        <label
          class="mt-3 flex cursor-pointer items-center justify-between rounded-2xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-3 text-sm text-slate-600 transition hover:border-blue-300 hover:bg-blue-50/60"
        >
          <span>{{ uploadingTempDocs ? '正在上传临时文件…' : '上传文件到临时知识库' }}</span>
          <span class="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-500">选择文件</span>
          <input class="hidden" type="file" multiple @change="handleTempFileChange" />
        </label>

        <div v-if="tempFileNames.length" class="mt-3 rounded-2xl bg-slate-50 px-3 py-3 text-xs text-slate-500">
          <div class="font-medium text-slate-700">已上传文件</div>
          <div class="mt-1 leading-5">{{ tempFileNames.join('、') }}</div>
          <div v-if="tempKnowledgeId" class="mt-2 text-[11px] text-slate-400">
            临时知识库 ID：{{ tempKnowledgeId }}
          </div>
        </div>
      </template>

      <template v-else>
        <select
          :value="searchEngine"
          class="mt-3 w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          :disabled="loadingSearchEngines || !searchEngineOptions.length"
          @change="$emit('update:search-engine', ($event.target as HTMLSelectElement).value)"
        >
          <option v-for="engine in searchEngineOptions" :key="engine" :value="engine">
            {{ engine }}
          </option>
        </select>
      </template>

      <div v-if="error" class="mt-3 rounded-2xl bg-rose-50 px-3 py-3 text-sm text-rose-600">
        {{ error }}
      </div>
      <div v-else-if="mode === 'local_kb' && loadingKnowledgeBases" class="mt-3 text-xs text-slate-400">
        正在读取知识库列表…
      </div>
      <div v-else-if="mode === 'search_engine' && loadingSearchEngines" class="mt-3 text-xs text-slate-400">
        正在读取搜索引擎列表…
      </div>
    </div>

    <div class="grid grid-cols-1 gap-1">
      <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
        <div class="text-sm font-medium text-slate-800">历史对话轮数</div>
        <div class="mt-3 flex items-center overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <input
            type="number"
            min="0"
            max="20"
            :value="historyLen"
            class="w-full bg-transparent px-4 py-3 text-sm outline-none"
            @input="$emit('update:history-len', Number(($event.target as HTMLInputElement).value))"
          />
          <div class="flex border-l border-slate-200">
            <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:history-len', Math.max(0, historyLen - 1))">-</button>
            <button type="button" class="border-l border-slate-200 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:history-len', Math.min(20, historyLen + 1))">+</button>
          </div>
        </div>
      </div>

      <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
        <div class="text-sm font-medium text-slate-800">匹配知识条数</div>
        <div class="mt-3 flex items-center overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <input
            type="number"
            min="1"
            max="20"
            :value="topK"
            class="w-full bg-transparent px-4 py-3 text-sm outline-none"
            @input="$emit('update:top-k', Number(($event.target as HTMLInputElement).value))"
          />
          <div class="flex border-l border-slate-200">
            <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:top-k', Math.max(1, topK - 1))">-</button>
            <button type="button" class="border-l border-slate-200 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:top-k', Math.min(20, topK + 1))">+</button>
          </div>
        </div>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">知识匹配分数阈值</div>
          <div class="mt-1 text-xs text-slate-400">当前阈值：{{ scoreThreshold.toFixed(2) }}</div>
        </div>
      </div>
      <input
        type="range"
        min="0"
        max="2"
        step="0.01"
        :value="scoreThreshold"
        class="mt-3 w-full accent-blue-500"
        @input="$emit('update:score-threshold', Number(($event.target as HTMLInputElement).value))"
      />
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">图谱增强</div>
          <div class="mt-1 text-xs text-slate-400">在检索阶段引入图结构上下文，补充实体与关系线索。</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="enableGraph"
            @change="$emit('update:enable-graph', ($event.target as HTMLInputElement).checked)"
          />
          <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>

      <div v-if="enableGraph" class="mt-4 grid gap-4 rounded-2xl border border-blue-100 bg-blue-50/60 px-3 py-3">
        <label class="space-y-2">
          <span class="text-xs font-medium text-slate-700">图谱扩散跳数</span>
          <div class="flex items-center overflow-hidden rounded-2xl border border-blue-100 bg-white">
            <input
              type="number"
              min="1"
              max="6"
              :value="graphHops"
              class="w-full bg-transparent px-4 py-3 text-sm outline-none"
              @input="$emit('update:graph-hops', Number(($event.target as HTMLInputElement).value))"
            />
            <div class="flex border-l border-blue-100">
              <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:graph-hops', Math.max(1, graphHops - 1))">-</button>
              <button type="button" class="border-l border-blue-100 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:graph-hops', Math.min(6, graphHops + 1))">+</button>
            </div>
          </div>
        </label>

        <label class="flex items-center justify-between gap-3 rounded-2xl bg-white/80 px-3 py-3">
          <div>
            <div class="text-sm font-medium text-slate-700">图谱上下文注入 Prompt</div>
            <div class="mt-1 text-xs text-slate-400">关闭后只使用图谱辅助检索，不把图结构摘要直接写入提示词。</div>
          </div>
          <input
            type="checkbox"
            class="size-4 rounded border-slate-300"
            :checked="graphContextInPrompt"
            @change="$emit('update:graph-context-in-prompt', ($event.target as HTMLInputElement).checked)"
          />
        </label>

        <label class="space-y-2">
          <span class="text-xs font-medium text-slate-700">图谱上下文最大字符数</span>
          <div class="flex items-center overflow-hidden rounded-2xl border border-blue-100 bg-white">
            <input
              type="number"
              min="200"
              max="6000"
              :value="graphContextMaxChars"
              class="w-full bg-transparent px-4 py-3 text-sm outline-none"
              @input="$emit('update:graph-context-max-chars', Number(($event.target as HTMLInputElement).value))"
            />
            <div class="flex border-l border-blue-100">
              <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:graph-context-max-chars', Math.max(200, graphContextMaxChars - 100))">-</button>
              <button type="button" class="border-l border-blue-100 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:graph-context-max-chars', Math.min(6000, graphContextMaxChars + 100))">+</button>
            </div>
          </div>
        </label>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">重排序</div>
          <div class="mt-1 text-xs text-slate-400">对初始召回结果做二次排序，优先保留更匹配的问题片段。</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="enableRerank"
            @change="$emit('update:enable-rerank', ($event.target as HTMLInputElement).checked)"
          />
          <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>

      <div v-if="enableRerank" class="mt-4 grid gap-4 rounded-2xl border border-violet-100 bg-violet-50/60 px-3 py-3">
        <label class="space-y-2">
          <span class="text-xs font-medium text-slate-700">重排序保留条数</span>
          <div class="flex items-center overflow-hidden rounded-2xl border border-violet-100 bg-white">
            <input
              type="number"
              min="1"
              max="20"
              :value="rerankTopN"
              class="w-full bg-transparent px-4 py-3 text-sm outline-none"
              @input="$emit('update:rerank-top-n', Number(($event.target as HTMLInputElement).value))"
            />
            <div class="flex border-l border-violet-100">
              <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:rerank-top-n', Math.max(1, rerankTopN - 1))">-</button>
              <button type="button" class="border-l border-violet-100 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:rerank-top-n', Math.min(20, rerankTopN + 1))">+</button>
            </div>
          </div>
        </label>

        <label class="space-y-2">
          <span class="text-xs font-medium text-slate-700">重排序模型</span>
          <input
            :value="rerankerModel"
            class="w-full rounded-2xl border border-violet-100 bg-white px-4 py-3 text-sm outline-none"
            placeholder="留空使用后端默认 reranker"
            @input="$emit('update:reranker-model', ($event.target as HTMLInputElement).value)"
          />
        </label>

        <label class="space-y-2">
          <span class="text-xs font-medium text-slate-700">重排序输入最大长度</span>
          <div class="flex items-center overflow-hidden rounded-2xl border border-violet-100 bg-white">
            <input
              type="number"
              min="64"
              max="4096"
              :value="rerankerMaxLength"
              class="w-full bg-transparent px-4 py-3 text-sm outline-none"
              @input="$emit('update:reranker-max-length', Number(($event.target as HTMLInputElement).value))"
            />
            <div class="flex border-l border-violet-100">
              <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:reranker-max-length', Math.max(64, rerankerMaxLength - 64))">-</button>
              <button type="button" class="border-l border-violet-100 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:reranker-max-length', Math.min(4096, rerankerMaxLength + 64))">+</button>
            </div>
          </div>
        </label>

        <label class="space-y-2">
          <span class="text-xs font-medium text-slate-700">重排序文档截断长度</span>
          <div class="flex items-center overflow-hidden rounded-2xl border border-violet-100 bg-white">
            <input
              type="number"
              min="200"
              max="6000"
              :value="rerankDocMaxChars"
              class="w-full bg-transparent px-4 py-3 text-sm outline-none"
              @input="$emit('update:rerank-doc-max-chars', Number(($event.target as HTMLInputElement).value))"
            />
            <div class="flex border-l border-violet-100">
              <button type="button" class="px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:rerank-doc-max-chars', Math.max(200, rerankDocMaxChars - 100))">-</button>
              <button type="button" class="border-l border-violet-100 px-3 py-3 text-slate-500 transition hover:bg-slate-50" @click="$emit('update:rerank-doc-max-chars', Math.min(6000, rerankDocMaxChars + 100))">+</button>
            </div>
          </div>
        </label>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">自反思检索优化</div>
          <div class="mt-1 text-xs text-slate-400">通过多轮检索、评估、改写和再检索，提升最终回答质量。</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="enableReflectionRag"
            @change="$emit('update:enable-reflection-rag', ($event.target as HTMLInputElement).checked)"
          />
          <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>

      <div v-if="enableReflectionRag" class="mt-4 space-y-4 rounded-2xl border border-blue-100 bg-blue-50/60 px-3 py-3">
        <label class="block">
          <span class="text-xs font-medium text-slate-700">最大反思轮数</span>
          <select
            :value="maxReflectionRounds"
            class="mt-2 w-full rounded-2xl border border-blue-100 bg-white px-4 py-3 text-sm outline-none"
            @change="$emit('update:max-reflection-rounds', Number(($event.target as HTMLSelectElement).value))"
          >
            <option :value="1">1</option>
            <option :value="2">2</option>
            <option :value="3">3</option>
          </select>
        </label>

        <label class="block">
          <div class="flex items-center justify-between gap-3">
            <span class="text-xs font-medium text-slate-700">评分阈值</span>
            <span class="text-xs text-slate-500">{{ reflectionScoreThreshold.toFixed(2) }}</span>
          </div>
          <input
            type="range"
            min="0.5"
            max="0.95"
            step="0.05"
            :value="reflectionScoreThreshold"
            class="mt-2 w-full accent-blue-500"
            @input="$emit('update:reflection-score-threshold', Number(($event.target as HTMLInputElement).value))"
          />
        </label>

        <label class="block">
          <span class="text-xs font-medium text-slate-700">图谱上下文策略</span>
          <select
            :value="reflectionGraphContextMode"
            class="mt-2 w-full rounded-2xl border border-blue-100 bg-white px-4 py-3 text-sm outline-none"
            @change="$emit('update:reflection-graph-context-mode', ($event.target as HTMLSelectElement).value as 'off' | 'on' | 'auto')"
          >
            <option value="auto">自动判断</option>
            <option value="on">始终使用</option>
            <option value="off">关闭</option>
          </select>
        </label>

        <div class="flex items-center justify-between gap-3 rounded-2xl bg-white/80 px-3 py-3">
          <div>
            <div class="text-sm font-medium text-slate-700">显示自反思过程</div>
            <div class="mt-1 text-xs text-slate-400">在最终答案下方展示每轮检索与评分过程。</div>
          </div>
          <label class="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              class="peer sr-only"
              :checked="returnReflectionTrace"
              @change="$emit('update:return-reflection-trace', ($event.target as HTMLInputElement).checked)"
            />
            <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
            <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
          </label>
        </div>

        <div class="flex items-center justify-between gap-3 rounded-2xl bg-white/80 px-3 py-3">
          <div>
            <div class="text-sm font-medium text-slate-700">显示实时检索状态</div>
            <div class="mt-1 text-xs text-slate-400">在生成答案前展示检索中、评估中、改写中等状态。</div>
          </div>
          <label class="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              class="peer sr-only"
              :checked="showReflectionStatus"
              @change="$emit('update:show-reflection-status', ($event.target as HTMLInputElement).checked)"
            />
            <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
            <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
          </label>
        </div>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="space-y-4">
        <div class="flex items-center justify-between gap-3">
          <div>
            <div class="text-sm font-medium text-slate-800">仅返回检索结果</div>
            <div class="mt-1 text-xs text-slate-400">开启后优先直接展示召回内容，不强制生成总结回答。</div>
          </div>
          <label class="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              class="peer sr-only"
              :checked="returnDirect"
              @change="$emit('update:return-direct', ($event.target as HTMLInputElement).checked)"
            />
            <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
            <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
          </label>
        </div>

        <div class="flex items-center justify-between gap-3">
          <div>
            <div class="text-sm font-medium text-slate-800">启用证据约束</div>
            <div class="mt-1 text-xs text-slate-400">回答会附带结论与证据映射关系。</div>
          </div>
          <label class="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              class="peer sr-only"
              :checked="enforceEvidence"
              @change="$emit('update:enforce-evidence', ($event.target as HTMLInputElement).checked)"
            />
            <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
            <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
          </label>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { KnowledgeBaseOption } from '@/api/knowledge-base'

type RagMode = 'local_kb' | 'temp_kb' | 'search_engine'

const props = defineProps<{
  mode: RagMode
  selectedKb: string
  tempKnowledgeId: string
  tempFileNames: string[]
  searchEngine: string
  searchEngineOptions: string[]
  selectedKbType?: 'generic_file' | 'qa_separated'
  historyLen: number
  topK: number
  scoreThreshold: number
  enableGraph: boolean
  graphHops: number
  graphContextInPrompt: boolean
  graphContextMaxChars: number
  enableRerank: boolean
  rerankTopN: number
  rerankerModel: string
  rerankerMaxLength: number
  rerankDocMaxChars: number
  answersPerQuestion: number
  enableReflectionRag: boolean
  maxReflectionRounds: number
  reflectionScoreThreshold: number
  reflectionGraphContextMode: 'off' | 'on' | 'auto'
  returnReflectionTrace: boolean
  showReflectionStatus: boolean
  returnDirect: boolean
  enforceEvidence: boolean
  loadingKnowledgeBases: boolean
  loadingSearchEngines: boolean
  uploadingTempDocs: boolean
  knowledgeBases: KnowledgeBaseOption[]
  error: string
}>()

const emit = defineEmits<{
  'update:mode': [value: RagMode]
  'update:selected-kb': [value: string]
  'update:search-engine': [value: string]
  'update:history-len': [value: number]
  'update:top-k': [value: number]
  'update:score-threshold': [value: number]
  'update:enable-graph': [value: boolean]
  'update:graph-hops': [value: number]
  'update:graph-context-in-prompt': [value: boolean]
  'update:graph-context-max-chars': [value: number]
  'update:enable-rerank': [value: boolean]
  'update:rerank-top-n': [value: number]
  'update:reranker-model': [value: string]
  'update:reranker-max-length': [value: number]
  'update:rerank-doc-max-chars': [value: number]
  'update:answers-per-question': [value: number]
  'update:enable-reflection-rag': [value: boolean]
  'update:max-reflection-rounds': [value: number]
  'update:reflection-score-threshold': [value: number]
  'update:reflection-graph-context-mode': [value: 'off' | 'on' | 'auto']
  'update:return-reflection-trace': [value: boolean]
  'update:show-reflection-status': [value: boolean]
  'update:return-direct': [value: boolean]
  'update:enforce-evidence': [value: boolean]
  'upload-temp-files': [files: File[]]
}>()

const currentTargetLabel = computed(() => {
  if (props.mode === 'local_kb') return '知识库范围'
  if (props.mode === 'temp_kb') return '上传知识文件'
  return '搜索引擎'
})

const handleTempFileChange = (event: Event) => {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  if (files.length) {
    emit('upload-temp-files', files)
  }
  input.value = ''
}
</script>
