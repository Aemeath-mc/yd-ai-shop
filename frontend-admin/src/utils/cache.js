export const CACHE_TTL_7_DAYS = 7 * 24 * 60 * 60 * 1000

export function getCache(key) {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || typeof parsed.expireAt !== 'number') {
      localStorage.removeItem(key)
      return null
    }
    if (Date.now() > parsed.expireAt) {
      localStorage.removeItem(key)
      return null
    }
    return parsed.data
  } catch {
    localStorage.removeItem(key)
    return null
  }
}

export function setCache(key, data, ttl = CACHE_TTL_7_DAYS) {
  try {
    localStorage.setItem(key, JSON.stringify({ data, expireAt: Date.now() + ttl }))
  } catch {
    // 配额不足或隐私模式时忽略，页面仍可走内存数据
  }
}

