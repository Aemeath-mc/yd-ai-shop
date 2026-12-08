import React, { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api, errText, money, refreshCart, refreshUser } from '../api'
import { Empty, MemberPage, Notice, ProductImage } from '../Layout'
import { trackEvent } from '../tracking'

export function Cart() {
  const navigate = useNavigate()
  const [items, setItems] = useState([])
  const [selected, setSelected] = useState([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  useEffect(() => { api.get('/cart').then(({ data }) => { setItems(data.items); setSelected(data.items.map((item) => item.id)) }).catch((error) => setMessage(errText(error))).finally(() => setLoading(false)) }, [])
  const change = async (item, quantity) => {
    if (busy) return
    setBusy(true); setMessage('')
    try {
      if (quantity === null) { await api.post(`/cart/${item.id}/delete`); setItems((current) => current.filter((row) => row.id !== item.id)); setSelected((current) => current.filter((value) => value !== item.id)) }
      else { const { data } = await api.post(`/cart/${item.id}/update`, { quantity }); setItems((current) => current.map((row) => row.id === item.id ? data : row)) }
      refreshCart()
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const toggle = (id) => setSelected((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current, id])
  const chosen = items.filter((item) => selected.includes(item.id))
  const valid = chosen.length > 0 && chosen.every((item) => item.quantity <= item.stock)
  const total = chosen.reduce((amount, item) => amount + Math.round(Number(item.price) * 100) * item.quantity, 0) / 100
  return <div className="wrap cart-page"><h1>我的购物车</h1><Notice>{message}</Notice>{loading ? <Empty>购物车加载中…</Empty> : <><div className="cart-heading"><label><input type="checkbox" aria-label="全选商品" checked={items.length > 0 && selected.length === items.length} onChange={(event) => setSelected(event.target.checked ? items.map((item) => item.id) : [])}/> 全选</label><span>商品信息</span><span>单价 / 数量 / 小计</span></div>{items.map((item) => <div className="cart-row" key={item.id}><input type="checkbox" aria-label={`选择${item.name}`} checked={selected.includes(item.id)} onChange={() => toggle(item.id)}/><Link to={`/goods/${item.goods_id}`}><ProductImage src={item.cover_url} alt={item.name}/></Link><div className="item-description"><Link to={`/goods/${item.goods_id}`}>{item.name}</Link><small>{item.spec}</small>{item.quantity > item.stock && <small className="error">库存不足，请调整数量</small>}</div><strong>{money(item.price)}</strong><div className="stepper"><button aria-label={`减少${item.name}数量`} disabled={busy || item.quantity <= 1} onClick={() => change(item, item.quantity - 1)}>−</button><span>{item.quantity}</span><button aria-label={`增加${item.name}数量`} disabled={busy || item.quantity >= item.stock} onClick={() => change(item, item.quantity + 1)}>+</button></div><b>{money(Number(item.price) * item.quantity)}</b><button className="text-button" disabled={busy} onClick={() => change(item, null)}>删除</button></div>)}{!items.length && <Empty>购物车还是空的，<Link to="/goods">去逛逛吧</Link></Empty>}<div className="cart-total">已选 {chosen.reduce((sum, item) => sum + item.quantity, 0)} 件　合计 <b>{money(total)}</b><button className="primary" disabled={busy || !valid} onClick={() => navigate(`/checkout?cart_ids=${selected.join(',')}`)}>去结算</button></div></>}</div>
}
export function Checkout() {
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const [addresses, setAddresses] = useState([])
  const [items, setItems] = useState([])
  const [selected, setSelected] = useState(null)
  const [payment, setPayment] = useState('balance')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const submitted = useRef(false)
  const tracked = useRef(false)
  useEffect(() => {
    if (!loading && items.length && !tracked.current) { tracked.current = true; trackEvent('checkout_view') }
  }, [loading, items])
  const idString = params.get('cart_ids')
  useEffect(() => {
    let current = true
    setLoading(true)
    Promise.all([api.get('/addresses'), api.get('/cart')]).then(([address, cart]) => {
      if (!current) return
      setAddresses(address.data); setSelected(address.data.find((item) => item.is_default)?.id || address.data[0]?.id)
      const ids = idString?.split(',').map(Number)
      const chosen = ids ? cart.data.items.filter((item) => ids.includes(item.id)) : cart.data.items
      if (ids && (chosen.length !== new Set(ids).size || ids.some((id) => !Number.isInteger(id) || id <= 0))) { setMessage('结算商品已发生变化，请返回购物车重新选择'); setItems([]) }
      else setItems(chosen)
    }).catch((error) => { if (current) setMessage(errText(error)) }).finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [idString])
  const total = items.reduce((amount, item) => amount + Math.round(Number(item.price) * 100) * item.quantity, 0) / 100
  const submit = async () => {
    if (busy || submitted.current) return
    if (!selected) { setMessage('请先添加并选择收货地址'); return }
    if (!items.length) return
    submitted.current = true; setBusy(true); setMessage('')
    let order
    try {
      const { data } = await api.post('/orders', { address_id: selected, cart_ids: items.map((item) => item.id), payment_method: payment })
      order = data; refreshCart(); refreshUser()
      if (payment === 'alipay') {
        const pay = await api.post(`/orders/${data.id}/pay/alipay`)
        window.location.href = pay.data.pay_url
      } else navigate(`/user/orders/${data.id}`)
    } catch (error) {
      if (order) navigate(`/user/orders/${order.id}`)
      else { submitted.current = false; setMessage(errText(error)) }
    } finally { setBusy(false) }
  }
  const addressUrl = `/user/addresses?return=${encodeURIComponent(location.pathname + location.search)}`
  return <div className="wrap checkout"><h1>确认订单</h1><Notice>{message}</Notice>{loading ? <Empty>订单信息加载中…</Empty> : <><section className="panel"><div className="section-heading"><h2>收货地址</h2><Link to={addressUrl}>管理 / 新增地址 ›</Link></div>{addresses.map((address) => <label className={`address ${selected === address.id ? 'selected' : ''}`} key={address.id}><input type="radio" name="address" checked={selected === address.id} onChange={() => setSelected(address.id)}/><b>{address.receiver_name}　{address.phone}</b>{address.is_default && <em>默认地址</em>}<span>{address.full_address}</span></label>)}{!addresses.length && <Empty>暂无收货地址，<Link to={addressUrl}>点击添加</Link></Empty>}</section><section className="panel"><h2>商品清单</h2>{items.map((item) => <div className="checkout-item" key={item.id}><ProductImage src={item.cover_url} alt={item.name}/><span className="item-description">{item.name}<small>{item.spec} × {item.quantity}</small></span><b>{money(Number(item.price) * item.quantity)}</b></div>)}{!items.length && <Empty>暂无可结算商品，<Link to="/cart">返回购物车</Link></Empty>}<div className="amount">应付金额：<strong>{money(total)}</strong></div></section><section className="panel payment"><h2>支付方式</h2>{[['balance','余额支付'],['alipay','支付宝（沙箱）']].map(([key, label]) => <label className={payment === key ? 'selected' : ''} key={key}><input type="radio" name="payment" checked={payment === key} onChange={() => setPayment(key)}/>{label}</label>)}<button className="primary submit" disabled={busy || !selected || !items.length} onClick={submit}>{busy ? '提交中…' : '提交订单并支付'}</button></section></>}</div>
}
const emptyAddress = { receiver_name: '', phone: '', province_id: '', city_id: '', district_id: '', detail: '', is_default: false }
const addressPayload = (address) => ({ receiver_name: address.receiver_name, phone: address.phone, province_id: Number(address.province_id), city_id: Number(address.city_id), district_id: address.district_id ? Number(address.district_id) : null, detail: address.detail, is_default: address.is_default })
export function Addresses() {
  const [params] = useSearchParams()
  const [items, setItems] = useState([])
  const [form, setForm] = useState({ ...emptyAddress })
  const [editing, setEditing] = useState(null)
  const [regions, setRegions] = useState({ provinces: [], cities: [], districts: [] })
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const formRef = useRef(null)
  const load = () => api.get('/addresses').then(({ data }) => setItems(data))
  useEffect(() => { Promise.all([load(), api.get('/regions').then(({ data }) => setRegions((old) => ({ ...old, provinces: data })))]).catch((error) => setMessage(errText(error))) }, [])
  const choose = async (key, value) => {
    setForm((current) => ({ ...current, [key]: value, ...(key === 'province_id' ? { city_id: '', district_id: '' } : { district_id: '' }) }))
    setRegions((current) => ({ ...current, ...(key === 'province_id' ? { cities: [], districts: [] } : { districts: [] }) }))
    if (!value) return
    setBusy(true)
    try { const { data } = await api.get('/regions', { params: { parent_id: value } }); setRegions((current) => ({ ...current, [key === 'province_id' ? 'cities' : 'districts']: data })) }
    catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const reset = () => { setEditing(null); setForm({ ...emptyAddress }); setRegions((current) => ({ ...current, cities: [], districts: [] })) }
  const edit = async (address) => {
    setBusy(true); setMessage('')
    try {
      const [cities, districts] = await Promise.all([api.get(`/regions?parent_id=${address.province_id}`), api.get(`/regions?parent_id=${address.city_id}`)])
      setRegions((current) => ({ ...current, cities: cities.data, districts: districts.data })); setForm({ ...address }); setEditing(address.id)
      formRef.current.scrollIntoView({ behavior: 'smooth' })
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const submit = async (event) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setMessage('')
    try { await api.post(editing ? `/addresses/${editing}/update` : '/addresses', addressPayload(form)); await load(); reset(); setMessage('地址已保存') }
    catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const change = async (address, remove = false) => {
    if (busy || (remove && !window.confirm('确定删除这个收货地址？'))) return
    setBusy(true); setMessage('')
    try {
      if (remove) await api.post(`/addresses/${address.id}/delete`)
      else await api.post(`/addresses/${address.id}/update`, { ...addressPayload(address), is_default: true })
      await load(); if (editing === address.id) reset()
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const returnTo = params.get('return')
  return <MemberPage title="收货地址"><Notice success={message === '地址已保存'}>{message}</Notice>{returnTo?.startsWith('/checkout') && <Link className="button back-link" to={returnTo}>返回确认订单 ›</Link>}{items.map((address) => <div className="address-card" key={address.id}><div><b>{address.receiver_name}　{address.phone}</b>{address.is_default && <em>默认地址</em>}<p>{address.full_address}</p></div><div className="address-actions"><button disabled={busy} onClick={() => edit(address)}>编辑</button>{!address.is_default && <button disabled={busy} onClick={() => change(address)}>设为默认</button>}<button disabled={busy} onClick={() => change(address, true)}>删除</button></div></div>)}{!items.length && <Empty>暂无收货地址，请在下方添加</Empty>}<form ref={formRef} className="panel address-form" onSubmit={submit}><h2>{editing ? '编辑收货地址' : '新增收货地址'}</h2><div className="form-columns"><label className="form-field"><span>收货人</span><input required maxLength={50} placeholder="收货人姓名" value={form.receiver_name} onChange={(event) => setForm({ ...form, receiver_name: event.target.value })}/></label><label className="form-field"><span>手机号</span><input required type="tel" pattern="1[3-9][0-9]{9}" maxLength={11} placeholder="11 位手机号" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })}/></label></div><div className="region-select"><label>省份<select aria-label="省份" required disabled={busy} value={form.province_id} onChange={(event) => choose('province_id', event.target.value)}><option value="">请选择省份</option>{regions.provinces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>城市<select aria-label="城市" required disabled={busy || !form.province_id} value={form.city_id} onChange={(event) => choose('city_id', event.target.value)}><option value="">请选择城市</option>{regions.cities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>区县<select aria-label="区县" disabled={busy || !form.city_id} value={form.district_id || ''} onChange={(event) => setForm({ ...form, district_id: event.target.value })}><option value="">区县（可选）</option>{regions.districts.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label></div><label className="form-field"><span>详细地址</span><input required maxLength={255} placeholder="街道、门牌号等" value={form.detail} onChange={(event) => setForm({ ...form, detail: event.target.value })}/></label><label className="default-checkbox"><input type="checkbox" checked={form.is_default} onChange={(event) => setForm({ ...form, is_default: event.target.checked })}/> 设为默认收货地址</label><div className="form-actions"><button className="primary" disabled={busy}>{busy ? '请稍候…' : '保存地址'}</button>{editing && <button type="button" onClick={reset}>取消编辑</button>}</div></form></MemberPage>
}
