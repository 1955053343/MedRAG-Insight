<template>
  <div class="space-y-2.5">
    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">Agent 模式</div>
          <div class="mt-1 text-xs text-slate-400">切换普通聊天与工具调用链路</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="useAgent"
            @change="$emit('update:use-agent', ($event.target as HTMLInputElement).checked)"
          />
          <div class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500"></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>
    </div>

    <div class="rounded-[18px] border border-slate-200/80 bg-white/90 px-4 py-3">
      <div class="flex items-center justify-between gap-3">
        <div>
          <div class="text-sm font-medium text-slate-800">MCP 注入</div>
          <div class="mt-1 text-xs text-slate-400">将已启用连接注入 Agent 上下文</div>
        </div>
        <label class="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            class="peer sr-only"
            :checked="useMcp"
            :disabled="!useAgent"
            @change="$emit('update:use-mcp', ($event.target as HTMLInputElement).checked)"
          />
          <div
            class="h-6 w-11 rounded-full bg-slate-200 transition peer-checked:bg-blue-500 peer-disabled:opacity-50"
          ></div>
          <div class="absolute left-1 top-1 size-4 rounded-full bg-white transition peer-checked:translate-x-5"></div>
        </label>
      </div>
    </div>

    <details class="group overflow-hidden rounded-[18px] border border-slate-200/80 bg-white/90" open>
      <summary class="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3">
        <div>
          <div class="text-sm font-medium text-slate-800">工具设置</div>
          <div class="mt-1 text-xs text-slate-400">
            {{ loading ? '正在读取可用工具…' : `${tools.length} 个已注册工具` }}
          </div>
        </div>
        <ChevronRight class="size-4 text-slate-400 transition group-open:rotate-90" />
      </summary>

      <div class="border-t border-slate-100 px-3 py-3">
        <div v-if="error" class="rounded-[16px] bg-rose-50 px-3 py-3 text-sm text-rose-600">
          {{ error }}
        </div>

        <div
          v-else-if="!tools.length && !loading"
          class="rounded-[16px] bg-slate-50 px-3 py-3 text-sm text-slate-500"
        >
          当前没有读取到工具。
        </div>

        <div v-else class="max-h-56 space-y-2 overflow-y-auto overflow-x-hidden pr-1">
<label
  v-for="tool in tools"
  :key="tool.name"
  class="group relative flex cursor-pointer items-center gap-3 rounded-[16px] border px-3 py-3 transition"
  @mouseenter="hoveredTool = tool"
  @mousemove="updateTooltipPosition"
  @mouseleave="hoveredTool = null"
>
  <input
    type="checkbox"
    class="size-4 shrink-0 accent-blue-600"
    :checked="selectedTools.includes(tool.name)"
    :disabled="!useAgent"
    @change="toggleTool(tool.name, ($event.target as HTMLInputElement).checked)"
  />

  <div class="min-w-0 flex-1 truncate text-sm font-medium text-slate-800">
    {{ tool.title || tool.name }}
  </div>

  <div
    class="pointer-events-none absolute left-full top-1/2 z-50 ml-3 hidden w-72 -translate-y-1/2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-xs leading-5 text-slate-500 shadow-xl group-hover:block"
  >
    {{ tool.description || '暂无工具说明' }}
  </div>
</label>
        </div>
      </div>
    </details>


  <div
  v-if="hoveredTool"
  class="fixed z-[999999] pointer-events-none w-72 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-xs leading-5 text-slate-500 shadow-2xl"
    :style="{
      left: `${tooltipX }px`,
      top: `${tooltipY }px`,
    }"
  >
    {{ hoveredTool.description || '暂无工具说明' }}
  </div>
</div>
</template>

<script setup lang="ts">
import type { ToolDefinition } from '@/types/tool'
import { ChevronRight } from 'lucide-vue-next'
import { ref } from 'vue'
const hoveredTool = ref<ToolDefinition | null>(null)
const tooltipX = ref(0)
const tooltipY = ref(0)

const updateTooltipPosition = (event: MouseEvent) => {
  tooltipX.value = event.clientX
  tooltipY.value = event.clientY
}
const props = defineProps<{
  useAgent: boolean
  useMcp: boolean
  loading: boolean
  error: string
  tools: ToolDefinition[]
  selectedTools: string[]
  attachedImagePreviewUrl?: string
}>()

const emit = defineEmits<{
  'update:use-agent': [value: boolean]
  'update:use-mcp': [value: boolean]
  'update:selected-tools': [value: string[]]
}>()

const toggleTool = (toolName: string, checked: boolean) => {
  const next = checked
    ? [...props.selectedTools, toolName]
    : props.selectedTools.filter((item) => item !== toolName)
  emit('update:selected-tools', next)
}
</script>
