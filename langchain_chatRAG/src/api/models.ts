import { apiFetch, ensureJsonResponse } from './client'

export interface ConfiguredModelOption {
  id: string
  platform_name?: string
}

interface ConfiguredPlatformEntry {
  platform_name: string
  models: string[]
}

interface ListConfiguredModelsResponse {
  data: ConfiguredPlatformEntry[]
}

export const listAvailableModels = async () => {
  const response = await apiFetch('/server/model_options')
  const payload = await ensureJsonResponse<ListConfiguredModelsResponse>(response)

  return (payload.data ?? []).flatMap((platform) =>
    platform.models.map((model) => ({
      id: model,
      platform_name: platform.platform_name,
    })),
  ) as ConfiguredModelOption[]
}
