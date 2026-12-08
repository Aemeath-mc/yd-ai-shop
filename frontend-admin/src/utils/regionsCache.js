import { CACHE_TTL_7_DAYS, getCache, setCache } from './cache'

const REGIONS_CACHE_KEY = 'yd_admin_regions'

function flattenRows(nodes, acc = []) {
  for (const node of nodes || []) {
    acc.push({
      id: node.id,
      name: node.name,
      level: node.level,
      parent_id: node.parent_id ?? null,
      adcode: node.adcode ?? null,
      sort: node.sort ?? 0,
      is_enabled: node.is_enabled,
    })
    if (node.children?.length) flattenRows(node.children, acc)
  }
  return acc
}

function toRow(record) {
  return {
    id: record.id,
    name: record.name,
    level: record.level,
    parent_id: record.parent_id ?? null,
    adcode: record.adcode ?? null,
    sort: record.sort ?? 0,
    is_enabled: record.is_enabled,
  }
}

function syncDescendantLevels(rows, parentId, parentLevel) {
  for (const row of rows) {
    if (row.parent_id === parentId) {
      row.level = parentLevel + 1
      syncDescendantLevels(rows, row.id, row.level)
    }
  }
}

export function buildRegionTree(rows) {
  const byId = Object.fromEntries(rows.map((row) => [row.id, row]))
  const items = {}
  for (const row of rows) {
    const parent = row.parent_id == null ? null : byId[row.parent_id]
    items[row.id] = {
      ...row,
      parent_name: parent?.name ?? null,
      children: undefined,
    }
  }

  const roots = []
  const sorted = [...rows].sort((a, b) => a.sort - b.sort || a.id - b.id)
  for (const row of sorted) {
    const item = items[row.id]
    if (row.parent_id == null) {
      roots.push(item)
    } else if (items[row.parent_id]) {
      const parent = items[row.parent_id]
      parent.children = parent.children || []
      parent.children.push(item)
    } else {
      roots.push(item)
    }
  }
  return roots
}

export function filterRegionTree(nodes, keyword) {
  const kw = (keyword || '').trim()
  if (!kw) return nodes || []
  const walk = (list) => {
    const result = []
    for (const node of list || []) {
      const children = walk(node.children)
      if (node.name?.includes(kw) || children.length) {
        result.push({
          ...node,
          children: children.length ? children : undefined,
        })
      }
    }
    return result
  }
  return walk(nodes)
}

export function getRegionsCache() {
  const data = getCache(REGIONS_CACHE_KEY)
  return Array.isArray(data?.items) ? data.items : null
}

export function setRegionsCache(items) {
  setCache(REGIONS_CACHE_KEY, { items }, CACHE_TTL_7_DAYS)
}

export function upsertRegionCache(record, fallback) {
  const current = getRegionsCache() || fallback
  if (!current) return null
  const rows = flattenRows(current)
  const nextRow = toRow(record)
  const idx = rows.findIndex((row) => row.id === nextRow.id)
  if (idx >= 0) rows[idx] = nextRow
  else rows.push(nextRow)
  syncDescendantLevels(rows, nextRow.id, nextRow.level)
  const next = buildRegionTree(rows)
  setRegionsCache(next)
  return next
}

export function removeRegionCache(id, fallback) {
  const current = getRegionsCache() || fallback
  if (!current) return null
  const next = buildRegionTree(flattenRows(current).filter((row) => row.id !== id))
  setRegionsCache(next)
  return next
}

