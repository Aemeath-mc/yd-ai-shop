import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { flushTracking, trackEvent } from './tracking'

export default function StorefrontTracking() {
  const location = useLocation()
  useEffect(() => {
    trackEvent('page_view')
    const seen = new Set()
    const observed = new WeakSet()
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const identifier = entry.target.dataset.trackGoods
        if (entry.isIntersecting && entry.intersectionRatio >= 0.5 && !seen.has(identifier)) {
          seen.add(identifier)
          trackEvent('goods_impression', identifier)
        }
      }
    }, { threshold: 0.5 })
    const observe = () => document.querySelectorAll('[data-track-goods]').forEach(element => {
      if (!observed.has(element)) { observed.add(element); observer.observe(element) }
    })
    const mutations = new MutationObserver(observe)
    mutations.observe(document.getElementById('root'), { childList: true, subtree: true, attributes: true, attributeFilter: ['data-track-goods'] })
    observe()
    return () => { observer.disconnect(); mutations.disconnect() }
  }, [location.key])
  useEffect(() => {
    const click = event => {
      const card = event.target.closest('[data-track-goods]')
      if (card && !card.disabled) trackEvent('goods_click', card.dataset.trackGoods)
    }
    const hide = () => { if (document.visibilityState === 'hidden') flushTracking() }
    document.addEventListener('click', click)
    document.addEventListener('visibilitychange', hide)
    window.addEventListener('pagehide', flushTracking)
    return () => {
      document.removeEventListener('click', click)
      document.removeEventListener('visibilitychange', hide)
      window.removeEventListener('pagehide', flushTracking)
    }
  }, [])
  return null
}
