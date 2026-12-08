import { Button, Form, Input, InputNumber, Modal, Popconfirm, Space, Switch, Table, Tag, message } from 'antd'
import { useEffect, useState } from 'react'
import { createBanner, deleteBanner, getBanners, updateBanner } from '../api'
import ImageUpload from '../components/ImageUpload'
import { formatTime } from '../utils/format'

export default function Banners() {
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [data, setData] = useState({ items: [], total: 0, page: 1, limit: 10 })

  const load = async (page = data.page, limit = data.limit) => {
    setLoading(true)
    try {
      setData(await getBanners({ page, limit }))
    } catch (err) {
      message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load(1)
  }, [])

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({ sort: 0, is_enabled: true })
    setOpen(true)
  }

  const openEdit = (record) => {
    setEditing(record)
    form.setFieldsValue(record)
    setOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    setSaving(true)
    try {
      if (editing) {
        await updateBanner(editing.id, values)
        message.success('已更新')
      } else {
        await createBanner(values)
        message.success('已创建')
      }
      setOpen(false)
      load(editing ? data.page : 1)
    } catch (err) {
      message.error(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="page-card">
      <div className="page-toolbar">
        <div />
        <Button type="primary" onClick={openCreate}>
          新增轮播图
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
            title: '图片',
            dataIndex: 'image_url',
            render: (url) =>
              url ? <img src={url} alt="" style={{ width: 120, height: 56, objectFit: 'cover', borderRadius: 8 }} /> : '—',
          },
          { title: '跳转链接', dataIndex: 'link_url', render: (v) => v || '—' },
          { title: '排序', dataIndex: 'sort', width: 80 },
          {
            title: '状态',
            dataIndex: 'is_enabled',
            render: (v) => (v ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>),
          },
          { title: '创建时间', dataIndex: 'create_time', render: formatTime },
          {
            title: '操作',
            width: 160,
            render: (_, record) => (
              <Space>
                <Button type="link" onClick={() => openEdit(record)}>
                  编辑
                </Button>
                <Popconfirm
                  title="确认删除该轮播图？"
                  onConfirm={async () => {
                    try {
                      await deleteBanner(record.id)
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
      <Modal
        title={editing ? '编辑轮播图' : '新增轮播图'}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item name="image_url" label="图片" rules={[{ required: true, message: '请上传图片' }]}>
            <ImageUpload />
          </Form.Item>
          <Form.Item name="link_url" label="跳转链接">
            <Input placeholder="可选" />
          </Form.Item>
          <Form.Item name="sort" label="排序">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="is_enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

