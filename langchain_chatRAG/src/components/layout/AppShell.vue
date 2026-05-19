<template>
  <div class="relative h-screen overflow-hidden">
    <div class="pointer-events-none absolute inset-0">
      <div class="absolute left-[-8rem] top-[-6rem] h-80 w-80 rounded-full bg-blue-100/80 blur-3xl"></div>
      <div class="absolute right-[-3rem] top-12 h-[28rem] w-[28rem] rounded-full bg-sky-100/75 blur-3xl"></div>
      <div class="absolute bottom-[-8rem] left-1/3 h-80 w-80 rounded-full bg-indigo-100/45 blur-3xl"></div>
    </div>

    <div v-if="immersiveRoute" class="relative h-full p-4">
      <RouterView />
    </div>

    <div v-else class="relative flex h-screen p-4">
      <AppSidebar />

      <div class="flex min-w-0 flex-1 flex-col pl-4 lg:pl-5">
        <AppHeader />

        <main class="mt-3 min-h-0 flex-1 overflow-y-auto">
          <RouterView />
        </main>
      </div>
    </div>

    <ModelConfigModal />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppHeader from './AppHeader.vue'
import AppSidebar from './AppSidebar.vue'
import ModelConfigModal from '../settings/ModelConfigModal.vue'

const route = useRoute()

const immersiveRoute = computed(() => {
  return (
    route.path === '/chat' ||
    route.path === '/rag' ||
    route.path.startsWith('/personalized-rag')
  )
})
</script>
