import { Button, Descriptions, Drawer, Input, Popconfirm, Select, Space, Table, message } from 'antd'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { getOrder, getOrders, returnOrder, shipOrder } from '../api'
import { ORDER_STATUS, OrderStatusTag, PaymentStatusTag } from '../components/StatusTags'
import { formatMoney, formatTime } from '../utils/format'

export default function Orders() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [loading, setLoading] = useState(false)
  const [orderNo, setOrderNo] = useState(searchParams.get('order_no') || '')
  const [status, setStatus] = useState(searchParams.get('status') || undefined)
  const [data, setData] = useState({ items: [], total: 0, page: 1, limit: 10 })
  const [detail, setDetail] = useState(null)
  const [detailOpen, setDetailOpen] = useState(false)

  const load = async (page = data.page, limit = data.limit, extra = {}) => {
    setLoading(true)
    try {
      const nextStatus = Object.hasOwn(extra, 'status') ? extra.status : status
      const nextNo = Object.hasOwn(extra, 'order_no') ? extra.order_no : orderNo
      const res = await getOrders({
        page,
        limit,
        order_no: nextNo || undefined,
        status: nextStatus || undefined,
      })
      setData(res)
    } catch (err) {
      message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load(1)
  }, [])

  const openDetail = async (record) => {
    try {
      setDetail(await getOrder(record.id))
      setDetailOpen(true)
    } catch (err) {
      message.error(err.message)
    }
  }

  const handleShip = async (record) => {
    try {
      await shipOrder(record.id)
      message.success('已发货')
      load(data.page)
      if (detail?.id === record.id) {
        setDetail(await getOrder(record.id))
      }
    } catch (err) {
      message.error(err.message)
    }
  }

  const handleReturn = async (record) => {
    try {
      await returnOrder(record.id)
      message.success('已退款')
      load(data.page)
      if (detail?.id === record.id) {
        setDetail(await getOrder(record.id))
      }
    } catch (err) {
      message.error(err.message)
    }
  }

  return (
    <div className="page-card">
      <div className="page-toolbar">
        <Space wrap>
          <Input.Search
            allowClear
            defaultValue={orderNo}
            placeholder="搜索订单号"
            onSearch={(value) => {
              setOrderNo(value)
              setSearchParams((prev) => {
                const next = new URLSearchParams(prev)
                if (value) next.set('order_no', value)
                else next.delete('order_no')
                return next
              })
              load(1, data.limit, { order_no: value || undefined })
            }}
            style={{ width: 240 }}
          />
          <Select
            allowClear
            placeholder="订单状态"
            value={status}
            style={{ width: 160 }}
            options={ORDER_STATUS.map((item) => ({ value: item.value, label: item.label }))}
            onChange={(value) => {
              setStatus(value)
              setSearchParams((prev) => {
                const next = new URLSearchParams(prev)
                if (value) next.set('status', value)
                else next.delete('status')
                return next
              })
              load(1, data.limit, { status: value })
            }}
          />
        </Space>
      </div>
      <Table
        rowKey="id"
        loading={loading}
        dataSource={data.items}
        pagination={{
          current: data.page,
          pageSize: data.limit,
          total: data.total,
          showSizeChanger: true,
          onChange: (page, limit) => load(page, limit),
        }}
        columns={[
          { title: '订单号', dataIndex: 'order_no' },
          { title: '金额', dataIndex: 'amount', render: formatMoney },
          {
            title: '订单状态',
            dataIndex: 'status',
            render: (value) => <OrderStatusTag status={value} />,
          },
          {
            title: '支付状态',
            dataIndex: 'payment_method',
            render: (value, record) => <PaymentStatusTag paymentMethod={value} status={record.status} />,
          },
          { title: '下单时间', dataIndex: 'created_at', render: formatTime },
          {
            title: '操作',
            width: 220,
            render: (_, record) => (
              <Space>
                <Button type="link" onClick={() => openDetail(record)}>
                  详情
                </Button>
                {record.status === 'pending_ship' && (
                  <Popconfirm title="确认发货？" onConfirm={() => handleShip(record)}>
                    <Button type="link">发货</Button>
                  </Popconfirm>
                )}
                {(record.status === 'pending_ship' || record.status === 'pending_receive') && (
                  <Popconfirm title="确认退款？" onConfirm={() => handleReturn(record)}>
                    <Button type="link" danger>
                      退款
                    </Button>
                  </Popconfirm>
                )}
              </Space>
            ),
          },
        ]}
      />
      <Drawer title="订单详情" width={560} open={detailOpen} onClose={() => setDetailOpen(false)}>
        {detail && (
          <>
            <Descriptions column={1} bordered size="small">
              <Descriptions.Item label="订单号">{detail.order_no}</Descriptions.Item>
              <Descriptions.Item label="金额">{formatMoney(detail.amount)}</Descriptions.Item>
              <Descriptions.Item label="订单状态">
                <OrderStatusTag status={detail.status} />
              </Descriptions.Item>
              <Descriptions.Item label="支付状态">
                <PaymentStatusTag paymentMethod={detail.payment_method} status={detail.status} />
              </Descriptions.Item>
              <Descriptions.Item label="收货人">{detail.receiver_name}</Descriptions.Item>
              <Descriptions.Item label="地址">{detail.address}</Descriptions.Item>
              <Descriptions.Item label="下单时间">{formatTime(detail.created_at)}</Descriptions.Item>
            </Descriptions>
            <Table
              style={{ marginTop: 16 }}
              rowKey="id"
              pagination={false}
              size="small"
              dataSource={detail.items}
              columns={[
                { title: '商品', dataIndex: 'name' },
                { title: '规格', dataIndex: 'spec', render: (v) => v || '—' },
                { title: '单价', dataIndex: 'unit_price', render: formatMoney },
                { title: '数量', dataIndex: 'quantity', width: 80 },
              ]}
            />
          </>
        )}
      </Drawer>
    </div>
  )
}

