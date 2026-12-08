import { getToken } from './utils/auth'

export async function supportEvents(signal, onEvent, cursor = 0) {
  const response = await fetch(`/api/admin/support/events?after_event_id=${cursor}`, {
    headers: { Authorization: `Bearer ${getToken()}` }, signal,
  })
  if (!response.ok) throw new Error('客服连接中断，请检查登录和权限')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (!signal.aborted) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary
      while ((boundary = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const data = block.split('\n').filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n')
        if (data) onEvent(JSON.parse(data))
      }
    }
  } finally { await reader.cancel().catch(() => {}); reader.releaseLock() }
}
