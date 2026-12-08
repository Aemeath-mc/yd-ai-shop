import { userToken, refreshUser } from './api'
import { flushTracking, trackingHeaders } from './tracking'

export function guideIdentity(token = userToken() || 'guest') {
  let hash = 2166136261
  for (const character of token) hash = Math.imul(hash ^ character.charCodeAt(0), 16777619)
  return `yd-guide-${hash >>> 0}`
}

export async function guideRequest(path, options = {}, session = null) {
  const headers = new Headers(options.headers || {})
  if (/^\/checkouts\/[^/]+\/confirm$/.test(path) || /^\/sessions\/[^/]+\/messages$/.test(path)) {
    await flushTracking()
    Object.entries(trackingHeaders()).forEach(([key, value]) => headers.set(key, value))
  }
  if (userToken()) headers.set('Authorization', `Bearer ${userToken()}`)
  if (session?.anonymous_token) headers.set('X-Guide-Token', session.anonymous_token)
  if (options.body && typeof options.body === 'string') headers.set('Content-Type', 'application/json')
  const response = await fetch(`/api/assistant${path}`, { ...options, headers })
  if (!response.ok) {
    if (response.status === 401) {
      localStorage.removeItem('yd_user_token')
      refreshUser()
    }
    const failure = await response.json().catch(() => ({}))
    const error = new Error(typeof failure.detail === 'string' ? failure.detail : '暂时无法完成，请稍后重试')
    error.status = response.status
    throw error
  }
  return response
}

export async function readGuideStream(response, onEvent) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  let completed = false
  try {
    while (true) {
      const { value, done } = await reader.read()
      pending += decoder.decode(value || new Uint8Array(), { stream: !done }).replace(/\r\n/g, '\n')
      let boundary = pending.indexOf('\n\n')
      while (boundary >= 0) {
        const block = pending.slice(0, boundary)
        pending = pending.slice(boundary + 2)
        const data = block.split('\n').filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n')
        if (data) {
          const event = JSON.parse(data)
          if (event.type === 'done') completed = true
          onEvent(event)
        }
        boundary = pending.indexOf('\n\n')
      }
      if (done) break
    }
  } finally {
    reader.releaseLock()
  }
  if (!completed) throw new Error('连接已中断，请刷新会话查看最终处理结果')
}

export function encodeRecording(chunks, sampleRate) {
  const length = chunks.reduce((total, chunk) => total + chunk.length, 0)
  const samples = new Float32Array(length)
  let offset = 0
  for (const chunk of chunks) { samples.set(chunk, offset); offset += chunk.length }
  const frameCount = Math.min(480000, Math.floor(length * 16000 / sampleRate))
  const buffer = new ArrayBuffer(44 + frameCount * 2)
  const view = new DataView(buffer)
  const writeText = (start, text) => { for (let index = 0; index < text.length; index++) view.setUint8(start + index, text.charCodeAt(index)) }
  writeText(0, 'RIFF'); view.setUint32(4, 36 + frameCount * 2, true); writeText(8, 'WAVE')
  writeText(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true)
  view.setUint16(22, 1, true); view.setUint32(24, 16000, true); view.setUint32(28, 32000, true)
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); writeText(36, 'data'); view.setUint32(40, frameCount * 2, true)
  for (let index = 0; index < frameCount; index++) {
    const position = index * sampleRate / 16000
    const lower = Math.floor(position)
    const fraction = position - lower
    const sample = Math.max(-1, Math.min(1, samples[lower] * (1 - fraction) + (samples[Math.min(lower + 1, length - 1)] || 0) * fraction))
    view.setInt16(44 + index * 2, sample < 0 ? sample * 32768 : sample * 32767, true)
  }
  return new Blob([buffer], { type: 'audio/wav' })
}
