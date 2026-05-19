import { apiFetch, ensureJsonResponse } from './client'

export interface McpProfile {
  timeout: number
  working_dir: string
  env_vars: Record<string, string>
  update_time: string
}

export interface McpConnection {
  id: string
  server_name: string
  args: string[]
  env: Record<string, string>
  cwd?: string | null
  transport: string
  timeout: number
  enabled: boolean
  description?: string | null
  config: Record<string, unknown>
  create_time: string
  update_time?: string | null
}

interface McpConnectionListResponse {
  connections: McpConnection[]
  total: number
}

interface McpStatusResponse {
  success: boolean
  message: string
  connection_id?: string
}

export interface McpConnectionTestResponse {
  success: boolean
  message: string
  server_name: string
  tool_names: string[]
  tool_count: number
}

export interface McpConnectionPayload {
  server_name: string
  args: string[]
  env: Record<string, string>
  cwd?: string | null
  transport: 'stdio' | 'sse'
  timeout: number
  enabled: boolean
  description?: string | null
  config: Record<string, unknown>
}

const requestJson = async <T>(path: string, init?: RequestInit) => {
  const response = await apiFetch(path, init)
  return ensureJsonResponse<T>(response)
}

export const getMcpProfile = async () => {
  return requestJson<McpProfile>('/api/v1/mcp_connections/profile')
}

export const updateMcpProfile = async (payload: Omit<McpProfile, 'update_time'>) => {
  return requestJson<McpProfile>('/api/v1/mcp_connections/profile', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const resetMcpProfile = async () => {
  return requestJson<McpStatusResponse>('/api/v1/mcp_connections/profile/reset', {
    method: 'POST',
  })
}

export const listMcpConnections = async (enabledOnly = false) => {
  return requestJson<McpConnectionListResponse>(
    `/api/v1/mcp_connections/?enabled_only=${enabledOnly}`,
  )
}

export const createMcpConnection = async (payload: McpConnectionPayload) => {
  return requestJson<McpConnection>('/api/v1/mcp_connections/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const testMcpConnection = async (payload: McpConnectionPayload) => {
  return requestJson<McpConnectionTestResponse>('/api/v1/mcp_connections/test', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const updateMcpConnection = async (
  connectionId: string,
  payload: Partial<McpConnectionPayload>,
) => {
  return requestJson<McpStatusResponse>(`/api/v1/mcp_connections/${encodeURIComponent(connectionId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export const deleteMcpConnection = async (connectionId: string) => {
  return requestJson<McpStatusResponse>(`/api/v1/mcp_connections/${encodeURIComponent(connectionId)}`, {
    method: 'DELETE',
  })
}

export const enableMcpConnection = async (connectionId: string) => {
  return requestJson<McpStatusResponse>(
    `/api/v1/mcp_connections/${encodeURIComponent(connectionId)}/enable`,
    {
      method: 'POST',
    },
  )
}

export const disableMcpConnection = async (connectionId: string) => {
  return requestJson<McpStatusResponse>(
    `/api/v1/mcp_connections/${encodeURIComponent(connectionId)}/disable`,
    {
      method: 'POST',
    },
  )
}

export const searchMcpConnections = async (keyword: string) => {
  return requestJson<McpConnectionListResponse>('/api/v1/mcp_connections/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      keyword,
      limit: 50,
    }),
  })
}
