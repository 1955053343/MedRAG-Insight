const decoder = new TextDecoder()

const parseSseEvent = (block: string) => {
  const lines = block.split(/\r?\n/)
  const dataLines = lines
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trim())

  if (!dataLines.length) {
    return null
  }

  return dataLines.join('\n')
}

export const streamSseJson = async (
  response: Response,
  onMessage: (chunk: unknown) => void,
) => {
  const reader = response.body?.getReader()
  if (!reader) {
    return
  }

  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) {
      break
    }

    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split(/\r?\n\r?\n/)
    buffer = parts.pop() ?? ''

    for (const part of parts) {
      const payload = parseSseEvent(part)
      if (!payload) {
        continue
      }

      onMessage(JSON.parse(payload))
    }
  }

  if (buffer.trim()) {
    const payload = parseSseEvent(buffer)
    if (payload) {
      onMessage(JSON.parse(payload))
    }
  }
}
