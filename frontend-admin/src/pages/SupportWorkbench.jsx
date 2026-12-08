import { Button, Empty, Input, Modal, Select, Tag, message } from 'antd'
import { useEffect, useRef, useState } from 'react'
import request from '../api/request'
import { supportEvents } from '../supportApi'
import './support.css'

const labels = { waiting: '待接入', human: '已接入', ended: '已结束' }

export default function SupportWorkbench() {
  const [state, setState] = useState('waiting')
  const [sessions, setSessions] = useState([])
  const [counts, setCounts] = useState({})
  const [selected, setSelected] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [connection, setConnection] = useState('正在连接')
  const [staff, setStaff] = useState([])
  const [target, setTarget] = useState(null)
  const selectedRef = useRef(null)
  const stateRef = useRef(state)
  const retryMessage = useRef(null)
  const bottom = useRef(null)
  const open = async row => {
    selectedRef.current = row
    let after = 0
    const items = []
    let data
    do {
      data = await request.get(`/admin/support/sessions/${row.id}/messages?after_seq=${after}`)
      items.push(...data.items)
      after = data.items.at(-1)?.seq || after
    } while (data.items.length === 200)
    if (selectedRef.current?.id !== row.id) return
    selectedRef.current = data.session
    setSelected(data.session)
    setMessages(items)
  }
  const load = async () => {
    const data = await request.get(`/admin/support/sessions?state=${stateRef.current}`)
    setSessions(data.items || [])
    setCounts(data.counts || {})
  }
  useEffect(() => { stateRef.current = state; load().catch(error => message.error(error.message)) }, [state])
  useEffect(() => {
    const controller = new AbortController()
    let stopped = false
    let cursor = 0
    let timer
    request.get('/admin/support/staff').then(data => setStaff(data.items)).catch(() => {})
    const connect = async () => {
      while (!stopped) {
        try {
          await supportEvents(controller.signal, event => {
            if (event.type === 'error') throw new Error(event.message)
            setConnection('实时连接正常')
            if (event.event_id) cursor = event.event_id
            if (event.type === 'heartbeat') return
            if (event.type === 'resync.required') { if (selectedRef.current) open(selectedRef.current).catch(() => {}); return }
            load().catch(() => {})
            if (event.session_id === selectedRef.current?.id) {
              if (event.message) setMessages(items => items.some(item => item.id === event.message.id) ? items : [...items, event.message].sort((first, second) => first.seq - second.seq))
              if (event.state) {
                selectedRef.current = { ...selectedRef.current, state: event.state, version: event.session_version }
                setSelected(selectedRef.current)
                if (event.type === 'session.state_changed') open(selectedRef.current).catch(() => { setSelected(null); selectedRef.current = null })
              }
            }
          }, cursor)
        } catch (error) { if (!stopped) setConnection(error.message) }
        if (!stopped) {
          await load().catch(() => {})
          if (selectedRef.current) await open(selectedRef.current).catch(() => {})
          await new Promise(resolve => { timer = setTimeout(resolve, 2500) })
        }
      }
    }
    connect()
    return () => { stopped = true; controller.abort(); clearTimeout(timer) }
  }, [])
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [messages.length])
  const act = async action => {
    try {
      const data = await request.post(`/admin/support/sessions/${selected.id}/${action}`, {
        expected_version: selected.version, reason: action === 'assign' ? '主管重新分配' : '', ...(action === 'assign' ? { admin_id: target } : {}),
      })
      await open(data); await load()
    } catch (error) { message.error(error.message); await load(); if (selectedRef.current) await open(selectedRef.current).catch(() => {}) }
  }
  const end = () => Modal.confirm({ title: '结束该会话？', content: '结束后用户需点「新咨询」才能再进入智能客服。', okText: '确定', cancelText: '取消', onOk: () => act('end') })
  const send = async () => {
    if (!draft.trim() || !selected || sending) return
    setSending(true)
    if (!retryMessage.current || retryMessage.current.content !== draft.trim()) retryMessage.current = { content: draft.trim(), client_message_id: crypto.randomUUID() }
    try {
      const sent = await request.post(`/admin/support/sessions/${selected.id}/messages`, { ...retryMessage.current, expected_version: selected.version })
      setMessages(items => items.some(item => item.id === sent.id) ? items : [...items, sent])
      retryMessage.current = null; setDraft(''); await load()
    } catch (error) { message.error(error.message); await open(selected).catch(() => {}) }
    finally { setSending(false) }
  }
  return <div className="support-workbench"><aside className="support-session-list"><div className="support-list-tabs">{['waiting', 'human', 'ended'].map(item => <button key={item} className={state === item ? 'active' : ''} onClick={() => setState(item)}>{labels[item]} {counts[item] ?? ''}</button>)}</div><small className="support-connection">{connection}</small>{sessions.length ? sessions.map(row => <button className={`support-session-item ${selected?.id === row.id ? 'selected' : ''}`} key={row.id} onClick={() => { setDraft(''); retryMessage.current = null; open(row).catch(error => message.error(error.message)) }}><strong>{row.nickname}</strong><p>{row.last_message}</p><small>{labels[row.state]} · {new Date(row.last_message_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</small></button>) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无会话" />}</aside><section className="support-agent-chat">{selected ? <><header className="support-chat-heading"><div><strong>{selected.nickname}</strong><Tag color={selected.state === 'human' ? 'blue' : 'default'}>{labels[selected.state]}</Tag><Tag>{selected.state}</Tag></div><div>{selected.state === 'waiting' && <Button type="primary" onClick={() => act('accept')}>接入</Button>}{selected.state === 'human' && <><Select placeholder="重新分配坐席" value={target} onChange={setTarget} style={{ width: 160, marginRight: 8 }} options={staff.map(item => ({ value: item.id, label: item.nickname }))} /><Button disabled={!target} onClick={() => act('assign')} style={{ marginRight: 8 }}>分配</Button><Button danger onClick={end}>结束</Button></>}</div></header><div className="support-agent-messages">{messages.map(item => <div className={`support-agent-message ${item.sender_type}`} key={item.id}><small>{item.sender_type === 'user' ? selected.nickname : item.sender_type === 'agent' ? '人工客服' : item.sender_type === 'ai' ? '智能客服' : ''}</small><div>{item.content}{item.payload?.type === 'order_cards' && item.payload.items.map(order => <article className="support-mini-order" key={order.id}><strong>{order.order_no}</strong><p>{order.items.map(goods => `${goods.name} ${goods.spec} ×${goods.quantity}`).join('；')}</p><span>¥{order.amount} · {order.status}</span></article>)}{item.payload?.type === 'knowledge_sources' && <details><summary>参考资料</summary>{item.payload.items.map(source => <p key={source.chunk_id}>{source.title} v{source.version}：{source.content}</p>)}</details>}</div><time>{new Date(item.created_at).toLocaleString('zh-CN')}</time></div>)}<div ref={bottom} /></div>{selected.state === 'human' && <div className="support-agent-compose"><Input.TextArea value={draft} onChange={event => setDraft(event.target.value)} maxLength={3000} placeholder="输入坐席回复，Enter发送，Shift+Enter换行" autoSize={{ minRows: 2, maxRows: 4 }} onPressEnter={event => { if (!event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send() } }} /><Button type="primary" loading={sending} disabled={!draft.trim()} onClick={send}>发送</Button></div>}{selected.state === 'ended' && <div className="support-ended">会话已结束，历史记录只读</div>}</> : <div className="support-select-empty"><Empty description="选择一个会话开始处理" /></div>}</section></div>
}
