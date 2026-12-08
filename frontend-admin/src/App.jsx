import { App as AntApp, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import AdminLayout from './layouts/AdminLayout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Users from './pages/Users'
import Banners from './pages/Banners'
import Categories from './pages/Categories'
import Goods from './pages/Goods'
import GoodsForm from './pages/GoodsForm'
import Orders from './pages/Orders'
import Regions from './pages/Regions'
import SupportWorkbench from './pages/SupportWorkbench'
import SupportKnowledge from './pages/SupportKnowledge'
import Analytics from './pages/Analytics'

export default function App() {
  return <ConfigProvider locale={zhCN} theme={{ token: { colorPrimary: '#e1251b', borderRadius: 8 } }}>
    <AntApp style={{ height: '100%', overflow: 'hidden' }}>
      <BrowserRouter><Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<AdminLayout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/users" element={<Users />} />
          <Route path="/banners" element={<Banners />} />
          <Route path="/categories" element={<Categories />} />
          <Route path="/goods" element={<Goods />} />
          <Route path="/goods/new" element={<GoodsForm />} />
          <Route path="/goods/:id/edit" element={<GoodsForm />} />
          <Route path="/orders" element={<Orders />} />
          <Route path="/regions" element={<Regions />} />
          <Route path="/support" element={<SupportWorkbench />} />
          <Route path="/knowledge" element={<SupportKnowledge />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes></BrowserRouter>
    </AntApp>
  </ConfigProvider>
}
