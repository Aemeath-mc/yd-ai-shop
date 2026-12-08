import { userToken } from './api'

export async function supportRequest(path, options = {}) {
  const headers = { Authorization: `Bearer ${userToken() || ''}`, ...options.headers }
  if (options.body) headers['Content-Type'] = 'application/json'
  const response = await fetch(`/api/support${path}`, { ...options, headers })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const error = new Error(typeof data.detail === 'string' ? data.detail : '客服连接失败，请稍后重试')
    error.status = response.status
    throw error
  }
  return response.json()
}

export async function readSupportEvents(url, token, signal, onEvent, cursor = 0) {
  const response = await fetch(`${url}${url.includes('?') ? '&' : '?'}after_event_id=${cursor}`, { headers: { Authorization: `Bearer ${token}` }, signal })
  if (!response.ok) throw new Error(response.status === 401 ? '登录已过期，请重新登录' : '会话连接中断，正在重连')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  try {
    while (!signal.aborted) {
      const { value, done } = await reader.read()
      if (done) break
      pending += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
      let boundary
      while ((boundary = pending.indexOf('\n\n')) >= 0) {
        const block = pending.slice(0, boundary)
        pending = pending.slice(boundary + 2)
        const data = block.split('\n').filter(line => line.startsWith('data:')).map(line => line.slice(5).trim()).join('\n')
        if (data) onEvent(JSON.parse(data))
      }
    }
  } finally { await reader.cancel().catch(() => {}); reader.releaseLock() }
}
