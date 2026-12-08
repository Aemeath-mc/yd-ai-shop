import React, { createContext, useContext, useEffect, useState } from 'react'
import { Link, NavLink, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { api, userToken, refreshUser, errText } from './api'
import SupportPanel from './components/assistant/SupportPanel'

const ShopContext = createContext({ categories: [], user: null })
export const useShop = () => useContext(ShopContext)

export function Notice({ children, success = false }) {
  return children ? <p role="status" className={success ? 'notice success' : 'notice error'}>{children}</p> : null
}
export function Empty({ children = '暂无数据' }) { return <div className="empty">{children}</div> }
export function Avatar({ src, name }) {
  const [failed, setFailed] = useState(false)
  useEffect(() => setFailed(false), [src])
  return src && !failed ? <img className="avatar" src={src} alt={`${name}的头像`} onError={() => setFailed(true)}/> : <span className="avatar avatar-fallback" aria-label={`${name}的头像`}>{name?.slice(0, 1) || '云'}</span>
}
export function ProductImage({ src, alt = '商品图片', ...props }) {
  const [failed, setFailed] = useState(false)
  useEffect(() => setFailed(false), [src])
  return src && !failed ? <img src={src} alt={alt} onError={() => setFailed(true)} {...props}/> : <span className="image-placeholder">暂无图片</span>
}
export function RequireUser({ children }) {
  const location = useLocation()
  return userToken() ? children : <Navigate to={`/login?redirect=${encodeURIComponent(location.pathname + location.search)}`} replace/>
}
export function MemberPage({ title, children }) {
  const { user } = useShop()
  return <div className="wrap member-layout"><aside className="member-side"><div className="member-person"><Avatar src={user?.avatar} name={user?.nickname || user?.username}/><div><b>{user?.nickname || user?.username || '会员中心'}</b><small>欢迎来到云东AI购</small></div></div><nav aria-label="会员导航">{[['/user/orders','我的订单'],['/user/addresses','收货地址'],['/user/favorites','我的收藏'],['/user/wallet','账户余额'],['/user/profile','个人资料']].map(([url, label]) => <NavLink key={url} to={url}>{label}</NavLink>)}</nav></aside><section className="member-content"><h1>{title}</h1>{children}</section></div>
}
export default function Layout({ children }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [categories, setCategories] = useState([])
  const [user, setUser] = useState(null)
  const [keyword, setKeyword] = useState('')
  const [cartCount, setCartCount] = useState(0)
  const [error, setError] = useState('')
  const [guideEnabled, setGuideEnabled] = useState(false)
  useEffect(() => { api.get('/assistant/config').then(({ data }) => setGuideEnabled(data.enabled)).catch(() => setGuideEnabled(false)) }, [])
  useEffect(() => { api.get('/categories').then(({ data }) => setCategories(data.items)).catch((error) => setError(errText(error))) }, [])
  useEffect(() => {
    const loadUser = () => {
      if (!userToken()) { setUser(null); setCartCount(0); return }
      api.get('/users/me').then(({ data }) => setUser(data)).catch(() => setUser(null))
    }
    const loadCart = () => { if (userToken()) api.get('/cart').then(({ data }) => setCartCount(data.count)).catch(() => setCartCount(0)) }
    loadUser(); loadCart()
    window.addEventListener('yd-user-change', loadUser)
    window.addEventListener('yd-cart-change', loadCart)
    return () => { window.removeEventListener('yd-user-change', loadUser); window.removeEventListener('yd-cart-change', loadCart) }
  }, [location.pathname])
  useEffect(() => { setKeyword(new URLSearchParams(location.search).get('keyword') || ''); window.scrollTo(0, 0) }, [location.pathname, location.search])
  const logout = () => { localStorage.removeItem('yd_user_token'); refreshUser(); navigate('/login') }
  const search = (event) => { event.preventDefault(); navigate(`/goods?keyword=${encodeURIComponent(keyword.trim())}`) }
  const authPage = ['/login', '/register'].includes(location.pathname)
  if (location.pathname === '/assistant') return <ShopContext.Provider value={{ categories, user }}>{children}</ShopContext.Provider>
  return <ShopContext.Provider value={{ categories, user }}>
    <div className="topbar"><div className="wrap">云东AI购智能体 <span className="top-slogan">｜ 云东AI购，精选好物即刻达</span><span className="top-account">{user ? <><Link to="/user/orders">{user.nickname || user.username}</Link><Link to="/user/wallet">会员中心</Link><button onClick={logout}>退出</button></> : <><Link to="/login">请登录</Link><Link to="/register">免费注册</Link></>}</span></div></div>
    <header>
      <div className="wrap header-main">
        <Link className="brand" to="/"><b aria-hidden="true"><svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2.4"><path d="M6 10h20l-1 17H7L6 10Z"/><path d="M11 12V8a5 5 0 0 1 10 0v4M11 18l4 4 7-7" strokeLinecap="round" strokeLinejoin="round"/></svg></b><span><strong>云东AI购</strong><small>YUNDONG MALL</small></span></Link>
        {authPage ? <h2 className="auth-heading">{location.pathname === '/login' ? '欢迎登录' : '欢迎注册'}</h2> : <><form className="search" onSubmit={search}><input aria-label="搜索商品" value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="搜商品、搜分类" maxLength={100}/><button className="primary">⌕ 搜索</button></form><Link className="cart-link" to="/cart">🛒 我的购物车 {cartCount > 0 && <b>{cartCount}</b>}</Link></>}
      </div>
      {!authPage && <nav className="main-nav"><div className="wrap nav-inner"><Link className="all-cat" to="/goods">全部商品分类</Link>{categories.slice(0, 6).map((category) => <Link key={category.id} to={`/goods?category_id=${category.id}`}>{category.name}</Link>)}{guideEnabled && <Link to="/assistant">AI 导购</Link>}</div></nav>}
    </header>
    <main><Notice>{error}</Notice>{children}</main>
    {!authPage && <SupportPanel guideEnabled={guideEnabled}/>}
    <footer><div className="wrap footer-info"><div><strong>云东AI购</strong><p>云聚千万好物，东启美好生活</p></div><div><b>购物指南</b><Link to="/goods">挑选商品</Link><Link to="/cart">购物车结算</Link></div><div><b>会员服务</b><Link to="/user/orders">订单查询</Link><Link to="/user/addresses">收货地址</Link></div></div><p className="copyright">Copyright © 云东AI购 2026</p></footer>
  </ShopContext.Provider>
}
