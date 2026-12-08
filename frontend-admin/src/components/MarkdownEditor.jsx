import { PictureOutlined } from '@ant-design/icons'
import MDEditor, { commands } from '@uiw/react-md-editor'
import '@uiw/react-md-editor/markdown-editor.css'
import '@uiw/react-markdown-preview/markdown.css'
import { message } from 'antd'
import { uploadFile } from '../api'

export default function MarkdownEditor({ value, onChange, height = 420 }) {
  const uploadCommand = {
    name: 'qiniu-image',
    keyCommand: 'qiniu-image',
    buttonProps: { 'aria-label': '上传图片', title: '上传图片到七牛云' },
    icon: <PictureOutlined />,
    execute: (state, api) => {
      const input = document.createElement('input')
      input.type = 'file'
      input.accept = 'image/jpeg,image/png,image/gif,image/webp'
      input.onchange = async () => {
        const file = input.files?.[0]
        if (!file) return
        try {
          const res = await uploadFile(file)
          api.replaceSelection(`![${file.name}](${res.url})\n`)
        } catch (err) {
          message.error(err.message || '图片上传失败')
        }
      }
      input.click()
    },
  }

  return (
    <div className="md-editor-wrap" data-color-mode="light">
      <MDEditor
        value={value || ''}
        onChange={(next) => onChange?.(next || '')}
        height={height}
        commands={[...commands.getCommands(), commands.divider, uploadCommand]}
      />
    </div>
  )
}

