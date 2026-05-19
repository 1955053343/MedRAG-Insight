<template>
  <section class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_19rem]">
    <div class="space-y-6">
      <div>
        <div class="inline-flex rounded-full bg-[var(--color-brand-soft)] px-3 py-1 text-xs font-medium text-blue-700">
          Personalized Subpage
        </div>
        <h2 class="mt-4 text-3xl font-semibold tracking-tight text-slate-950">{{ title }}</h2>
        <p class="mt-3 max-w-2xl text-base leading-7 text-slate-500">{{ description }}</p>
      </div>

      <div class="grid gap-4 md:grid-cols-2">
        <div
          v-for="card in cards"
          :key="card.title"
          class="surface-panel-soft rounded-[28px] p-5"
        >
          <div class="text-sm font-medium text-slate-900">{{ card.title }}</div>
          <p class="mt-3 text-sm leading-6 text-slate-500">{{ card.description }}</p>
        </div>
      </div>
    </div>

    <aside class="surface-panel-soft rounded-[28px] p-5">
      <div class="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">模块定位</div>
      <p class="mt-3 text-sm leading-6 text-slate-500">
        当前模块先把路由和布局稳定下来，真正的接口联调、列表交互和表单状态会在后续模块逐步替换。
      </p>
    </aside>
  </section>
</template>

<script setup lang="ts">
interface PlaceholderCard {
  title: string
  description: string
}

defineProps<{
  title: string
  description: string
  cards: PlaceholderCard[]
}>()
</script>
