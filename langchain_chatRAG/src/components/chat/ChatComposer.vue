<template>
  <div class="rounded-[30px] border border-slate-200/80 bg-white/95 px-4 pb-3 pt-3 shadow-[0_18px_60px_rgba(148,163,184,0.14)]">
    <textarea
      ref="textareaRef"
      :value="modelValue"
      rows="1"
      class="max-h-[180px] min-h-[2.5rem] w-full resize-none overflow-hidden border-0 bg-transparent px-2 py-2 text-[15px] leading-6 text-slate-800 outline-none transition-[height] duration-200 ease-out placeholder:text-slate-400"
      :placeholder="dynamicPlaceholder"
      @input="handleInput"
      @keydown="handleKeydown"
    ></textarea>

    <div v-if="fileName" class="mt-3 flex items-center gap-3 rounded-[22px] bg-slate-50 px-3 py-3">
      <div class="flex size-14 items-center justify-center rounded-2xl bg-white text-slate-500">
        <Paperclip class="size-5" />
      </div>

      <div class="min-w-0 flex-1">
        <div class="truncate text-sm font-medium text-slate-800">{{ fileName }}</div>
        <div class="mt-1 text-xs text-slate-500">该文件会转成临时知识库检索问答，而不是直接作为裸附件发送。</div>
      </div>

      <button
        type="button"
        class="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-600 transition hover:text-slate-900"
        @click="$emit('clear-file')"
      >
        移除
      </button>
    </div>

    <div v-if="imagePreviewUrl" class="mt-3 flex items-center gap-3 rounded-[22px] bg-slate-50 px-3 py-3">
      <img :src="imagePreviewUrl" class="size-14 rounded-2xl object-cover" alt="selected image" />
      <div class="min-w-0 flex-1">
        <div class="truncate text-sm font-medium text-slate-800">{{ imageName || '已选择图片' }}</div>
        <div class="mt-1 text-xs text-slate-500">该图片会跟随本次提问一起发送。</div>
      </div>
      <button
        type="button"
        class="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-600 transition hover:text-slate-900"
        @click="$emit('clear-image')"
      >
        移除
      </button>
    </div>

    <div class="mt-4 flex flex-wrap items-center justify-between gap-1.5 border-t border-slate-100 pt-1">
      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="inline-flex size-8 items-center justify-center rounded-2xl bg-transparent text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="fileDisabled"
          @click="fileInputRef?.click()"
        >
          <Paperclip class="size-4" />
        </button>

        <button
          type="button"
          class="inline-flex size-8 items-center justify-center rounded-2xl bg-transparent text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="imageDisabled"
          @click="imageInputRef?.click()"
        >
          <ImagePlus class="size-4" />
        </button>

        <input
          ref="fileInputRef"
          class="hidden"
          type="file"
          accept=".pdf,.doc,.docx,.txt,.md,.csv,.xlsx"
          @change="handleSelectFile"
        />

        <input
          ref="imageInputRef"
          class="hidden"
          type="file"
          accept="image/*"
          @change="handleSelectImage"
        />

        <button
          type="button"
          class="inline-flex items-center gap-2 rounded-full bg-transparent text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
          @click="$emit('open-model-config')"
        >
          <Bot class="size-4" />
          <span>{{ displayModelName }}</span>
        </button>
      </div>

      <button
        type="button"
        class="inline-flex size-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-blue-500 to-indigo-500 text-white shadow-[0_18px_35px_rgba(79,70,229,0.28)] transition hover:translate-y-[-1px] disabled:cursor-not-allowed disabled:opacity-45"
        :disabled="disabled"
        @click="$emit('submit')"
      >
        <LoaderCircle v-if="loading" class="size-5 animate-spin" />
        <SendHorizontal v-else class="size-5" />
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Bot, ImagePlus, LoaderCircle, Paperclip, SendHorizontal } from 'lucide-vue-next'
import { computed, nextTick, ref, watch } from 'vue'

const props = defineProps<{
  modelName: string
  modelValue: string
  loading: boolean
  disabled: boolean
  imagePreviewUrl?: string
  imageName?: string
  imageDisabled?: boolean
  fileName?: string
  fileDisabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
  submit: []
  'open-model-config': []
  'select-image': [file: File]
  'clear-image': []
  'select-file': [file: File]
  'clear-file': []
}>()

const fileInputRef = ref<HTMLInputElement | null>(null)
const imageInputRef = ref<HTMLInputElement | null>(null)
const textareaRef = ref<HTMLTextAreaElement | null>(null)

const displayModelName = computed(() => {
  const name = props.modelName || '模型配置'
  return name.split(/[:：]/)[0]
})

const dynamicPlaceholder = computed(() => {
  if (props.loading) return '正在生成回答…'
  if (props.imagePreviewUrl) return '已添加图片，可以继续输入问题…'
  if (props.fileName) return '已添加文件，可以继续输入问题…'
  return '输入问题，Enter 发送，Shift+Enter 换行'
})

const resizeTextarea = async () => {
  await nextTick()
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 180)}px`
}

const handleInput = (event: Event) => {
  const value = (event.target as HTMLTextAreaElement).value
  emit('update:modelValue', value)
  void resizeTextarea()
}

const handleKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Enter' && !event.shiftKey && !props.disabled) {
    event.preventDefault()
    emit('submit')
    setTimeout(() => {
      void resizeTextarea()
    }, 0)
  }
}

const handleSelectFile = (event: Event) => {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  emit('select-file', file)
  input.value = ''
}

const handleSelectImage = (event: Event) => {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  emit('select-image', file)
  input.value = ''
}

watch(
  () => props.modelValue,
  () => {
    void resizeTextarea()
  },
)
</script>
