import type { ChatScope } from './chat'

export interface SessionItem {
  id: string
  title: string
  updatedAt: string
}

export type SessionMap = Record<ChatScope, SessionItem[]>
