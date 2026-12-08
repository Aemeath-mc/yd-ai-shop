import React, { useEffect, useState } from 'react'
import { ProductImage } from '../../Layout'
import { money } from '../../api'

export default function GoodsCard({ detail, busy, onAction }) {
  const [quantity, setQuantity] = useState(1)
  const [selection, setSelection] = useState({})
  useEffect(() => {
    const values = {}
    for (const part of (detail.selected?.spec || '').split('/')) {
      const separator = part.indexOf(':')
      if (separator >= 0) values[part.slice(0, separator).trim()] = part.slice(separator + 1).trim()
    }
    setSelection(values)
  }, [detail.goods_id, detail.detail_ref])
  useEffect(() => setQuantity(1), [detail.goods_id])
  const select = (attribute, value) => {
    const next = { ...selection, [attribute]: value }
    setSelection(next)
    if (detail.specs.every(spec => next[spec.name])) {
      const spec = detail.specs.map(attribute => `${attribute.name}:${next[attribute.name]}`).join(' / ')
      onAction({ type: 'detail', goods_id: detail.goods_id, spec })
    }
  }
  const current = detail.selected
  const ready = current && current.stock >= quantity && quantity >= 1 && Number.isInteger(quantity)
  const selectedItem = { goods_id: detail.goods_id, spec: current?.spec || '', quantity, detail_ref: detail.detail_ref }
  return <article className="guide-goods-card">
    <div className="guide-goods-heading"><ProductImage src={detail.cover_url} alt={detail.name}/><div><h3>{detail.name}</h3><p>{detail.subtitle}</p><strong className="guide-price">{current ? money(current.price) : '请选择规格'}</strong></div></div>
    {detail.specs.map(attribute => <div className="guide-spec" key={attribute.name}><span>{attribute.name}</span><div>{attribute.values.map(value => <button type="button" key={value} disabled={busy} className={selection[attribute.name] === value ? 'selected' : ''} aria-pressed={selection[attribute.name] === value} onClick={() => select(attribute.name, value)}>{value}</button>)}</div></div>)}
    {!detail.specs.length && current && <p className="guide-muted">{current.spec || '默认规格'}</p>}
    <div className="guide-quantity"><label>数量 <input aria-label="购买数量" type="number" min="1" max={Math.min(999, current?.stock || 999)} value={quantity} disabled={busy} onChange={event => setQuantity(Number(event.target.value))}/></label><span>{current ? `库存 ${current.stock}` : '选好规格后查询库存'}</span></div>
    <div className="guide-card-actions"><button disabled={busy || !ready} onClick={() => onAction({ type: 'add_to_cart', ...selectedItem })}>加入购物车</button><button className="primary" disabled={busy || !ready} onClick={() => onAction({ type: 'prepare_checkout', source: 'direct', items: [selectedItem] })}>立即购买</button></div>
    {current?.stock === 0 && <p className="guide-error">该规格暂时缺货，请选择其他规格。</p>}
  </article>
}
