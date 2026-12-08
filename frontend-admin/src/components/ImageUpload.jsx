import { PlusOutlined } from '@ant-design/icons'
import { Image, Upload, message } from 'antd'
import { useEffect, useMemo, useState } from 'react'
import { uploadFile } from '../api'

const ACCEPT = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']

function toUrls(value) {
  if (Array.isArray(value)) return value.filter(Boolean)
  return value ? [value] : []
}

function toFileList(value) {
  return toUrls(value).map((url, index) => ({
    uid: `${url}-${index}`,
    name: url.split('/').pop() || `image-${index}`,
    status: 'done',
    url,
  }))
}

export default function ImageUpload({ value, onChange, maxCount = 1 }) {
  const [fileList, setFileList] = useState(() => toFileList(value))
  const [preview, setPreview] = useState({ open: false, url: '' })
  const multiple = maxCount > 1

  const valueKey = useMemo(() => JSON.stringify(toUrls(value)), [value])

  useEffect(() => {
    const current = fileList
      .filter((item) => item.status === 'done')
      .map((item) => item.response?.url || item.url)
      .filter(Boolean)
    const next = toUrls(value)
    if (JSON.stringify(current) !== JSON.stringify(next)) {
      setFileList(toFileList(value))
    }
  }, [valueKey])

  const emitChange = (list) => {
    const urls = list
      .filter((item) => item.status === 'done')
      .map((item) => item.response?.url || item.url)
      .filter(Boolean)
    onChange?.(multiple ? urls : urls[0])
  }

  const customRequest = async ({ file, onSuccess, onError }) => {
    try {
      const res = await uploadFile(file)
      onSuccess(res)
    } catch (err) {
      message.error(err.message || '上传失败')
      onError(err)
    }
  }

  return (
    <>
      <Upload
        accept={ACCEPT.join(',')}
        listType="picture-card"
        fileList={fileList}
        maxCount={maxCount}
        multiple={multiple}
        beforeUpload={(file) => {
          if (!ACCEPT.includes(file.type)) {
            message.error('仅支持 jpg / png / gif / webp')
            return Upload.LIST_IGNORE
          }
          return true
        }}
        customRequest={customRequest}
        onChange={({ fileList: next }) => {
          const withPreview = next.map((item) => {
            const nextItem = { ...item }
            if (!nextItem.url && !nextItem.thumbUrl && nextItem.originFileObj) {
              nextItem.thumbUrl = URL.createObjectURL(nextItem.originFileObj)
            }
            if (nextItem.status === 'done' && nextItem.response?.url) {
              nextItem.url = nextItem.response.url
            }
            return nextItem
          })
          setFileList(withPreview)
          emitChange(withPreview)
        }}
        onPreview={(file) => {
          const url = file.url || file.thumbUrl || file.response?.url
          if (url) setPreview({ open: true, url })
        }}
      >
        {fileList.length >= maxCount ? null : (
          <div>
            <PlusOutlined />
            <div style={{ marginTop: 8 }}>上传图片</div>
          </div>
        )}
      </Upload>
      <Image
        src={preview.url}
        style={{ display: 'none' }}
        preview={{
          visible: preview.open,
          src: preview.url,
          onVisibleChange: (visible) => setPreview((prev) => ({ ...prev, open: visible })),
        }}
      />
    </>
  )
}

