import { Tag } from 'antd'

export const ORDER_STATUS = [
  { value: 'pending_payment', label: '待付款', color: 'gold' },
  { value: 'pending_ship', label: '待发货', color: 'orange' },
  { value: 'pending_receive', label: '待收货', color: 'blue' },
  { value: 'pending_review', label: '待评价', color: 'purple' },
  { value: 'completed', label: '已完成', color: 'green' },
  { value: 'refunded', label: '已退款', color: 'red' },
  { value: 'cancelled', label: '已取消', color: 'default' },
  { value: 'refunding', label: '退款中', color: 'magenta' },
]

const ORDER_STATUS_MAP = Object.fromEntries(ORDER_STATUS.map((item) => [item.value, item]))

export function OrderStatusTag({ status }) {
  const item = ORDER_STATUS_MAP[status]
  if (!item) return <Tag>{status || '—'}</Tag>
  return <Tag color={item.color}>{item.label}</Tag>
}

export function PaymentStatusTag({ paymentMethod, status }) {
  if (status === 'refunded') return <Tag color="red">已退回余额</Tag>
  if (status === 'refunding') return <Tag color="magenta">退款处理中</Tag>
  if (paymentMethod === 'balance') {
    return <Tag color="cyan">余额已支付</Tag>
  }
  if (paymentMethod) {
    return <Tag color="purple">{paymentMethod}</Tag>
  }
  return <Tag color="gold">未支付</Tag>
}

