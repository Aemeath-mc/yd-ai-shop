let visitorId
let sessionId
let queue = []
let timer = null
let pending = null
const uuid = () => crypto.randomUUID()

function storedId(storage, key) {
  try {
    const saved = storage.getItem(key)
    if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(saved || '')) return saved
    const value = uuid()
    storage.setItem(key, value)
    return value
  } catch { return uuid() }
}

export function trackingHeaders() {
  visitorId ||= storedId(localStorage, 'yd_visit_id')
  sessionId ||= storedId(sessionStorage, 'yd_visit_session')
  return { 'X-Visitor-Id': visitorId, 'X-Visit-Session': sessionId, 'X-Page-Path': cleanPath(location.pathname) }
}

export function cleanPath(path) {
  if (/^\/goods\/\d+$/.test(path)) return '/goods/:id'
  if (/^\/(user\/)?orders\/\d+$/.test(path)) return '/user/orders/:id'
  return ['/', '/goods', '/cart', '/checkout', '/assistant', '/login', '/register', '/user/addresses', '/user/orders', '/user/wallet', '/user/favorites', '/user/profile'].includes(path) ? path : '/other'
}

function schedule(delay = 1200) {
  if (!timer && queue.length) timer = setTimeout(() => { timer = null; flushTracking() }, delay)
}

export function trackEvent(eventType, goodsId = null) {
  try {
    trackingHeaders()
    const event = { event_id: uuid(), visitor_id: visitorId, session_id: sessionId, event_type: eventType, path: cleanPath(location.pathname) }
    if (goodsId != null) event.goods_id = Number(goodsId)
    if (queue.length < 200) queue.push({ event, attempts: 0 })
    schedule()
  } catch {}
}

export function flushTracking() {
  if (pending) return pending
  if (!queue.length) return Promise.resolve()
  clearTimeout(timer); timer = null
  const batch = queue.splice(0, 40)
  pending = (async () => {
    try {
      const response = await fetch('/api/tracking/events', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ events: batch.map(item => item.event) }), keepalive: true, signal: AbortSignal.timeout(2500) })
      if (!response.ok) throw new Error('tracking unavailable')
    } catch {
      queue = [...batch.filter(item => ++item.attempts < 3), ...queue].slice(0, 200)
    } finally { pending = null; schedule(4000) }
  })()
  return pending
}
