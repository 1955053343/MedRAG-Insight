export interface ToolArgumentSchema {
  title?: string
  type?: string
  description?: string
  default?: unknown
  choices?: unknown[]
  enum?: unknown[]
}

export interface ToolDefinition {
  name: string
  title: string
  description: string
  args?: Record<string, ToolArgumentSchema>
  config?: Record<string, unknown>
}

export type ToolDictionary = Record<string, ToolDefinition>
