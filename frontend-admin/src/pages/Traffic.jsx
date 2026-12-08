import { Alert, Button, Card, Collapse, Empty, Space, Spin, Table } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import { useEffect, useRef, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import request from '../api/request'

export default function Traffic({ startDate, endDate }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const sequence = useRef(0)
  const load = async () => {
    const current = ++sequence.current
    setLoading(true); setError('')
    try {
      const result = await request.get('/admin/analytics/traffic', { params: { start_date: startDate, end_date: endDate } })
      if (current === sequence.current) setData(result)
    } catch (failure) { if (current === sequence.current) { setError(failure.message); setData(null) } }
    finally { if (current === sequence.current) setLoading(false) }
  }
  useEffect(() => { load(); return () => { sequence.current++ } }, [startDate, endDate])
  return <Card title="前台访问与转化" extra={<Button icon={<ReloadOutlined />} onClick={load} loading={loading}>刷新埋点</Button>}>
    <p>沿用页面所选日期。今天的数据请在顶部日期中选择今天；埋点上线前无历史访问记录。</p>
    {error && <Alert type="error" showIcon title={error}/>}
    <Spin spinning={loading}>{data ? <>
      <div className="analytics-metric-grid">{[{ label: '页面浏览 PV', value: data.pv }, { label: '访客 UV', value: data.uv }, { label: '访问会话', value: data.sessions }].map(item => <div className="analytics-metric" key={item.label}><span>{item.label}</span><strong>{item.value.toLocaleString('zh-CN')}</strong></div>)}</div>
      <div style={{ height: 250, margin: '20px 0' }}><ResponsiveContainer width="100%" height="100%"><LineChart data={data.trend}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="date" tickFormatter={value => value.slice(5)}/><YAxis allowDecimals={false}/><Tooltip/><Line dataKey="pv" name="浏览 PV" stroke="#e1251b"/><Line dataKey="uv" name="访客 UV" stroke="#1677ff"/></LineChart></ResponsiveContainer></div>
      <div className="track-grid"><Card size="small" title="同会话顺序转化漏斗"><div className="track-funnel">{data.funnel.map((stage, index) => <div key={stage.event_type}><div className="track-funnel-meta"><span>{stage.label}</span><span>{stage.sessions} 个会话 {index > 0 && ` · 较上一步 ${stage.rate == null ? '—' : `${stage.rate}%`}`}</span></div><div className="track-funnel-bar"><i style={{ width: `${data.funnel[0].sessions ? stage.sessions * 100 / data.funnel[0].sessions : 0}%` }}/></div></div>)}</div><p style={{ color: '#64748b', marginBottom: 0 }}>立即购买可跳过详情页；跳步、跨标签页和跨期行为不进入完整漏斗。下单不等于支付成功。</p></Card>
        <Card size="small" title="各事件独立计数"><Table rowKey="event_type" size="small" pagination={false} dataSource={data.metrics} columns={[{ title: '事件', dataIndex: 'label' }, { title: '次数', dataIndex: 'count' }, { title: '涉及访客', dataIndex: 'visitors' }]}/></Card></div>
      <Space direction="vertical" size={16} style={{ width: '100%', marginTop: 16 }}><Card size="small" title="页面浏览排行（前二十）"><Table rowKey="path" size="small" pagination={false} dataSource={data.pages} columns={[{ title: '页面路径', dataIndex: 'path' }, { title: 'PV', dataIndex: 'pv' }, { title: 'UV', dataIndex: 'uv' }]}/></Card>
        <Card size="small" title="商品行为排行（详情浏览优先，前二十）"><Table rowKey="goods_id" size="small" pagination={false} dataSource={data.goods} scroll={{ x: 650 }} columns={[{ title: '商品ID', dataIndex: 'goods_id' }, { title: '商品', dataIndex: 'name' }, { title: '曝光', dataIndex: 'goods_impression' }, { title: '点击', dataIndex: 'goods_click' }, { title: '详情浏览', dataIndex: 'goods_view' }, { title: '成功加购', dataIndex: 'add_to_cart' }]}/></Card></Space>
      <Collapse style={{ marginTop: 16 }} items={[{ key: 'definitions', label: '埋点统计口径', children: <ul>{data.definitions.map(value => <li key={value}>{value}</li>)}</ul> }]}/>
    </> : !loading && <Empty description="暂无可用访问统计"/>}</Spin>
  </Card>
}
