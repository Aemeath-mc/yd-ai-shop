import React, { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api, dateText, errText, money, refreshUser, statusLabels } from '../api'
import { Empty, MemberPage, Notice, ProductImage } from '../Layout'

function OrderItems({ items }) {
  return items.map((item) => <div className="order-item" key={item.id}><Link to={`/goods/${item.goods_id}`}><ProductImage src={item.cover_url} alt={item.name}/></Link><div className="item-description"><Link to={`/goods/${item.goods_id}`}>{item.name}</Link><small>{item.spec || '默认规格'}</small></div><span>{money(item.unit_price)} × {item.quantity}</span></div>)
}
function ReviewDialog({ order, onClose, onSaved }) {
  const dialog = useRef(null)
  const [values, setValues] = useState(Object.fromEntries(order.items.map((item) => [item.id, { rating: 5, content: '' }])))
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  useEffect(() => { dialog.current.showModal() }, [])
  useEffect(() => setMessage(''), [values])
  const submit = async (event) => {
    event.preventDefault()
    if (busy) return
    if (Object.values(values).some((value) => !value.content.trim())) { setMessage('请填写每件商品的评语'); return }
    setBusy(true); setMessage('')
    try {
      const { data } = await api.post(`/orders/${order.id}/reviews`, { items: order.items.map((item) => ({ order_item_id: item.id, ...values[item.id], content: values[item.id].content.trim() })) })
      onSaved(data); onClose()
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  return <dialog ref={dialog} className="review-dialog" aria-labelledby="review-title" onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}><form onSubmit={submit}><div className="dialog-heading"><h2 id="review-title">评价商品</h2><button type="button" aria-label="关闭评价弹窗" disabled={busy} onClick={onClose}>×</button></div><div className="dialog-body">{order.items.map((item) => <section className="review-editor" key={item.id}><div className="review-product"><ProductImage src={item.cover_url} alt={item.name}/><div><b>{item.name}</b><small>{item.spec || '默认规格'}</small></div></div><fieldset className="rating-field"><legend>{item.name}评分</legend><span>评分</span><div className="rating-stars" role="radiogroup" aria-label={`${item.name}评分`}>{[1,2,3,4,5].map((rating) => <button key={rating} type="button" role="radio" aria-checked={values[item.id].rating === rating} aria-label={`${rating}星`} className={rating <= values[item.id].rating ? 'filled' : ''} onClick={() => setValues({ ...values, [item.id]: { ...values[item.id], rating } })}>★</button>)}</div><small>{values[item.id].rating} 星</small></fieldset><label className="sr-only" htmlFor={`review-${item.id}`}>{item.name}评语（必填）</label><textarea id={`review-${item.id}`} required maxLength={1000} rows={4} placeholder="说说使用感受，分享给其他买家（必填）" value={values[item.id].content} onChange={(event) => setValues({ ...values, [item.id]: { ...values[item.id], content: event.target.value } })}/><small className="character-count">{values[item.id].content.length}/1000</small></section>)}</div><Notice>{message}</Notice><div className="dialog-actions"><button type="button" disabled={busy} onClick={onClose}>取消</button><button className="primary" disabled={busy}>{busy ? '提交中…' : '提交评价'}</button></div></form></dialog>
}
function OrderActions({ order, onChanged }) {
  const [reviewing, setReviewing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const act = async (action) => {
    if (busy) return
    if (action === 'receive' && !window.confirm('确认已收到全部商品？确认后可以评价商品。')) return
    if (action === 'cancel' && !window.confirm('确定取消该待付款订单？')) return
    setBusy(true); setMessage('')
    try {
      const { data } = await api.post(`/orders/${order.id}/${action}`)
      if (data.pay_url) { window.location.href = data.pay_url; return }
      refreshUser(); onChanged(data)
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  return <><div className="order-actions">{order.status === 'pending_payment' && <><button disabled={busy} onClick={() => act('cancel')}>取消订单</button><button disabled={busy} onClick={() => act('pay/balance')}>余额支付</button><button className="primary" disabled={busy} onClick={() => act('pay/alipay')}>支付宝支付</button></>}{order.status === 'pending_receive' && <button className="primary" disabled={busy} onClick={() => act('receive')}>确认收货</button>}{order.status === 'pending_review' && <button className="primary" onClick={() => setReviewing(true)}>评价</button>}</div><Notice>{message}</Notice>{reviewing && <ReviewDialog order={order} onClose={() => setReviewing(false)} onSaved={onChanged}/>}</>
}
export function Orders() {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') || ''
  const [items, setItems] = useState([])
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(true)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let current = true
    setLoading(true); setMessage('')
    api.get('/orders', { params: { status: status || undefined } }).then(({ data }) => { if (current) setItems(data.items) }).catch((error) => { if (current) setMessage(errText(error)) }).finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [status, revision])
  const changed = () => setRevision((value) => value + 1)
  return <MemberPage title="我的订单"><div className="tabs order-tabs" aria-label="订单状态">{[['','全部'], ...Object.entries(statusLabels)].map(([value, label]) => <button key={value} className={status === value ? 'active' : ''} onClick={() => setParams(value ? { status: value } : {})}>{label}</button>)}</div><Notice>{message}</Notice>{loading ? <Empty>订单加载中…</Empty> : <>{items.map((order) => <article className="order-card" key={order.id}><div className="order-head"><span>订单号 {order.order_no}</span><time>{dateText(order.created_at)}</time><b className={`order-status ${order.status}`}>{statusLabels[order.status] || order.status}</b></div><OrderItems items={order.items}/><div className="order-foot"><span>合计 <strong>{money(order.amount)}</strong></span><Link className="button" to={`/user/orders/${order.id}`}>查看详情</Link><OrderActions order={order} onChanged={changed}/></div></article>)}{!items.length && <Empty>暂无{statusLabels[status] || ''}订单，<Link to="/goods">去选购好物</Link></Empty>}</>}</MemberPage>
}
export function OrderDetail() {
  const { id } = useParams()
  const [order, setOrder] = useState(null)
  const [message, setMessage] = useState('')
  useEffect(() => { setOrder(null); setMessage(''); api.get(`/orders/${id}`).then(({ data }) => setOrder(data)).catch((error) => setMessage(errText(error))) }, [id])
  return <MemberPage title="订单详情"><Link className="back-link" to="/user/orders">‹ 返回我的订单</Link><Notice>{message}</Notice>{order ? <><section className="panel order-summary"><div><h2>{statusLabels[order.status]}</h2><p>订单号：{order.order_no}</p><small>创建时间：{dateText(order.created_at)}</small></div><OrderActions order={order} onChanged={setOrder}/></section><section className="panel"><h2>收货信息</h2><p>{order.receiver_name}　{order.receiver_phone}</p><p>{order.address}</p></section><section className="panel"><h2>商品清单</h2><OrderItems items={order.items}/><div className="amount">合计 <strong>{money(order.amount)}</strong></div></section><section className="panel"><h2>支付与配送</h2><p>支付方式：{order.payment_method === 'balance' ? '余额支付' : order.payment_method === 'alipay' ? '支付宝支付' : '待支付'}</p><p>支付时间：{dateText(order.paid_at)}</p><p>发货时间：{dateText(order.shipped_at)}</p><p>收货时间：{dateText(order.received_at)}</p></section></> : !message && <Empty>订单加载中…</Empty>}</MemberPage>
}
