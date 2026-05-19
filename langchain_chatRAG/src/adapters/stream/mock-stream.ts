import type { ChatStreamEvent } from './chat-events'

interface MockStreamOptions {
  content: string
  onEvent: (event: ChatStreamEvent) => void
  onDone?: () => void
}

export const runMockStream = ({ content, onEvent, onDone }: MockStreamOptions) => {
  const chunks = content.match(/.{1,18}/g) ?? [content]
  let index = 0

  const timer = window.setInterval(() => {
    const chunk = chunks[index]
    if (chunk) {
      onEvent({ type: 'answer_delta', delta: chunk })
      index += 1
      return
    }

    window.clearInterval(timer)
    onEvent({ type: 'answer_done' })
    onDone?.()
  }, 80)

  return () => window.clearInterval(timer)
}
