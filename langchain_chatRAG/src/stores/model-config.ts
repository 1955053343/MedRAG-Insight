import { defineStore } from 'pinia'
import { listAvailableModels } from '@/api/models'

export interface ModelConfigState {
  provider: string
  model: string
  reasoningEffort: string
  temperature: number
  maxTokens: number
  systemPrompt: string
}

export const useModelConfigStore = defineStore('model-config', {
  state: () => ({
    open: false,
    availableModels: [] as Array<{ id: string; platformName?: string }>,
    config: {
      provider: 'OpenAI Compatible',
      model: 'qwen2.5:7b-instruct',
      reasoningEffort: '高',
      temperature: 0.7,
      maxTokens: 4096,
      systemPrompt: '你是一个严谨、直接、偏工程化的智能助手。',
    } satisfies ModelConfigState,
  }),
  actions: {
    setOpen(value: boolean) {
      this.open = value
    },
    updateConfig(payload: Partial<ModelConfigState>) {
      this.config = { ...this.config, ...payload }
    },
    async ensureAvailableModels() {
      const models = await listAvailableModels()
      this.availableModels = models.map((item) => ({
        id: item.id,
        platformName: item.platform_name,
      }))

      if (!this.availableModels.length) {
        return
      }

      const exists = this.availableModels.some((item) => item.id === this.config.model)
      if (!exists) {
        this.config.model = this.availableModels[0].id
        this.config.provider = this.availableModels[0].platformName || this.config.provider
        return
      }

      const selected = this.availableModels.find((item) => item.id === this.config.model)
      if (selected?.platformName) {
        this.config.provider = selected.platformName
      }
    },
  },
})
