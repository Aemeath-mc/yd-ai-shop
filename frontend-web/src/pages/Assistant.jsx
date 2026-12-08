import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Notice, ProductImage } from '../Layout'
import { money, refreshCart, refreshUser } from '../api'
import { trackEvent } from '../tracking'
import { guideIdentity, guideRequest, readGuideStream } from '../assistantApi'
import GoodsCard from '../components/assistant/GoodsCard'
import CheckoutCard from '../components/assistant/CheckoutCard'
import useGuideVoice from '../components/assistant/useGuideVoice'
import '../assistant.css'

const welcome = '你好，我是云东AI购导购助手。告诉我想买什么、预算和规格要求，我来帮你挑选。'

export default function Assistant() {
  const [identity, setIdentity] = useState(guideIdentity)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [recommendations, setRecommendations] = useState(null)
  const [detail, setDetail] = useState(null)
  const [draft, setDraft] = useState(null)
  const [selection, setSelection] = useState(null)
  const [addresses, setAddresses] = useState([])
  const [cart, setCart] = useState(null)
  const [cartIds, setCartIds] = useState([])
  const [busy, setBusy] = useState(false)
  const [initializing, setInitializing] = useState(true)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [loginUrl, setLoginUrl] = useState('')
  const [orderResult, setOrderResult] = useState(null)
  const [autoSpeak, setAutoSpeak] = useState(true)
  const sessionRef = useRef(null)
  const sessionPromise = useRef(null)
  const abortRef = useRef(null)
  const eventSeq = useRef(0)
  const messageEnd = useRef(null)
  const scopeRef = useRef(identity)
  const recoveryTimer = useRef(null)
  const voiceRef = useRef(null)
  const trackedDetail = useRef(null)
  const trackedCheckout = useRef(null)
  useEffect(() => {
    if (detail?.goods_id && detail.goods_id !== trackedDetail.current) {
      trackedDetail.current = detail.goods_id
      trackEvent('goods_view', detail.goods_id)
    }
  }, [detail?.goods_id])
  useEffect(() => {
    if (draft?.status === 'ready' && draft.draft_id !== trackedCheckout.current) {
      trackedCheckout.current = draft.draft_id
      trackEvent('checkout_view')
    }
  }, [draft?.draft_id, draft?.status])

  const hydrate = state => {
    setMessages(state.messages || [])
    setRecommendations(state.recommendations || null)
    setDetail(state.detail || null)
    setDraft(state.checkout || null)
    setSelection(state.checkout_selection || null)
    setAddresses(state.addresses || [])
    setCart(state.cart || null)
    eventSeq.current = state.event_seq || 0
  }
  const ensureSession = async () => {
    const scope = guideIdentity()
    if (scope !== scopeRef.current) throw new Error('登录状态已变化，请稍候')
    if (sessionRef.current?.scope === scope) return sessionRef.current
    if (sessionPromise.current) return sessionPromise.current
    sessionPromise.current = (async () => {
      let saved
      try { saved = JSON.parse(sessionStorage.getItem(scope) || 'null') } catch { saved = null }
      if (saved?.session_id) {
        try {
          const response = await guideRequest(`/sessions/${saved.session_id}`, {}, saved)
          const data = await response.json()
          if (scope !== scopeRef.current) throw new Error('会话已切换')
          sessionRef.current = { ...saved, scope }
          hydrate(data.state)
          if (data.busy) { setBusy(true); recoverSession(sessionRef.current) }
          return sessionRef.current
        } catch (failure) {
          if (![404, 401].includes(failure.status)) throw failure
          sessionStorage.removeItem(scope)
        }
      }
      const guestScope = guideIdentity('guest')
      if (scope !== guestScope) {
        let anonymous
        try { anonymous = JSON.parse(sessionStorage.getItem(guestScope) || 'null') } catch { anonymous = null }
        if (anonymous?.anonymous_token) {
          try {
            const response = await guideRequest(`/sessions/${anonymous.session_id}/claim`, { method: 'POST' }, anonymous)
            const data = await response.json()
            if (scope !== scopeRef.current) throw new Error('会话已切换')
            const session = { session_id: data.session_id, anonymous_token: null, scope }
            sessionRef.current = session
            sessionStorage.setItem(scope, JSON.stringify(session))
            sessionStorage.removeItem(guestScope)
            hydrate(data.state)
            return session
          } catch (failure) { if (![401, 404, 409].includes(failure.status)) throw failure }
        }
      }
      const response = await guideRequest('/sessions', { method: 'POST' })
      const data = await response.json()
      if (scope !== scopeRef.current) throw new Error('会话已切换')
      const session = { session_id: data.session_id, anonymous_token: data.anonymous_token, scope }
      sessionStorage.setItem(scope, JSON.stringify(session))
      sessionRef.current = session
      return session
    })()
    try { return await sessionPromise.current } finally { sessionPromise.current = null }
  }
  const recoverSession = session => {
    setBusy(true)
    clearTimeout(recoveryTimer.current)
    recoveryTimer.current = setTimeout(async () => {
      if (session.scope !== scopeRef.current) return
      try {
        const response = await guideRequest(`/sessions/${session.session_id}`, {}, session)
        const data = await response.json()
        if (session.scope !== scopeRef.current) return
        hydrate(data.state)
        if (data.busy) recoverSession(session)
        else setBusy(false)
      } catch (failure) { setBusy(false); setError(failure.message) }
    }, 2000)
  }
  useEffect(() => {
    const changed = () => setIdentity(guideIdentity())
    window.addEventListener('yd-user-change', changed)
    return () => window.removeEventListener('yd-user-change', changed)
  }, [])
  useEffect(() => {
    const anonymousSession = sessionRef.current?.anonymous_token ? sessionRef.current : null
    scopeRef.current = identity
    abortRef.current?.abort()
    voiceRef.current?.cancel()
    clearTimeout(recoveryTimer.current)
    sessionRef.current = null
    sessionPromise.current = null
    setError(''); setLoginUrl(''); setOrderResult(null); setCartIds([]); setBusy(false); setInitializing(true)
    hydrate({})
    const initialize = async () => {
      if (anonymousSession && identity !== anonymousSession.scope) {
        try {
          const response = await guideRequest(`/sessions/${anonymousSession.session_id}/claim`, { method: 'POST' }, anonymousSession)
          const data = await response.json()
          if (scopeRef.current !== identity) return
          const session = { session_id: data.session_id, anonymous_token: null, scope: identity }
          sessionRef.current = session
          sessionStorage.setItem(identity, JSON.stringify(session))
          sessionStorage.removeItem(anonymousSession.scope)
          hydrate(data.state)
          return
        } catch (failure) { if (![401, 404, 409].includes(failure.status)) throw failure }
      }
      await ensureSession()
    }
    initialize().catch(failure => { if (scopeRef.current === identity) setError(failure.message) }).finally(() => { if (scopeRef.current === identity) setInitializing(false) })
    return () => { abortRef.current?.abort(); clearTimeout(recoveryTimer.current) }
  }, [identity])
  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages, busy])

  const send = async (text, action = null, fromVoice = false) => {
    if (busy || initializing || confirming || (!text.trim() && !action)) return
    voiceRef.current?.stopPlayback()
    setError(''); setLoginUrl(''); setBusy(true)
    const scope = scopeRef.current
    const requestId = crypto.randomUUID()
    const label = text.trim() || { detail: '查看商品与规格', add_to_cart: '加入购物车', prepare_checkout: '准备待确认订单', list_addresses: '选择收货地址', view_cart: '查看购物车' }[action.type]
    setMessages(previous => [...previous, { role: 'user', text: label, request_id: requestId }])
    if (action?.type === 'prepare_checkout' && (action.items?.length || action.cart_ids?.length)) setSelection({ source: action.source, items: action.items || [], cart_ids: action.cart_ids || [] })
    if (draft && (action?.type === 'prepare_checkout' || action?.type === 'detail' || /改|换|地址|数量|规格|支付方式|不要|取消/.test(text))) setDraft(previous => previous && { ...previous, status: 'invalid' })
    setInput('')
    const controller = new AbortController()
    abortRef.current = controller
    const timeout = setTimeout(() => controller.abort(), 180000)
    let session, answerReceived = false, recovering = false
    try {
      session = await ensureSession()
      const response = await guideRequest(`/sessions/${session.session_id}/messages`, { method: 'POST', body: JSON.stringify({ request_id: requestId, message: text, action }), signal: controller.signal }, session)
      await readGuideStream(response, event => {
        if (scope !== scopeRef.current || event.event_seq <= eventSeq.current) return
        eventSeq.current = event.event_seq
        const data = event.payload
        if (event.type === 'assistant_delta' || event.type === 'error') {
          const message = data.text || data.message
          answerReceived = event.type === 'assistant_delta'
          setMessages(previous => [...previous, { role: 'assistant', text: message, request_id: requestId }])
        }
        if (event.type === 'recommendations') setRecommendations(data)
        if (event.type === 'goods_detail') setDetail(data)
        if (event.type === 'cart_updated') { setCart(data); refreshCart() }
        if (event.type === 'address_options') { setAddresses(data.items); if (data.selection) setSelection(data.selection) }
        if (event.type === 'checkout_prepared') setDraft(data)
        if (event.type === 'checkout_invalidated') setDraft(previous => previous && { ...previous, status: 'invalid' })
        if (event.type === 'login_required') setLoginUrl(data.login_url)
      })
      if (fromVoice && autoSpeak && answerReceived && scope === scopeRef.current) voiceRef.current.speak(requestId)
    } catch (failure) {
      if (scope === scopeRef.current) {
        setError(failure.name === 'AbortError' ? '已停止接收，正在同步最终处理状态。' : failure.message)
        if (session) { recovering = true; recoverSession(session) }
      }
    } finally {
      clearTimeout(timeout)
      if (scope === scopeRef.current && !recovering) setBusy(false)
    }
  }
  const voice = useGuideVoice({ ensureSession, onTranscript: text => send(text, null, true), onError: setError })
  voiceRef.current = voice
  const onAction = action => {
    if (action.type === 'detail') trackEvent('goods_click', action.goods_id)
    return send('', action)
  }
  const newConversation = async () => {
    voice.cancel()
    sessionStorage.removeItem(identity)
    sessionRef.current = null
    sessionPromise.current = null
    hydrate({})
    setError(''); setLoginUrl(''); setOrderResult(null); setCartIds([]); setInitializing(true)
    try { await ensureSession() } catch (failure) { setError(failure.message) } finally { setInitializing(false) }
  }
  const confirm = async () => {
    if (!draft || busy || confirming) return
    setConfirming(true); setError(''); voice.stopPlayback()
    try {
      const response = await guideRequest(`/checkouts/${draft.draft_id}/confirm`, { method: 'POST', body: JSON.stringify({ version: draft.version }) }, sessionRef.current)
      const result = await response.json()
      setDraft(previous => ({ ...previous, status: 'confirmed', order_id: result.order.id }))
      setOrderResult(result)
      refreshCart(); refreshUser()
      if (result.pay_url) window.location.assign(result.pay_url)
      if (result.payment_error) setError(result.payment_error)
    } catch (failure) {
      setError(failure.message)
      if (failure.status === 409) setDraft(previous => ({ ...previous, status: 'invalid' }))
    } finally { setConfirming(false) }
  }
  const lastAnswer = [...messages].reverse().find(message => message.role === 'assistant' && message.request_id)
  const locked = busy || initializing || voice.working || confirming
  return <div className="guide-page">
    <header className="guide-header"><Link to="/">‹ 返回商城</Link><h1>云东AI购智能体</h1><div className="guide-header-actions"><button className="guide-new-chat" disabled={locked || voice.recording} onClick={newConversation}>新对话</button><button className={voice.recording ? 'guide-call recording' : 'guide-call'} disabled={(!voice.recording && locked)} onClick={() => voice.recording ? voice.stopRecording() : voice.startRecording()}>{voice.recording ? `■ 结束录音 ${voice.seconds}s` : '♩ 通话'}</button></div></header>
    <div className="guide-workspace"><section className="guide-chat" aria-label="导购对话"><div className="guide-chat-scroll" aria-live="polite">
      <div className="guide-bubble assistant"><span className="guide-bot-mark">云</span><p>{welcome}</p></div>
      {messages.map((message, index) => <div className={`guide-bubble ${message.role}`} key={`${message.request_id}:${message.role}:${index}`}>{message.role === 'assistant' && <span className="guide-bot-mark">云</span>}<p>{message.text}</p></div>)}
      {detail && <GoodsCard detail={detail} busy={locked || voice.recording} onAction={onAction}/>}
      {busy && <div className="guide-thinking" role="status"><span/>正在查询与处理，请稍候…</div>}
      {loginUrl && <div className="guide-login"><p>登录后即可继续加购和准备下单。</p><Link className="primary" to={loginUrl}>去登录</Link></div>}
      <div ref={messageEnd}/>
    </div><div className="guide-composer"><Notice>{error}</Notice><div className="guide-quick-prompts">{['300以内黑色通勤运动鞋', '热销耳机', '换一批'].map(prompt => <button key={prompt} disabled={locked || voice.recording} onClick={() => send(prompt)}>{prompt}</button>)}</div>
      <form onSubmit={event => { event.preventDefault(); send(input) }}><textarea aria-label="导购需求" placeholder="想买什么，跟我说说…" rows="2" maxLength="2000" value={input} disabled={voice.recording} onChange={event => setInput(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(input) } }}/>{busy ? <button type="button" className="guide-send" onClick={() => abortRef.current?.abort()}>停止</button> : <button className="guide-send" disabled={locked || voice.recording || !input.trim()}>发送 ↗</button>}</form>
      <div className="guide-voice-bar"><span>{voice.recording ? '正在录音，再次点击通话即可发送，最长30秒' : voice.working ? '正在识别语音…' : '点击通话说出需求，也可以输入文字'}</span>{voice.working && <button onClick={voice.cancel}>取消语音</button>}<label><input type="checkbox" checked={autoSpeak} onChange={event => setAutoSpeak(event.target.checked)}/>语音回复</label>{lastAnswer && <button disabled={voice.recording || voice.working || busy} onClick={() => voice.speaking ? voice.stopPlayback() : voice.speak(lastAnswer.request_id)}>{voice.speaking ? '停止播报' : '播报回复'}</button>}</div>
    </div></section>
    <aside className="guide-sidebar"><section className="guide-side-section"><h2>当前推荐</h2>{recommendations?.items.length ? <div className="guide-recommendations">{recommendations.items.map(item => <button key={`${recommendations.batch_id}:${item.goods_id}`} disabled={locked || voice.recording} onClick={() => onAction({ type: 'detail', goods_id: item.goods_id })}><ProductImage src={item.cover_url} alt={item.name}/><span><b>{item.index}. {item.name}</b><strong>{money(item.min_price)} 起</strong><small>{item.reason}</small></span></button>)}</div> : <p className="guide-muted">{recommendations ? '暂无符合条件的商品，试试调整需求。' : '告诉我需求，为你挑选合适商品。'}</p>}</section>
      <CheckoutCard draft={draft} addresses={addresses} selection={selection} busy={locked || voice.recording} confirming={confirming} onAction={onAction} onConfirm={confirm}/>
      <section className="guide-side-section"><h2>购物车 / 订单</h2>{cart?.items.length ? <><div className="guide-cart-items">{cart.items.map(item => <label key={item.id}><input type="checkbox" disabled={locked} checked={cartIds.includes(item.id)} onChange={event => setCartIds(previous => event.target.checked ? [...previous, item.id] : previous.filter(id => id !== item.id))}/><span>{item.name}<small>{item.spec} × {item.quantity}</small></span></label>)}</div><button className="guide-cart-checkout" disabled={locked || !cartIds.length} onClick={() => onAction({ type: 'prepare_checkout', source: 'cart', cart_ids: cartIds })}>准备结算所选商品</button></> : <p className="guide-muted">{cart ? '购物车中暂无商品。' : '加购后会在这里显示。'}</p>}<div className="guide-side-links"><button disabled={locked} onClick={() => onAction({ type: 'view_cart' })}>刷新购物车</button><Link to="/cart">前往购物车</Link><Link to="/user/orders">我的订单</Link></div>
      {(orderResult || draft?.order_id) && <div className="guide-order-result"><b>{orderResult?.order.status === 'pending_ship' ? '支付结果已确认' : '已创建订单'}</b><Link to={orderResult?.order_url || `/user/orders/${draft.order_id}`}>查看订单及付款状态 →</Link></div>}</section>
    </aside></div>
  </div>
}
