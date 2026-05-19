import type { ChatScope } from '@/types/chat'

export const routeToScope = (path: string): ChatScope | null => {
  if (path === '/chat') return 'multi'
  if (path === '/rag') return 'rag'
  if (path.startsWith('/personalized-rag')) return 'personalized'
  return null
}
