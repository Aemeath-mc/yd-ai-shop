import { MinusCircleOutlined, PlusOutlined } from '@ant-design/icons'
import { Button, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Switch, Table, Tag, message } from 'antd'
import { useEffect, useMemo, useState } from 'react'
import { createCategory, deleteCategory, getCategories, updateCategory } from '../api'
import ImageUpload from '../components/ImageUpload'
import { collectTreeKeys, normalizeTree } from '../utils/format'

function formatAttrs(attrs) {
  if (!attrs?.length) return '—'
  return attrs.map((item) => `${item.name}：${(item.values || []).join('、')}`).join('；')
}

export default function Categories() {
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [items, setItems] = useState([])
  const [expandedKeys, setExpandedKeys] = useState([])
  const parentId = Form.useWatch('parent_id', form)

  const load = async () => {
    setLoading(true)
    try {
      const res = await getCategories()
      const next = normalizeTree(res.items || [])
      setItems(next)
      setExpandedKeys(collectTreeKeys(next))
    } catch (err) {
      message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const parentOptions = useMemo(
    () => items.map((item) => ({ value: item.id, label: item.name })),
    [items],
  )

  const openCreate = (parent = null) => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({
      parent_id: parent?.id,
      sort: 0,
      is_enabled: true,
      filter_attrs: parent ? [{ name: '', values: [] }] : [],
    })
    setOpen(true)
  }

  const openEdit = (record) => {
    setEditing(record)
    form.setFieldsValue({
      name: record.name,
      parent_id: record.parent_id,
      image_url: record.image_url,
      sort: record.sort,
      is_enabled: record.is_enabled,
      filter_attrs: record.filter_attrs?.length ? record.filter_attrs : [],
    })
    setOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    const payload = {
      ...values,
      parent_id: values.parent_id || null,
      filter_attrs: values.parent_id
        ? (values.filter_attrs || []).filter((item) => item?.name)
        : null,
    }
    setSaving(true)
    try {
      if (editing) {
        await updateCategory(editing.id, payload)
        message.success('已更新')
      } else {
        await createCategory(payload)
        message.success('已创建')
      }
      setOpen(false)
      load()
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
        <Button type="primary" onClick={() => openCreate()}>
          新增一级分类
        </Button>
      </div>
      <Table
        rowKey="id"
        className="category-table"
        loading={loading}
        dataSource={items}
        pagination={false}
        indentSize={24}
        rowClassName={(record) => (record.level === 1 ? 'category-row-parent' : 'category-row-child')}
        expandable={{
          expandedRowKeys: expandedKeys,
          onExpandedRowsChange: setExpandedKeys,
        }}
        columns={[
          {
            title: '分类',
            dataIndex: 'name',
            minWidth: 280,
            render: (name, record) => (
              <div className="category-cell">
                {record.image_url ? (
                  <img src={record.image_url} alt="" className="category-thumb" />
                ) : (
                  <span className="category-thumb is-empty">无图</span>
                )}
                <span className="category-name">{name}</span>
                {record.level === 1 ? <Tag color="red">一级</Tag> : <Tag>二级</Tag>}
              </div>
            ),
          },
          { title: '上级', dataIndex: 'parent_name', render: (v) => v || '—' },
          { title: '筛选属性', dataIndex: 'filter_attrs', ellipsis: true, render: formatAttrs },
          { title: '排序', dataIndex: 'sort', width: 80 },
          {
            title: '启用',
            dataIndex: 'is_enabled',
            width: 80,
            render: (v) => (v ? <Tag color="green">是</Tag> : <Tag>否</Tag>),
          },
          {
            title: '操作',
            width: 220,
            render: (_, record) => (
              <Space>
                {record.level === 1 && (
                  <Button type="link" onClick={() => openCreate(record)}>
                    加子分类
                  </Button>
                )}
                <Button type="link" onClick={() => openEdit(record)}>
                  编辑
                </Button>
                <Popconfirm
                  title="确认删除该分类？"
                  onConfirm={async () => {
                    try {
                      await deleteCategory(record.id)
                      message.success('已删除')
                      load()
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
        title={editing ? '编辑分类' : parentId ? '新增二级分类' : '新增一级分类'}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        width={640}
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="分类名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input maxLength={50} />
          </Form.Item>
          <Form.Item name="parent_id" label="上级分类">
            <Select
              allowClear
              placeholder="不选则为一级分类"
              options={parentOptions.filter((item) => item.value !== editing?.id)}
            />
          </Form.Item>
          <Form.Item name="image_url" label="分类图片">
            <ImageUpload />
          </Form.Item>
          <Form.Item name="sort" label="排序">
            <InputNumber min={0} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="is_enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
          {parentId ? (
            <Form.List name="filter_attrs">
              {(fields, { add, remove }) => (
                <div>
                  <div style={{ marginBottom: 8 }}>筛选属性（仅二级分类）</div>
                  {fields.map((field) => (
                    <Space key={field.key} align="baseline" style={{ display: 'flex', marginBottom: 8 }}>
                      <Form.Item {...field} name={[field.name, 'name']} rules={[{ required: true, message: '属性名' }]}>
                        <Input placeholder="属性名，如颜色" />
                      </Form.Item>
                      <Form.Item {...field} name={[field.name, 'values']} rules={[{ required: true, message: '可选值' }]}>
                        <Select mode="tags" placeholder="可选值，回车添加" style={{ minWidth: 240 }} />
                      </Form.Item>
                      <MinusCircleOutlined onClick={() => remove(field.name)} />
                    </Space>
                  ))}
                  <Button type="dashed" onClick={() => add()} icon={<PlusOutlined />} block>
                    添加筛选属性
                  </Button>
                </div>
              )}
            </Form.List>
          ) : null}
        </Form>
      </Modal>
    </div>
  )
}

