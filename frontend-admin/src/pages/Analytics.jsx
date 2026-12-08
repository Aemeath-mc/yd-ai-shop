import { Alert, App, Button, Card, Collapse, DatePicker, Empty, Input, Space, Spin, Table, Tabs, Tag } from 'antd'
import { ApartmentOutlined, ArrowRightOutlined, BarChartOutlined, SearchOutlined } from '@ant-design/icons'
import dayjs from 'dayjs'
import { useEffect, useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import request from '../api/request'
import Traffic from './Traffic'
import './analytics.css'

const names = { trade: '交易分析', product: '商品分析', customer_service: '用户与服务分析' }
const statusNames = { completed: '已完成', partial: '部分完成', unavailable: '暂不可用', data_only: '直接查询' }
const formatValue = (value, unit = '') => value == null ? '暂无可用数据' : `${unit === '元' ? '¥' : ''}${Number(value).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}${unit === '元' ? '' : unit}`

function Evidence({ items }) {
  return <div className="analytics-evidence">{items.map(item => <div className="analytics-evidence-item" key={item.id}><span>{item.label || item.name}{item.spec ? ` · ${item.spec}` : ''}</span>{Object.hasOwn(item, 'value') ? <><strong>{formatValue(item.value, item.unit)}</strong>{item.previous != null && <small>对比期 {formatValue(item.previous, item.unit)}{item.change_pct != null ? ` · 环比 ${Number(item.change_pct) > 0 ? '+' : ''}${item.change_pct}%` : ' · 环比无有效基数'}</small>}</> : <><strong>{item.amount != null ? `明细金额 ¥${item.amount}` : item.stock != null ? `库存 ${item.stock}` : '期间无有效销量'}</strong>{item.quantity != null && <small>销售数量 {item.quantity}</small>}</>}<code>{item.id}</code></div>)}</div>
}

function Findings({ findings }) {
  return <div className="analytics-findings">{findings.map((finding, index) => <article key={index}><h4>{finding.observation}</h4>{finding.suggestion && <p><b>建议：</b>{finding.suggestion}</p>}<Evidence items={finding.evidence} /></article>)}</div>
}

function MetricGrid({ metrics }) {
  return <div className="analytics-metric-grid">{metrics.map(item => <div className="analytics-metric" key={item.id}><span>{item.label}</span><strong>{formatValue(item.value, item.unit)}</strong><small>{item.previous != null ? `对比期 ${formatValue(item.previous, item.unit)}` : '无对比基数 / 查询时快照'}{item.change_pct != null && <em className={Number(item.change_pct) >= 0 ? 'up' : 'down'}>环比 {Number(item.change_pct) > 0 ? '+' : ''}{item.change_pct}%</em>}</small></div>)}</div>
}

export default function Analytics() {
  const { message } = App.useApp()
  const [range, setRange] = useState([dayjs().subtract(7, 'day'), dayjs().subtract(1, 'day')])
  const [snapshot, setSnapshot] = useState(null)
  const [question, setQuestion] = useState('请分析本期经营表现，优先改善什么？')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [error, setError] = useState('')
  const sequence = useRef(0)
  const controller = useRef(null)
  const period = () => ({ start_date: range[0].format('YYYY-MM-DD'), end_date: range[1].format('YYYY-MM-DD') })
  const load = async () => {
    const current = ++sequence.current
    controller.current?.abort()
    controller.current = new AbortController()
    setLoading(true); setError(''); setResult(null)
    try {
      const data = await request.get('/admin/analytics/overview', { params: period(), signal: controller.current.signal })
      if (current === sequence.current) setSnapshot(data)
    } catch (failure) { if (current === sequence.current && !controller.current.signal.aborted) { setSnapshot(null); setError(failure.message) } }
    finally { if (current === sequence.current) setLoading(false) }
  }
  useEffect(() => { load(); return () => controller.current?.abort() }, [range[0].format('YYYY-MM-DD'), range[1].format('YYYY-MM-DD')])
  const analyze = async () => {
    if (!question.trim() || analyzing) return
    setAnalyzing(true); setResult(null); setError('')
    try {
      const data = await request.post('/admin/analytics/analyze', { question: question.trim(), ...period() }, { timeout: 100000 })
      setResult(data); setSnapshot(data.snapshot)
    } catch (failure) { setError(failure.message); message.error(failure.message) }
    finally { setAnalyzing(false) }
  }
  const product = snapshot?.domains.product
  const productColumns = [
    { title: '商品', dataIndex: 'name', ellipsis: true }, { title: '当前分类', dataIndex: 'category' },
    { title: '有效销售数量', dataIndex: 'quantity', width: 130 },
    { title: '商品明细金额', dataIndex: 'amount', width: 150, render: value => formatValue(value, '元') },
  ]
  const tables = product && <div className="analytics-product-tables"><Card title="商品明细金额排名（前十）" size="small"><Table size="small" rowKey="id" columns={productColumns} dataSource={product.top_goods} pagination={false} scroll={{ x: 650 }} /></Card><Card title="低销量商品（有销售商品中，前十）" size="small"><Table size="small" rowKey="id" columns={productColumns} dataSource={product.low_goods} pagination={false} scroll={{ x: 650 }} /></Card><Card title="分类贡献（商品当前分类，前十）" size="small"><Table size="small" rowKey="id" columns={[{ title: '分类', dataIndex: 'name' }, { title: '有效销量', dataIndex: 'quantity' }, { title: '商品明细金额', dataIndex: 'amount', render: value => formatValue(value, '元') }]} dataSource={product.categories} pagination={false} /></Card><Card title="当前低库存规格（按库存升序，前十）" size="small"><Table size="small" rowKey="id" columns={[{ title: '商品', dataIndex: 'name' }, { title: '规格', dataIndex: 'spec' }, { title: '库存', dataIndex: 'stock' }]} dataSource={product.low_stock} pagination={false} /></Card><Card title="当前上架但本期无有效销量（前十）" size="small"><Table size="small" rowKey="id" columns={[{ title: '商品', dataIndex: 'name' }]} dataSource={product.zero_goods} pagination={false} /></Card></div>
  return <div className="analytics-page"><section className="analytics-heading"><div><span className="analytics-eyebrow">BUSINESS ANALYSIS</span><h1>经营分析中心</h1><p>用真实经营数据，判断现象与改善方向</p></div><Space wrap><DatePicker.RangePicker value={range} allowClear={false} disabled={analyzing} disabledDate={date => date.isAfter(dayjs(), 'day')} onChange={value => value && setRange(value)} /><Button icon={<SearchOutlined />} disabled={analyzing} loading={loading} onClick={load}>查询</Button></Space></section><div className="analytics-architecture"><Tag color="red" icon={<ApartmentOutlined />}>Supervisor</Tag><ArrowRightOutlined />{Object.entries(names).map(([key, label]) => <Tag key={key}>{label}智能体</Tag>)}<span>只读查询 · 按需协作</span></div>{error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}<Spin spinning={loading}><div className="analytics-period">{snapshot ? <>本期：{snapshot.period.start_date} 至 {snapshot.period.end_date}<span>对比期：{snapshot.comparison_period.start_date} 至 {snapshot.comparison_period.end_date}</span></> : '请选择最多九十天的分析区间'}<small>所有问题以此处日期为准</small></div>{snapshot && <MetricGrid metrics={snapshot.domains.trade.metrics.slice(0, 4)} />}</Spin><Card title={<span><BarChartOutlined /> 经营分析对话</span>} className="analytics-question"><Input.TextArea aria-label="经营分析问题" value={question} onChange={event => setQuestion(event.target.value)} maxLength={1000} showCount autoSize={{ minRows: 2, maxRows: 5 }} placeholder="例如：本期经营表现如何？优先改善什么？" disabled={analyzing} /><div className="analytics-query-footer"><span>复杂问题由 Supervisor 分派；简单指标直接查询</span><Button type="primary" loading={analyzing} disabled={!question.trim() || !snapshot || loading} onClick={analyze}>{analyzing ? '正在分析' : '开始分析'}</Button></div>{analyzing && <Alert type="info" showIcon title="正在获取证据并协作分析，通常需要几十秒。" />}</Card>{result && <Card title="分析报告" className="analytics-report" extra={<Tag>{statusNames[result.summary.status]} · {result.duration_seconds}秒</Tag>}><p className="analytics-report-question">{result.question}</p><div className="analytics-dispatch"><b>Supervisor 调度：</b>{result.plan.domains.map(domain => <Tag key={domain} color="blue">{names[domain]}</Tag>)}<small>{result.plan.focus}</small></div>{result.summary.message && <Alert type={result.summary.status === 'unavailable' ? 'warning' : 'info'} title={result.summary.message} showIcon style={{ marginBottom: 16 }} />}<Findings findings={result.summary.findings} /><Collapse items={result.reports.map(report => ({ key: report.domain, label: <>{names[report.domain]}智能体 <Tag color={report.status === 'completed' ? 'green' : 'default'}>{statusNames[report.status]}</Tag></>, children: <>{report.message && <p>{report.message}</p>}<Findings findings={report.findings} />{!report.findings.length && <Evidence items={result.snapshot.domains[report.domain].metrics} />}</> }))} /></Card>}{snapshot ? <Card title="经营数据证据" className="analytics-data"><Tabs items={[
    { key: 'traffic', label: '前台埋点', children: <Traffic startDate={range[0].format('YYYY-MM-DD')} endDate={range[1].format('YYYY-MM-DD')} /> },
    { key: 'trade', label: '交易分析', children: <><MetricGrid metrics={snapshot.domains.trade.metrics} /><div className="analytics-chart"><ResponsiveContainer width="100%" height={280}><BarChart data={snapshot.domains.trade.trend.map(item => ({ ...item, sales: Number(item.sales) }))}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="date" tickFormatter={value => value.slice(5)} /><YAxis /><Tooltip formatter={value => formatValue(value, '元')} /><Bar dataKey="sales" name="有效销售额" fill="#e1251b" radius={[5, 5, 0, 0]} /></BarChart></ResponsiveContainer></div></> },
    { key: 'product', label: '商品分析', children: <><MetricGrid metrics={product.metrics} />{product.warnings.map(item => <Alert key={item} type="warning" title={item} />)}{tables}</> },
    { key: 'customer_service', label: '用户与服务分析', children: <><MetricGrid metrics={snapshot.domains.customer_service.metrics} />{snapshot.domains.customer_service.limitations.map(item => <Alert key={item} type="info" title={item} showIcon />)}</> },
  ]} /></Card> : !loading && <Empty description="暂无可用统计" />}{snapshot && <Collapse className="analytics-definitions" items={[{ key: 'definitions', label: '统计口径与数据边界（建议先阅读）', children: <><ul>{snapshot.definitions.map(item => <li key={item}>{item}</li>)}</ul><h4>当前无法分析的内容</h4><ul>{snapshot.limitations.map(item => <li key={item}>{item}</li>)}</ul><small>数据快照生成于 {new Date(snapshot.generated_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}（北京时间）</small></> }]} />}</div>
}
