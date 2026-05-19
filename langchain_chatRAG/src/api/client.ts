const fallbackApiBaseUrl = 'http://127.0.0.1:7861'

const normalizeBaseUrl = (value: string) => value.replace(/\/+$/, '')

export const getApiBaseUrl = () => {
  const fromEnv = import.meta.env.VITE_API_BASE_URL
  if (fromEnv) {
    return normalizeBaseUrl(fromEnv)
  }

  if (import.meta.env.DEV) {
    return ''
  }

  if (typeof window !== 'undefined' && window.location.hostname) {
    return `${window.location.protocol}//${window.location.hostname}:7861`
  }

  return fallbackApiBaseUrl
}

export const apiBaseUrl = getApiBaseUrl()

export const apiFetch = async (path: string, init?: RequestInit) => {
  const response = await fetch(`${apiBaseUrl}${path}`, init)
  return response
}

export const ensureJsonResponse = async <T>(response: Response): Promise<T> => {
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`)
  }

  return response.json() as Promise<T>
}
