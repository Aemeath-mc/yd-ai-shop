import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { userToken, statusLabels, money } from '../../api'
import { readSupportEvents, supportRequest } from '../../supportApi'
import './support.css'

const labels = { ai: '智能客服', waiting: '等待接入', human: '人工服务中', ended: '已结束' }

export default function SupportPanel({ guideEnabled = true }) {
  const [open, setOpen] = useState(false)
  const [session, setSession] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [config, setConfig] = useState({})
  const bottom = useRef(null)
  const closeButton = useRef(null)
  const retryMessage = useRef(null)
  const previousFocus = useRef(null)
  const token = userToken()
  useEffect(() => {
    let active = true
    supportRequest('/config').then(data => { if (active) setConfig(data) }).catch(() => {})
    return () => { active = false }
  }, [])
  const snapshot = async (active) => {
    let after = 0
    const loaded = []
    let data
    do {
      data = await supportRequest(`/sessions/${active.id}/messages?after_seq=${after}`)
      loaded.push(...data.items)
      after = data.items.at(-1)?.seq || after
    } while (data.items.length === 200)
    setSession(data.session)
    setMessages(loaded)
    return data.session
  }
  const start = async () => {
    setError('')
    try { const active = await supportRequest('/sessions', { method: 'POST' }); await snapshot(active) }
    catch (failure) { setError(failure.message) }
  }
  useEffect(() => {
    setSession(null); setMessages([]); retryMessage.current = null
    if (open && token) start()
  }, [token])
  useEffect(() => {
    if (!open) return
    previousFocus.current = document.activeElement
    closeButton.current?.focus()
    if (token && !session) start()
    const keydown = event => {
      if (event.key === 'Escape') setOpen(false)
      if (event.key === 'Tab') {
        const controls = document.querySelector('.support-drawer')?.querySelectorAll('button:not(:disabled), a, textarea')
        if (!controls?.length) return
        const first = controls[0], last = controls[controls.length - 1]
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
      }
    }
    document.addEventListener('keydown', keydown)
    return () => { document.removeEventListener('keydown', keydown); previousFocus.current?.focus() }
  }, [open])
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [messages.length])
  useEffect(() => {
    if (!open || !session?.id || !token || session.state === 'ended') return
    const controller = new AbortController()
    let cursor = 0
    let stopped = false
    let retryTimer
    const connect = async () => {
      while (!stopped) {
        try {
          await readSupportEvents(`/api/support/events?session_id=${session.id}`, token, controller.signal, event => {
            if (event.event_id) cursor = event.event_id
            if (event.type === 'error') throw new Error(event.message || '请重新登录')
            if (event.type === 'heartbeat') return
            if (event.type === 'resync.required') { snapshot(session).catch(() => {}); return }
            setError('')
            if (event.message) setMessages(items => items.some(item => item.id === event.message.id) ? items : [...items, event.message].sort((first, second) => first.seq - second.seq))
            if (event.state) setSession(current => ({ ...current, state: event.state, version: event.session_version || current.version }))
          }, cursor)
        } catch (failure) { if (!stopped) setError(failure.message) }
        if (!stopped) { await snapshot(session).catch(() => {}); await new Promise(resolve => { retryTimer = setTimeout(resolve, 2500) }) }
      }
    }
    connect()
    return () => { stopped = true; controller.abort(); clearTimeout(retryTimer) }
  }, [open, session?.id, session?.state === 'ended', token])
  if (!config.enabled) return guideEnabled ? <aside className="guide-floating"><Link to="/assistant" aria-label="打开AI导购">AI 导购</Link></aside> : null
  const send = async event => {
    event?.preventDefault()
    if (!draft.trim() || !session || sending) return
    setSending(true); setError('')
    if (!retryMessage.current || retryMessage.current.content !== draft.trim()) retryMessage.current = { content: draft.trim(), client_message_id: crypto.randomUUID() }
    try {
      const result = await supportRequest(`/sessions/${session.id}/messages`, { method: 'POST', body: JSON.stringify({ ...retryMessage.current, expected_version: session.version }) })
      setSession(result.session)
      setMessages(items => items.some(item => item.id === result.message.id) ? items : [...items, result.message])
      retryMessage.current = null; setDraft('')
    } catch (failure) { setError(failure.message); await snapshot(session).catch(() => {}) }
    finally { setSending(false) }
  }
  const handoff = async () => {
    try { const result = await supportRequest(`/sessions/${session.id}/handoff`, { method: 'POST', body: JSON.stringify({ expected_version: session.version }) }); await snapshot(result) }
    catch (failure) { setError(failure.message); await snapshot(session).catch(() => {}) }
  }
  return <><aside className="guide-floating">{guideEnabled && <Link to="/assistant" aria-label="打开AI导购">AI 导购</Link>}<button onClick={() => setOpen(true)}>客服</button></aside>{open && <div className="support-shade" onClick={() => setOpen(false)}><section className="support-drawer" role="dialog" aria-modal="true" aria-labelledby="support-title" onClick={event => event.stopPropagation()}><header className="support-title"><button ref={closeButton} aria-label="关闭客服" onClick={() => setOpen(false)}>×</button><strong id="support-title">在线客服 · {labels[session?.state] || '欢迎咨询'}</strong></header>{!token ? <div className="support-login"><h3>欢迎咨询云东AI购</h3><p>登录后即可查询订单、咨询客服和接入人工服务。</p><Link className="support-primary" to="/login" onClick={() => setOpen(false)}>前往登录</Link></div> : <><div className="support-chat" aria-live="polite">{messages.map(item => <div className={`support-message support-${item.sender_type}`} key={item.id}>{item.sender_type !== 'system' && <small>{item.sender_type === 'user' ? '我' : item.sender_type === 'agent' ? '人工客服' : '智能客服'}</small>}<div className="support-bubble">{item.content}{item.payload?.type === 'order_cards' && item.payload.items.map(order => <article className="support-order" key={order.id}><div><b>{order.order_no}</b><em>{statusLabels[order.status]}</em></div>{order.items.map((goods, index) => <p key={index}>{goods.name}<small>{goods.spec} × {goods.quantity}</small></p>)}<strong>{money(order.amount)}</strong><div>{order.status === 'pending_payment' && <Link className="support-pay" to={`/user/orders/${order.id}`}>去支付</Link>}<Link to={`/user/orders/${order.id}`}>查看订单</Link></div></article>)}{item.payload?.type === 'knowledge_sources' && <details><summary>查看参考资料（{item.payload.items.length}）</summary>{item.payload.items.map(source => <p key={source.chunk_id}><b>{source.title} · v{source.version}{source.page ? ` · 第${source.page}页` : ''}</b><br />{source.content}</p>)}</details>}</div><time>{new Date(item.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</time></div>)}<div ref={bottom} /></div>{error && <p className="support-error" role="status">{error}</p>}{session?.state === 'ended' ? <div className="support-compose"><button className="support-primary" onClick={start}>新咨询</button></div> : <form className="support-compose" onSubmit={send}>{session?.state === 'ai' && <button className="support-transfer" type="button" onClick={handoff}>转人工</button>}<textarea aria-label="客服消息" value={draft} onChange={event => setDraft(event.target.value)} placeholder={session?.state === 'waiting' ? '可继续留言，坐席接入后会看到' : '请输入您的问题'} maxLength={3000} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) send(event) }} /><button className="support-primary" disabled={!session || sending || !draft.trim()}>{sending ? '发送中…' : '发送'}</button></form>}</>}<footer className="support-footer">{config.service_hours ? `服务时间 ${config.service_hours}` : '服务时间暂未配置'}{config.hotline ? ` · 热线 ${config.hotline}` : ''}</footer></section></div>}</>
}
