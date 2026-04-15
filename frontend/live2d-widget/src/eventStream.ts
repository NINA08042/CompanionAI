import type { SessionEventEnvelope } from './types'


export async function consumeEventStream(
  response: Response,
  onEvent: (event: SessionEventEnvelope) => void,
) {
  if (!response.body) {
    throw new Error('The event stream did not include a response body.')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const parseChunk = (chunk: string) => {
    const lines = chunk.split('\n')
    const dataLines = lines.filter((line) => line.startsWith('data:'))
    if (dataLines.length === 0) {
      return
    }
    const data = dataLines.map((line) => line.slice(5).trimStart()).join('\n')
    if (!data) {
      return
    }
    onEvent(JSON.parse(data) as SessionEventEnvelope)
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) {
      break
    }
    buffer += decoder.decode(value, { stream: true })
    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() || ''
    chunks.forEach((chunk) => parseChunk(chunk))
  }

  if (buffer.trim()) {
    parseChunk(buffer)
  }
}
