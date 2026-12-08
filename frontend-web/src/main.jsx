import React from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout, { RequireUser } from './Layout'
import { Home, GoodsList, GoodsDetail } from './pages/Catalog'
import { Auth, Profile, Wallet, Favorites } from './pages/Member'
import { Cart, Checkout, Addresses } from './pages/Shopping'
import { Orders, OrderDetail } from './pages/Orders'
import Assistant from './pages/Assistant'
import Tracking from './StorefrontTracking'
import './assistant.css'
import './style.css'

function App() {
  return <><Tracking/><Layout><Routes>
    <Route path="/" element={<Home/>}/>
    <Route path="/assistant" element={<Assistant/>}/>
    <Route path="/goods" element={<GoodsList/>}/>
    <Route path="/goods/:id" element={<GoodsDetail/>}/>
    <Route path="/login" element={<Auth/>}/>
    <Route path="/register" element={<Auth register/>}/>
    <Route path="/cart" element={<RequireUser><Cart/></RequireUser>}/>
    <Route path="/checkout" element={<RequireUser><Checkout/></RequireUser>}/>
    <Route path="/user/addresses" element={<RequireUser><Addresses/></RequireUser>}/>
    <Route path="/user/orders" element={<RequireUser><Orders/></RequireUser>}/>
    <Route path="/user/orders/:id" element={<RequireUser><OrderDetail/></RequireUser>}/>
    <Route path="/user/wallet" element={<RequireUser><Wallet/></RequireUser>}/>
    <Route path="/user/favorites" element={<RequireUser><Favorites/></RequireUser>}/>
    <Route path="/user/profile" element={<RequireUser><Profile/></RequireUser>}/>
    <Route path="/addresses" element={<Navigate to="/user/addresses" replace/>}/>
    <Route path="/orders" element={<Navigate to="/user/orders" replace/>}/>
    <Route path="/orders/:id" element={<RequireUser><OrderDetail/></RequireUser>}/>
    <Route path="/wallet" element={<Navigate to="/user/wallet" replace/>}/>
    <Route path="/favorites" element={<Navigate to="/user/favorites" replace/>}/>
    <Route path="*" element={<div className="wrap empty">页面不存在，<a href="/">返回首页</a></div>}/>
  </Routes></Layout></>
}
createRoot(document.getElementById('root')).render(<BrowserRouter><App/></BrowserRouter>)
