import type { ChatMessage } from '@/types/chat'

export const messagesToMarkdown = (title: string, messages: ChatMessage[]) => {
  const lines = [`# ${title}`, '']

  messages.forEach((message) => {
    const role = message.role === 'user' ? '用户' : message.role === 'assistant' ? '助手' : '系统'
    lines.push(`## ${role} · ${message.createdAt}`)
    lines.push('')
    lines.push(message.content || '(空)')
    lines.push('')

    if (message.citations?.length) {
      lines.push('### 引用')
      lines.push('')
      message.citations.forEach((citation) => {
        lines.push(`- **${citation.title}**：${citation.description}`)
      })
      lines.push('')
    }
  })

  return lines.join('\n')
}
