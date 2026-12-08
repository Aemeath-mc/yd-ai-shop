import React, { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import Markdown from 'react-markdown'
import rehypeRaw from 'rehype-raw'
import rehypeSanitize from 'rehype-sanitize'
import remarkGfm from 'remark-gfm'
import { api, errText, money, dateText, refreshCart, safeLink, userToken } from '../api'
import { Avatar, Empty, Notice, ProductImage, useShop } from '../Layout'
import { trackEvent } from '../tracking'

export function GoodsCard({ item }) {
  return <Link className="goods-card" data-track-goods={item.id} to={`/goods/${item.id}`}><div className="cover"><ProductImage src={item.cover_url} alt={item.name} loading="lazy"/></div><h3>{item.name}</h3><p>{item.subtitle || '精选好物，品质生活'}</p><div><b className="price">{money(item.min_price)}</b><span className="sales">已售 {item.sales}</span></div></Link>
}
function GoodsShelf({ title, sub, items, sort }) {
  return <section className="shelf"><div className="shelf-title"><h2>{title}</h2><span>{sub}</span><Link to={`/goods?sort=${sort}`}>查看更多 ›</Link></div><div className="goods-grid">{items.map((item) => <GoodsCard key={item.id} item={item}/>)}</div>{!items.length && <Empty>暂无上架商品</Empty>}</section>
}
export function Home() {
  const { categories } = useShop()
  const [banners, setBanners] = useState([])
  const [active, setActive] = useState(0)
  const [goods, setGoods] = useState([])
  const [newGoods, setNewGoods] = useState([])
  const [message, setMessage] = useState('')
  useEffect(() => {
    Promise.all([api.get('/banners'), api.get('/goods?sort=sales&limit=8'), api.get('/goods?sort=newest&limit=8')]).then(([banner, hot, newest]) => { setBanners(banner.data); setGoods(hot.data.items); setNewGoods(newest.data.items) }).catch((error) => setMessage(errText(error)))
  }, [])
  useEffect(() => {
    if (banners.length < 2) return
    const timer = setInterval(() => setActive((current) => (current + 1) % banners.length), 5000)
    return () => clearInterval(timer)
  }, [banners.length])
  const banner = banners[active]
  return <div className="wrap home-page"><Notice>{message}</Notice><section className="hero"><aside className="category-side">{categories.map((category) => <div key={category.id}><Link to={`/goods?category_id=${category.id}`}><b>{category.name}</b><span>›</span></Link><div className="category-children">{category.children?.map((child) => <Link key={child.id} to={`/goods?category_id=${child.id}`}>{child.name}</Link>)}</div></div>)}</aside><div className="banner" aria-roledescription="轮播图">{banner ? <a href={safeLink(banner.link_url)}><ProductImage src={banner.image_url} alt={`精选活动 ${active + 1}`}/></a> : <div className="banner-empty"><h1>云聚千万好物</h1><p>东启美好生活</p><Link className="button primary" to="/goods">发现好物</Link></div>}{banners.length > 1 && <><button className="banner-prev" aria-label="上一张轮播图" onClick={() => setActive((active - 1 + banners.length) % banners.length)}>‹</button><button className="banner-next" aria-label="下一张轮播图" onClick={() => setActive((active + 1) % banners.length)}>›</button><div className="banner-dots">{banners.map((item, index) => <button key={item.id} aria-label={`第${index + 1}张轮播图`} aria-pressed={index === active} className={index === active ? 'active' : ''} onClick={() => setActive(index)}/>)}</div></>}</div></section><GoodsShelf title="热销榜" sub="按销量排序" items={goods} sort="sales"/><GoodsShelf title="新品上架" sub="发现新鲜好物" items={newGoods} sort="newest"/></div>
}
export function GoodsList() {
  const { categories } = useShop()
  const [params, setParams] = useSearchParams()
  const [data, setData] = useState({ items: [], total: 0, filter_attrs: [] })
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(true)
  const keyword = params.get('keyword') || ''
  const categoryId = params.get('category_id') || ''
  const sort = params.get('sort') || 'default'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const filterString = params.get('filters') || '{}'
  let filters = {}
  let malformed = false
  try { filters = JSON.parse(filterString); if (!filters || Array.isArray(filters) || typeof filters !== 'object') malformed = true } catch { malformed = true }
  if (malformed) filters = {}
  useEffect(() => {
    let current = true
    setLoading(true); setMessage('')
    api.get('/goods', { params: { keyword: keyword || undefined, category_id: categoryId || undefined, sort, page, limit: 12, filters: filterString } }).then(({ data }) => { if (current) setData(data) }).catch((error) => { if (current) { setMessage(errText(error)); setData({ items: [], total: 0, filter_attrs: [] }) } }).finally(() => { if (current) setLoading(false) })
    return () => { current = false }
  }, [keyword, categoryId, sort, page, filterString])
  const update = (next) => {
    const updated = new URLSearchParams(params)
    updated.set('page', String(next.page || 1))
    Object.entries(next).forEach(([key, value]) => value ? updated.set(key, String(value)) : updated.delete(key))
    setParams(updated)
  }
  const chooseCategory = (value) => update({ category_id: value, filters: '' })
  const setFilter = (name, value) => { const next = { ...filters }; if (value) next[name] = value; else delete next[name]; update({ filters: JSON.stringify(next) }) }
  const root = categories.find((item) => String(item.id) === categoryId || item.children?.some((child) => String(child.id) === categoryId))
  return <div className="wrap list-page"><div className="crumb"><Link to="/">首页</Link> / {keyword ? `搜索“${keyword}”` : root?.name || '全部商品'} <span>共 {data.total} 件商品</span></div><section className="filters"><div><label>分类</label><button className={!categoryId ? 'active' : ''} onClick={() => chooseCategory('')}>全部</button>{categories.map((item) => <button key={item.id} className={root?.id === item.id ? 'active' : ''} onClick={() => chooseCategory(item.id)}>{item.name}</button>)}</div>{root && <div><label>子分类</label><button className={String(root.id) === categoryId ? 'active' : ''} onClick={() => chooseCategory(root.id)}>全部</button>{root.children?.map((child) => <button key={child.id} className={String(child.id) === categoryId ? 'active' : ''} onClick={() => chooseCategory(child.id)}>{child.name}</button>)}</div>}{data.filter_attrs.map((attr) => <div key={attr.name}><label>{attr.name}</label><button className={!filters[attr.name] ? 'active' : ''} onClick={() => setFilter(attr.name, '')}>全部</button>{attr.values.map((value) => <button key={value} className={filters[attr.name] === value ? 'active' : ''} onClick={() => setFilter(attr.name, value)}>{value}</button>)}</div>)}<div><label>排序</label>{[['default','综合'],['sales','销量'],['newest','新品']].map(([key, label]) => <button key={key} className={sort === key ? 'active' : ''} onClick={() => update({ sort: key })}>{label}</button>)}<button className="text-button" onClick={() => setParams({})}>重置筛选</button></div></section><Notice>{malformed ? '筛选格式有误，请重置筛选' : message}</Notice>{loading ? <Empty>商品加载中…</Empty> : <div className="goods-grid">{data.items.map((item) => <GoodsCard key={item.id} item={item}/>)}{!data.items.length && <Empty>没有找到符合条件的商品</Empty>}</div>}<Pagination page={page} total={data.total} limit={12} onChange={(value) => update({ page: value })}/></div>
}
export function Pagination({ page, total, limit, onChange }) {
  const pages = Math.ceil(total / limit)
  return pages > 1 && <div className="pager"><button disabled={page <= 1} onClick={() => onChange(page - 1)}>上一页</button><span>第 {page} / {pages} 页</span><button disabled={page >= pages} onClick={() => onChange(page + 1)}>下一页</button></div>
}
export function FavoriteButton({ goodsId }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  useEffect(() => {
    setSaved(false)
    if (userToken()) api.get('/favorites').then(({ data }) => setSaved(data.items.some((item) => item.id === goodsId))).catch((error) => setMessage(errText(error)))
  }, [goodsId])
  const toggle = async () => {
    if (!userToken()) { navigate(`/login?redirect=${encodeURIComponent(location.pathname)}`); return }
    if (busy) return
    setBusy(true); setMessage('')
    try { if (saved) await api.post(`/favorites/${goodsId}/delete`); else await api.post('/favorites', { goods_id: goodsId }); setSaved(!saved) }
    catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  return <div><button disabled={busy} onClick={toggle}>{saved ? '♥ 已收藏' : '♡ 收藏'}</button><Notice>{message}</Notice></div>
}
export function GoodsDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [goods, setGoods] = useState(null)
  const [selected, setSelected] = useState({})
  const [quantity, setQuantity] = useState(1)
  const [image, setImage] = useState('')
  const [tab, setTab] = useState('detail')
  const [reviews, setReviews] = useState({ items: [], total: 0 })
  const [reviewPage, setReviewPage] = useState(1)
  const [reviewError, setReviewError] = useState('')
  const [message, setMessage] = useState('')
  const [success, setSuccess] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let current = true
    setGoods(null); setMessage(''); setTab('detail'); setReviewPage(1)
    api.get(`/goods/${id}`).then(({ data }) => {
      if (!current) return
      setGoods(data); setImage(data.cover_url); setQuantity(1)
      trackEvent('goods_view', data.id)
      const first = data.skus.find((sku) => sku.stock > 0) || data.skus[0]
      setSelected(Object.fromEntries((first?.spec || '').split(' / ').filter(Boolean).map((part) => { const divider = part.indexOf(':'); return [part.slice(0, divider), part.slice(divider + 1)] })))
    }).catch((error) => { if (current) setMessage(errText(error)) })
    return () => { current = false }
  }, [id])
  useEffect(() => {
    let current = true
    setReviewError('')
    api.get(`/goods/${id}/reviews`, { params: { page: reviewPage } }).then(({ data }) => { if (current) setReviews(data) }).catch((error) => { if (current) setReviewError(errText(error)) })
    return () => { current = false }
  }, [id, reviewPage])
  const spec = (goods?.specs || []).map((item) => `${item.name}:${selected[item.name]}`).join(' / ')
  const sku = goods?.skus.find((item) => item.spec.split(' / ').sort().join('|') === spec.split(' / ').sort().join('|'))
  const stock = Number(sku?.stock || 0)
  useEffect(() => setQuantity((current) => Math.max(1, Math.min(current, stock || 1))), [stock])
  const add = async (buyNow) => {
    if (!userToken()) { navigate(`/login?redirect=${encodeURIComponent(`/goods/${id}`)}`); return }
    if (busy || !sku || stock < quantity) return
    setBusy(true); setMessage(''); setSuccess(false)
    try {
      const { data } = await api.post('/cart', { goods_id: goods.id, spec: sku.spec, quantity })
      refreshCart(); setSuccess(true); setMessage('已加入购物车')
      if (buyNow) navigate(`/checkout?cart_ids=${data.id}`)
    } catch (error) { setMessage(errText(error)) } finally { setBusy(false) }
  }
  if (!goods) return <div className="wrap loading">{message || '商品加载中…'}</div>
  const gallery = [...new Set([goods.cover_url, ...(goods.gallery_urls || [])].filter(Boolean))]
  return <div className="wrap detail-page"><div className="crumb"><Link to="/">首页</Link> / <Link to={`/goods?category_id=${goods.category_id}`}>商品分类</Link> / {goods.name}</div><section className="detail-top"><div className="gallery"><div className="gallery-main"><ProductImage src={image} alt={goods.name}/></div><div className="gallery-thumbs">{gallery.map((url, index) => <button key={url} aria-label={`查看商品图片${index + 1}`} className={url === image ? 'active' : ''} onClick={() => setImage(url)}><ProductImage src={url}/></button>)}</div></div><div className="detail-info"><h1>{goods.name}</h1><p className="subtitle">{goods.subtitle}</p><div className="detail-price"><strong>{money(sku?.price ?? goods.min_price)}</strong>{Number(sku?.original_price) > Number(sku?.price) && <del>{money(sku.original_price)}</del>}<small>已售 {goods.sales} 件 / 库存 {stock}</small></div>{(goods.specs || []).map((item) => <div className="spec-row" key={item.name}><label>{item.name}</label>{item.values.map((value) => <button aria-pressed={selected[item.name] === value} className={selected[item.name] === value ? 'active' : ''} key={value} onClick={() => setSelected({ ...selected, [item.name]: value })}>{value}</button>)}</div>)}<div className="quantity"><label>数量</label><button aria-label="减少数量" disabled={quantity <= 1} onClick={() => setQuantity(quantity - 1)}>−</button><input aria-label="购买数量" type="number" min="1" max={stock || 1} value={quantity} onChange={(event) => setQuantity(Math.max(1, Math.min(stock || 1, Number(event.target.value) || 1)))}/><button aria-label="增加数量" disabled={quantity >= stock} onClick={() => setQuantity(quantity + 1)}>+</button></div><div className="actions"><button className="primary" disabled={busy || !stock} onClick={() => add(true)}>立即购买</button><button disabled={busy || !stock} onClick={() => add(false)}>🛒 加入购物车</button><FavoriteButton goodsId={goods.id}/></div>{!stock && <Notice>当前规格库存不足，请选择其他规格</Notice>}<Notice success={success}>{message}</Notice></div></section><section className="detail-content"><div className="tabs" role="tablist" aria-label="商品内容"><button role="tab" aria-selected={tab === 'detail'} className={tab === 'detail' ? 'active' : ''} onClick={() => setTab('detail')}>商品详情</button><button role="tab" aria-selected={tab === 'reviews'} className={tab === 'reviews' ? 'active' : ''} onClick={() => setTab('reviews')}>评价 ({reviews.total})</button></div>{tab === 'detail' ? <div className="markdown" role="tabpanel"><Markdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeRaw, rehypeSanitize]}>{goods.detail_html || '精选商品，欢迎选购。'}</Markdown></div> : <div role="tabpanel"><Notice>{reviewError}</Notice>{reviews.items.map((review) => <article className="review-row" key={review.id}><Avatar src={review.avatar} name={review.nickname}/><div><div className="review-meta"><b>{review.nickname}</b><span className="stars" aria-label={`${review.rating}星`}>{'★'.repeat(review.rating)}<span className="unfilled">{'★'.repeat(5 - review.rating)}</span></span><time>{dateText(review.created_at)}</time></div><small>{review.spec || '默认规格'}</small><p className="review-content">{review.content}</p></div></article>)}{!reviews.items.length && !reviewError && <Empty>暂无评价</Empty>}<Pagination page={reviewPage} total={reviews.total} limit={10} onChange={setReviewPage}/></div>}</section></div>
}
