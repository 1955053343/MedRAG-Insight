import { apiBaseUrl } from './client'
import { streamSseJson } from '@/adapters/stream/sse'

export interface ChatCompletionRequest {
  messages: Array<Record<string, unknown>>
  model: string
  stream: boolean
  temperature?: number
  max_tokens?: number
  extra_body?: Record<string, unknown>
  tools?: string[]
  tool_choice?: string
}

export const streamChatCompletion = async (
  path: '/v1/chat/completions' | '/chat/chat/completions',
  body: ChatCompletionRequest,
  options: {
    signal?: AbortSignal
    onMessage: (chunk: unknown) => void
  },
) => {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(body),
    signal: options.signal,
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(errorText || `HTTP ${response.status}`)
  }

  await streamSseJson(response, options.onMessage)
}

interface UploadedOpenAIFile {
  id: string
}

export const uploadOpenAIFile = async (file: File) => {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('purpose', 'assistants')

  const response = await fetch(`${apiBaseUrl}/v1/files`, {
    method: 'POST',
    body: formData,
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(errorText || `HTTP ${response.status}`)
  }

  return response.json() as Promise<UploadedOpenAIFile>
}

export const getOpenAIFileContentUrl = (fileId: string) => {
  return `${apiBaseUrl}/v1/files/${fileId}/content`
}
