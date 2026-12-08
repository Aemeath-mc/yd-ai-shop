import { Button, Cascader, Input, Popconfirm, Space, Switch, Table, message } from 'antd'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { deleteGoods, getCategories, getGoodsList, updateGoods } from '../api'
import { formatMoney, toCategoryOptions } from '../utils/format'

export default function Goods() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [keyword, setKeyword] = useState('')
  const [categoryId, setCategoryId] = useState()
  const [options, setOptions] = useState([])
  const [data, setData] = useState({ items: [], total: 0, page: 1, limit: 10 })

  const load = async (page = data.page, limit = data.limit, extra = {}) => {
    setLoading(true)
    try {
      const res = await getGoodsList({
        page,
        limit,
        keyword: Object.hasOwn(extra, 'keyword') ? extra.keyword : (keyword || undefined),
        category_id: Object.hasOwn(extra, 'category_id') ? extra.category_id : categoryId,
      })
      setData(res)
    } catch (err) {
      message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    getCategories()
      .then((res) => setOptions(toCategoryOptions(res.items || [])))
      .catch((err) => message.error(err.message))
    load(1)
  }, [])

  return (
    <div className="page-card">
      <div className="page-toolbar">
        <Space wrap>
          <Input.Search
            allowClear
            placeholder="搜索商品名称"
            onSearch={(value) => {
              setKeyword(value)
              load(1, data.limit, { keyword: value || undefined })
            }}
            style={{ width: 240 }}
          />
          <Cascader
            allowClear
            changeOnSelect
            options={options}
            placeholder="全部分类"
            style={{ width: 240 }}
            onChange={(value) => {
              const id = value?.length ? value[value.length - 1] : undefined
              setCategoryId(id)
              load(1, data.limit, { category_id: id })
            }}
          />
        </Space>
        <Button type="primary" onClick={() => navigate('/goods/new')}>
          发布商品
        </Button>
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
          {
            title: '封面',
            dataIndex: 'cover_url',
            width: 90,
            render: (url) =>
              url ? <img src={url} alt="" style={{ width: 56, height: 56, objectFit: 'cover', borderRadius: 8 }} /> : '—',
          },
          { title: '名称', dataIndex: 'name' },
          { title: '最低价', dataIndex: 'min_price', render: (v) => (v == null ? '—' : formatMoney(v)) },
          { title: '销量', dataIndex: 'sales', width: 90 },
          {
            title: '上架',
            dataIndex: 'is_on_shelf',
            width: 90,
            render: (value, record) => (
              <Switch
                checked={value}
                onChange={async (checked) => {
                  try {
                    await updateGoods(record.id, { is_on_shelf: checked })
                    message.success(checked ? '已上架' : '已下架')
                    load(data.page)
                  } catch (err) {
                    message.error(err.message)
                  }
                }}
              />
            ),
          },
          {
            title: '操作',
            width: 160,
            render: (_, record) => (
              <Space>
                <Button type="link" onClick={() => navigate(`/goods/${record.id}/edit`)}>
                  编辑
                </Button>
                <Popconfirm
                  title="确认删除该商品？"
                  onConfirm={async () => {
                    try {
                      await deleteGoods(record.id)
                      message.success('已删除')
                      load(data.page)
                    } catch (err) {
                      message.error(err.message)
                    }
                  }}
                >
                  <Button type="link" danger>
                    删除
                  </Button>
                </Popconfirm>
              </Space>
            ),
          },
        ]}
      />
    </div>
  )
}

