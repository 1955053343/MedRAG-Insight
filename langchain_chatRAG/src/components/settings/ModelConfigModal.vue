<template>
  <Teleport to="body">
    <div
      v-if="modelConfigStore.open"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/24 p-4 backdrop-blur-sm"
      @click.self="modelConfigStore.setOpen(false)"
    >
      <div class="surface-panel-strong max-h-[min(820px,88vh)] w-full max-w-2xl overflow-auto rounded-[32px] p-6">
        <div class="flex items-start justify-between gap-4">
          <div>
            <div class="text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
              Model Config
            </div>
            <h3 class="mt-2 text-2xl font-semibold text-slate-900">模型配置</h3>
            <p class="mt-2 text-sm text-slate-500">
              平台和模型会按当前后端配置项展示，和原 WebUI 的选择逻辑保持一致。
            </p>
          </div>

          <button
            type="button"
            class="inline-flex size-10 items-center justify-center rounded-2xl border border-slate-200 bg-white/80 text-slate-600 transition hover:text-slate-900"
            @click="modelConfigStore.setOpen(false)"
          >
            <X class="size-4" />
          </button>
        </div>

        <div class="mt-6 grid gap-4 sm:grid-cols-2">
          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">平台</span>
            <select
              :value="selectedProviderValue"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 outline-none"
              @change="handleProviderChange(($event.target as HTMLSelectElement).value)"
            >
              <option
                v-for="platform in providerOptions"
                :key="platform.value"
                :value="platform.value"
              >
                {{ platform.label }}
              </option>
            </select>
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">模型</span>
            <select
              :value="modelConfigStore.config.model"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 outline-none disabled:bg-slate-50 disabled:text-slate-400"
              :disabled="!modelOptions.length"
              @change="handleModelChange(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="model in modelOptions" :key="model.id" :value="model.id">
                {{ model.id }}
              </option>
            </select>
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">推理强度</span>
            <select
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 outline-none"
              :value="modelConfigStore.config.reasoningEffort"
              @change="modelConfigStore.updateConfig({ reasoningEffort: ($event.target as HTMLSelectElement).value })"
            >
              <option value="低">低</option>
              <option value="中">中</option>
              <option value="高">高</option>
            </select>
          </label>

          <label class="space-y-2">
            <span class="text-sm font-medium text-slate-700">Temperature</span>
            <input
              type="number"
              min="0"
              max="2"
              step="0.1"
              :value="modelConfigStore.config.temperature"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 outline-none"
              @input="modelConfigStore.updateConfig({ temperature: Number(($event.target as HTMLInputElement).value) })"
            />
          </label>

          <label class="space-y-2 sm:col-span-2">
            <span class="text-sm font-medium text-slate-700">System Prompt</span>
            <textarea
              rows="4"
              class="w-full rounded-[24px] border border-slate-200 bg-white px-4 py-3 outline-none"
              :value="modelConfigStore.config.systemPrompt"
              @input="modelConfigStore.updateConfig({ systemPrompt: ($event.target as HTMLTextAreaElement).value })"
            ></textarea>
          </label>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { X } from 'lucide-vue-next'
import { useModelConfigStore } from '@/stores/model-config'

interface ProviderOption {
  label: string
  value: string
}

const ALL_PROVIDER_VALUE = '__all__'
const ALL_PROVIDER_LABEL = '所有'

const modelConfigStore = useModelConfigStore()

const providerOptions = computed<ProviderOption[]>(() => {
  const platforms = [
    ...new Set(
      modelConfigStore.availableModels
        .map((item) => item.platformName)
        .filter((item): item is string => Boolean(item)),
    ),
  ]

  if (!platforms.length) {
    return [{ label: modelConfigStore.config.provider, value: modelConfigStore.config.provider }]
  }

  return [
    { label: ALL_PROVIDER_LABEL, value: ALL_PROVIDER_VALUE },
    ...platforms.map((platform) => ({ label: platform, value: platform })),
  ]
})

const selectedProviderValue = computed(() => {
  const provider = modelConfigStore.config.provider
  return providerOptions.value.some((option) => option.value === provider)
    ? provider
    : ALL_PROVIDER_VALUE
})

const modelOptions = computed(() => {
  if (!modelConfigStore.availableModels.length) {
    return modelConfigStore.config.model
      ? [{ id: modelConfigStore.config.model, platformName: modelConfigStore.config.provider }]
      : []
  }

  if (selectedProviderValue.value === ALL_PROVIDER_VALUE) {
    return modelConfigStore.availableModels
  }

  return modelConfigStore.availableModels.filter(
    (item) => item.platformName === selectedProviderValue.value,
  )
})

const syncModelForProvider = (providerValue: string) => {
  const candidates =
    providerValue === ALL_PROVIDER_VALUE
      ? modelConfigStore.availableModels
      : modelConfigStore.availableModels.filter((item) => item.platformName === providerValue)

  if (!candidates.length) {
    return
  }

  const exists = candidates.some((item) => item.id === modelConfigStore.config.model)
  if (!exists) {
    modelConfigStore.updateConfig({ model: candidates[0].id })
  }
}

const handleProviderChange = (providerValue: string) => {
  if (providerValue === ALL_PROVIDER_VALUE) {
    modelConfigStore.updateConfig({ provider: ALL_PROVIDER_VALUE })
  } else {
    modelConfigStore.updateConfig({ provider: providerValue })
  }
  syncModelForProvider(providerValue)
}

const handleModelChange = (modelId: string) => {
  const selected = modelConfigStore.availableModels.find((item) => item.id === modelId)
  modelConfigStore.updateConfig({
    model: modelId,
    ...(selectedProviderValue.value !== ALL_PROVIDER_VALUE && selected?.platformName
      ? { provider: selected.platformName }
      : {}),
  })
}

watch(
  () => modelConfigStore.open,
  (open) => {
    if (open) {
      void modelConfigStore.ensureAvailableModels()
    }
  },
  { immediate: true },
)

watch(
  modelOptions,
  (options) => {
    if (!options.length) {
      return
    }

    const exists = options.some((item) => item.id === modelConfigStore.config.model)
    if (!exists) {
      modelConfigStore.updateConfig({ model: options[0].id })
    }
  },
  { immediate: true },
)
</script>
