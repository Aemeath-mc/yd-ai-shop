import { Button, Form, Input, InputNumber, Modal, Popconfirm, Space, Switch, Table, Tag, TreeSelect, message } from 'antd'
import { useEffect, useMemo, useState } from 'react'
import { createRegion, deleteRegion, getRegions, updateRegion } from '../api'
import { collectTreeKeys, flattenRegions, normalizeTree } from '../utils/format'
import {
  filterRegionTree,
  getRegionsCache,
  removeRegionCache,
  setRegionsCache,
  upsertRegionCache,
} from '../utils/regionsCache'

const LEVEL_MAP = {
  1: { label: '省', color: 'blue' },
  2: { label: '市', color: 'green' },
  3: { label: '区', color: 'gold' },
}

export default function Regions() {
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(() => !getRegionsCache())
  const [saving, setSaving] = useState(false)
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [keyword, setKeyword] = useState('')
  const [allItems, setAllItems] = useState(() => normalizeTree(getRegionsCache() || []))
  const [items, setItems] = useState(() => normalizeTree(getRegionsCache() || []))
  const [expandedKeys, setExpandedKeys] = useState([])

  const applyTree = (tree, search = keyword) => {
    const next = normalizeTree(tree)
    setAllItems(next)
    const view = filterRegionTree(next, search)
    setItems(view)
    setExpandedKeys(search ? collectTreeKeys(view) : [])
    return next
  }

  const load = async (search = keyword, { force = false } = {}) => {
    if (!force) {
      const cached = getRegionsCache()
      if (cached) {
        applyTree(cached, search)
        return
      }
    }
    setLoading(true)
    try {
      const res = await getRegions()
      const next = applyTree(res.items || [], search)
      setRegionsCache(next)
    } catch (err) {
      message.error(err.message)
    } finally {
      setLoading(false)
    }
  }

  const syncCache = (next) => {
    if (!next) {
      load(keyword, { force: true })
      return
    }
    applyTree(next, keyword)
  }

  useEffect(() => {
    if (getRegionsCache()) return
    load()
  }, [])

  const treeData = useMemo(() => flattenRegions(allItems, editing?.id), [allItems, editing])

  const openCreate = (parent = null) => {
    setEditing(null)
    form.resetFields()
    form.setFieldsValue({
      parent_id: parent?.id,
      sort: 0,
      is_enabled: true,
    })
    setOpen(true)
  }

  const openEdit = (record) => {
    setEditing(record)
    form.setFieldsValue({
      name: record.name,
      parent_id: record.parent_id,
      adcode: record.adcode,
      sort: record.sort,
      is_enabled: record.is_enabled,
    })
    setOpen(true)
  }

  const submit = async () => {
    const values = await form.validateFields()
    const payload = { ...values, parent_id: values.parent_id || null }
    setSaving(true)
    try {
      const record = editing
        ? await updateRegion(editing.id, payload)
        : await createRegion(payload)
      message.success(editing ? '已更新' : '已创建')
      setOpen(false)
      syncCache(upsertRegionCache(record, allItems))
    } catch (err) {
      message.error(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="page-card">
      <div className="page-toolbar">
        <Input.Search
          allowClear
          placeholder="搜索区划名称"
          onSearch={(value) => {
            setKeyword(value)
            load(value)
          }}
          style={{ width: 260 }}
        />
        <Button type="primary" onClick={() => openCreate()}>
          新增省级
        </Button>
      </div>
      <Table
        rowKey="id"
        loading={loading}
        dataSource={items}
        pagination={false}
        expandable={{
          expandedRowKeys: expandedKeys,
          onExpandedRowsChange: setExpandedKeys,
        }}
        columns={[
          { title: '名称', dataIndex: 'name' },
          {
            title: '级别',
            dataIndex: 'level',
            width: 90,
            render: (level) => {
              const item = LEVEL_MAP[level] || { label: level, color: 'default' }
              return <Tag color={item.color}>{item.label}</Tag>
            },
          },
          { title: '上级', dataIndex: 'parent_name', render: (v) => v || '—' },
          { title: '区划代码', dataIndex: 'adcode', render: (v) => v || '—' },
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
                {record.level < 3 && (
                  <Button type="link" onClick={() => openCreate(record)}>
                    加下级
                  </Button>
                )}
                <Button type="link" onClick={() => openEdit(record)}>
                  编辑
                </Button>
                <Popconfirm
                  title="确认删除该区划？"
                  onConfirm={async () => {
                    try {
                      await deleteRegion(record.id)
                      message.success('已删除')
                      syncCache(removeRegionCache(record.id, allItems))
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
        title={editing ? '编辑区划' : '新增区划'}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={submit}
        confirmLoading={saving}
        destroyOnHidden
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input maxLength={50} />
          </Form.Item>
          <Form.Item name="parent_id" label="上级区划">
            <TreeSelect
              allowClear
              treeData={treeData}
              placeholder="不选则为省级"
              treeDefaultExpandAll={false}
              showSearch
              treeNodeFilterProp="title"
            />
          </Form.Item>
          <Form.Item name="adcode" label="行政区划代码">
            <Input maxLength={12} />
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

