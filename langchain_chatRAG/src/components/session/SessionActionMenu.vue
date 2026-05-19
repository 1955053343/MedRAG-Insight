<template>
  <div ref="menuRef" class="relative">
    <button
      type="button"
      class="inline-flex size-8 items-center justify-center rounded-xl text-slate-400 transition hover:bg-white hover:text-slate-700"
      @click.stop="open = !open"
    >
      <Ellipsis class="size-4" />
    </button>

    <div
      v-if="open"
      class="absolute right-0 top-10 z-20 w-44 rounded-[20px] border border-slate-200/80 bg-white/95 p-1.5 shadow-[0_18px_45px_rgba(15,23,42,0.12)] backdrop-blur-xl"
    >
      <button
        v-for="action in actions"
        :key="action.key"
        type="button"
        class="flex w-full items-center gap-2 rounded-[14px] px-3 py-2 text-left text-sm transition hover:bg-slate-50"
        :class="action.danger ? 'text-rose-500' : 'text-slate-700'"
        @click.stop="handleClick(action.key)"
      >
        <component :is="action.icon" class="size-4" />
        <span>{{ action.label }}</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onClickOutside } from '@vueuse/core'
import { Download, Ellipsis, Eraser, PencilLine, Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'
import type { Component } from 'vue'

const emit = defineEmits<{
  rename: []
  export: []
  clear: []
  delete: []
}>()

const menuRef = ref<HTMLElement | null>(null)
const open = ref(false)

onClickOutside(menuRef, () => {
  open.value = false
})

type SessionActionKey = 'rename' | 'export' | 'clear' | 'delete'

interface ActionItem {
  key: SessionActionKey
  label: string
  icon: Component
  danger?: boolean
}

const actions: ActionItem[] = [
  { key: 'rename', label: '重命名', icon: PencilLine },
  { key: 'export', label: '导出记录', icon: Download },
  { key: 'clear', label: '清空对话', icon: Eraser },
  { key: 'delete', label: '删除', icon: Trash2, danger: true },
]

const handleClick = (key: SessionActionKey) => {
  open.value = false
  switch (key) {
    case 'rename':
      emit('rename')
      break
    case 'export':
      emit('export')
      break
    case 'clear':
      emit('clear')
      break
    case 'delete':
      emit('delete')
      break
  }
}
</script>
