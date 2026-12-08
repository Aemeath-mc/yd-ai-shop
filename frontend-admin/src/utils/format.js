import dayjs from 'dayjs'

export function formatMoney(value) {
  const num = Number(value ?? 0)
  if (Number.isNaN(num)) return '¥0.00'
  return `¥${num.toFixed(2)}`
}

export function formatTime(value) {
  if (!value) return '—'
  return dayjs(value).format('YYYY-MM-DD HH:mm:ss')
}

export function collectTreeKeys(nodes, keys = []) {
  ;(nodes || []).forEach((node) => {
    if (node.children?.length) {
      keys.push(node.id)
      collectTreeKeys(node.children, keys)
    }
  })
  return keys
}

export function normalizeTree(nodes) {
  return (nodes || []).map((node) => {
    const children = node.children?.length ? normalizeTree(node.children) : undefined
    return { ...node, children }
  })
}

export function toCategoryOptions(items) {
  return (items || []).map((item) => ({
    value: item.id,
    label: item.name,
    children: item.children?.length ? toCategoryOptions(item.children) : undefined,
  }))
}

export function findCategoryPath(items, id, path = []) {
  for (const item of items || []) {
    const next = [...path, item.id]
    if (item.id === id) return next
    const found = findCategoryPath(item.children, id, next)
    if (found) return found
  }
  return null
}

export function flattenRegions(items, disabledId) {
  const walk = (nodes, disabled = false) =>
    (nodes || []).map((node) => {
      const isDisabled = disabled || node.id === disabledId
      return {
        value: node.id,
        title: node.name,
        disabled: isDisabled,
        children: node.children?.length ? walk(node.children, isDisabled) : undefined,
      }
    })
  return walk(items)
}

export function buildSkuSpec(specs) {
  const valid = (specs || []).filter((spec) => spec?.name && spec?.values?.length)
  if (!valid.length) return []
  const lists = valid.map((spec) => spec.values.map((value) => `${spec.name}:${value}`))
  const combos = lists.reduce((acc, list) => {
    if (!acc.length) return list.map((item) => [item])
    return acc.flatMap((prev) => list.map((item) => [...prev, item]))
  }, [])
  return combos.map((parts) => parts.join(' / '))
}

export function mergeSkus(specs, existing = []) {
  const keys = buildSkuSpec(specs)
  if (!keys.length) return existing
  const map = Object.fromEntries((existing || []).map((sku) => [sku.spec, sku]))
  return keys.map((spec) => ({
    spec,
    price: map[spec]?.price ?? 0,
    original_price: map[spec]?.original_price ?? null,
    stock: map[spec]?.stock ?? 0,
  }))
}

