import React, { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, dateText, errText, money, refreshUser } from '../api'
import { Avatar, Empty, MemberPage, Notice, useShop } from '../Layout'
import { GoodsCard } from './Catalog'

export function Auth({ register = false }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [form, setForm] = useState({ username: '', password: '', nickname: '', phone: '' })
  const [confirmation, setConfirmation] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { setMessage(''); setForm({ username: '', password: '', nickname: '', phone: '' }); setConfirmation('') }, [register])
  const redirect = params.get('redirect') || '/'
  const target = redirect.startsWith('/') && !redirect.startsWith('//') ? redirect : '/'
  const submit = async (event) => {
    event.preventDefault()
    if (busy) return
    if (register && confirmation !== form.password) { setMessage('两次输入的密码不一致'); return }
    setBusy(true); setMessage('')
    try {
      const { data } = await api.post(register ? '/users/register' : '/users/login', { ...form, username: form.username.trim() })
      localStorage.setItem('yd_user_token', data.token); refreshUser(); navigate(target, { replace: true })
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const field = (key, title, attributes = {}) => <label className="form-field"><span>{title}</span><input {...attributes} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })}/></label>
  return <div className="auth-page"><div className="wrap auth-inner"><div className="auth-intro"><h1>云聚千万好物</h1><p>东启美好生活</p><span>发现好物，从这里开始</span></div><form className="auth-card" onSubmit={submit}><h1>{register ? '注册账号' : '账号登录'}</h1><p className="muted">{register ? '开启您的品质购物之旅' : '登录后买好物，收藏随心选'}</p>{field('username', '账号', { required: true, placeholder: '请输入登录账号', minLength: register ? 3 : 1, maxLength: 50, autoComplete: 'username', pattern: register ? '[A-Za-z0-9_]+' : undefined })}{field('password', '密码', { required: true, type: 'password', placeholder: register ? '6–72 位密码' : '请输入登录密码', minLength: register ? 6 : 1, maxLength: 72, autoComplete: register ? 'new-password' : 'current-password' })}{register && <><label className="form-field"><span>确认密码</span><input required type="password" placeholder="再次输入密码" value={confirmation} onChange={(event) => setConfirmation(event.target.value)} autoComplete="new-password"/></label>{field('nickname', '昵称（可选）', { maxLength: 50, placeholder: '您的昵称' })}{field('phone', '手机号（可选）', { pattern: '1[3-9][0-9]{9}', placeholder: '11 位手机号', maxLength: 11, type: 'tel' })}</>}<Notice>{message}</Notice><button className="primary" disabled={busy}>{busy ? '请稍候…' : register ? '注册并登录' : '登 录'}</button><p className="auth-switch">{register ? '已有账号？' : '还没有账号？'}<Link to={`${register ? '/login' : '/register'}?redirect=${encodeURIComponent(target)}`}>{register ? '立即登录' : '免费注册'}</Link></p></form></div></div>
}
export function Profile() {
  const { user } = useShop()
  return <MemberPage title="个人资料"><section className="panel profile-card"><Avatar src={user?.avatar} name={user?.nickname || user?.username}/><dl><dt>登录账号</dt><dd>{user?.username || '—'}</dd><dt>昵称</dt><dd>{user?.nickname || '未设置'}</dd><dt>手机号</dt><dd>{user?.phone || '未设置'}</dd><dt>加入时间</dt><dd>{dateText(user?.create_time)}</dd></dl><Link className="button primary" to="/user/wallet">查看账户余额</Link></section></MemberPage>
}
export function Wallet() {
  const [wallet, setWallet] = useState({ balance: 0, logs: [] })
  const [amount, setAmount] = useState('100.00')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [success, setSuccess] = useState(false)
  useEffect(() => { api.get('/wallet').then(({ data }) => setWallet(data)).catch((error) => setMessage(errText(error))) }, [])
  const recharge = async (event) => {
    event.preventDefault()
    if (busy) return
    setBusy(true); setMessage(''); setSuccess(false)
    try {
      const { data } = await api.post('/wallet/recharge', { amount })
      setWallet((current) => ({ balance: data.balance, logs: [data.log, ...current.logs].slice(0, 100) }))
      refreshUser(); setSuccess(true); setMessage('充值成功')
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  const logType = (type) => ({ recharge: '余额充值', pay: '订单支付', refund: '订单退款' })[type] || type
  return <MemberPage title="账户余额"><section className="wallet-balance"><span>可用余额</span><strong>{money(wallet.balance)}</strong><Link className="button" to="/goods">去选购好物</Link></section><section className="panel"><h2>余额充值</h2><p className="muted">课程演示余额充值</p><form onSubmit={recharge}><div className="recharge-presets">{['50.00','100.00','200.00','500.00'].map((value) => <button type="button" className={amount === value ? 'active' : ''} key={value} onClick={() => setAmount(value)}>{money(value)}</button>)}</div><div className="recharge-input"><span>¥</span><input aria-label="充值金额" type="number" required min="0.01" max="1000000" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} inputMode="decimal"/><button className="primary" disabled={busy}>{busy ? '充值中…' : '确认充值'}</button></div></form><Notice success={success}>{message}</Notice></section><section className="panel"><h2>余额明细</h2>{wallet.logs.map((log) => <div className="wallet-log" key={log.id}><div><b>{logType(log.type)}</b><small>{dateText(log.created_at)}</small></div><strong className={Number(log.amount) >= 0 ? 'income' : 'expense'}>{Number(log.amount) >= 0 ? '+' : ''}{money(log.amount)}</strong><span>余额 {money(log.balance_after)}</span></div>)}{!wallet.logs.length && <Empty>暂无余额记录</Empty>}</section></MemberPage>
}
export function Favorites() {
  const [items, setItems] = useState([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  useEffect(() => { api.get('/favorites').then(({ data }) => setItems(data.items)).catch((error) => setMessage(errText(error))).finally(() => setLoading(false)) }, [])
  const remove = async (goodsId) => {
    if (busy) return
    setBusy(true)
    try { await api.post(`/favorites/${goodsId}/delete`); setItems((current) => current.filter((item) => item.id !== goodsId)) }
    catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  return <MemberPage title="我的收藏"><Notice>{message}</Notice>{loading ? <Empty>收藏加载中…</Empty> : <><div className="goods-grid favorites-grid">{items.map((item) => <div key={item.id}><GoodsCard item={item}/><button className="favorite-remove" disabled={busy} onClick={() => remove(item.id)}>取消收藏</button></div>)}</div>{!items.length && <Empty>暂无收藏，<Link to="/goods">去挑选喜欢的商品</Link></Empty>}</>}</MemberPage>
}
