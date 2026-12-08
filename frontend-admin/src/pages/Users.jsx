import { Button, Form, Input, Modal, Popconfirm, Space, Switch, Table, Tag, message } from 'antd'
import { useEffect, useState } from 'react'
import { createUser, deleteUser, getUsers, updateUser } from '../api'
import ImageUpload from '../components/ImageUpload'
import { formatMoney, formatTime } from '../utils/format'

export default function Users() {
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [keyword, setKeyword] = useState('')
  const [data, setData] = useState({ items: [], total: 0, page: 1, limit: 10 })

  const load = async (page = data.page, limit = data.limit, search = keyword) => {
    setLoading(true)
    try {
      const res = await getUsers({ page, limit, keyword: search || undefined })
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

  const openCreate = () => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({ enabled: true })
    setOpen(true)
  }

  const openEdit = (record) => {
    setEditing(record)
    form.setFieldsValue({
      username: record.username,
      password: '',
      nickname: record.nickname,
      phone: record.phone,
      avatar: record.avatar,
      enabled: record.enabled,
    })
    setOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    const payload = { ...values }
    if (editing && !payload.password) {
      delete payload.password
    }
    setSaving(true)
    try {
      if (editing) {
        await updateUser(editing.id, payload)
        message.success('已更新')
      } else {
        await createUser(payload)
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
        <Space>
          <Input.Search
            allowClear
            placeholder="搜索账号 / 昵称"
            onSearch={(value) => {
              setKeyword(value)
              load(1, data.limit, value)
            }}
            style={{ width: 280 }}
          />
        </Space>
        <Button type="primary" onClick={openCreate}>
          新增用户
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
            title: '头像',
            dataIndex: 'avatar',
            width: 80,
            render: (url) =>
              url ? <img src={url} alt="" style={{ width: 40, height: 40, borderRadius: 8, objectFit: 'cover' }} /> : '—',
          },
          { title: '账号', dataIndex: 'username' },
          { title: '昵称', dataIndex: 'nickname', render: (v) => v || '—' },
          { title: '手机号', dataIndex: 'phone', render: (v) => v || '—' },
          { title: '余额', dataIndex: 'balance', render: formatMoney },
          {
            title: '状态',
            dataIndex: 'enabled',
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
                  title="确认删除该用户？"
                  onConfirm={async () => {
                    try {
                      await deleteUser(record.id)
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
        title={editing ? '编辑用户' : '新增用户'}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item name="username" label="登录账号" rules={[{ required: true, message: '请输入账号' }]}>
            <Input />
          </Form.Item>
          <Form.Item
            name="password"
            label="密码"
            rules={editing ? [] : [{ required: true, message: '请输入密码' }]}
            extra={editing ? '不填则不修改密码' : null}
          >
            <Input.Password />
          </Form.Item>
          <Form.Item name="nickname" label="昵称">
            <Input />
          </Form.Item>
          <Form.Item name="phone" label="手机号">
            <Input />
          </Form.Item>
          <Form.Item name="avatar" label="头像">
            <ImageUpload />
          </Form.Item>
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}

