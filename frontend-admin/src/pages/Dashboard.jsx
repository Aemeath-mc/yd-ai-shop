import { Alert, Card, Empty, Spin, message } from 'antd'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { getDashboard } from '../api'
import RollingNumber from '../components/RollingNumber'
import { formatMoney } from '../utils/format'

export default function Dashboard() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [data, setData] = useState(null)

  const load = async () => {
    setLoading(true)
    try {
      setData(await getDashboard())
    } catch (err) {
      message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  if (loading && !data) {
    return (
      <div style={{ textAlign: 'center', padding: 80 }}>
        <Spin size="large" />
      </div>
    )
  }

  const chartData = (data?.sales_last_7_days || []).map((item) => ({
    date: String(item.date).slice(5),
    amount: Number(item.amount || 0),
  }))

  const cards = [
    { label: '今日 GMV', value: data?.today_gmv ?? 0, prefix: '¥', decimals: 2, color: '#e1251b' },
    { label: '累计 GMV', value: data?.total_gmv ?? 0, prefix: '¥', decimals: 2, color: '#0f766e' },
    { label: '今日订单', value: data?.today_orders ?? 0, color: '#c2410c' },
    { label: '累计订单', value: data?.total_orders ?? 0, color: '#7c3aed' },
    { label: '用户数', value: data?.user_count ?? 0, color: '#0369a1' },
    { label: '待发货', value: data?.pending_ship_orders ?? 0, color: '#b45309' },
  ]

  return (
    <>
      {data?.pending_ship_orders > 0 && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message={`当前有 ${data.pending_ship_orders} 笔待发货订单`}
          action={
            <a onClick={() => navigate('/orders?status=pending_ship')}>去处理</a>
          }
        />
      )}
      <div className="stat-grid">
        {cards.map((card) => (
          <div className="stat-card" key={card.label}>
            <div className="label">{card.label}</div>
            <div className="value" style={{ color: card.color }}>
              <RollingNumber
                value={card.value}
                prefix={card.prefix}
                decimals={card.decimals ?? 0}
              />
            </div>
          </div>
        ))}
      </div>
      <Card title="近 7 日销售额">
        {chartData.length ? (
          <div style={{ height: 360 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" />
                <YAxis />
                <Tooltip formatter={(value) => formatMoney(value)} />
                <Bar dataKey="amount" fill="#e1251b" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <Empty description="暂无销售数据" />
        )}
      </Card>
    </>
  )
}

