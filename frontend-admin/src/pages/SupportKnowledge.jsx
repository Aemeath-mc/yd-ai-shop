import { Alert, Button, Card, Descriptions, Drawer, Form, Input, Modal, Popconfirm, Select, Space, Table, Tag, Upload, message } from 'antd'
import { useEffect, useState } from 'react'
import request from '../api/request'
import { getToken } from '../utils/auth'
import './support.css'

const indexLabels = { queued: '等待处理', parsing: '解析中', embedding: '向量化', indexing: '索引验证', ready: '索引就绪', failed: '失败' }

export default function SupportKnowledge() {
  const [rows, setRows] = useState([])
  const [grants, setGrants] = useState([])
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploadTarget, setUploadTarget] = useState(null)
  const [fileList, setFileList] = useState([])
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState(null)
  const [chunks, setChunks] = useState(null)
  const [searchOpen, setSearchOpen] = useState(false)
  const [question, setQuestion] = useState('')
  const [testVersion, setTestVersion] = useState(null)
  const [results, setResults] = useState(null)
  const [form] = Form.useForm()
  const canManage = grants.includes('support.kb.manage')
  const canPublish = grants.includes('support.kb.publish')
  const load = async () => {
    const data = await request.get('/admin/support/knowledge/documents')
    setRows(data.items || [])
    setDetail(current => current ? data.items.find(row => row.id === current.id) || null : null)
  }
  useEffect(() => {
    request.get('/admin/support/capabilities').then(data => setGrants(data.capabilities)).catch(error => message.error(error.message))
    load().catch(error => message.error(error.message))
    const timer = setInterval(() => load().catch(() => {}), 4000)
    return () => clearInterval(timer)
  }, [])
  const showUpload = row => {
    setUploadTarget(row || null); setFileList([]); form.resetFields()
    if (row) form.setFieldsValue({ title: row.title, category: row.category, scope_key: row.scope_key })
    setUploadOpen(true)
  }
  const upload = async () => {
    const values = await form.validateFields().catch(() => null)
    if (!values) return
    if (!fileList.length) { message.warning('请选择文档'); return }
    setBusy(true)
    const body = new FormData()
    body.append('file', fileList[0].originFileObj || fileList[0])
    for (const [key, value] of Object.entries(values)) if (value) body.append(key, value)
    try {
      await request.post(uploadTarget ? `/admin/support/knowledge/documents/${uploadTarget.id}/versions` : '/admin/support/knowledge/documents', body)
      message.success('原文件已持久保存，已加入离线入库队列'); setUploadOpen(false); await load()
    } catch (error) { message.error(error.message) }
    finally { setBusy(false) }
  }
  const publish = async (version, row) => {
    try { await request.post(`/admin/support/knowledge/versions/${version.id}/publish`, { expected_revision: row.revision }); message.success('已审核发布'); await load() }
    catch (error) { message.error(error.message) }
  }
  const action = async (path, success, method = 'post') => {
    try { await request[method](`/admin/support/knowledge${path}`); message.success(success); await load() }
    catch (error) { message.error(error.message) }
  }
  const viewChunks = async version => {
    try { setChunks(await request.get(`/admin/support/knowledge/versions/${version.id}/chunks`)) }
    catch (error) { message.error(error.message) }
  }
  const download = async version => {
    try {
      const response = await fetch(`/api/admin/support/knowledge/versions/${version.id}/file`, { headers: { Authorization: `Bearer ${getToken()}` } })
      if (!response.ok) throw new Error('原文下载失败')
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = version.filename; anchor.click(); setTimeout(() => URL.revokeObjectURL(url), 3000)
    } catch (error) { message.error(error.message) }
  }
  const test = async () => {
    if (!question.trim()) return
    setBusy(true)
    setResults(null)
    const version = rows.flatMap(row => row.versions).find(item => item.id === testVersion)
    const mode = version && version.index_status !== 'ready' ? 'text' : 'vector'
    try { setResults(await request.post('/admin/support/knowledge/search-test', { question, version_id: testVersion || null, mode })) }
    catch (error) { message.error(error.message) }
    finally { setBusy(false) }
  }
  const columns = [
    { title: '知识文档', dataIndex: 'title', render: (_, row) => <Button type="link" onClick={() => setDetail(row)}>{row.title}</Button> },
    { title: '分类 / 范围', render: (_, row) => <>{row.category}<br /><small>{row.scope_key}</small></> },
    { title: '发布状态', render: (_, row) => <Tag color={row.enabled && row.active_version_id ? 'green' : 'default'}>{!row.enabled ? '已禁用' : row.active_version_id ? '已发布' : '待发布'}</Tag> },
    { title: '最新版本', render: (_, row) => { const version = row.versions?.[0]; return version ? <><div>v{version.version_no} · {version.filename}</div><Tag color={version.index_status === 'failed' ? 'red' : version.index_status === 'ready' ? 'green' : 'blue'}>{indexLabels[version.index_status]}</Tag>{version.job?.error && <p className="knowledge-error">{version.job.error}</p>}</> : '—' } },
    { title: '操作', render: (_, row) => <Space><Button size="small" onClick={() => setDetail(row)}>管理</Button>{canManage && <Button size="small" onClick={() => showUpload(row)}>新版本</Button>}</Space> },
  ]
  return <Card title="客服知识库" extra={<Space><Button onClick={() => { setResults(null); setSearchOpen(true) }}>检索测试</Button>{canManage && <Button type="primary" onClick={() => showUpload(null)}>上传文档</Button>}</Space>}><Alert type="info" showIcon message="原文离线保存 → 后台解析与向量入库 → 审核发布。仅已发布、启用且在有效期内的资料用于客服回答。" style={{ marginBottom: 20 }} /><Table rowKey="id" columns={columns} dataSource={rows} pagination={{ pageSize: 10 }} scroll={{ x: 800 }} /><Modal title={uploadTarget ? '上传知识新版本' : '上传客服知识'} open={uploadOpen} onCancel={() => setUploadOpen(false)} onOk={upload} confirmLoading={busy} okText="保存并离线入库" cancelText="取消"><Form form={form} layout="vertical" initialValues={{ category: '通用服务', scope_key: 'all' }}><Form.Item name="title" label="文档标题" rules={[{ required: true, whitespace: true, max: 200 }]}><Input disabled={!!uploadTarget} /></Form.Item><Form.Item name="category" label="知识分类" rules={[{ max: 64 }]}><Input disabled={!!uploadTarget} /></Form.Item><Form.Item name="scope_key" label="适用范围" extra="all、goods:商品ID 或 category:分类ID"><Input disabled={!!uploadTarget} /></Form.Item><Form.Item name="source" label="来源说明" rules={[{ max: 500 }]}><Input placeholder="如：经运营审核的服务手册" /></Form.Item><Form.Item name="valid_from" label="生效时间（可选）"><Input type="datetime-local" /></Form.Item><Form.Item name="valid_to" label="失效时间（可选）"><Input type="datetime-local" /></Form.Item><Form.Item label="原文文件（最多20MB）" required><Upload beforeUpload={file => { if (file.size > 20 * 1024 * 1024) { message.error('文件不能超过20MB'); return Upload.LIST_IGNORE } return false }} fileList={fileList} onChange={({ fileList: files }) => setFileList(files.slice(-1))} maxCount={1} accept=".txt,.md,.pdf,.docx"><Button>选择TXT / Markdown / DOCX / 文字PDF</Button></Upload></Form.Item></Form></Modal><Drawer width={760} title={detail?.title} open={!!detail} onClose={() => setDetail(null)} extra={detail && canPublish && <Space><Button disabled={!detail.enabled} onClick={() => action(`/documents/${detail.id}/disable`, '已立即禁用')}>禁用</Button><Popconfirm title="删除此知识及所有版本？" description="删除后立即停止召回，后台异步清理原文和向量。" onConfirm={() => action(`/documents/${detail.id}`, '已删除', 'delete')}><Button danger>删除</Button></Popconfirm></Space>}>{detail && <><Descriptions size="small" column={1} items={[{ key: 'category', label: '分类', children: detail.category }, { key: 'scope', label: '适用范围', children: detail.scope_key }, { key: 'revision', label: '发布修订号', children: detail.revision }]} />{detail.versions.map(version => <section className="knowledge-version" key={version.id}><h3>v{version.version_no} · {version.filename}</h3><p>原文件已保存 · {(version.size / 1024).toFixed(1)} KB · {new Date(version.created_at).toLocaleString('zh-CN')}</p><p><Tag color={version.index_status === 'ready' ? 'green' : 'blue'}>{indexLabels[version.index_status]}</Tag><Tag>{version.review_status === 'published' ? '已发布' : version.review_status === 'retired' ? '历史版本' : '待审核'}</Tag>尝试 {version.job?.attempts || 0} 次</p>{version.job?.error && <Alert type="error" message={version.job.error} style={{ marginBottom: 12 }} />}<Space wrap><Button onClick={() => download(version)}>下载原文</Button><Button onClick={() => viewChunks(version)}>查看切片</Button>{canPublish && version.index_status === 'ready' && <Popconfirm title="确认资料和适用范围正确并发布？" onConfirm={() => publish(version, detail)}><Button type="primary">{version.review_status === 'published' ? '重新启用' : '审核发布'}</Button></Popconfirm>}{canManage && version.job?.status === 'failed' && <Button onClick={() => action(`/jobs/${version.job.id}/retry`, '已加入重试队列')}>重试</Button>}{canManage && version.review_status !== 'published' && <Button onClick={() => action(`/versions/${version.id}/reindex`, '已加入重建队列')}>重新入库</Button>}</Space></section>)}</>}</Drawer><Drawer title="原文切片与出处" width={700} open={!!chunks} onClose={() => setChunks(null)}>{chunks && <><p>{chunks.version.title} · v{chunks.version.version_no} · 共{chunks.items.length}片</p>{chunks.items.map(chunk => <article key={chunk.id} className="knowledge-chunk"><strong>片段 {chunk.ordinal + 1}{chunk.page ? ` · 第${chunk.page}页` : ''}</strong><p>{chunk.content}</p></article>)}</>}</Drawer>
    <Modal title="知识检索测试" open={searchOpen} width={760} onCancel={() => setSearchOpen(false)} onOk={test} okText="开始检索" cancelText="关闭" confirmLoading={busy}>
      <Alert type="info" message="默认只查正式发布的资料。选定版本后，仅供后台审核：索引就绪时使用语义检索，否则按原文字词查找，不调用模型。" style={{ marginBottom: 16 }} />
      <Select allowClear placeholder="正式发布知识（默认） / 选择版本" style={{ width: '100%', marginBottom: 12 }} value={testVersion}
        onChange={value => { setTestVersion(value); setResults(null) }} options={rows.flatMap(row => row.versions.map(version => ({ value: version.id,
          label: `${row.title} v${version.version_no} · ${version.id.slice(0, 8)}（${version.index_status === 'ready' ? '语义检索' : '原文查找'}）` })))} />
      <Input.TextArea value={question} onChange={event => { setQuestion(event.target.value); setResults(null) }} placeholder="输入客服问题" maxLength={1000} />
      {results && <p>{results.mode === 'text' ? '本地原文查找（非语义检索）' : '语义检索'} · 命中 {results.items.length} 个片段</p>}
      {results?.items.map(item => <article className="knowledge-chunk" key={item.chunk_id}><strong>{item.title} v{item.version} · {results.mode === 'text'
        ? `命中字词：${item.matched_terms.join('、')}` : `相似度 ${item.score.toFixed(3)}`}</strong><p>{item.content}</p></article>)}
    </Modal></Card>
}
