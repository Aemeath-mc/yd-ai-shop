import { MinusCircleOutlined, PlusOutlined } from '@ant-design/icons'
import { Button, Cascader, Form, Input, InputNumber, Select, Space, Spin, Switch, Table, message } from 'antd'
import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { createGoods, getCategories, getGoods, updateGoods } from '../api'
import ImageUpload from '../components/ImageUpload'
import MarkdownEditor from '../components/MarkdownEditor'
import { findCategoryPath, mergeSkus, toCategoryOptions } from '../utils/format'

export default function GoodsForm() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(!!id)
  const [saving, setSaving] = useState(false)
  const [options, setOptions] = useState([])
  const skus = Form.useWatch('skus', form) || []

  useEffect(() => {
    const boot = async () => {
      try {
        const cateRes = await getCategories()
        const items = cateRes.items || []
        setOptions(toCategoryOptions(items))
        if (id) {
          const goods = await getGoods(id)
          form.setFieldsValue({
            ...goods,
            category_id: findCategoryPath(items, goods.category_id),
            specs: goods.specs?.length ? goods.specs : [],
            skus: goods.skus?.length ? goods.skus : [],
            gallery_urls: goods.gallery_urls || [],
          })
        } else {
          form.setFieldsValue({
            is_on_shelf: true,
            specs: [],
            skus: [{ spec: '', price: 0, original_price: null, stock: 0 }],
            gallery_urls: [],
          })
        }
      } catch (err) {
        message.error(err.message)
      } finally {
        setLoading(false)
      }
    }
    boot()
  }, [id])

  const generateSkus = () => {
    const specs = form.getFieldValue('specs') || []
    const current = form.getFieldValue('skus') || []
    const next = mergeSkus(specs, current)
    if (!next.length) {
      message.warning('请先填写规格名和可选值')
      return
    }
    form.setFieldsValue({ skus: next })
    message.success(`已生成 ${next.length} 条 SKU`)
  }

  const submit = async () => {
    const values = await form.validateFields()
    const categoryId = Array.isArray(values.category_id)
      ? values.category_id[values.category_id.length - 1]
      : values.category_id
    const specs = (values.specs || []).filter((item) => item?.name && item?.values?.length)
    const payload = {
      name: values.name,
      subtitle: values.subtitle,
      category_id: categoryId,
      cover_url: values.cover_url,
      gallery_urls: values.gallery_urls,
      detail_html: values.detail_html,
      specs: specs.length ? specs : null,
      skus: (values.skus || []).map((sku) => ({
        spec: sku.spec || '',
        price: sku.price,
        original_price: sku.original_price,
        stock: sku.stock ?? 0,
      })),
      is_on_shelf: values.is_on_shelf,
    }
    setSaving(true)
    try {
      if (id) {
        await updateGoods(id, payload)
        message.success('商品已更新')
      } else {
        await createGoods(payload)
        message.success('商品已发布')
      }
      navigate('/goods')
    } catch (err) {
      message.error(err.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <div className="page-card" style={{ textAlign: 'center', padding: 80 }}>
        <Spin size="large" />
      </div>
    )
  }

  return (
    <div className="page-card">
      <h2 style={{ marginTop: 0 }}>{id ? '编辑商品' : '发布商品'}</h2>
      <Form form={form} layout="vertical" style={{ maxWidth: 960 }}>
        <Form.Item name="name" label="商品名称" rules={[{ required: true, message: '请输入名称' }]}>
          <Input maxLength={100} />
        </Form.Item>
        <Form.Item name="subtitle" label="副标题">
          <Input maxLength={200} />
        </Form.Item>
        <Form.Item name="category_id" label="二级分类" rules={[{ required: true, message: '请选择二级分类' }]}>
          <Cascader options={options} placeholder="商品只能挂二级分类" />
        </Form.Item>
        <Form.Item name="cover_url" label="封面图">
          <ImageUpload />
        </Form.Item>
        <Form.Item name="gallery_urls" label="商品图集">
          <ImageUpload maxCount={9} />
        </Form.Item>
        <Form.Item name="is_on_shelf" label="上架" valuePropName="checked">
          <Switch />
        </Form.Item>

        <div style={{ fontWeight: 600, marginBottom: 8 }}>规格</div>
        <Form.List name="specs">
          {(fields, { add, remove }) => (
            <>
              {fields.map((field) => (
                <Space key={field.key} align="baseline" style={{ display: 'flex', marginBottom: 8 }}>
                  <Form.Item {...field} name={[field.name, 'name']} rules={[{ required: true, message: '规格名' }]}>
                    <Input placeholder="规格名，如颜色" />
                  </Form.Item>
                  <Form.Item {...field} name={[field.name, 'values']} rules={[{ required: true, message: '可选值' }]}>
                    <Select mode="tags" placeholder="可选值，回车添加" style={{ minWidth: 260 }} />
                  </Form.Item>
                  <MinusCircleOutlined onClick={() => remove(field.name)} />
                </Space>
              ))}
              <Space style={{ marginBottom: 16 }}>
                <Button type="dashed" onClick={() => add({ name: '', values: [] })} icon={<PlusOutlined />}>
                  添加规格
                </Button>
                <Button onClick={generateSkus}>根据规格生成 SKU</Button>
              </Space>
            </>
          )}
        </Form.List>

        <div style={{ fontWeight: 600, marginBottom: 8 }}>SKU</div>
        <Form.List name="skus">
          {(fields, { add, remove }) => (
            <>
              <Table
                pagination={false}
                size="small"
                rowKey={(row) => row.key}
                dataSource={fields}
                columns={[
                  {
                    title: '规格组合',
                    render: (_, field) => (
                      <Form.Item name={[field.name, 'spec']} style={{ margin: 0 }}>
                        <Input placeholder="无规格可留空" />
                      </Form.Item>
                    ),
                  },
                  {
                    title: '售价',
                    width: 140,
                    render: (_, field) => (
                      <Form.Item
                        name={[field.name, 'price']}
                        style={{ margin: 0 }}
                        rules={[{ required: true, message: '必填' }]}
                      >
                        <InputNumber min={0} precision={2} style={{ width: '100%' }} />
                      </Form.Item>
                    ),
                  },
                  {
                    title: '原价',
                    width: 140,
                    render: (_, field) => (
                      <Form.Item name={[field.name, 'original_price']} style={{ margin: 0 }}>
                        <InputNumber min={0} precision={2} style={{ width: '100%' }} />
                      </Form.Item>
                    ),
                  },
                  {
                    title: '库存',
                    width: 120,
                    render: (_, field) => (
                      <Form.Item name={[field.name, 'stock']} style={{ margin: 0 }}>
                        <InputNumber min={0} precision={0} style={{ width: '100%' }} />
                      </Form.Item>
                    ),
                  },
                  {
                    title: '',
                    width: 50,
                    render: (_, field) => <MinusCircleOutlined onClick={() => remove(field.name)} />,
                  },
                ]}
              />
              <Button
                type="dashed"
                style={{ marginTop: 8, marginBottom: 24 }}
                onClick={() => add({ spec: '', price: 0, original_price: null, stock: 0 })}
                icon={<PlusOutlined />}
              >
                添加 SKU
              </Button>
            </>
          )}
        </Form.List>

        <Form.Item name="detail_html" label="商品详情（Markdown）">
          <MarkdownEditor />
        </Form.Item>

        <Space>
          <Button type="primary" loading={saving} onClick={submit}>
            {id ? '保存' : '发布'}
          </Button>
          <Button onClick={() => navigate('/goods')}>取消</Button>
        </Space>
      </Form>
    </div>
  )
}

