import axios from 'axios'
import { flushTracking, trackingHeaders } from './tracking'

export const api = axios.create({ baseURL: '/api', timeout: 20000 })
export const userToken = () => localStorage.getItem('yd_user_token')
export const refreshUser = () => window.dispatchEvent(new Event('yd-user-change'))
export const refreshCart = () => window.dispatchEvent(new Event('yd-cart-change'))
api.interceptors.request.use(async (config) => {
  if (userToken()) config.headers.Authorization = `Bearer ${userToken()}`
  if (config.method === 'post' && ['/cart', '/orders'].includes(config.url)) {
    await flushTracking()
    Object.assign(config.headers, trackingHeaders())
  }
  return config
})
api.interceptors.response.use((response) => response, (error) => {
  if (error.response?.status === 401 && userToken()) {
    localStorage.removeItem('yd_user_token')
    refreshUser()
  }
  return Promise.reject(error)
})
export const errText = (error) => {
  const detail = error?.response?.data?.detail
  if (Array.isArray(detail)) return detail.map((item) => item.msg || '输入格式不正确').join('；')
  return typeof detail === 'string' ? detail : '暂时无法连接，请稍后重试'
}
export const money = (value) => `¥${Number(value || 0).toFixed(2)}`
export const dateText = (value) => value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—'
export const statusLabels = { pending_payment: '待付款', pending_ship: '待发货', pending_receive: '待收货', pending_review: '待评价', completed: '已完成', cancelled: '已取消', refunding: '退款中', refunded: '已退款' }
export const safeLink = (value) => typeof value === 'string' && (/^\/(?!\/)/.test(value) || /^https?:\/\//i.test(value)) ? value : '/goods'
