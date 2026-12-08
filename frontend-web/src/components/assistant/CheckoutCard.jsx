import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { money } from '../../api'

export default function CheckoutCard({ draft, addresses, selection, busy, confirming, onAction, onConfirm }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer) }, [])
  const expired = draft && Date.parse(draft.expires_at) <= now
  const valid = draft?.status === 'ready' && !expired
  const prepare = changes => onAction({ type: 'prepare_checkout', source: selection?.source || draft?.source || 'direct', items: selection?.items || [], cart_ids: selection?.cart_ids || [], address_id: draft?.address?.id, payment_method: draft?.payment_method || 'alipay', draft_id: draft?.draft_id, ...changes })
  return <section className="guide-side-section"><h2>待确认订单</h2>
    {!draft && <p className="guide-muted">选好规格后点击「立即购买」，核对信息后再确认。</p>}
    {draft && <><div className="guide-checkout-lines">{draft.items.map(item => <div key={`${item.goods_id}:${item.spec}`}><b>{item.name}</b><small>{item.spec || '默认规格'} × {item.quantity}</small><span>{money(item.unit_price)} / 件</span></div>)}</div>
      <p className="guide-total">合计 <strong>{money(draft.amount)}</strong></p>
      <div className="guide-address-current"><b>{draft.address.receiver_name}　{draft.address.phone}</b><p>{draft.address.full_address}</p></div>
      <label className="guide-field">支付方式<select aria-label="支付方式" disabled={busy || confirming || draft.status === 'confirmed'} value={draft.payment_method} onChange={event => prepare({ payment_method: event.target.value })}><option value="alipay">支付宝沙箱</option><option value="balance">账户余额</option></select></label>
    </>}
    {(addresses.length > 0 || draft) && <label className="guide-field">收货地址<select aria-label="收货地址" value={draft?.address?.id || ''} disabled={busy || confirming || draft?.status === 'confirmed'} onChange={event => event.target.value && prepare({ address_id: Number(event.target.value) })}><option value="" disabled>请选择地址</option>{addresses.map(address => <option key={address.address_id} value={address.address_id}>{address.index}. {address.label}{address.is_default ? '（默认）' : ''}</option>)}</select></label>}
    {(addresses.length > 0 || draft || selection) && <Link className="guide-text-link" to="/user/addresses">管理收货地址</Link>}
    {draft && <><p className="guide-muted">{draft.status === 'confirmed' ? '已生成订单，请到订单页查看结果。' : !valid ? '确认卡已失效，请重新选择商品并准备。' : confirming ? '正在确认，请稍候…' : `请核对信息，${Math.max(1, Math.ceil((Date.parse(draft.expires_at) - now) / 60000))} 分钟内有效；库存以确认时为准。`}</p><button className="primary guide-confirm" aria-busy={confirming} disabled={!valid || busy || confirming} onClick={onConfirm}>确认下单并支付</button></>}
  </section>
}
