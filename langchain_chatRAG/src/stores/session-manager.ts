import { primaryNavItems } from '@/config/navigation'
import type { ChatScope } from '@/types/chat'
import type { SessionItem, SessionMap } from '@/types/session'
import { createId } from '@/utils/ids'
import { writeLocalStorage, readLocalStorage } from '@/utils/local-storage'
import { formatTime } from '@/utils/time'
import { defineStore } from 'pinia'

const SESSION_STORAGE_KEY = 'chatrag.sessions'

const routeScopeMap = new Map(
  primaryNavItems
    .filter((item) => item.to === '/chat' || item.to === '/rag' || item.to === '/personalized-rag')
    .map(
      (item) =>
        [item.to, item.to === '/chat' ? 'multi' : item.to === '/rag' ? 'rag' : 'personalized'] as const,
    ),
)

const emptySessions = (): SessionMap => ({
  multi: [],
  rag: [],
  personalized: [],
})

const emptyCollapsed = (): Record<ChatScope, boolean> => ({
  multi: true,
  rag: true,
  personalized: true,
})

const emptyActiveSessionId = (): Record<ChatScope, string> => ({
  multi: '',
  rag: '',
  personalized: '',
})

const normalizeState = (raw?: Partial<{
  collapsed: Record<ChatScope, boolean>
  sessions: SessionMap
  activeSessionId: Record<ChatScope, string>
}>) => {
  const sessions = emptySessions()
  const activeSessionId = emptyActiveSessionId()
  const collapsed = {
    ...emptyCollapsed(),
    ...(raw?.collapsed ?? {}),
  }

  for (const scope of ['multi', 'rag', 'personalized'] as ChatScope[]) {
    const scopeSessions = Array.isArray(raw?.sessions?.[scope])
      ? raw?.sessions?.[scope].filter(
          (item): item is SessionItem =>
            Boolean(item?.id) && typeof item.title === 'string' && typeof item.updatedAt === 'string',
        )
      : []

    sessions[scope] = scopeSessions
    activeSessionId[scope] =
      scopeSessions.find((item) => item.id === raw?.activeSessionId?.[scope])?.id ??
      scopeSessions[0]?.id ??
      ''
  }

  return {
    collapsed,
    sessions,
    activeSessionId,
  }
}

export const useSessionManagerStore = defineStore('session-manager', {
  state: () => normalizeState(readLocalStorage(SESSION_STORAGE_KEY, undefined)),
  getters: {
    getScopeSessions: (state) => (scope: ChatScope) => state.sessions[scope],
    getActiveSessionId: (state) => (scope: ChatScope) =>
      state.activeSessionId[scope] || state.sessions[scope][0]?.id || '',
    getActiveSession: (state) => (scope: ChatScope) =>
      state.sessions[scope].find((item) => item.id === state.activeSessionId[scope]) ?? null,
    routeToScope: () => (path: string) => routeScopeMap.get(path),
  },
  actions: {
    persist() {
      writeLocalStorage(SESSION_STORAGE_KEY, {
        collapsed: this.collapsed,
        sessions: this.sessions,
        activeSessionId: this.activeSessionId,
      })
    },
    ensureScopeSession(scope: ChatScope, title = '新建会话') {
      const activeId = this.getActiveSessionId(scope)
      if (activeId) {
        return activeId
      }

      const session: SessionItem = {
        id: createId(scope),
        title,
        updatedAt: '刚刚',
      }
      this.sessions[scope] = [session]
      this.activeSessionId[scope] = session.id
      this.persist()
      return session.id
    },
    toggleCollapsed(scope: ChatScope) {
      this.collapsed[scope] = !this.collapsed[scope]
      this.persist()
    },
    setActiveSession(scope: ChatScope, sessionId: string) {
      this.activeSessionId[scope] = sessionId
      this.touchSession(scope, sessionId)
    },
    createSession(scope: ChatScope, title = '新建会话') {
      const session: SessionItem = {
        id: createId(scope),
        title,
        updatedAt: '刚刚',
      }
      this.sessions[scope] = [session, ...this.sessions[scope]]
      this.activeSessionId[scope] = session.id
      this.persist()
      return session
    },
    renameSession(scope: ChatScope, sessionId: string, title: string) {
      const session = this.sessions[scope].find((item) => item.id === sessionId)
      if (!session) return
      session.title = title.trim() || session.title
      session.updatedAt = '刚刚'
      this.persist()
    },
    deleteSession(scope: ChatScope, sessionId: string) {
      const nextSessions = this.sessions[scope].filter((item) => item.id !== sessionId)
      this.sessions[scope] = nextSessions

      if (this.activeSessionId[scope] === sessionId) {
        this.activeSessionId[scope] = nextSessions[0]?.id ?? ''
      }

      this.persist()
      return this.activeSessionId[scope]
    },
    touchSession(scope: ChatScope, sessionId: string) {
      const session = this.sessions[scope].find((item) => item.id === sessionId)
      if (!session) return
      session.updatedAt = formatTime()
      this.sessions[scope] = [session, ...this.sessions[scope].filter((item) => item.id !== sessionId)]
      this.activeSessionId[scope] = session.id
      this.persist()
    },
  },
})
