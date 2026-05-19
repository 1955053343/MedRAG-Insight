<template>
  <PersonalizedSubpageLayout
    badge="Merged"
    title="工作日志已并入计划管理"
    description="工作日志不再单独维护，而是作为每条计划的执行记录统一放到计划管理页里，便于将计划、子任务和进展日志一起参与个性化召回。"
    aside-title="迁移说明"
  >
    <div class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <section class="surface-panel-soft rounded-[28px] p-6">
        <div class="max-w-3xl space-y-5">
          <div>
            <h3 class="text-lg font-semibold text-slate-900">为什么合并</h3>
            <p class="mt-2 text-sm leading-7 text-slate-500">
              个性化 RAG 的重点不是单独保存日志，而是让系统理解“当前正在做什么、做到哪一步、下一步要推进什么”。
              把工作日志合并进计划管理页后，每条计划都会同时拥有主任务、子任务和进展日志三层信息，更适合长期任务辅助场景。
            </p>
          </div>

          <div class="grid gap-4 md:grid-cols-3">
            <article class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
              <div class="text-sm font-medium text-slate-900">计划</div>
              <p class="mt-2 text-sm leading-6 text-slate-500">维护任务标题、状态、优先级、截止时间和整体目标。</p>
            </article>
            <article class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
              <div class="text-sm font-medium text-slate-900">子任务</div>
              <p class="mt-2 text-sm leading-6 text-slate-500">把长期任务拆成可执行的小步骤，便于跟踪完成度。</p>
            </article>
            <article class="rounded-[22px] border border-slate-200 bg-white px-4 py-4">
              <div class="text-sm font-medium text-slate-900">工作日志</div>
              <p class="mt-2 text-sm leading-6 text-slate-500">记录当前进展、遇到的问题和下一步计划，供问答时按需召回。</p>
            </article>
          </div>

          <div class="rounded-[24px] border border-blue-100 bg-blue-50/80 px-5 py-5 text-sm leading-7 text-blue-900">
            后续如果你在主聊天页问“我这周下一步该做什么”或“帮我总结当前阶段进展”，系统优先参考的就是这里维护的计划和日志。
          </div>

          <div class="flex flex-wrap gap-3">
            <button
              class="rounded-full bg-slate-900 px-5 py-2.5 text-sm font-medium text-white"
              @click="goToPlanPage"
            >
              前往计划管理
            </button>
            <button
              class="rounded-full border border-slate-200 px-5 py-2.5 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
              @click="goToChatPage"
            >
              回到个性化对话
            </button>
          </div>
        </div>
      </section>
    </div>

    <template #aside>
      <div class="rounded-[20px] border border-slate-200/70 bg-white/80 px-4 py-4">
        <div class="text-sm font-medium text-slate-900">迁移后建议</div>
        <div class="mt-3 space-y-2 text-sm text-slate-500">
          <div>1. 先在计划页创建主任务。</div>
          <div>2. 再补子任务，明确拆解步骤。</div>
          <div>3. 最后持续记录进展、问题和下一步计划。</div>
        </div>
      </div>
    </template>
  </PersonalizedSubpageLayout>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import PersonalizedSubpageLayout from '@/components/personalized/PersonalizedSubpageLayout.vue'

const router = useRouter()

const goToPlanPage = async () => {
  await router.push('/personalized-rag/plan')
}

const goToChatPage = async () => {
  await router.push('/personalized-rag')
}
</script>
