import { AppstoreOutlined, DashboardOutlined, EnvironmentOutlined, LogoutOutlined, PictureOutlined, ProfileOutlined, ShoppingOutlined, UserOutlined, CustomerServiceOutlined, BookOutlined, BarChartOutlined } from '@ant-design/icons'
import { Avatar, Dropdown, Layout, Menu, Tag } from 'antd'
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { clearAuth, getAvatarUrl, getToken, getUsername } from '../utils/auth'
import { useEffect, useState } from 'react'
import request from '../api/request'

const items = [
  { key: '/', icon: <DashboardOutlined />, label: '数据看板' },
  { key: '/analytics', icon: <BarChartOutlined />, label: '经营分析中心' },
  { key: '/categories', icon: <AppstoreOutlined />, label: '商品分类' },
  { key: '/goods', icon: <ShoppingOutlined />, label: '商品管理' },
  { key: '/orders', icon: <ProfileOutlined />, label: '订单管理' },
  { key: '/banners', icon: <PictureOutlined />, label: '轮播图' },
  { key: '/users', icon: <UserOutlined />, label: '用户管理' },
  { key: '/regions', icon: <EnvironmentOutlined />, label: '省市区' },
  { key: '/support', icon: <CustomerServiceOutlined />, label: '坐席工作台' },
  { key: '/knowledge', icon: <BookOutlined />, label: '知识库' },
]

export default function AdminLayout() {
  const [capabilities, setCapabilities] = useState([])
  const navigate = useNavigate()
  const location = useLocation()
  useEffect(() => { request.get('/admin/support/capabilities').then(data => setCapabilities(data.capabilities)).catch(() => setCapabilities([])) }, [])
  const visibleItems = items.filter(item => item.key === '/support' ? capabilities.some(value => ['support.agent', 'support.supervisor'].includes(value)) : item.key === '/knowledge' ? capabilities.some(value => ['support.kb.manage', 'support.kb.publish'].includes(value)) : true)
  const selected = items.find(item => item.key !== '/' && location.pathname.startsWith(item.key)) || items[0]
  if (!getToken()) return <Navigate to="/login" replace />
  return <Layout className="admin-layout">
    <Layout.Sider width={220} theme="dark" breakpoint="lg" className="admin-layout-sider" style={{background:'#0f172a'}}>
      <div className="layout-logo"><img className="layout-logo-mark" src="/favicon.svg" alt="云东" /><span className="layout-logo-copy"><strong>云东AI购</strong><small>运营后台</small></span></div>
      <Menu theme="dark" mode="inline" selectedKeys={[selected.key]} items={visibleItems} onClick={({key})=>navigate(key)} style={{background:'#0f172a'}} />
    </Layout.Sider>
    <Layout className="admin-layout-main">
      <Layout.Header className="admin-layout-header" style={{background:'#fff',display:'flex',alignItems:'center',justifyContent:'space-between',padding:'0 24px'}}>
        <span><strong>{selected.label}</strong><Tag style={{marginLeft:16}} color="green">运营工作台</Tag></span>
        <Dropdown menu={{items:[{key:'logout',icon:<LogoutOutlined />,label:'退出登录'}],onClick:()=>{clearAuth();navigate('/login')}}}>
          <span style={{display:'flex',alignItems:'center',gap:10,cursor:'pointer'}}><Avatar src={getAvatarUrl() || undefined} style={{background:'#e1251b'}} icon={<UserOutlined />} />{getUsername()}</span>
        </Dropdown>
      </Layout.Header>
      <Layout.Content className="admin-layout-content"><Outlet /></Layout.Content>
    </Layout>
  </Layout>
}
